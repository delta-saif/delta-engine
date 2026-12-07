"""Runs in tools/py: music_beats.py out.json file1 file2 ...   -> {file: {bpm, beats, strength, loud, attack, dur}} (seconds)
beats: the beats found by librosa that have an audible sound on them (all_beats: how many there are in total); strength: how much louder the sound changes on the beats than between them (about 1 = no audible pulse);
loud: the clearest loud moments; attack: first strong hit of the file (for sound effects)."""
import json, sys
import librosa, numpy as np
res = {}
for f in sys.argv[2:]:
    y, sr = librosa.load(f, sr=22050, mono=True); hop = 256
    if len(y) < 2048: continue
    on = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop); T = lambda k: librosa.frames_to_time(k, sr=sr, hop_length=hop)
    top = float(np.max(on)) or 1.0
    bt = np.array([], int); bpm = 0.0; strength = 0.0
    if len(y) > 8 * sr:
        t, bt = librosa.beat.beat_track(onset_envelope=on, sr=sr, hop_length=hop, trim=False); bpm = float(np.atleast_1d(t)[0])
        if len(bt): strength = float(np.mean([on[max(0, b - 2):b + 3].max() for b in bt]) / (np.mean([on[k:k + 5].max() for k in range(0, len(on) - 5, 5)]) + 1e-9))
    heard = [b for b in bt if on[max(0, b - 3):b + 4].max() > on.mean() + 0.5 * on.std()]  # beats with a sound on them
    pk = librosa.util.peak_pick(on, pre_max=20, post_max=20, pre_avg=86, post_avg=86, delta=float(on.std() * 1.5), wait=40)
    strong = np.where(on > 0.5 * top)[0]; a = int(strong[0]) if len(strong) else 0
    res[f] = dict(bpm=round(bpm, 1), strength=round(strength, 2), all_beats=len(bt), beats=[round(float(x), 3) for x in T(np.array(heard, int))], loud=[round(float(x), 3) for x in T(pk)], attack=round(float(T(a)), 3), dur=round(len(y) / sr, 3))
json.dump(res, open(sys.argv[1], 'w'))
