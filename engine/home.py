"""Two folders (standard library only):
  ROOT  the code (a git clone, or the folder Claude Code installed the plugin in: replaced at every update)
  HOME  the workspace of the user: episodes, channels, library, models, tools, .env, Chrome profile (never replaced)

HOME is, in order: env DELTA_HOME, the code folder itself when it already holds episodes/, the folder written in ~/.delta/home, else ~/Delta."""
import os, shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POINTER = os.path.join(os.path.expanduser('~'), '.delta', 'home')


def find():
    if os.environ.get('DELTA_HOME'): return os.path.abspath(os.path.expanduser(os.environ['DELTA_HOME']))
    if os.path.isdir(os.path.join(ROOT, 'episodes')): return ROOT
    try:
        with open(POINTER, encoding='utf-8') as f: p = f.read().strip()
    except OSError: p = ''
    return os.path.abspath(p) if p else os.path.join(os.path.expanduser('~'), 'Delta')


HOME = find()


def ready():
    return os.path.isdir(os.path.join(HOME, 'episodes')) and os.path.isdir(os.path.join(HOME, 'channels'))


def init(path=None, log=print):
    """Make the workspace (only what is missing) and remember where it is."""
    home = os.path.abspath(os.path.expanduser(path)) if path else HOME
    for d in ('episodes', 'channels', 'library/sfx', 'library/music', 'library/mascot', 'radar'): os.makedirs(os.path.join(home, d), exist_ok=True)
    ch = os.path.join(home, 'channels')
    if not any(os.path.isfile(os.path.join(ch, c, 'profile.json')) for c in os.listdir(ch)):
        shutil.copytree(os.path.join(ROOT, 'examples', 'channel'), os.path.join(ch, 'my-channel'))
        with open(os.path.join(ch, 'active.txt'), 'w', encoding='utf-8') as f: f.write('my-channel')
        log('channel: my-channel (a neutral example; make it yours in channels/my-channel/profile.json)')
    env = os.path.join(home, '.env')
    if not os.path.exists(env): shutil.copy2(os.path.join(ROOT, '.env.example'), env)
    if home != ROOT and not os.environ.get('DELTA_HOME'):
        os.makedirs(os.path.dirname(POINTER), exist_ok=True)
        with open(POINTER, 'w', encoding='utf-8') as f: f.write(home)
    log(f'workspace: {home}\nkeys file: {env}'); return home
