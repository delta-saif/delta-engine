"""Google Flow agent (Playwright over CDP, Chrome with the engine's profile). No Claude.
One job = one prompt (+ ref images already in the project) -> one image. Jobs run one at a time so every new
image maps to exactly one job. Images of a batch are downloaded as ONE ZIP built inside the page."""
import json, os, shutil, tempfile, time, urllib.parse
from browser import connect

LABELS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'flow_ui.json'), encoding='utf-8'))
UI = {}  # labels of the language Flow shows now


def use_language(page_lang):
    """'ar-MA' -> Arabic labels, 'en-GB' -> English labels. Returns the language used, or None when there are no labels for it."""
    lang = (page_lang or '').lower().replace('_', '-').split('-')[0]
    if lang not in LABELS or lang == 'common': return None
    UI.clear(); UI.update(LABELS['common']); UI.update(LABELS[lang]); UI['lang'] = lang
    return lang


def in_english(url):
    """The same page with the English interface."""
    u = urllib.parse.urlsplit(url); q = [x for x in urllib.parse.parse_qsl(u.query) if x[0] != 'hl'] + [('hl', 'en')]
    return urllib.parse.urlunsplit(u._replace(query=urllib.parse.urlencode(q)))


use_language('en')


class FlowStop(SystemExit):
    """Something only the owner can fix (captcha, sign-in, credits)."""


# Arabic labels are compared without diacritics (the page and this file may order shadda/kasra differently)
NORM = r"const N = s => (s || '').replace(/[\u064B-\u0652\u0640\u200e\u200f\u202a-\u202e]/g, '').replace(/\s+/g, ' ').trim();"
JS_CLICK_LABEL = """([label, prefix]) => { """ + NORM + """ const L = N(label); const b = [...document.querySelectorAll('button,[role=button],a')].find(e => e.offsetParent &&
  (prefix ? N(e.getAttribute('aria-label')).startsWith(L) : N(e.getAttribute('aria-label')) === L)); if (!b) return false; b.click(); return true; }"""
JS_CLICK_TEXT = """([text, scope]) => { """ + NORM + """ const T = N(text); const els = [...document.querySelectorAll(scope || 'button,[role=menuitem],[role=menuitemradio],[role=option],[role=radio]')]
  .filter(e => e.offsetParent && N(e.innerText).includes(T)); if (!els.length) return false; els[0].click(); return true; }"""
# a media tile: image url without its size suffix (the same picture can be served as =s1600, =s400, ...)
JS_MEDIA = """(sel) => [...document.querySelectorAll(sel)].filter(i => { let e = i; for (let k = 0; k < 4 && e; k++, e = e.parentElement) {
  const cs = getComputedStyle(e); if (cs.filter.includes('blur') || parseFloat(cs.opacity) < 0.9) return false; } return i.complete; })
  .map(i => [i.src.split('=')[0], i.naturalWidth])"""
JS_TEXT = """() => document.body.innerText.slice(0, 20000)"""
JS_ZIP = r"""async ([items, zipName]) => {
  const T = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; T[n] = c >>> 0; }
  const crc = b => { let c = 0xFFFFFFFF; for (let i = 0; i < b.length; i++) c = T[(c ^ b[i]) & 255] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  const enc = new TextEncoder(); const files = []; const failed = [];
  for (const [name, url] of items) { try { const r = await fetch(url, {credentials: 'include'}); if (!r.ok) throw r.status;
      const b = new Uint8Array(await r.arrayBuffer()); const t = (r.headers.get('content-type') || '');
      const ext = t.includes('png') ? '.png' : t.includes('webp') ? '.webp' : '.jpg'; files.push([enc.encode(name + ext), b]); } catch (e) { failed.push(name); } }
  const parts = []; const central = []; let off = 0;
  const u16 = v => [v & 255, (v >>> 8) & 255], u32 = v => [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255];
  for (const [nm, data] of files) { const c = crc(data);
    const lh = new Uint8Array([...u32(0x04034b50), ...u16(20), ...u16(0), ...u16(0), ...u16(0), ...u16(0), ...u32(c), ...u32(data.length), ...u32(data.length), ...u16(nm.length), ...u16(0)]);
    parts.push(lh, nm, data);
    central.push(new Uint8Array([...u32(0x02014b50), ...u16(20), ...u16(20), ...u16(0), ...u16(0), ...u16(0), ...u16(0), ...u32(c), ...u32(data.length), ...u32(data.length),
      ...u16(nm.length), ...u16(0), ...u16(0), ...u16(0), ...u16(0), ...u32(0), ...u32(off)]), nm);
    off += lh.length + nm.length + data.length; }
  const cl = central.reduce((s, x) => s + x.length, 0);
  const end = new Uint8Array([...u32(0x06054b50), ...u16(0), ...u16(0), ...u16(files.length), ...u16(files.length), ...u32(cl), ...u32(off), ...u16(0)]);
  const blob = new Blob([...parts, ...central, end], {type: 'application/zip'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = zipName; document.body.appendChild(a); a.click(); a.remove();
  return {n: files.length, failed};
}"""


