"""delta refs epXX / delta images epXX: make every image of scenes.json (refs first), resumable.
backend "flow" (default, config images.backend): Google Flow agent, ONE ZIP download per batch.
backend "api": Gemini image API (paid), refs passed as files.
State: images/state.json (never redoes a finished job)."""
import json, os, shutil, time, zipfile
from PIL import Image
from common import Episode
from style import full_prompt, ASPECT


def _state_path(ep): return os.path.join(ep.dir, 'images', 'state.json')


def load_state(ep):
    p = _state_path(ep)
    st = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    for k in ('urls', 'saved', 'fails', 'titles', 'approved'): st.setdefault(k, {})
    return st


def save_state(ep, st):
    p = _state_path(ep); os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(st, open(p + '.tmp', 'w', encoding='utf-8'), indent=1); os.replace(p + '.tmp', p)


def jobs(ep, which):
    """which = 'refs' | 'images'. A job: id, kind, prompt, refs (cast ids), aspect, out (path without extension)."""
    cast = {c['id']: c for c in json.load(open(os.path.join(ep.dir, 'cast.json'), encoding='utf-8'))}
    scenes = ep.json(ep.get('scenes', 'scenes.json'))
    used = []
    for s in scenes:
        if s['kind'] not in ('scene', 'bg') and not s.get('cutout'): continue  # doc scenes are not made in Flow
        for r in (s.get('refs', []) if s['kind'] in ('scene', 'bg') else []) + ([s['cutout']['cast']] if s.get('cutout') else []):
            if r in cast and r not in used: used.append(r)
    if which == 'refs':
        from cast_pick import form
        from style import ref_style
        return [dict(id=r, kind='ref', prompt=full_prompt(ref_style(form(cast[r])), f'{cast[r]["name"]}: {cast[r]["description"]}'), raw=f'{cast[r]["name"]}: {cast[r]["description"]}', refs=[], aspect='1:1',
                     out=os.path.join(ep.dir, 'refs', r)) for r in used]
    out, cuts = [], set()
    for s in scenes:
        if s['kind'] in ('scene', 'bg'):  # doc scenes are made later with HyperFrames (real readable text), never in Flow
            out.append(dict(id=s['id'], kind=s['kind'], prompt=full_prompt(s['kind'], s['prompt']), raw=s['prompt'], refs=[r for r in s.get('refs', []) if r in cast],
                            aspect=ASPECT[s['kind']], out=os.path.join(ep.dir, 'images', 'gen', s['id'])))
        c = s.get('cutout')
        if c and c['id'] not in cuts and c['cast'] in cast:
            cuts.add(c['id'])
            out.append(dict(id=c['id'], kind='cutout', prompt=full_prompt('cutout', f'{cast[c["cast"]]["name"]}, {c["pose"]}'), raw=f'{cast[c["cast"]]["name"]}, {c["pose"]}', refs=[c['cast']],
                            aspect='1:1', out=os.path.join(ep.dir, 'images', 'cut', c['id'])))
    return out


def finished(job):
    return any(os.path.exists(job['out'] + e) for e in ('.png', '.jpg'))


def place(src, job, ep=None):
    """Downloaded file -> final file of the job (cutout for kind cutout)."""
    os.makedirs(os.path.dirname(job['out']), exist_ok=True)
    if job['kind'] == 'cutout':
        from cutout import cut
        raw = job['out'] + '_raw.png'; Image.open(src).convert('RGB').save(raw)
        cut(raw, job['out'] + '.png', ep=ep); return job['out'] + '.png'
    im = Image.open(src)
    if job['kind'] == 'ref':
        dst = job['out'] + '.png'; im.convert('RGB').save(dst)
    else:
        dst = job['out'] + '.jpg'; im.convert('RGB').save(dst, quality=93)
    return dst


def run(ep_id, which, only=None, limit=None, log=print):
    ep = Episode(ep_id); C = ep.get('images', {}); backend = C.get('backend', 'flow')
    js = [j for j in jobs(ep, which) if not finished(j)]
    if only: js = [j for j in js if j['id'] in only]
    if limit: js = js[:limit]
    if not js:
        log(f'{which}: nothing to do'); return 0
    log(f'{which}: {len(js)} jobs, backend {backend}')
    st = load_state(ep)
    if backend == 'api':
        return _run_api(ep, js, st, log)
    if C.get('flow_mode', 'batch') == 'batch':
        return _run_batch(ep, js, st, C, log)
    return _run_flow(ep, js, st, C, log)


