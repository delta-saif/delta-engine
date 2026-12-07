"""Sounds of an episode, from three places (searched in this order):
  1. the workspace library (library/sfx)
  2. your own folders ("delta library add FOLDER"): the files stay where they are, sub-folders included
  3. Freesound (optional, FREESOUND_API_KEY in .env): only CC0 sounds, cached in library/freesound with author, license and link

  delta sounds epXX                      fetch every sound the scenes ask for that is not on this PC yet
  delta sounds --search "door creak"     look in the library and on Freesound
Freesound gives previews (about 192 kbps ogg) to a simple key; the engine converts them to WAV for CapCut."""
import json, os, re, time, urllib.error, urllib.parse, urllib.request
from common import LIB, Episode, load_env

EXT = ('.mp3', '.wav', '.m4a', '.flac', '.ogg')
CACHE = os.path.join(LIB, 'freesound'); CREDITS = os.path.join(CACHE, 'credits.json'); FOLDERS = os.path.join(LIB, 'folders.json')
API = 'https://freesound.org/apiv2/'; CC0 = 'Creative Commons 0'
_INDEX = {}


def _j(p, d):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError): return d


def _save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(d, f, indent=1, ensure_ascii=False)
    os.replace(p + '.tmp', p)


# ---------------------------------------------------------------- your own folders
def folders():
    return _j(FOLDERS, [])


def set_folder(path, on=True, log=print):
    path = os.path.abspath(path); fs = [f for f in folders() if os.path.normcase(f) != os.path.normcase(path)]
    if on:
        if not os.path.isdir(path): raise SystemExit(f'folder not found: {path}')
        fs.append(path)
    _save(FOLDERS, fs); _INDEX.clear()
    log('your sound folders: ' + (', '.join(f'{f} ({len(index(f))} sounds)' for f in fs) or 'none'))


def index(d):
    """{name: file} of one folder, sub-folders included."""
    if d not in _INDEX:
        out = {}
        for b, dirs, files in os.walk(d):
            dirs.sort()
            for f in sorted(files):
                n, e = os.path.splitext(f)
                if e.lower() in EXT and '.part' not in n: out.setdefault(n, os.path.join(b, f).replace('\\', '/'))
        _INDEX[d] = out
    return _INDEX[d]


def find(name, dirs):
    for d in dirs:
        p = index(d).get(name) if os.path.isdir(d) else None
        if p: return p
    return None


def slug(s):
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')[:60]


# ---------------------------------------------------------------- Freesound
def key():
    load_env(); return (os.environ.get('FREESOUND_API_KEY') or '').strip()


def _get(path, **q):
    r = urllib.request.Request(API + path + '?' + urllib.parse.urlencode(q), headers={'Authorization': 'Token ' + key(), 'User-Agent': 'delta-engine'})
    for k in range(3):
        try:
            with urllib.request.urlopen(r, timeout=30) as x: return json.load(x)
        except urllib.error.HTTPError as e:
            if e.code == 429 and k < 2 and 'day' not in e.read().decode('utf-8', 'replace').lower(): time.sleep(20); continue
            raise SystemExit({401: 'Freesound refused the key: check FREESOUND_API_KEY in .env', 429: 'Freesound: the limit of free requests is reached, try again later'}.get(e.code, f'Freesound error {e.code}'))
        except OSError as e: raise SystemExit(f'Freesound cannot be reached: {e}')


def is_cc0(lic):
    return lic == CC0 or 'creativecommons.org/publicdomain/zero/' in (lic or '')


def search(q, n=15, longest=30):
    """CC0 sounds only. The license is checked twice: in the request, and on every result."""
    if not key(): raise SystemExit('Freesound is off: put FREESOUND_API_KEY in .env (free key: https://freesound.org/apiv2/apply)')
    r = _get('search/', query=q, filter=f'license:"{CC0}" duration:[0.2 TO {longest}]', sort='score', page_size=n, fields='id,name,username,license,duration,url,previews')
    return [x for x in r.get('results', []) if is_cc0(x.get('license'))]


