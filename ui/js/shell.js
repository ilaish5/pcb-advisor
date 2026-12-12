/* PCB Advisor UI - shell: the app frame.
   Layout: navigation (left) | main sheet, plus an optional side sheet | chat column (right).
   What lives here: the stage trace and its status dots, what each sheet shows (mainItem / sideItem), go() and openSide(),
   the chat column (show, hide, resize, drawer and one-column modes) and the nav foot.
   Globals other files use: go, select (core.js), mainView, sideView, setView, showChat, hideChat, toggleChat, stageStatus,
   openSide, closeSide, toggleSide, openFileAsTab, renderStage, renderPage, resetLayout. */

if (typeof KIT_ICONS === 'object' && !KIT_ICONS.swap) KIT_ICONS.swap = '<path d="M3 8h17M16 4l4 4-4 4M21 16H4M8 12l-4 4 4 4"/>';

/* ---------- browser storage: UI preferences only (layout, what the side sheet shows). Every access can throw. ---------- */
function lsGet(key) {
  try {
    return localStorage.getItem(key);
  } catch (e) {
    return null;
  }
}
function lsSet(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch (e) {
    /* storage blocked: the choice lasts for this page only */
  }
}
function lsDel(key) {
  try {
    localStorage.removeItem(key);
  } catch (e) {
    /* storage blocked */
  }
}
function lsJson(key) {
  try {
    const raw = lsGet(key);
    return raw ? JSON.parse(raw) : null;
  } catch (e) {
    return null;
  }
}

/* ---------- what a sheet can show ---------- */
const STAGES = [['idea', 'Idea'], ['bom', 'BOM'], ['sch', 'Schematic'], ['pcb', 'Layout'], ['rules', 'Rules'], ['outputs', 'Outputs'], ['checks', 'DFM']];
const STAGE_TITLES = Object.fromEntries(STAGES);
const PAGE_TITLES = {sources: 'Sources', skills: 'Skills', settings: 'Settings'};
/* Pages that were merged into a stage: an old link (?page=library, a saved sheet 'page:library', go('library'), data-nav="library")
   lands on the stage that holds them now, never on a dead page. The Library is the Models and Status columns of the BOM. */
const PAGE_MOVED = {library: 'bom'};

const stageItem = id => ({id: 'stage:' + id, kind: 'stage', stage: id, title: STAGE_TITLES[id] || id});
const pageItem = id => ({id: 'page:' + id, kind: 'page', page: id, title: PAGE_TITLES[id] || id});
function fileItem(info) {
  const id = info.id || ('file:' + (info.path || info.name || info.slice || 'file'));
  let fileType = info.fileType || 'file';
  const name = info.name || id.replace(/^(file|src|altium|slice|export):/, '');
  const ext = (name.includes('.') ? '.' + name.split('.').pop() : '').toLowerCase();
  if (!info.fileType || info.fileType === 'file') {
    if (ext === '.pdf') fileType = 'pdf';
    else if (ext === '.schdoc') fileType = 'sch';
    else if (ext === '.pcbdoc') fileType = 'pcb';
    else if (ext === '.prjpcb') fileType = 'prj';
    else if (ext === '.rul') fileType = 'rul';
    else if (['.png', '.jpg', '.jpeg', '.gif', '.webp'].includes(ext)) fileType = 'img';
    else if (ext === '.csv') fileType = 'csv';
    else if (['.txt', '.text', '.md', '.markdown', '.json'].includes(ext)) fileType = 'txt';
    else if (info.stem) fileType = 'dfm';
    else fileType = 'txt';
  }
  return {id, kind: 'file', fileType, name, title: name, path: info.path || name, where: info.where || '', stem: info.stem || '', slice: info.slice || ''};
}
const itemKey = it => (it ? it.id : '');
const viewOf = it => (!it ? '' : it.kind === 'stage' ? it.stage : it.kind === 'page' ? it.page : 'file');
function itemTitle(it) { return it.kind === 'file' ? it.name : it.title; }
/* 'stage:bom' | 'page:sources' | 'file' (the last document opened) -> item, or null */
function itemFromRef(ref) {
  if (ref === 'file') return sideMemo.file;
  const m = /^(stage|page):(\w+)$/.exec(String(ref || ''));
  if (!m) return null;
  if (m[1] === 'stage') return STAGE_TITLES[m[2]] ? stageItem(m[2]) : null;
  if (PAGE_MOVED[m[2]]) return stageItem(PAGE_MOVED[m[2]]);
  return PAGE_TITLES[m[2]] ? pageItem(m[2]) : null;
}

let mainItem = stageItem('bom');          // the main sheet
let sideItem = null;                      // the side sheet, or null when it is closed
const sideMemo = {item: null, file: null};  // what the side sheet showed last, and the last document opened
const mainKey = () => itemKey(mainItem);
const sideKey = () => itemKey(sideItem);
function mainView() { return viewOf(mainItem); }
function sideView() { return viewOf(sideItem); }
// page and tab (core.js) stay accurate: page is 'workspace' for a stage, else the page id or 'file'; tab is the last stage shown
function syncPageTab() {
  if (mainItem.kind === 'stage') { page = 'workspace'; tab = mainItem.stage; }
  else if (mainItem.kind === 'page') page = mainItem.page;
  else page = 'file';
}

/* ---------- stage status: the dot on each stage in the nav ----------
   One small mapper over S.stages, which the server derives (scripts/stages.py). Nothing is computed here from partial data:
   a stage the server did not send, or sent as not started, is neutral. clean = green, blocked = red, otherwise the stage's severity. */
