/* PCB Advisor UI - core: globals/state, api + render helpers, generic text helpers, the action registry and the
   document click/change delegates. Classic scripts (no modules): every ui/js file shares one global scope and they load
   in this order: kit, core, shell, chat, views/*, viewer, palette, boot (see the <script> tags at the end of ui/index.html).
   Top-level code in a file must not READ a let/const that a later file declares; functions may (they run later). */

const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/* THE way a list is said to the student (E2E 20/12 #5, the same rule as scripts/names_text.py names_list): the first n, then "and N more", never " ...". */
const namesList = (items, n = 4, sep = ', ') => {
  const l = (items || []).map(x => String(x ?? '').trim().replace(/\.+$/, '')).filter(Boolean), k = Math.max(1, n | 0);
  return l.length <= k ? l.join(sep) : l.slice(0, k).join(sep) + ` and ${l.length - k} more`;
};
const SUPS = ['LCSC','Mouser','DigiKey'];
const URLQ = new URLSearchParams(location.search);

/* ---------- state ---------- */
let S = null;                 // the whole project, from /api/state
let PROJECT = (URLQ.get('project') && URLQ.get('project') !== 'null') ? URLQ.get('project') : null;      // never the literal text "null" as a name
let SESSION = URLQ.get('session') || null;
let PROJECTS = [], SKILLS = null, CONFIG = null, ALTIUM_DATA = null, RULES_DATA = null;
let page = 'workspace', tab = 'bom', sel = null, hitSrc = null, sheetId = null;
let convsOpen = false, pending = false, libExport = null;
let impInfo = null, impFor = null, impSel = '', impReport = null, impBusy = false;   // import a BOM from Altium
let curPcbCheckStem = null, curSmtCheckStem = null, uploadDfmKind = 'pcb';
let triageMap = {}, triageLoading = {}, indexMap = {}, indexLoading = {};
let svgCache = {key: '', text: ''};
let pcbSvgCache = {key: '', text: ''};
let pcbLayers = {'top-copper': true, 'bottom-copper': true, inner: true, vias: true, 'silk-top': true, 'silk-bottom': true, outline: true, plan: true};
let schZoom = {scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0, didDrag: false, downX: 0, downY: 0};
let pcbZoom = {scale: 1, x: 0, y: 0, dragging: false, startX: 0, startY: 0, didDrag: false, downX: 0, downY: 0};

let lastChatKey = '', lastCenterKey = '', pendingRender = false;
let PROJECT_GONE = false;       // the server says this project does not exist: the page shows that and stops polling

