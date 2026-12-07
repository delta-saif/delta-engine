"""Delta Studio.exe = this small launcher (PyInstaller). It starts the app with your own Python, so every engine
package (Playwright, faster-whisper, Kokoro, ...) is used as installed and updates need no new .exe.

Folder: the .exe's folder (or its parents) when it contains engine/boo.py, else the newest installed Claude Code plugin, else the folder saved at build time."""
import ctypes, glob, json, os, shutil, subprocess, sys


def _baked():
    try:
        return json.load(open(os.path.join(sys._MEIPASS, 'delta_build.json'), encoding='utf-8'))
    except Exception:
        return {}


def find_root(baked):
    d = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__))
    for _ in range(4):
        if os.path.exists(os.path.join(d, 'engine', 'boo.py')) and os.path.exists(os.path.join(d, 'studio', 'app.py')): return d
        d = os.path.dirname(d)
    plug = glob.glob(os.path.join(os.path.expanduser('~'), '.claude', 'plugins', 'cache', '*', 'delta', '*', 'studio', 'app.py'))  # a plugin update makes a new folder
    if plug: return os.path.dirname(os.path.dirname(max(plug, key=os.path.getmtime)))
    r = baked.get('root')
    return r if r and os.path.exists(os.path.join(r, 'studio', 'app.py')) else None


def find_python(baked):
    for p in (os.environ.get('BOO_PYTHON'), baked.get('pythonw'), shutil.which('pythonw'), shutil.which('python')):
        if p and os.path.exists(p): return p
    return None


def fail(msg):
    ctypes.windll.user32.MessageBoxW(0, msg, 'Delta Studio', 0x10)
    sys.exit(1)


def main():
    b = _baked(); root = find_root(b); py = find_python(b)
    if not root: fail('The Delta engine was not found. Tell Claude: build Delta Studio again.')
    if not py: fail('Python was not found. Install Python 3 (or set BOO_PYTHON to python.exe).')
    here = os.path.join(os.path.dirname(os.path.abspath(sys.executable)), '.studio'); os.makedirs(here, exist_ok=True)
    log = open(os.path.join(here, 'last_start.log'), 'w', encoding='utf-8')
    p = subprocess.Popen([py, os.path.join(root, 'studio', 'app.py')], cwd=root, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         creationflags=0x00000008 | 0x08000000)  # DETACHED_PROCESS | CREATE_NO_WINDOW
    try:
        p.wait(timeout=6)  # still running after 6 s = the window is open
    except subprocess.TimeoutExpired:
        return
    if p.returncode:
        fail('Delta Studio could not start. Details: .studio\\last_start.log\n\n' + open(log.name, encoding='utf-8', errors='replace').read()[-900:])


if __name__ == '__main__':
    main()
