"""Delta Studio backend: FastAPI over the Delta engine CLI.

Every action runs the CLI ("python engine/boo.py ...") as a separate process, so a crash in a stage never takes the app down
and the app does exactly what the CLI does. Status is read from the episode files (engine/status.py).
Bound to 127.0.0.1 only. Every /api call needs the session token (X-Delta-Token) that only the app page knows,
so other web pages open in a browser cannot start jobs or change settings."""
import csv, json, os, re, secrets, shutil, subprocess, sys, tempfile, threading, time, urllib.parse
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

STUDIO = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(STUDIO)
ENGINE = os.path.join(ROOT, 'engine')
WEB = os.path.join(STUDIO, 'web')
sys.path.insert(0, ENGINE)
from home import HOME  # noqa: E402  the user's workspace (ROOT is the code)
DATA = os.path.join(HOME, '.studio')          # job logs (not in git)
JOBS_DIR = os.path.join(DATA, 'jobs')
import status as ST  # noqa: E402
import channel as CH  # noqa: E402
import toolbox as T  # noqa: E402
import quota as Q  # noqa: E402
import sounds as SO  # noqa: E402
from notify import notify, SETTINGS as APP_SETTINGS  # noqa: E402

TOKEN = secrets.token_urlsafe(24)
EP_RE = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
app = FastAPI(title='Delta Studio', docs_url=None, redoc_url=None, openapi_url=None)


def python_exe():
    """The Python that runs the engine (the packaged launcher is not a Python)."""
    if os.environ.get('BOO_PYTHON'): return os.environ['BOO_PYTHON']
    exe = sys.executable
    if getattr(sys, 'frozen', False) or os.path.basename(exe).lower().startswith('pythonw'):
        alt = os.path.join(os.path.dirname(exe), 'python.exe')
        return alt if os.path.exists(alt) else (shutil.which('python') or exe)
    return exe


# ------------------------------------------------------------------ security
@app.middleware('http')
async def guard(request: Request, call_next):
    host = (request.headers.get('host') or '').split(':')[0]
    if host not in ('127.0.0.1', 'localhost'):
        return JSONResponse({'error': 'bad host'}, 403)
    p = request.url.path
    if p.startswith('/api/') and not p.startswith('/api/media') and request.headers.get('x-delta-token') != TOKEN:
        return JSONResponse({'error': 'missing token'}, 403)
    return await call_next(request)


def _ep(ep_id):
    if not EP_RE.match(ep_id or '') or not os.path.exists(os.path.join(HOME, 'episodes', ep_id, 'config.json')):
        raise HTTPException(404, f'no episode {ep_id}')
    return ep_id


# ------------------------------------------------------------------ jobs
class Job:
    def __init__(self, jid, args, ep=None, kind='', label=''):
        self.id, self.args, self.ep, self.kind, self.label = jid, args, ep, kind, label
        self.log = os.path.join(JOBS_DIR, jid + '.log'); self.started = time.time(); self.code = None; self.proc = None; self.stopped = False

    def info(self):
        return {'id': self.id, 'ep': self.ep, 'kind': self.kind, 'label': self.label, 'args': self.args, 'started': self.started,
                'running': self.code is None, 'code': self.code}


JOBS = {}
_LOCK = threading.Lock()


