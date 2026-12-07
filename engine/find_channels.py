"""Channels like mine: search YouTube for videos of the niche, count which channels come back most.
One search costs 100 of the 10,000 free YouTube units a day; at most 5 searches per run."""
import datetime, json
import channel
from radar import _get

DEFAULT = ['explained documentary']


def words(ch=None):
    return channel.get('radar.search', None, ch) or DEFAULT


def find(queries=None, log=print, keep=25):
    queries = [q.strip()[:80] for q in (queries or words()) if q.strip()][:5]
    have = {str(c.get('handle') or c.get('id')).lower() for c in json.load(open(channel.path(channel.get('radar.channels', 'radar_channels.json')), encoding='utf-8'))}
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=540)).strftime('%Y-%m-%dT00:00:00Z'); hits = {}
    for q in queries:
        for size in ('medium', 'long')[:1 if len(queries) > 2 else 2]:  # 4-20 min, over 20 min
            r = _get('search', part='snippet', type='video', q=q, maxResults=50, videoDuration=size, order='relevance', relevanceLanguage=channel.get('language', 'en'), publishedAfter=since)
            log(f'find: "{q}": {len(r.get("items", []))} videos')
            for i in r.get('items', []):
                h = hits.setdefault(i['snippet']['channelId'], {'n': 0, 'queries': set(), 'videos': []}); h['n'] += 1; h['queries'].add(q); h['videos'].append(i['id']['videoId'])
    ids = sorted(hits, key=lambda c: (-len(hits[c]['queries']), -hits[c]['n']))[:100]; out = []
    for k in range(0, len(ids), 50):
        for c in _get('channels', part='snippet,statistics', id=','.join(ids[k:k + 50]), maxResults=50).get('items', []):
            s, st, h = c['snippet'], c['statistics'], hits[c['id']]; ref = s.get('customUrl') or c['id']
            if {ref.lower(), c['id'].lower()} & have or s['title'].lower() == str(channel.get('name', '')).lower(): continue
            subs, n = int(st.get('subscriberCount', 0)), int(st.get('videoCount', 0) or 0)
            if subs < 1000 or n < 5 or n > 3000: continue  # too new to compare, or a TV / clip channel
            out.append({'ref': ref, 'name': s['title'], 'subs': subs, 'videos': n, 'avg_views': int(st.get('viewCount', 0)) // n, 'matches': h['n'], 'queries': len(h['queries']), 'sample': h['videos'][0], 'url': 'https://www.youtube.com/channel/' + c['id']})
    out.sort(key=lambda c: (-c['queries'], -c['matches'], -c['subs'])); out = out[:keep]
    if out:
        t = {v['id']: v['snippet']['title'] for v in _get('videos', part='snippet', id=','.join(c['sample'] for c in out)).get('items', [])}
        for c in out: c['sample'] = t.get(c['sample'], '')
    return out
