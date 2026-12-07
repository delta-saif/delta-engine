"""delta compare A.json B.json: compare two CapCut drafts (segments per track, timing, captions, sfx)."""
import json, sys
from collections import Counter


def load(p):
    return json.load(open(p, encoding='utf-8'))


def summary(d):
    mats = {}
    for k in ('videos', 'audios', 'texts'):
        for m in d['materials'].get(k, []):
            mats[m['id']] = m.get('path') or json.loads(m.get('content', '{}')).get('text', '')
    tr = {}
    for t in d['tracks']:
        nm = t.get('name') or t['type']
        tr[nm] = [(s['target_timerange']['start'], s['target_timerange']['duration'], mats.get(s['material_id'], '').replace('\\', '/').rsplit('/', 1)[-1],
                   round(s.get('volume', 1.0), 3)) for s in t['segments']]
    return d['duration'], tr


def compare(a, b, tol_us=34000):  # 1 frame at 30 fps: CapCut snaps times to frames when it re-saves a draft
    da, ta = summary(load(a)); db, tb = summary(load(b))
    print(f'duration  A {da / 1e6:.3f}s  B {db / 1e6:.3f}s')
    names = list(dict.fromkeys(list(ta) + list(tb)))
    ok_all = True
    print(f'{"track":10} {"A":>5} {"B":>5}  same-timing  same-media')
    for n in names:
        A, B = ta.get(n, []), tb.get(n, [])
        if not A and not B:
            continue
        sa = sorted(A); sb = sorted(B)
        tm = sum(1 for x, y in zip(sa, sb) if abs(x[0] - y[0]) <= tol_us and abs(x[1] - y[1]) <= tol_us)
        md = sum((Counter(x[2] for x in A) & Counter(x[2] for x in B)).values())
        ok = len(A) == len(B) == tm == md
        ok_all &= ok
        print(f'{n:10} {len(A):5} {len(B):5}  {tm:11}  {md:10}  {"OK" if ok else "DIFF"}')
    print('RESULT:', 'IDENTICAL (within 1 frame)' if ok_all else 'DIFFERENCES (see DIFF rows)')
    return ok_all


if __name__ == '__main__':
    compare(sys.argv[1], sys.argv[2])
