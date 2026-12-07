"""delta meta epXX: title, description with chapters, and tags of an episode (no AI: made from the script, the timings and the config).

A finished text wins: config "finished": {"metadata": "file.txt"} (sections TITLE / DESCRIPTION / CHAPTERS / TAGS), or pack/metadata.json."""
import json, os, re
from common import Episode


def _clock(s):
    s = int(s); return f'{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}' if s >= 3600 else f'{s // 60}:{s % 60:02d}'


def _nice(n):
    return n if re.search(r'\d', n) else n.title()


def parse(txt):
    """The metadata text file made by hand for EP01."""
    txt = txt.replace('\r', '')
    def part(a, b):
        m = re.search(rf'^{a}[^\n]*\n(?:-+\n)?(.*?)(?=^(?:{b})|\Z)', txt, re.S | re.M); return m.group(1).strip() if m else ''
    titles = re.findall(r'^\d\)\s*(.+)$', part('TITLE', 'DESCRIPTION'), re.M)
    best = next((t for t in titles if 'recommended' in t), titles[0] if titles else '')
    return {'title': re.sub(r'\s*<-.*', '', best).strip(), 'titles': [re.sub(r'\s*<-.*', '', t).strip() for t in titles], 'description': part('DESCRIPTION', 'TAGS|CATEGORY'),
            'chapters': part('CHAPTERS', 'SOURCES|#|TAGS|CATEGORY'), 'tags': part('TAGS', 'CATEGORY').replace('\n', ' ')}


def chapters(ep):
    """Lines like "0:31 1. Bloody Mary" from the voice timings."""
    g, names = ep.get('chapters_grid') or {}, ep.get('chapter_names') or {}
    try: st = json.load(open(ep.path(ep.get('starts', 'vo/starts.json')), encoding='utf-8'))
    except (OSError, ValueError): return ''
    out = [(0, 'Intro')] + [(st[int(i)], f"{k}. {_nice(names.get(str(k), ''))}") for i, k in sorted(g.items(), key=lambda x: int(x[0])) if int(i) < len(st)]
    return '\n'.join(f'{_clock(t)} {n}' for t, n in out) if len(out) > 1 else ''


def credits(ep):
    """Credit lines that must stay in the description."""
    import sounds
    scp = [n for _, n in sorted((ep.get('chapter_names') or {}).items(), key=lambda x: int(x[0])) if re.match(r'SCP-\d+$', str(n), re.I)]; out = []
    if scp: out = ['Based on the SCP Wiki (CC BY-SA 3.0). Authors are listed on each page:'] + [f'{n.upper()}: https://scp-wiki.wikidot.com/{n.lower()}' for n in scp] + ['This video text is shared under the same license: https://creativecommons.org/licenses/by-sa/3.0/']
    s = sounds.credits(ep)
    return out + (['Sounds from freesound.org:'] + s if s else [])


def metadata(ep):
    f = (ep.get('finished') or {}).get('metadata')
    if f and os.path.exists(ep.path(f)): return {**parse(open(ep.path(f), encoding='utf-8').read()), 'source': 'your file'}
    p = os.path.join(ep.dir, 'pack', 'metadata.json')
    if os.path.exists(p): return {**json.load(open(p, encoding='utf-8')), 'source': 'your file'}
    return draft(ep)


def draft(ep):
    title = ep.get('title') or ep.get('topic') or ep.id; names = [_nice(n) for _, n in sorted((ep.get('chapter_names') or {}).items(), key=lambda x: int(x[0]))]
    try: hook = ' '.join(ep.lines()[:2])
    except Exception: hook = ''
    ch = chapters(ep)
    d = [hook, f"{title}: {', '.join(names[:-1])} and {names[-1]}." if len(names) > 1 else '', 'CHAPTERS\n' + ch if ch else '']
    c = credits(ep)
    if c: d.append('CREDITS\n' + '\n'.join(c))
    d.append('Illustrations created with AI tools and animated in editing.')
    import channel
    tags = [title.lower()] + [x for n in names for x in (n.lower(), n.lower() + ' explained')] + [str(channel.get('name', '', ep.get('channel'))).lower()]; keep = []
    for t in dict.fromkeys(t for t in tags if t):
        if len(', '.join(keep + [t])) < 490: keep.append(t)
    return {'title': title, 'titles': [title], 'description': '\n\n'.join(x for x in d if x), 'chapters': ch, 'tags': ', '.join(keep), 'source': 'draft made from the script and the timings'}


def main(ep_id):
    m = metadata(Episode(ep_id)); print(f"TITLE\n{m['title']}\n\nDESCRIPTION\n{m['description']}\n\nTAGS\n{m['tags']}\n\n({m['source']})")
