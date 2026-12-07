"""Channel profile: everything channel-specific (name, look, voice, prompts, skills, style, thumbnail, radar...).

channels/<id>/profile.json + prompts/*.md + rules.md. The active channel is, in order:
  the episode's config "channel", env BOO_CHANNEL, channels/active.txt, else the only folder in channels/.
The engine never hard-codes channel texts: it asks this module."""
import json, os, shutil
from common import HOME, ROOT, lib

CHANNELS = os.path.join(HOME, 'channels')
_CACHE = {}


def active_id(ch=None):
    if ch: return ch
    if os.environ.get('BOO_CHANNEL'): return os.environ['BOO_CHANNEL']
    p = os.path.join(CHANNELS, 'active.txt')
    if os.path.exists(p):
        s = open(p, encoding='utf-8').read().strip()
        if s: return s
    ds = [d for d in os.listdir(CHANNELS) if os.path.isfile(os.path.join(CHANNELS, d, 'profile.json'))] if os.path.isdir(CHANNELS) else []
    if len(ds) == 1: return ds[0]
    raise SystemExit(f'no active channel in {CHANNELS}: run "delta init" (new workspace), or write a channel folder name in channels/active.txt')


def ch_dir(ch=None):
    return os.path.join(CHANNELS, active_id(ch))


def load(ch=None, fresh=False):
    cid = active_id(ch)
    if fresh or cid not in _CACHE:
        p = os.path.join(CHANNELS, cid, 'profile.json')
        if not os.path.exists(p): raise SystemExit(f'channel profile missing: {p}')
        _CACHE[cid] = json.load(open(p, encoding='utf-8'))
    return _CACHE[cid]


def for_ep(ep):
    """Profile of an episode (its config "channel", else the active one)."""
    return load(ep.get('channel') if ep is not None else None)


def save(prof, ch=None):
    """Write profile.json (backup profile.bak.json first)."""
    cid = active_id(ch or prof.get('id')); p = os.path.join(CHANNELS, cid, 'profile.json')
    if os.path.exists(p): shutil.copy2(p, p.replace('.json', '.bak.json'))
    json.dump(prof, open(p, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    _CACHE[cid] = prof


def path(rel, ch=None):
    """A path of the profile: absolute stays, 'lib:x' -> library/x, 'engine:x' -> the engine's own folder, else relative to the channel folder."""
    if not rel: return rel
    if rel.startswith('lib:'): return lib(rel[4:])
    if rel.startswith('engine:'): return os.path.join(ROOT, rel[7:])
    return rel if os.path.isabs(rel) else os.path.normpath(os.path.join(ch_dir(ch), rel))


def get(key, default=None, ch=None):
    """Dotted lookup: get('voice.style')."""
    cur = load(ch)
    for k in key.split('.'):
        if not isinstance(cur, dict) or k not in cur: return default
        cur = cur[k]
    return cur


def option(ep, section, **defaults):
    """A switch section: defaults < channel profile < episode config."""
    ch = ep.get('channel') if ep is not None else None
    return {**defaults, **(get(section, {}, ch) or {}), **((ep.get(section) if ep is not None else None) or {})}


def prompt_path(name, ch=None):
    return os.path.join(path(get('prompts', 'prompts', ch), ch), name)


def prompt(name, ch=None, **kw):
    """prompts/<name> with {{KEY}} replaced."""
    s = open(prompt_path(name, ch), encoding='utf-8').read()
    for k, v in kw.items(): s = s.replace('{{' + k + '}}', str(v))
    return s


def text_file(key, ch=None):
    p = path(get(key, None, ch), ch)
    return open(p, encoding='utf-8').read() if p and os.path.exists(p) else ''


def skill(name, ch=None):
    p = os.path.join(path(get('script.skills_dir', '../../skills', ch), ch), name, 'SKILL.md')
    return open(p, encoding='utf-8').read() if os.path.exists(p) else ''