const q = (extra = {}) => {
  const p = new URLSearchParams({...(PROJECT && PROJECT !== 'null' ? {project: PROJECT} : {}), ...(SESSION ? {session: SESSION} : {}), ...extra});
  return p.toString();
};
const PROP_ALREADY_DECIDED = /proposal already (approved|rejected|undone)/i;
const API_FAIL_TITLES = [
  [/\/rules/, 'The rule was not saved'], [/\/bom|\/proposal|\/propose/, 'The BOM was not changed'], [/\/stock|\/jlc|\/lcsc/, 'Stock was not checked'],
  [/\/chat/, 'The agent could not answer'], [/\/altium/, 'The Altium step did not run'], [/\/outputs?|\/gerber/, 'The outputs were not made'],
  [/\/sources?|\/datasheet/, 'The source was not added'], [/\/project/, 'The project step failed'], [/\/pins?/, 'The pin change was not saved'],
  [/\/library/, 'The library step did not run'], [/\/check|\/dfm|\/drc/, 'The check did not run'],
];
function apiFailTitle(path, status) {
  for (const [rx, t] of API_FAIL_TITLES) if (rx.test(String(path))) return t;
  return status >= 500 ? 'The app hit a problem' : 'That did not work';
}
/* U05: any action (POST) that runs longer than a moment shows "Still working… N s" in one fixed spot until it ends. The chat has its own working line. */
const workJobs = new Map();
let workTimer = null, workSeq = 0;
const workSay = secs => 'Still working… ' + (secs >= 60 ? Math.floor(secs / 60) + ' min ' + (secs % 60) + ' s' : secs + ' s') + ' (Altium actions can take minutes)';
function workTick() {
  let el = document.getElementById('work-clock');
  // an Altium step returns at once and is then polled: the job is "running" while the page's step is busy (previews.js pvBusy / pvStartedAt)
  const polled = typeof pvBusy !== 'undefined' && pvBusy && typeof pvStartedAt !== 'undefined' && pvStartedAt ? pvStartedAt : 0;
  if (!workJobs.size && !polled) { if (el) el.remove(); clearInterval(workTimer); workTimer = null; return; }
  const oldest = Math.min(...workJobs.values(), polled || Infinity);
  const secs = Math.floor((Date.now() - oldest) / 1000);
  if (secs < 3) return;
  if (!el) { el = document.createElement('div'); el.id = 'work-clock'; el.className = 'work-clock'; el.setAttribute('role', 'status'); document.body.appendChild(el); }
  el.textContent = workSay(secs);
}
function workStart(path, body) {
  if (body === undefined || /^\/api\/chat\b/.test(path)) return 0;
  const id = ++workSeq;
  workJobs.set(id, Date.now());
  if (!workTimer) workTimer = setInterval(workTick, 1000);
  return id;
}
function workEnd(id) { if (id) { workJobs.delete(id); workTick(); } }
async function api(path, body, opts = {}) {
  const job = workStart(path, body);
  try { return await apiInner(path, body, opts); } finally { workEnd(job); }
}
const ALTIUM_STEP_PATHS = /^\/api\/altium\/(draw-schematic|place|route|import-rules|run-outjob|drc|erc)\b/;       // these runs answer in their own result chip
async function apiInner(path, body, opts = {}) {
  const sep = path.includes('?') ? '&' : '?';
  const url = path + sep + q();
  const sid = {'X-Usage-Session': window.USAGE_SESSION || ''};      // which page load this request came from (the usage log)
  const r = body === undefined
    ? await fetch(url, {headers: sid})
    : await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json', ...sid}, body: JSON.stringify(body)});
  let data = null;
  try { data = await r.json(); } catch (e) { data = {error: 'bad response'}; }
  if (!r.ok && !opts.soft && PROP_ALREADY_DECIDED.test(String(data.error || ''))) {      // a second click on a decided card: nothing to do, not an error
    toast('Already ' + String(data.error).match(PROP_ALREADY_DECIDED)[1].toLowerCase(), null, {bad: false});
    try { setState(await api('/api/state')); render(true); } catch (e) { /* the toast already said it */ }
    throw new Error(data.error);
  }
  if (!r.ok && data.project_missing) { PROJECT_GONE = true; if (typeof bootFailed === 'function') bootFailed(new Error(data.error)); throw new Error(data.error); }       // a stale tab or a typo: say so once, do not ask again every 4 s
  if (!r.ok && /altium/i.test(String(data.error || '')) && typeof readyTried !== 'undefined') { readyTried = true; if (typeof readyShow === 'function') readyShow(); }       // an Altium action was tried: the not-linked banner may show
  if (!r.ok && !opts.soft && typeof altiumRefusalTouched === 'function') altiumRefusalTouched(data.error);       // a refusal of the reach kind: ask Altium now
  // C25: an Altium action that failed says so in the page's notice line (it lasts, its panel opens with the way on); a step's run has its own answer
  if (!r.ok && !opts.soft && body !== undefined && /^\/api\/altium\//.test(path) && !ALTIUM_STEP_PATHS.test(path) && typeof naFail === 'function' && naFail(data.error || ('Error ' + r.status))) throw new Error(data.error || r.status);
  if (!r.ok && !opts.soft) { toast(data.error || ('Error ' + r.status), data.internal && typeof go === 'function' ? {label: 'Open Settings', onClick: () => go('settings')} : null, {bad: true, title: apiFailTitle(path, r.status), fade: /\/altium/.test(String(path))}); throw new Error(data.error || r.status); }
  return data;
}
function setState(st) {
  S = st;
  if (st.session) SESSION = st.session;
}
async function refresh(force) {
  try {
    const st = await api('/api/state');
    setState(st);
    render(force);
  } catch (e) { /* the toast already said it */ }
}

/* ---------- derived values ---------- */
const lines = () => (S ? S.bom : []);
const lineByKey = k => lines().find(l => l.key === k);
const lineOfRef = r => lines().find(l => (l.refs || []).includes(r));
const qty = l => (l.dnp || l.nobuy) ? 0 : (l.refs || []).length;
function best(l) {
  if (!l.supply) return null;
  let b = null;
  for (const s of SUPS) {
    const v = l.supply[s]; if (!v || v.unit_price == null) continue;
    if ((v.stock || 0) >= Math.max(qty(l), 1) && (!b || v.unit_price < b.price)) b = {s, stock: v.stock, price: v.unit_price, at: v.checked_at};
  }
  return b;
}
function status(l) {
  if (l.nobuy || l.dnp) return 'na';
  if (l.supply == null) return 'pend';
  if (!best(l)) return 'bad';
  if (l.library === 'error') return 'bad';
  if (l.library === 'review' || l.library === 'missing') return 'warn';
  return 'ok';
}
/* ONE money rule for every page (BOM, fees, drawer, inspector, About): from $1 two decimals; below $1 up to three, never fewer than two
   ($0.10, $0.125); below a tenth of a cent four, so a 0.0004 part is not shown as $0.000. A fee is shown as the server computed it. */
function money(p) {
  if (p == null || p === '' || isNaN(+p)) return '—';
  const v = +p, a = Math.abs(v);
  const s = a >= 1 ? a.toFixed(2) : a >= 0.001 ? a.toFixed(3).replace(/(\.\d\d)0$/, '$1') : a.toFixed(4);
  return (v < 0 ? '-$' : '$') + s;
}
const num = n => (n ?? 0).toLocaleString('en-US');
/* ONE unit rule: lengths are shown in mm (the DFM, the warnings and the JLC page all speak mm); a value Altium hands over in mil
   ("248.0315mil") is converted, never shown raw. Input fields still take mil or mm. */
const mmOfMil = n => +(n * 0.0254).toFixed(3);
const lenText = s => String(s ?? '').replace(/(-?\d+(?:\.\d+)?)\s*mil\b/gi, (m, n) => `${mmOfMil(+n)} mm`);
/* the server's source tags "[P1, P3]" are page numbers of the JLC reference; said in words they are no riddle */
const srcTags = s => String(s ?? '').replace(/\s*\[(P\d+(?:\s*,\s*P\d+)*)\]/g, (m, l) => ` (JLC source ${l.replace(/P/g, '').replace(/\s*,\s*/g, ', ')})`);
/* ONE date rule for every page: "20 Nov 2026", with the time ("20 Nov 2026 14:05") when asked. The year is always there: a date
   without it ("28 Nov") cannot be told from last year's. An unreadable value is returned as it came. */
const WHEN_MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function whenText(iso, withTime) {
  if (!iso) return '';
  const d = new Date(String(iso).replace(' ', 'T'));
  if (isNaN(d)) return String(iso);
  const p = n => String(n).padStart(2, '0');
  return `${d.getDate()} ${WHEN_MONTHS[d.getMonth()]} ${d.getFullYear()}` + (withTime ? ` ${p(d.getHours())}:${p(d.getMinutes())}` : '');
}
// "C3, C4, C5, C8" -> "C3–C5, C8": only refs that really follow each other become a range
function refRuns(refs) {
  const split = r => { const m = /^(.*?)(\d+)$/.exec(r); return m ? [m[1], +m[2]] : [r, null]; };
  const sorted = [...refs].sort((a, b) => { const [pa, na] = split(a), [pb, nb] = split(b);
    return pa < pb ? -1 : pa > pb ? 1 : (na ?? -1) - (nb ?? -1); });
  const runs = [];
  for (const r of sorted) {
    const [p, n] = split(r), last = runs.at(-1);
    if (last && n != null && last.p === p && last.n + 1 === n) { last.n = n; last.refs.push(r); }
    else runs.push({p, n, refs: [r]});
  }
  return runs.map(x => x.refs.length > 2 ? x.refs[0] + '–' + x.refs.at(-1) : x.refs.join(', '));
}
function refsLabel(refs) {
  const runs = refRuns(refs);
  return runs.length > 3 ? `${runs.slice(0, 3).join(', ')} … (${refs.length})` : runs.join(', ');
}
const LIBTXT = {std: 'Altium default', ok: 'In library · verified', review: 'In library · to review', missing: 'Missing', error: 'Footprint error'};
const FIELD = {mpn: 'MPN', manufacturer: 'Manufacturer', package: 'Package', value: 'Value', description: 'Description',
  note: 'Note', datasheet: 'Datasheet', dnp: 'Not fitted', nobuy: 'Not bought', refs: 'Designators', role: 'Role',
  cpl_rotation: 'CPL rotation (added in pick and place)'};
const sheetsOfLine = l => {
  const out = [];
  for (const r of l.refs || []) for (const sh of S.sheets) {
    const p = sh.parts[r]; if (!p) continue;
    const sec = (sh.sections || []).find(x => x.id === p.section);
    out.push({ref: r, sheet: sh.id, section: p.section, title: sec ? sec.title : '', nets: p.nets});
  }
  return out;
};
const checkedAt = () => {
  let t = '';
  for (const l of lines()) for (const s of Object.values(l.supply || {})) if ((s.checked_at || '') > t) t = s.checked_at;
  return t ? t.replace('T', ' ').slice(0, 16) : null;
};
const srcByName = n => (S.sources || []).find(s => s.name === n);

/* ---------- text: citations, refs, lists ---------- */
// The server checks every quote of an agent reply after the reply is stored (scripts/background.py); the result
// rides on the record as `cites`: {state: 'checking'} or {state: 'done', items: {'file|locator': {status, reason}}}.
let fmtCites = null;               // the record fmt() is drawing, so a chip can show its check
function citeState(name, where) {
  const c = fmtCites, it = c && c.items && c.items[`${name}|${where || ''}`];
  if (!it) return c && c.state === 'checking' ? {cls: 'cite-checking', mark: '…', tip: 'Checking the quote in the file'} : null;
  // every status the checker (scripts/background.py check_one) can return has its own text; none says more than the server knows
  if (it.status === 'ok') return {cls: 'cite-ok', mark: '✓', tip: it.reason || 'Found in the file', page: !!it.page};
  if (it.status === 'file_only') return {cls: 'cite-file', mark: '◦', tip: 'File only, claim not verified: ' + (it.reason || ''), page: !!it.page,
    label: it.found_page ? `file only · quote is on p. ${it.found_page} of the file` : ''};
  if (it.status === 'unreadable') return {cls: 'cite-file', mark: '?', tip: 'The file could not be read, so the quote was not checked: ' + (it.reason || ''), page: !!it.page, label: 'file could not be read'};
  // 20/12: the agent cited a file this project does not hold: said in plain words (what it means for the claim), not as a tool status
  if (it.status === 'missing_file') return {cls: 'cite-bad', mark: '⚠', tip: `The agent cited ${name}, but this project has no such file (Sources page), so this claim could not be checked against it.`, page: !!it.page, label: 'not checked: no such file in this project'};
  if (it.status === 'not_found') return {cls: 'cite-bad', mark: '⚠', tip: 'Quote not found in file: ' + (it.reason || ''), page: !!it.page, label: 'quote not found'};
  return {cls: 'cite-file', mark: '◦', tip: 'Not checked: ' + (it.reason || it.status || ''), page: !!it.page, label: 'not checked'};   // a status this code does not know claims nothing
}
function chip(name, where) {
  const known = srcByName(name), cs = citeState(name, where);
  const title = cs ? cs.tip : (known ? '' : 'Not in Sources');
  const broken = cs ? cs.cls === 'cite-bad' && !known : !known;     // the server read the file: its verdict wins
  // W16: the server says whether the locator is a page reference (cs.page) and whether it read the page (status ok); this code runs no regex of its own.
  // Unchecked or still checking: nothing is claimed. A page the server did not confirm reads "file only, not read".
  const shown = !where ? '' : !cs ? 'not checked' : cs.cls === 'cite-checking' ? 'checking' : cs.label ? (cs.cls === 'cite-bad' && cs.page ? where + ' · ' + cs.label : cs.label) : (cs.page && cs.cls !== 'cite-ok') ? 'file only, not read' : where;
  return `<button class="src ${broken ? 'broken' : ''}${cs ? ' ' + cs.cls : ''}" data-src="${esc(name)}" ${where ? `data-where="${esc(where)}"` : ''} title="${esc(title)}"><b>${esc(name)}</b>${shown ? ' · ' + esc(shown) : ''}` +
    (cs ? `<span class="cite-m" aria-hidden="true">${cs.mark}</span><span class="sr"> (${esc(cs.tip)})</span>` : '') + '</button>';
}
// chip() escapes again, and the check is keyed by the raw text: a quoted locator ("...") must match it.
const unesc = s => s.replace(/&(amp|lt|gt|quot|#39);/g, (m, e) => ({amp: '&', lt: '<', gt: '>', quot: '"', '#39': "'"}[e]));
function inline(t) {
  // t is escaped text. Citations and refs become buttons; **bold** and `code` are the only markup.
  // a chip is a button (inline-block): punctuation after it moves before it, or a wrapped chip leaves "." alone on a line
  // the JLC source-tag rewrite is NOT applied here: "[P1, P2]" in free chat text is a connector's designators, not page numbers
  // (the structured JLC fields do it themselves, see views/rules.js)
  return String(t)
    .replace(/(\s*)\{\{src:([^|}]+)(?:\|([^}]*))?\}\}([.,;:!?]*)/g,
             (m, sp, n, w, p) => (p ? p + ' ' : sp) + chip(unesc(n.trim()), unesc((w || '').trim())))
    .replace(/\{\{ref:([^}]+)\}\}/g, (m, r) => `<button class="ref" data-ref="${r}">${r}</button>`)
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/`([^`]+)`/g, '<span class="m">$1</span>');
}
function fmt(text, cites) {
  fmtCites = cites || null;
  try { return fmtLines(text); } finally { fmtCites = null; }
}
function fmtLines(text) {
  const out = []; let list = null, rows = null;
  // a citation's own | ({{src:a.pdf|p. 3}}) is not a cell border
  const cells = l => l.trim().replace(/^\||\|$/g, '').split(/\|(?![^{}]*\}\})/).map(c => inline(c.trim()));
  const flushRows = () => {
    if (!rows) return;
    const [head, ...body] = rows; rows = null;
    out.push(`<div class="tbl-wrap"><table class="tbl dense"><thead><tr>${head.map(c => `<th>${c}</th>`).join('')}</tr></thead><tbody>` +
      body.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('') + '</tbody></table></div>');
  };
  const flush = () => { flushRows(); if (list) { out.push(`<${list.t}>${list.items.map(i => `<li>${i}</li>`).join('')}</${list.t}>`); list = null; } };
  for (const raw of String(text || '').split('\n')) {
    const line = esc(raw);
    if (/^\s*\|.*\|\s*$/.test(line)) {               // a pipe table row; the |---| separator row is dropped
      if (!rows) { flush(); rows = []; }
      if (!/^\s*\|[\s:|-]+\|\s*$/.test(line)) rows.push(cells(line));
      continue;
    }
    flushRows();
    const ul = /^\s*[-*] (.*)$/.exec(line), ol = /^\s*\d+[.)] (.*)$/.exec(line);
    if (ul || ol) {
      const t = ul ? 'ul' : 'ol';
      if (!list || list.t !== t) { flush(); list = {t, items: []}; }
      list.items.push(inline((ul || ol)[1]));
    } else if (!line.trim()) { flush(); }
    else if (list && /^\s{2,}/.test(raw)) { list.items[list.items.length - 1] += '<br>' + inline(line.trim()); }
    else { flush(); out.push(`<p>${inline(line)}</p>`); }
  }
  flush();
  return out.join('');
}

/* ---------- render ---------- */
// The main sheet (#view), the optional side sheet (#view-side) and the inspector (#detail) are drawn from S by shell.js.
function renderCenter(force) {
  const active = document.activeElement;
  if (!force && active && active.closest && active.closest('#view, #view-side, #detail') && /INPUT|TEXTAREA|SELECT/.test(active.tagName)) return;   // do not eat an edit in progress
  renderMain(force);
  renderSide(force);
  renderDetail();
}
function renderDetail() {
  // The inspector (views/inspector.js) decides whether it has something to show for the current view and selection.
  const d = $('#detail');
  if (!d) return;
  const html = typeof inspectorHTML === 'function' ? inspectorHTML() : '';
  d.hidden = !html;
  d.innerHTML = html;
}
/* A redraw between the mouse going down and coming up on a button replaces that button, and the browser then sends no click (the first
   click on "Next: BOM" right after "Confirm idea" was lost this way). A background redraw waits for the release; the one that
   follows an action (force) never waits. */
let uiPressed = false;
document.addEventListener('pointerdown', e => { uiPressed = !!(e.target.closest && e.target.closest('button, [data-act], tr[data-key]')); }, true);
const uiRelease = () => { if (!uiPressed) return; uiPressed = false; setTimeout(() => { if (S) render(); }, 0); };     // after the click of this press has run
document.addEventListener('pointerup', uiRelease, true);
document.addEventListener('pointercancel', uiRelease, true);
/* U04: a button whose action is still running stays disabled (aria-busy) with whatever label it has: every redraw puts the busy state
   back on the buttons of the running actions, and takes it off the ones whose action has ended. Only the clicked button is held, never the page. */
function uiSyncBusy() {
  document.querySelectorAll('button').forEach(b => {
    const on = BUSY.size > 0 && BUSY.has(busyKey(b));
    if (on) { if (b.getAttribute('aria-busy') !== 'true') b.setAttribute('aria-busy', 'true'); }
    else if (b.getAttribute('aria-busy') === 'true') b.removeAttribute('aria-busy');
  });
}
function render(force) {
  if (!S) return;
  if (uiPressed && !force) return;
  // Never rebuild what is under an open menu, the palette or a dialog. A forced render that had to wait runs afterwards.
  if (uiBusy()) { pendingRender = pendingRender || !!force; if (typeof dockRender === 'function') dockRender(force); return; }
  if (pendingRender) { force = true; pendingRender = false; }
  // The selection (sel) is not part of the centre key: select() marks rows and the drawing itself, so a poll after a
  // click must not rebuild the sheet (that reset the schematic and PCB zoom).
  document.title = S.title + ' · PCB Advisor';
  renderNav();
  if (typeof readyShow === 'function') readyShow();
  if (typeof altiumChangesShow === 'function') altiumChangesShow();
  renderChat(force);
  const key = JSON.stringify([S.bom, S.proposals, S.library, S.sources, S.sheets, S.idea, S.idea_draft, S.totals, S.memory, S.exports, S.checks, S.stages, S.draft, S.board_check, S.erc, S.pin_decisions, S.mcp_checks, page, tab, mainKey(), sideKey(), libExport, sheetId, impInfo, impSel, impReport, impBusy, libBusy, libNote, libProg, S.ops]);
  if (force || key !== lastCenterKey) { lastCenterKey = key; renderCenter(force); }
  if (typeof uiSyncBusy === 'function') uiSyncBusy();
}
// go('workspace', 'bom') or go('bom') shows a stage in the main sheet; go('sources') a page. See shell.js.
// select(key) marks a part and opens the inspector; it leaves bom, sch and pcb where they are.
function select(key, goSch) {
  if (typeof dockLeave === 'function') dockLeave();
  sel = key;
  if (goSch) {
    if (sideView() !== 'sch') go('workspace', 'sch');
    else { markSelected(); applyFocusSafe(); renderDetail(); }
    return;
  }
  if (!['bom', 'sch', 'pcb'].includes(mainView()) && sideView() !== 'bom') {
    go('workspace', 'bom');
    return;
  }
  markSelected();
  applyFocusSafe();
  renderDetail();
  setView('work');
}
function markSelected() {
  document.querySelectorAll('tr[data-key]').forEach(tr => tr.classList.toggle('sel', tr.dataset.key === sel));
}
function applyFocusSafe() { if (typeof applyFocus === 'function') applyFocus(); }
/* One toast at a time. A success toast is short and goes by itself. A failure toast stays until dismissed: a bold title that
   says what failed, one sentence on what to do next, and the original text behind "Details" (word for word, with the time).
   toast(msg, {label, onClick}, {bad: true, title, next}) */
/* A failure text is either TECHNICAL (it starts with an errno, an exception, an HTTP status line: nothing a student can act on) or PLAIN (the
   server already wrote a sentence). Only a technical text is replaced by the words below. A plain one is shown as written, with any technical
   fragment (an errno, a path, a script name) moved out of the visible sentence; the raw text is always whole behind Details. */
const FAIL_WORDS = [
  [/errno 111|connection refused|actively refused|econnrefused/i, 'The service did not answer.', 'Check that it is running and your connection is up, then try again.'],
  [/read timed out|connect(?:ion)? timed out|etimedout|errno 110|timeouterror/i, 'It took too long and was stopped.', 'Try again in a moment.'],
  [/getaddrinfo|name or service not known|nodename nor servname|errno -?[23]\b/i, 'The address could not be found.', 'Check your internet connection, then try again.'],
  [/^\s*(?:http (?:error )?|status (?:code )?)?(4\d\d|5\d\d)\b|\b(4\d\d|5\d\d) (?:client|server) error/i, 'The other side answered with an error.', 'Try again later, or use another source.'],
  [/engine (?:is )?(?:not available|not found|unavailable)/i, 'The agent engine is not available.', 'Restart the app. If it keeps happening, check the engine setup in Settings.'],
  [/winerror 32|errno 13\b|being used by another process|permissionerror/i, 'A file is in use by another program.', 'Close the program that holds it (Altium, Excel, a PDF viewer), then try again.'],
];
const FAIL_LEAD = /^\s*(?:\[(?:errno|winerror)|traceback|[\w.]*(?:error|exception)\b|\w*pool\(|<urlopen|network error|urlopen error|(?:http(?:s)? )?(?:error )?[45]\d\d\b)/i;
const FAIL_FRAGMENTS = [
  [/\s*\[(?:errno|winerror)[^\]]*\]/gi, ''], [/\s*\([^()]*(?:errno|winerror|0x[0-9a-f]{4,}|error|exception)[^()]*\)/gi, ''],
  [/[A-Za-z]:\\[^\s'"),;]+/g, 'the file'], [/(?:^|(?<=\s))\/(?:tmp|home|users|var|opt)\/[^\s'"),;]+/gi, 'the file'], [/\b[\w-]+\.(?:py|pas|js)\b/g, 'a script'],
];
function failureView(msg, o) {
  o = o || {};
  const raw = String(msg == null ? '' : msg).trim();
  let title = o.title, plain = null, next = o.next || null;
  if (o.plain) plain = o.plain;
  else if (FAIL_LEAD.test(raw)) {                       // technical: say it in words
    const hit = FAIL_WORDS.find(w => w[0].test(raw));
    if (hit) { plain = hit[1]; next = next || hit[2]; } else plain = 'Something went wrong on the way.';
  } else {                                              // the server's own sentence stays the visible one
    let clean = raw;
    for (const [rx, to] of FAIL_FRAGMENTS) clean = clean.replace(rx, to);
    clean = clean.replace(/\s{2,}/g, ' ').trim();
    const m = clean.match(/^(.{1,70}?)(?:[.:!?](?:\s+|$)|$)/);
    const head = m ? m[1].trim() : clean.slice(0, 70);
    const rest = m ? clean.slice(m[0].length).trim() : '';
    if (!title) { title = head || 'That did not work'; plain = rest || null; }
    else plain = clean;
  }
  if (!title) title = (plain || 'That did not work').replace(/[.]+$/, '');
  const sentence = [plain, next].filter(Boolean).join(' ');
  return {title: title.slice(0, 70), sentence, raw};
}
let TOAST_FADE_MS = 12000;       // a refused Altium step is also in the page's notice area: its toast goes by itself and never stays over the drawing
function toast(msg, action, opts) {
  const t = $('#toast');
  if (!t) return;
  // E2E 20/12 #7: ONE tone mapping. opts.tone ('ok' | 'warn' | 'bad') wins; red ('bad') is for an action that failed, never for one that
  // succeeded with open items ('warn': amber, calm, stays longer). Without a tone, opts.bad, else the words, decide as before.
  const tone = opts && ['ok', 'warn', 'bad'].includes(opts.tone) ? opts.tone : null;
  const bad = tone ? tone === 'bad' : opts && opts.bad != null ? !!opts.bad : /^(error|failed|couldn.t|could not|can.t|cannot)\b/i.test(String(msg));
  const warn = tone === 'warn';
  if (window.usageShown) window.usageShown(msg, bad ? 'error' : 'ok', true);
  if (!bad && !action && !t.hidden && t.classList.contains('bad')) return;      // a failure stays until dismissed: a short success does not cover it
  if (!bad && !warn && !action && typeof naResult === 'function' && naResult(msg, opts)) return;      // R-#3: a result stays in the page's one notice area
  t.className = 'toast' + (bad ? ' bad' : warn ? ' warn' : '');
  if (t.dataset) { if (opts && opts.turn) t.dataset.turn = '1'; else delete t.dataset.turn; }       // a notice of the running turn: naTurnEnded hides it
  t.setAttribute('role', bad ? 'alert' : 'status');
  t.textContent = '';
  clearTimeout(toast.h);
  const addAction = host => {
    if (!(action && action.label && action.onClick)) return;
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = action.label;
    b.onclick = e => { e.stopPropagation(); t.hidden = true; action.onClick(); };
    host.appendChild(b);
  };
  if (!bad) {
    const span = document.createElement('span');
    span.textContent = msg;
    t.appendChild(span);
    addAction(t);
    t.hidden = false;
    toast.h = setTimeout(() => { t.hidden = true; }, warn ? 12000 : action ? 6000 : 3600);
    return;
  }
  const v = failureView(msg, opts);
  const box = document.createElement('div');
  box.className = 'toast-body';
  const head = document.createElement('div');
  head.className = 'toast-head';
  const h = document.createElement('strong');
  h.className = 'toast-title';
  h.setAttribute('dir', 'auto');
  h.textContent = v.title;
  const x = document.createElement('button');
  x.type = 'button';
  x.className = 'toast-x';
  x.setAttribute('aria-label', 'Dismiss');
  x.textContent = '×';
  x.onclick = e => { e.stopPropagation(); t.hidden = true; };
  head.append(h, x);
  box.appendChild(head);
  if (v.sentence) {
    const p = document.createElement('div');
    p.className = 'toast-next';
    p.setAttribute('dir', 'auto');
    p.textContent = v.sentence;
    box.appendChild(p);
  }
  const foot = document.createElement('div');
  foot.className = 'toast-foot';
  addAction(foot);
  const d = document.createElement('details');
  d.className = 'toast-details';
  const sm = document.createElement('summary');
  sm.textContent = 'Details';
  const pre = document.createElement('pre');
  pre.className = 'toast-raw';
  pre.setAttribute('dir', 'auto');
  pre.textContent = v.raw + '\n(' + new Date().toLocaleTimeString() + ')';
  const cp = document.createElement('button');
  cp.type = 'button';
  cp.textContent = 'Copy';
  cp.onclick = async e => { e.stopPropagation(); try { await navigator.clipboard.writeText(v.raw); cp.textContent = 'Copied'; } catch (err) { /* no clipboard */ } };
  d.append(sm, pre, cp);
  foot.appendChild(d);
  box.appendChild(foot);
  t.appendChild(box);
  t.hidden = false;
  if (opts && opts.fade) toast.h = setTimeout(() => { t.hidden = true; }, TOAST_FADE_MS);
}
/* A small dialog with one question and two buttons, instead of confirm(). Resolves to true (the confirm button) or false.
   askConfirm({title, text, confirm}) */
function askConfirm(o) {
  o = o || {};
  return new Promise(resolve => {
    const dlg = document.createElement('dialog');
    dlg.className = 'dlg';
    dlg.setAttribute('aria-labelledby', 'dlg-title');
    dlg.innerHTML = `<form method="dialog"><h2 id="dlg-title">${esc(o.title || '')}</h2><p>${esc(o.text || '')}</p>
      <div class="acts"><button type="button" class="btn" data-cancel>Cancel</button>${o.alt ? `<button type="submit" class="btn" value="alt">${esc(o.alt)}</button>` : ''}<button type="submit" class="btn pri" value="ok">${esc(o.confirm || 'OK')}</button></div></form>`;
    dlg.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
    dlg.addEventListener('close', () => { const v = dlg.returnValue; dlg.remove(); resolve(v === 'ok' ? true : v === 'alt' ? 'alt' : false); });       // o.alt (a second choice) answers 'alt', only when asked for
    document.body.appendChild(dlg);
    dlg.showModal();
  });
}
/* A small dialog that asks for one line of text, instead of prompt(). Resolves to the trimmed text, or null when cancelled.
   askText({title, label, value, placeholder, hint, confirm}) */
function askText(o) {
  o = o || {};
  return new Promise(resolve => {
    const dlg = document.createElement('dialog');
    dlg.className = 'dlg';
    dlg.setAttribute('aria-labelledby', 'dlg-title');
    dlg.innerHTML = `<form method="dialog"><h2 id="dlg-title">${esc(o.title || '')}</h2>
      <label class="field"><span>${esc(o.label || '')}</span><input class="in" name="v" value="${esc(o.value || '')}" placeholder="${esc(o.placeholder || '')}" autocomplete="off" required>${o.hint ? `<small class="in-hint">${esc(o.hint)}</small>` : ''}${o.validate || o.submit ? '<small class="in-err" role="alert" style="color:var(--bad,#b3261e)"></small>' : ''}</label>
      ${o.layers ? `<fieldset class="field layers-pick"><legend>Copper layers</legend><label><input type="radio" name="layers" value="2" checked> 2 layers</label> <label><input type="radio" name="layers" value="4"> 4 layers</label><small>Board size is set in mm on the Idea page.</small></fieldset>` : ''}
      <div class="acts"><button type="button" class="btn" data-cancel>Cancel</button><button type="submit" class="btn pri" value="ok">${esc(o.confirm || 'OK')}</button></div></form>`;
    // Cancel is not a submit button: Enter in the field submits the form through its first submit button, which must be the OK one
    dlg.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
    const inp = dlg.querySelector('input'), okBtn = dlg.querySelector('button[value=ok]'), err = dlg.querySelector('.in-err');
    const showProblem = (msg, quiet) => {      // the reason sits under the field; Create is disabled (with the reason as its title) while the name is invalid
      if (err) err.textContent = quiet ? '' : (msg || '');
      const hint = dlg.querySelector('.in-hint');
      if (hint) hint.hidden = !!(err && err.textContent);      // the error is the rule said for this name: never both lines
      okBtn.disabled = !!msg; okBtn.title = msg || '';
    };
    if (o.validate) {
      const check = () => showProblem(o.validate(inp.value), !inp.value.trim());      // an empty box is not scolded: Create is simply off
      inp.addEventListener('input', check);
      check();
    }
    let busy = false;
    dlg.addEventListener('cancel', e => { if (busy) e.preventDefault(); });      // Escape while the project is being made must not drop it unseen
    if (o.submit) {
      dlg.querySelector('form').addEventListener('submit', async e => {
        if (dlg.dataset.done) return;
        e.preventDefault();
        if (busy) return;
        busy = true; okBtn.disabled = true;
        const ls = dlg.querySelector('input[name=layers]:checked');
        const msg = await o.submit(inp.value.trim(), ls ? Number(ls.value) : null);
        busy = false;
        if (msg) { showProblem(msg); okBtn.disabled = false; okBtn.title = ''; return; }      // stays open, the name is kept
        dlg.dataset.done = '1';
        dlg.close('ok');
      });
    }
    dlg.addEventListener('close', () => {
      const v = dlg.querySelector('input').value.trim();
      const ok = dlg.returnValue === 'ok' && v;
      const ls = dlg.querySelector('input[name=layers]:checked');       // U07: the visibly chosen option is the one that is sent
      askText.layers = ls ? Number(ls.value) : null;
      dlg.remove();
      resolve(ok ? v : null);
    });
    document.body.appendChild(dlg);
    dlg.showModal();
    dlg.querySelector('input').select();
  });
}

/* One click picks the answer: askPick({title, text, choices: [..], other}) resolves to the choice exactly as worded, or the line typed in the
   optional "Other" box (never required), or null when cancelled. */
function askPick(o) {
  o = o || {};
  return new Promise(resolve => {
    const dlg = document.createElement('dialog');
    dlg.className = 'dlg';
    dlg.setAttribute('aria-labelledby', 'dlg-title');
    dlg.innerHTML = `<form method="dialog"><h2 id="dlg-title">${esc(o.title || '')}</h2>${o.text ? `<p>${esc(o.text)}</p>` : ''}
      <div class="pick-list">${(o.choices || []).map((c, i) => `<button type="submit" class="btn" name="pick" value="${i}">${esc(c)}</button>`).join('')}</div>
      ${o.other === false ? '' : `<label class="field"><span>Other (optional)</span><input class="in" name="other" placeholder="Type your own and press Enter" autocomplete="off"></label>`}
      <div class="acts"><button type="button" class="btn" data-cancel>Cancel</button></div></form>`;
    let picked = null;
    dlg.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
    dlg.addEventListener('click', e => { const b = e.target.closest && e.target.closest('button[name=pick]'); if (b) picked = (o.choices || [])[Number(b.value)]; });
    const other = dlg.querySelector('input[name=other]');
    if (other) other.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); const v = other.value.trim(); if (v) { picked = v; dlg.close('ok'); } } });
    dlg.addEventListener('close', () => { dlg.remove(); resolve(dlg.returnValue === 'cancel' ? null : picked); });
    document.body.appendChild(dlg);
    dlg.showModal();
    dlg.querySelector('button[name=pick]')?.focus();
  });
}

/* A two-way question: resolves true (yes), false (no) or null (cancelled). askChoice({title, text, list, yes, no})
   list = lines shown under the text (plain text each); no: false leaves out the No button (Cancel stays). */
function askChoice(o) {
  return new Promise(resolve => {
    const dlg = document.createElement('dialog');
    dlg.className = 'dlg';
    dlg.setAttribute('aria-labelledby', 'dlg-title');
    dlg.innerHTML = `<form method="dialog"><h2 id="dlg-title">${esc(o.title || '')}</h2><p>${esc(o.text || '')}</p>${o.list && o.list.length ? `<ul class="dlg-list">${o.list.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
      <div class="acts"><button type="button" class="btn" data-cancel>Cancel</button>${o.no === false ? '' : `<button type="submit" class="btn" value="no">${esc(o.no || 'No')}</button>`}<button type="submit" class="btn pri" value="yes">${esc(o.yes || 'Yes')}</button></div></form>`;
    dlg.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
    dlg.addEventListener('close', () => { const v = dlg.returnValue; dlg.remove(); resolve(v === 'yes' ? true : v === 'no' ? false : null); });
    document.body.appendChild(dlg);
    dlg.showModal();
    dlg.querySelector('.btn.pri').focus();
  });
}

