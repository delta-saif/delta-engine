"""delta voice epXX: Gemini TTS per chunk -> vo/chunks/chunk_NN.wav (24 kHz mono), merge -> vo/vo_full.wav, then align.
Resumable: finished chunks are never generated again. 429 / quota errors wait and retry, then stop cleanly."""
import base64, io, json, os, re, time
import numpy as np, soundfile as sf
from common import Episode, load_env

SR = 24000


def split_chunks(lines, max_chunks=8, chunk_words=300):
    """Chunks of about chunk_words words (Gemini stays steady on small takes), cutting only between lines.
    If that makes more than max_chunks, the chunks grow so there are exactly max_chunks (free tier: 10 TTS requests / day)."""
    import math
    total = sum(len(l.split()) for l in lines)
    n_chunks = min(max_chunks, max(1, round(total / chunk_words)))
    target = math.ceil(total / n_chunks)
    chunks, cur, n = [], [], 0
    for l in lines:
        w = len(l.split())
        if cur and n + w > target and len(chunks) < n_chunks - 1:
            chunks.append('\n\n'.join(cur)); cur, n = [], 0
        cur.append(l); n += w
    if cur:
        chunks.append('\n\n'.join(cur))
    return chunks


def _audio_bytes(resp):
    oa = getattr(resp, 'output_audio', None)
    if oa is not None and getattr(oa, 'data', None):
        return base64.b64decode(oa.data)
    for o in getattr(resp, 'outputs', None) or []:  # fallback: first audio output
        if getattr(o, 'type', '') == 'audio' and getattr(o, 'data', None):
            return base64.b64decode(o.data)
    raise RuntimeError('no audio in response')


def _retry_after(err):
    m = re.search(r'retry in ([0-9.]+)s|retryDelay["\']?:\s*["\']?([0-9.]+)s', str(err))
    return float(m.group(1) or m.group(2)) if m else None


def tts(client, text, model, voice, style, lang):
    import quota
    sc = {'voice': voice}
    if lang: sc['language'] = lang
    try:
        resp = client.interactions.create(
            model=model,
            input=[{'type': 'user_input', 'content': [{'type': 'text', 'text': text,
                                                        'annotations': [{'type': 'speech_metadata', 'style': style}]}]}],
            response_format={'type': 'audio'},
            generation_config={'speech_config': [sc]})
    except Exception as e: quota.error('tts', str(e)); raise
    quota.hit('tts')
    data = _audio_bytes(resp)
    a, sr = sf.read(io.BytesIO(data), dtype='float32')
    if sr != SR:
        raise RuntimeError(f'unexpected sample rate {sr}')
    return a if a.ndim == 1 else a.mean(1)


_KOKORO = None


def local_tts(text, voice='am_michael', speed=0.95, line_gap=0.35):
    """Kokoro (kokoro-onnx, CPU, free). One call per script line, joined with a short pause."""
    global _KOKORO
    if _KOKORO is None:
        from kokoro_onnx import Kokoro
        from common import HOME
        d = os.path.join(HOME, 'models', 'kokoro')
        _KOKORO = Kokoro(os.path.join(d, 'kokoro-v1.0.onnx'), os.path.join(d, 'voices-v1.0.bin'))
    out = []
    for line in [l.strip() for l in text.split('\n') if l.strip()]:
        a, sr = _KOKORO.create(line, voice=voice, speed=speed, lang='en-us')
        if sr != SR: raise RuntimeError(f'unexpected sample rate {sr}')
        out += [np.asarray(a, dtype='float32'), np.zeros(int(line_gap * SR), dtype='float32')]
    return np.concatenate(out[:-1]) if out else np.zeros(1, dtype='float32')


