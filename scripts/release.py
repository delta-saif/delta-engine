"""Export a clean copy of the repo to dist/delta-engine. Only listed files are copied, then every file is scanned.

  python scripts/release.py          export + scan (stops when something personal is found)
  python scripts/release.py --scan   only scan this folder's public files

.private_terms (never exported): one word per line that must not appear in the repo, such as your name or your channel."""
import os, re, shutil, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'dist', 'delta-engine')
PUBLIC = ['.claude-plugin', 'commands', 'skills', 'engine', 'studio', 'examples', 'patches', 'scripts', 'tests', 'docs', 'README.md', 'LICENSE', 'skills.json',
          'setup.ps1', 'setup.sh', 'delta.bat', '.env.example', '.gitignore', '.gitattributes']
SKIP_DIRS = {'__pycache__'}; SKIP = {'engine/tools', 'studio/build', 'studio/screenshots'}
PATTERNS = {'e-mail address': r'[\w.+-]+@(?!example\.)[\w-]+\.(?:com|net|org|io|me|fr|ma)\b', 'home folder of a person': r'(?i)[a-z]:[\\/]+users[\\/]+\w+|/home/\w+|/Users/\w+',
            'API key': r'AIza[\w-]{30,}|sk-[\w-]{20,}|gh[pousr]_\w{30,}|(?m:^(?:\w+_KEY|\w+_TOKEN)=\S+)', 'private key': r'-----BEGIN [A-Z ]*PRIVATE KEY'}


def files(root):
    for top in PUBLIC:
        p = os.path.join(root, top)
        if os.path.isfile(p): yield top
        for b, ds, fs in os.walk(p):
            rel = os.path.relpath(b, root).replace('\\', '/')
            ds[:] = sorted(d for d in ds if d not in SKIP_DIRS and not d.startswith('backup_') and f'{rel}/{d}' not in SKIP)
            yield from (f'{rel}/{f}' for f in sorted(fs) if not re.search(r'\.(pyc|log|exe|bak)$|\.bak\d*\.', f))


def terms():
    try:
        with open(os.path.join(ROOT, '.private_terms'), encoding='utf-8') as f: return [l.strip() for l in f if l.strip()]
    except OSError: return []


def scan(root):
    """[(file, line, what)]. The found text is not printed: logs can be public."""
    bad = []; own = terms()
    for f in files(root):
        for t in own:
            if t.lower() in f.lower(): bad.append((f, 0, 'private word in the file name'))
        with open(os.path.join(root, f), 'rb') as h: raw = h.read()
        if b'\0' in raw[:8000]:  # pictures and fonts: only the private words
            low = raw.lower(); bad += [(f, 0, 'private word inside a binary file') for t in own if len(t) > 5 and t.lower().encode() in low]; continue
        for n, line in enumerate(raw.decode('utf-8', 'replace').splitlines(), 1):
            bad += [(f, n, k) for k, rx in PATTERNS.items() if re.search(rx, line)] + [(f, n, 'private word') for t in own if t.lower() in line.lower()]
    return bad


def main():
    bad = scan(ROOT); fs = list(files(ROOT))
    for f, n, what in bad: print(f'PERSONAL DATA  {f}:{n}  {what}')
    if bad: sys.exit(1)
    print(f'scan: {len(fs)} files, clean ({len(terms())} private words checked)')
    if '--scan' in sys.argv: return
    if os.path.isdir(OUT):  # keep a .git folder that may be there
        for x in os.listdir(OUT):
            p = os.path.join(OUT, x)
            if x != '.git': shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    for f in fs: d = os.path.join(OUT, f); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copyfile(os.path.join(ROOT, f), d)
    print(f'exported: {OUT}  ({sum(os.path.getsize(os.path.join(OUT, f)) for f in fs) / 1e6:.1f} MB)')


if __name__ == '__main__': main()