UPLOAD = '@upload:'  # approved ref that is the owner's own picture and is not in the Flow project yet


def send_uploads(ep, f, js, st, log):
    """Put the owner's own refs that these jobs need into the Flow project (once)."""
    for r in sorted({r for j in js for r in j['refs']}):
        t = st['approved'].get(r) or ''
        if t.startswith(UPLOAD): st['approved'][r] = f.upload(os.path.join(ep.dir, 'refs', 'approved', r + '.png'), t[len(UPLOAD):]); save_state(ep, st)


def approved(ep, st, r):
    """Flow title of the ref the owner approved (checkpoint 5), or None. Never use a ref that was not approved."""
    if not os.path.exists(os.path.join(ep.dir, 'refs', 'approved', r + '.png')): return None
    return st['approved'].get(r)


class RefsNotApproved(SystemExit):
    pass


def _gate(ep, st, js):
    miss = sorted({r for j in js for r in j['refs'] if not approved(ep, st, r)})
    if miss:
        raise RefsNotApproved('STOP: these refs are not approved yet: ' + ', '.join(miss) +
                              ' | ' + f'Run "delta cast {ep.id}" (checkpoint 5), pick one version for each, then run images again.')


def _run_api(ep, js, st, log):
    import gemini
    _gate(ep, st, js); n = 0
    for j in js:
        paths = [p for r in j['refs'] for p in [os.path.join(ep.dir, 'refs', 'approved', r + '.png')] if os.path.exists(p)]
        tmp = j['out'] + '_api.png'; os.makedirs(os.path.dirname(tmp), exist_ok=True)
        try:
            gemini.image(j['prompt'], paths, j['aspect'], tmp, what=j['id'])
        except gemini.QuotaError: raise
        except Exception as e:
            st['fails'][j['id']] = st['fails'].get(j['id'], 0) + 1; save_state(ep, st); log(f'{j["id"]}: failed ({str(e)[:150]})'); continue
        place(tmp, j, ep); os.remove(tmp); st['saved'][j['id']] = time.time(); save_state(ep, st); n += 1
        log(f'{j["id"]}: ok ({n}/{len(js)})')
    return n


def _run_flow(ep, js, st, C, log):
    from flow import Flow, FlowStop
    _gate(ep, st, js)
    f = Flow(C.get('flow_project') or __import__('new').flow_project(ep.id, ep.get('channel')), log=log, agent=C.get('flow_agent', True), model=C.get('flow_model', 'Nano Banana 2.1'))
    n = 0
    try:
        url = f.open_project(st.get('project_url'))
        st['project_url'] = url; save_state(ep, st); send_uploads(ep, f, js, st, log)
        f.setup(js[0]['aspect'])
        batch = C.get('batch', 6); pending = []
        for j in js:
            if j['id'] in st['urls'] and j['id'] not in st['saved']:
                pending.append(j); continue  # generated before a stop: only needs downloading
            for attempt in range(C.get('retries', 2) + 1):
                try:
                    u = f.generate(j['prompt'], [approved(ep, st, r) for r in j['refs']], j['aspect'])
                    st['urls'][j['id']] = u; save_state(ep, st); pending.append(j)
                    log(f'{j["id"]}: generated'); break
                except FlowStop: raise
                except Exception as e:
                    st['fails'][j['id']] = st['fails'].get(j['id'], 0) + 1; save_state(ep, st)
                    log(f'{j["id"]}: attempt {attempt + 1} failed ({str(e)[:120]})')
                    f.escape(); f.pg.reload(); f.pg.wait_for_timeout(5000); f.aspect = None; f.setup(j['aspect'])
            if len(pending) >= batch:
                n += _download(ep, f, pending, st, log); pending = []
        if pending: n += _download(ep, f, pending, st, log)
    finally:
        f.close()
    return n