class RefsNotAttached(RuntimeError):
    pass


class Flow:
    def __init__(self, project_name, log=print, agent=True, model='Nano Banana 2.1'):
        self.name = project_name; self.log = log; self.agent = agent; self.model = model
        self.pw, self.br, self.ctx = connect()
        pages = [p for p in self.ctx.pages if 'flow.google' in p.url]
        self.pg = pages[-1] if pages else self.ctx.new_page()
        self.pg.set_default_timeout(30000)
        self.aspect = None; self.hl = os.environ.get('DELTA_FLOW_HL')  # "en": always open Flow in English

    def close(self):
        try: self.pw.stop()
        except Exception: pass

    # ---------- helpers
    def js(self, code, arg=None):
        return self.pg.evaluate(code, arg) if arg is not None else self.pg.evaluate(code)

    def click_label(self, label, prefix=False, wait=900):
        ok = self.js(JS_CLICK_LABEL, [label, prefix]); self.pg.wait_for_timeout(wait); return ok

    def click_text(self, text, scope=None, wait=900):
        ok = self.js(JS_CLICK_TEXT, [text, scope]); self.pg.wait_for_timeout(wait); return ok

    def escape(self, n=2):
        for _ in range(n): self.pg.keyboard.press('Escape'); self.pg.wait_for_timeout(300)

    def media(self, min_w=0):
        """Base urls of the media tiles (whose image is at least min_w px wide)."""
        return {u for u, w in self.js(JS_MEDIA, UI['media_img_selector']) if w >= min_w}

    def check_blockers(self):
        t = self.js(JS_TEXT).lower(); u = self.pg.url
        if 'accounts.google.com' in u: raise FlowStop('Flow asks to sign in: run "delta login" and sign in, then run again.')
        if any(w.lower() in t for w in UI['captcha_words']): raise FlowStop('Flow shows a verification / captcha: solve it yourself in the Boo Chrome window, then run again.')

    def goto(self, url, wait=4000):
        """Open a Flow page, then use the labels of the language it is shown in."""
        self.pg.goto(in_english(url) if self.hl == 'en' else url); self.pg.wait_for_timeout(wait); self.check_blockers()
        lang = self.js('() => document.documentElement.lang')
        if use_language(lang): return
        if self.hl == 'en': raise FlowStop(f'Flow is shown in "{lang}" and does not switch to English: set your Google account language to English, then run again.')
        self.log(f'flow: interface language "{lang}" has no labels, opening Flow in English'); self.hl = 'en'; self.goto(url, wait)

    # ---------- project + settings
    def open_project(self, url=None):
        if url:
            self.goto(url); return self.pg.url.split('?')[0]
        self.goto(UI['home_url'])
        found = self.js("""([lbl, name]) => { const a = [...document.querySelectorAll('a')].filter(a => a.getAttribute('aria-label') === lbl && a.href.includes('/project/'))
            .find(a => (a.closest('div')?.parentElement?.innerText || '').split('\\n').map(s => s.trim()).includes(name)); return a ? a.href : null; }""",
                        [UI['project_link_label'], self.name])
        if found:
            self.goto(found); return self.pg.url.split('?')[0]
        box = self.js("""(t) => { """ + NORM + """ const e = [...document.querySelectorAll('button,a,[role=button],div,span')].filter(e => e.offsetParent && N(e.innerText).includes(N(t))).pop();
            if (!e) return null; e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""", UI['new_project_text'])
        if not box: raise FlowStop('Flow: the "New project" button was not found')
        self.pg.mouse.click(*box)
        try: self.pg.wait_for_url('**/project/**', timeout=30000)
        except Exception: raise FlowStop('Flow: a new project could not be created. Look at the Chrome window, then run again.')
        self.pg.wait_for_timeout(5000)
        self.js("""([lbl, name]) => { const i = [...document.querySelectorAll('input')].find(x => x.getAttribute('aria-label') === lbl); if (!i) return;
            i.focus(); i.select(); document.execCommand('insertText', false, name); i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); i.blur(); }""",
                [UI['project_title_input_label'], self.name])
        self.pg.wait_for_timeout(1000); self.log(f'flow: created project "{self.name}"')
        return self.pg.url.split('?')[0]

    def agent_state(self):
        return self.js("""(l) => { """ + NORM + """ const b = [...document.querySelectorAll('button')].find(e => N(e.getAttribute('aria-label')) === N(l)); return b ? b.getAttribute('aria-pressed') : null }""",
                       UI['agent_toggle_label'])

    def setup(self, aspect='16:9'):
        """Agent on/off as configured, image mode, model, x1, aspect."""
        want = 'true' if self.agent else 'false'
        if self.agent_state() not in (want, None): self.click_label(UI['agent_toggle_label'], wait=1200)
        self.aspect = None
        self.set_aspect(aspect)

    def _open_settings(self):
        """Open the panel that holds model / aspect / count (agent: its image defaults card; no agent: the settings chip)."""
        if self.agent:
            if not self.click_label(UI['agent_settings_label'], wait=1500): return False
            return self.click_text(UI['agent_image_defaults_text'], 'button', wait=1200)
        if self.click_label(UI['settings_chip_label'], wait=1200): 
            self.click_text(UI['image_mode_text'], 'button[role=radio]', wait=500); return True
        return self.click_text('Nano Banana', 'button', wait=1200)

    def _pick_model_count(self):
        # model: a menu (no agent) or radio buttons (agent defaults card)
        if self.click_label(UI['model_menu_label'], wait=1000):
            self.click_text(self.model, '[role=menuitem]', wait=800)
        else:
            self.js("""(m) => { """ + NORM + """ const b = [...document.querySelectorAll('button,[role=radio],label')].filter(e => e.offsetParent && N(e.innerText).endsWith(N(m)));
                if (b.length) b[b.length - 1].click(); }""", self.model)
            self.pg.wait_for_timeout(600)
        self.js("""(t) => { const b = [...document.querySelectorAll('button[role=radio]')].find(e => e.offsetParent && e.innerText.trim() === t); if (b && b.getAttribute('aria-checked') !== 'true') b.click(); }""", UI['count_text'])
        self.pg.wait_for_timeout(500)

    def _set_aspect(self, aspect):
        if self.click_label(UI['aspect_menu_label_prefix'], prefix=True, wait=900):
            self.js("""(a) => { """ + NORM + """ const m = [...document.querySelectorAll('[role=menuitemradio]')].find(e => e.offsetParent && N(e.innerText).startsWith(a + ' ')); if (m) m.click(); }""", aspect)
            self.pg.wait_for_timeout(700); self.aspect = aspect

    def set_aspect(self, aspect):
        if aspect == self.aspect: return
        if not self._open_settings(): raise RuntimeError('settings panel not found')
        self._pick_model_count()
        self._set_aspect(aspect)
        self.escape(3)
        if self.agent:  # leave the settings view of the agent panel
            self.click_label(UI['back_label'], wait=600); self.click_label(UI['back_label'], wait=600); self.escape(2)

    # ---------- ingredients (refs already in the project, picked by image url)
    JS_COMPOSER = r"""(l) => { """ + NORM + """ const sub = [...document.querySelectorAll('button')].find(e => e.offsetParent && N(e.getAttribute('aria-label')) === N(l));
        if (!sub) return null; let p = sub; while (p && !p.querySelector('[contenteditable=true],textarea')) p = p.parentElement; return p; }"""

    def attached(self):
        """Ref chips in the PROMPT BOX (not the old chat messages): list of image keys."""
        return self.js("(l) => { const p = (" + self.JS_COMPOSER + ")(l); if (!p) return [];"
                       " return [...p.querySelectorAll('.chip-image-wrapper img')].filter(i => i.offsetParent).map(i => (i.src.split('/asb/')[1] || '').split('=')[0]); }",
                       UI['submit_label'])

    def chip_buttons(self):
        return self.js("(l) => { const p = (" + self.JS_COMPOSER + ")(l); if (!p) return [];"
                       " return [...p.querySelectorAll('flow-image-ingredient-chip')].filter(c => c.offsetParent).map(c => { const r = c.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }); }",
                       UI['submit_label'])

    def clear_refs(self):
        """Remove every chip from the prompt box (hover -> its close button)."""
        for _ in range(12):
            cb = self.chip_buttons()
            if not cb: return True
            self.pg.mouse.move(*cb[0]); self.pg.wait_for_timeout(500)
            x = self.js("(l) => { const p = (" + self.JS_COMPOSER + ")(l); const c = p.querySelector('flow-image-ingredient-chip');"
                        " const b = [...c.querySelectorAll('button')].find(b => /close|cancel|remove|إزالة|حذف/i.test((b.getAttribute('aria-label') || '') + b.innerText));"
                        " if (!b) return null; const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }", UI['submit_label'])
            if not x: return False
            self.pg.mouse.click(*x); self.pg.wait_for_timeout(600)
        return not self.chip_buttons()

    def clear_prompt(self):
        self.click_label(UI['clear_prompt_label'], wait=800)

    def _attach_one(self, title):
        """Ingredients dialog -> search the asset title -> click the exact match -> add. True if a chip was added."""
        n0 = len(self.attached())
        if not self.click_label(UI['ingredients_button_label'], wait=2000): return False
        self.js(r"""(q) => { const i = document.querySelector('.cdk-overlay-container input'); if (!i) return; i.focus(); i.select(); document.execCommand('insertText', false, q); i.dispatchEvent(new Event('input', {bubbles: true})); }""", title)
        self.pg.wait_for_timeout(2500)
        # the result row whose name is exactly this title (works in every interface language)
        box = self.js(r"""(t) => { const e = [...document.querySelectorAll('.cdk-overlay-container *')].filter(e => e.offsetParent && e.children.length === 0 && e.textContent.trim() === t)[0];
            if (!e) return null; const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""", title)
        if not box:
            self.escape(); return False
        self.pg.mouse.click(*box); self.pg.wait_for_timeout(1000)
        if len(self.attached()) <= n0: self.click_text(UI['add_n_items_prefix'], '.cdk-overlay-container button', wait=1000)  # some versions of Flow add on the first click
        for _ in range(12):  # the chip can take a few seconds to appear
            if len(self.attached()) > n0: self.escape(1); return True
            self.pg.wait_for_timeout(700)
        self.escape(); return False

    def add_refs(self, titles, tries=3):
        """Attach refs by their Flow asset TITLE and CHECK the chips. Returns the titles that could not be attached."""
        titles = list(titles)
        if not titles: return []
        if not self.clear_refs(): self.log('flow: could not remove old ref chips')
        miss = list(titles)
        for t in range(tries):
            miss = [x for x in miss if not self._attach_one(x)]
            if not miss: break
        if len(self.attached()) != len(titles):
            return miss or ['(chip count %d != %d)' % (len(self.attached()), len(titles))]
        return miss

    def upload(self, path, title, timeout=120):
        """Put a local picture in the project ("Add media" > "Upload"). Returns its Flow title, so scenes can attach it like any other ref."""
        have = lambda: next((t[1] for t in self.js(JS_TILES) if t[4] and os.path.splitext(t[1])[0].upper() == title.upper()), None)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, title + '.png'); shutil.copy2(path, p)
            err = ''
            for k in range(3):
                self.escape()
                if not self.click_label(UI['add_media_label'], wait=1500 + 1000 * k): err = 'no "Add media" button'; continue
                box = self.js("""(t) => { """ + NORM + """ const e = [...document.querySelectorAll('[role=menuitem]')].find(e => e.offsetParent && N(e.innerText).endsWith(N(t)));
                    if (!e) return null; const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""", UI['upload_text'])
                if not box: err = 'no "Upload" entry in the menu'; continue
                try:  # a real click: Chrome opens no file window for a JS click
                    with self.pg.expect_file_chooser(timeout=8000) as fc: self.pg.mouse.click(*box)
                    fc.value.set_files(p); err = ''; break
                except Exception: err = 'no file window'
            if err: raise FlowStop(f'Flow: the upload did not start ({err}). If Flow shows a notice, read and answer it yourself, then run again.')
            t0 = time.time()
            while time.time() - t0 < timeout:
                self.pg.wait_for_timeout(3000); t = have()
                if t: self.log(f'flow: uploaded {os.path.basename(path)} as "{t}"'); return t
        raise FlowStop(f'Flow: "{title}" did not appear in the project after the upload. If Flow shows a notice, read and answer it yourself, then run again.')

    # ---------- generate one image
    def generate(self, prompt, ref_srcs=(), aspect='16:9', timeout=240):
        self.check_blockers()
        self.set_aspect(aspect)
        before = self.media()
        if ref_srcs and self.add_refs(list(ref_srcs)):
            raise RuntimeError('could not attach every ref')
        if self.agent:
            prompt = UI['agent_prompt_prefix'] + prompt
        ok = self.js("""(p) => { const e = [...document.querySelectorAll('[contenteditable=true],textarea')].filter(x => x.offsetParent).pop(); if (!e) return false;
            e.focus(); document.execCommand('selectAll', false, null); document.execCommand('insertText', false, p); return true; }""", prompt)
        if not ok: raise RuntimeError('prompt box not found')
        self.pg.wait_for_timeout(700)
        # a real mouse click: a JS click() on this button is ignored by Flow
        btn = self.js("""(l) => { """ + NORM + """ const b = [...document.querySelectorAll('button')].find(e => e.offsetParent && N(e.getAttribute('aria-label')) === N(l));
            if (!b) return null; const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""", UI['submit_label'])
        if not btn: raise RuntimeError('submit button not found')
        self.pg.mouse.click(*btn)
        t0 = time.time(); txt0 = self.js(JS_TEXT); seen = {}
        while time.time() - t0 < timeout:
            self.pg.wait_for_timeout(3000)
            new = [u for u in self.media(min_w=400) if u not in before]
            for u in new: seen[u] = seen.get(u, 0) + 1
            done = [u for u, k in seen.items() if k >= 2]  # big image seen twice: finished
            if done: return done[0]
            t = self.js(JS_TEXT); self.check_blockers()
            if t != txt0:
                low = t.lower()
                if any(w.lower() in low for w in UI['quota_words']) and not any(w.lower() in txt0.lower() for w in UI['quota_words']):
                    raise FlowStop('Flow says the generation limit / credits are reached: run again later.')
                if any(w.lower() in low for w in UI['error_words']) and not any(w.lower() in txt0.lower() for w in UI['error_words']):
                    raise RuntimeError('Flow reported a failed generation')
        raise TimeoutError('no new image after %ds' % timeout)

    # ---------- one zip download
    def download_zip(self, items, out_path):
        """items: [(name, url)]. Builds ONE store-only ZIP in the page, downloads it once."""
        with self.pg.expect_download(timeout=180000) as d:
            res = self.js(JS_ZIP, [items, os.path.basename(out_path)])
        d.value.save_as(out_path)
        return res


