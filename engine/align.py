"""delta align epXX: faster-whisper word timestamps on vo/vo_full.wav, matched to script.txt
-> vo/words.json  [[line, word, norm, t_start], ...]   vo/starts.json  [line start times]"""
import difflib, json, os, re
from common import Episode

norm = lambda s: re.sub(r"[^a-z0-9']", '', s.lower().replace('’', "'"))


def load16k(path):
    # decode with ffmpeg (faster-whisper's own PyAV decoder breaks with the installed av version)
    import subprocess, numpy as np
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype('float32') / 32768.0


_MODELS = {}  # name -> (model, device): load once per process; a failed GPU is never tried again (a 2nd try can hang)


def transcribe(path, name):
    from faster_whisper import WhisperModel
    audio = load16k(path)
    if name in _MODELS:
        m, dev = _MODELS[name]
        segs, _ = m.transcribe(audio, language='en', word_timestamps=True, vad_filter=False, beam_size=5)
        out = [(w.word, w.start, w.end) for s in segs for w in s.words]
        print(f'align: whisper {name} on {dev}, {len(out)} words')
        return out
    for dev, ct in (('cuda', 'float16'), ('cpu', 'int8')):
        try:
            m = WhisperModel(name, device=dev, compute_type=ct)
            segs, _ = m.transcribe(audio, language='en', word_timestamps=True, vad_filter=False, beam_size=5)
            _MODELS[name] = (m, dev)
            out = [(w.word, w.start, w.end) for s in segs for w in s.words]
            print(f'align: whisper {name} on {dev}, {len(out)} words')
            return out
        except Exception as e:
            if dev == 'cpu': raise
            print(f'align: GPU not usable ({str(e)[:100]}), using CPU')


def align(ep_id, n_lines=None):
    ep = Episode(ep_id)
    vo = ep.path(ep.get('vo', 'vo/vo_full.wav'))
    name = ep.get('voice', {}).get('align_model', 'small.en')
    aw = transcribe(vo, name)
    # split whisper tokens like "SCP-173" into pieces matching the script split
    A, T = [], []
    for w, s, e in aw:
        n = norm(w)
        if n: A.append(n); T.append(s)
    lines = ep.lines()[:n_lines] if n_lines else ep.lines()
    W = []
    for i, l in enumerate(lines):
        for w in l.split():
            W.append([i, w, norm(w)])
    sm = difflib.SequenceMatcher(None, [w[2] for w in W], A, autojunk=False)
    tm = {}
    for a, b, n in sm.get_matching_blocks():
        for k in range(n): tm[a + k] = T[b + k]
    known = sorted(tm)
    if not known:
        raise SystemExit('align: no words matched; is vo_full.wav the voice of script.txt?')
    import bisect
    for j in range(len(W)):
        if j in tm: continue
        x = bisect.bisect_left(known, j); p = known[x - 1] if x > 0 else None; q = known[x] if x < len(known) else None
        if p is None: tm[j] = max(0.0, tm[q] - 0.3 * (q - j))
        elif q is None: tm[j] = tm[p] + 0.3 * (j - p)
        else: tm[j] = tm[p] + (tm[q] - tm[p]) * (j - p) / (q - p)
    for j in range(len(W)): W[j].append(round(tm[j], 3))
    for j in range(1, len(W)):
        if W[j][3] < W[j - 1][3]: W[j][3] = round(W[j - 1][3] + 0.01, 3)
    starts = []
    for i in range(len(lines)):
        ws = [w[3] for w in W if w[0] == i]
        starts.append(0.0 if i == 0 else (ws[0] if ws else starts[-1]))
    d = os.path.join(ep.dir, 'vo'); os.makedirs(d, exist_ok=True)
    json.dump(W, open(os.path.join(d, 'words.json'), 'w', encoding='utf-8'))
    json.dump(starts, open(os.path.join(d, 'starts.json'), 'w', encoding='utf-8'))
    print(f'align: {len(W)} script words, {len(known)} matched ({100 * len(known) / len(W):.0f}%), {len(lines)} lines -> vo/words.json, vo/starts.json')
    return len(known) / len(W)
