"""Shared helpers: paths, episode config, media lookup, timing data."""
import json, os, re

from home import HOME, ROOT  # ROOT = the code, HOME = the user's workspace
LIB = os.path.join(HOME, 'library')
EPISODES = os.path.join(HOME, 'episodes')
US = 1_000_000


def us(t):
    return int(round(t * US))


def load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(HOME, '.env'))
    except ImportError:
        pass


def lib(rel):
    """library/<rel> of the workspace, else the one that comes with the engine."""
    p = os.path.join(LIB, rel); q = os.path.join(ROOT, 'engine', 'assets', rel)
    return q if not os.path.exists(p) and os.path.exists(q) else p


def norm_word(w):
    return re.sub(r"[^a-z0-9]", '', w.lower())


class Episode:
    """One episode folder: episodes/<id>/config.json + scenes.json + vo/ + images/ + build/."""

    def __init__(self, ep_id):
        self.id = ep_id
        self.dir = os.path.join(EPISODES, ep_id)
        p = os.path.join(self.dir, 'config.json')
        if not os.path.exists(p):
            raise SystemExit(f'no config: {p}')
        self.cfg = json.load(open(p, encoding='utf-8'))

    def path(self, rel):
        """Resolve a config path: absolute stays, 'lib:x' -> library/x, else relative to the episode folder."""
        if rel is None:
            return None
        if rel.startswith('lib:'):
            return lib(rel[4:])
        return rel if os.path.isabs(rel) else os.path.join(self.dir, rel)

    def get(self, key, default=None):
        return self.cfg.get(key, default)

    def json(self, rel):
        return json.load(open(self.path(rel), encoding='utf-8'))

    # ---- script lines (one VO line = one non-empty line of script.txt)
    def lines(self):
        txt = open(self.path(self.get('script', 'script.txt')), encoding='utf-8').read()
        return [l.strip() for l in txt.replace('\r', '').split('\n') if l.strip()]

    # ---- media lookup
    def media_dirs(self):
        return [self.path(d) for d in self.get('media_dirs', ['images/sc', 'images/bg', 'images/cut', 'images/ov', 'images/ui', 'lib:ui', 'lib:ov', 'lib:mascot'])]

    def img(self, name, _cache={}):
        key = (self.id, name)
        if key not in _cache:
            _cache[key] = None
            for d in self.media_dirs():
                for ext in ('.jpg', '.png'):
                    p = os.path.join(d, name + ext)
                    if os.path.exists(p):
                        _cache[key] = p.replace('\\', '/')
                        break
                if _cache[key]:
                    break
        return _cache[key]

    def sfx_dirs(self):
        import sounds
        return [self.path(d) for d in self.get('sfx_dirs', ['lib:sfx'])] + [os.path.join(LIB, 'music')] + sounds.folders() + [sounds.CACHE]

    def sfx(self, name):
        import sounds
        return sounds.find(name, self.sfx_dirs())
