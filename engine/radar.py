"""delta radar: latest long videos of the channels in channels.json, flag outliers (>= 3x the channel average of its other recent videos).
channels.json: [{"handle": "@SomeChannel"}, {"id": "UC..."}]   -> radar/outliers.csv (all videos with their ratio, sorted)."""
import csv, json, os, re, statistics, urllib.parse, urllib.request
from common import HOME, load_env

API = 'https://www.googleapis.com/youtube/v3/'


def _get(path, **q):
    load_env(); key = os.environ.get('YOUTUBE_API_KEY')
    if not key: raise SystemExit('YOUTUBE_API_KEY missing in .env')
    q['key'] = key
    with urllib.request.urlopen(API + path + '?' + urllib.parse.urlencode(q), timeout=30) as r:
        return json.load(r)


def _secs(iso):
    m = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', iso or '')
    return sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else 0


SHOT_COLS = ['cuts', 'avg_shot_s', 'cuts_per_min']


def radar(n=15, min_minutes=4, log=print, channels=None, out=None, shots=0):
    """shots=N: also measure the editing (cuts, average shot) of the N best videos."""
    import channel
    cp = channels or channel.path(channel.get('radar.channels', 'radar_channels.json'))
    if not os.path.exists(cp):
        json.dump([], open(cp, 'w'), indent=1)
        raise SystemExit(f'the radar channel list was empty: add channels like [{{"handle": "@ChannelName"}}] to {cp}')
    chans = json.load(open(cp, encoding='utf-8'))
    rows = []
    for c in chans:
        q = {'forHandle': c['handle']} if c.get('handle') else {'id': c['id']}
        ch = _get('channels', part='contentDetails,snippet', **q).get('items', [])
        if not ch: log(f'radar: channel not found {c}'); continue
        ch = ch[0]; name = ch['snippet']['title']; up = ch['contentDetails']['relatedPlaylists']['uploads']
        ids = [i['contentDetails']['videoId'] for i in _get('playlistItems', part='contentDetails', playlistId=up, maxResults=min(50, n * 2))['items']]
        vids = _get('videos', part='snippet,statistics,contentDetails', id=','.join(ids))['items']
        vids = [v for v in vids if _secs(v['contentDetails']['duration']) >= min_minutes * 60][:n]  # long videos only
        views = [int(v['statistics'].get('viewCount', 0)) for v in vids]
        for k, v in enumerate(vids):
            others = views[:k] + views[k + 1:k + 11]
            avg = statistics.mean(others) if others else 0
            rows.append({'channel': name, 'title': v['snippet']['title'], 'views': views[k], 'avg': int(avg),
                         'ratio': round(views[k] / avg, 2) if avg else 0, 'published': v['snippet']['publishedAt'][:10],
                         'url': 'https://youtu.be/' + v['id']})
        log(f'radar: {name}: {len(vids)} long videos, outliers: {sum(1 for r in rows if r["channel"] == name and r["ratio"] >= 3)}')
    rows.sort(key=lambda r: -r['ratio'])
    os.makedirs(os.path.join(HOME, 'radar'), exist_ok=True)
    p = out or channel.path(channel.get('radar.out', '../../radar/outliers.csv'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    old = {}
    if os.path.exists(p):
        with open(p, newline='', encoding='utf-8') as f: old = {r['url']: r for r in csv.DictReader(f)}
    for k, r in enumerate(rows):
        o = old.get(r['url'], {}); r.update({c: o.get(c) or '' for c in SHOT_COLS})  # keep what was measured before
        if k < shots and not r['cuts']:
            try:
                import shots as S
                m = S.shots(r['url'], log); r.update({c: m[c] for c in SHOT_COLS}); log(f"radar: {r['title'][:50]}: {m['cuts']} cuts, average shot {m['avg_shot_s']} s")
            except (Exception, SystemExit) as e: log(f"radar: editing of {r['url']} not measured: {e}")
    with open(p, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['channel', 'title', 'views', 'avg', 'ratio', 'published', 'url'] + SHOT_COLS); w.writeheader(); w.writerows(rows)
    log(f'radar: {len(rows)} videos, {sum(1 for r in rows if r["ratio"] >= 3)} outliers (>= 3x) -> {p}')
    return p
