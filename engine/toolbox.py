"""Where every skill / tool listed in skills.json lives (standard library only, so setup can run on a bare Python).

One copy rule: the first existing entry of an item's "paths" is the only copy the engine uses. Everything else
(synced copies, plugin copies, trash) is ignored."""
import importlib.metadata as md, json, os, shutil, subprocess, sys

from home import HOME as WORK, ROOT  # WORK = the user's workspace
HOME = os.path.expanduser('~')
WIN = os.name == 'nt'
ENV = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', HYPERFRAMES_NO_TELEMETRY='1')
BIG_MB = 500  # never download more than this without --big


def items():
    return json.load(open(os.path.join(ROOT, 'skills.json'), encoding='utf-8'))['items']


def item(name):
    return next(i for i in items() if i['name'] == name)


def expand(p):
    return os.path.normpath(p.replace('{engine}', ROOT).replace('{work}', WORK).replace('{home}', HOME))


def home_of(it):
    """The one copy the engine uses, or None."""
    return next((p for p in map(expand, it.get('paths', [])) if os.path.isdir(p)), None)


def user_env(name):
    """A variable of this process, or the one saved for the Windows user (set after this program started)."""
    if os.environ.get(name) or not WIN: return os.environ.get(name)
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as k: return winreg.QueryValueEx(k, name)[0]
    except OSError: return None


