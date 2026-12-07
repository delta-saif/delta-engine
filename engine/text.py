"""Who writes the texts (ideas, titles, script, cast, scenes, metadata)?

Normally the user's Claude, in the chat: "delta brief epXX STAGE" prints the task, Claude writes the answer to a file, "delta put epXX STAGE FILE" checks and saves it.
Unattended runs only (delta run epXX --unattended, or --auto): Claude Code headless, "claude -p"."""
import json, os, re, shutil, subprocess
from common import HOME

UNATTENDED = bool(os.environ.get('DELTA_UNATTENDED'))
CAPTURE = False   # delta brief: write nothing, hand out the prompt
ANSWER = []       # delta put: the answer Claude wrote


class NeedsClaude(SystemExit):
    """The stage is a text job: Claude does it in the chat."""


class Captured(Exception):
    def __init__(self, what, prompt, schema=None):
        super().__init__(what); self.prompt = prompt; self.schema = schema


def _parse(txt):
    t = txt.strip(); m = re.search(r'```(?:json)?\s*(.*?)```', t, re.S)
    if m: t = m.group(1).strip()
    return json.loads(t[min([i for i in (t.find('{'), t.find('[')) if i >= 0], default=0):])


def claude(prompt, timeout=1800, tools='', dirs=()):
    """Headless Claude Code, without tools unless asked. Returns its text."""
    exe = shutil.which('claude')
    if not exe: raise SystemExit('the claude command was not found: unattended runs need Claude Code in the terminal')
    cmd = [exe, '-p', '--output-format', 'text', '--tools', tools] + (['--allowedTools', tools] if tools else []) + [x for d in dirs for x in ('--add-dir', d)]
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding='utf-8', timeout=timeout, cwd=HOME)
    if r.returncode or not r.stdout.strip(): raise SystemExit(f'claude -p failed (code {r.returncode}): {(r.stderr or r.stdout)[:300]}')
    return r.stdout.strip()


def claude_json(prompt, schema, what, timeout=1800, tools='', dirs=()):
    t = claude(prompt + '\n\nAnswer with ONLY valid JSON (no markdown, no comments) that follows this JSON schema:\n' + json.dumps(schema), timeout, tools, dirs)
    try: return _parse(t)
    except ValueError: raise SystemExit(f'{what}: claude -p did not answer with JSON: {t[:160]!r}')


def needs(stage, ep_id):
    return NeedsClaude(f'{stage}: Claude writes this in the chat. Tell Claude: continue {ep_id}   (Claude runs: delta brief {ep_id} {stage})')


def text_json(prompt, schema, stage, ep, log=print):
    if CAPTURE: raise Captured(stage, prompt, schema)
    if ANSWER: return ANSWER.pop(0)
    if not UNATTENDED: raise needs(stage, ep.id)
    log(f'{stage}: claude -p writes it (unattended run)...'); return claude_json(prompt, schema, stage)