def start_job(args, ep=None, kind='', label=''):
    """Run "python engine/boo.py <args>" in the background; output -> .studio/jobs/<id>.log. One job per episode."""
    with _LOCK:
        if ep:
            busy = [j for j in JOBS.values() if j.ep == ep and j.code is None]
            lk = ST.lock(os.path.join(HOME, 'episodes', ep))
            if busy or lk:
                raise HTTPException(409, f'{ep} is already running ' + (f'({busy[0].label})' if busy else f'(pid {lk["pid"]}, stage {lk.get("stage")})'))
        os.makedirs(JOBS_DIR, exist_ok=True)
        jid = time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(2) + '-' + (ep or kind)
        j = Job(jid, args, ep, kind, label or ' '.join(args)); JOBS[jid] = j
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUNBUFFERED='1')
    f = open(j.log, 'w', encoding='utf-8')
    f.write(f'$ delta {" ".join(args)}\n'); f.flush()
    j.proc = subprocess.Popen([python_exe(), '-u', os.path.join(ENGINE, 'boo.py')] + args, cwd=HOME, stdout=f, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    def wait():
        j.code = j.proc.wait()
        with open(j.log, 'a', encoding='utf-8') as g:
            g.write(f'\n[exit code {j.code}' + (': waiting for your pick' if j.code == 2 and args[0] == 'run' else '') + ']\n')
        f.close()
        if kind in ('radar', 'doctor', 'install') and not j.stopped:  # episode runs send their own notification
            n = {'radar': 'Radar scan', 'doctor': 'Doctor check', 'install': 'CapCut project'}[kind]
            notify(f'{n}: ' + ('done' if not j.code else 'look at the problems' if kind == 'doctor' else 'failed'), label if kind == 'install' else '')
    threading.Thread(target=wait, daemon=True).start()
    return j


def run_now(args, timeout=120):
    """Short CLI call (a pick): run it and return its output."""
    r = subprocess.run([python_exe(), os.path.join(ENGINE, 'boo.py')] + args, cwd=HOME, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=timeout, env=dict(os.environ, PYTHONIOENCODING='utf-8'),
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return r.returncode, (r.stdout + r.stderr).strip()


def _old_jobs(ep):
    """Job logs on disk from earlier sessions (newest first)."""
    if not os.path.isdir(JOBS_DIR): return []
    return sorted((x for x in os.listdir(JOBS_DIR) if x.endswith('-' + ep + '.log')), reverse=True)


@app.get('/api/jobs')
def jobs(ep: str = None):
    return [j.info() for j in sorted(JOBS.values(), key=lambda j: -j.started) if not ep or j.ep == ep]


@app.get('/api/jobs/{jid}/log')
def job_log(jid: str, offset: int = 0):
    j = JOBS.get(jid)
    p = j.log if j else os.path.join(JOBS_DIR, os.path.basename(jid) + '.log')
    if not os.path.exists(p): raise HTTPException(404, 'no log')
    with open(p, 'rb') as f:
        f.seek(offset); data = f.read()
    return {'text': data.decode('utf-8', 'replace'), 'offset': offset + len(data), 'running': bool(j and j.code is None),
            'code': j.code if j else None}


@app.get('/api/episodes/{ep}/runlog')
def run_log(ep: str, offset: int = -1):
    """episodes/epXX/run.log (every "delta run", also the ones started in a terminal). offset -1 = the last 20 KB."""
    _ep(ep); p = os.path.join(HOME, 'episodes', ep, 'run.log')
    if not os.path.exists(p): return {'text': '', 'offset': 0, 'running': False, 'code': None}
    size = os.path.getsize(p)
    if offset < 0: offset = max(0, size - 20000)
    with open(p, 'rb') as f:
        f.seek(offset); data = f.read()
    return {'text': data.decode('utf-8', 'replace'), 'offset': offset + len(data), 'running': False, 'code': None}


@app.post('/api/jobs/{jid}/stop')
def job_stop(jid: str):
    j = JOBS.get(jid)
    if not j or j.code is not None: raise HTTPException(404, 'job not running')
    j.stopped = True
    if os.name == 'nt': subprocess.run(['taskkill', '/T', '/F', '/PID', str(j.proc.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else: j.proc.terminate()
    with open(j.log, 'a', encoding='utf-8') as g: g.write('\n[stopped from Delta Studio]\n')
    return {'ok': True}


# ------------------------------------------------------------------ media (only files of the workspace, the engine's own pictures and the user's sound folders)
ALLOWED = [os.path.join(HOME, d) for d in ('episodes', 'library', 'channels', 'radar')] + [os.path.join(ENGINE, 'assets')]
MEDIA = ('.png', '.jpg', '.jpeg', '.webp', '.mp4') + SO.EXT


def _inside(p, d):
    try: p, d = os.path.normcase(os.path.realpath(p)), os.path.normcase(os.path.realpath(d)); return os.path.commonpath([p, d]) == d
    except ValueError: return False  # another drive


def media_url(p):
    if not p: return None
    p = os.path.abspath(p); q = os.path.relpath(p, HOME) if _inside(p, HOME) else p
    return '/api/media?p=' + urllib.parse.quote(q.replace('\\', '/')) + f'&v={int(os.path.getmtime(p)) if os.path.exists(p) else 0}'


@app.get('/api/media')
def media(p: str):
    full = os.path.realpath(os.path.join(HOME, p))
    if not full.lower().endswith(MEDIA) or not any(_inside(full, a) for a in ALLOWED + SO.folders()) or not os.path.isfile(full):
        raise HTTPException(404, 'not found')
    return FileResponse(full)


# ------------------------------------------------------------------ profile, episodes
@app.get('/api/profile')
def profile():
    P = CH.load(fresh=True)
    return {'id': P.get('id'), 'name': P.get('name'), 'ui': P.get('ui', {}), 'stages': ST.STAGES, 'labels': ST.LABELS}


@app.get('/api/episodes')
def episodes():
    out = []
    for e in ST.episodes():
        try: out.append(ST.episode_status(e))
        except Exception as ex: out.append({'id': e, 'title': e, 'error': str(ex)[:200], 'stages': {}})
    out.sort(key=lambda s: -s.get('updated', 0))
    return out


@app.post('/api/episodes')
async def new_episode(req: Request):
    b = await req.json()
    ep, topic, idea = (b.get('id') or '').strip(), (b.get('topic') or '').strip(), (b.get('idea') or '').strip() or None
    if not EP_RE.match(ep): raise HTTPException(400, 'episode id: letters, digits, - and _ only (e.g. ep03)')
    if os.path.exists(os.path.join(HOME, 'episodes', ep, 'config.json')): raise HTTPException(409, f'{ep} already exists')
    if not topic: raise HTTPException(400, 'topic is empty')
    code, out = run_now(['new', ep, topic] + (['--idea', idea] if idea else []))
    if code: raise HTTPException(500, out[-600:])
    return {'ok': True, 'id': ep, 'out': out}


def _next_ep_id():
    ids = [int(m.group(1)) for e in ST.episodes() if (m := re.match(r'ep(\d+)$', e))]
    n = 1 + max([i for i in ids if i < 90] or [0])
    return f'ep{n:02d}'


@app.get('/api/next-id')
def next_id():
    return {'id': _next_ep_id()}


@app.get('/api/episodes/{ep}')
def episode(ep: str):
    _ep(ep); s = ST.episode_status(ep)
    s['jobs'] = jobs(ep)
    import write
    e = ST.Episode(ep); s['old_logs'] = _old_jobs(ep)[:5]; s['quota'] = Q.today() if e.get('tts_backend') == 'gemini' else None
    try: s['claude'] = write.next_text(e)  # the text Claude has to write now
    except Exception: s['claude'] = None
    return s


@app.post('/api/episodes/{ep}/run')
async def run(ep: str, req: Request):
    _ep(ep); b = await req.json()
    args = ['run', ep]
    if b.get('stage'):
        if b['stage'] not in ST.STAGES: raise HTTPException(400, 'unknown stage')
        args += ['--stage', b['stage']]
    if b.get('until'):
        if b['until'] not in ST.STAGES: raise HTTPException(400, 'unknown stage')
        args += ['--until', b['until']]
    if b.get('auto'): args.append('--auto')
    if b.get('new_voice'): args.append('--new-voice')
    j = start_job(args, ep=ep, kind='run', label=('stage ' + b['stage']) if b.get('stage') else 'run' + (f' until {b["until"]}' if b.get('until') else ''))
    return j.info()


# ------------------------------------------------------------------ checkpoints
def _read(p, limit=200000):
    try: return open(p, encoding='utf-8', errors='replace').read()[:limit]
    except Exception: return ''


@app.get('/api/episodes/{ep}/checkpoint/{name}')
def checkpoint(ep: str, name: str):
    _ep(ep); d = os.path.join(HOME, 'episodes', ep)
    dec = ST._j(os.path.join(d, 'decisions.json'), {}) or {}
    if name == 'characters':
        return _characters(ep, d)
    o = ST._j(os.path.join(d, 'checkpoints', name + '.json'))
    if not o: return {'name': name, 'options': [], 'note': 'No options yet: run this stage to make them.', 'decided': dec.get(name)}
    for x in o['options']:
        f = x.get('file')
        if name == 'script' and f:
            t = _read(f); x['text'] = t; x['words'] = len(t.split())
        elif name == 'voice' and f:
            x['audio'] = media_url(f)
        elif name == 'thumbnail' and f:
            small = f.replace('_4k.jpg', '_720.jpg')
            x['image'] = media_url(small if os.path.exists(small) else f); x['image_4k'] = media_url(f)
    if name == 'script':
        o['outline'] = _read(os.path.join(d, 'checkpoints', 'script', 'outline.md'))
    o['decided'] = dec.get(name)
    return o


def _characters(ep, d):
    import cast_pick as C
    import images as I
    cast = ST._j(os.path.join(d, 'cast.json'), []) or []; e = ST.Episode(ep)
    if not cast: return {'name': 'characters', 'rows': []}
    dec = (ST._j(os.path.join(d, 'decisions.json'), {}) or {}).get('characters', {})
    try: used = {j['id'] for j in I.jobs(e, 'refs')}
    except Exception: used = {c['id'] for c in cast}
    m, bad, rows = C.load_manifest(e), C.problems(e), []
    for c in [c for c in cast if c['id'] in used]:
        vs = []
        for v in C.versions_of(e, c['id']):
            cid = f'{c["id"]}_v{v}'; state, why = C.verdict(e, cid, m, bad)
            vs.append({'n': v, 'image': media_url(os.path.join(C.cand_dir(e), cid + '.png')), 'state': state, 'why': why, 'fact': cid in bad, 'notes': m.get(cid, {}).get('notes', '')})
        ap = os.path.join(d, 'refs', 'approved', c['id'] + '.png'); x = dec.get(c['id']) or {}; ok = os.path.exists(ap)
        rows.append({'id': c['id'], 'name': c.get('name', ''), 'form': C.form(c), 'description': c.get('description', ''), 'versions': vs, 'approved': ok,
                     'approved_image': media_url(ap) if ok else None, 'own': ok and x.get('source') == 'upload', 'choice': x.get('version')})
    return {'name': 'characters', 'rows': rows}


def _free(ep):
    if any(j.ep == ep and j.code is None for j in JOBS.values()) or ST.lock(os.path.join(HOME, 'episodes', ep)):
        raise HTTPException(409, 'a job is running on this episode: wait for it or stop it first')


def _cast_id(ep, cid):
    if cid not in {c['id'] for c in ST._j(os.path.join(HOME, 'episodes', _ep(ep), 'cast.json'), []) or []}: raise HTTPException(404, 'no such character')


@app.post('/api/episodes/{ep}/characters/{cid}/upload')
async def own_ref(ep: str, cid: str, req: Request):
    """The body is the picture file. It becomes the approved ref (refs/approved/<id>.png, the old one is kept)."""
    _cast_id(ep, cid); _free(ep); data = bytearray()
    async for part in req.stream():
        data += part
        if len(data) > 40 << 20: raise HTTPException(413, 'the picture is bigger than 40 MB')
    fd, p = tempfile.mkstemp(prefix='delta_ref_')
    try:
        with os.fdopen(fd, 'wb') as f: f.write(data)
        code, out = await run_in_threadpool(run_now, ['upload', ep, cid, p])
    finally: os.remove(p)
    _record(ep, 'own reference ' + cid, ['upload', ep, cid, '(your picture)'], out, code)
    if code: raise HTTPException(400, out[-300:])
    return {'ok': True}


@app.post('/api/episodes/{ep}/characters/{cid}/regenerate')
def regenerate(ep: str, cid: str, b: dict):
    """3 new versions with the user's notes. The old versions stay."""
    _cast_id(ep, cid); notes = ' '.join(str(b.get('notes') or '').split())[:600].lstrip('-')
    if len(notes) < 3: raise HTTPException(400, 'write what to change')
    return start_job(['cast', ep, '--only', cid, '--notes', notes], ep=ep, kind='cast', label='new versions of ' + cid).info()


@app.post('/api/episodes/{ep}/pick')
async def pick(ep: str, req: Request):
    """Same as "delta pick" (the click IS the CLI pick)."""
    _ep(ep); b = await req.json(); name = b.get('name')
    _free(ep)
    if name == 'characters':
        picks = b.get('picks') or {}
        args = [f'{k}={int(v)}' for k, v in picks.items() if re.match(r'^[A-Z0-9_]+$', k)]
        if not args: raise HTTPException(400, 'no picks')
        args += ['--anyway'] if b.get('anyway') else []; code, out = run_now(['pick', ep, 'characters'] + args)
    else:
        if name not in ('idea', 'title', 'script', 'voice', 'thumbnail'): raise HTTPException(400, 'unknown checkpoint')
        code, out = run_now(['pick', ep, name, str(int(b.get('n')))])
    _record(ep, 'pick ' + name, (['pick', ep, name] + (args if name == 'characters' else [str(b.get('n'))])), out, code)
    if code: raise HTTPException(500, out[-800:])
    return {'ok': True, 'out': out, 'warn': [l for l in out.splitlines() if 'does not exist' in l or 'NOT approved' in l]}


def _record(ep, label, args, out, code):
    """A finished short command (a pick) shown in the live log like a job."""
    os.makedirs(JOBS_DIR, exist_ok=True)
    jid = time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(2) + '-' + ep
    j = Job(jid, args, ep, 'pick', label); j.code = code
    with open(j.log, 'w', encoding='utf-8') as f: f.write(f'$ delta {" ".join(args)}\n{out}\n[exit code {code}]\n')
    JOBS[jid] = j


# ------------------------------------------------------------------ episode media gallery (generated scene images)
@app.get('/api/episodes/{ep}/images')
def images(ep: str):
    _ep(ep); d = os.path.join(HOME, 'episodes', ep, 'images', 'gen')
    if not os.path.isdir(d): return []
    fs = sorted(x for x in os.listdir(d) if x.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')))
    return [{'name': os.path.splitext(x)[0], 'image': media_url(os.path.join(d, x))} for x in fs]


# ------------------------------------------------------------------ radar
def _radar_paths():
    return CH.path(CH.get('radar.channels', 'radar_channels.json')), CH.path(CH.get('radar.out', '../../radar/outliers.csv'))


@app.get('/api/radar')
def radar():
    cp, op = _radar_paths()
    rows = list(csv.DictReader(open(op, encoding='utf-8'))) if os.path.exists(op) else []
    for r in rows:
        for k in ('views', 'avg'):
            try: r[k] = int(float(r[k]))
            except Exception: pass
        try: r['ratio'] = float(r['ratio'])
        except Exception: r['ratio'] = 0
        for k in ('cuts', 'avg_shot_s', 'cuts_per_min'):
            try: r[k] = float(r.get(k) or '')
            except ValueError: r[k] = None
    chans = ST._j(cp, []) or []
    running = [j.info() for j in JOBS.values() if j.kind == 'radar' and j.code is None]
    return {'rows': rows, 'channels': chans, 'updated': os.path.getmtime(op) if os.path.exists(op) else None,
            'min_ratio': CH.get('radar.min_ratio', 3), 'job': running[0] if running else None, 'youtube_key': bool(_env().get('YOUTUBE_API_KEY'))}


@app.post('/api/radar/refresh')
async def radar_refresh(req: Request):
    """{"shots": N}: also count the cuts of the N best videos (slow: each one is downloaded)."""
    try: n = max(0, min(20, int((await req.json()).get('shots') or 0)))
    except Exception: n = 0
    if any(j.kind == 'radar' and j.code is None for j in JOBS.values()): raise HTTPException(409, 'radar is already running')
    return start_job(['radar'] + (['--shots', str(n)] if n else []), kind='radar', label='radar').info()


@app.put('/api/radar/channels')
async def radar_channels(req: Request):
    b = await req.json(); out = []
    for x in b.get('channels', []):
        x = (x or '').strip()
        if not x: continue
        if re.match(r'^UC[\w-]{20,}$', x): out.append({'id': x})
        else: out.append({'handle': x if x.startswith('@') else '@' + x})
    cp, _ = _radar_paths()
    if os.path.exists(cp): shutil.copy2(cp, cp.replace('.json', '.bak.json'))
    json.dump(out, open(cp, 'w', encoding='utf-8'), indent=1)
    return {'ok': True, 'channels': out}


# ------------------------------------------------------------------ settings (keys are set with Claude, /delta:setup; the app only sees if a key exists)
ENV = os.path.join(HOME, '.env')


def _env():
    vals = {}
    if os.path.exists(ENV):
        for l in open(ENV, encoding='utf-8', errors='replace'):
            m = re.match(r'\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$', l.rstrip('\n'))
            if m: vals[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return vals


@app.get('/api/settings')
def settings():
    P = CH.load(fresh=True)
    return {'tts_backend': P.get('tts_backend', 'local'), 'channel_voice': P.get('channel_voice', {}), 'gemini_key': bool(_env().get('GEMINI_API_KEY')),
            'voice_candidates': {'gemini': P.get('voice', {}).get('candidates', []), 'local': P.get('voice', {}).get('local_candidates', [])},
            'channel': {'id': P.get('id'), 'name': P.get('name'), 'folder': CH.ch_dir()}}


@app.put('/api/settings/backends')
async def set_backends(req: Request):
    b = await req.json(); P = CH.load(fresh=True)
    if b.get('tts_backend') in ('gemini', 'local'): P['tts_backend'] = b['tts_backend']
    CH.save(P); return {'ok': True}


@app.put('/api/settings/voice')
async def set_voice(req: Request):
    b = await req.json(); P = CH.load(fresh=True); cv = dict(P.get('channel_voice', {}))
    for k in ('gemini', 'local'):
        if k in b:
            if b[k]: cv[k] = str(b[k]).strip()
            else: cv.pop(k, None)
    P['channel_voice'] = cv; CH.save(P); return {'ok': True, 'channel_voice': cv}


# ------------------------------------------------------------------ switches and channel profile
SWITCHES = {'cutout.method': ('rembg', 'flood'), 'cutout.model': ('u2netp', 'birefnet-general'), 'cutout.specks': (True, False), 'beat_snap.enabled': (True, False),
            'beat_snap.window_s': (0.05, 0.1, 0.15, 0.2), 'shots.method': ('scenedetect', 'ffmpeg'), 'shots.threshold': (6, 10, 18, 27)}
DEFAULTS = {'cutout.method': 'flood', 'cutout.model': 'u2netp', 'cutout.specks': True, 'beat_snap.enabled': False, 'beat_snap.window_s': 0.15, 'shots.method': 'scenedetect', 'shots.threshold': 10}
# the fields of profile.json the app may change: (key, label, group, kind, min, max)
FIELDS = [('name', 'Channel name', 'Channel', 'text', 1, 60), ('script.words', 'Script length (words)', 'Script', 'int', 200, 8000),
          ('voice.style', 'Voice style', 'Voice', 'long', 1, 600), ('image_style.base', 'Image style', 'Images', 'long', 1, 3000), ('images.context', 'Images are for', 'Images', 'text', 1, 200),
          ('captions.every_nth_line', 'Captions every N lines', 'Captions', 'int', 1, 10), ('captions.max_words', 'Words per caption', 'Captions', 'int', 1, 10),
          ('radar.min_ratio', 'Outlier from (times the average)', 'Radar', 'num', 1.5, 20), ('capcut.draft_name', 'CapCut draft name', 'CapCut', 'text', 1, 60)]


def _get(P, key, default=None):
    for k in key.split('.'):
        if not isinstance(P, dict) or k not in P: return default
        P = P[k]
    return P


def _set(P, key, v):
    *a, last = key.split('.')
    for k in a: P = P.setdefault(k, {})
    P[last] = v


@app.get('/api/settings/switches')
def switches():
    P = CH.load(fresh=True)
    return {'values': {k: _get(P, k, DEFAULTS[k]) for k in SWITCHES}, 'installed': {n: T.present(T.item(n))[0] for n in ('rembg', 'scenedetect', 'librosa', 'birefnet-model')}}


@app.put('/api/settings/switches')
async def set_switch(req: Request):
    b = await req.json(); k, v = b.get('key'), b.get('value')
    if k not in SWITCHES or not any(v == x and type(v) is type(x) or (type(x) in (int, float) and type(v) in (int, float) and v == x) for x in SWITCHES[k]): raise HTTPException(400, 'unknown switch or value')
    if v == 'birefnet-general' and not T.present(T.item('birefnet-model'))[0]: raise HTTPException(400, 'The big model is not downloaded (973 MB). Run: .\\setup.ps1 --only birefnet-model --big')
    P = CH.load(fresh=True); _set(P, k, v); CH.save(P); return {'ok': True}


@app.get('/api/channel')
def channel_profile():
    P = CH.load(fresh=True)
    return {'id': P.get('id'), 'name': P.get('name'), 'folder': CH.ch_dir(), 'ui': P.get('ui', {}), 'skills': _get(P, 'script.skills', []),
            'channels': sorted(d for d in os.listdir(CH.CHANNELS) if os.path.isfile(os.path.join(CH.CHANNELS, d, 'profile.json'))),
            'fields': [{'key': k, 'label': l, 'group': g, 'kind': t, 'value': _get(P, k, '')} for k, l, g, t, *_ in FIELDS]}


@app.put('/api/channel')
async def set_channel(req: Request):
    """{"key": value, ...}: only the fields of FIELDS, checked, saved with a backup (profile.bak.json)."""
    b = await req.json(); P = CH.load(fresh=True); known = {f[0]: f for f in FIELDS}; n = 0
    for k, v in b.items():
        if k not in known: raise HTTPException(400, 'unknown field ' + str(k))
        _, label, _, kind, lo, hi = known[k]
        if kind in ('int', 'num'):
            try: v = int(v) if kind == 'int' else float(v)
            except (TypeError, ValueError): raise HTTPException(400, f'{label}: write a number')
            if not lo <= v <= hi: raise HTTPException(400, f'{label}: between {lo} and {hi}')
            if v == int(v): v = int(v)
        else:
            v = str(v).strip()
            if not lo <= len(v) <= hi: raise HTTPException(400, f'{label}: {lo} to {hi} characters')
        if _get(P, k) != v: _set(P, k, v); n += 1
    if n: CH.save(P)
    return {'ok': True, 'changed': n}


@app.put('/api/channel/active')
async def set_active(req: Request):
    c = (await req.json()).get('id')
    if c not in channel_profile()['channels']: raise HTTPException(404, 'no such channel')
    open(os.path.join(CH.CHANNELS, 'active.txt'), 'w', encoding='utf-8').write(c + '\n'); return {'ok': True}


@app.post('/api/open/{what}')
def open_folder(what: str):
    d = {'channel': CH.ch_dir(), 'library': os.path.join(HOME, 'library'), 'engine': ROOT}.get(what)
    if not d: raise HTTPException(404)
    if os.name == 'nt': os.startfile(d)
    return {'ok': True}


# ------------------------------------------------------------------ archive, finished episode, CapCut
@app.post('/api/episodes/{ep}/archive')
async def archive(ep: str, req: Request):
    _ep(ep); ST.set_archived(ep, bool((await req.json()).get('on'))); return {'ok': True}


@app.post('/api/episodes/{ep}/imported')
async def imported(ep: str, req: Request):
    """Mark an episode that was finished outside the engine as done (or undo it)."""
    _ep(ep); from checkpoints import save_cfg
    e = ST.Episode(ep); e.cfg['imported'] = bool((await req.json()).get('on')); save_cfg(e); return {'ok': True}


def capcut_exe():
    p = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'CapCut', 'Apps', 'CapCut.exe'); return p if os.path.isfile(p) else None


def _final(ep):
    e = ST.Episode(ep); F = e.get('finished') or {}; th = F.get('thumbnail') or os.path.join(e.dir, 'pack', 'thumbnail_720.jpg'); big = F.get('thumbnail_4k') or os.path.join(e.dir, 'pack', 'thumbnail_4k.jpg')
    tgt = F.get('capcut') or (e.get('capcut') or {}).get('target') or ''; lb = ST._j(os.path.join(e.dir, 'build', 'last_build.json')) or {}; draft = os.path.join(tgt, 'draft_content.json') if tgt else ''
    built = lb.get('draft') if not e.get('imported') and lb.get('draft') and os.path.exists(lb['draft']) else None
    return e, {'thumb': th if os.path.isfile(th) else None, 'thumb_4k': big if os.path.isfile(big) else None, 'capcut': tgt, 'folder': F.get('folder') or e.dir,
               'to_install': bool(built and os.path.exists(draft) and os.path.getmtime(built) > os.path.getmtime(draft))}


@app.get('/api/episodes/{ep}/final')
def final(ep: str):
    from meta import metadata
    _ep(ep); e, f = _final(ep); m = metadata(e); u = lambda k: f'/api/media/final/{ep}/{k}?v={int(os.path.getmtime(f[k]))}' if f[k] else None
    return {'title': e.get('title') or ep, 'imported': bool(e.get('imported')), 'meta': m, 'thumb': u('thumb'), 'thumb_4k': u('thumb_4k'), 'project': os.path.basename(f['capcut']), 'project_exists': os.path.isdir(f['capcut'] or '-'),
            'to_install': f['to_install'], 'capcut': bool(capcut_exe()), 'folder': f['folder']}


@app.get('/api/media/final/{ep}/{k}')
def final_image(ep: str, k: str):
    """The thumbnail named in the episode's own config (it can be outside the project, e.g. EP01). Images only."""
    _ep(ep); p = _final(ep)[1].get(k) if k in ('thumb', 'thumb_4k') else None
    if not p or not p.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')): raise HTTPException(404)
    return FileResponse(p)


@app.post('/api/episodes/{ep}/open/{what}')
def open_ep(ep: str, what: str):
    _ep(ep); f = _final(ep)[1]
    p = f['folder'] if what == 'folder' else capcut_exe() if what == 'capcut' else None
    if not p or not os.path.exists(p): raise HTTPException(404, 'CapCut was not found on this PC' if what == 'capcut' else 'folder not found')
    if what == 'capcut': subprocess.Popen([p], cwd=os.path.dirname(p), creationflags=0x8)
    else: os.startfile(p)
    return {'ok': True}


@app.post('/api/episodes/{ep}/install')
def install_ep(ep: str):
    """delta install: backs up the CapCut project first, refuses while CapCut is open."""
    _ep(ep); from install import capcut_running
    if capcut_running(): raise HTTPException(409, 'Close CapCut first')
    return start_job(['install', ep], ep=ep, kind='install', label='install ' + ep).info()


# ------------------------------------------------------------------ app settings, setup guide, quota, voices, channel finder
@app.get('/api/app')
def app_settings():
    return {'setup_done': False, 'notify': True, **(ST._j(APP_SETTINGS) or {}), 'quota': Q.today()}


@app.put('/api/app')
async def set_app(req: Request):
    b = await req.json(); d = ST._j(APP_SETTINGS) or {}; d.update({k: bool(b[k]) for k in ('setup_done', 'notify') if k in b}); os.makedirs(DATA, exist_ok=True)
    with open(APP_SETTINGS, 'w', encoding='utf-8') as f: json.dump(d, f)
    return {'ok': True}


@app.post('/api/app/test-notification')
def test_notification():
    r = notify('Delta Studio', 'Notifications work.', wait=True, force=True)
    if r != 'Enabled': raise HTTPException(500, f'Windows did not show it ({r}). Check Windows Settings > System > Notifications.')
    return {'ok': True}


@app.get('/api/voices')
def voices():
    P = CH.load(fresh=True); V = P.get('voice', {}); d = os.path.join(CH.ch_dir(), 'voice_samples'); out = []
    for kind, names in (('gemini', V.get('candidates', [])), ('local', V.get('local_candidates', []))):
        for n in names:
            f = next((p for p in (os.path.join(d, f'{kind}_{n}{x}') for x in ('.wav', '.mp3')) if os.path.exists(p)), None); out.append({'kind': kind, 'name': n, 'audio': media_url(f)})
    return {'voices': out, 'tts_backend': P.get('tts_backend', 'local'), 'gemini_key': bool(_env().get('GEMINI_API_KEY')), 'channel_voice': P.get('channel_voice', {})}


@app.post('/api/voices/sample')
def voice_sample(b: dict):
    if b.get('kind') not in ('gemini', 'local') or not re.match(r'^[A-Za-z_]{2,30}$', b.get('name') or ''): raise HTTPException(400, 'unknown voice')
    code, out = run_now(['sample', b['kind'], b['name']], timeout=300)
    if code: raise HTTPException(500, out[-300:])
    return {'ok': True}


IDEAS = os.path.join(DATA, 'channel_ideas.json')


@app.get('/api/radar/find')
def found():
    import find_channels
    CH.load(fresh=True); return {'words': find_channels.words(), **(ST._j(IDEAS) or {'channels': [], 'at': None})}


@app.post('/api/radar/find')
def find(b: dict):
    import find_channels, urllib.error
    CH.load(fresh=True); w = [str(x) for x in b.get('words', []) if str(x).strip()][:5]
    try: r = find_channels.find(w or None, log=lambda m: None)
    except SystemExit as e: raise HTTPException(400, str(e))
    except urllib.error.HTTPError as e: raise HTTPException(502, 'YouTube refused the search: ' + ('the daily quota is used up, or the key is not allowed' if e.code == 403 else f'error {e.code}'))
    except OSError: raise HTTPException(502, 'No connection to YouTube')
    if w and w != CH.get('radar.search'): P = CH.load(fresh=True); _set(P, 'radar.search', w); CH.save(P)
    with open(IDEAS, 'w', encoding='utf-8') as f: json.dump({'channels': r, 'at': time.time()}, f)
    return {'channels': r, 'at': time.time(), 'words': find_channels.words()}


# ------------------------------------------------------------------ doctor, skills and tools, library
DOCTOR = os.path.join(DATA, 'doctor.json')


@app.get('/api/doctor')
def doctor():
    run = [j.info() for j in JOBS.values() if j.kind == 'doctor' and j.code is None]
    return {'result': ST._j(DOCTOR), 'job': run[0] if run else None}


@app.post('/api/doctor')
async def doctor_run(req: Request):
    b = await req.json()
    if any(j.kind == 'doctor' and j.code is None for j in JOBS.values()): raise HTTPException(409, 'the check is already running')
    return start_job(['doctor', '--json', DOCTOR] + (['--quick'] if b.get('quick') else []), kind='doctor', label='doctor').info()


@app.get('/api/tools')
def tools():
    """skills.json + the state seen by the last doctor run."""
    r = ST._j(DOCTOR) or {}; seen = {x['name']: x for x in r.get('rows', [])}
    return {'at': r.get('at'), 'items': [{**{k: i.get(k) for k in ('name', 'kind', 'level', 'version', 'license', 'source', 'used_for', 'size_mb')},
            'state': (seen.get(i['name']) or {}).get('state'), 'detail': (seen.get(i['name']) or {}).get('detail')} for i in T.items()]}


def _pics(d):
    out = {}
    for base in (os.path.join(ENGINE, 'assets', d), os.path.join(HOME, 'library', d)):  # the user's file wins
        for x in sorted(os.listdir(base) if os.path.isdir(base) else []):
            if x.lower().endswith(('.png', '.jpg', '.webp')): out[os.path.splitext(x)[0]] = media_url(os.path.join(base, x))
    return [{'name': n, 'url': u} for n, u in sorted(out.items())]


@app.get('/api/library')
def library(q: str = '', kind: str = 'sfx'):
    """kind sfx | music | mascot | ov. Sounds: the workspace library, the user's folders and the Freesound cache (the first 300 hits)."""
    if kind in ('mascot', 'ov'): return {'items': _pics(kind), 'total': 0, 'folders': []}
    if not q: SO._INDEX.clear()  # see new files
    md = os.path.join(HOME, 'library', 'music'); w = SO.slug(q).split('_')
    mus = [(n, p, 'library') for n, p in (SO.index(md).items() if os.path.isdir(md) else []) if all(x in SO.slug(n) for x in w)]
    l = SO.local(q); hits = mus + [x for x in l if x[0].startswith('music')] if kind == 'music' else [x for x in l if not x[0].startswith('music')]
    return {'items': [{'name': n, 'url': media_url(p), 'kb': os.path.getsize(p) // 1024, 'from': {'library': '', 'freesound': 'Freesound'}.get(f, os.path.basename(f))} for n, p, f in hits[:300]],
            'total': len(hits), 'folders': SO.folders()}


def _quiet(fn, *a, **k):
    """The engine stops with SystemExit: show it as a message."""
    try: return fn(*a, **k)
    except SystemExit as e: raise HTTPException(400, str(e))
    except OSError as e: raise HTTPException(502, f'no connection: {e}')


@app.put('/api/library/folder')
def library_folder(b: dict):
    p = str(b.get('path') or '').strip().strip('"')
    if not p: raise HTTPException(400, 'write the folder')
    _quiet(SO.set_folder, p, bool(b.get('on', True)), log=lambda m: None); return {'folders': SO.folders()}


FOUND = {}  # Freesound results shown in the app; only these can be saved


@app.get('/api/freesound')
def freesound(q: str = ''):
    if not SO.key(): return {'on': False, 'items': []}
    if not q.strip(): return {'on': True, 'items': []}
    r = _quiet(SO.search, q.strip()[:100], 30); FOUND.update({x['id']: x for x in r}); have = {c['id'] for c in SO._j(SO.CREDITS, {}).values()}
    return {'on': True, 'items': [{'id': x['id'], 'name': x['name'], 'author': x['username'], 'seconds': round(x['duration'], 1), 'url': x['previews'].get('preview-hq-ogg'), 'have': x['id'] in have} for x in r]}


@app.post('/api/freesound/save')
def freesound_save(b: dict):
    x = FOUND.get(b.get('id'))
    if not x: raise HTTPException(404, 'search again first')
    n = SO.slug(os.path.splitext(x['name'])[0]) or f'sound_{x["id"]}'; c = SO._j(SO.CREDITS, {})
    if n in c and c[n]['id'] != x['id']: n = f'{n[:48]}_{x["id"]}'
    _quiet(SO.fetch, x, n); return {'ok': True, 'name': n}


# ------------------------------------------------------------------ the page
@app.get('/', response_class=HTMLResponse)
def index():
    html = open(os.path.join(WEB, 'index.html'), encoding='utf-8').read()
    return HTMLResponse(html.replace('{{TOKEN}}', TOKEN), headers={'Cache-Control': 'no-store'})


@app.get('/web/{path:path}')
def web(path: str):
    full = os.path.realpath(os.path.join(WEB, path))
    if os.path.commonpath([full, WEB]) != WEB or not os.path.isfile(full): raise HTTPException(404)
    return FileResponse(full, headers={'Cache-Control': 'no-store'})
