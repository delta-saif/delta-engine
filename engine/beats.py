"""Music beats (librosa, in tools/py) and the snapping of scene cuts / SFX hits to them.

Switch (channel profile or episode config): "beat_snap": {"enabled": true, "window_s": 0.15}. Off, or librosa missing = the old timing.
Targets = beats you can hear + loud moments of the music, only where the music bed plays.
A cut belongs to the word it comes just before: it may move inside the silence before that word, never into the word before and never past its own word."""
import bisect, json, os, tempfile
import numpy as np
import toolbox as T

WORKER = os.path.join(T.ROOT, 'engine', 'workers', 'music_beats.py'); CACHE = os.path.join(T.WORK, '.cache', 'beats.json')


def analyse(files):
    """{file: {bpm, beats, loud, attack...}}; results are kept in .cache/beats.json."""
    try: cache = json.load(open(CACHE, encoding='utf-8'))
    except (OSError, ValueError): cache = {}
    ver = os.path.getmtime(WORKER); key = lambda f: f'{os.path.abspath(f)}|{os.path.getsize(f)}|{int(os.path.getmtime(f))}|{int(ver)}'
    todo = [f for f in dict.fromkeys(files) if key(f) not in cache]
    if todo:
        py = T.extra_python()
        if not py: raise RuntimeError('librosa is not installed (setup --only librosa)')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            out = os.path.join(t, 'b.json'); ok, e = T.run([py, WORKER, out, *todo], timeout=900)
            if not ok or not os.path.isfile(out): raise RuntimeError('librosa: ' + (e.splitlines() or ['no output'])[-1][:200])
            new = json.load(open(out))
        for f in todo: cache[key(f)] = new.get(f, {})
        os.makedirs(os.path.dirname(CACHE), exist_ok=True); json.dump(cache, open(CACHE, 'w', encoding='utf-8'))
    return {f: cache[key(f)] for f in files}


def targets(plan, info):
    """Video times of the beats / loud moments. plan = [(start, duration, offset in the file, file)]"""
    out = set()
    for t, du, off, f in plan:
        for x in info[f].get('beats', []) + info[f].get('loud', []):
            if off <= x < off + du: out.add(round(t + x - off, 3))
    return sorted(out)


def nearest(ts, t, lo, hi):
    """The target nearest to t inside [lo, hi], or None."""
    k = ts[bisect.bisect_left(ts, lo):bisect.bisect_right(ts, hi)]
    return min(k, key=lambda x: abs(x - t)) if k else None


class Voice:
    """Where the narrator is silent (10 ms steps, from the loudness of the voice file)."""

    def __init__(self, path):
        import soundfile as sf
        a, sr = sf.read(path, dtype='float32'); a = a.mean(1) if a.ndim > 1 else a; h = sr // 100
        db = 20 * np.log10(np.sqrt((a[:len(a) // h * h].reshape(-1, h) ** 2).mean(1)) + 1e-6)
        self.talk = db > np.percentile(db, 95) - 32

    def silence_before(self, t, most=0.4):
        """Start of the silence that ends at t (a word start, +-40 ms tolerance)."""
        k = int(round(t * 100)); n = len(self.talk)
        for j in range(k, k - 5, -1):  # word times can be a little late: step back to the silence
            if 0 <= j - 1 < n and not self.talk[j - 1]: k = j; break
        lo = k
        while lo > 0 and k - lo < most * 100 and lo - 1 < n and not self.talk[lo - 1]: lo -= 1
        return lo / 100, k / 100


def snap_cuts(shots, words, ts, voice, window, keep=()):
    """Moves shots' t0 / t1 in place. keep = line numbers whose first cut stays (chapter titles, silences). Returns a report."""
    starts = sorted(w[3] for w in words); rep = []
    for a, b in zip(shots, shots[1:]):
        t = b['t0']
        if abs(a['t1'] - t) > 1e-6 or (a['line'] != b['line'] and b['line'] in keep): continue
        i = bisect.bisect_left(starts, t - 0.001); word = starts[i] if i < len(starts) else None
        if word is None or word - t > 0.2: continue  # not tied to a word
        s0, s1 = voice.silence_before(word); lo, hi = max(t - window, min(t, s0)), min(t + window, max(t, min(word, s1)))
        lo = max(lo, a['t0'] + min(0.8, t - a['t0'])); hi = min(hi, b['t1'] - min(0.8, b['t1'] - t))
        x = nearest(ts, t, lo, hi); near = nearest(ts, t, t - window, t + window)
        rep.append(dict(line=b['line'], t=t, word=word, new=x, beat=near))
        if x is not None: a['t1'] = b['t0'] = x
    return rep