def sample(kind, name):
    """channels/<id>/voice_samples/<gemini|local>_<voice>.wav, made once. Gemini: 1 of the free requests of the day."""
    import channel
    V = channel.get('voice', {}); d = os.path.join(channel.ch_dir(), 'voice_samples'); out = os.path.join(d, f'{kind}_{name}.wav')
    if name not in V.get('candidates' if kind == 'gemini' else 'local_candidates', []): raise SystemExit('unknown voice: ' + name)
    if os.path.exists(out): return out
    text = V.get('sample_fallback', 'This is a voice sample.'); os.makedirs(d, exist_ok=True)
    if kind == 'local': a = local_tts(text, name, V.get('local_speed', 0.95))
    else:
        import gemini; a = gemini._call(lambda: tts(gemini.client(), text, V.get('model'), name, V.get('style'), V.get('language')), f'voice sample {name}', max_wait=60)
    sf.write(out + '.part.wav', trim(a), SR, subtype='PCM_16'); os.replace(out + '.part.wav', out); return out


def backend(ep):
    import channel
    return ep.cfg.get('tts_backend') or channel.get('tts_backend', 'local', ep.get('channel'))


def chunk_dir(ep):
    """Each backend keeps its own chunks: one episode never mixes two voices."""
    return os.path.join(ep.dir, 'vo', 'chunks' if backend(ep) == 'gemini' else 'chunks_local')


def trim(a, thr=0.004, keep=0.12):
    idx = np.where(np.abs(a) > thr)[0]
    if not len(idx): return a
    k = int(keep * SR)
    return a[max(0, idx[0] - k): idx[-1] + k]


def voice(ep_id, only=None, local=False):
    ep = Episode(ep_id); C = ep.cfg.get('voice', {})
    if local and backend(ep) != 'local':
        from checkpoints import save_cfg
        ep.cfg['tts_backend'] = 'local'; save_cfg(ep)
        print(f'{ep_id}: tts_backend switched to local (Kokoro). All chunks are made with Kokoro (vo/chunks_local), Gemini chunks are kept apart.')
    if backend(ep) == 'local':
        return _voice_local(ep, only)
    load_env(); key = os.environ.get('GEMINI_API_KEY')
    if not key:
        raise SystemExit(f'GEMINI_API_KEY is empty in .env. The free local voice needs no key: delta voice {ep_id} --local')
    from google import genai
    client = genai.Client(api_key=key, http_options={'api_version': 'v1beta', 'timeout': 120000, 'retry_options': {'attempts': 1}})
    import channel; PV = channel.get('voice', {}, ep.get('channel'))
    model = C.get('model', PV.get('model')); vname = C.get('voice', PV.get('voice'))
    style = C.get('style', PV.get('style'))
    lang = C.get('language', PV.get('language'))
    cd = chunk_dir(ep); os.makedirs(cd, exist_ok=True)
    chunks = get_chunks(ep)
    max_wait = C.get('max_wait_s', 900)
    for i, text in enumerate(chunks):
        if only is not None and i != only: continue
        out = os.path.join(cd, f'chunk_{i:02d}.wav')
        if os.path.exists(out) and os.path.getsize(out) > 1000:
            print(f'chunk {i:02d} done (skip)'); continue
        waited, tries = 0, 0
        while True:
            try:
                t = time.time(); a = tts(client, text, model, vname, style, lang)
                tmp = out + '.part.wav'; sf.write(tmp, a, SR, subtype='PCM_16'); os.replace(tmp, out)
                print(f'chunk {i:02d} ok  {len(a) / SR:6.1f}s audio  {len(text.split())} words  ({time.time() - t:.0f}s)'); break
            except Exception as e:
                s = str(e); tries += 1
                quota = '429' in s or 'RESOURCE_EXHAUSTED' in s or 'quota' in s.lower()
                if not quota and tries >= 3:
                    raise SystemExit(f'chunk {i:02d} failed: {s[:400]}')
                w = (_retry_after(e) or min(60 * tries, 300)) if quota else 10 * tries
                if 'PerDay' in s or 'per day' in s.lower() or waited + w > max_wait:
                    raise SystemExit(f'Gemini TTS quota reached at chunk {i:02d} ({i}/{len(chunks)} done, finished chunks are kept).\n'
                                     f'  Option 1: wait until tomorrow, then run "delta voice {ep_id}" (or "delta run {ep_id}").\n'
                                     f'  Option 2: free local voice now: "delta voice {ep_id} --local" (Kokoro; redoes ALL chunks so the voice never changes mid-episode).\n{s[:200]}')
                print(f'chunk {i:02d}: {"quota" if quota else "error"}, waiting {w:.0f}s ({s[:120]})'); time.sleep(w); waited += w
    if only is not None: return
    merge(ep_id)


