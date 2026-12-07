"""Installs everything in skills.json from its official source. Called by setup.ps1 / setup.sh.

  --check         show what would be installed, change nothing
  --only a,b      only these items        --skip a,b   leave these out
  --no-extras     leave out rembg, scenedetect and librosa (the engine then uses its old methods)
  --big           also allow downloads over 500 MB (BiRefNet model)

What is already installed is skipped. Nothing is deleted."""
import hashlib, os, shutil, sys, tempfile, urllib.request, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toolbox as T


def sh(args, cwd=None, timeout=3600, env=None):
    ok, out = T.run([str(a) for a in args], cwd=cwd, timeout=timeout, env=env)
    if not ok: raise RuntimeError(f'{os.path.basename(str(args[0]))} failed: ' + out[-600:])
    return out


def need(cmd):
    p = T.which(cmd)
    if not p: raise RuntimeError(f'{cmd} is needed first')
    return p


def fetch(url, dest, sha=None, size=None):
    os.makedirs(os.path.dirname(dest), exist_ok=True); tmp = dest + '.part'; h = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, 'wb') as f:
        while b := r.read(1 << 20): f.write(b); h.update(b)
    if (sha and h.hexdigest() != sha) or (size and os.path.getsize(tmp) != size):
        os.remove(tmp); raise RuntimeError('downloaded file does not match the expected checksum / size: ' + url)
    os.replace(tmp, dest)


def clone(it, dest):
    """Official repo at the pinned commit, with unchanged line endings (the patch needs them)."""
    git = need('git')
    if os.path.exists(dest): raise RuntimeError(f'{dest} exists but is incomplete: move it away, then run setup again')
    os.makedirs(os.path.dirname(dest), exist_ok=True); tmp = dest + '.part'
    if os.path.exists(tmp): raise RuntimeError(f'{tmp} is left from a stopped setup: move it away, then run setup again')
    sh([git, 'clone', '-q', '--filter=blob:none', '--no-checkout', '-c', 'core.autocrlf=false', it['source'], tmp])
    sh([git, 'checkout', '-q', it['commit']], cwd=tmp); os.rename(tmp, dest)


def new_venv(d, version=None):
    if not T.venv_python(d):
        if version: sh([need('uv'), 'venv', '--seed', '--python', version, d])
        else: sh([sys.executable, '-m', 'venv', d])
    return T.venv_python(d)


def install(it):
    k, m = it['kind'], it.get('method'); dest = T.expand(it['paths'][0]) if it.get('paths') else None
    if k == 'system':
        if not (T.WIN and T.which('winget')): raise RuntimeError('install it yourself: ' + it['other_systems'])
        base = [T.which('winget'), 'install', '--id', it['winget'], '-e', '--source', 'winget', '--accept-source-agreements', '--accept-package-agreements']
        try: sh(base + (['--version', it['version']] if it['version'] != 'any' else []))
        except RuntimeError:
            if it['version'] == 'any': raise
            sh(base)  # the tested version is no longer offered: newest one
    elif k == 'python': sh([sys.executable, '-m', 'pip', 'install', f"{it['name']}=={it['version']}"])
    elif k == 'extra-python': sh([new_venv(os.path.join(T.WORK, 'tools', 'py')), '-m', 'pip', 'install', it['pip']])
    elif k == 'own-skill': raise RuntimeError('this skill is part of the repo: restore the skills folder')
    elif m == 'hyperframes-skill':
        git = need('git')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            r = os.path.join(t, 'hf')
            sh([git, 'clone', '-q', '--filter=blob:none', '--no-checkout', '-c', 'core.autocrlf=false', it['source'], r])
            sh([git, 'sparse-checkout', 'set', '--no-cone', f"/skills/{it['name']}/"], cwd=r); sh([git, 'checkout', '-q', it['commit']], cwd=r)
            shutil.copytree(os.path.join(r, 'skills', it['name']), dest)
    elif m == 'clipper':
        d = T.home_of(it)
        if not d: clone(it, dest); d = dest
        s = T.patch_state(it, d)
        if s == 'clean': sh([need('git'), 'apply', os.path.join(T.ROOT, it['patch'])], cwd=d, env={'GIT_CEILING_DIRECTORIES': os.path.dirname(d)})
        elif s != 'applied': raise RuntimeError(f'the Windows patch does not fit {d} ({s}): its files were changed by hand or by an update')
    elif m == 'clipper-python': sh([new_venv(dest, it['version']), '-m', 'pip', 'install', *it['packages']])
    elif m == 'remotion':
        c = T.home_of(T.item('viral-shorts-clipper'))
        if not c: raise RuntimeError('viral-shorts-clipper is needed first')
        sh([need('npm.cmd' if T.WIN else 'npm'), 'ci'], cwd=os.path.join(c, 'remotion'))
    elif m == 'hyperframes-npm':
        if not T.npx(): raise RuntimeError('node is needed first')
        sh([T.npx(), '--yes', f"hyperframes@{it['version']}", '--version'])
    elif m == 'rea-video':
        d = T.home_of(it)
        if not d: clone(it, dest); d = dest
        sh([new_venv(os.path.join(d, '.venv')), '-m', 'pip', 'install', '-e', f".[{it['extras']}]"], cwd=d)
    elif m == 'whisper-cpp':
        if not T.WIN: raise RuntimeError('install it yourself: ' + it['other_systems'])
        z = os.path.join(dest, 'whisper-bin-x64.zip'); fetch(it['windows_url'], z, it['sha256'])
        with zipfile.ZipFile(z) as f: f.extractall(dest)
    elif m == 'fw-model': sh([sys.executable, '-c', "from faster_whisper.utils import download_model; download_model('small.en')"])
    elif it.get('files'):
        for f in it['files']:
            p = os.path.join(dest, f['name'])
            if not os.path.isfile(p) or f.get('size', os.path.getsize(p)) != os.path.getsize(p): fetch(f['url'], p, f.get('sha256'), f.get('size'))
    else: raise RuntimeError('no install method')