def fetch(x, name, query=''):
    """One result -> library/freesound/<name>.wav + its credit."""
    if not is_cc0(x.get('license')): raise SystemExit('only CC0 sounds are downloaded')
    u = x['previews']['preview-hq-ogg']; a = urllib.parse.urlsplit(u)
    if a.scheme != 'https' or not re.search(r'(^|\.)freesound\.org$', a.hostname or ''): raise SystemExit('unexpected download address')
    import toolbox as T
    name = slug(name) or f'sound_{x["id"]}'; os.makedirs(CACHE, exist_ok=True); ogg, tmp, out = (os.path.join(CACHE, name + e) for e in ('.part.ogg', '.part.wav', '.wav'))
    with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'delta-engine'}), timeout=60) as r, open(ogg, 'wb') as f: f.write(r.read(50 << 20))
    ok, e = T.run([T.which('ffmpeg') or 'ffmpeg', '-y', '-v', 'error', '-i', ogg, '-ar', '48000', '-c:a', 'pcm_s16le', tmp]); os.remove(ogg)
    if not ok: raise SystemExit('ffmpeg could not convert the sound: ' + e[-200:])
    os.replace(tmp, out); c = _j(CREDITS, {})
    c[name] = dict(id=x['id'], title=x['name'], author=x['username'], license=CC0, url=x['url'], query=query, quality='preview', at=time.strftime('%Y-%m-%d'))
    _save(CREDITS, c); _INDEX.pop(CACHE, None); return out


# ---------------------------------------------------------------- an episode
def wanted(ep):
    return list(dict.fromkeys(x[0] for s in _j(ep.path(ep.get('scenes', 'scenes.json')), []) for x in s.get('sfx', []) if x[0] != 'silence'))


def get_all(ep_id, log=print):
    """Returns the sounds still missing. A missing sound never stops a build: the shot is just silent."""
    ep = Episode(ep_id); miss = [n for n in wanted(ep) if not ep.sfx(n)]
    if not miss: log('sounds: all on this PC'); return []
    if not key(): log(f'sounds: {len(miss)} not in the library and Freesound is off: {", ".join(miss[:12])}'); return miss
    left = []
    for k, n in enumerate(miss):
        try:
            r = search(n.replace('_', ' '), 5)
            if not r: left.append(n); log(f'sounds: nothing CC0 for "{n}"'); continue
            fetch(r[0], n, n); log(f'sounds: {n} = "{r[0]["name"]}" by {r[0]["username"]} (CC0)')
        except (SystemExit, OSError) as e:
            log(f'sounds: {e}'); left.append(n)
            if 'limit' in str(e) or 'key' in str(e): left += miss[k + 1:]; break
    return left


def credits(ep):
    """Lines for the Freesound sounds this episode uses (CC0 needs no credit; saying thanks is fair)."""
    c = _j(CREDITS, {}); here = os.path.normcase(os.path.abspath(CACHE))
    return [f'{c[n]["title"]} by {c[n]["author"]} (CC0): {c[n]["url"]}' for n in wanted(ep) if n in c and os.path.normcase(os.path.dirname(os.path.abspath(ep.sfx(n) or 'x'))) == here]


def local(q=''):
    """[(name, file, where)] of every sound on this PC that has all the words."""
    words = [w for w in slug(q).split('_') if w]
    return [(n, p, w) for d, w in [(os.path.join(LIB, 'sfx'), 'library')] + [(f, f) for f in folders()] + [(CACHE, 'freesound')] if os.path.isdir(d)
            for n, p in index(d).items() if all(x in slug(n) for x in words)]


def show_search(q, log=print):
    hits = local(q); log(f'on this PC: {len(hits)}')
    for n, p, w in hits[:30]: log(f'  {n}   {p}')
    if not key(): log('Freesound is off (no FREESOUND_API_KEY in .env)'); return
    r = search(q); log(f'Freesound (CC0): {len(r)}')
    for x in r: log(f'  {x["name"]}  {x["duration"]:.1f}s  by {x["username"]}  {x["url"]}')