const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + 's')}`;
function stageStatus(id) {
  const none = {tone: '', title: '', hint: ''};
  const st = S && Array.isArray(S.stages) ? S.stages.find(x => x && x.id === id) : null;
  if (!st) return none;
  const tone = st.state === 'clean' || st.state === 'done' ? 'ok' : st.state === 'blocked' ? 'bad' : st.state === 'not_started' ? '' : (st.severity === 'bad' || st.severity === 'warn' ? st.severity : '');
  return {tone, title: st.reason || '', hint: tone && tone !== 'ok' && st.open > 0 ? String(st.open) : ''};
}
// The stage record of the server, and a page's Next button from stage.next ({label, act: 'go:<stage>'}); the primary stage's button is the filled one.
const stageOf = id => (S && Array.isArray(S.stages) ? S.stages.find(x => x && x.id === id) : null) || null;
// UX 14 (C22, C45): the BOM's Next waits for parts, then for the library; every other stage keeps the server's next step
function bomLibraryOpen() {
  return (S && Array.isArray(S.bom) ? S.bom : []).some(l => l && !l.dnp && !l.nobuy && l.library === 'missing');
}
/* ONE rule for every stage's Next: a run lives on the server and survives a page change, so Next stays enabled and its title says moving on is safe. */
function runBusyWhy() {
  if (typeof pvBusy !== 'undefined' && pvBusy && typeof PV_STEPS !== 'undefined' && PV_STEPS[pvBusy]) return `Altium keeps working on "${PV_STEPS[pvBusy].label}"; you can move on.`;
  return typeof libBusyNow === 'function' && libBusyNow() ? 'Altium keeps working on the library build; you can move on.' : '';
}
function nextStepBtn(id) {
  const n = nextStepOf(id);
  if (!n) return '';
  const wait = runBusyWhy();
  if (wait && !n.act && !n.blocked) return btn(n.label, {kind: n.primary ? 'pri' : 'line', act: 'stage-next', stage: id, to: n.to, title: wait});
  if (n.act) return btn(n.label, {kind: 'line', act: n.act, title: 'The parts have no symbols or footprints yet. Build the library, then draw the schematic.'});
  if (n.blocked) return btn(n.label, {kind: 'line', act: 'stage-next', stage: id, to: n.to, disabled: true, title: n.why || ''});
  return btn(n.label, {kind: n.primary ? 'pri' : 'line', act: 'stage-next', stage: id, to: n.to});
}
/* THE next step: the chat chip, the page's line, the button and the agent's context all read this one answer: {to: stage id, label}.
   BOM first waits for parts, then for the library; then the server's step when it leads to another page; else the stage after this one. */
function nextStepOf(id) {
  const r = nextStepRaw(id), top = nowList()[0];
  // the header says what to do now: when that is the page this step leads to, the button says the same (no "Next: BOM" beside "Now: Propose the parts")
  if (r && !r.blocked && !r.act && top && !top.blocks && top.page === r.to && top.page !== id) return {...r, label: top.what};
  return r;
}
function nextStepRaw(id) {
  const st = stageOf(id), n = st && st.next;
  if (id === 'bom' && S && S.totals && S.totals.lines === 0) return {to: 'sch', label: 'Next: Schematic', blocked: true, why: (S.proposals || []).some(p => p.status === 'pending' && (p.kind || 'bom') === 'bom') ? 'Approve the proposed parts first.' : 'Add parts to the BOM first.'};
  if (id === 'bom' && bomLibraryOpen()) return {to: 'bom', label: 'Next: Build library', act: 'libbuild'};
  if (id === 'sch' && S && Array.isArray(S.sheets) && !S.sheets.length) return {to: 'pcb', label: 'Next: Layout', blocked: true, why: 'Draw the schematic first: there is nothing to lay out yet.'};       // C106
  if (n && n.label && /^go:/.test(n.act || '') && n.act !== 'go:' + id) return {to: n.act.slice(3), label: n.label, primary: !!(st && st.primary)};
  const i = STAGES.findIndex(x => x[0] === id), f = i >= 0 ? STAGES[i + 1] : null;
  return f ? {to: f[0], label: 'Next: ' + f[1]} : null;
}
const bomNextBtn = () => { const n = nextStepOf('bom'); return n && (n.blocked || n.act) ? nextStepBtn('bom') : null; };
const stageNextBtn = id => nextStepBtn(id);
// Library and Sources are not stages: their Next goes to the stage where the work goes on (the server's primary one), else none
function pageNextBtn() {
  const p = S && Array.isArray(S.stages) ? S.stages.find(x => x && x.primary) : null;
  const wait = runBusyWhy();
  return p && STAGE_TITLES[p.id] ? btn('Next: ' + STAGE_TITLES[p.id], {kind: 'line', act: 'stage-next', stage: p.id, to: p.id, title: wait || undefined}) : '';
}
onAct('stage-next', (el, d) => { if (d.to && STAGE_TITLES[d.to]) go('workspace', d.to); });

/* ---------- THE one Now (S1) ----------
   S.now is the server's ranked list (scripts/stages.py derive_now): [{id, what, why, page, act, blocks, tone}]. The header shows the first item in ONE fixed
   place (.vh-now, in the header's Next slot, the same on every page) with "+N more" for the rest; on the item's own page the page's notice area shows the
   same fact. Both are built from nowView() over the same record, so the words, the state and the action cannot differ. */
const nowList = () => (S && Array.isArray(S.now) ? S.now.filter(n => n && n.what) : []);
const nowRecord = id => nowList().find(n => n.id === id) || null;
function nowView(n, here) {
  const own = n.page === here, to = STAGE_TITLES[n.page] ? n.page : '';
  return {id: n.id, text: n.what, why: n.why || '', tone: n.blocks ? 'bad' : (n.tone || ''), blocks: !!n.blocks, page: n.page, own,
    go: to && !own ? {label: 'Go to ' + STAGE_TITLES[to], to} : null, title: n.why ? `${n.what}: ${n.why}` : n.what};
}
/* the same fact as a chip of the page's notice area; `extra` keeps what the page adds to it (its own panel and buttons) */
function nowChip(id, here, extra) {
  const n = nowRecord(id);
  if (!n) return null;
  const v = nowView(n, here);
  const goBtn = v.go ? btn(v.go.label, {size: 'sm', act: 'stage-next', stage: here, to: v.go.to, title: v.why || undefined}) : '';
  const c = {k: 'now:' + id, fact: 'now:' + id, type: v.tone ? 'problem' : 'info', tone: v.tone === 'bad' ? 'bad' : v.tone, label: v.text, title: v.title};
  const x = extra || {};
  return {...c, ...x, acts: (x.acts || '') + goBtn};
}
/* the header's Now as a chip of the page's own notice area, when that item is about this page (S1-b): the same record, the same words and action */
function nowTopChip(here) {
  const top = nowList()[0];
  return top && top.page === here ? nowChip(top.id, here) : null;
}
/* The "+N more" list: what comes after the first item, each wording once, and never the step of the page the student is on (it is the page). */
function nowRest(list, here) {
  const seen = new Set([String(list[0].what).trim().toLowerCase()]);
  return list.slice(1).filter(n => {
    const k = String(n.what).trim().toLowerCase();
    if (seen.has(k) || (n.page === here && /^stage:/.test(n.id))) return false;
    seen.add(k);
    return true;
  });
}
function nowHeaderHTML(here) {
  const list = nowList();
  if (!list.length) return '';
  const v = nowView(list[0], here);
  const dotc = `<span class="pv-dot ${v.tone}" aria-hidden="true"></span>`;
  const head = v.go
    ? `<button type="button" class="vh-now-t link" data-act="stage-next" data-to="${esc(v.go.to)}" title="${esc(v.title)}">${esc(v.text)}</button>`
    : `<span class="vh-now-t" title="${esc(v.title)}">${esc(v.text)}</span>`;
  const rest = nowRest(list, here);
  const more = rest.length ? menu({label: `+${rest.length} more`, kind: 'line', size: 'sm', title: 'All steps still to do, most important first'},
    rest.map(n => { const w = nowView(n, here); return {label: w.text, hint: w.why, title: w.title, act: 'stage-next', attrs: {to: w.page}}; }), {cls: 'vh-now-more'}) : '';
  return `<div class="vh-now ${v.tone}" data-now="${esc(list[0].id)}" role="status" aria-label="What is next">${dotc}${head}${more}</div>`;
}

/* ---------- nav ---------- */
const initials = t => {
  const w = String(t || '').trim().split(/[\s_/\\-]+/).filter(Boolean);       // a title like "PCB/Blinker" is two words, not an avatar of "/B"
  return (w.length > 1 ? w[0][0] + w[1][0] : (w[0] || '?').slice(0, 2)).toUpperCase();
};
let lastNavHTML = '';
let NAME_RULE = 'Use English letters, digits, spaces, - and _ only.', NAME_PATTERN = '[A-Za-z0-9 _-]+';     // overwritten from /api/projects (workspace.py): one source of the rule
/* The rule for a NEW project's name, the same as workspace.new_name_problem: the problem text, or null when the name is fine. */
function newNameProblem(name) {
  const v = String(name || '').trim();
  if (!v) return 'Give the project a name';
  if (!new RegExp('^(?:' + NAME_PATTERN + ')$').test(v) || !/[A-Za-z0-9]/.test(v)) return NAME_RULE;
  return null;
}
let PROJECTS_ARCHIVED = [];             // [{name, title}] from /api/projects (projects/.archive): listed under a collapsed group, restored with one click
function projArchivedHTML() {
  // a few archived projects are listed open (their Restore is one click away, never behind a fold); many stay collapsed under the summary
  return `<details class="arch"${PROJECTS_ARCHIVED.length <= 3 ? " open" : ""}><summary>Archived (${PROJECTS_ARCHIVED.length})</summary>` + PROJECTS_ARCHIVED.map(p =>
    `<button type="button" role="menuitem" data-act="unarchive-project" data-name="${esc(p.name)}" title="Restore ${esc(p.title || p.name)}"><span>${esc(p.title || p.name)}</span><span class="d">Restore</span></button>`).join('') + '</details>';
}
/* filter as you type: the project items and the archived ones whose title does not contain the text are hidden */
document.addEventListener('input', e => {
  const box = e.target.closest && e.target.closest('[data-menu-search]');
  if (!box) return;
  const q = box.value.trim().toLowerCase();
  const menuEl = box.closest('.menu');
  for (const b of menuEl.querySelectorAll('button[data-proj], button[data-act="unarchive-project"]')) b.hidden = !!q && !b.textContent.toLowerCase().includes(q);
  const arch = menuEl.querySelector('details.arch');
  if (arch) { const hit = [...arch.querySelectorAll('button')].some(b => !b.hidden); arch.hidden = !hit && !!q; if (q && hit) arch.open = true; }
});
document.addEventListener('keydown', e => {
  if (e.key !== 'Enter' || !(e.target.matches && e.target.matches('[data-menu-search]'))) return;
  const first = [...e.target.closest('.menu').querySelectorAll('button[data-proj]')].find(b => !b.hidden);
  if (first) { e.preventDefault(); first.click(); }
});
// The fold / unfold button at the top of the nav, under the project switcher: the same place folded or not. It is drawn by navHTML, so the 4s redraw keeps it and its state.
function navToggleHTML() {
  const min = navIsMin(), tip = min ? 'Expand the navigation' : 'Collapse the navigation';
  return `<button type="button" class="nitem nav-tog" data-act="toggle-nav" data-nav="navtog" aria-expanded="${!min}" aria-label="${tip}" title="${tip}">` +
    `<span class="no">${icon('chev', 's')}</span><span class="lbl">Collapse</span></button>`;
}
// The shortcut next to the project name: opens the linked .PrjPcb in Altium. Grey (and no action) until a project is linked.
// R9: the server's state (polled every 4 s) says which .PrjPcb is linked, so a link made elsewhere (the agent, another window) shows here without a reload.
// ALTIUM_DATA only adds whether the file still exists; when it is behind the state, renderNav() reloads it.
function navLinkedFile() { return String(((((typeof S !== 'undefined' && S) || {}).meta || {}).altium || {}).project_file || ''); }
function navAltiumBtn() {
  const dl = (ALTIUM_DATA && ALTIUM_DATA.linked) || null;
  const file = typeof S !== 'undefined' && S && S.meta ? navLinkedFile() : String((dl && dl.project_file) || '');   // the polled state wins; the loaded data alone only before the first state
  const data = dl && dl.project_file === file ? dl : null;
  const linked = !!file && !(data && data.exists === false);
  const tip = linked ? 'Open this project in Altium' : 'No Altium project linked yet - link it in Settings';
  return `<button type="button" class="btn icon prj-open${linked ? '' : ' off'}${linked && typeof altiumOpening === 'function' && altiumOpening() ? ' working' : ''}"${linked ? ' data-act="open-altium"' : ''} aria-disabled="${!linked}" data-nav="openaltium" title="${tip}" aria-label="${tip}">${icon('ext', 's')}</button>`;
}
function navHTML() {
  const cur = PROJECTS.find(p => p.name === PROJECT) || {name: PROJECT, title: PROJECT};
  const ptitle = String(cur.title || cur.name || '');
  const switcher = menu({html: `<span class="mk">${esc(initials(ptitle))}</span><span class="nm">${esc(ptitle)}</span>${icon('chev', 's')}`, cls: 'proj', title: ptitle, 'data-nav': 'proj'},
    [PROJECTS.length > 5 || PROJECTS_ARCHIVED.length ? {html: `<input type="search" class="menu-search" data-menu-search placeholder="Find a project" aria-label="Find a project" autocomplete="off">`} : null,
      {label: 'New project', act: 'newproj', icon: 'plus'}, 'sep',        // first: one click, whatever the number of projects below it
      ...PROJECTS.map(p => ({label: p.title || p.name, attrs: {proj: p.name}, checked: p.name === PROJECT})), 'sep',
      PROJECTS.length > 1 ? {label: 'Archive this project', act: 'archive-project', icon: 'file', title: 'Moves it to the Archived group below; nothing is deleted'} : null,
      {label: 'Download activity report (zip)', act: 'report-project', icon: 'file'},
      PROJECTS_ARCHIVED.length ? {html: projArchivedHTML()} : null]);
  const here = mainView();
  const stage = ([id, label]) => {
    const s = stageStatus(id);
    const tip = s.title ? `${label}: ${s.title}` : label;
    return `<button type="button" class="nitem" data-tab="${id}" data-nav="${id}"${here === id ? ' aria-current="page"' : ''} title="${esc(tip)}" aria-label="${esc(tip)}">` +
      `<span class="via${s.tone ? ' ' + s.tone : ''}"><i></i></span><span class="lbl">${esc(label)}</span>${s.hint ? `<span class="hint">${esc(s.hint)}</span>` : ''}</button>`;
  };
  const pageBtn = (id, ic) => `<button type="button" class="nitem" data-page="${id}" data-nav="${id}"${here === id ? ' aria-current="page"' : ''} title="${PAGE_TITLES[id]}"><span class="no">${icon(ic, 's')}</span><span class="lbl">${PAGE_TITLES[id]}</span></button>`;
  const shown = chatShown();
  const appView = ($('#app') && $('#app').dataset.view) || 'work';
  return `<div class="projrow">${switcher}${navAltiumBtn()}</div>` + navToggleHTML() +
    `<div class="viewsw seg" role="group" aria-label="Show"><button type="button" data-view="work" aria-pressed="${appView !== 'chat'}">Work</button><button type="button" data-view="chat" aria-pressed="${appView === 'chat'}">Chat</button></div>` +
    `<div class="trace" role="group" aria-label="Design stages">${STAGES.map(stage).join('')}</div>` +
    `<div class="navsp"></div>${pageBtn('sources', 'file')}` +
    `<div class="navfoot">` + (typeof updNavBtn === 'function' ? updNavBtn() : '') +
    `<button type="button" class="nitem" data-act="palette" data-nav="search" title="Search (Ctrl K)"><span class="no">${icon('search', 's')}</span><span class="lbl">Search</span><kbd>Ctrl K</kbd></button>` +
    `<button type="button" class="nitem chat-sw" data-act="toggle-chat" data-nav="chat" aria-pressed="${shown}" title="Chat (Ctrl J)"><span class="no">${icon('chat', 's')}</span><span class="lbl">Chat</span><kbd>Ctrl J</kbd></button>` +
    `<button type="button" class="nitem" data-page="settings" data-nav="settings"${here === 'settings' ? ' aria-current="page"' : ''} title="Settings"><span class="no">${icon('gear', 's')}</span><span class="lbl">Settings</span></button>` +
    `</div>`;
}
// A late redraw of the nav (rules, triage and update data arrive a moment after the page loads) between the mouse going down and
// coming up on a button replaces that button: the browser then sends no click, so the first click on a stage was lost.
// The nav is not redrawn while the mouse is down on it; it catches up on release.
let navPressed = false;
document.addEventListener('pointerdown', e => { navPressed = !!(e.target.closest && e.target.closest('#nav')); }, true);
document.addEventListener('pointerup', () => {
  if (!navPressed) return;
  navPressed = false;
  setTimeout(() => renderNav(), 0);       // after the click event of this press has run
}, true);
document.addEventListener('pointercancel', () => { navPressed = false; }, true);
let navAltiumAsked = '';
function renderNav() {
  const nav = $('#nav');
  if (!nav || !S || uiBusy() || navPressed) return;
  const behind = !ALTIUM_DATA ? !ALTIUM_ERR : (((ALTIUM_DATA.linked || {}).project_file || '') !== navLinkedFile());     // R9: no data yet, or it names another link than the state does
  if (behind && navAltiumAsked !== navLinkedFile() + '|' + (ALTIUM_DATA ? 1 : 0) && typeof loadAltium === 'function') {
    navAltiumAsked = navLinkedFile() + '|' + (ALTIUM_DATA ? 1 : 0);        // one reload per change, never a loop if the server keeps answering the old link
    loadAltium(true).then(() => renderNav());
  }
  const html = navHTML();
  if (html === lastNavHTML && nav.firstChild) return;   // the 4s poll must not touch the DOM when nothing changed
  const focused = nav.contains(document.activeElement) ? document.activeElement.dataset.nav : null;
  lastNavHTML = html;
  nav.innerHTML = html;
  if (focused) { const b = nav.querySelector(`[data-nav="${focused}"]`); if (b) b.focus(); }
}

/* ONE sheet count for every page: the server's stage_sheets {plan, altium, total} (scripts/stages.py sheets_counts). Only when a state
   without it is on screen (an older server) the same rule is applied to the rows: the plan's sheets, else the ones read from Altium. */
function sheetCounts(rows) {
  const c = S && S.stage_sheets;
  if (c && typeof c.total === 'number') return c;
  rows = rows || (S && S.sheets) || [];
  const plan = rows.filter(s => !s.altium).length, altium = rows.filter(s => s.altium).length;
  return {plan, altium, total: plan || altium};
}

/* ---------- drawing the sheets ---------- */
function renderStage(stageId, container) {
  let html = '';
  if (stageId === 'bom') html = bomHTML(container);
  else if (stageId === 'sch') html = schHTML(container);
  else if (stageId === 'pcb') html = pcbHTML(container);
  else if (stageId === 'rules') html = rulesHTML(container);
  else if (stageId === 'outputs') html = outputsHTML(container);
  else if (stageId === 'checks') html = checksHTML(container);
  else html = ideaHTML(container);
  if (container) container.innerHTML = html;
  return html;
}
function renderPage(pageId, container) {
  let html = '';
  if (pageId === 'workspace') html = renderStage(tab, container);
  else if (pageId === 'outputs') html = outputsHTML(container);
  else if (pageId === 'checks') html = checksHTML(container);
  else if (pageId === 'sources') html = sourcesHTML(container);
  else if (pageId === 'skills') html = skillsHTML(container);
  else if (pageId === 'settings') html = settingsHTML(container);
  else html = settingsHTML(container);
  if (container) container.innerHTML = html;
  return html;
}
/* After an agent run's re-render the page may stay scrolled with its header out of sight (the student sees a table with no title or buttons):
   bring the header back, only when it is hidden. */
function pageHeaderReveal() {
  const h = document.querySelector('.view .vh');
  const view = h && h.closest ? h.closest('.view') : null;
  if (!h || !view) return;
  if (h.getBoundingClientRect().bottom <= view.getBoundingClientRect().top + 1) h.scrollIntoView({block: 'start'});
}
function renderItem(item, container, force) {
  const key = itemKey(item);
  const changed = container.dataset.item !== key;
  container.dataset.item = key;
  const idea = item.kind === 'stage' && item.stage === 'idea';
  container.classList.toggle('doc', item.kind === 'file');   // a document fills the sheet and scrolls inside itself
  if (item.kind === 'file') {
    const docKey = key + '|' + (item.where || '');
    if (container.dataset.docKey === docKey) return;   // a document is drawn once, so a poll never reloads a PDF
    container.dataset.docKey = docKey;
    Promise.resolve(renderFileTabContent(item, container)).catch(err => { container.innerHTML = errorLine('open ' + item.name, err.message); });
    container.scrollTop = 0;
    return;
  }
  container.dataset.docKey = '';
  if (item.kind === 'stage') {
    if (idea && container.querySelector('.diagram-mount-point')) updateIdeaContent(container);
    else {
      renderStage(item.stage, container);
      if (idea) mountDiagramEditor(container);
    }
    if (item.stage === 'sch' && S && S.sheets && S.sheets.length && typeof loadSheet === 'function') loadSheet(container);
    if (item.stage === 'bom' && typeof loadImportInfo === 'function') loadImportInfo();
    if (item.stage === 'pcb' && typeof loadPcb === 'function') loadPcb(container);
  } else {
    renderPage(item.page, container);
    if (item.page === 'settings' && !ALTIUM_DATA && typeof loadAltium === 'function') loadAltium();
    if (item.page === 'sources' && hitSrc) {
      const r = container.querySelector('#src-' + hitSrc.replace(/[^\w-]/g, '_'));
      if (r) r.scrollIntoView({block: 'center'});
      hitSrc = null;
    }
  }
  if (typeof ledgerAppendCard === 'function') ledgerAppendCard(container, item.kind === 'stage' ? item.stage : item.page);   // every page shows its Findings and what the tool does not do here
  if (typeof firstStepEnsure === 'function' && item.kind === 'stage') firstStepEnsure(container, item.stage);
  if (typeof altiumGateApply === 'function') altiumGateApply(container);        // after the page is drawn: Altium-only controls follow the one reach state
  if (changed) container.scrollTop = 0;
}
/* T-H: a page that has no work yet shows exactly ONE filled (primary) button: the step that is next for the project. The server marks the
   first stage that is not clean as primary; on any other page that has not been started, that step is offered here and the page's own filled
   buttons become outlined (they would be refused, or are not the next step). A page that is itself the next step keeps one filled button. */
function firstStepEnsure(container, stage) {
  if (!container || !S || !Array.isArray(S.stages)) return;
  const here = stageOf(stage), prim = S.stages.find(x => x && x.primary);
  const filled = () => [...container.querySelectorAll('button.pri')];
  if (!here || !prim) return;
  // W3: on an empty BOM with parts waiting, Approve (in the list below) is the one filled button, not a trip to another page
  if (stage === 'bom' && here.state === 'not_started' && typeof bomPending === 'function' && bomPending().length) { filled().slice(1).forEach(b => b.classList.remove('pri')); return; }
  if (here.state === 'not_started' && prim.id !== stage && STAGE_TITLES[prim.id]) {
    filled().forEach(b => b.classList.remove('pri'));
    if (container.querySelector('[data-first-step]')) return;
    const n = prim.next || {}, nh = typeof nowList === 'function' ? nowList()[0] : null;       // S1: the words and the target of the header's Now, never another stage's own next
    const to = nh && STAGE_TITLES[nh.page] ? nh.page : prim.id;
    const label = nh && STAGE_TITLES[nh.page] ? nh.what : n.label && /^go:/.test(n.act || '') && n.act !== 'go:' + stage ? n.label : 'Start with ' + STAGE_TITLES[prim.id];
    const html = btn(label, {kind: 'pri', act: 'stage-next', stage: stage, to, 'first-step': '1', title: label});
    const host = container.querySelector('.vh-next') || container.querySelector('.vh .acts') || container.querySelector('.vh');
    if (host) host.insertAdjacentHTML('afterbegin', html);
    return;
  }
  filled().slice(1).forEach(b => b.classList.remove('pri'));
}
function renderMain(force) {
  const v = $('#view');
  if (v) renderItem(mainItem, v, force);
}
let lastSideHead = '';
function renderSide(force) {
  const app = $('#app'), side = $('#side'), v = $('#view-side'), head = $('#side-h');
  if (!app || !side || !v || !head) return;
  app.classList.toggle('has-side', !!sideItem);
  side.hidden = !sideItem;
  if (!sideItem) {
    if (v.dataset.item) {
      v.innerHTML = '';
      v.dataset.item = '';
      v.dataset.docKey = '';
      v.classList.remove('doc');
    }
    lastSideHead = '';
    return;
  }
  const h = sideHeadHTML();
  if (h !== lastSideHead) { lastSideHead = h; head.innerHTML = h; }
  renderItem(sideItem, v, force);
}
function sideMenuItems() {
  const here = mainKey();
  const row = it => ({label: itemTitle(it), act: 'side-set', attrs: {item: it.kind === 'file' ? 'file' : it.id},
    checked: sideKey() === itemKey(it), disabled: itemKey(it) === here, hint: itemKey(it) === here ? 'Open on the left' : ''});
  const items = [{group: 'Design'}, ...STAGES.map(([id]) => row(stageItem(id))), {group: 'Pages'}, ...Object.keys(PAGE_TITLES).map(id => row(pageItem(id)))];
  if (sideMemo.file) items.push({group: 'Document'}, row(sideMemo.file));
  return items;
}
function sideHeadHTML() {
  return menu({label: itemTitle(sideItem), iconAfter: 'chev', cls: 'side-pick', title: 'Choose what the side sheet shows'}, sideMenuItems()) +
    btn('', {icon: 'swap', size: 'sm', title: 'Swap the two sheets', act: 'side-swap'}) +
    btn('', {icon: 'x', size: 'sm', title: 'Close the side sheet', act: 'side-close'});
}

/* ---------- what the sheets show: go(), select() (core.js), the side sheet ---------- */
// The side sheet is remembered per project: which item, whether it is open, and the last document opened.
const SIDE_KEY = 'pcb_advisor_side:';
function saveSide() {
  if (!PROJECT) return;
  const shown = sideItem || sideMemo.item;
  const f = sideMemo.file;
  lsSet(SIDE_KEY + PROJECT, JSON.stringify({
    open: !!sideItem,
    shown: shown ? (shown.kind === 'file' ? 'file' : shown.id) : '',
    file: f ? {name: f.name, path: f.path, where: f.where, stem: f.stem, slice: f.slice, fileType: f.fileType} : null,
  }));
}
function restoreSide() {
  sideItem = null;
  sideMemo.item = null;
  sideMemo.file = null;
  const st = lsJson(SIDE_KEY + PROJECT);
  if (!st || typeof st !== 'object') return;
  if (st.file && typeof st.file.name === 'string') sideMemo.file = fileItem(st.file);
  const it = itemFromRef(st.shown);
  if (it && itemKey(it) !== mainKey()) {
    sideMemo.item = it;
    if (st.open) sideItem = it;
  }
}
// first paint: boot.js sets the main sheet from ?page= and ?tab= before anything is drawn
function initMain(item) {
  mainItem = item;
  syncPageTab();
}
function setMain(item) {
  if (sideItem && itemKey(sideItem) === itemKey(item) && mainKey() !== itemKey(item)) {
    sideItem = mainItem;   // the same sheet is never shown twice: the old main takes the side
    sideMemo.item = sideItem;
    if (sideItem.kind === 'file') sideMemo.file = sideItem;
  }
  mainItem = item;
  syncPageTab();
  saveMain();
  saveSide();
  render(true);
}
// The sheet in the main pane is remembered per project, so a reload (or a restart) opens the page you were on; ?page= / ?tab= still win.
const MAIN_KEY = 'pcb_advisor_main:';
function saveMain() {
  if (PROJECT && mainItem && mainItem.kind !== 'file') lsSet(MAIN_KEY + PROJECT, mainItem.id);
}
function savedMain() {
  const it = itemFromRef(lsGet(MAIN_KEY + PROJECT));
  return it && it.kind !== 'file' ? it : null;
}
// go('workspace', 'bom'), go('bom'), go('sources'): show a stage or a page in the main sheet; go('library') shows the BOM (PAGE_MOVED)
function go(p, t) {
  let item = null;
  if (PAGE_MOVED[p] && !t) p = PAGE_MOVED[p];
  if (t && STAGE_TITLES[t]) item = stageItem(t);
  else if (p === 'workspace') item = stageItem(STAGE_TITLES[tab] ? tab : 'bom');
  else if (STAGE_TITLES[p]) item = stageItem(p);
  else if (PAGE_TITLES[p]) item = pageItem(p);
  else if (p === 'file' && mainItem.kind === 'file') item = mainItem;
  if (!item) return;
  setMain(item);
  setView('work');
}
const NEIGHBOUR = {idea: 'bom', bom: 'sch', sch: 'bom', pcb: 'sch'};
function defaultSideItem() {
  if (sideMemo.item && itemKey(sideMemo.item) !== mainKey()) return sideMemo.item;
  let it = stageItem(NEIGHBOUR[mainView()] || 'bom');
  if (itemKey(it) === mainKey()) it = stageItem('sch');
  return it;
}
// openSide(item) shows an item in the side sheet; without an argument it picks the last one or the natural neighbour
function openSide(item) {
  item = item || defaultSideItem();
  if (itemKey(item) === mainKey()) {
    if (item.kind !== 'file') toast(`${itemTitle(item)} is already open in the main sheet`);
    return;
  }
  sideItem = item;
  sideMemo.item = item;
  if (item.kind === 'file') sideMemo.file = item;
  saveSide();
  render(true);
  if (chatMode() === 'narrow') setView('work');
}
function closeSide() {
  if (!sideItem) return;
  sideItem = null;
  saveSide();
  render(true);
}
function toggleSide() { if (sideItem) closeSide(); else openSide(); }
function swapSheets() {
  if (!sideItem) return;
  [mainItem, sideItem] = [sideItem, mainItem];
  sideMemo.item = sideItem;
  if (mainItem.kind === 'file') sideMemo.file = mainItem;
  syncPageTab();
  saveSide();
  render(true);
}
// The one way to open a document (a chip, a table row, the palette, a DFM slice, a link to an Altium file): it appears
// in the side sheet, which opens if needed, and the chat drawer or the narrow Chat view gives way to it.
// info = {name, path?, where?, fileType?, stem?, slice?}; fileType follows from the extension unless it is given
function openFileAsTab(info) {
  const it = fileItem(info);
  sideMemo.file = it;
  if (itemKey(it) === mainKey()) { mainItem = it; render(true); }   // already the main sheet: only a new page may differ
  else openSide(it);
  setView('work');
}

/* ---------- chat column: right of the sheets. Wide: resizable and collapsible. <=1100px: a drawer. <=860px: Work / Chat. ---------- */
const LAYOUT_KEY = 'pcb_advisor_shell';
const CHAT_MIN = 300, CHAT_MAX = 720, CHAT_DEFAULT = 372, CHAT_DROP = 220, PANES_MIN = 420, KEY_STEP = 16, SPLIT_W = 6;
let chatWidth = CHAT_DEFAULT, chatHidden = false, chatDrawer = false;
let navMin = null;   // the nav rail: true / false once the student chose, null = follow the window (a rail at <=1280px)
const MQ_DRAWER = '(max-width:1100px)', MQ_NARROW = '(max-width:860px)', MQ_RAIL = '(max-width:1280px)';
function chatMode() { return matchMedia(MQ_NARROW).matches ? 'narrow' : matchMedia(MQ_DRAWER).matches ? 'drawer' : 'wide'; }
function chatShown() {
  const m = chatMode(), app = $('#app');
  if (m === 'narrow') return !!app && app.dataset.view === 'chat';
  return m === 'drawer' ? chatDrawer : !chatHidden;
}
function loadLayout() {
  const st = lsJson(LAYOUT_KEY);
  if (st && typeof st === 'object') {
    if (typeof st.chatWidth === 'number' && st.chatWidth >= CHAT_MIN && st.chatWidth <= 2000) chatWidth = st.chatWidth;
    chatHidden = !!st.chatHidden;
    if (typeof st.navMin === 'boolean') navMin = st.navMin;
  }
}
function saveLayout() { lsSet(LAYOUT_KEY, JSON.stringify({chatWidth, chatHidden, navMin})); }
// The one-column mode lays the nav out as a top bar, so the rail never applies there.
function navIsMin() { return chatMode() === 'narrow' ? false : navMin === null ? matchMedia(MQ_RAIL).matches : navMin; }
function syncNavMin() { const app = $('#app'); if (app) app.classList.toggle('nav-min', navIsMin()); }
function toggleNav() { navMin = !navIsMin(); saveLayout(); syncChat(); }
// What is left of the window after the nav (its current width: the rail or the full column), the splitter and the least the
// sheets need. The chat never gets more, so it cannot run past the right edge.
function maxChatWidth() {
  const app = $('#app'), nav = $('#nav');
  return Math.max(CHAT_MIN, Math.min(CHAT_MAX, (app ? app.clientWidth : 1600) - (nav ? nav.offsetWidth : 232) - SPLIT_W - PANES_MIN));
}
function cssChatWidth(w) {
  const app = $('#app');
  if (app) app.style.setProperty('--chat-w', Math.round(w) + 'px');
  const sp = $('#splitter-chat');
  if (sp) {
    sp.setAttribute('aria-valuemin', String(CHAT_MIN));
    sp.setAttribute('aria-valuemax', String(maxChatWidth()));
    sp.setAttribute('aria-valuenow', String(Math.round(w)));
  }
}
// put the layout state on the DOM: classes on #app, the width, the pressed state of the nav buttons
function syncChat() {
  const app = $('#app');
  if (!app) return;
  if (chatMode() !== 'drawer') chatDrawer = false;
  app.classList.toggle('chat-off', chatHidden);
  syncNavMin();      // before the chat width is clamped: the nav width is part of it
  const was = app.classList.contains('chat-open');
  app.classList.toggle('chat-open', chatDrawer);
  // the open drawer pushes the sheets aside (shell.css): their width changed without a window resize, so the views that
  // measure themselves on resize (the idea's requirement list) measure again
  if (was !== chatDrawer) requestAnimationFrame(() => window.dispatchEvent(new Event('resize')));
  cssChatWidth(Math.min(chatWidth, maxChatWidth()));
  renderNav();
  document.querySelectorAll('#nav [data-act="toggle-chat"]').forEach(b => b.setAttribute('aria-pressed', String(chatShown())));
}
function showChat(focusInput) {
  const m = chatMode(), app = $('#app');
  if (m === 'narrow') { if (app) app.dataset.view = 'chat'; }
  else if (m === 'drawer') chatDrawer = true;
  else if (chatHidden) { chatHidden = false; saveLayout(); }
  syncChat();
  syncViewSwitch();
  if (focusInput) { const i = $('#input'); if (i) i.focus(); }
}
function hideChat() {
  const m = chatMode(), app = $('#app');
  const inChat = !!(document.activeElement && document.activeElement.closest && document.activeElement.closest('.chat'));
  if (m === 'narrow') { if (app) app.dataset.view = 'work'; }
  else if (m === 'drawer') chatDrawer = false;
  else { chatHidden = true; saveLayout(); }
  syncChat();
  syncViewSwitch();
  if (inChat) {   // focus must not fall into the hidden column
    const b = $('#nav [data-act="toggle-chat"]');
    if (b && b.offsetParent) b.focus();
    else { const w = $('#nav .viewsw button'); if (w) w.focus(); }
  }
}
function toggleChat() { if (chatShown()) hideChat(); else showChat(true); }
// setView('chat') shows the chat, setView('work') brings the sheets to the front (closing the drawer and the one-column chat)
function setView(v) {
  if (v === 'chat') { showChat(); return; }
  const app = $('#app');
  if (!app) return;
  if (chatMode() === 'narrow') app.dataset.view = 'work';
  else if (chatDrawer) chatDrawer = false;
  syncChat();
  syncViewSwitch();
}
function syncViewSwitch() {
  const app = $('#app');
  const v = (app && app.dataset.view) || 'work';
  document.querySelectorAll('#nav .viewsw button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.view === v)));
}
function resetLayout() {
  chatWidth = CHAT_DEFAULT;
  chatHidden = false;
  chatDrawer = false;
  navMin = null;
  lsDel(LAYOUT_KEY);
  lsDel(SIDE_KEY + PROJECT);
  sideItem = null;
  sideMemo.item = null;
  sideMemo.file = null;
  syncChat();
  render(true);
}

/* the splitter between the sheets and the chat: drag, arrow keys, Enter to hide, double-click to reset */
let chatDrag = null;
function onSplitDown(e) {
  if (e.button !== 0) return;
  e.preventDefault();
  chatDrag = {x: e.clientX, w: chatWidth, raw: chatWidth};
  e.currentTarget.setPointerCapture(e.pointerId);
  e.currentTarget.classList.add('dragging');
  document.body.classList.add('resizing-col');
}
function onSplitMove(e) {
  if (!chatDrag) return;
  chatDrag.raw = chatDrag.w + (chatDrag.x - e.clientX);
  cssChatWidth(Math.min(maxChatWidth(), Math.max(CHAT_MIN, chatDrag.raw)));
  $('#app').classList.toggle('will-hide', chatDrag.raw < CHAT_DROP);
}
function onSplitUp(e) {
  if (!chatDrag) return;
  const d = chatDrag;
  chatDrag = null;
  e.currentTarget.classList.remove('dragging');
  document.body.classList.remove('resizing-col');
  $('#app').classList.remove('will-hide');
  if (d.raw < CHAT_DROP) { chatWidth = d.w; hideChat(); return; }   // dragged shut: hide, and remember the width it had
  chatWidth = Math.min(maxChatWidth(), Math.max(CHAT_MIN, d.raw));
  saveLayout();
  syncChat();
}
function onSplitKey(e) {
  let w = null;
  if (e.key === 'ArrowLeft') w = chatWidth + KEY_STEP;
  else if (e.key === 'ArrowRight') w = chatWidth - KEY_STEP;
  else if (e.key === 'Home') w = CHAT_MIN;
  else if (e.key === 'End') w = maxChatWidth();
  else if (e.key === 'Enter') { e.preventDefault(); hideChat(); return; }
  else return;
  e.preventDefault();
  if (w < CHAT_MIN) { hideChat(); return; }
  chatWidth = Math.min(maxChatWidth(), w);
  saveLayout();
  syncChat();
}
function initLayout() {
  lsDel('pcb_advisor_layout');        // the layouts of the old left chat and the editor tabs are gone
  lsDel('pcb_advisor_editor_tabs');
  loadLayout();
  const sp = $('#splitter-chat');
  if (sp) {
    sp.addEventListener('pointerdown', onSplitDown);
    sp.addEventListener('pointermove', onSplitMove);
    sp.addEventListener('pointerup', onSplitUp);
    sp.addEventListener('pointercancel', onSplitUp);
    sp.addEventListener('keydown', onSplitKey);
    sp.addEventListener('dblclick', () => { chatWidth = CHAT_DEFAULT; saveLayout(); syncChat(); });
  }
  for (const mq of [MQ_DRAWER, MQ_NARROW, MQ_RAIL]) matchMedia(mq).addEventListener('change', () => { syncChat(); syncViewSwitch(); });
  addEventListener('resize', () => { if (!chatDrag) { syncNavMin(); cssChatWidth(Math.min(chatWidth, maxChatWidth())); } });
  $('#app').classList.toggle('chat-off', chatHidden);
  syncNavMin();
  cssChatWidth(Math.min(chatWidth, maxChatWidth()));
}
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && (e.key === 'j' || e.key === 'J')) { e.preventDefault(); toggleChat(); return; }
  if (e.key === 'Escape' && chatDrawer && !convsOpen && !e.defaultPrevented && !uiBusy()) hideChat();
});

/* ---------- THE one "Altium not reachable" state (E-#5+#2) ----------
   The server (bridge.reach, GET /api/altium/reach, looks only) says closed / starting / a modal window / not Windows: the student reads ONE reason and ONE
   action for all of them. Altium-only controls are disabled with that sentence, the header gets ONE "Check again" button, and a chat tool failure
   that comes from it (or from a missing Altium project, a different cause) is a plain sentence without its Retry while the cause holds. The raw text
   stays in the row's title and fold, for developers. */
/* ALTIUM-REACH BEGIN */
const ALTIUM_REACH_REASON = 'Altium is not reachable.', ALTIUM_REACH_ACTION = 'Open Altium, then click Check Altium again.';
const ALTIUM_ACTS = ['libbuild', 'altium-step', 'altium-create', 'altium-save-board', 'altium-reload-board', 'erc'];
let altiumReach = {reachable: null, state: 'unknown', detail: ''};       // null: not probed yet, nothing is disabled on a guess
const altiumDown = () => altiumReach.reachable === false;
/* the server's own words (a named window, still starting, ...), else the shared sentence */
const altiumReachText = () => [altiumReach.reason || ALTIUM_REACH_REASON, altiumReach.reason ? altiumReach.action : ALTIUM_REACH_ACTION].filter(Boolean).join(' ');
const ALTIUM_FAIL_QUOTE = /student_said|verbatim quote/i, ALTIUM_FAIL_PROJECT = /no altium project is linked|link(ed)? an altium project/i;
const ALTIUM_FAIL_DOWN = /not windows|works on windows|only on windows|altium (is not|isn't) (running|reachable|open)|window open that blocks|sign in\b|could not start altium/i;
/* a failed tool row: {kind: 'quote' | 'project' | 'altium' | '', plain, raw, retry}. ctx = {linked, reachable}: Retry only when nothing known would fail it again */
function altiumFailPlain(text, ctx) {
  const raw = String(text || ''), c = ctx || {};
  if (ALTIUM_FAIL_PROJECT.test(raw)) return {kind: 'project', plain: 'No Altium project is linked yet. Link or create one on the Layout page.', raw, retry: !!c.linked};
  if (ALTIUM_FAIL_QUOTE.test(raw)) return {kind: 'quote', plain: 'This step did not run: I could not match it to what you wrote. Say it again in the chat.', raw, retry: false};
  if (c.reachable === false && ALTIUM_FAIL_DOWN.test(raw)) return {kind: 'altium', plain: altiumReachText(), raw, retry: false};       // only when the probe says it holds: never tell a student Altium is down when it is up
  return {kind: '', plain: raw, raw, retry: true};
}
function altiumGateApply(root) {
  if (!root || !altiumDown()) return 0;
  if (typeof pvRun !== 'undefined' && pvRun && pvRun.running && pvRun.waiting) return 0;       // the run line already says the Sign In wait: one message per page (the buttons are off while the run goes)
  const els = [...root.querySelectorAll(ALTIUM_ACTS.map(a => `[data-act="${a}"]`).join(','))];
  if (!els.length) return 0;
  const why = altiumReachText();
  els.forEach(el => { el.disabled = true; el.setAttribute('aria-disabled', 'true'); el.title = why; el.dataset.altiumGated = '1'; });
  if (!root.querySelector('[data-altium-down]'))       // the one notice sits right before the first gated button (never a page-wide block in the header)
    els[0].insertAdjacentHTML('beforebegin', `<span class="altium-down" data-altium-down="1" role="status" title="${esc(altiumReach.detail || '')}"><span class="muted">${esc(why)}</span> ${btn('Check Altium again', {size: 'sm', kind: 'line', act: 'altium-recheck'})}</span>`);
  return els.length;
}
/* ALTIUM-REACH END */
async function altiumProbe() {
  try {
    const r = await api('/api/altium/reach', undefined, {soft: true});
    if (r && typeof r.reachable === 'boolean') altiumReach = r;
  } catch (e) { /* not known stays not known: nothing is disabled on a guess */ }
  altiumPollSync();
  return altiumReach;
}
/* ALTIUM-POLL BEGIN */
/* The gate must appear and lift on its own: while Altium says it is starting or held by a window of its own (the states that gate and pass by themselves)
   the page asks again every few seconds; the timer stops the moment the state is anything else (ready, closed, not known, not Windows). A focus
   on this window asks once too. Never at page load, never in a tight loop, never while the tab is hidden or an earlier ask is still out. */
const ALTIUM_POLL_MS = 4000, ALTIUM_WAIT_STATES = ['starting', 'modal'];
let altiumPollTimer = null, altiumPollBusy = false;
/* An Altium action click opens a watch window: Altium may be launched by that very click, so its first answer is "closed" and the window that holds it
   (Sign In) comes seconds later. While the watch lasts the poll runs whatever the state, until Altium is ready ('ok'). */
const ALTIUM_WATCH_MS = 180000;
let altiumWatchUntil = 0;
const altiumGateKey = () => altiumReach.state + '/' + altiumReach.reachable + '/' + (altiumReach.reason || '');
function altiumPollSync() {
  if (altiumReach.state === 'ok' || altiumReach.state === 'unsupported') altiumWatchUntil = 0;
  const want = (altiumReach.reachable === false && ALTIUM_WAIT_STATES.includes(altiumReach.state)) || Date.now() < altiumWatchUntil;
  if (want && !altiumPollTimer) altiumPollTimer = setInterval(() => altiumAskAgain(), ALTIUM_POLL_MS);
  else if (!want && altiumPollTimer) { clearInterval(altiumPollTimer); altiumPollTimer = null; }
}
/* An Altium action was clicked, or the server refused one for the reach reason: ask now (the first ask also starts the poll when Altium answers starting/modal),
   so the gate appears by itself when Altium starts from closed. Not awaited by the caller; redraws only when the answer changed the gate. */
const altiumActionTouched = () => {
  if (altiumReach.state === 'unsupported') return undefined;
  altiumWatchUntil = Date.now() + ALTIUM_WATCH_MS;
  return altiumAskAgain();
};
const altiumRefusalTouched = text => (ALTIUM_FAIL_DOWN.test(String(text || '')) ? altiumActionTouched() : undefined);
async function altiumAskAgain() {
  if (altiumPollBusy || document.hidden) return;
  altiumPollBusy = true;
  try {
    const was = altiumGateKey();
    await altiumProbe();
    if (altiumGateKey() !== was) { render(true); if (typeof renderThread === 'function') renderThread(true); }
  } finally { altiumPollBusy = false; }
}
if (typeof window !== 'undefined' && window.addEventListener) window.addEventListener('focus', () => (altiumReach.state !== 'unsupported' ? altiumAskAgain() : undefined));
/* ALTIUM-POLL END */
onAct('altium-recheck', async () => { await altiumProbe(); if (!altiumDown()) toast('Altium is reachable', null, {bad: false}); render(true); if (typeof renderThread === 'function') renderThread(true); });

/* ---------- action handlers (dispatched by the delegates in core.js) ---------- */
onAct('toggle-chat', async () => { toggleChat(); });
onAct('toggle-nav', async () => { toggleNav(); });
// Altium can take two minutes to show the project (the server only hands the file to Windows and returns at once). After the server accepted the open,
// every "open in Altium" button shows progress until Altium says the project is open (polled every 3 s), at most 3 minutes.
// The busy mark is a class (not aria-busy: the click delegate in core.js clears that as soon as the action returns) and survives the 4 s redraw.
let altiumOpeningUntil = 0, altiumOpenRun = 0;
const ALTIUM_OPEN_CAP_MS = 180000, ALTIUM_OPEN_POLL_MS = 3000;
const altiumOpening = () => Date.now() < altiumOpeningUntil;
function altiumOpeningMark(on) {
  document.querySelectorAll('[data-act="open-altium"]').forEach(b => {
    b.classList.toggle('working', on);
    if (!b.classList.contains('icon')) b.textContent = on ? 'Waiting for Altium...' : 'Open in Altium';
  });
}
onAct('open-altium', async () => {
  await api('/api/altium/open-project', {});          // a failure toasts its own error and stops here: no "Opening" and no busy mark. A click while waiting asks again.
  toast('Opening the project in Altium. Altium can take a minute or two to open it.', null, {bad: false});
  const run = ++altiumOpenRun;
  altiumOpeningUntil = Date.now() + ALTIUM_OPEN_CAP_MS;
  altiumOpeningMark(true);
  const finish = () => { if (run !== altiumOpenRun) return; altiumOpeningUntil = 0; altiumOpeningMark(false); };
  const poll = async () => {
    if (run !== altiumOpenRun) return;                // a newer click took over
    if (!altiumOpening()) return finish();
    let st = null;
    try { st = await api('/api/altium/open-status'); } catch (e) { return finish(); }
    if (run !== altiumOpenRun) return;
    if (st && st.open) { toast('The project is open in Altium', null, {bad: false}); return finish(); }
    setTimeout(poll, ALTIUM_OPEN_POLL_MS);
  };
  setTimeout(poll, ALTIUM_OPEN_POLL_MS);
});
onAct('side-open', async () => { toggleSide(); });   // "Side by side" in a view header (kit.js viewHeader)
onAct('side-close', async () => { closeSide(); });
onAct('side-swap', async () => { swapSheets(); });
onAct('side-set', async (el, d) => { const it = itemFromRef(d.item); if (it) openSide(it); });
onAct('reset-layout', async () => { resetLayout(); toast('Layout reset to default'); });
async function projGoto(name) {
  const u = new URL(location.href);
  if (name) u.searchParams.set('project', name); else u.searchParams.delete('project');
  u.searchParams.delete('session');
  location.href = u;
}
onAct('archive-project', async () => {          // reversible (Archived group, one click to restore): no confirmation
  const r = await api('/api/projects/archive', {name: PROJECT}, {soft: true});
  if (!r || !r.archived) { toast((r && r.error) || 'Could not archive the project', null, {bad: true}); return; }
  try { sessionStorage.setItem('pcb-new-note', `Archived "${r.archived}". Restore it from the project menu, under Archived.`); } catch (e) { /* only the note is lost */ }
  await projGoto(r.default);
});
onAct('unarchive-project', async (el, d) => {
  const r = await api('/api/projects/unarchive', {name: d.name}, {soft: true});
  if (!r || !r.restored) { toast((r && r.error) || 'Could not restore the project', null, {bad: true}); return; }
  await projGoto(r.restored);
});
onAct('newproj', async () => {
  let r = null;
  // the dialog stays open on any refusal and shows it under the field; it closes only when the project exists (or the name is taken: asked next)
  const n = await askText({title: 'New project', label: 'Project name', placeholder: 'Temperature controller', confirm: 'Create', layers: true, hint: NAME_RULE,
    validate: newNameProblem,
    submit: async (name, layers) => {
      r = await api('/api/projects/new', {name, layers}, {soft: true});
      if (r && (r.created || r.exists)) return null;
      return (r && r.error) || 'Could not create the project';
    }});
  const layers = askText.layers;
  if (!n || !r) return;
  if (r.exists) {       // the name is taken: open that one, or make a numbered copy, never silently
    const open = await askChoice({title: 'Project exists', text: `A project named "${r.exists}" already exists.`, yes: 'Open it', no: 'Create a copy'});
    if (open === null) return;
    if (open) r = {created: r.exists};
    else r = await api('/api/projects/new', {name: n, layers, allow_copy: true});
    if (!r || !r.created) { toast((r && r.error) || 'Could not create the project', null, {bad: true}); return; }
  }
  if (window.usage) window.usage('click', {text: 'New project: Create', act: 'newproj', id: 'newproj', tag: 'button', project: r.created});      // the click belongs to the new project's log
  if (r.note) { try { sessionStorage.setItem('pcb-new-note', r.note); } catch (e) { /* the note is lost, the folder is still named in the project list */ } }
  const u = new URL(location.href);
  u.searchParams.set('project', r.created);
  u.searchParams.delete('session');
  location.href = u;
});
