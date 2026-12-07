"""Claude writes cast.json + scenes.json from script.txt + vo/starts.json (in the chat: write.py; unattended runs: claude -p).
Code repairs what it can; a line without a shot is an error. Resumable (scenes_parts/)."""
import json, os, re, shutil, time
from common import Episode, LIB
import text

KINDS = ['scene', 'bg', 'doc', 'grid']
CAMS = ['push', 'pull', 'panL', 'panR', 'close', 'shake', 'hold']
OVERLAYS = ['fog', 'snow', 'rain', 'dust', 'rays', 'flicker', 'lightning']
ANIMS = ['idle', 'walkL', 'walkR', 'walkIn', 'runL', 'runR', 'flyL', 'flyR', 'flyUp', 'fade', 'creep', 'tremble', 'recoil', 'enterL', 'enterR', 'rise']
POS = ['L', 'C', 'R', 'FAR', 'BIG']
import channel
PROMPTS = os.path.dirname(channel.prompt_path('scenes.md'))  # the channel profile's prompts folder

CAST_SCHEMA = {'type': 'object', 'properties': {'cast': {'type': 'array', 'items': {'type': 'object', 'properties': {
    'id': {'type': 'string'}, 'name': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['creature', 'character', 'prop']},
    'form': {'type': 'string', 'enum': ['person', 'creature', 'object', 'face'], 'description': 'what its reference picture must show. A mask, door or car is an object even when it is the monster; a floating head is a face'},
    'description': {'type': 'string'}}, 'required': ['id', 'name', 'kind', 'form', 'description']}}}, 'required': ['cast']}

SCENES_SCHEMA = {'type': 'object', 'properties': {'scenes': {'type': 'array', 'items': {'type': 'object', 'properties': {
    'id': {'type': 'string'}, 'line': {'type': 'integer'}, 'kind': {'type': 'string', 'enum': KINDS},
    'grid': {'type': 'integer', 'description': 'chapter number for kind grid (0 = overview)'},
    'prompt': {'type': 'string'}, 'refs': {'type': 'array', 'items': {'type': 'string'}},
    'w': {'type': 'number'}, 'cam': {'type': 'string', 'enum': CAMS},
    'overlays': {'type': 'array', 'items': {'type': 'string', 'enum': OVERLAYS}},
    'layer': {'type': 'object', 'description': 'bg only: one cutout over the background', 'properties': {
        'asset': {'type': 'string', 'description': 'a cast id or a HOST_ pose'}, 'pose': {'type': 'string', 'description': 'short pose, e.g. "crouching, looking left"'},
        'pos': {'type': 'string', 'enum': POS}, 'anim': {'type': 'string', 'enum': ANIMS}}, 'required': ['asset', 'pos', 'anim']},
    'sfx': {'type': 'array', 'items': {'type': 'object', 'properties': {'name': {'type': 'string'}, 'at': {'type': 'number'}, 'vol': {'type': 'number'}},
                                       'required': ['name', 'at', 'vol']}},
    'caption_red': {'type': 'array', 'items': {'type': 'string'}}, 'caption_yellow': {'type': 'array', 'items': {'type': 'string'}}},
    'required': ['id', 'line', 'kind', 'prompt', 'refs', 'cam']}}}, 'required': ['scenes']}


def fill(tpl, **kw):
    s = open(os.path.join(PROMPTS, tpl), encoding='utf-8').read()
    for k, v in kw.items(): s = s.replace('{{' + k + '}}', v)
    return s


def durations(ep, lines):
    try:
        st = ep.json(ep.get('starts', 'vo/starts.json'))
    except Exception:
        st = []
    out = []
    for i, l in enumerate(lines):
        if i + 1 < len(st): out.append(st[i + 1] - st[i])
        else: out.append(len(l.split()) / 2.1 + 0.5)  # estimate when the voice is not there yet
    return out