def _download(ep, f, js, st, log):
    """ONE zip for the batch, then unzip, rename by job id, cutout."""
    dl = os.path.join(ep.dir, 'images', '_zips'); os.makedirs(dl, exist_ok=True)
    zp = os.path.join(dl, f'batch_{int(time.time())}.zip')
    items = [(j['id'], st['urls'][j['id']] + '=s0') for j in js]
    res = f.download_zip(items, zp)
    if res.get('failed'):
        log(f'zip: could not fetch {res["failed"]}, retrying them at normal size')
        items2 = [(i, st['urls'][i] + '=s1600') for i in res['failed']]
        zp2 = zp.replace('.zip', '_b.zip'); f.download_zip(items2, zp2); zips = [zp, zp2]
    else:
        zips = [zp]
    tmp = os.path.join(dl, '_x'); shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    for z in zips:
        with zipfile.ZipFile(z) as zf: zf.extractall(tmp)
    byid = {os.path.splitext(n)[0]: os.path.join(tmp, n) for n in os.listdir(tmp)}
    n = 0
    for j in js:
        if j['id'] not in byid: log(f'{j["id"]}: missing from zip'); continue
        dst = place(byid[j['id']], j, ep); st['saved'][j['id']] = time.time(); n += 1
        w, h = Image.open(dst).size; log(f'{j["id"]}: saved {os.path.basename(dst)} {w}x{h}')
    save_state(ep, st); shutil.rmtree(tmp, ignore_errors=True)
    return n


# ---------------------------------------------------------------- batch mode: ONE big prompt per part to the Flow agent
def _cast(ep):
    return {c['id']: c for c in json.load(open(os.path.join(ep.dir, 'cast.json'), encoding='utf-8'))}


def parts(js, max_items=30, max_refs=6):
    """Consecutive jobs, same aspect, at most max_items items and max_refs different refs per part."""
    out, cur, refs = [], [], set()
    for j in js:
        r2 = refs | set(j['refs'])
        if cur and (len(cur) >= max_items or len(r2) > max_refs or j['aspect'] != cur[0]['aspect']):
            out.append(cur); cur, refs, r2 = [], set(), set(j['refs'])
        cur.append(j); refs = r2
    if cur: out.append(cur)
    return out


def part_prompt(part, k, n, cast, model):
    from style import BASE, STYLE
    kinds = sorted({j.get('style', j['kind']) for j in part})
    refs = []
    for j in part:
        for r in j['refs']:
            if r not in refs: refs.append(r)
    import channel
    L = [f'Use the {model} image model for every image.',
         f'You are making the image library of {channel.get("images.context", "a video")}. This is PART {k} of {n}. Make ALL {len(part)} images listed below, one by one, without stopping and without asking me anything.',
         '', 'GLOBAL RULES (apply to every image):',
         '- Style: ' + BASE]
    for kd in kinds:
        L.append(f'- Items of type "{kd}": ' + STYLE[kd].replace(BASE, '').strip())
    L += ['- ' + r for r in channel.get('images.extra_rules', [])]
    L += ['- Each item is its OWN separate image, one image per item. Never sheets, grids, collages, variations or extra images.',
          '- Use the prompt of each item as written. Do not change the story of the item.',
          '- When an item lists refs, use the attached reference image of that character and keep it identical (same design, colours, clothes). Use ONLY the refs listed for that item, never the other references.',
          '- NAMING: name every image EXACTLY with its ID (for example "' + part[0]['id'] + '"), nothing else in the name. This is required.']
    if refs:
        L += ['', 'ATTACHED REFERENCES:']
        for r in refs:
            c = cast.get(r, {})
            L.append(f'- {r}: the attached image showing {c.get("name", r)} ({c.get("description", "")[:140]})')
    L += ['', f'ITEMS ({len(part)}):']
    for j in part:
        L.append(f'{j["id"]} [{j.get("style", j["kind"])}, {j["aspect"]}]: {j["raw"].strip()}' + (f' | refs: {", ".join(j["refs"])}' if j['refs'] else ''))
    L += ['', f'Start now with {part[0]["id"]} and continue until {part[-1]["id"]} is done. Name each image with its ID.']
    return '\n'.join(L)


