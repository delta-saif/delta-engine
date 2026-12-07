"""delta shots <video file or link> [--out folder]: cut count, average shot length and cuts per minute of a (competitor) video -> shots.json.
Use the rea-video output folder as --out to put it next to a full breakdown. A link is fetched small (360p, no sound) into a temporary folder and not kept.

Switch (channel profile): "shots": {"method": "scenedetect" | "ffmpeg", "threshold": 10}. ffmpeg = simple fallback."""
import json, os, re, statistics, tempfile
import toolbox as T

THRESHOLD = 10  # measured on EP02 pictures with camera moves (normal value: 15)


def _ffmpeg(video):
    ok, e = T.run([T.which('ffmpeg'), '-hide_banner', '-i', video, '-vf', "select='gt(scene,0.2)',showinfo", '-an', '-f', 'null', '-'], timeout=3600)
    if not ok: raise RuntimeError('ffmpeg: ' + e[-200:])
    d = re.search(r'Duration: (\d+):(\d+):([\d.]+)', e); h, m, s = d.groups()
    return dict(cuts=[float(x) for x in re.findall(r'showinfo.*?pts_time:([\d.]+)', e)], duration=int(h) * 3600 + int(m) * 60 + float(s), method='ffmpeg')


def detect(video, log=print):
    import channel
    o = channel.option(None, 'shots', method='scenedetect', threshold=THRESHOLD); r = None
    if o['method'] == 'scenedetect':
        py = T.extra_python(); e = 'PySceneDetect is not installed (setup --only scenedetect)'
        if py:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
                out = os.path.join(t, 'c.json'); ok, e = T.run([py, os.path.join(T.ROOT, 'engine', 'workers', 'find_cuts.py'), video, out, str(o['threshold'] or THRESHOLD)], timeout=3600)
                if ok and os.path.isfile(out): r = json.load(open(out))
        if r is None: log('shots: ffmpeg used instead: ' + (e.splitlines() or ['?'])[-1][:200])
    r = r or _ffmpeg(video); ed = [0] + r['cuts'] + [r['duration']]; ln = [b - a for a, b in zip(ed, ed[1:])]; mins = max(r['duration'] / 60, 1e-6)
    return dict(method=r['method'], duration_s=round(r['duration'], 1), cuts=len(r['cuts']), avg_shot_s=round(statistics.mean(ln), 2), median_shot_s=round(statistics.median(ln), 2),
                longest_shot_s=round(max(ln), 1), cuts_per_min=round(len(r['cuts']) / mins, 1), first_30s_cuts=sum(c <= 30 for c in r['cuts']),
                per_minute=[sum(k * 60 <= c < (k + 1) * 60 for c in r['cuts']) for k in range(int(mins) + 1)], cut_times=r['cuts'])


def shots(src, log=print):
    if not re.match(r'https?://', src):
        if not os.path.isfile(src): raise SystemExit('video not found: ' + src)
        return detect(src, log)
    y = T.which('yt-dlp')
    if not y: raise SystemExit('yt-dlp is missing (setup --only yt-dlp)')
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        ok, e = T.run([y, '--no-playlist', '--max-filesize', '500M', '--js-runtimes', 'node', '-f', 'bv[height<=360][vcodec^=avc]/bv[height<=360]/b[height<=360]/wv', '-o', os.path.join(t, 'v.%(ext)s'), '--', src], timeout=3600)
        f = [os.path.join(t, n) for n in os.listdir(t) if not n.endswith('.part')]
        if not f: raise RuntimeError('yt-dlp: ' + (e.splitlines() or ['no file'])[-1][:250])
        return dict(source=src, **detect(f[0], log))


def main(src, out=None):
    r = shots(src)
    print(f"{r['cuts']} cuts in {r['duration_s']:.0f} s  |  average shot {r['avg_shot_s']} s (median {r['median_shot_s']}, longest {r['longest_shot_s']})  |  {r['cuts_per_min']} cuts per minute, {r['first_30s_cuts']} in the first 30 s  [{r['method']}]")
    if out:
        os.makedirs(out, exist_ok=True); p = os.path.join(out, 'shots.json'); json.dump(r, open(p, 'w', encoding='utf-8'), indent=1); print('saved', p)
    return r
