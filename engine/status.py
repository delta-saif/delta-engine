"""delta status [epXX]: the state of the 10 stages of an episode, read only from its files (never changes anything).

States: done | running | waiting (a checkpoint waits for your pick) | error (the last run stopped there) | partial | todo.
The Studio app uses the same code, so the CLI and the app always agree."""
import ctypes, json, os, re, time
from common import Episode, EPISODES

STAGES = ['idea', 'title', 'script', 'voice_pick', 'voice', 'scenes', 'characters', 'images', 'build', 'thumbnail']
LABELS = {'idea': 'Idea', 'title': 'Title', 'script': 'Script', 'voice_pick': 'Voice pick', 'voice': 'Voice', 'scenes': 'Scenes',
          'characters': 'Characters', 'images': 'Images', 'build': 'Build', 'thumbnail': 'Thumbnail'}
CHECKPOINT = {'idea': 'idea', 'title': 'title', 'script': 'script', 'voice_pick': 'voice', 'characters': 'characters', 'thumbnail': 'thumbnail'}
LOCK = 'run.lock'


def _j(p, default=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return default


def pid_alive(pid):
    """Windows-safe (os.kill(pid, 0) would terminate the process on Windows)."""
    if not pid: return False
    if os.name != 'nt':
        try: os.kill(pid, 0); return True
        except OSError: return False
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h: return False
    code = ctypes.c_ulong(); ok = k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h)
    return bool(ok) and code.value == 259  # STILL_ACTIVE


def lock(ep_dir):
    """The running job of an episode: {pid, cmd, stage, started} or None (a stale lock is ignored)."""
    l = _j(os.path.join(ep_dir, LOCK))
    return l if l and pid_alive(l.get('pid')) else None


def write_lock(ep_dir, **kw):
    p = os.path.join(ep_dir, LOCK); l = _j(p, {}) if os.path.exists(p) else {}
    if l.get('pid') != os.getpid(): l = {'pid': os.getpid(), 'started': time.strftime('%Y-%m-%d %H:%M:%S')}
    l.update(kw); json.dump(l, open(p, 'w', encoding='utf-8'))


def clear_lock(ep_dir):
    p = os.path.join(ep_dir, LOCK)
    if os.path.exists(p) and (_j(p, {}) or {}).get('pid') == os.getpid(): os.remove(p)


def last_stop(ep_dir):
    """(stage, message) when the last run stopped with an error, else None."""
    p = os.path.join(ep_dir, 'run.log')
    if not os.path.exists(p): return None
    with open(p, encoding='utf-8', errors='replace') as f:
        f.seek(max(0, os.path.getsize(p) - 60000)); tail = f.read()
    i = tail.rfind('--- boo run')
    if i >= 0: tail = tail[i:]
    m = None
    for m in re.finditer(r'STOPPED at stage (\w+): (.*)', tail): pass
    return (m.group(1), m.group(2).strip()) if m else None


def _detail_voice(ep):
    from voice import chunk_dir
    cp = ep.path(ep.get('voice', {}).get('chunks', 'chunks.json'))
    total = len(_j(cp, []) or [])
    cd = chunk_dir(ep)
    done = sum(1 for i in range(total) if os.path.exists(os.path.join(cd, f'chunk_{i:02d}.wav')))
    return done, total


