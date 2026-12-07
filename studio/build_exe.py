"""Build "Delta Studio.exe" (PyInstaller launcher with the Delta icon) and a desktop shortcut.

  python studio/build_exe.py              build + shortcut
  python studio/build_exe.py --no-shortcut"""
import json, os, shutil, subprocess, sys

STUDIO = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(STUDIO)
sys.path.insert(0, os.path.join(ROOT, 'engine'))
from home import HOME  # noqa: E402  the workspace: a plugin folder is replaced at every update
OUT = os.path.join(HOME, 'Delta Studio.exe'); ICO = os.path.join(STUDIO, 'assets', 'delta.ico')
WORK = os.path.join(HOME, '.cache', 'studio_build')


def shortcut():
    ps = ("$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Delta Studio.lnk')); "
          f"$s.TargetPath='{OUT}'; $s.WorkingDirectory='{HOME}'; $s.IconLocation='{ICO},0'; $s.Description='Delta Studio'; $s.Save(); (Join-Path $d 'Delta Studio.lnk')")
    r = subprocess.run(['powershell', '-NoProfile', '-Command', ps], capture_output=True, text=True)
    if r.returncode: raise SystemExit('shortcut failed: ' + r.stderr)
    print('desktop shortcut:', r.stdout.strip())


def main():
    os.makedirs(WORK, exist_ok=True)
    pyw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
    data = os.path.join(WORK, 'delta_build.json')
    json.dump({'root': ROOT, 'pythonw': pyw if os.path.exists(pyw) else sys.executable}, open(data, 'w', encoding='utf-8'))
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--noconsole', '--name', 'Delta Studio',
                    '--icon', ICO, '--add-data', f'{data}{os.pathsep}.', '--distpath', os.path.join(WORK, 'dist'), '--workpath', os.path.join(WORK, 'work'),
                    '--specpath', WORK, os.path.join(STUDIO, 'launcher.py')], check=True, cwd=WORK)
    built = os.path.join(WORK, 'dist', 'Delta Studio.exe')
    if os.path.exists(OUT): shutil.copy2(OUT, OUT.replace('.exe', '.old.exe'))
    shutil.copy2(built, OUT); print('exe:', OUT, f'({os.path.getsize(OUT) / 1e6:.1f} MB)')
    if '--no-shortcut' not in sys.argv: shortcut()


if __name__ == '__main__':
    main()