# ---------------------------------------------------------------- agent batch (EP01 method)
JS_TILES = r"""() => [...document.querySelectorAll('flow-grid-tile-container')].map(t => { const i = t.querySelector('img');
  if (!i) return null; let blur = false, e = i; for (let k = 0; k < 4 && e; k++, e = e.parentElement) { const cs = getComputedStyle(e); if (cs.filter.includes('blur') || parseFloat(cs.opacity) < 0.9) blur = true; }
  return [i.dataset.mediaId || i.src.split('=')[0], (t.getAttribute('aria-label') || '').replace('…', '').trim(), i.src.split('=')[0], i.naturalWidth, !blur && i.complete]; }).filter(Boolean)"""


def _match(title, ids):
    t = title.strip().upper().replace(' ', '_')
    for i in sorted(ids, key=len, reverse=True):
        I = i.upper()
        if t == I or t.startswith(I + '_') or t.startswith(I + '.') or t.startswith(I + ' ') or t.startswith(I + ':') or t.split('_-')[0] == I:
            return i
    return None


class AgentBatch:
    """Send ONE big prompt to the Flow agent, wait until every id exists as a named image, nudge it when it stalls."""

    def __init__(self, flow):
        self.f = flow; self.tiles = {}

    def scan(self, full=False):
        f = self.f
        if full:  # the grid is virtual: scroll through it to see every tile
            f.js("() => { const g = (document.querySelector('.cdk-virtual-scrollable') || document.scrollingElement); g.scrollTop = 0; }")
            for _ in range(200):
                for t in f.js(JS_TILES): self.tiles[t[0]] = t
                moved = f.js("() => { const g = (document.querySelector('.cdk-virtual-scrollable') || document.scrollingElement); const b = g.scrollTop; g.scrollTop += g.clientHeight * 0.8; return g.scrollTop > b; }")
                f.pg.wait_for_timeout(900)
                if not moved: break
            f.js("() => { const g = (document.querySelector('.cdk-virtual-scrollable') || document.scrollingElement); g.scrollTop = 0; }")
        for t in f.js(JS_TILES): self.tiles[t[0]] = t
        return self.tiles

    def adopt(self, ids):
        """Images ALREADY in the project whose title is one of ids (whole grid). {id: (media_id, url, title)}"""
        out = {}
        for k, (mid, title, url, w, ok) in self.scan(full=True).items():
            if w < 400 or not ok: continue
            i = _match(title, ids)
            if i and i not in out: out[i] = (mid, url, title)
        return out

    def wait_idle(self, quiet=30, max_wait=900):
        """Wait until the agent has no image in progress (no blurred tile) for `quiet` seconds."""
        t0 = time.time(); calm = time.time()
        while time.time() - t0 < max_wait:
            busy = any(not v[4] for v in self.f.js(JS_TILES)) or self.f.js("() => [...document.querySelectorAll('button')].some(b => b.offsetParent && b.innerText.trim() === 'stop')")
            if busy: calm = time.time()
            elif time.time() - calm >= quiet: return True
            self.f.pg.wait_for_timeout(5000)
        return False

    def send(self, text, ref_srcs=()):
        f = self.f
        if ref_srcs:
            miss = f.add_refs(list(ref_srcs))
            if miss: raise RefsNotAttached(miss)
            f.log(f'flow: {len(f.attached())} ref chips attached and checked')
        ok = f.js("""(p) => { const e = [...document.querySelectorAll('[contenteditable=true],textarea')].filter(x => x.offsetParent).pop(); if (!e) return false;
            e.focus(); document.execCommand('selectAll', false, null); document.execCommand('insertText', false, p); return true; }""", text)
        if not ok: raise RuntimeError('prompt box not found')
        f.pg.wait_for_timeout(800)
        btn = f.js("""(l) => { """ + NORM + """ const b = [...document.querySelectorAll('button')].find(e => e.offsetParent && N(e.getAttribute('aria-label')) === N(l));
            if (!b) return null; const r = b.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }""", UI['submit_label'])
        if not btn: raise RuntimeError('submit button not found')
        f.pg.mouse.click(*btn)

    def run(self, prompt, ref_srcs, ids, per_item=45, stall=300, nudges=4, on_found=None):
        """Returns {id: (media_id, url)} for every id found."""
        f = self.f; f.check_blockers()
        before = set(self.scan(full=True))
        self.send(prompt, ref_srcs)
        found = {}; last_new = time.time(); n_seen = 0; nudged = 0
        deadline = time.time() + max(900, per_item * len(ids) * 2)
        while time.time() < deadline:
            f.pg.wait_for_timeout(5000); f.check_blockers()
            tiles = self.scan()
            new = {k: v for k, v in tiles.items() if k not in before and v[4] and v[3] >= 400}
            if len(new) != n_seen: n_seen = len(new); last_new = time.time()
            for k, (mid, title, url, w, ok) in new.items():
                i = _match(title, ids)
                if i and i not in found:
                    found[i] = (mid, url)
                    if on_found: on_found(i, mid, url, title)
            if len(found) == len(ids): break
            if time.time() - last_new > stall:
                # the grid is virtual: images out of view are not seen by scan(); look at the whole grid before nudging
                for k, v in self.scan(full=True).items():
                    if k not in before and v[3] >= 400:
                        i = _match(v[1], ids)
                        if i and i not in found:
                            found[i] = (v[0], v[2])
                            if on_found: on_found(i, v[0], v[2], v[1])
                if len(found) == len(ids): break
                if nudged >= nudges: break
                missing = [i for i in ids if i not in found]
                f.log(f'flow agent: stalled, {len(missing)} missing, asking it to continue')
                self.send(UI['agent_continue'].replace('{IDS}', ', '.join(missing)))
                nudged += 1; last_new = time.time()
        # last pass over the whole grid (renames can arrive late)
        tiles = self.scan(full=True)
        new = {k: v for k, v in tiles.items() if k not in before and v[3] >= 400}
        for k, (mid, title, url, w, ok) in new.items():
            i = _match(title, ids)
            if i and i not in found:
                found[i] = (mid, url)
                if on_found: on_found(i, mid, url, title)
        self.unnamed = [(v[1], v[2]) for k, v in new.items() if not _match(v[1], ids)]
        return found