/* ---------- events ---------- */
// One click / change delegate for the whole page. An area owns its handlers: it registers them in its own file with
//   onAct('name', async (el, d, e) => { ... })      el = the matched button/row/svg group, d = el.dataset, e = the event
//   onChange(t => bool, async e => { ... })         first registered test that accepts e.target wins
// The generic data-* routes below (decide, accept, verify, thread, proj, tab, page, view, src, altiumPath, ref, show,
// chat, sheet) run first and win over a data-act on the same element, exactly as the old if-chain did.
const ACTIONS = Object.create(null);
function onAct(name, fn) { ACTIONS[name] = fn; }
const CHANGE_HANDLERS = [];
function onChange(test, fn) { CHANGE_HANDLERS.push({test, fn}); }
const BUSY = new Set();     // keys of the button actions that are running now
function busyKey(el) {
  const d = Object.keys(el.dataset).sort().map(k => k + '=' + el.dataset[k]).join('&');
  const box = el.closest('[data-pids]');          // the proposals a list-level button acts on are not in its own data-*
  return (d || 'text:' + el.textContent.trim()) + (box ? '|' + box.dataset.pids : '');
}
/* Every download (a Download link of a row, or a script's temporary link from bomDownload / fileDownload) says what happened to the file.
   The browser does the download itself; beside it the server is asked once (a GET whose body is never read), so the notice is only
   "Downloaded <file>" when the file is there, and a plain failure naming the file when it is not (Chrome's own "Failed - no file" is easy to miss). */