def send_parts(ep, f, js, st, C, log, prompt_fn, label='part', attach=True, pdir=None, reuse_only=False):
    """Shared batch logic (scenes and cast versions), safe to resume:
    1) wait until the Flow agent is idle, 2) scan the WHOLE grid and reuse every image already named with a job id (never regenerate),
    3) split only what is left into parts, 4) per part: attach + check refs, send ONE prompt, wait, ONE zip."""
    from flow import AgentBatch, RefsNotAttached
    ab = AgentBatch(f); n = 0
    log('flow: waiting until the agent is idle...'); ab.wait_idle()
    have = ab.adopt([j['id'] for j in js])
    for i, (mid, url, title) in have.items():
        st['urls'][i] = url; st['titles'][i] = title
    save_state(ep, st)
    if have:
        log(f'flow: {len(have)} images already in the project, reused (not generated again): {sorted(have)}')
        n += _download(ep, f, [j for j in js if j['id'] in have], st, log)
    left = [j for j in js if j['id'] not in have]
    if reuse_only:
        log(f'flow: --reuse-only, nothing sent. Not in the project yet: {[j["id"] for j in left]}'); return n
    P = parts(left, C.get('part_items', 24), C.get('part_refs', 6)) if attach else _keep_groups(left, C.get('part_items', 24))
    for k, part in enumerate(P, 1):
        f.setup(part[0]['aspect'])
        text = prompt_fn(part, k, len(P))
        if pdir:
            os.makedirs(pdir, exist_ok=True)
            open(os.path.join(pdir, f'{label}_{k:02d}_{part[0]["id"]}.txt'), 'w', encoding='utf-8').write(text)
        refs = []
        for j in part:
            for r in j['refs']:
                if r not in refs: refs.append(r)
        ids = [j['id'] for j in part]
        titles = [approved(ep, st, r) for r in refs]
        log(f'{label} {k}/{len(P)}: {len(ids)} items; refs to attach: ' + (', '.join(f'{r} (Flow "{t}")' for r, t in zip(refs, titles)) or 'none'))

        def got(i, mid, url, title):
            if st['urls'].get(i) != url:
                st['urls'][i] = url; st['titles'][i] = title; save_state(ep, st); log(f'{i}: generated ("{title}")')
        try:
            found = ab.run(text, titles, ids, on_found=got)
        except RefsNotAttached as e:
            log(f'STOP: {label} {k} NOT sent, refs could not be attached: {e}'); raise SystemExit(1)
        if refs: log(f'{label} {k}: refs attached and checked: {", ".join(refs)}')
        missing = [i for i in ids if i not in found]
        if ab.unnamed: log(f'{label} {k}: {len(ab.unnamed)} images with other names: {[t for t, u in ab.unnamed][:10]}')
        if missing:
            log(f'{label} {k}: still missing {missing}')
            for i in missing: st['fails'][i] = st['fails'].get(i, 0) + 1
            save_state(ep, st)
        done = [j for j in part if j['id'] in found]
        if done: n += _download(ep, f, done, st, log)
    return n


def _keep_groups(js, max_items):
    """Parts that never split the versions of one character."""
    groups = {}
    for j in js: groups.setdefault(j.get('cast', j['id']), []).append(j)
    out, cur = [], []
    for g in groups.values():
        if cur and len(cur) + len(g) > max_items: out.append(cur); cur = []
        cur += g
    if cur: out.append(cur)
    return out


def _run_batch(ep, js, st, C, log):
    from flow import Flow
    cast = _cast(ep); model = C.get('flow_model', 'Nano Banana 2.1')
    _gate(ep, st, js)
    f = Flow(C.get('flow_project') or __import__('new').flow_project(ep.id, ep.get('channel')), log=log, agent=True, model=model)
    try:
        st['project_url'] = f.open_project(st.get('project_url')); save_state(ep, st); send_uploads(ep, f, js, st, log)
        return send_parts(ep, f, js, st, C, log, lambda part, k, n: part_prompt(part, k, n, cast, model),
                          label='part', pdir=os.path.join(ep.dir, 'images', 'prompts'))
    finally:
        f.close()
