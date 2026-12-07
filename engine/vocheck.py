"""delta vocheck file.wav [--window 45]: does a long TTS take drift? Compares the START and the END of the audio:
pace (words per minute, from whisper word times), pauses, loudness (RMS dB) and pitch (median F0 of voiced frames).
Prints a verdict: OK, or DRIFT with the reasons. No model download beyond the whisper model the engine already uses."""
import numpy as np

SR = 16000


def _f0(x, sr=SR, fmin=60, fmax=300):
    """Median pitch of voiced 40 ms frames (autocorrelation)."""
    n = int(0.04 * sr); hop = n // 2; out = []
    for i in range(0, len(x) - n, hop):
        f = x[i:i + n] * np.hanning(n)
        if np.sqrt(np.mean(f ** 2)) < 0.02: continue
        ac = np.correlate(f, f, 'full')[n - 1:]
        lo, hi = int(sr / fmax), int(sr / fmin)
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.35 * ac[0]: out.append(sr / k)
    return float(np.median(out)) if out else 0.0


def stats(x, words, t0, t1):
    seg = x[int(t0 * SR):int(t1 * SR)]
    ws = [w for w in words if t0 <= w[0] < t1]
    dur = max(1e-6, (ws[-1][1] - ws[0][0]) if len(ws) > 1 else t1 - t0)
    gaps = [b[0] - a[1] for a, b in zip(ws, ws[1:]) if b[0] - a[1] > 0.25]
    rms = 20 * np.log10(np.sqrt(np.mean(seg[np.abs(seg) > 0.01] ** 2)) + 1e-9) if len(seg) else -99
    speech = sum(min(b[0], a[1] + 0.25) - a[0] for a, b in zip(ws, ws[1:])) + (ws[-1][1] - ws[-1][0] if ws else 0)
    return {'wpm': len(ws) / dur * 60, 'art_wps': len(ws) / max(1e-6, speech), 'pause_s': float(np.mean(gaps)) if gaps else 0.0, 'pauses_per_min': len(gaps) / dur * 60,
            'rms_db': float(rms), 'f0_hz': _f0(seg)}


def compare(big, ref_start, ref_end, window=45, log=print):
    """Same text, two ways: the start of the big take vs the start of the small take (ref_start), and the END of the big take
    vs the end of the small take that reads the same last lines (ref_end). Only the change at the END means drift."""
    from align import load16k, transcribe
    def win(path, end):
        x = load16k(path); t = len(x) / SR; ws = [(a, b) for _, a, b in transcribe(path, 'small.en')]
        w = min(window, t / 2)
        return stats(x, ws, t - w, t) if end else stats(x, ws, 0, w)
    bs, be, rs, re_ = win(big, False), win(big, True), win(ref_start, False), win(ref_end, True)
    log(f'big take {big} vs small takes of the same text (windows {window:.0f}s)')
    for k in bs: log(f'  {k:15s} START big {bs[k]:7.2f} small {rs[k]:7.2f}   |   END big {be[k]:7.2f} small {re_[k]:7.2f}')
    def rel(k): return (be[k] / re_[k]) / (bs[k] / rs[k]) - 1 if all((bs[k], rs[k], re_[k])) else 0
    why = []
    if abs(rel('art_wps')) > 0.12: why.append(f'speaking rate drifts {100 * rel("art_wps"):+.0f}% by the end')
    if abs(rel('f0_hz')) > 0.10: why.append(f'pitch drifts {100 * rel("f0_hz"):+.0f}% by the end')
    d = (be['rms_db'] - re_['rms_db']) - (bs['rms_db'] - rs['rms_db'])
    if abs(d) > 3: why.append(f'loudness drifts {d:+.1f} dB by the end')
    if be['pause_s'] and re_['pause_s'] and abs((be['pause_s'] - re_['pause_s']) - (bs['pause_s'] - rs['pause_s'])) > 0.35: why.append('pauses change by the end')
    log('  verdict: ' + ('DRIFT: ' + '; '.join(why) if why else 'OK: the end of the big take sounds like the small takes'))
    return not why


def check(path, window=45, log=print):
    from align import load16k, transcribe
    x = load16k(path); total = len(x) / SR
    words = [(a, b) for _, a, b in transcribe(path, 'small.en')]
    w = min(window, total / 3)
    a, b = stats(x, words, 0, w), stats(x, words, total - w, total)
    log(f'{path}: {total:.0f}s audio, {len(words)} words; start vs end windows of {w:.0f}s')
    for k in a: log(f'  {k:15s} start {a[k]:7.2f}   end {b[k]:7.2f}')
    why = []
    if a['art_wps'] and abs(b['art_wps'] - a['art_wps']) / a['art_wps'] > 0.15: why.append(f'speaking rate changed {100 * (b["art_wps"] - a["art_wps"]) / a["art_wps"]:+.0f}%')
    if abs(b['rms_db'] - a['rms_db']) > 3: why.append(f'loudness changed {b["rms_db"] - a["rms_db"]:+.1f} dB')
    if a['f0_hz'] and abs(b['f0_hz'] - a['f0_hz']) / a['f0_hz'] > 0.12: why.append(f'pitch changed {100 * (b["f0_hz"] - a["f0_hz"]) / a["f0_hz"]:+.0f}%')
    if a['pause_s'] and b['pause_s'] and abs(b['pause_s'] - a['pause_s']) > 0.35: why.append(f'pauses changed {b["pause_s"] - a["pause_s"]:+.2f}s')
    log('  verdict: ' + ('DRIFT: ' + '; '.join(why) if why else 'OK (no drift between start and end)'))
    return not why, a, b


def bigtest(ep_id, first, last, log=print):
    """ONE Gemini TTS request reading chunks first..last of an episode as a single take, then compare() with the small takes."""
    import os, json, soundfile as sf
    from common import Episode
    import gemini
    from voice import tts, trim, SR as TSR
    ep = Episode(ep_id); C = ep.get('voice', {})
    chunks = json.load(open(ep.path(C.get('chunks', 'chunks.json')), encoding='utf-8'))
    d = os.path.join(ep.dir, 'vo', 'test'); os.makedirs(d, exist_ok=True)
    out = os.path.join(d, f'big_{first:02d}_{last:02d}.wav')
    if not os.path.exists(out):
        txt = '\n\n'.join(chunks[first:last + 1])
        log(f'bigtest: one Gemini request, {len(txt.split())} words')
        a = gemini._call(lambda: tts(gemini.client(), txt, C.get('model', __import__('channel').get('voice.model')), C.get('voice', __import__('channel').get('voice.voice')),
                                     C.get('style', __import__('channel').get('voice.style')),
                                     C.get('language', 'en-US')), 'bigtest')
        sf.write(out, trim(a), TSR, subtype='PCM_16'); log(f'bigtest: {len(a) / TSR:.0f}s audio -> {out}')
    cd = os.path.join(ep.dir, 'vo', 'chunks')
    return compare(out, os.path.join(cd, f'chunk_{first:02d}.wav'), os.path.join(cd, f'chunk_{last:02d}.wav'), log=log)