def _registry_path():
    """PATH as saved in Windows now (a program started before an install still has the old PATH)."""
    if not WIN: return ''
    import winreg
    out = []
    for root, key in ((winreg.HKEY_CURRENT_USER, 'Environment'), (winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment')):
        try:
            with winreg.OpenKey(root, key) as k: out.append(os.path.expandvars(winreg.QueryValueEx(k, 'Path')[0]))
        except OSError: pass
    return os.pathsep.join(out)


def which(cmd):
    if cmd == 'chrome':
        c = [os.environ.get('CHROME_PATH')] + [os.path.join(os.environ.get(v, ''), 'Google', 'Chrome', 'Application', 'chrome.exe') for v in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA')]
        c += ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', shutil.which('google-chrome'), shutil.which('google-chrome-stable')]
        return next((p for p in c if p and os.path.isfile(p)), None)
    return shutil.which(cmd) or shutil.which(cmd, path=_registry_path() or None)


def run(args, timeout=120, cwd=None, env=None):
    """(ok, output). Never raises."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout, cwd=cwd, env=dict(ENV, **(env or {})), stdin=subprocess.DEVNULL)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def venv_python(d):
    return next((p for p in (os.path.join(d, 'Scripts', 'python.exe'), os.path.join(d, 'bin', 'python')) if os.path.isfile(p)), None)


def extra_python():
    return venv_python(os.path.join(WORK, 'tools', 'py'))


def whisper_cli():
    d = home_of(item('whisper.cpp')); exe = 'whisper-cli.exe' if WIN else 'whisper-cli'
    for p in ([os.path.join(d, 'Release', exe), os.path.join(d, exe)] if d else []):
        if os.path.isfile(p): return p
    return which('whisper-cli')


def fw_model_dir():
    hub = os.environ.get('HF_HUB_CACHE') or os.path.join(os.environ.get('HF_HOME') or os.path.join(HOME, '.cache', 'huggingface'), 'hub')
    d = os.path.join(hub, 'models--Systran--faster-whisper-small.en', 'snapshots')
    return next((os.path.join(d, s) for s in (os.listdir(d) if os.path.isdir(d) else []) if os.path.exists(os.path.join(d, s, 'model.bin'))), None)


def patch_state(it, d):
    """'applied' | 'clean' (can be applied) | 'conflict' | 'no git'"""
    git = which('git'); p = os.path.join(ROOT, it['patch'])
    if not git: return 'no git'
    env = {'GIT_CEILING_DIRECTORIES': os.path.dirname(d)}  # never treat a parent repo as the target
    if run([git, 'apply', '-R', '--check', p], cwd=d, env=env)[0]: return 'applied'
    return 'clean' if run([git, 'apply', '--check', p], cwd=d, env=env)[0] else 'conflict'


def telemetry_off():
    try:
        return json.load(open(os.path.join(HOME, '.hyperframes', 'config.json'), encoding='utf-8')).get('telemetryEnabled') is False
    except (OSError, ValueError):
        return False


def npx():
    return which('npx.cmd' if WIN else 'npx')


def _version(have, want):
    return have if have == want or want == 'any' else f'{have} (tested with {want})'


def present(it):
    """(installed?, detail). Looks only, changes nothing."""
    k, m = it['kind'], it.get('method'); d = home_of(it)
    if k == 'system':
        p = which(it['command']); return bool(p), p or 'not found'
    if k == 'python':
        try: return True, _version(md.version(it['name']), it['version'])
        except md.PackageNotFoundError: return False, 'not installed in ' + sys.executable
    if k == 'extra-python':
        py = extra_python()
        if not py: return False, 'not installed'
        ok, out = run([py, '-c', f"import importlib.metadata as m; print(m.version('{it['name']}'))"])
        return ok, _version(out, it['version']) if ok else 'not installed'
    if k in ('skill', 'own-skill'):
        if not d or not os.path.isfile(os.path.join(d, 'SKILL.md')): return False, 'not found'
        if it.get('patch'):
            s = patch_state(it, d)
            if s != 'applied': return False, f'{d}: Windows patch not applied ({s})'
        return True, d
    if m == 'hyperframes-npm':
        n = npx(); ok, out = run([n, '--offline', '--yes', f"hyperframes@{it['version']}", '--version']) if n else (False, '')
        return ok, out.splitlines()[-1] if ok and out else 'not downloaded yet'
    if m == 'remotion':
        c = home_of(item('viral-shorts-clipper')); p = c and os.path.join(c, 'remotion', 'node_modules', 'remotion', 'package.json')
        if not p or not os.path.isfile(p): return False, 'not installed'
        return True, _version(json.load(open(p, encoding='utf-8'))['version'], it['version'])
    if m == 'clipper-python':
        py = d and venv_python(d); ok = bool(py) and run([py, '-c', 'import importlib.util as u,sys; sys.exit(any(u.find_spec(m) is None for m in %r))' % it['modules']])[0]
        return ok, d if ok else 'not installed'
    if m == 'rea-video':
        py = d and venv_python(os.path.join(d, '.venv')); ok = bool(py) and run([py, '-c', 'import rea_video, sherpa_onnx'])[0]
        return ok, d if ok else 'not installed (or its speech part [asr] is missing)'
    if m == 'whisper-cpp':
        p = whisper_cli(); return bool(p), p or 'not found'
    if m == 'fw-model':
        p = fw_model_dir(); return bool(p), p or 'not downloaded'
    if it.get('files'):
        if not d: d = expand(it['paths'][0])
        bad = [f['name'] for f in it['files'] if not os.path.isfile(os.path.join(d, f['name'])) or f.get('size', -1) not in (-1, os.path.getsize(os.path.join(d, f['name'])))]
        return not bad, 'missing or incomplete: ' + ', '.join(bad) if bad else d
    return False, 'unknown kind ' + k


def duplicates():
    """Other copies of the listed skills on this PC. They are only counted, never used or deleted."""
    names = {i['name'] for i in items() if i['kind'] in ('skill', 'own-skill')}; used = {home_of(i) for i in items()}; out = []
    for base in (os.path.join(HOME, '.claude', 'skills'), os.path.join(HOME, '.claude', 'plugins')):
        for d, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x not in ('node_modules', '.git')]
            if 'SKILL.md' in files and os.path.basename(d) in names and os.path.normpath(d) not in used: out.append(d)
    return out