def episode_status(ep_id):
    ep = Episode(ep_id); d = ep.dir
    dec = _j(os.path.join(d, 'decisions.json'), {}) or {}
    pend = (_j(os.path.join(d, 'pending.json'), {}) or {}).get('checkpoint')
    lk = lock(d); stop = last_stop(d)
    out = {}
    for s in STAGES:
        st, info = 'todo', ''
        cp = CHECKPOINT.get(s)
        if s == 'characters':
            if os.path.exists(os.path.join(d, 'cast.json')):
                try:
                    import images as I
                    stt = I.load_state(ep); cast = [j['id'] for j in I.jobs(ep, 'refs')]
                    ok = [r for r in cast if I.approved(ep, stt, r)]
                    info = f'{len(ok)}/{len(cast)} approved'
                    st = 'done' if cast and len(ok) == len(cast) else ('partial' if ok else 'todo')
                except Exception as e:
                    info = f'? ({str(e)[:60]})'
        elif cp:
            if cp in dec:
                st = 'done'; info = (f'version {dec[cp].get("value")}' if cp == 'script' else f'variant {dec[cp].get("value")}' if cp == 'thumbnail' else str(dec[cp].get('value') or dec[cp].get('label') or ''))[:80]
            elif os.path.exists(os.path.join(d, 'checkpoints', cp + '.json')):
                st = 'waiting' if pend == cp else 'partial'; info = 'options ready, pick one'
        elif s == 'voice':
            from run import _vo_done
            if _vo_done(ep): st = 'done'
            else:
                n, t = _detail_voice(ep)
                if n: st, info = 'partial', f'{n}/{t} chunks'
                elif t: info = f'0/{t} chunks'
            if st == 'done': info = ep.get('tts_backend', '') + ' voice'
        elif s == 'scenes':
            sp = ep.path(ep.get('scenes', 'scenes.json'))
            if os.path.exists(sp) and os.path.exists(os.path.join(d, 'cast.json')):
                st = 'done'; info = f'{len(_j(sp, []) or [])} shots'
            elif os.path.exists(sp): st, info = 'partial', 'scenes.json without cast.json'
        elif s == 'images':
            if os.path.exists(ep.path(ep.get('scenes', 'scenes.json'))) and os.path.exists(os.path.join(d, 'cast.json')):
                try:
                    import images as I
                    js = I.jobs(ep, 'images'); left = [j for j in js if not I.finished(j)]
                    info = f'{len(js) - len(left)}/{len(js)} images'
                    st = 'done' if js and not left else ('partial' if len(left) < len(js) else 'todo')
                except Exception as e:
                    info = f'? ({str(e)[:60]})'
        elif s == 'build':
            lb = _j(os.path.join(d, 'build', 'last_build.json'))
            if lb: st = 'done'; info = f'{lb.get("duration", 0) / 60:.1f} min, {lb.get("shots", "?")} shots'
        if pend == cp and cp and st != 'done': st = 'waiting'
        out[s] = {'state': st, 'info': info, 'label': LABELS[s]}
    # episodes made before the checkpoints existed: a checkpoint with no options whose later stages already started was decided by hand
    for i, s in enumerate(STAGES[:-1]):
        if CHECKPOINT.get(s) and s != 'characters' and out[s]['state'] == 'todo' and any(out[t]['state'] != 'todo' for t in STAGES[i + 1:]):
            out[s].update(state='done', info='decided before checkpoints')
    if stop and out.get(stop[0], {}).get('state') != 'done':
        out[stop[0]].update(state='error', info=stop[1][:300])
    if lk:
        rs = lk.get('stage')
        if rs in out: out[rs]['state'] = 'running'
    if ep.get('imported'):  # made before the engine: finished by hand
        for s in STAGES: out[s].update(state='done', info='imported')
    cur = next((s for s in STAGES if out[s]['state'] != 'done'), None)
    return {'id': ep_id, 'title': ep.get('title') or ep.get('topic') or ep_id, 'topic': ep.get('topic', ''), 'channel': ep.get('channel', ''),
            'stages': out, 'current': cur, 'pending': pend, 'running': lk, 'imported': bool(ep.get('imported')), 'archived': ep_id in archived(), 'done': sum(1 for s in STAGES if out[s]['state'] == 'done'),
            'updated': os.path.getmtime(os.path.join(d, 'config.json'))}


ARCHIVE = os.path.join(os.path.dirname(EPISODES), '.studio', 'archived.json')


def archived():
    """Episodes hidden in Delta Studio (their files stay where they are)."""
    return _j(ARCHIVE, []) or []


def set_archived(ep_id, on):
    a = [x for x in archived() if x != ep_id] + ([ep_id] if on else []); os.makedirs(os.path.dirname(ARCHIVE), exist_ok=True)
    with open(ARCHIVE, 'w', encoding='utf-8') as f: json.dump(sorted(a), f)


def episodes():
    """Episode ids: folders of episodes/ with a config.json (folders starting with _ are skipped)."""
    return sorted(x for x in os.listdir(EPISODES) if not x.startswith('_') and os.path.exists(os.path.join(EPISODES, x, 'config.json')))


ICON = {'done': '[x]', 'running': '[>]', 'waiting': '[?]', 'error': '[!]', 'partial': '[~]', 'todo': '[ ]'}


def show(ep_id=None, log=print):
    for e in ([ep_id] if ep_id else episodes()):
        s = episode_status(e)
        log(f'{e}  {s["title"]}  ({s["done"]}/10 done)' + (f'  RUNNING pid {s["running"]["pid"]}' if s['running'] else ''))
        for k in STAGES:
            v = s['stages'][k]; log(f'   {ICON[v["state"]]} {v["label"]:<11} {v["state"]:<8} {v["info"]}')
