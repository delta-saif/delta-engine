"""The text work, done by Claude in the chat.
  delta brief epXX [STAGE]        what to write now: the task, the rules of the channel and the JSON shape
  delta put epXX STAGE FILE...    check the answer and save it (the episode continues with "delta run epXX")
Stages: idea, title, script (text files = versions), cast, scenes (several JSON files are joined), meta."""
import json, os, shutil, time
from common import Episode
import text

STAGES = ['idea', 'title', 'script', 'cast', 'scenes', 'meta']
META = {'type': 'object', 'properties': {'title': {'type': 'string'}, 'titles': {'type': 'array', 'items': {'type': 'string'}}, 'description': {'type': 'string'},
                                         'tags': {'type': 'string', 'description': 'comma list, main keyword first, under 490 characters'}}, 'required': ['title', 'description', 'tags']}


def next_text(ep):
    """The text stage the episode needs now, or None."""
    import status
    s = status.episode_status(ep.id)['stages']
    if ep.get('imported'): return None
    for k in ('idea', 'title', 'script'):
        if s[k]['state'] != 'done':
            import checkpoints as CP
            return None if CP.options(ep, k) else k
    if s['voice']['state'] == 'done' and s['scenes']['state'] != 'done': return 'scenes' if os.path.exists(os.path.join(ep.dir, 'cast.json')) else 'cast'
    return 'meta' if s['build']['state'] == 'done' and not os.path.exists(os.path.join(ep.dir, 'pack', 'metadata.json')) else None


def _check(stage):
    if stage not in STAGES: raise SystemExit(f'unknown text stage "{stage}". Stages: ' + ', '.join(STAGES))


def brief(ep_id, stage=None, log=print):
    import checkpoints as CP
    ep = Episode(ep_id); stage = stage or next_text(ep)
    if not stage: log(f'{ep_id}: nothing to write now. See: delta status {ep_id}'); return
    _check(stage); schema = None
    if stage in ('idea', 'title', 'script') and CP.options(ep, stage):
        log(f'{stage}: the options exist already, the user picks one.'); CP.show(ep, stage, log); return
    if stage == 'script': prompt = CP.script_brief(ep)
    elif stage == 'meta':
        from meta import draft
        m = draft(ep); schema = META
        prompt = ('Write the YouTube title, description and tags of this video. Title under 60 characters, main keyword first. The description starts with a hook line and keeps the chapters and '
                  f'every credit line below word for word.\n\nDRAFT TITLE: {m["title"]}\n\nDRAFT DESCRIPTION:\n{m["description"]}\n\nDRAFT TAGS: {m["tags"]}')
    else:
        text.CAPTURE = True
        try:
            if stage in ('cast', 'scenes'):
                if stage == 'scenes' and not os.path.exists(os.path.join(ep.dir, 'cast.json')): raise SystemExit(f'write the cast first: delta brief {ep_id} cast')
                from run import _chapters
                import scenes as S
                _chapters(ep, log); S.scenes(ep_id, redo=stage)
            else:  # the radar can already hold enough proven ideas: then nothing has to be written
                opts, note = CP.MAKE[stage](ep, log)
                CP.save_options(ep, stage, opts, note); CP.show(ep, stage, log); CP.set_pending(ep, stage, f'delta pick {ep_id} {stage} N'); return
        except text.Captured as c: prompt, schema = c.prompt, c.schema
        finally: text.CAPTURE = False
    out = os.path.join(ep.dir, 'drafts'); os.makedirs(out, exist_ok=True)
    n = len(CP.versions(ep)) if stage == 'script' else 0
    f = [os.path.join(out, f'script_{k}.txt') for k in range(1, n + 1)] if stage == 'script' else [os.path.join(out, stage + '.json')]
    log(f'=== TASK: {stage} of {ep_id} (Claude writes it, in this session) ===\n{prompt}\n')
    if schema: log('JSON SCHEMA OF THE ANSWER:\n' + json.dumps(schema) + '\n')
    log('=== WHEN IT IS WRITTEN ===\nSave as UTF-8: ' + ' and '.join(f) + f'\nThen run: delta put {ep_id} {stage} ' + ' '.join(f'"{x}"' for x in f))