def telemetry(check):
    if T.telemetry_off(): print('  skip     HyperFrames usage reports: already off'); return True
    if check: print('  would    turn HyperFrames usage reports off'); return True
    if not T.npx(): print('  FAILED   HyperFrames usage reports: node is needed first'); return False
    T.run([T.npx(), '--yes', f"hyperframes@{T.item('hyperframes-npm')['version']}", 'telemetry', 'disable'], timeout=600)
    ok = T.telemetry_off(); print('  done     HyperFrames usage reports: off' if ok else '  FAILED   HyperFrames usage reports are still on'); return ok


def main(a):
    if '-h' in a or '--help' in a: print(__doc__); return 0
    def val(flag):  # "a,b" or "a b": PowerShell turns a,b into separate words
        out = []
        for x in a[a.index(flag) + 1:] if flag in a else []:
            if x.startswith('--'): break
            out += [y for y in x.split(',') if y]
        if flag in a and not out: raise SystemExit(flag + ' needs at least one name from skills.json')
        return set(out)
    check, only, skip, big = '--check' in a, val('--only'), val('--skip'), '--big' in a
    unknown = (only | skip) - {i['name'] for i in T.items()}
    if unknown: print('not in skills.json:', ', '.join(sorted(unknown))); return 1
    n = dict(skip=0, new=0, failed=0, left=0)
    print('Delta setup' + (' (check only, nothing is changed)' if check else ''))
    for it in T.items():
        name = it['name']
        if name in skip or (only and name not in only): continue
        if it['level'] == 'unused': print(f'  unused   {name}: optional, never installed (needs paid HeyGen)'); continue
        ok, detail = T.present(it)
        if ok: n['skip'] += 1; print(f'  skip     {name}: already installed ({detail})'); continue
        if it['level'] == 'extra' and '--no-extras' in a: n['left'] += 1; print(f'  left out {name}: not installed, the engine uses its old method'); continue
        if it.get('size_mb', 0) > T.BIG_MB and not big: n['left'] += 1; print(f"  left out {name}: {it['size_mb']} MB download, add --big to allow it"); continue
        if check: n['new'] += 1; print(f"  would    install {name} {it['version']} from {it['source']}  [{detail}]"); continue
        print(f"  install  {name} {it['version']} from {it['source']} ...", flush=True)
        try:
            install(it); ok, detail = T.present(it)
            if not ok: raise RuntimeError('installed, but still not found: ' + detail)
            n['new'] += 1; print(f'  done     {name}')
        except Exception as e:
            n['failed'] += 1; print(f'  FAILED   {name}: {e}')
    if not only or 'hyperframes-npm' in only: n['failed'] += not telemetry(check)
    env = os.path.join(T.WORK, '.env')
    if not os.path.exists(env): print('  todo     run delta init (workspace folder and .env)')
    print(f"\n{n['skip']} already installed, {n['new']} {'to install' if check else 'installed'}, {n['left']} left out, {n['failed']} failed.  Next: delta doctor")
    return 1 if n['failed'] else 0


if __name__ == '__main__':
    try: sys.stdout.reconfigure(encoding='utf-8')
    except Exception: pass
    sys.exit(main(sys.argv[1:]))
