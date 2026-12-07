"""Checkpoints: the engine proposes options, stops, the owner picks, the choice goes to decisions.json, the run resumes.

Files of an episode:
  checkpoints/<name>.json  the options of one checkpoint (made once, kept)
  pending.json             the checkpoint waiting for a pick (deleted after the pick)
  decisions.json           every pick: {name: {choice, value, label, at}}  (characters: {ID: {...}})
Pick: delta pick epXX <name> N   (characters: delta pick epXX characters ID=N ...)
--auto takes option 1 everywhere."""
import json, os, shutil, time
from common import Episode
import channel as CH

NAMES = ['idea', 'title', 'script', 'voice', 'characters', 'thumbnail']


# ---------------------------------------------------------------- storage
def _p(ep, *a): return os.path.join(ep.dir, *a)


def load_dec(ep):
    p = _p(ep, 'decisions.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def save_dec(ep, d):
    json.dump(d, open(_p(ep, 'decisions.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


def save_cfg(ep):
    p = _p(ep, 'config.json'); b = _p(ep, 'config.bak.json')
    if os.path.exists(p) and not os.path.exists(b): shutil.copy2(p, b)
    json.dump(ep.cfg, open(p, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


def options(ep, name):
    p = _p(ep, 'checkpoints', name + '.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def save_options(ep, name, opts, note=''):
    os.makedirs(_p(ep, 'checkpoints'), exist_ok=True)
    for k, o in enumerate(opts, 1): o['n'] = k
    json.dump({'name': name, 'note': note, 'options': opts}, open(_p(ep, 'checkpoints', name + '.json'), 'w', encoding='utf-8'),
              indent=1, ensure_ascii=False)


def set_pending(ep, name, how, extra=None):
    d = {'checkpoint': name, 'episode': ep.id, 'how': how}
    d.update(extra or {})
    json.dump(d, open(_p(ep, 'pending.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


def clear_pending(ep, name):
    p = _p(ep, 'pending.json')
    if os.path.exists(p) and json.load(open(p, encoding='utf-8')).get('checkpoint') == name: os.remove(p)


def show(ep, name, log=print):
    o = options(ep, name)
    log(f'\n=== CHECKPOINT {name.upper()} ({ep.id}) ===')
    if o.get('note'): log(o['note'])
    for x in o['options']:
        log(f'  {x["n"]}. {x["label"]}' + (f'   [{x["file"]}]' if x.get('file') else ''))
    log(f'Pick with:  delta pick {ep.id} {name} N      then:  delta run {ep.id}')


# ---------------------------------------------------------------- generic checkpoint
def CHANNEL(ch=None):  # channel-level settings shared by every episode (the voice) live in the channel profile
    return os.path.join(CH.ch_dir(ch), 'profile.json')


def load_channel(ch=None):
    """{'voice': {backend: voice}} from the profile key "channel_voice"."""
    return {'voice': dict(CH.load(ch, fresh=True).get('channel_voice', {}))}


def save_channel(c, ch=None):
    prof = CH.load(ch, fresh=True); prof['channel_voice'] = c.get('voice', {}); CH.save(prof, ch)


def channel_voice(ep, log, new_voice=False):
    """The channel voice is picked once: later episodes use it and skip the samples, unless --new-voice."""
    from voice import backend
    b = backend(ep); d = load_dec(ep)
    if new_voice:
        if d.get('voice', {}).get('source') == 'channel':
            d.pop('voice'); save_dec(ep, d)
        return False
    if 'voice' in d: return True
    v = load_channel(ep.get('channel')).get('voice', {}).get(b)
    if not v: return False
    ep.cfg.setdefault('voice', {})['local_voice' if b == 'local' else 'voice'] = v; save_cfg(ep)
    d['voice'] = {'choice': 0, 'value': v, 'label': f'channel voice ({b})', 'source': 'channel', 'at': time.strftime('%Y-%m-%d %H:%M')}
    save_dec(ep, d)
    log(f'voice: channel voice {v} ({b}), no samples needed (use --new-voice to pick again)')
    return True


def checkpoint(ep, name, auto=False, log=print, new_voice=False):
    """True = decided (continue), False = waiting for the owner (stop)."""
    if name == 'characters':
        return characters(ep, auto, log)
    if name == 'voice' and channel_voice(ep, log, new_voice): return True
    if name in load_dec(ep): return True
    if not options(ep, name):
        log(f'{name}: making options...')
        opts, note = MAKE[name](ep, log)
        if not opts: raise SystemExit(f'{name}: no options could be made')
        save_options(ep, name, opts, note)
    if auto:
        log(f'{name}: --auto takes option 1'); pick(ep.id, name, ['1'], log); return True
    show(ep, name, log); set_pending(ep, name, f'delta pick {ep.id} {name} N')
    return False


def pick(ep_id, name, args, log=print):
    ep = Episode(ep_id)
    if name == 'characters' or (name not in NAMES and '=' in name):
        from cast_pick import pick as cpick
        cpick(ep_id, [a for a in ([name] if '=' in name else []) + list(args) if '=' in a], log, anyway='--anyway' in args); return
    o = options(ep, name)
    if not o: raise SystemExit(f'no options for {name} yet: run "delta run {ep_id}" first')
    n = int(args[0]); opt = o['options'][n - 1]
    APPLY[name](ep, opt, log)
    d = load_dec(ep)
    d[name] = {'choice': n, 'value': opt.get('value'), 'label': opt['label'], 'file': opt.get('file'), 'at': time.strftime('%Y-%m-%d %H:%M')}
    save_dec(ep, d); clear_pending(ep, name)
    log(f'{name}: picked {n} -> {opt["label"][:100]}')


# ---------------------------------------------------------------- 1. idea
def make_idea(ep, log):
    import csv
    topic = ep.get('topic', '')
    ch = ep.get('channel'); p = CH.path(CH.get('radar.out', '../../radar/outliers.csv', ch), ch)
    rows = list(csv.DictReader(open(p, encoding='utf-8'))) if os.path.exists(p) else []
    rows = [r for r in rows if float(r.get('ratio', 0)) >= CH.get('radar.min_ratio', 3, ch)]
    rows.sort(key=lambda r: -float(r['ratio']))
    opts, seen = [], set()
    for r in rows:
        if r['title'].lower() in seen: continue
        seen.add(r['title'].lower())
        opts.append({'label': f'{r["title"]}  ({float(r["ratio"]):.1f}x, {r["channel"]}, {int(r["views"]):,} views)',
                     'value': r['title'], 'source': r.get('url', '')})
        if len(opts) == 5: break
    if len(opts) == 5:
        return opts, 'Proven ideas from the radar (videos at 3x or more of their channel average). Remake our way, never copy.'
    import text
    note = ('Radar has no outliers yet (run "delta radar"); ' if not opts else f'Radar has only {len(opts)} outliers; ') + 'the rest are ideas written by Claude.'
    res = text.text_json(
        CH.prompt('idea.md', ch, CHANNEL=CH.get('name', '', ch), TOPIC=f' around this topic: "{topic}"' if topic else ''),
        {'type': 'object', 'properties': {'ideas': {'type': 'array', 'items': {'type': 'object', 'properties': {
            'idea': {'type': 'string'}, 'why': {'type': 'string'}}, 'required': ['idea', 'why']}}}, 'required': ['ideas']}, 'idea', ep, log)
    for x in res['ideas']:
        if len(opts) == 5: break
        opts.append({'label': f'{x["idea"]}  ({x["why"]})', 'value': x['idea'], 'source': 'ai'})
    return opts, note


def apply_idea(ep, opt, log):
    ep.cfg['idea'] = opt['value']; save_cfg(ep)


# ---------------------------------------------------------------- 2. title
def make_title(ep, log):
    import text
    idea = ep.get('idea') or ep.get('topic') or ep.id
    ch = ep.get('channel')
    res = text.text_json(
        CH.prompt('title.md', ch, CHANNEL=CH.get('name', '', ch), IDEA=idea),
        {'type': 'object', 'properties': {'titles': {'type': 'array', 'items': {'type': 'string'}}}, 'required': ['titles']}, 'title', ep, log)
    ts, seen = [], set()
    for t in res['titles']:
        t = t.strip().strip('"')
        if len(t) < 60 and t.lower() not in seen: seen.add(t.lower()); ts.append(t)
    return [{'label': f'{t}  ({len(t)} chars)', 'value': t} for t in ts[:10]], f'Idea: {idea}'


def apply_title(ep, opt, log):
    ep.cfg['title'] = opt['value']; save_cfg(ep)


# ---------------------------------------------------------------- 3. script (Claude)
def versions(ep):
    return CH.get('script.versions', [], ep.get('channel')) or [{'v': 1, 'angle': ''}]


def _script_base(ep):
    ch = ep.get('channel'); idea = ep.get('idea') or ep.get('topic') or ep.id
    skills = ''.join(f'SKILL {n}:\n{CH.skill(n, ch)}\n\n' for n in CH.get('script.skills', [], ch))
    return CH.prompt('script_base.md', ch, CHANNEL=CH.get('name', '', ch), IDEA=idea, TITLE=ep.get('title', idea), WORDS=ep.get('script_words', 2400), RULES=CH.text_file('script.rules', ch), SKILLS=skills)


def script_brief(ep):
    """The whole script task for Claude in the chat: the outline first, then every version."""
    ch = ep.get('channel'); V = versions(ep)
    return (_script_base(ep) + 'STEP 1. ' + CH.prompt('script_outline.md', ch) + '\n\nSTEP 2. ' +
            CH.prompt('script_full.md', ch, OUTLINE='(your outline of step 1)', V=' and version '.join(str(x['v']) for x in V), ANGLE=' '.join(f'Version {x["v"]}: {x["angle"]}' for x in V)))


def script_option(v, p):
    with open(p, encoding='utf-8') as f: t = f.read()
    lines = [l for l in t.splitlines() if l.strip()]
    return {'label': f'version {v}: {len(t.split())} words, {len(lines)} lines. Starts: "{lines[0][:90]}"', 'file': p, 'value': v}


def make_script(ep, log):
    import text
    d = _p(ep, 'checkpoints', 'script'); ch = ep.get('channel'); V = versions(ep); file = lambda v: os.path.join(d, f'version_{v}.txt')
    if not text.UNATTENDED:
        have = [x['v'] for x in V if os.path.exists(file(x['v']))]
        if not have: raise text.needs('script', ep.id)
        return [script_option(v, file(v)) for v in have], 'Written by Claude.'
    os.makedirs(d, exist_ok=True); base = _script_base(ep); op = os.path.join(d, 'outline.md')
    if not os.path.exists(op):
        log('script: claude -p writes the outline (unattended run)...'); t = text.claude(base + CH.prompt('script_outline.md', ch), 900)
        with open(op, 'w', encoding='utf-8') as f: f.write(t)
    with open(op, encoding='utf-8') as f: outline = f.read()
    for x in V:
        if os.path.exists(file(x['v'])): continue
        log(f'script: claude -p writes version {x["v"]}...')
        t = text.claude(base + CH.prompt('script_full.md', ch, OUTLINE=outline, V=x['v'], ANGLE=x['angle']), max(900, ep.get('script_words', 2400) // 2))
        with open(file(x['v']), 'w', encoding='utf-8') as f: f.write(t)
    return [script_option(x['v'], file(x['v'])) for x in V], f'Outline: {op}'


def apply_script(ep, opt, log):
    sp = ep.path(ep.get('script', 'script.txt'))
    if os.path.exists(sp): shutil.copy2(sp, sp.replace('.txt', f'.bak{int(time.time())}.txt'))
    shutil.copy2(opt['file'], sp)


# ---------------------------------------------------------------- 4. voice samples
VOICES = CH.get('voice.candidates', [])              # 3 short Gemini requests (free tier: 10 TTS requests / day)
LOCAL_VOICES = CH.get('voice.local_candidates', [])  # Kokoro, free and unlimited


def make_voice(ep, log):
    import soundfile as sf
    from voice import tts, trim, SR, local_tts, backend
    import gemini
    C = ep.get('voice', {}); local = backend(ep) == 'local'
    try:
        lines = ep.lines()[:2]
    except Exception:
        lines = []
    text = ' '.join(lines)[:220] or ep.get('title', CH.get('voice.sample_fallback', 'This is a voice sample.', ep.get('channel')))
    d = _p(ep, 'vo', 'samples'); os.makedirs(d, exist_ok=True)
    opts = []
    for v in ep.get('local_voice_candidates' if local else 'voice_candidates', LOCAL_VOICES if local else VOICES):
        out = os.path.join(d, f'{v}.wav')
        if not os.path.exists(out):
            if local:
                a = local_tts(text, v, C.get('local_speed', 0.95))
            else:
                PV = CH.get('voice', {}, ep.get('channel'))
                a = gemini._call(lambda: tts(gemini.client(), text, C.get('model', PV.get('model')), v, C.get('style', PV.get('style')),
                                             C.get('language', PV.get('language'))), f'voice sample {v}')
            sf.write(out, trim(a), SR, subtype='PCM_16'); log(f'voice: sample {v} ok ({len(a) / SR:.1f}s)')
        opts.append({'label': v + (' (local Kokoro)' if local else ' (Gemini)'), 'value': v, 'file': out})
    return opts, f'Same sentence for every voice: "{text[:120]}"'


def apply_voice(ep, opt, log):
    from voice import backend
    ep.cfg.setdefault('voice', {})['local_voice' if backend(ep) == 'local' else 'voice'] = opt['value']; save_cfg(ep)
    c = load_channel(ep.get('channel')); c.setdefault('voice', {})[backend(ep)] = opt['value']; save_channel(c, ep.get('channel'))
    log(f'voice: {opt["value"]} saved as the channel voice ({backend(ep)}) in {CHANNEL(ep.get("channel"))}')


# ---------------------------------------------------------------- 5. characters (checkpoint over cast_pick)
def characters(ep, auto, log):
    import images as I, cast_pick
    if not os.path.exists(_p(ep, 'cast.json')): raise SystemExit('characters: cast.json missing (run the scenes stage first)')
    st = I.load_state(ep); cast = [j['id'] for j in I.jobs(ep, 'refs')]
    left = [r for r in cast if not I.approved(ep, st, r)]
    if not left: return True
    sheets = cast_pick.candidates(ep.id, versions=ep.get('cast_versions', 3), only=left, log=log)
    if auto:
        st = I.load_state(ep)
        cast_pick.look(ep.id, log); m = cast_pick.load_manifest(ep); bad = cast_pick.problems(ep); ok = []
        for r in left:  # first version that really shows the character
            v = next((v for s in ('ok', 'warn') for v in cast_pick.versions_of(ep, r) if cast_pick.verdict(ep, f'{r}_v{v}', m, bad)[0] == s), None)
            if v: ok.append(f'{r}={v}')
            else: log(f'characters: no version of {r} matches its description')
        cast_pick.pick(ep.id, ok, log)
        return len(ok) == len(left)
    log(f'\n=== CHECKPOINT CHARACTERS ({ep.id}) ===\nContact sheets: ' + ', '.join(sheets))
    log(f'Pick with:  delta pick {ep.id} characters ' + ' '.join(f'{r}=N' for r in left) + f'      then:  delta run {ep.id}')
    return False


# ---------------------------------------------------------------- 6. thumbnail
def make_thumbnail(ep, log):
    from thumb import variants
    return variants(ep, log), 'Each variant: 3840x2160 + 1280x720 (< 2 MB).'


def apply_thumbnail(ep, opt, log):
    d = _p(ep, 'pack'); os.makedirs(d, exist_ok=True)
    shutil.copy2(opt['file'], os.path.join(d, 'thumbnail_4k.jpg'))
    shutil.copy2(opt['file'].replace('_4k.jpg', '_720.jpg'), os.path.join(d, 'thumbnail_720.jpg'))


MAKE = {'idea': make_idea, 'title': make_title, 'script': make_script, 'voice': make_voice, 'thumbnail': make_thumbnail}
APPLY = {'idea': apply_idea, 'title': apply_title, 'script': apply_script, 'voice': apply_voice, 'thumbnail': apply_thumbnail}