def get_chunks(ep):
    C = ep.cfg.get('voice', {})
    cp = ep.path(C.get('chunks', 'chunks.json'))
    if os.path.exists(cp):
        chunks = json.load(open(cp, encoding='utf-8'))
    else:
        chunks = split_chunks(ep.lines(), C.get('max_chunks', 8), C.get('chunk_words', 300)); json.dump(chunks, open(cp, 'w', encoding='utf-8'), indent=1)
        print(f'chunks.json: {len(chunks)} chunks, words per chunk: {[len(c.split()) for c in chunks]}')
    # the chunks must cover the script exactly (line indexes depend on it)
    flat = [l.strip() for c in chunks for l in c.split('\n') if l.strip()]
    if flat != ep.lines():
        raise SystemExit('chunks.json does not match script.txt line by line: fix one of them (or delete chunks.json to split again).')
    return chunks


def _voice_local(ep, only):
    C = ep.cfg.get('voice', {}); cd = chunk_dir(ep); os.makedirs(cd, exist_ok=True)
    chunks = get_chunks(ep); lv = C.get('local_voice', 'am_michael'); sp = C.get('local_speed', 0.95)
    for i, text in enumerate(chunks):
        if only is not None and i != only: continue
        out = os.path.join(cd, f'chunk_{i:02d}.wav')
        if os.path.exists(out) and os.path.getsize(out) > 1000:
            print(f'chunk {i:02d} done (skip)'); continue
        t = time.time(); a = local_tts(text, lv, sp)
        tmp = out + '.part.wav'; sf.write(tmp, a, SR, subtype='PCM_16'); os.replace(tmp, out)
        print(f'chunk {i:02d} ok (local {lv})  {len(a) / SR:6.1f}s audio  {len(text.split())} words  ({time.time() - t:.0f}s)')
    if only is not None: return
    merge(ep.id)


def merge(ep_id, partial=False):
    """Merge chunk wavs -> vo/vo_full.wav, then align. partial=True: use the finished chunks 0..k only
    (the draft then covers only their lines; run "delta voice" again later for the rest)."""
    ep = Episode(ep_id); C = ep.cfg.get('voice', {})
    vo = os.path.join(ep.dir, 'vo'); cd = chunk_dir(ep)
    chunks = json.load(open(ep.path(C.get('chunks', 'chunks.json')), encoding='utf-8'))
    n = 0
    while n < len(chunks) and os.path.exists(os.path.join(cd, f'chunk_{n:02d}.wav')): n += 1
    if n < len(chunks) and not partial:
        raise SystemExit(f'only {n}/{len(chunks)} chunks done: run "delta voice {ep_id}" (or --partial to merge what exists)')
    if n == 0: raise SystemExit('no chunks yet')
    gap = np.zeros(int(C.get('gap_s', 0.55) * SR), dtype='float32')
    parts = []
    for i in range(n):
        a, _ = sf.read(os.path.join(cd, f'chunk_{i:02d}.wav'), dtype='float32')
        parts += [trim(a), gap]
    full = np.concatenate(parts[:-1] + [np.zeros(int(0.3 * SR), dtype='float32')])
    sf.write(os.path.join(vo, 'vo_full.wav'), full, SR, subtype='PCM_16')
    nlines = sum(1 for c in chunks[:n] for l in c.split(chr(10)) if l.strip())
    print(f'merged vo/vo_full.wav  {len(full) / SR:.1f}s  ({n}/{len(chunks)} chunks, {nlines} lines)')
    from align import align
    align(ep_id, n_lines=nlines if n < len(chunks) else None)
