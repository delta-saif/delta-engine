"""Characters: 3 versions of every cast member used in the scenes, checked against the cast, then the owner picks one.
  delta cast epXX [--versions 3] [--only IDS]         versions v1..vN + contact sheets
  delta cast epXX --only ID --notes "what to change"  3 NEW versions of one character (the old ones stay)
  delta check epXX                                    names, ids, files and Flow titles must match (exit code 1 when they do not) + the list of pictures nobody looked at
  delta check epXX ID_v1=ok ID_v2=bad:"why"           result of looking at a picture (ok | warn:"why" | bad:"why")
  delta pick epXX characters ID=2 ...                 refs/approved/<ID>.png, the only refs scenes may use
  delta upload epXX ID picture.png                    the owner's own picture becomes the approved ref
refs/candidates/manifest.json says for every picture which character it was made for, its Flow title, its checksum and the check result."""
import glob, hashlib, json, os, re, shutil, time
from PIL import Image, ImageDraw, ImageFont
from common import Episode
from style import full_prompt, ref_style
import images as I

CID = re.compile(r'^([A-Z0-9_]+)_v(\d+)$')
SPREAD = ['exactly as described', 'the same subject and the same key features, a slightly different interpretation of the design', 'the same subject and the same key features, another interpretation with a different silhouette']


# ---------------------------------------------------------------- files
def cand_dir(ep): return os.path.join(ep.dir, 'refs', 'candidates')