document.addEventListener('click', e => {
  const a = e.target.closest && e.target.closest('a[download]');
  const href = a && a.getAttribute('href');
  const name = a && (a.getAttribute('download') || decodeURIComponent(String(href || '').split('?')[0].split('/').pop()));
  if (!name) return;
  const ctl = new AbortController();
  fetch(href, {signal: ctl.signal}).then(async res => {
    if (res.ok) { ctl.abort(); toast('Downloaded ' + name); return; }
    let why = '';
    try { why = (await res.json()).error || ''; } catch (err) { /* not JSON */ }
    toast("Couldn't download " + name + (why ? ': ' + why : ' (the server answered ' + res.status + ')'), null, {bad: true});
  }).catch(() => toast("Couldn't download " + name + ': the app did not answer', null, {bad: true}));
});
document.addEventListener('click', async e => {
  // C8: a BOM row opens the part panel only from its reference button (data-act="bom-show-row") or Enter / Space on the focused row (bom.js);
  // a click elsewhere on the row selects text or hits its own buttons, never the panel
  const el = e.target.closest('button, g.part, g[data-tab], g[data-act], a');
  if (!el) return;
  if (el.tagName === 'A') return;
  // A menu item runs its action first. The menu closes on its own timer after this handler, but the render that the
  // action triggers must not be held back by a menu that is about to close, so close it now.
  if (el.closest('.menu') && typeof kitMenuClose === 'function') kitMenuClose();
  if (el.matches('g.part')) { const l = lineOfRef(el.dataset.ref); if (l) select(l.key); return; }
  const d = el.dataset;
  // Busy guard, for every button: while its action is still running, a second click on the same action does nothing
  // (a double click must not approve twice, three quick clicks must not accept three rows). The guard is keyed by the
  // action itself (data-act + its arguments and ids), not by the button element: a background render replaces the
  // button, and the new one is still the same action.
  const guard = el.tagName === 'BUTTON';
  const busyId = guard ? busyKey(el) : '';
  if (guard) {
    if (BUSY.has(busyId)) return;
    BUSY.add(busyId);
    el.setAttribute('aria-busy', 'true');
  }
  try {
    // A registered data-act wins over the generic data-* routes below, so a button may carry data-ref / data-src as
    // arguments for its action (btn() in kit.js turns plain keys into data-* attributes).
    const fn = d.act && ACTIONS[d.act];
    if (d.act && typeof ALTIUM_ACTS !== 'undefined' && ALTIUM_ACTS.includes(d.act) && typeof altiumActionTouched === 'function') altiumActionTouched();       // gate by itself when Altium starts from closed
    if (fn) { await fn(el, d, e); return; }
    if (d.decide) { setState(await api('/api/proposal', {id: d.pid, decision: d.decide})); render(true); if (d.decide === 'approved' && typeof bomAutoCheckAfterApproval === 'function') bomAutoCheckAfterApproval(); return; }      // the proposal card shows the decision; no toast
    if (d.accept) { setState(await api('/api/library/accept', {line: d.accept})); render(true); toast('Accepted'); return; }
    if (d.verify) { toast('Verifying…'); const r = await api('/api/skill', {name: 'verify', args: [d.verify]}); setState(r.state); render(true); toast(verifyToast(r.result)); return; }
    if (d.thread !== undefined && el.dataset.thread !== undefined) { if (d.thread) switchSession(d.thread); return; }
    if (d.proj) { ALTIUM_DATA = null; const u = new URL(location.href); u.searchParams.set('project', d.proj); u.searchParams.delete('session'); location.href = u; return; }
    if (d.tab) { go('workspace', d.tab); return; }
    if (d.page) { go(d.page); return; }
    if (d.view) { setView(d.view); return; }
    if (d.src) { openFileAsTab({name: d.src, path: d.src, where: d.where}); return; }
    if (d.altiumPath) { openFileAsTab({name: docBase(d.altiumPath), path: d.altiumPath}); return; }
    if (d.ref) { const l = lineOfRef(d.ref); if (l) select(l.key); return; }
    if (d.show) { select(d.show, true); return; }
    if (d.chat) { openPart(d.chat); return; }
    if (d.sheet) { sheetId = d.sheet; svgCache = {key: '', text: ''}; render(true); return; }
  } catch (err) { /* api() already toasted */ }
  finally { if (guard) { BUSY.delete(busyId); el.removeAttribute('aria-busy'); uiSyncBusy(); } }
  if (el.classList.contains('sug')) { send(el.textContent); return; }
});
document.addEventListener('change', async e => {
  for (const h of CHANGE_HANDLERS) {
    if (h.test(e.target)) { await h.fn(e); return; }
  }
});
