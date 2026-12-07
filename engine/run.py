"""delta run epXX [--auto] [--until STAGE]: the whole chain, resumable. Stops at each checkpoint until the owner picks.
Log: episodes/epXX/run.log"""
import json, os, re, sys, time
from common import Episode
import checkpoints as CP

STAGES = ['idea', 'title', 'script', 'voice_pick', 'voice', 'scenes', 'characters', 'images', 'build', 'thumbnail']


class Tee:
    def __init__(self, path): self.f = open(path, 'a', encoding='utf-8'); self.out = sys.stdout

    def __call__(self, msg):
        msg = str(msg); self.out.write(msg + '\n'); self.out.flush()
        self.f.write(time.strftime('%H:%M:%S ') + msg + '\n'); self.f.flush()


def _vo_done(ep):
    p = ep.path(ep.get('vo', 'vo/vo_full.wav')); s = ep.path(ep.get('starts', 'vo/starts.json'))
    if not (os.path.exists(p) and os.path.exists(s)): return False
    try: return len(json.load(open(s))) >= len(ep.lines())
    except Exception: return False


def _chapters(ep, log):
    """chapters_grid / chapter_names from the script ("Number one. SCP-173. ...") when the config has none."""
    if ep.get('chapters_grid'): return
    grid, names = {}, {}
    import channel; rx = channel.get('script.chapter_regex', r'Number (\w+)\.\s*([^.]+(?:\.\d+)?)', ep.get('channel'))
    for i, l in enumerate(ep.lines()):
        m = re.match(rx, l)
        if m:
            k = len(grid) + 1; grid[str(i)] = k; names[str(k)] = m.group(2).strip()
    if grid:
        ep.cfg['chapters_grid'] = grid; ep.cfg['chapter_names'] = names; CP.save_cfg(ep)
        log(f'scenes: {len(grid)} chapters found in the script: {list(names.values())}')


def stage(ep, s, auto, log, new_voice=False):
    """True = done / continue, False = stop (waiting for a pick)."""
    if s in ('idea', 'title', 'script', 'thumbnail'):
        return CP.checkpoint(ep, s, auto, log)
    if s == 'voice_pick':
        return CP.checkpoint(ep, 'voice', auto, log, new_voice=new_voice)
    if s == 'characters':
        return CP.checkpoint(ep, 'characters', auto, log)
    if s == 'voice':
        if _vo_done(ep): return True
        from voice import voice; voice(ep.id); return True
    if s == 'scenes':
        if os.path.exists(ep.path(ep.get('scenes', 'scenes.json'))) and os.path.exists(os.path.join(ep.dir, 'cast.json')): return True
        _chapters(ep, log)
        from scenes import scenes; scenes(ep.id); return True
    if s == 'images':
        import images
        n_left = [j for j in images.jobs(ep, 'images') if not images.finished(j)]
        if not n_left: return True
        images.run(ep.id, 'images', limit=ep.get('run_image_limit'), log=log)
        return not [j for j in images.jobs(ep, 'images') if not images.finished(j)] or bool(ep.get('run_image_limit'))
    if s == 'build':
        import sounds; sounds.get_all(ep.id, log)
        g = ep.path(ep.get('grid_json', 'images/ui/grid.json')); names = ep.get('chapter_names') or {}
        if names and not os.path.exists(g):
            from stub import grid_images; os.makedirs(os.path.dirname(g), exist_ok=True); grid_images(os.path.dirname(g), [names[k].upper() for k in sorted(names, key=int)])
        from build import build; build(ep.id); return True
    raise SystemExit(f'unknown stage {s}')


def run(ep_id, auto=False, until=None, new_voice=False, only=None):
    """only=STAGE: run that one stage (Studio's stage buttons). A run.lock {pid, stage} tells Studio / "delta status" what runs."""
    import status, text
    from notify import notify
    if auto: text.UNATTENDED = True  # nobody is there: claude -p writes the texts
    ep = Episode(ep_id); name = f"{ep_id.upper()} · {ep.get('title') or ep_id}"; log = Tee(os.path.join(ep.dir, 'run.log'))
    if only and only not in STAGES: raise SystemExit(f'unknown stage {only}; stages: {" ".join(STAGES)}')
    lk = status.lock(ep.dir)
    if lk and lk.get('pid') != os.getpid():
        log(f'run: {ep_id} is already running (pid {lk["pid"]}, stage {lk.get("stage")}): nothing started'); return False
    log(f'--- boo run {ep_id}' + (f' --stage {only}' if only else '') + (' --auto' if auto else '') + (f' --until {until}' if until else '') + (' --new-voice' if new_voice else ''))
    try:
        for s in ([only] if only else STAGES):
            ep = Episode(ep_id)  # config may have changed in the previous stage
            status.write_lock(ep.dir, stage=s, cmd='run')
            try:
                ok = stage(ep, s, auto, log, new_voice)
            except text.NeedsClaude as e:
                log(f'run: {e}'); notify(f'Claude writes: {status.LABELS[s]}', name); return False
            except SystemExit as e:
                log(f'STOPPED at stage {s}: {e}'); notify(f'Stopped at {status.LABELS[s]}', f'{name}\n{e}'); return False
            except Exception as e:
                import traceback; log(traceback.format_exc()); log(f'STOPPED at stage {s}: {type(e).__name__}: {e}'); notify(f'Failed at {status.LABELS[s]}', f'{name}\n{e}'); return False
            if not ok:
                log(f'run: waiting at checkpoint "{s}". After your pick, run "delta run {ep_id}" again.'); notify(f'Your pick: {status.LABELS[s]}' if s in status.CHECKPOINT else f'{status.LABELS[s]}: not finished', name); return False
            log(f'stage {s}: ok')
            if until and s == until:
                log(f'run: stopped after {s} (--until)'); notify(f'{status.LABELS[s]} is done', name); return True
        if only: notify(f'{status.LABELS[only]} is done', name); return True
        notify('Episode finished', name)
        log('run: all stages done. Install with "delta install ' + ep_id + '" (CapCut closed).')
        return True
    finally:
        status.clear_lock(ep.dir)