def sections(n, chapters, max_lines=30):
    cuts = sorted(set([0, n] + [c for c in chapters if 0 < c < n]))
    out = []
    for a, b in zip(cuts, cuts[1:]):
        k = max(1, -(-(b - a) // max_lines))
        step = -(-(b - a) // k)
        for s in range(a, b, step): out.append((s, min(b, s + step)))
    return out


def cutout_id(asset, pose):
    p = re.sub(r'[^A-Z0-9]+', '_', (pose or 'STAND').upper()).strip('_')[:24] or 'STAND'
    return f'CUT_{asset[3:] if asset[:3] in ("CR_", "CH_", "PR_") else asset}_{p}'


def _an(s):
    return re.sub(r'[^a-z0-9]', '', s.lower())


def _keys(cid, name):
    """Ways a cast member can be named in a prompt: 'SCP-173 (The Sculpture)' -> scp173, thesculpture; CH_DR_HAMM -> drhamm."""
    ks = {_an(name.split('(')[0]), _an(cid.split('_', 1)[1])}
    m = re.search(r'\(([^)]+)\)', name)
    if m: ks.add(_an(m.group(1)))
    return {k for k in ks if len(k) >= 3}


def validate(raw, a, b, cast, sfx_names, host_poses, chapters):
    """Fix what code can fix, return (scenes, errors)."""
    errs = []; ids = {c['id'] for c in cast}; names = {c['id']: c['name'] for c in cast}
    seen = set(); out = []
    for s in raw:
        i = s.get('line')
        if not isinstance(i, int) or not a <= i < b: errs.append(f'{s.get("id")}: line {i} outside {a}..{b - 1}'); continue
        seen.add(i)
        s['refs'] = [r for r in s.get('refs', []) if r in ids]
        s['sfx'] = [x for x in s.get('sfx', []) if x.get('name') in sfx_names or x.get('name') == 'silence'][:2]
        lay = s.get('layer')
        if lay and (s['kind'] != 'bg' or (lay.get('asset') not in ids and lay.get('asset') not in host_poses)): s.pop('layer')
        if s['kind'] == 'grid':
            if i not in chapters and s.get('grid', 0) != 0: errs.append(f'{s["id"]}: grid on a non-chapter line {i}')
            continue
        low = _an(s.get('prompt', ''))
        for r in s['refs']:
            if not any(k in low for k in _keys(r, names[r])):
                errs.append(f'{s["id"]}: ref {r} ({names[r]}) is not named in the prompt')
        for c in cast:
            if c['id'] not in s['refs'] and s['kind'] == 'scene' and any(k in low for k in _keys(c['id'], c['name']) if len(k) > 5):
                s['refs'].append(c['id'])  # visible but missing ref: add it
        if len(s['refs']) > 3: errs.append(f'{s["id"]}: {len(s["refs"])} refs (max 3, only what is visible)')
        out.append(s)
    for i in range(a, b):
        if i not in seen: errs.append(f'line {i} has no shot')
    for i, n in chapters.items():
        if a <= i < b and not any(s['line'] == i and s['kind'] == 'grid' for s in raw): errs.append(f'chapter line {i} needs a grid shot (grid={n}) first')
    keep = [s for s in raw if s.get('kind') == 'grid' and isinstance(s.get('line'), int) and a <= s['line'] < b]
    return sorted(out + keep, key=lambda s: (s['line'], s['id'])), errs


def split_even(n, chapters, k):
    """k sections of about the same size, cut on the chapter line nearest to each ideal cut."""
    if k <= 1: return [(0, n)]
    cuts = [0]
    for j in range(1, k):
        ideal = n * j // k
        cuts.append(min([x for x in chapters if cuts[-1] < x < n] or [ideal], key=lambda x: abs(x - ideal)))
    cuts.append(n)
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if b > a]


RE_UNNAMED = re.compile(r'(\S+): ref (\S+) .* is not named in the prompt')
RE_TOOMANY = re.compile(r'(\S+): (\d+) refs')
RE_NOGRID = re.compile(r'chapter line (\d+) needs a grid shot \(grid=(\d+)\)')
RE_NOSHOT = re.compile(r'line (\d+) has no shot')


def repair(sc, errs, cast):
    """Fix in code everything that does not need the model again. Returns (scenes, errors that code could not fix)."""
    names = {c['id']: c['name'] for c in cast}; left = []
    for e in errs:
        m = RE_UNNAMED.match(e)
        if m:
            for x in sc:
                if x['id'] == m.group(1) and m.group(2) in names:
                    x['prompt'] = x['prompt'].rstrip('. ') + f', with {names[m.group(2)]} in the shot.'
            continue
        m = RE_TOOMANY.match(e)
        if m:
            for x in sc:
                if x['id'] == m.group(1): x['refs'] = x['refs'][:3]
            continue
        m = RE_NOGRID.match(e)
        if m:
            i = int(m.group(1))
            sc.append({'id': f'G{i}', 'line': i, 'kind': 'grid', 'grid': int(m.group(2)), 'prompt': '', 'refs': [], 'cam': 'hold', 'w': 0.6})
            continue
        if 'grid on a non-chapter line' in e:
            bad = e.split(':')[0]; sc[:] = [x for x in sc if x['id'] != bad]; continue
        if ' outside ' in e: continue  # that shot was already dropped
        left.append(e)
    return sorted(sc, key=lambda s: (s['line'], s['id'])), left


def to_build(s, chapters, host_dir):
    """scenes.json entry in the build format."""
    d = dict(id=s['id'], line=s['line'], kind=s['kind'], prompt=s.get('prompt', ''), refs=s.get('refs', []),
             cam=s.get('cam', 'push'), overlays=s.get('overlays', []), w=s.get('w') or 1.0,
             sfx=[[x['name'], x['at'], x['vol']] for x in s.get('sfx', [])],
             caption_words={'red': s.get('caption_red', []), 'yellow': s.get('caption_yellow', [])}, layers=[])
    if s['kind'] == 'grid':
        d['img'] = f'GRID:{chapters.get(s["line"], s.get("grid", 0))}'; d['cam'] = 'hold'
    else:
        d['img'] = s['id']
    lay = s.get('layer')
    if lay:
        asset = lay['asset'] if lay['asset'].startswith('HOST_') else cutout_id(lay['asset'], lay.get('pose'))
        d['layers'] = [[asset, lay['pos'], lay['anim']]]
        if not asset.startswith('HOST_'): d['cutout'] = dict(id=asset, cast=lay['asset'], pose=lay.get('pose') or 'standing')
    return d


def scenes(ep_id, force=False, redo=None):
    """redo 'cast' | 'scenes': that part is written again now (delta brief / delta put)."""
    ep = Episode(ep_id); lines = ep.lines(); N = len(lines)
    chapters = {int(k): v for k, v in ep.get('chapters_grid', {}).items()}
    names = {int(k): v for k, v in ep.get('chapter_names', {}).items()}
    import sounds
    FS = bool(sounds.key()); music = set(sounds.index(os.path.join(LIB, 'music')))
    sfx_names = sorted({n for d in ep.sfx_dirs() if os.path.isdir(d) for n in sounds.index(d) if not n.startswith('music_')} - music)
    host_dir = os.path.join(LIB, 'mascot'); host_poses = sorted(os.path.splitext(f)[0] for f in (os.listdir(host_dir) if os.path.isdir(host_dir) else []) if f.startswith('HOST_'))
    title = ep.get('title', ep_id)
    # ---- cast
    cp = os.path.join(ep.dir, 'cast.json')
    if redo == 'cast' or force or not os.path.exists(cp):
        script = '\n'.join(f'{i}: {l}' for i, l in enumerate(lines))
        r = text.text_json(fill('cast.md', TITLE=title, SCRIPT=script), CAST_SCHEMA, 'cast', ep)
        cast = []
        for c in r['cast']:
            c['id'] = re.sub(r'[^A-Z0-9_]', '', c['id'].upper())
            if c['id'][:3] not in ('CR_', 'CH_', 'PR_'): c['id'] = {'creature': 'CR_', 'character': 'CH_', 'prop': 'PR_'}[c['kind']] + c['id']
            if c['id'] not in {x['id'] for x in cast}: cast.append(c)
        if os.path.exists(cp): shutil.copy2(cp, cp.replace('.json', f'.bak{int(time.time())}.json'))
        with open(cp, 'w', encoding='utf-8') as f: json.dump(cast, f, indent=1, ensure_ascii=False)
        print(f'cast: {len(cast)} -> cast.json')
        if redo == 'cast': print(f'next: delta brief {ep_id} scenes'); return
    cast = json.load(open(cp, encoding='utf-8'))
    cast_txt = '\n'.join(f'- {c["id"]} = {c["name"]} ({c["kind"]}): {c["description"]}' for c in cast)
    chap_txt = ', '.join(f'{i} -> {n}: {names.get(n, "")}' for i, n in sorted(chapters.items()))
    dur = durations(ep, lines)
    pd = os.path.join(ep.dir, 'scenes_parts'); os.makedirs(pd, exist_ok=True)
    SF, HP = set(sfx_names), set(host_poses)
    allsc = []; warn = []

    sfx_txt = ', '.join(sfx_names[:400]) or 'none on this PC'
    sfx_txt += ', or any other sound as 2-4 plain English words ("slow door creak"), the engine then finds a free CC0 recording' if FS else '' if sfx_names else ' (leave sfx empty)'

    def ask(rng, extra=''):
        ltxt = '\n'.join(f'{i} | {dur[i]:.1f}s | {lines[i]}' for i in rng)
        p = fill('scenes.md', TITLE=title, CHAPTERS=chap_txt, CAST=cast_txt, LINES=ltxt, SFX=sfx_txt, HOST_POSES=', '.join(host_poses))
        return text.text_json(p + extra, SCENES_SCHEMA, 'scenes', ep)['scenes']

    for a, b in split_even(N, chapters, ep.get('scenes_requests', 1) if text.UNATTENDED else 1):
        pp = os.path.join(pd, f'part_{a:03d}_{b:03d}.json')
        if os.path.exists(pp) and not force and redo != 'scenes':
            allsc += json.load(open(pp, encoding='utf-8')); continue
        raw = ask(list(range(a, b)))
        for y in [y for x in raw for y in x.get('sfx', [])] if FS else []:  # a sound to look for on Freesound
            if y.get('name') not in SF and y.get('name') != 'silence': y['name'] = sounds.slug(y.get('name') or ''); SF.add(y['name'])
        SF.discard(''); sc, errs = validate(raw, a, b, cast, SF, HP, chapters)
        sc, errs = repair(sc, errs, cast)
        missing = sorted(int(RE_NOSHOT.match(e).group(1)) for e in errs if RE_NOSHOT.match(e))
        if missing:  # the only thing code cannot invent: ONE extra request, for those lines only
            if not text.UNATTENDED: raise SystemExit(f'nothing saved, these lines have no shot: {missing}. Add them to the file, then run delta put again.')
            print(f'scenes {a}-{b - 1}: {len(missing)} lines without a shot, asking once more for them only')
            raw2 = ask(missing, '\n\nONLY these line numbers need shots now: ' + ', '.join(map(str, missing)) +
                       '. Give every id a prefix "R" (e.g. R12_a) so it does not clash with existing ids.')
            raw2 = [x for x in raw2 if x.get('line') in missing]
            sc2, e2 = validate(raw2, a, b, cast, SF, HP, {k: v for k, v in chapters.items() if k in missing})
            sc2, _ = repair(sc2, [e for e in e2 if not RE_NOSHOT.match(e)], cast)
            sc = sorted(sc + sc2, key=lambda s: (s['line'], s['id']))
            still = [i for i in missing if not any(x['line'] == i for x in sc)]
            if still:
                raise SystemExit(f'scenes {a}-{b - 1}: lines still without a shot after the extra request: {still}. Run "delta scenes {ep.id}" again later.')
            errs = [e for e in errs if not RE_NOSHOT.match(e)]
        ng = [x for x in sc if x['kind'] != 'grid']
        ratio = sum(1 for x in ng if x['kind'] == 'scene' and x['refs']) / max(1, len(ng))
        if ratio < 0.40 and len(ng) >= 5: warn.append(f'[{a}-{b - 1}] only {ratio:.0%} action scenes (target 45%)')
        warn += [f'[{a}-{b - 1}] {e}' for e in errs]
        json.dump(sc, open(pp, 'w', encoding='utf-8'), indent=1); allsc += sc
        print(f'scenes {a}-{b - 1}: {len(sc)} shots')
    out = [to_build(s, chapters, host_dir) for s in sorted(allsc, key=lambda s: (s['line'], s['id']))]
    sp = ep.path(ep.get('scenes', 'scenes.json'))
    if os.path.exists(sp):  # keep the previous file (stub or older plan)
        os.replace(sp, sp.replace('.json', f'.bak{int(os.path.getmtime(sp))}.json'))
    json.dump(out, open(sp, 'w', encoding='utf-8'), indent=1)
    ng = [s for s in out if s['kind'] != 'grid']
    act = sum(1 for s in ng if s['kind'] == 'scene' and s['refs'])
    cuts = {s['cutout']['id'] for s in out if s.get('cutout')}
    print(f'scenes.json: {len(out)} shots ({act}/{len(ng)} = {act / max(1, len(ng)):.0%} action scenes, '
          f'{sum(s["kind"] == "doc" for s in out)} docs, {len(cuts)} cutouts, {sum(s["kind"] == "grid" for s in out)} grid)')
    if warn: print('warnings:\n  ' + '\n  '.join(warn[:20]))
    return out
