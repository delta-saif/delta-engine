"""delta doctor [--quick] [--json FILE]: checks every skill, tool, model and key in skills.json, and prints how to fix what is missing.
Real tests: a Kokoro sentence is spoken, then read back by faster-whisper and whisper.cpp; the keys make one free call each.
--quick: only look if things are there (no voice test, no internet).
--json FILE: also write the result there (the Doctor page of Delta Studio reads it)."""
import importlib, json, os, subprocess, sys, tempfile, time, urllib.error, urllib.request
import toolbox as T

SETUP = '.\\setup.ps1' if T.WIN else './setup.sh'
SENTENCE = 'The lights went out and the door opened slowly.'


def _heard(text):
    t = text.lower(); return all(w in t for w in ('lights', 'door', 'slowly'))


def _tail(s):
    return (s.strip().splitlines() or ['no output'])[-1][:160]


def work_tests(tmp):
    """name -> function returning (ok, detail). Run only when the item is present."""
    wav = os.path.join(tmp, 'say.wav')

    def version(cmd, *args):
        ok, out = T.run([T.which(cmd), *args]); return ok, (out.splitlines() or ['?'])[0][:60]

    def ffmpeg():
        out = os.path.join(tmp, 't.mp4')
        ok, e = T.run([T.which('ffmpeg'), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=d=0.5', '-c:v', 'libx264', out])
        return ok and os.path.getsize(out) > 0, 'made a test clip' if ok else _tail(e)

    def kokoro():
        from kokoro_onnx import Kokoro
        import soundfile as sf
        d = T.home_of(T.item('kokoro-model')); a, sr = Kokoro(os.path.join(d, 'kokoro-v1.0.onnx'), os.path.join(d, 'voices-v1.0.bin')).create(SENTENCE, voice='am_michael', lang='en-us')
        sf.write(os.path.join(tmp, 'k.wav'), a, sr)
        ok, e = T.run([T.which('ffmpeg'), '-v', 'error', '-i', os.path.join(tmp, 'k.wav'), '-ar', '16000', '-ac', '1', wav])
        return ok, f'spoke a {len(a) / sr:.1f} s sentence' if ok else _tail(e)

    def fw():
        if not os.path.exists(wav): return False, 'no test voice (Kokoro failed)'
        code = ("import sys,soundfile as sf;from faster_whisper import WhisperModel;a,_=sf.read(sys.argv[2],dtype='float32');"
                "print(' '.join(s.text for s in WhisperModel(sys.argv[1],device='cpu',compute_type='int8').transcribe(a,language='en')[0]))")
        ok, out = T.run([sys.executable, '-c', code, T.fw_model_dir(), wav], timeout=180)
        return ok and _heard(out), 'read the test sentence back' if ok and _heard(out) else _tail(out)

    def wcpp():
        if not os.path.exists(wav): return False, 'no test voice (Kokoro failed)'
        ok, out = T.run([T.whisper_cli(), '-m', os.path.join(T.home_of(T.item('whisper-cpp-model')), 'ggml-base.en.bin'), '-f', wav, '-nt'], timeout=180)
        return ok and _heard(out), 'read the test sentence back' if ok and _heard(out) else _tail(out)

    def remotion():
        c = os.path.join(T.home_of(T.item('viral-shorts-clipper')), 'remotion')
        ok, e = T.run([T.which('node'), '-e', "import('@remotion/renderer').then(m=>process.exit(m.renderMedia?0:1))"], cwd=c)
        return ok, 'renderer loads (no render made)' if ok else _tail(e)

    def clipper_py():
        it = T.item('clipper-python'); ok, e = T.run([T.venv_python(T.home_of(it)), '-c', 'import ' + ','.join(it['modules'])], timeout=180)
        return ok, 'imports work' if ok else _tail(e)

    def rea():
        ok, e = T.run([T.venv_python(os.path.join(T.home_of(T.item('rea-video')), '.venv')), '-c', 'import sys; sys.argv=["rea-video","--help"]; from rea_video.cli import main; main()'])
        return ok, 'starts, speech part loads' if ok else _tail(e)

    t = {'git': lambda: version('git', '--version'), 'node': lambda: version('node', '--version'), 'uv': lambda: version('uv', '--version'),
         'jq': lambda: version('jq', '--version'), 'yt-dlp': lambda: version('yt-dlp', '--version'), 'ffmpeg': ffmpeg, 'kokoro-model': kokoro,
         'faster-whisper-model': fw, 'whisper-cpp-model': wcpp, 'remotion': remotion, 'clipper-python': clipper_py, 'rea-video': rea}
    return t


def imports(it):
    if it['kind'] == 'python':
        try: importlib.import_module(it['module']); return True, ''
        except Exception as e: return False, f'import fails: {e}'[:160]
    ok, e = T.run([T.extra_python(), '-c', 'import ' + it['module']], timeout=180); return ok, '' if ok else 'import fails: ' + _tail(e)


def key_check(url, key):
    """One free call. The key goes in a header, never in the address or in the output."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'Authorization': 'Token ' + key} if 'freesound' in url else {'X-Goog-Api-Key': key}), timeout=20) as r: json.load(r)
        return 'ok', 'accepted'
    except urllib.error.HTTPError as e:
        return ('warn', 'quota used up for now') if e.code == 429 else ('warn', f'error {e.code}, try later') if e.code >= 500 else ('bad', f'refused (error {e.code})')
    except Exception as e:
        return 'warn', f'not tested, no connection ({type(e).__name__})'


def doctor(quick=False, out=None):
    from common import load_env
    load_env(); fixes, rows, group, count = [], [], [''], dict(ok=0, warn=0, bad=0, off=0)
    mark = dict(ok='OK     ', warn='WARN   ', bad='MISSING', off='-      ')

    def head(title):
        group[0] = title; print('\n' + title)

    def line(state, name, detail, fix=None):
        rows.append(dict(group=group[0], state=state, name=name, detail=detail, fix=fix if state != 'ok' else None))
        count[state] += 1; print(f'  {mark[state]}  {name:<27} {detail}', flush=True)
        if fix and state != 'ok': fixes.append((name, fix))

    groups = [('Programs', ('system',)), ('Engine Python packages', ('python',)), ('Third-party skills and tools', ('skill', 'npm', 'venv', 'tool')),
              ('Models', ('model',)), ('Extras', ('extra-python',))]
    its = T.items()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tests = work_tests(tmp)
        for title, kinds in groups:
            head(title)
            extras = title.startswith('Extras')
            for it in [i for i in its if (i['level'] == 'extra' if extras else i['kind'] in kinds and i['level'] != 'extra')]:
                n = it['name']
                if it['level'] == 'unused': line('off', n, 'optional / unused: needs paid HeyGen (rea-video does breakdowns)'); continue
                ok, detail = T.present(it)
                if ok and it['kind'] in ('python', 'extra-python'):
                    good, why = imports(it); ok = good; detail = detail if good else why
                if ok and n in tests and not quick:
                    try: ok, r = tests[n]()
                    except Exception as e: ok, r = False, f'{type(e).__name__}: {e}'[:160]
                    detail = r if ok else 'found, but does not work: ' + r
                big = ' --big   (973 MB download)' if it.get('big') else ''
                fix = 'restore the skills folder of the repo' if it['kind'] == 'own-skill' else f'{SETUP} --only {n}{big}'
                if ok: line('warn' if 'tested with' in detail else 'ok', n, detail)
                else: line('off' if it['level'] == 'extra' else 'bad', n, detail, fix)

    head('Settings')
    off = T.telemetry_off(); line('ok' if off else 'bad', 'HyperFrames usage reports', 'off' if off else 'ON', f'{SETUP} --only hyperframes-npm')
    w = T.whisper_cli(); e = T.user_env('HYPERFRAMES_WHISPER_PATH')
    if w and not (e and os.path.isfile(e)):
        line('warn', 'HYPERFRAMES_WHISPER_PATH', 'not set: HyperFrames will not find whisper.cpp', f'setx HYPERFRAMES_WHISPER_PATH "{w}"   (then open a new terminal)')
    dup = T.duplicates(); line('ok', 'One copy per skill', f'{len(dup)} other copies on this PC, ignored')

    head('Keys and accounts')
    import home; line('ok' if home.ready() else 'bad', 'Workspace', home.HOME, 'delta init')
    for name, url, use in (('YOUTUBE_API_KEY', 'https://www.googleapis.com/youtube/v3/i18nLanguages?part=snippet', 'optional: the radar (proven video ideas)'),
                           ('GEMINI_API_KEY', 'https://generativelanguage.googleapis.com/v1beta/models?pageSize=1', 'optional: Gemini voices (Kokoro needs no key)'),
                           ('FREESOUND_API_KEY', 'https://freesound.org/apiv2/search/?query=door&page_size=1&fields=id', 'optional: free CC0 sounds')):
        key = os.environ.get(name)
        if not key: line('off', name, 'empty, ' + use, f'write it in {os.path.join(T.WORK, ".env")} yourself (never in a chat)')
        else:
            s, d = ('ok', 'set (not tested)') if quick else key_check(url, key)
            line(s, name, d, f'check the key in {os.path.join(T.WORK, ".env")}' if s == 'bad' else 'run delta doctor again later')
    p = os.path.isdir(os.path.join(T.WORK, '.chrome_profile', 'Default'))
    line('ok' if p else 'bad', 'Google Flow login', 'Chrome profile saved (sign-in itself not tested)' if p else 'no Chrome profile yet', 'delta login')

    if fixes:
        print('\nHow to fix')
        for n, f in fixes: print(f'  {n:<27} {f}')
    print(f"\n{count['ok']} OK, {count['warn']} warnings, {count['bad']} missing or broken, {count['off']} optional not installed")
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, 'w', encoding='utf-8') as f: json.dump(dict(at=time.time(), quick=quick, count=count, rows=rows), f)
    return count['bad'] == 0
