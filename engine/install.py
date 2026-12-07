"""delta install epXX [build_dir]: copy a built draft into the CapCut project (config capcut.target).
Backs up the old draft, keeps the project's own id / platform fields. CapCut must be closed."""
import glob, json, os, shutil, subprocess, time
from common import Episode


def capcut_running():
    try:
        out = subprocess.run(['tasklist'], capture_output=True, text=True).stdout.lower()
    except OSError:
        return False
    return 'capcut' in out or 'jianying' in out


def latest_build(ep):
    ds = sorted(glob.glob(os.path.join(ep.dir, 'build', '*', '*', 'draft_content.json')), key=os.path.getmtime)
    if not ds:
        raise SystemExit('no build found: run delta build first')
    return ds[-1]


def install(ep_id, src=None, force=False):
    ep = Episode(ep_id)
    target = ep.get('capcut', {}).get('target')
    if not target:
        raise SystemExit('config capcut.target missing')
    if not os.path.isdir(target):
        raise SystemExit(f'CapCut project not found: {target}\n  Create an empty project with that name in CapCut, close CapCut, then retry.')
    if capcut_running() and not force:
        raise SystemExit('CapCut is running: close it first (a draft written while CapCut is open gets overwritten).')
    src = src or latest_build(ep)
    new = json.load(open(src, encoding='utf-8'))
    # every media path must exist on this PC
    bad = [m['path'] for k in ('videos', 'audios') for m in new['materials'].get(k, []) if m.get('path') and not os.path.exists(m['path'])]
    if bad:
        raise SystemExit(f'{len(bad)} media paths do not exist, e.g. {bad[:3]}')
    dc = os.path.join(target, 'draft_content.json')
    bk = os.path.join(target, '_boo_backup', str(int(time.time())))
    os.makedirs(bk, exist_ok=True)
    old = {}
    for f in ('draft_content.json', 'draft_meta_info.json'):
        p = os.path.join(target, f)
        if os.path.exists(p):
            shutil.copy(p, bk)
    if os.path.exists(dc):
        old = json.load(open(dc, encoding='utf-8'))
    if old.get('id'):
        new['id'] = old['id']
    for k in ('platform', 'last_modified_platform'):
        if k in old:
            new[k] = old[k]
    open(dc, 'w', encoding='utf-8').write(json.dumps(new, ensure_ascii=False))
    mp = os.path.join(target, 'draft_meta_info.json')
    if os.path.exists(mp):
        m = json.load(open(mp, encoding='utf-8'))
        m['tm_duration'] = new['duration']
        open(mp, 'w', encoding='utf-8').write(json.dumps(m, ensure_ascii=False))
    print(f'installed {src}\n  -> {target}  ({new["duration"] / 1e6:.1f}s, backup in {bk})')