def load_manifest(ep):
    p = os.path.join(cand_dir(ep), 'manifest.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}


def save_manifest(ep, m):
    os.makedirs(cand_dir(ep), exist_ok=True); p = os.path.join(cand_dir(ep), 'manifest.json')
    json.dump(m, open(p + '.tmp', 'w', encoding='utf-8'), indent=1, ensure_ascii=False); os.replace(p + '.tmp', p)


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def versions_of(ep, r):
    """Version numbers of one character that exist as files."""
    out = []
    for p in glob.glob(os.path.join(cand_dir(ep), r + '_v*.png')):
        m = CID.match(os.path.splitext(os.path.basename(p))[0])
        if m and m.group(1) == r: out.append(int(m.group(2)))
    return sorted(out)


def record(ep, st, jobs):
    """Write down what every new picture was made for."""
    m = load_manifest(ep); cast = I._cast(ep)
    for j in jobs:
        p = j['out'] + '.png'
        if not os.path.exists(p) or m.get(j['id'], {}).get('sha') == sha(p): continue
        m[j['id']] = dict(cast=j['cast'], name=cast[j['cast']]['name'], title=st['titles'].get(j['id']), sha=sha(p), notes=j.get('notes', ''), at=time.strftime('%Y-%m-%d %H:%M'))
    save_manifest(ep, m)


# ---------------------------------------------------------------- check
def problems(ep):
    """{picture id: what does not match}. Only facts: ids, names, files, Flow titles. What the picture shows is checked by looking (delta check ID=ok|bad)."""
    m = load_manifest(ep); st = I.load_state(ep); cast = I._cast(ep); out = {}; seen = {}
    for p in sorted(glob.glob(os.path.join(cand_dir(ep), '*.png'))):
        cid = os.path.splitext(os.path.basename(p))[0]; x = CID.match(cid); e = m.get(cid)
        if not x or x.group(1) not in cast: out[cid] = 'this file belongs to no character of cast.json'; continue
        r = x.group(1); title = st['titles'].get(cid)
        if not e: out[cid] = 'not in manifest.json: nobody knows what it was made for'
        elif e['cast'] != r: out[cid] = f'made for {e["cast"]}, but saved as {r}'
        elif e['name'] != cast[r]['name']: out[cid] = f'made for "{e["name"]}", but {r} is now "{cast[r]["name"]}"'
        elif e['sha'] != sha(p): out[cid] = 'the file was changed or replaced after it was made'
        elif title and os.path.splitext(title)[0].strip().upper().replace(' ', '_') != cid.upper(): out[cid] = f'its Flow title is "{title}"'
        h = sha(p)
        if h in seen: out[cid] = f'the same picture as {seen[h]}'
        seen.setdefault(h, cid)
    return out


def verdict(ep, cid, m=None, bad=None):
    """(state, why) of one picture: bad | warn | ok | unchecked."""
    bad = problems(ep) if bad is None else bad
    if cid in bad: return 'bad', bad[cid]
    c = (load_manifest(ep) if m is None else m).get(cid, {}).get('check')
    return (c['state'], c.get('why', '')) if c else ('unchecked', '')


def check(ep_id, marks=(), log=print):
    """True when ids, names, files and titles all match and no approved ref is marked bad."""
    ep = Episode(ep_id); cast = I._cast(ep); m = load_manifest(ep)
    for a in marks:
        cid, _, v = a.partition('='); state, _, why = v.partition(':')
        if cid not in m or state not in ('ok', 'warn', 'bad'): raise SystemExit(f'cannot read "{a}": use PICTURE_ID=ok, =warn:"why" or =bad:"why"')
        m[cid]['check'] = dict(state=state, why=why.strip('" '), at=time.strftime('%Y-%m-%d %H:%M'))
    if marks: save_manifest(ep, m)
    P = problems(ep)
    for cid, why in P.items(): log(f'MISMATCH  {cid}: {why}')
    todo = [c for c in sorted(m) if 'check' not in m[c] and c not in P and os.path.exists(os.path.join(cand_dir(ep), c + '.png'))]
    for c in sorted(m):
        k = m[c].get('check', {})
        if k.get('state') in ('bad', 'warn'): log(f'{k["state"].upper():<9} {c}: {k.get("why")}')
    for r in dict.fromkeys(m[c]['cast'] for c in todo if m[c]['cast'] in cast):
        log(f'\nLOOK AT   {r} = {cast[r]["name"]} ({form(cast[r])}): {cast[r]["description"]}')
        for c in todo:
            if m[c]['cast'] == r: log(f'  {c}  {os.path.join(cand_dir(ep), c + ".png")}')
    if todo: log(f'\nOpen each picture. It must show the subject of its description and nothing else. Then: delta check {ep_id} ID_v1=ok ID_v2=bad:"why"')
    log(f'check: {len(m)} pictures, {len(P)} mismatches, {len(todo)} not looked at yet')
    return not P


def look(ep_id, log=print):
    """Unattended runs only: claude -p looks at the pictures nobody checked."""
    import text
    ep = Episode(ep_id); m = load_manifest(ep); cast = I._cast(ep); P = problems(ep)
    todo = [c for c in sorted(m) if 'check' not in m[c] and c not in P and m[c]['cast'] in cast]
    if not todo: return
    ask = ('Open every picture below with the Read tool. state "ok": it clearly shows the subject of its description, alone. "warn": right subject, small problem (background not white...). '
           '"bad": another subject, or extra figures.\n' + '\n'.join(f'{c} | {os.path.join(cand_dir(ep), c + ".png")} | {cast[m[c]["cast"]]["name"]} ({form(cast[m[c]["cast"]])}): {cast[m[c]["cast"]]["description"]}' for c in todo))
    r = text.claude_json(ask, {'type': 'object', 'properties': {'results': {'type': 'array', 'items': {'type': 'object', 'properties': {'id': {'type': 'string'}, 'state': {'enum': ['ok', 'warn', 'bad']}, 'why': {'type': 'string'}}, 'required': ['id', 'state', 'why']}}}, 'required': ['results']},
                         'picture check', tools='Read', dirs=[cand_dir(ep)])
    check(ep_id, [f'{x["id"]}={x["state"]}:{x["why"]}' for x in r['results'] if x['id'] in todo], log)


# ---------------------------------------------------------------- make
def form(c):
    """What the picture must show: person | creature | object | face. cast.json "form" wins."""
    return c.get('form') or {'character': 'person', 'prop': 'object'}.get(c.get('kind'), 'creature')


def _job(ep, c, v, how, notes=''):
    r = c['id']; raw = f'{c["name"]}: {c["description"]} ({how})' + (f' CHANGES ASKED BY THE OWNER, they win over the description: {notes}' if notes else '')
    s = ref_style(form(c))
    return dict(id=f'{r}_v{v}', cast=r, kind='ref', style=s, raw=raw, prompt=full_prompt(s, raw), refs=[], aspect='1:1', notes=notes, out=os.path.join(cand_dir(ep), f'{r}_v{v}'))


def _cand_jobs(ep, versions, only, notes=''):
    cast = I._cast(ep); used = [j['id'] for j in I.jobs(ep, 'refs')]
    if only: used = [u for u in used if u in only]
    out = []
    for r in used:
        first = max(versions_of(ep, r), default=0) + 1 if notes else 1
        out += [_job(ep, cast[r], first + k, SPREAD[min(k, 2)], notes) for k in range(versions)]
    return out


def candidates(ep_id, versions=3, only=None, log=print, reuse_only=False, notes=''):
    from flow import Flow
    ep = Episode(ep_id); C = ep.get('images', {}); st = I.load_state(ep); notes = ' '.join(notes.split())[:600]
    if only:
        unknown = set(only) - {j['id'] for j in I.jobs(ep, 'refs')}
        if unknown: raise SystemExit('not a character of this episode: ' + ', '.join(sorted(unknown)))
    js = [j for j in _cand_jobs(ep, versions, only, notes) if not I.finished(j)]
    if js:
        model = C.get('flow_model', 'Nano Banana 2.1'); cast = I._cast(ep)
        f = Flow(C.get('flow_project') or __import__('new').flow_project(ep.id, ep.get('channel')), log=log, agent=True, model=model)
        try:
            st['project_url'] = f.open_project(st.get('project_url')); I.save_state(ep, st)
            I.send_parts(ep, f, js, st, C, log,
                         lambda part, k, n: I.part_prompt(part, k, n, cast, model).replace(
                             'Make ALL', 'These are REFERENCE pictures: each item shows ONE subject, exactly the one of its description, alone on pure white. Make ALL'),
                         label='cast part', attach=False, pdir=cand_dir(ep), reuse_only=reuse_only)
        finally:
            f.close(); record(ep, st, js)
    P = problems(ep)
    if P: raise SystemExit('characters: names and pictures do not match: ' + '; '.join(f'{k}: {v}' for k, v in P.items()) + f' | see "delta check {ep_id}"')
    return sheets(ep, only, log)


def sheets(ep, only=None, log=print):
    d = cand_dir(ep); cast = I._cast(ep); ids = [j['id'] for j in I.jobs(ep, 'refs') if not only or j['id'] in only]; m = load_manifest(ep); bad = problems(ep)
    cols = max([len(versions_of(ep, r)) for r in ids] + [1]); T = 300; out = []
    try: font = ImageFont.truetype('arial.ttf', 22); small = ImageFont.truetype('arial.ttf', 18)
    except OSError: font = ImageFont.load_default(22); small = ImageFont.load_default(18)
    for n in range(0, len(ids), 6):
        rows = ids[n:n + 6]; sh = Image.new('RGB', (260 + T * cols, T * len(rows)), 'white'); dr = ImageDraw.Draw(sh)
        for y, r in enumerate(rows):
            dr.text((10, y * T + 20), r, fill='black', font=font); dr.text((10, y * T + 50), cast[r]['name'][:26], fill=(90, 90, 90), font=small)
            if os.path.exists(os.path.join(ep.dir, 'refs', 'approved', r + '.png')): dr.text((10, y * T + 80), 'APPROVED', fill=(0, 150, 0), font=small)
            for k, v in enumerate(versions_of(ep, r)):
                x = 260 + k * T; cid = f'{r}_v{v}'
                sh.paste(Image.open(os.path.join(d, cid + '.png')).convert('RGB').resize((T - 10, T - 10)), (x + 5, y * T + 5))
                dr.rectangle([x + 5, y * T + 5, x + 45, y * T + 37], fill='black'); dr.text((x + 15, y * T + 8), str(v), fill='yellow', font=font)
                if verdict(ep, cid, m, bad)[0] == 'bad': dr.rectangle([x + 50, y * T + 5, x + 180, y * T + 33], fill=(200, 0, 0)); dr.text((x + 56, y * T + 8), 'NO MATCH', fill='white', font=small)
            dr.line([0, (y + 1) * T - 1, sh.width, (y + 1) * T - 1], fill=(200, 200, 200))
        p = os.path.join(d, ('sheet' if not only else 'sheet_' + '_'.join(only)[:40]) + f'_{n // 6 + 1}.jpg'); sh.save(p, quality=90); out.append(p)
    st = I.load_state(ep); left = [j['id'] for j in I.jobs(ep, 'refs') if not I.approved(ep, st, j['id'])]
    if left:
        pend = dict(checkpoint='characters', episode=ep.id, sheets=out, cast=left, how=f'delta pick {ep.id} characters ' + ' '.join(f'{r}=N' for r in left))
        json.dump(pend, open(os.path.join(ep.dir, 'pending.json'), 'w', encoding='utf-8'), indent=1)
        log('pick with: ' + pend['how'])
    log('contact sheets: ' + ', '.join(out))
    return out


# ---------------------------------------------------------------- pick
def _approve(ep, st, r, src, title, entry, log):
    ad = os.path.join(ep.dir, 'refs', 'approved'); os.makedirs(ad, exist_ok=True); dst = os.path.join(ad, r + '.png')
    dp = os.path.join(ep.dir, 'decisions.json'); dec = json.load(open(dp, encoding='utf-8')) if os.path.exists(dp) else {}
    if os.path.exists(dst): shutil.copy2(dst, dst.replace('.png', f'.old{time.time_ns() // 10**6}.png'))
    Image.open(src).convert('RGB').save(dst + '.tmp', 'PNG'); os.replace(dst + '.tmp', dst); st['approved'][r] = title
    dec.setdefault('characters', {})[r] = {**entry, 'flow_title': title, 'at': time.strftime('%Y-%m-%d %H:%M')}
    I.save_state(ep, st); json.dump(dec, open(dp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)


def _left(ep, st, log):
    left = [j['id'] for j in I.jobs(ep, 'refs') if not I.approved(ep, st, j['id'])]
    log('still to approve: ' + (', '.join(left) if left else 'none, characters done'))
    if not left:
        from checkpoints import clear_pending; clear_pending(ep, 'characters')


def pick(ep_id, choices, log=print, anyway=False):
    ep = Episode(ep_id); st = I.load_state(ep); m = load_manifest(ep); P = problems(ep); cast = I._cast(ep)
    for c in choices:
        r, v = c.split('='); cid = f'{r}_v{int(v)}'; src = os.path.join(cand_dir(ep), cid + '.png')
        if r not in cast or not os.path.exists(src) or cid not in st['titles']: log(f'{r}: version {v} does not exist'); continue
        state, why = verdict(ep, cid, m, P)
        if cid in P or (state == 'bad' and not anyway): log(f'{r}: version {v} NOT approved, it does not match "{cast[r]["name"]}": {why}' + ('' if cid in P else ' (add --anyway to take it)')); continue
        _approve(ep, st, r, src, st['titles'][cid], {'version': int(v), 'name': cast[r]['name']}, log)
        log(f'{r}: approved version {v} = {cast[r]["name"]} (Flow "{st["titles"][cid]}")')
    _left(ep, st, log)


def upload(ep_id, r, path, log=print):
    """The owner's own picture is the approved ref. It goes into the Flow project at the start of the next image run (scenes attach refs from there)."""
    ep = Episode(ep_id); st = I.load_state(ep); cast = I._cast(ep)
    if r not in cast: raise SystemExit(f'{r} is not in cast.json')
    try: im = Image.open(path); im.verify(); w, h = Image.open(path).size
    except Exception: raise SystemExit('this file is not a picture the engine can read (use PNG, JPG or WebP)')
    if min(w, h) < 256: raise SystemExit(f'the picture is too small ({w}x{h}): use at least 256 pixels, better 1024')
    _approve(ep, st, r, path, f'{I.UPLOAD}{r}_own{int(time.time())}', {'version': 0, 'source': 'upload', 'file': os.path.basename(path), 'name': cast[r]['name']}, log)
    log(f'{r}: your picture ({w}x{h}) is now the approved ref of {cast[r]["name"]}'); _left(ep, st, log)
