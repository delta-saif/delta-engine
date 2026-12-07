/* Delta Studio front end (portrait). Plain JS, hash routes:
   #/  #/ep/<id>  #/ep/<id>/s/<stage>  #/ep/<id>/log|final|stages  #/archived  #/setup  #/radar[/find]  #/library  #/doctor  #/tools  #/settings[/voice|channel] */
'use strict';
const TOKEN = document.querySelector('meta[name=delta-token]').content;
const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const ICON = {
  film: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="m10 9 5 3-5 3z"/>', radar: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><path d="m12 12 6-6"/>',
  lib: '<path d="M4 4h6v7H4zM14 4h6v7h-6zM4 15h6v5H4zM14 15h6v5h-6z"/>', doc: '<path d="M3 12h4l2.5-6 4.5 12 2.5-6H21"/>', gear: '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.6"/><circle cx="8" cy="17" r="2.6"/>',
  play: '<path d="M7 4.5v15l12-7.5z"/>', pause: '<path d="M6 5h4v14H6zM14 5h4v14h-4z"/>', stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>', plus: '<path d="M12 5v14M5 12h14"/>', check: '<path d="m5 12.5 4.5 4.5L19 7.5"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>', min: '<path d="M6 12h12"/>',
  pin: '<path d="M9 4h6l-1 6 3 3H7l3-3zM12 13v7"/>', right: '<path d="m9 5 7 7-7 7"/>', left: '<path d="m15 5-7 7 7 7"/>', redo: '<path d="M20 11a8 8 0 1 0-2 6.3M20 5v6h-6"/>', warn: '<path d="M12 4 2.8 20h18.4zM12 10v4M12 17v.1"/>', folder: '<path d="M3 6h6l2 2h10v11H3z"/>', log: '<path d="M5 6h14M5 12h14M5 18h8"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="m11 12 9-9M16 7l3 3"/>', mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>', text: '<path d="M5 6h14M12 6v13"/>', tv: '<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8"/>', list: '<path d="M9 6h11M9 12h11M9 18h11M4 6h.1M4 12h.1M4 18h.1"/>', dots: '<path d="M5 12h.1M12 12h.1M19 12h.1" stroke-width="3.4"/>', up: '<path d="M12 19V5M6 11l6-6 6 6"/>', box: '<path d="M3 5h18v4H3zM5 9v10h14V9M10 13h4"/>', bell: '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4zM10 21h4"/>', wand: '<path d="m4 20 11-11M14 4v3M19 9h3M18 4l-2 2M20 13v2"/>', copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V4H4v12h4"/>', find: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 5 5"/>', drop: '<path d="M12 3s6 6.500 6 11a6 6 0 0 1-12 0c0-4.500 6-11 6-11z"/>', eye: '<circle cx="12" cy="12" r="3"/><path d="M2.5 12C5 7.5 8.300 5.500 12 5.500s7 2 9.500 6.500C19 16.500 15.700 18.500 12 18.500S5 16.500 2.500 12z"/>' };
const ic = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICON[n]}</svg>`;
const STATE_TXT = { done: 'Done', running: 'Running', waiting: 'Your pick', error: 'Stopped', partial: 'Started', todo: 'Not started' };
const CHECKPOINT = { idea: 'idea', title: 'title', script: 'script', voice_pick: 'voice', characters: 'characters', thumbnail: 'thumbnail' };
const fmt = n => Number(n || 0).toLocaleString('en-US');
const short = n => n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'K' : fmt(n);
const ago = ts => { const s = Date.now() / 1000 - ts; if (s < 90) return 'just now'; if (s < 3600) return Math.round(s / 60) + ' min ago'; if (s < 86400) return Math.round(s / 3600) + ' h ago'; const d = Math.round(s / 86400); return d + (d === 1 ? ' day ago' : ' days ago'); };
const uc = s => s ? s[0].toUpperCase() + s.slice(1) : '';
let PROFILE = null, timers = [], NAV = 0;

async function api(path, body, method) {
  const r = await fetch('/api' + path, { method: method || (body ? 'POST' : 'GET'), headers: { 'X-Delta-Token': TOKEN, ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body ? JSON.stringify(body) : undefined });
  const t = await r.text(); let d; try { d = JSON.parse(t); } catch { d = t; }
  if (!r.ok) throw new Error((d && d.detail) || (d && d.error) || ('HTTP ' + r.status));
  return d;
}
const put = (p, b) => api(p, b, 'PUT');
const err = e => toast(e.message, 'err');
function toast(msg, kind = '') { const t = $('#toast'); t.className = kind; t.textContent = msg; clearTimeout(t._h); t._h = setTimeout(() => t.classList.add('hidden'), kind === 'err' ? 7000 : 2800); }
function every(ms, fn) { const n = NAV; timers.push(setInterval(() => { if (n === NAV) Promise.resolve(fn()).catch(() => {}); }, ms)); }
/* redraw only what changed: a redraw in the middle of a click would swallow the click */
function draw(el, html) { if (el._h === html) return false; el.innerHTML = html; el._h = html; return true; }
const page = html => draw($('#main'), html), foot = (html = '') => draw($('#foot'), html);
const busyBtn = async (b, fn) => { b.disabled = true; try { await fn(); } catch (e) { err(e); } finally { b.disabled = false; } };
function sheet(html) { const m = $('#modal'); m.innerHTML = `<div class="sheet">${html}</div>`; m.classList.remove('hidden'); m.onclick = e => { if (e.target === m || e.target.closest('[data-x]')) closeSheet(); }; }
function closeSheet() { const m = $('#modal'); m.classList.add('hidden'); m.innerHTML = ''; }
function ask(title, text, yes, fn) { sheet(`<h2>${title}</h2><p class="mut">${text}</p><div class="btns"><button class="btn" data-x>Cancel</button><button class="btn pri" id="yes">${yes}</button></div>`); $('#yes').onclick = () => { closeSheet(); fn(); }; }
function zoom(src, name = '', full) { const m = $('#modal'); m.innerHTML = `<div class="zoom"><img src="${src}" alt=""><div class="btns"><a class="btn" href="${full || src}" target="_blank" rel="noopener">${ic('eye')}Open full size</a><button class="btn" data-x>${ic('x')}Close</button></div></div>`; m.classList.remove('hidden'); m.onclick = e => { if (!e.target.closest('a') && e.target.tagName !== 'IMG') closeSheet(); }; }
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeSheet(); });
const head = (t, sub = '', back) => `<div class="head">${back ? `<a class="back" href="${back[0]}">${ic('left')}${esc(back[1])}</a>` : ''}<h1>${esc(t)}</h1>${sub ? `<p>${sub}</p>` : ''}</div>`;

/* one sound at a time */
const AU = new Audio(); let AUB = null;
const playBtn = (src, big) => `<button class="play ${big ? 'lg' : ''}" data-src="${esc(src)}" aria-label="Play">${ic('play')}</button>`;
function soundOff() { AU.pause(); if (AUB) { AUB.innerHTML = ic('play'); AUB = null; } }
document.addEventListener('click', e => {
  const b = e.target.closest('.play'); if (!b) return; e.stopPropagation();
  if (AUB === b && !AU.paused) return soundOff();
  const same = AU._s === b.dataset.src; soundOff(); if (!same) { AU._s = b.dataset.src; AU.src = b.dataset.src; }
  AUB = b; b.innerHTML = ic('pause'); AU.play().catch(x => { soundOff(); err(x); });
}, true);
AU.onended = () => soundOff();
AU.ontimeupdate = () => { const t = AUB && AUB.parentElement.querySelector('.track i'); if (t && AU.duration) t.style.width = 100 * AU.currentTime / AU.duration + '%'; };

/* ---------------------------------------------------------------- window (only inside the desktop app) */
const WN = () => window.pywebview && window.pywebview.api;
let TOP = false;
let GLASS = { mode: 'solid', t: 80 };
/* cards get just dark enough that text stays readable (4.5:1) even when the desktop behind is pure white */
function setGlass(mode, t = GLASS.t) {
  GLASS = { mode, t }; document.documentElement.className = mode;
  const a = Math.max(1 / 255, 1 - t / 100), white = 255 * (1 - a) + 14 * a;
  document.documentElement.style.setProperty('--ca', mode === 'glass' ? Math.min(.92, Math.max(.5, (white - 76) / (white - 20))).toFixed(3) : .8);
}
function drawTop(on) { TOP = on; $('#wTop').classList.toggle('on', on); const s = $('#swTop'); if (s) { s.classList.toggle('on', on); $('#lbTop').textContent = 'Always on top: ' + (on ? 'On' : 'Off'); } }
async function setTop() { try { drawTop((await WN().set_on_top(!TOP)).on_top); } catch (e) { err(e); } }
async function initWindow() {
  if (!WN() || !WN().state || initWindow.done) return; initWindow.done = true;
  const s = await WN().state(); setGlass(s.mode, s.transparency); drawTop(s.on_top); if (location.hash === '#/settings') route();
  $('#winBtns').hidden = false; $('#edges').hidden = false; const t = $('#rowTop'); if (t) t.hidden = false;
  $('#wTop').onclick = setTop; $('#wMin').onclick = () => WN().minimize(); $('#wClose').onclick = () => WN().close();
  $('#bar').onmousedown = e => { if (e.button === 0 && !e.target.closest('button')) { e.preventDefault(); WN().drag('move'); } };
  $$('#edges i').forEach(i => i.onmousedown = e => { if (e.button === 0) { e.preventDefault(); WN().drag(i.dataset.e); } });
}
window.addEventListener('pywebviewready', initWindow);
$('#wTop').innerHTML = ic('pin'); $('#wMin').innerHTML = ic('min'); $('#wClose').innerHTML = ic('x');

/* ---------------------------------------------------------------- router */
const TABS = [['episodes', '#/', 'film', 'Episodes'], ['radar', '#/radar', 'radar', 'Radar'], ['library', '#/library', 'lib', 'Library'], ['doctor', '#/doctor', 'doc', 'Doctor'], ['settings', '#/settings', 'gear', 'Settings']];
$('#tabs').innerHTML = TABS.map(t => `<a href="${t[1]}" data-t="${t[0]}">${ic(t[2])}${t[3]}</a>`).join('');
async function route() {
  NAV++; const n = NAV; timers.forEach(clearInterval); timers = []; closeSheet(); soundOff();
  const h = (location.hash.replace(/^#/, '') || '/').split('/').slice(1), main = $('#main');
  const tab = { radar: 'radar', library: 'library', doctor: 'doctor', tools: 'doctor', settings: 'settings' }[h[0]] || 'episodes';
  $$('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.t === tab));
  main._h = null; $('#foot')._h = null; foot(); main.classList.remove('in'); main.scrollTop = 0;
  try {
    if (h[0] === 'setup') await pageSetup();
    else if (h[0] === 'archived') await pageEpisodes(true);
    else if (h[0] === 'radar' && h[1] === 'find') await pageFind();
    else if (h[0] === 'ep' && h[2] === 'final') await pageFinal(h[1], true);
    else if (h[0] === 'ep' && h[2] === 's') await pageStage(h[1], h[3]);
    else if (h[0] === 'ep' && h[2] === 'log') await pageLog(h[1]);
    else if (h[0] === 'ep') { const x = await api('/episodes/' + h[1]); if (n !== NAV) return; if (x.done === 10 && h[2] !== 'stages') await pageFinal(h[1]); else await pageEpisode(h[1]); }
    else if (h[0] === 'tools') await pageTools();
    else if (h[0] === 'settings' && h[1]) await ({ voice: setVoice, channel: setChannel }[h[1]] || pageSettings)();
    else await ({ radar: pageRadar, library: pageLibrary, doctor: pageDoctor, settings: pageSettings }[tab] || pageEpisodes)();
  } catch (e) { if (n === NAV) page(`<div class="card empty">${ic('warn')}<br>${esc(e.message)}</div>`); }
  if (n === NAV) { main.classList.add('in'); setTimeout(() => n === NAV && main.classList.remove('in'), 400); }
}
window.addEventListener('hashchange', route);
async function boot() {
  PROFILE = await api('/profile'); const u = PROFILE.ui || {}, r = document.documentElement.style;
  if (u.red) r.setProperty('--red', u.red); if (u.yellow) r.setProperty('--yellow', u.yellow);
  $('#chName').textContent = PROFILE.name || ''; initWindow(); const A = await api('/app'); if (!A.setup_done && !location.hash.replace(/^#\/?/, '')) history.replaceState(null, '', '#/setup'); await route(); badges(); setInterval(() => badges().catch(() => {}), 15000);
}
async function badges() {
  const [e, d] = await Promise.all([api('/episodes'), api('/doctor')]);
  $('[data-t=episodes]').classList.toggle('dot', e.some(s => !s.archived && Object.values(s.stages).some(x => x.state === 'waiting')));
  $('[data-t=doctor]').classList.toggle('dot', !!(d.result && d.result.count.bad));
}

/* ---------------------------------------------------------------- episodes */
const prog = st => `<div class="prog">${PROFILE.stages.map(k => { const x = st.stages[k] || {}; return `<i class="${x.state || ''}" data-lab="${esc(PROFILE.labels[k] + ': ' + (x.state === 'error' ? 'Stopped' : x.state === 'done' || !x.info ? STATE_TXT[x.state] || '' : STATE_TXT[x.state] + ', ' + x.info))}"></i>`; }).join('')}</div>`;
const LEGEND = `<div class="legend">${[['done', 'Done'], ['running', 'Running'], ['partial', 'Started'], ['waiting', 'Your pick or stopped'], ['', 'Not started']].map(x => `<span><i class="${x[0]}"></i>${x[1]}</span>`).join('')}</div>`;
/* hover or tap a bar: its stage name replaces the line above the bars */
function barLabel(e) {
  const b = e.target.closest && e.target.closest('.prog i'); if (!b) return; const l = b.parentElement.previousElementSibling; if (l._t == null) l._t = l.textContent;
  if (e.type === 'click') { e.preventDefault(); e.stopPropagation(); }
  clearTimeout(l._h); l.textContent = e.type === 'mouseout' ? l._t : b.dataset.lab; l.classList.toggle('yel', e.type !== 'mouseout'); if (e.type === 'mouseout') l._t = null;
}
['mouseover', 'mouseout', 'click'].forEach(t => document.addEventListener(t, barLabel, true));
/* Claude writes the texts in the chat: the app only shows what to say */
const sayCard = (say, title, sub) => `<div class="card"><div class="row"><span class="ic">${ic('wand')}</span><span class="grow"><b>${title}</b><span class="sm mut" style="display:block">${sub}</span></span></div><div class="row" style="margin-top:12px"><code class="grow">${esc(say)}</code><button class="btn small" data-say="${esc(say)}">${ic('copy')}Copy</button></div></div>`;
document.addEventListener('click', e => { const b = e.target.closest('[data-say]'); if (b) copy(b.dataset.say, 'Copied. Paste it to Claude.'); });
const TEXTS = { idea: 'idea', title: 'title', script: 'script', cast: 'scenes', scenes: 'scenes' }, WRITES = { idea: 'the ideas', title: 'the titles', script: 'the script', cast: 'the characters and scenes', scenes: 'the scenes' };
const claudeCard = (id, t) => sayCard('Continue ' + id, `Claude writes ${WRITES[t]}`, 'Tell Claude in your chat:');
const quota = q => !q ? '' : `<div class="card quota">${[['tts', 'Gemini voice']].map(k => `<div><span class="row"><span class="grow">${k[1]}</span><b>${q[k[0]].used}/${q[k[0]].limit} today</b></span><div class="track"><i style="width:${100 * q[k[0]].used / q[k[0]].limit}%;${q[k[0]].full ? 'background:var(--red)' : ''}"></i></div></div>`).join('')}</div>`;
const running = st => !!st.running || (st.jobs || []).some(j => j.running);
function epBadge(st) {
  const s = Object.values(st.stages).map(x => x.state);
  if (st.error) return '<span class="badge r">Error</span>';
  if (running(st)) return '<span class="badge y"><span class="spin"></span>Running</span>';
  if (s.includes('waiting')) return '<span class="badge r">Your pick</span>';
  if (s.includes('error')) return '<span class="badge r">Stopped</span>';
  return st.done === 10 ? `<span class="badge g">Finished</span>` : `<span class="badge">${st.done ?? 0} of 10</span>`;
}
async function pageEpisodes(old = false) {
  const render = async () => {
    const n = NAV, all = await api('/episodes'); if (n !== NAV) return; const eps = all.filter(s => !!s.archived === old), hid = all.length - eps.length;
    page((old ? head('Archived', 'Hidden, nothing is deleted.', ['#/', 'Episodes']) : head('Episodes')) + (eps.length && !old ? LEGEND : '') + (eps.map(st => `<a class="card" href="#/ep/${esc(st.id)}"><div class="row"><b class="grow yel sm">${esc(st.id.toUpperCase())}</b>${epBadge(st)}<button class="more" data-more="${esc(st.id)}" aria-label="More for ${esc(st.id)}">${ic('dots')}</button></div>
      <h2 class="two" style="margin-top:3px">${esc(st.title)}</h2><div class="sm mut one">${st.error ? esc(st.error) : st.imported ? 'Done, imported' : st.current ? 'Next: ' + esc(PROFILE.labels[st.current]) : 'All stages done'}</div>${prog(st)}</a>`).join('') || `<div class="card empty">${ic('film')}<br>${old ? 'Nothing archived' : 'No episodes yet'}</div>`) +
      (hid && !old ? `<a class="card row" href="#/archived"><span class="ic">${ic('box')}</span><b class="grow">Archived (${hid})</b>${ic('right')}</a>` : ''));
    $$('[data-more]').forEach(b => b.onclick = e => { e.preventDefault(); e.stopPropagation(); epMenu(all.find(s => s.id === b.dataset.more), render); });
  };
  await render(); if (!old) { foot(`<button class="btn pri" id="newEp">${ic('plus')}New episode</button>`); $('#newEp').onclick = () => newEpisode().catch(err); } every(4000, render);
}
const epMenuRows = st => `<button data-arch><span class="ic">${ic('box')}</span><span class="grow"><b>${st.archived ? 'Restore' : 'Archive'}</b><span class="sm mut">${st.archived ? 'Show it in Episodes again' : 'Hide it, restore it any time'}</span></span></button>` +
  (st.imported || st.done < 10 ? `<button data-imp><span class="ic">${ic(st.imported ? 'redo' : 'check')}</span><span class="grow"><b>${st.imported ? 'Not finished' : 'Mark as finished'}</b><span class="sm mut">${st.imported ? 'Show the real stages again' : 'For a video made outside Delta Studio'}</span></span></button>` : '');
function epMenuBind(st, after) {
  const go = (u, on, msg) => api(`/episodes/${st.id}/${u}`, { on }).then(() => { closeSheet(); toast(msg, 'ok'); badges(); after(); }).catch(err);
  $('[data-arch]').onclick = () => go('archive', !st.archived, st.id.toUpperCase() + (st.archived ? ' restored' : ' archived')); if ($('[data-imp]')) $('[data-imp]').onclick = () => go('imported', !st.imported, 'Saved');
}
function epMenu(st, after) { sheet(`<h2>${esc(st.id.toUpperCase())} · ${esc(st.title)}</h2><div class="card list">${epMenuRows(st)}</div><button class="btn" data-x>Close</button>`); epMenuBind(st, after); }
async function newEpisode(pre = {}) {
  const { id } = await api('/next-id');
  sheet(`<h2>New episode</h2><label class="f"><span>Topic</span><input id="nTopic" value="${esc(pre.topic || '')}" placeholder="cursed objects"></label>
    <label class="f"><span>Idea (optional)</span><textarea id="nIdea" rows="2" placeholder="Empty = choose from ideas later">${esc(pre.idea || '')}</textarea></label>
    <label class="f"><span>Episode id</span><input id="nId" value="${esc(id)}"></label>${pre.source ? `<p class="sm mut">From ${esc(pre.source)}. Remake it our way, never copy.</p>` : ''}
    <div class="btns"><button class="btn" data-x>Cancel</button><button class="btn pri" id="nOk">Create</button></div>`);
  $('#nOk').onclick = e => busyBtn(e.currentTarget, async () => { const r = await api('/episodes', { id: $('#nId').value.trim(), topic: $('#nTopic').value.trim(), idea: $('#nIdea').value.trim() }); closeSheet(); toast(r.id + ' created', 'ok'); location.hash = '#/ep/' + r.id; });
  $('#nTopic').focus();
}

/* ---------------------------------------------------------------- one episode */
const RUN = { auto: false, new_voice: false, until: '' };
const pendStage = st => Object.keys(CHECKPOINT).find(k => CHECKPOINT[k] === st.pending && st.stages[k].state !== 'done');
async function runEp(id, o = {}) {
  try { const j = await api(`/episodes/${id}/run`, { auto: RUN.auto, new_voice: RUN.new_voice, ...o }); toast('Started: ' + j.label, 'ok'); if (location.hash === '#/ep/' + id) route(); else location.hash = '#/ep/' + id; } catch (e) { err(e); }
}
let EPST = null;
async function pageEpisode(id) {
  let last = '';
  const render = async () => {
    const n = NAV, st = await api('/episodes/' + id); if (n !== NAV) return;
    EPST = st; const pk = pendStage(st), busy = running(st), job = (st.jobs || []).find(j => j.running), bad = PROFILE.stages.find(k => st.stages[k].state === 'error'); let info = '';
    if (busy) {
      const g = job ? await api(`/jobs/${encodeURIComponent(job.id)}/log`) : await api(`/episodes/${id}/runlog`); last = g.text.trim().split('\n').pop() || last; if (n !== NAV) return;
      info = `<div class="card"><div class="row"><span class="spin yel"></span><h2 class="grow">${esc(PROFILE.labels[(st.running || {}).stage] || (job || {}).label || 'Working')}</h2></div><p class="sm mut sel" style="margin-top:8px">${esc(last.slice(0, 220))}</p></div>`;
    } else if (bad) info = `<div class="card"><h2 class="redtx">Stopped at ${esc(PROFILE.labels[bad])}</h2><p class="sm sel" style="margin-top:6px">${esc(st.stages[bad].info)}</p></div>`;
    const cl = !busy && !pk && TEXTS[st.claude] ? st.claude : null; if (cl) info = claudeCard(id, cl);
    page(head(st.title, `<span class="yel"><b>${esc(id.toUpperCase())}</b></span> · ${st.done} of 10 done`, ['#/', 'Episodes']) + info +
      `<div class="card list">${PROFILE.stages.map((k, i) => { const s = st.stages[k], S = s.state; return `<a ${st.imported ? '' : `href="#/ep/${id}/s/${k}"`}><span class="ic ${S}">${S === 'done' ? ic('check') : S === 'running' ? '<span class="spin"></span>' : S === 'error' ? ic('warn') : i + 1}</span><span class="grow"><b>${esc(s.label)}</b><span class="sm mut one">${esc(s.info || STATE_TXT[S])}</span></span>${S === 'waiting' ? '<span class="badge r">Your pick</span>' : st.imported ? '' : ic('right')}</a>`; }).join('')}</div>
      ${quota(st.quota)}<div class="card list">${st.stages.build.state === 'done' ? `<a href="#/ep/${id}/final"><span class="ic">${ic('film')}</span><span class="grow"><b>Publish</b><span class="sm mut">CapCut, thumbnail, title, tags</span></span>${ic('right')}</a>` : ''}<a href="#/ep/${id}/log"><span class="ic">${ic('log')}</span><b class="grow">Log</b>${ic('right')}</a></div>`);
    const f = busy ? (job ? `<button class="btn" id="fStop">${ic('stop')}Stop</button>` : `<button class="btn" disabled><span class="spin"></span>Running in a terminal</button>`)
      : pk ? `<a class="btn pri" href="#/ep/${id}/s/${pk}">${ic('check')}Choose: ${esc(PROFILE.labels[pk])}</a>`
        : cl ? `<button class="btn pri" data-say="Continue ${id}">${ic('copy')}Copy for Claude</button>` : st.current ? `<button class="btn pri" id="fRun">${ic('play')}${bad ? 'Try again' : st.done ? 'Continue' : 'Start'}</button>` : `<button class="btn" disabled>${ic('check')}Episode finished</button>`;
    if (foot(f + (busy ? '' : `<button class="btn icon" id="fOpt" aria-label="Run options" title="Run options">${ic('dots')}</button>`))) {
      if ($('#fRun')) $('#fRun').onclick = () => runEp(id);
      if ($('#fStop')) $('#fStop').onclick = () => ask('Stop now?', 'Finished work is kept. You can continue later.', 'Stop', () => api(`/jobs/${job.id}/stop`, {}).then(() => { toast('Stopped'); render(); }).catch(err));
      if ($('#fOpt')) $('#fOpt').onclick = () => runOptions(id, EPST);
    }
  };
  await render(); every(2000, render);
}
function runOptions(id, st) {
  sheet(`<h2>Run options</h2><div class="card list">${[['auto', 'Pick for me', 'Takes option 1 at every choice. A second Claude writes the texts and uses your plan.'], ['new_voice', 'Choose a new voice', 'Shows the voice samples again']].map(o => `<button data-o="${o[0]}" data-t="${o[1]}" aria-pressed="${RUN[o[0]]}"><span class="grow"><b>${o[1]}: ${RUN[o[0]] ? 'On' : 'Off'}</b><span class="sm mut">${o[2]}</span></span><i class="sw ${RUN[o[0]] ? 'on' : ''}"></i></button>`).join('')}</div>
    <label class="f"><span>Run until</span><select id="oUntil"><option value="">The next choice</option>${PROFILE.stages.map(s => `<option value="${s}">${esc(PROFILE.labels[s])}</option>`).join('')}</select></label><div class="card list">${epMenuRows(st)}</div><div class="btns"><button class="btn" data-x>Close</button><button class="btn pri" id="oRun">${ic('play')}Run</button></div>`);
  $$('[data-o]').forEach(b => b.onclick = () => { const k = b.dataset.o; RUN[k] = !RUN[k]; b.setAttribute('aria-pressed', RUN[k]); $('.sw', b).classList.toggle('on', RUN[k]); $('b', b).textContent = b.dataset.t + ': ' + (RUN[k] ? 'On' : 'Off'); });
  epMenuBind(st, () => { location.hash = '#/'; });
  $('#oRun').onclick = () => { const until = $('#oUntil').value; closeSheet(); runEp(id, until ? { until } : {}); };
}
/* finished episode: everything needed to publish */
async function pageFinal(id, part) {
  const render = async () => {
    const n = NAV, [d, st] = await Promise.all([api(`/episodes/${id}/final`), api('/episodes/' + id)]); if (n !== NAV) return; const m = d.meta, busy = running(st);
    const box = (k, t, big) => m[k] ? `<div class="card"><div class="row"><b class="grow">${t}</b><button class="btn small" data-cp="${k}">${ic('copy')}Copy</button></div><div class="sel meta ${big ? 'mb' : ''}">${esc(m[k])}</div></div>` : '';
    if (page(head(d.title, `<b class="yel">${esc(id.toUpperCase())}</b> · ${d.imported ? 'Done, imported' : st.done === 10 ? 'Finished' : st.done + ' of 10 done'}`, part ? ['#/ep/' + id, id.toUpperCase()] : ['#/', 'Episodes']) +
      (d.thumb ? `<div class="card shot"><img src="${d.thumb}" alt="Thumbnail"><button class="btn small" id="fz" style="width:100%">${ic('eye')}Full size</button></div>` : `<div class="card empty">No thumbnail yet</div>`) +
      `<div class="card row"><span class="ic">${ic('film')}</span><span class="grow"><b>${d.project ? 'CapCut project: ' + esc(d.project) : 'No CapCut project yet'}</b><span class="sm mut" style="display:block">${!d.project ? 'Set capcut.target in config.json' : !d.project_exists ? 'Create an empty project with this name in CapCut first' : d.to_install ? 'A newer version is ready' : 'Choose it on the CapCut home screen'}</span></span></div>
      <h3>For YouTube</h3>${m.source === 'your file' ? '' : '<div class="card sm">Draft made from the script and the voice timings. Read it before you publish.</div>'}` + box('title', 'Title', 1) + box('description', 'Description') + box('chapters', 'Chapters') + box('tags', 'Tags') +
      `<div class="card list">${part ? '' : `<a href="#/ep/${id}/stages"><span class="ic">${ic('list')}</span><b class="grow">All stages</b>${ic('right')}</a>`}${epMenuRows(st)}</div>`)) {
      if ($('#fz')) $('#fz').onclick = () => zoom(d.thumb, '', d.thumb_4k); $$('[data-cp]').forEach(b => b.onclick = () => copy(m[b.dataset.cp], uc(b.dataset.cp) + ' copied')); epMenuBind(st, () => { location.hash = '#/'; });
    }
    if (foot((busy ? `<button class="btn" disabled><span class="spin"></span>Working</button>` : d.to_install ? `<button class="btn pri" id="fIn">${ic('up')}Put in CapCut</button>` : `<button class="btn pri" id="fCc" ${d.capcut ? '' : 'disabled'}>${ic('play')}Open in CapCut</button>`) + `<button class="btn" id="fDir">${ic('folder')}Open folder</button>`)) {
      if ($('#fCc')) $('#fCc').onclick = () => api(`/episodes/${id}/open/capcut`, {}).then(() => toast('CapCut is starting' + (d.project ? '. Open the project ' + d.project : ''), 'ok')).catch(err);
      if ($('#fIn')) $('#fIn').onclick = () => ask('Put in CapCut?', `The project ${esc(d.project)} gets the newest version. The old one is backed up first. CapCut must be closed.`, 'Put in CapCut', () => api(`/episodes/${id}/install`, {}).then(render).catch(err));
      $('#fDir').onclick = () => api(`/episodes/${id}/open/folder`, {}).catch(err);
    }
  };
  await render(); every(4000, render);
}
/* the clipboard API needs focus; the old way works everywhere */
async function copy(t, msg) { try { await navigator.clipboard.writeText(t); } catch { const a = document.createElement('textarea'); a.value = t; document.body.append(a); a.select(); const ok = document.execCommand('copy'); a.remove(); if (!ok) return toast('Could not copy', 'err'); } toast(msg, 'ok'); }
async function pageLog(id) {
  const st = await api('/episodes/' + id), opts = (st.jobs || []).map(j => [j.id, `${uc(j.label)} · ${new Date(j.started * 1000).toLocaleTimeString()}`]);
  (st.old_logs || []).map(f => f.replace(/\.log$/, '')).filter(f => !opts.some(o => o[0] === f)).forEach(f => opts.push([f, 'Earlier · ' + f.slice(0, 15)])); opts.push(['runlog', 'All runs']);
  let cur = opts[0][0], off = cur === 'runlog' ? -1 : 0, wait = false;
  page(head('Log', '', ['#/ep/' + id, id.toUpperCase()]) + `<select id="lSel" aria-label="Which log" style="margin-bottom:12px">${opts.map(o => `<option value="${esc(o[0])}">${esc(o[1])}</option>`).join('')}</select><div class="card"><pre class="log" id="log"></pre></div>`);
  const poll = async () => {
    if (wait) return; wait = true;
    try {
      const c = cur, r = c === 'runlog' ? await api(`/episodes/${id}/runlog?offset=${off}`) : await api(`/jobs/${encodeURIComponent(c)}/log?offset=${off}`), el = $('#log'), m = $('#main'); if (c !== cur || !r.text || !el) return;
      const end = m.scrollHeight - m.scrollTop - m.clientHeight < 60 || !el.innerHTML; off = r.offset;
      el.insertAdjacentHTML('beforeend', r.text.replace(/\r/g, '').split('\n').map(l => { const k = /^\$ |^--- boo/.test(l) ? 'c' : /STOP|Error|error|Traceback|failed|exit code [13-9]/.test(l) ? 'e' : /waiting|WARN|quota|busy/i.test(l) ? 'w' : /: ok\b| ok |done|\[exit code 0\]/.test(l) ? 'k' : ''; return k ? `<span class="${k}">${esc(l)}</span>` : esc(l); }).join('\n'));
      if (end) m.scrollTop = m.scrollHeight;
    } finally { wait = false; }
  };
  $('#lSel').onchange = e => { cur = e.target.value; off = cur === 'runlog' ? -1 : 0; $('#log').innerHTML = ''; poll().catch(err); };
  await poll(); every(1200, poll);
}

/* ---------------------------------------------------------------- a stage: choose first, then confirm */
async function pageStage(id, k) {
  let sel = null, key = '', d = null, st = null, who = null; const cp = CHECKPOINT[k]; if (!PROFILE.labels[k]) throw new Error('No such stage');
  const again = () => { const go = () => runEp(id, { stage: k }); st.stages[k].state === 'todo' ? go() : ask('Run this stage again?', 'It can make new versions and use your free daily quota.', 'Run again', go); };
  const redo = () => `<button class="btn icon" id="sAgain" aria-label="Run this stage again" title="Run this stage again">${ic('redo')}</button>`;
  const bind = () => { if ($('#sAgain')) $('#sAgain').onclick = again; if ($('#sRun')) $('#sRun').onclick = again; if ($('#sGo')) $('#sGo').onclick = () => runEp(id); };
  const top = () => { const s = st.stages[k]; return head(s.label, s.state === 'error' ? `<span class="badge r">Stopped</span>` : s.state === 'waiting' ? 'Choose one, then confirm.' : esc(STATE_TXT[s.state]), ['#/ep/' + id, st.title.length > 34 ? id.toUpperCase() : st.title]) + (s.state === 'error' ? `<div class="card sm sel">${esc(s.info)}</div>` : ''); };
  const confirmBar = chosen => {
    const busy = running(st), f = busy ? `<button class="btn" disabled><span class="spin"></span>Running</button>` : sel != null && sel !== chosen ? `<button class="btn pri" id="sOk">${ic('check')}Confirm pick</button>`
      : chosen != null ? (k === 'characters' ? `<button class="btn" disabled>${ic('check')}Approved</button>` : st.current ? `<button class="btn yell" id="sGo">${ic('play')}Continue</button>` : `<button class="btn" disabled>${ic('check')}Picked</button>`) : `<button class="btn pri" disabled>Confirm pick</button>`;
    if (foot(f + (busy ? '' : redo()))) bind();
  };
  const tick = n => `<span class="tick">${ic('check')}</span>`;
  const choose = (chosen, name, body, after, onMark) => {
    const mark = () => { $$('.opt').forEach(o => { const on = +o.dataset.n === (sel ?? chosen); o.classList.toggle('on', on); o.setAttribute('aria-checked', on); }); if (onMark) onMark(sel ?? chosen); confirmBar(chosen);
      const save = async () => { const r = await api(`/episodes/${id}/pick`, body(sel)); if (r.warn && r.warn.length) return toast('Not saved: ' + r.warn.join(' · '), 'err'); toast(name + ' saved', 'ok'); sel = null; key = ''; if (after) await after(); await render(); badges(); };
      if ($('#sOk')) $('#sOk').onclick = e => { const v = k === 'characters' && d.rows.find(x => x.id === who).versions.find(x => x.n === sel); if (v && v.state === 'bad') ask('This picture does not match', esc(v.why) + '. Every scene would copy it.', 'Use it anyway', () => save().catch(err)); else busyBtn(e.currentTarget, save); }; };
    $$('.opt').forEach(o => { const go = () => { sel = +o.dataset.n; mark(); }; o.onclick = e => { if (!e.target.closest('[data-no],.play')) go(); }; o.onkeydown = e => { if (e.target === o && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); go(); } }; });
    $$('[data-zoom]').forEach(b => b.onclick = () => zoom(b.dataset.zoom, '', b.dataset.full)); mark();
  };
  const opt = (n, html) => `<div class="card opt" role="radio" aria-checked="false" tabindex="0" data-n="${n}">${html}</div>`;

  const characters = () => {
    const rows = d.rows; if (!rows.length) { page(top() + `<div class="card empty">No characters yet.<br>Claude writes them with the scenes.</div>`); if (foot(`<a class="btn pri" href="#/ep/${id}/s/scenes">Go to Scenes</a>`)) bind(); return; }
    if (!rows.some(r => r.id === who)) who = (rows.find(r => !r.approved) || rows[0]).id;
    const r = rows.find(x => x.id === who), left = rows.filter(x => !x.approved).length, made = r.versions, chosen = r.approved ? (r.choice ?? 0) : null, busy = running(st), dis = busy ? 'disabled' : '';
    const MK = { ok: ['g', 'Match'], warn: ['y', 'Check'], bad: ['r', 'No match'], unchecked: ['', 'Not checked'] };
    $('#main')._h = null;
    page(top() + `<div class="chips">${rows.map(x => `<button data-c="${esc(x.id)}" class="${x.id === who ? 'on' : ''}">${x.approved ? ic('check') : ''}${esc(x.name || x.id)}</button>`).join('')}</div>
      <div class="card"><div class="row"><h2 class="grow">${esc((r.name || r.id).replace(/ \(.*/, ''))} · ${rows.indexOf(r) + 1} of ${rows.length}</h2><span class="badge ${left ? '' : 'g'}">${rows.length - left} approved</span></div><div class="track"><i style="width:${100 * (rows.length - left) / rows.length}%"></i></div><p class="sm mut two">${esc(r.description)}</p></div>
      ${r.own ? `<div class="card shot"><img src="${r.approved_image}" alt=""><b>Your own picture is the approved reference</b></div>` : ''}
      ${made.length ? `<div class="vgrid" style="grid-template-columns:repeat(${Math.min(3, made.length)},1fr)">${made.map(v => opt(v.n, `<img src="${v.image}" alt="Version ${v.n}"><div class="row">${tick()}<b>${v.n}</b></div><div class="row"><span class="badge ${MK[v.state][0]}">${MK[v.state][1]}</span></div>`)).join('')}</div><div class="card shot" id="bigv" hidden><img alt="" id="bigi"><div class="row"><span class="grow"><b id="bigt"></b><span class="sm mut" id="bigw" style="display:block"></span></span><button class="btn small" id="bigz">${ic('eye')}Zoom</button></div></div>` : r.own ? '' : r.approved_image ? `<div class="card shot"><img src="${r.approved_image}" alt="">Approved picture</div>` : '<div class="card empty">No pictures yet. Run this stage to make them.</div>'}
      <h3>None of them is right?</h3><div class="card list"><button id="cUp" ${dis}><span class="ic">${ic('up')}</span><span class="grow"><b>Upload my own reference</b><span class="sm mut">Best: the subject alone on white</span></span>${ic('right')}</button><button id="cRe" ${dis}><span class="ic">${ic('redo')}</span><span class="grow"><b>Regenerate with notes</b><span class="sm mut">Say what to change, get 3 new versions</span></span>${ic('right')}</button></div><input type="file" id="cFile" accept="image/png,image/jpeg,image/webp" hidden>`);
    $$('[data-c]').forEach(b => b.onclick = () => { who = b.dataset.c; sel = null; characters(); $('#main').scrollTop = 0; }); $('.chips .on').scrollIntoView({ inline: 'center', block: 'nearest' });
    const url = `/episodes/${id}/characters/${r.id}`;
    $('#cUp').onclick = () => $('#cFile').click();
    $('#cFile').onchange = e => { const f = e.target.files[0]; e.target.value = ''; if (!f) return; const src = URL.createObjectURL(f);
      sheet(`<h2>Use this for ${esc(r.name || r.id)}?</h2><div class="card shot"><img src="${src}" alt=""></div><p class="sm mut">It becomes the approved reference. Every scene copies it, so use a picture you have the right to use.</p><div class="btns"><button class="btn" data-x>Cancel</button><button class="btn pri" id="upOk">${ic('check')}Use it</button></div>`);
      $('#upOk').onclick = x => busyBtn(x.currentTarget, async () => { const q = await fetch('/api' + url + '/upload', { method: 'POST', headers: { 'X-Delta-Token': TOKEN }, body: f }); if (!q.ok) throw new Error((await q.json()).detail || 'Upload failed'); closeSheet(); toast('Your picture is approved', 'ok'); sel = null; key = ''; await render(); badges(); }); };
    $('#cRe').onclick = () => { sheet(`<h2>New versions of ${esc(r.name || r.id)}</h2><label class="f"><span>What should change?</span><textarea id="reN" rows="4" maxlength="600" placeholder="Only the mask, no person. Cracked white porcelain."></textarea></label><p class="sm mut">Makes 3 new pictures in Google Flow. The old ones stay.</p><div class="btns"><button class="btn" data-x>Cancel</button><button class="btn pri" id="reOk">${ic('redo')}Make 3 versions</button></div>`); $('#reN').focus();
      $('#reOk').onclick = x => busyBtn(x.currentTarget, async () => { await api(url + '/regenerate', { notes: $('#reN').value }); closeSheet(); toast('Started: 3 new versions', 'ok'); key = ''; await render(); }); };
    if (!made.length && !r.approved) { if (foot(`<button class="btn pri" id="sRun" ${dis}>${ic('play')}Make pictures</button>`)) bind(); return; }
    choose(chosen, r.name || r.id, n => ({ name: 'characters', picks: { [who]: n }, anyway: true }), async () => { const w = await api(`/episodes/${id}/checkpoint/characters`); who = (w.rows.find(x => !x.approved) || {}).id || who; $('#main').scrollTop = 0; },
      v => { const x = made.find(m => m.n === v); $('#bigv') && ($('#bigv').hidden = !x); if (x) { $('#bigi').src = x.image; $('#bigt').textContent = 'Version ' + v + ': ' + MK[x.state][1].toLowerCase(); $('#bigw').textContent = [x.why, x.notes && 'Your notes: ' + x.notes].filter(Boolean).join(' · '); $('#bigz').onclick = () => zoom(x.image); } });
  };

  const render = async () => {
    const n = NAV, s1 = await api('/episodes/' + id); if (n !== NAV) return; st = s1; const s = st.stages[k], nk = [s.state, s.info, st.pending, running(st), st.current, st.claude].join('|'), cl = TEXTS[st.claude] === k ? st.claude : null; if (nk === key) return;
    if (!cp) {
      if (k === 'scenes' && !running(st)) { key = nk; page(top() + (s.state === 'error' ? '' : `<div class="card">${esc(s.info) || 'Planned after the voice, so every picture fits its sentence.'}</div>`) + (cl ? claudeCard(id, cl) : s.state === 'done' ? sayCard(`Change the scenes of ${id}: `, 'Want other scenes?', 'Tell Claude what to change:') : '')); foot(); return; }
      const imgs = k === 'images' ? await api(`/episodes/${id}/images`) : []; if (n !== NAV) return; key = nk;
      page(top() + (s.state === 'error' ? '' : `<div class="card">${esc(s.info) || 'This stage runs by itself.'}</div>`) + (imgs.length ? `<h3>${imgs.length} images</h3><div class="gal one1 wide">${imgs.map(i => `<button data-zoom="${i.image}"><img loading="lazy" src="${i.image}" alt=""><span>${esc(i.name)}</span></button>`).join('')}</div>` : ''));
      $$('[data-zoom]').forEach(b => b.onclick = () => zoom(b.dataset.zoom));
      if (foot(`<button class="btn ${s.state === 'done' ? '' : 'pri'}" id="sRun" ${running(st) ? 'disabled' : ''}>${running(st) ? '<span class="spin"></span>Running' : ic(s.state === 'done' ? 'redo' : 'play') + (s.state === 'done' ? 'Run again' : 'Run this stage')}</button>`)) bind(); return;
    }
    const x = await api(`/episodes/${id}/checkpoint/${cp}`); if (n !== NAV) return; d = x; key = nk; soundOff();
    if (cp === 'characters') return characters();
    const chosen = d.decided ? d.decided.choice ?? null : null; $('#main')._h = null;
    if (!d.options.length && cl) { page(top() + claudeCard(id, cl)); foot(); return; }
    if (!d.options.length && s.state === 'done') { page(top() + `<div class="card empty">${esc(s.info || 'Already decided')}</div>`); foot(); return; }
    if (!d.options.length && TEXTS[k]) { page(top() + '<div class="card empty">Not yet. The steps before it come first.</div>'); foot(); return; }
    if (!d.options.length) { page(top() + `<div class="card empty">${s.state === 'done' ? esc(s.info || 'Already decided') : 'No options yet.'}</div>`); if (foot(`<button class="btn ${s.state === 'done' ? '' : 'pri'}" id="sRun" ${running(st) ? 'disabled' : ''}>${ic('play')}Make options</button>`)) bind(); return; }
    page(top() + (d.outline ? `<button class="card row" id="outl"><span class="ic">${ic('list')}</span><b class="grow">Outline</b>${ic('right')}</button>` : '') + d.options.map(o => {
      if (cp === 'script') return opt(o.n, `<div class="row">${tick()}<span class="big grow">Version ${o.n}</span><span class="sm mut">${fmt(o.words)} words</span></div><div class="script">${esc(o.text)}</div><button class="btn small" data-no data-read style="margin-top:10px">Read all</button>`);
      if (cp === 'voice') return opt(o.n, `<div class="row">${tick()}<span class="big grow">${esc(o.value)}</span><span class="sm mut">${esc(o.label.replace(o.value, '').trim())}</span></div><div class="row" style="margin-top:14px">${o.audio ? playBtn(o.audio, 1) : ''}<div class="grow"><b>Listen</b><div class="track"><i></i></div></div></div>`);
      if (cp === 'thumbnail') return opt(o.n, `<img src="${o.image}" alt="Thumbnail ${o.n}"><div class="row">${tick()}<span class="grow"><span class="big">Version ${o.n}</span><span class="sm mut" style="display:block">${esc(o.label)}</span></span><button class="btn small" data-no data-zoom="${o.image}" data-full="${o.image_4k}">${ic('eye')}Zoom</button></div>`);
      const m = o.label.match(/^(.*?)\s{2}\((.*)\)$/s) || [0, o.label, '']; return opt(o.n, `<div class="row" style="align-items:flex-start">${tick()}<span class="grow"><span class="big">${esc(m[1])}</span>${m[2] ? `<span class="sm mut" style="display:block;margin-top:5px">${esc(m[2])}</span>` : ''}</span></div>`);
    }).join('') + (cp === 'voice' ? '<div class="card sm">This voice is saved for the whole channel.</div>' : ''));
    if ($('#outl')) $('#outl').onclick = () => sheet(`<h2>Outline</h2><div class="script open" style="margin-bottom:16px">${esc(d.outline)}</div><button class="btn" data-x>Close</button>`);
    $$('[data-read]').forEach(b => b.onclick = () => { b.textContent = b.previousElementSibling.classList.toggle('open') ? 'Show less' : 'Read all'; });
    choose(chosen, PROFILE.labels[k], n2 => ({ name: cp, n: n2 }));
  };
  await render(); every(2500, () => $('#sOk') || !$('#modal').classList.contains('hidden') ? null : render());
}

/* ---------------------------------------------------------------- radar */
const RADAR = { sort: 'ratio', only: true };
async function pageRadar() {
  let d; const SORT = { ratio: 'Best ratio', views: 'Most views', published: 'Newest', cuts_per_min: 'Fastest editing', avg_shot_s: 'Shortest shots' };
  const render = async () => {
    const n = NAV, x = await api('/radar'); if (n !== NAV) return; d = x; const up = RADAR.sort === 'avg_shot_s', v = r => r[RADAR.sort] ?? (up ? 1e9 : -1);
    const rows = d.rows.filter(r => !RADAR.only || r.ratio >= d.min_ratio).sort((a, b) => (v(a) > v(b) ? 1 : v(a) < v(b) ? -1 : 0) * (up ? 1 : -1)), q = (a, t) => `<div><b>${a ?? '–'}</b><span>${t}</span></div>`;
    if (page(head('Radar', d.updated ? 'Updated ' + ago(d.updated) : 'Never scanned') + (d.youtube_key ? '' : sayCard('/delta:setup', 'The radar needs a free YouTube key', 'Claude helps you add it. Tell Claude:')) +
      `<div class="seg"><button data-only="1" class="${RADAR.only ? 'on' : ''}">Outliers ${d.min_ratio}×+</button><button data-only="" class="${RADAR.only ? '' : 'on'}">All videos</button></div>
      <div class="row" style="margin-bottom:12px"><select id="rSort" class="grow" aria-label="Sort by">${Object.entries(SORT).map(s => `<option value="${s[0]}" ${s[0] === RADAR.sort ? 'selected' : ''}>${s[1]}</option>`).join('')}</select><button class="btn small" id="rCh">${ic('list')}Channels (${d.channels.length})</button></div><a class="card row" href="#/radar/find"><span class="ic">${ic('find')}</span><span class="grow"><b>Find channels like mine</b><span class="sm mut" style="display:block">Suggestions from YouTube</span></span>${ic('right')}</a>` +
      (rows.map((r, i) => `<div class="card"><div class="row"><span class="ratio">${r.ratio.toFixed(1)}×</span><span class="grow sm mut one">${esc(r.channel)}</span><span class="sm mut">${esc(String(r.published).slice(0, 10))}</span></div><h2 class="sel" style="margin-top:2px">${esc(r.title)}</h2>
        <div class="stats">${q(short(r.views), 'views')}${q(short(r.avg), 'channel average')}${q(r.cuts == null ? null : fmt(r.cuts), 'cuts')}${q(r.avg_shot_s == null ? null : r.avg_shot_s + ' s', 'average shot')}${q(r.cuts_per_min, 'cuts per minute')}<div style="padding:0;background:none"><a class="btn small" style="width:100%;height:100%" href="${esc(r.url)}" target="_blank" rel="noopener">${ic('eye')}Watch</a></div></div>
        <button class="btn" style="margin-top:12px" data-i="${i}">${ic('plus')}Make an episode</button></div>`).join('') || `<div class="card empty">${ic('radar')}<br>${d.rows.length ? 'No outliers in this scan.' : d.channels.length ? 'No videos yet. Tap “Scan channels”.' : 'Add channels first.'}</div>`))) {
      $$('[data-only]').forEach(b => b.onclick = () => { RADAR.only = !!b.dataset.only; render(); }); $('#rSort').onchange = e => { RADAR.sort = e.target.value; render(); }; $('#rCh').onclick = channels;
    }
    $$('[data-i]').forEach(b => b.onclick = () => { const r = rows[+b.dataset.i]; newEpisode({ topic: r.title, idea: r.title, source: `${r.channel} (${r.ratio.toFixed(1)}×)` }).catch(err); });
    if (foot(d.job ? `<button class="btn" disabled><span class="spin"></span>Scanning…</button>` : !d.channels.length ? `<a class="btn pri" href="#/radar/find">${ic('find')}Find channels like mine</a>` : `<button class="btn pri" id="rGo" ${d.youtube_key ? '' : 'disabled'}>${ic('redo')}Scan channels</button>`) && $('#rGo')) $('#rGo').onclick = scan;
  };
  const go = shots => api('/radar/refresh', { shots }).then(() => { toast('Scan started', 'ok'); render(); }).catch(err);
  const scan = () => { sheet(`<h2>Scan channels</h2><p class="mut">“With editing” also counts the cuts of the 5 best videos. It is slower.</p><div class="btns" style="flex-direction:column"><button class="btn pri" id="s0">${ic('redo')}Quick scan</button><button class="btn" id="s5">${ic('film')}With editing (top 5)</button><button class="btn" data-x>Cancel</button></div>`); $('#s0').onclick = () => { closeSheet(); go(0); }; $('#s5').onclick = () => { closeSheet(); go(5); }; };
  const channels = () => { sheet(`<h2>Channels to watch</h2><label class="f"><span>One per line: @handle or UC… id</span><textarea id="rTxt" rows="10" spellcheck="false">${esc(d.channels.map(c => c.handle || c.id).join('\n'))}</textarea></label><div class="btns"><button class="btn" data-x>Cancel</button><button class="btn pri" id="rSave">Save</button></div>`); $('#rSave').onclick = e => busyBtn(e.currentTarget, async () => { const r = await put('/radar/channels', { channels: $('#rTxt').value.split('\n') }); closeSheet(); toast(r.channels.length + ' channels saved', 'ok'); render(); }); };
  await render(); every(4000, render);
}

/* suggested channels: tick, then add. Used by Radar and by the setup guide */
async function finder(el, changed) {
  const tick = new Set(); let d = await api('/radar/find'), have = new Set((await api('/radar')).channels.map(c => (c.handle || c.id).toLowerCase()));
  const show = () => {
    const l = d.channels.filter(c => !have.has(c.ref.toLowerCase()));
    el.innerHTML = `<div class="card"><label class="f"><span>Search words, one search per line</span><textarea id="fw" rows="4" spellcheck="false">${esc(d.words.join('\n'))}</textarea></label><button class="btn" id="fg">${ic('find')}${d.at ? 'Search again' : 'Search YouTube'}</button><p class="sm mut" style="margin-top:8px">${d.at ? 'Searched ' + ago(d.at) + '. ' : ''}Free: YouTube allows about 20 searches like this a day.</p></div>` +
      (l.length ? `<div class="card list">${l.map(c => `<button data-r="${esc(c.ref)}" role="checkbox" aria-checked="${tick.has(c.ref)}"><span class="tickb ${tick.has(c.ref) ? 'on' : ''}">${ic('check')}</span><span class="grow"><b>${esc(c.name)}</b><span class="sm mut">${short(c.subs)} subscribers · ${short(c.avg_views)} views per video</span><span class="sm two">${esc(c.sample)}</span></span></button>`).join('')}</div>` : d.at ? '<div class="card empty">No new channels found. Try other words.</div>' : '');
    $$('[data-r]', el).forEach(b => b.onclick = () => { const r = b.dataset.r, on = !tick.has(r); on ? tick.add(r) : tick.delete(r); $('.tickb', b).classList.toggle('on', on); b.setAttribute('aria-checked', on); changed(tick.size); });
    $('#fg', el).onclick = async e => { const b = e.currentTarget, w = $('#fw', el).value.split('\n').map(x => x.trim()).filter(Boolean); b.disabled = true; b.innerHTML = '<span class="spin"></span>Searching…'; try { d = await api('/radar/find', { words: w }); tick.clear(); } catch (x) { err(x); } if (el.isConnected) { show(); changed(tick.size); } };
  };
  show(); changed(0);
  return async () => { const cur = (await api('/radar')).channels.map(c => c.handle || c.id); await put('/radar/channels', { channels: [...cur, ...tick] }); const n = tick.size; tick.forEach(t => have.add(t.toLowerCase())); tick.clear(); if (el.isConnected) { show(); changed(0); } return n; };
}
async function pageFind() {
  page(head('Find channels', 'Tick the channels to watch.', ['#/radar', 'Radar']) + '<div id="fi"></div>'); let add;
  const bar = n => { if (foot(`<button class="btn pri" id="fa" ${n ? '' : 'disabled'}>${ic('plus')}${n ? `Add ${n} ${n === 1 ? 'channel' : 'channels'}` : 'Add channels'}</button>`)) $('#fa').onclick = () => add().then(k => { toast(k + (k === 1 ? ' channel added' : ' channels added'), 'ok'); location.hash = '#/radar'; }).catch(err); };
  add = await finder($('#fi'), bar);
}

/* ---------------------------------------------------------------- setup guide */
let STEP = 0;
async function pageSetup() {
  const n = NAV, T = ['Voice', 'Channels', 'Check'], last = STEP === 2; let check;
  const go = d => { STEP += d; route(); }, done = async () => { await put('/app', { setup_done: true }); STEP = 0; location.hash = '#/'; };
  const bar = (label, fn, off, icon = 'right') => { if (foot(`${STEP ? `<button class="btn icon" id="wB" aria-label="Back">${ic('left')}</button>` : ''}<button class="btn" id="wS">${last ? (label === 'Finish' ? 'Check' : 'Finish') : 'Skip'}</button><button class="btn pri" id="wN" ${off ? 'disabled' : ''}>${off === 'spin' ? '<span class="spin"></span>' : ic(icon)}${label}</button>`)) { if ($('#wB')) $('#wB').onclick = () => go(-1); $('#wS').onclick = () => last ? (label === 'Finish' ? check() : done()).catch(err) : go(1); $('#wN').onclick = e => busyBtn(e.currentTarget, fn); } };
  const top = (t, sub) => head(t, sub) + `<div class="steps">${T.map((x, i) => `<span class="${i === STEP ? 'on' : i < STEP ? 'ok' : ''}"><b>${i < STEP ? '✓' : i + 1}</b>${x}</span>`).join('')}</div>`;
  if (STEP === 0) {
    const d = await api('/voices'); if (n !== NAV) return; let sel = d.channel_voice[d.tts_backend] ? d.tts_backend + '|' + d.channel_voice[d.tts_backend] : null;
    const card = v => `<div class="card opt" role="radio" tabindex="0" data-v="${v.kind}|${v.name}"><div class="row"><span class="tick">${ic('check')}</span><span class="grow"><span class="big">${esc(v.name.replace(/^[a-z]{2}_/, '').replace(/^./, c => c.toUpperCase()))}</span><span class="track" style="display:block"><i></i></span></span>${v.audio ? playBtn(v.audio) : `<button class="btn small" data-mk="${v.kind}|${v.name}">Make sample</button>`}</div></div>`;
    page(top('Channel voice', 'Every episode will use it.') + [['local', 'Kokoro: on this PC, free, no limit'], ...(d.gemini_key ? [['gemini', 'Gemini: 10 free requests a day']] : [])].map(g => `<h3>${g[1]}</h3>` + d.voices.filter(v => v.kind === g[0]).map(card).join('')).join(''));
    const mark = () => { $$('[data-v]').forEach(o => { o.classList.toggle('on', o.dataset.v === sel); o.setAttribute('aria-checked', o.dataset.v === sel); }); $('#foot')._h = null; bar('Confirm voice', async () => { const [kind, name] = sel.split('|'); await put('/settings/voice', { [kind]: name }); await put('/settings/backends', { tts_backend: kind }); toast('Channel voice saved', 'ok'); go(1); }, !sel, 'check'); };
    $$('[data-v]').forEach(o => { o.onclick = e => { if (!e.target.closest('button')) { sel = o.dataset.v; mark(); } }; o.onkeydown = e => { if (e.target === o && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); sel = o.dataset.v; mark(); } }; });
    $$('[data-mk]').forEach(b => b.onclick = () => busyBtn(b, async () => { b.textContent = 'Making…'; const [kind, name] = b.dataset.mk.split('|'); try { await api('/voices/sample', { kind, name }); } finally { b.textContent = 'Make sample'; } if (n === NAV) route(); })); mark();
  } else if (STEP === 1) {
    const r = await api('/radar'); if (n !== NAV) return; page(top('Radar channels', r.channels.length ? r.channels.length + ' on your list. Add more if you like.' : 'Pick 10 to 20 channels like yours.') + '<div id="fi"></div>'); let add;
    add = await finder($('#fi'), k => bar(k ? `Add ${k}` : 'Next', async () => { if (k) toast(await add() + ' added', 'ok'); go(1); }, false, k ? 'plus' : 'right'));
  } else {
    const render = async () => { const d = await api('/doctor'); if (n !== NAV) return; const c = d.result && d.result.count;
      page(top('Check this PC', 'Takes about a minute.') + (c ? `<div class="card row"><span class="ic ${c.bad ? 'bad' : 'ok'}" style="width:54px;height:54px">${ic(c.bad ? 'x' : 'check')}</span><div class="grow"><h2>${c.bad ? c.bad + ' to fix' : 'Everything works'}</h2><span class="sm mut">${c.ok} OK · checked ${ago(d.result.at)}</span></div></div>${c.bad ? `<a class="card row" href="#/doctor"><b class="grow">See how to fix it</b>${ic('right')}</a>` : ''}` : `<div class="card empty">${ic('doc')}<br>Not checked yet</div>`));
      if (c && !c.bad && !d.job) bar('Finish', done, false, 'check'); else bar(d.job ? 'Checking…' : 'Check everything', check, d.job ? 'spin' : false, 'doc'); };
    check = async () => { await api('/doctor', { quick: false }); await render(); };
    await render(); every(2000, render);
  }
}

/* ---------------------------------------------------------------- library */
const LIB = { src: 'mine', tab: 'sfx', q: '', fq: '' };
async function pageLibrary() {
  const T = { sfx: 'Sounds', music: 'Music', mascot: 'Mascot', ov: 'Effects' }, nice = s => uc(s.replace(/^(HOST_NORMAL_|HOST_|OV_)/, '').replace(/_/g, ' ').toLowerCase()), mine = LIB.src === 'mine', nav = NAV; let no = 0, wait = 0;
  const row = (x, name, sub, end) => `<div>${playBtn(x.url)}<span class="grow"><b>${esc(name)}</b><span class="sm mut one">${esc(sub)}</span><span class="track" style="display:block"><i></i></span></span>${end}</div>`;
  $('#main')._h = null;
  page(head('Library') + `<div class="seg"><button data-src="mine" class="${mine ? 'on' : ''}">My library</button><button data-src="free" class="${mine ? '' : 'on'}">Freesound</button></div>
    ${mine ? `<div class="chips">${Object.keys(T).map(k => `<button data-l="${k}">${T[k]}</button>`).join('')}</div>` : ''}<input id="lq" aria-label="Search" style="margin-bottom:12px"><div id="lb"></div>`);
  $$('[data-src]').forEach(b => b.onclick = () => { soundOff(); LIB.src = b.dataset.src; pageLibrary(); });
  const q = $('#lq'), lb = $('#lb'), late = m => m !== no || nav !== NAV || !lb.isConnected;
  if (mine) {
    const show = async () => {
      const m = ++no, au = LIB.tab === 'sfx' || LIB.tab === 'music'; $$('[data-l]').forEach(b => b.classList.toggle('on', b.dataset.l === LIB.tab)); q.hidden = !au; q.placeholder = LIB.tab === 'music' ? 'Search music' : 'Search sounds';
      const d = await api(`/library?kind=${LIB.tab}&q=${encodeURIComponent(au ? LIB.q : '')}`); if (late(m)) return; soundOff(); const l = d.items;
      lb.innerHTML = (!l.length ? `<div class="card empty">${ic('lib')}<br>Nothing here</div>` : au ? `<div class="card list">${l.map(x => row(x, nice(x.name), [x.from, x.kb + ' KB'].filter(Boolean).join(' · '), '')).join('')}</div>${d.total > l.length ? `<p class="sm mut">${fmt(d.total - l.length)} more. Search to find them.</p>` : ''}`
        : `<div class="gal chk">${l.map(x => `<button data-zoom="${x.url}"><img loading="lazy" src="${x.url}" alt=""><span>${esc(nice(x.name))}</span></button>`).join('')}</div>`);
      $$('[data-zoom]', lb).forEach(b => b.onclick = () => zoom(b.dataset.zoom));
    };
    const folders = async () => { const d = await api('/library');
      sheet(`<h2>My sound folders</h2><p class="sm mut">The files stay where they are. Nothing is copied or uploaded.</p><div class="card list">${d.folders.map(f => `<div><span class="grow sel sm">${esc(f)}</span><button class="btn small" data-rm="${esc(f)}">Remove</button></div>`).join('') || '<div><span class="mut">No folder yet</span></div>'}</div><label class="f"><span>Add a folder</span><input id="fdP" placeholder="D:\\My sounds" spellcheck="false"></label><div class="btns"><button class="btn" data-x>Close</button><button class="btn pri" id="fdOk">${ic('plus')}Add</button></div>`);
      const go = (b, path, on) => busyBtn(b, async () => { await put('/library/folder', { path, on }); toast(on ? 'Folder added' : 'Removed from the list', 'ok'); show(); await folders(); });
      $$('[data-rm]').forEach(b => b.onclick = () => go(b, b.dataset.rm, false)); $('#fdOk').onclick = e => go(e.currentTarget, $('#fdP').value, true); };
    $$('[data-l]').forEach(b => b.onclick = () => { LIB.tab = b.dataset.l; show().catch(err); });
    q.value = LIB.q; q.oninput = () => { LIB.q = q.value; clearTimeout(wait); wait = setTimeout(() => show().catch(err), 200); }; await show(); if (nav !== NAV) return;
    foot(`<button class="btn" id="lOpen">${ic('folder')}Open folder</button><button class="btn" id="lAdd">${ic('plus')}My folders</button>`); $('#lOpen').onclick = () => api('/open/library', {}).catch(err); $('#lAdd').onclick = () => folders().catch(err); return;
  }
  foot(); q.placeholder = 'Footsteps, door, scream…'; q.value = LIB.fq;
  const find = async () => {
    const m = ++no; LIB.fq = q.value.trim(); if (LIB.fq) lb.innerHTML = '<div class="card empty"><span class="spin"></span></div>';
    let d; try { d = await api('/freesound?q=' + encodeURIComponent(LIB.fq)); } catch (e) { if (!late(m)) lb.innerHTML = `<div class="card empty">${ic('warn')}<br>${esc(e.message)}</div>`; return; }
    if (late(m)) return; soundOff(); q.hidden = !d.on;
    lb.innerHTML = !d.on ? sayCard('/delta:setup', 'Freesound is off', 'It needs a free key. Claude helps you add it. Tell Claude:') : d.items.length ? `<div class="card list">${d.items.map(x => row(x, x.name, `${x.author} · ${x.seconds} s · CC0`, `<button class="btn small" data-sv="${x.id}" ${x.have ? 'disabled' : ''}>${x.have ? 'Saved' : 'Save'}</button>`)).join('')}</div>`
      : `<div class="card empty">${ic('find')}<br>${LIB.fq ? 'No free sound found. Try other words.' : 'Type a sound and press Enter.<br>Only CC0 sounds: free to use, no credit needed.'}</div>`;
    $$('[data-sv]', lb).forEach(b => b.onclick = async () => { b.disabled = true; b.textContent = 'Saving…'; try { await api('/freesound/save', { id: +b.dataset.sv }); b.textContent = 'Saved'; toast('Saved in your library', 'ok'); } catch (e) { b.disabled = false; b.textContent = 'Save'; err(e); } });
  };
  q.onkeydown = e => { if (e.key === 'Enter') find(); }; await find();
}

/* ---------------------------------------------------------------- doctor, skills and tools */
const DSEG = on => `<div class="seg"><button class="${on ? '' : 'on'}" onclick="location.hash='#/doctor'">Health</button><button class="${on ? 'on' : ''}" onclick="location.hash='#/tools'">Skills &amp; tools</button></div>`;
const SICON = { ok: 'check', warn: 'warn', bad: 'x', off: 'min' };
async function pageDoctor() {
  const render = async () => {
    const n = NAV, d = await api('/doctor'); if (n !== NAV) return; const r = d.result, open = $$('details[open]').map(x => x.dataset.g);
    const row = x => `<div><span class="ic ${x.state}">${ic(SICON[x.state])}</span><span class="grow"><b>${esc(x.name)}</b><span class="sm mut sel">${esc(x.detail)}</span></span></div>`;
    let h = head('Doctor', r ? 'Checked ' + ago(r.at) : '') + DSEG(0);
    if (!r) h += `<div class="card empty">${ic('doc')}<br>Not checked yet</div>`;
    else {
      const c = r.count, bad = r.rows.filter(x => x.state === 'bad' || x.state === 'warn');
      h += `<div class="card row"><span class="ic ${c.bad ? 'bad' : c.warn ? 'warn' : 'ok'}" style="width:54px;height:54px">${ic(c.bad ? 'x' : c.warn ? 'warn' : 'check')}</span><div class="grow"><h2>${c.bad ? c.bad + (c.bad === 1 ? ' problem' : ' problems') : c.warn ? c.warn + (c.warn === 1 ? ' warning' : ' warnings') : 'Everything works'}</h2><span class="sm mut">${c.ok} OK · ${c.off} optional${r.quick ? ' · quick check' : ''}</span></div></div>`;
      h += bad.map(x => `<div class="card"><div class="row"><span class="ic ${x.state}">${ic(SICON[x.state])}</span><div class="grow"><b>${esc(x.name)}</b><div class="sm mut sel">${esc(x.detail)}</div></div></div>${x.fix ? `<code style="margin:12px 0 10px">${esc(x.fix)}</code><button class="btn small" data-copy="${esc(x.fix)}">Copy the fix</button>` : ''}</div>`).join('');
      [...new Set(r.rows.map(x => x.group))].forEach(g => { const l = r.rows.filter(x => x.group === g); h += `<details class="card list" data-g="${esc(g)}" ${open.includes(g) ? 'open' : ''} style="padding:0"><summary style="display:flex;align-items:center;gap:13px;padding:14px 16px;cursor:pointer;list-style:none"><b class="grow">${esc(g)}</b><span class="badge ${l.some(x => x.state === 'bad') ? 'r' : l.some(x => x.state === 'warn') ? 'y' : 'g'}">${l.filter(x => x.state === 'ok').length} of ${l.length}</span></summary><div class="list" style="display:block;padding:0">${l.map(row).join('')}</div></details>`; });
    }
    if (page(h)) $$('[data-copy]').forEach(b => b.onclick = () => copy(b.dataset.copy, 'Copied. Paste it to Claude or in a terminal.'));
    if (foot(d.job ? `<button class="btn" disabled><span class="spin"></span>Checking… about a minute</button>` : `<button class="btn pri" id="dGo">${ic('doc')}Check everything</button>`) && $('#dGo')) $('#dGo').onclick = () => api('/doctor', { quick: false }).then(render).catch(err);
  };
  await render(); every(2500, async () => { await render(); });
}
async function pageTools() {
  const d = await api('/tools'), G = [['Skills', ['skill', 'own-skill']], ['Programs and tools', ['system', 'tool', 'npm', 'venv']], ['Models', ['model']], ['Python packages', ['python', 'extra-python']]];
  const lab = i => i.level === 'unused' ? '<span class="badge">Unused</span>' : i.state === 'ok' ? '<span class="badge g">Installed</span>' : i.state === 'warn' ? '<span class="badge y">Check</span>' : i.state === 'bad' ? '<span class="badge r">Missing</span>' : i.state === 'off' ? '<span class="badge">Optional</span>' : '<span class="badge">?</span>';
  page(head('Doctor', d.at ? 'Checked ' + ago(d.at) : 'Not checked yet') + DSEG(1) + G.map(g => { const l = d.items.filter(i => g[1].includes(i.kind)); return `<h3>${g[0]} (${l.length})</h3><div class="card list">${l.map(i => `<button data-n="${esc(i.name)}"><span class="grow"><b>${esc(i.name)}</b><span class="sm mut">${esc(uc(i.used_for).split(/[;:]/)[0])}</span></span>${lab(i)}</button>`).join('')}</div>`; }).join(''));
  $$('[data-n]').forEach(b => b.onclick = () => { const i = d.items.find(x => x.name === b.dataset.n), f = (t, v) => v ? `<div><span class="grow"><span class="sm mut">${t}</span><span class="sel">${esc(v)}</span></span></div>` : '';
    sheet(`<h2>${esc(i.name)}</h2><div class="card list">${f('Used for', i.used_for)}${f('Version', i.version)}${f('License', i.license)}${f('Download size', i.size_mb && i.size_mb + ' MB')}${f('Found', i.detail)}${f('Source', i.source)}</div><button class="btn" data-x>Close</button>`); });
}

/* ---------------------------------------------------------------- settings */
async function pageSettings() {
  const n = NAV, [s, w, A] = await Promise.all([api('/settings'), api('/settings/switches'), api('/app')]), V = w.values, I = w.installed, cv = s.channel_voice[s.tts_backend]; if (n !== NAV) return;
  const st = (t, on, a, b) => `${t}: ${on ? 'On' : 'Off'}${(on ? a : b) ? ` (${on ? a : b})` : ''}`;
  const sw = (key, on, off, t, a, b, sub, need) => `<button data-s="${key}" data-on='${JSON.stringify(on)}' data-off='${JSON.stringify(off)}' role="switch" aria-checked="${V[key] === on}"><span class="grow"><b>${st(t, V[key] === on, a, b)}</b><span class="sm mut">${need && !I[need] ? need + ' is not installed: see Doctor' : sub}</span></span><i class="sw ${V[key] === on ? 'on' : ''}"></i></button>`;
  const sl = (key, t, o) => `<div><b class="grow">${t}</b><select data-v="${key}" style="width:auto" aria-label="${t}">${o.map(x => `<option value='${JSON.stringify(x[0])}' ${V[key] === x[0] ? 'selected' : ''}>${x[1]}</option>`).join('')}</select></div>`;
  const ln = (h, i, t, sub) => `<a href="${h}"><span class="ic">${ic(i)}</span><span class="grow"><b>${t}</b><span class="sm mut one">${esc(sub)}</span></span>${ic('right')}</a>`;
  $('#main')._h = null;
  page(head('Settings') + `<div class="card list" id="rowTop" ${initWindow.done ? '' : 'hidden'}><div style="flex-wrap:wrap"><span class="ic">${ic('drop')}</span><span class="grow"><b id="lbT">Transparency: ${GLASS.t}%</b><span class="sm mut">${GLASS.mode === 'glass' ? 'Higher shows more of your desktop' : 'Blur is off in Windows: turn on “Transparency effects”'}</span></span><input type="range" id="sT" min="0" max="100" step="5" value="${GLASS.t}" aria-label="Transparency"></div>
      <button id="sTop"><span class="ic">${ic('pin')}</span><span class="grow"><b id="lbTop">Always on top: ${TOP ? 'On' : 'Off'}</b><span class="sm mut">Keeps this window over the others</span></span><i class="sw ${TOP ? 'on' : ''}" id="swTop"></i></button></div>
    <div class="card list"><button id="sNot" role="switch" aria-checked="${A.notify}"><span class="ic">${ic('bell')}</span><span class="grow"><b>Notifications: ${A.notify ? 'On' : 'Off'}</b><span class="sm mut">When a pick waits, or a job ends or fails</span></span><i class="sw ${A.notify ? 'on' : ''}"></i></button><button id="sTest"><span class="ic">${ic('play')}</span><b class="grow">Send a test notification</b></button></div>
    <div class="card list">${ln('#/settings/channel', 'tv', 'Channel profile', s.channel.name)}${ln('#/settings/voice', 'mic', 'Voice', (s.tts_backend === 'local' ? 'Local' : 'Gemini') + (cv ? ' · ' + cv : ' · voice not chosen yet'))}${ln('#/setup', 'wand', 'Setup guide', 'Voice, channels, check')}</div>
    ${sayCard('/delta:setup', 'Keys and tools', 'Claude sets them up with you. Tell Claude:')}
    ${s.tts_backend === 'gemini' ? `<h3>Free Gemini requests</h3>${quota(A.quota)}` : ''}
    <h3>Cutouts</h3><div class="card list">${sw('cutout.method', 'rembg', 'flood', 'Smart cutout', 'rembg', 'old method', 'Cuts figures out of their background', 'rembg')}${sw('cutout.specks', true, false, 'Clean white specks', '', '', 'Removes small leftovers')}${sw('cutout.model', 'birefnet-general', 'u2netp', 'Big model', 'BiRefNet', 'small model', I['birefnet-model'] ? 'Cleaner edges, slower' : 'Not downloaded (973 MB)')}</div>
    <h3>Music</h3><div class="card list">${sw('beat_snap.enabled', true, false, 'Cut on the beat', 'librosa', 'old timing', 'Cuts and sounds follow the music', 'librosa')}${sl('beat_snap.window_s', 'Largest move', [[0.05, '0.05 s'], [0.1, '0.10 s'], [0.15, '0.15 s'], [0.2, '0.20 s']])}</div>
    <h3>Competitor videos</h3><div class="card list">${sw('shots.method', 'scenedetect', 'ffmpeg', 'Smart cut counter', 'PySceneDetect', 'ffmpeg', 'Counts the cuts of a video', 'scenedetect')}${sl('shots.threshold', 'Sensitivity', [[6, 'Very high'], [10, 'High'], [18, 'Medium'], [27, 'Low']])}</div>`);
  const save = (key, value) => put('/settings/switches', { key, value }).then(() => { toast('Saved', 'ok'); return true; }).catch(e => { err(e); return false; });
  $('#sTop').onclick = setTop; let wait = 0;
  $('#sT').oninput = e => { const t = +e.target.value; setGlass(GLASS.mode, t); $('#lbT').textContent = `Transparency: ${t}%`; clearTimeout(wait); wait = setTimeout(() => WN().set_transparency(t).catch(err), 40); };
  $('#sNot').onclick = () => put('/app', { notify: !A.notify }).then(pageSettings).catch(err); $('#sTest').onclick = e => busyBtn(e.currentTarget, async () => { await api('/app/test-notification', {}); });
  $$('[data-s]').forEach(b => b.onclick = async () => { const on = JSON.parse(b.dataset.on); if (await save(b.dataset.s, V[b.dataset.s] === on ? JSON.parse(b.dataset.off) : on) && n === NAV) pageSettings(); });
  $$('[data-v]').forEach(x => x.onchange = async () => { const k = x.dataset.v; if (await save(k, JSON.parse(x.value))) V[k] = JSON.parse(x.value); else x.value = JSON.stringify(V[k]); });
}
const SB = ['#/settings', 'Settings'], saveBar = fn => { foot(`<button class="btn pri" id="save">${ic('check')}Save</button>`); $('#save').onclick = e => busyBtn(e.currentTarget, fn); };
async function setVoice() {
  const d = await api('/settings'); let t = d.tts_backend; const f = (k, l) => `<label class="f"><span>${l}</span><select id="v_${k}"><option value="">Not chosen yet</option>${[...new Set([...d.voice_candidates[k], d.channel_voice[k]].filter(Boolean))].map(v => `<option ${d.channel_voice[k] === v ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></label>`;
  page(head('Voice', '', SB) + `<div class="card list">${[['local', 'Local (Kokoro)', 'On this PC, free, no limit'], ['gemini', 'Gemini', d.gemini_key ? '10 free requests a day' : 'Needs a key: ask Claude, /delta:setup']].map(x => `<button data-t="${x[0]}" data-n="${x[1]}" role="radio"><span class="grow"><b></b><span class="sm mut">${x[2]}</span></span><i class="sw"></i></button>`).join('')}</div><h3>Channel voice</h3><div class="card">${f('gemini', 'Gemini voice')}${f('local', 'Local voice')}<p class="sm mut">You can also choose it by ear at the Voice pick of an episode.</p></div>`);
  const mark = () => $$('#main [data-t]').forEach(b => { $('.sw', b).classList.toggle('on', b.dataset.t === t); b.setAttribute('aria-checked', b.dataset.t === t); $('b', b).textContent = `${b.dataset.n}: ${b.dataset.t === t ? 'In use' : 'Not in use'}`; }); mark(); $$('#main [data-t]').forEach(b => b.onclick = () => { t = b.dataset.t; mark(); });
  saveBar(async () => { await put('/settings/backends', { tts_backend: t }); await put('/settings/voice', { gemini: $('#v_gemini').value, local: $('#v_local').value }); toast('Saved', 'ok'); });
}
async function setChannel() {
  const d = await api('/channel'), g = [...new Set(d.fields.map(f => f.group))];
  const inp = f => `<label class="f"><span>${esc(f.label)}</span>${f.kind === 'long' ? `<textarea rows="${String(f.value).length > 220 ? 8 : 4}" data-f="${f.key}">${esc(f.value)}</textarea>` : `<input data-f="${f.key}" ${f.kind === 'text' ? '' : 'type="number" step="any"'} value="${esc(f.value)}">`}</label>`;
  page(head('Channel profile', '', SB) + (d.channels.length > 1 ? `<label class="f"><span>Active channel</span><select id="cAct">${d.channels.map(c => `<option ${c === d.id ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></label>` : '') + g.map(x => `<h3>${esc(x)}</h3><div class="card" style="padding-bottom:2px">${d.fields.filter(f => f.group === x).map(inp).join('')}</div>`).join('') +
    `<h3>More</h3><div class="card list"><div><span class="grow"><b>Script skills</b><span class="sm mut">${esc(d.skills.join(', '))}</span></span></div><button id="cOpen"><span class="ic">${ic('folder')}</span><span class="grow"><b>Open channel folder</b><span class="sm mut">Prompts, rules and the full profile</span></span>${ic('right')}</button></div>`);
  if ($('#cAct')) $('#cAct').onchange = e => put('/channel/active', { id: e.target.value }).then(() => location.reload()).catch(err);
  $('#cOpen').onclick = () => api('/open/channel', {}).catch(err);
  saveBar(async () => { const b = {}; $$('[data-f]').forEach(i => { const f = d.fields.find(x => x.key === i.dataset.f); if (String(f.value) !== i.value) b[f.key] = i.value; }); if (!Object.keys(b).length) return toast('Nothing changed'); await put('/channel', b); d.fields.forEach(f => { if (f.key in b) f.value = b[f.key]; }); if (b.name) $('#chName').textContent = b.name; toast('Saved', 'ok'); });
}

boot();