def _read(p):
    try:
        with open(p, encoding='utf-8-sig') as f: return json.load(f)
    except OSError: raise SystemExit(f'file not found: {p}')
    except ValueError as e: raise SystemExit(f'{p} is not valid JSON: {e}')


def _script(ep, files):
    import checkpoints as CP
    texts = []; want = ep.get('script_words', 2400)
    for p in files:  # check every file before saving one
        if not os.path.exists(p): raise SystemExit(f'file not found: {p}')
        with open(p, encoding='utf-8-sig') as f: t = f.read()
        n = len(t.split()); bad = [l for l in t.splitlines() if l.strip().startswith(('#', '```', '**', '- ', '['))]
        if bad: raise SystemExit(f'{p}: the script is spoken text only, no headings, lists or stage directions: "{bad[0][:80]}"')
        if not 0.6 * want <= n <= 1.5 * want: raise SystemExit(f'{p}: {n} words, this episode needs about {want} (config "script_words")')
        texts.append(t)
    d = os.path.join(ep.dir, 'checkpoints', 'script'); os.makedirs(d, exist_ok=True); out = []
    for v, t in enumerate(texts, 1):
        dst = os.path.join(d, f'version_{v}.txt')
        if os.path.exists(dst): shutil.copy2(dst, dst.replace('.txt', f'.bak{int(time.time())}.txt'))
        with open(dst, 'w', encoding='utf-8') as f: f.write(t)
        out.append(CP.script_option(v, dst))
    return out


def _meta(ep, m, log):
    from meta import chapters, credits
    miss = [k for k in META['required'] if not str(m.get(k, '')).strip()]
    if miss: raise SystemExit('missing: ' + ', '.join(miss))
    if len(m['title']) >= 60: raise SystemExit(f'the title has {len(m["title"])} characters, it must be under 60')
    if isinstance(m['tags'], list): m['tags'] = ', '.join(m['tags'])
    if len(m['tags']) >= 500: raise SystemExit(f'the tags have {len(m["tags"])} characters, YouTube allows 500')
    lost = [l for l in credits(ep) + chapters(ep).split('\n') if l and l not in m['description']]
    if lost: raise SystemExit('these lines must stay in the description word for word:\n' + '\n'.join(lost))
    m.setdefault('titles', [m['title']]); m['chapters'] = chapters(ep)
    p = os.path.join(ep.dir, 'pack', 'metadata.json'); os.makedirs(os.path.dirname(p), exist_ok=True)
    if os.path.exists(p): shutil.copy2(p, p.replace('.json', f'.bak{int(time.time())}.json'))
    with open(p, 'w', encoding='utf-8') as f: json.dump(m, f, indent=1, ensure_ascii=False)
    log(f'meta: saved {p}')


def put(ep_id, stage, files, log=print):
    import checkpoints as CP
    _check(stage); ep = Episode(ep_id)
    if not files: raise SystemExit('which file? delta put epXX STAGE FILE')
    if stage == 'meta': return _meta(ep, _read(files[0]), log)
    note = 'Written by Claude.'
    try:
        if stage == 'script': opts = _script(ep, files)
        elif stage in ('idea', 'title'):
            text.ANSWER[:] = [_read(files[0])]; opts, note = CP.MAKE[stage](ep, log)
            if not opts: raise SystemExit('no usable option in the file' + (' (titles must be under 60 characters)' if stage == 'title' else ''))
        else:
            from run import _chapters
            import scenes as S
            a = [x for d in map(_read, files) for x in (d.get(stage, []) if isinstance(d, dict) else d)]
            if not a: raise SystemExit(f'the file has no "{stage}" list')
            _chapters(ep, log); text.ANSWER[:] = [{stage: a}]; S.scenes(ep_id, redo=stage); return
    except (KeyError, TypeError, AttributeError) as e:
        raise SystemExit(f'the JSON does not follow the schema: missing or wrong {e}. See: delta brief {ep_id} {stage}')
    finally: text.ANSWER.clear()
    CP.save_options(ep, stage, opts, note); CP.show(ep, stage, log); CP.set_pending(ep, stage, f'delta pick {ep_id} {stage} N')
