/* PCB Advisor UI - the library pieces of the BOM page (model icons, legend, build actions), Sources and Settings (Skills is a section of Settings; the old Skills page shows Settings
   scrolled to it). Sources has two scopes: Shared (general reference material every project sees) and Project (this
   project's own documents, including its parts' datasheets); "Add" always puts a document into the project.
   Settings saves each field on its own as it changes (debounced for text) and says "Saved" next to it for two seconds.
   Names here start with pg or set so they cannot clash with the other files in the shared script scope. */

const pgPl = (n, one, many) => `${n} ${n === 1 ? one : (many || one + 's')}`;
const pgBase = p => String(p || '').split(/[\\/]/).pop();
const PG_LANGS = [['auto', 'Auto'], ['en', 'English'], ['he', '&#1506;&#1489;&#1512;&#1497;&#1514;']];   // labels are markup: the Hebrew name is an entity
let srcRestoring = false;                    // the Restore button is running
const PG_COURSE_LIB = 'course/ad20-essentials/m29-integrated-library.en.md';   // a general source: its name is its path under shared/reference

let srcUnmatched = [];                       // uploaded documents no part claimed yet: asked about in Sources
let srcFilter = 'all', srcBusy = '', srcUrlRefusal = null;        // Sources: which scope is shown, and what is being added right now
let libBusy = '', libNote = null, libProg = null, libStartedAt = 0;            // Library: what is running ('build' | 'prepare' | 'export'), and the last result {tone, text}
/* B1: the build is running when this page started it OR the server says so (a reload or a second window keeps the state) */
const libBusyNow = () => libBusy || (((S && S.ops) || {}).library || {}).running ? (libBusy || 'build') : '';
let ALTIUM_ERR = null, altiumLoading = false, pgSkillsScrolled = false;
const pgOpen = {};                          // details that stay open across a redraw: {key: true}

/* ---------- Altium settings: loading, with an error that can be retried ---------- */
function pgShowsSettings() {
  return ['settings', 'skills'].includes(mainView()) || ['settings', 'skills'].includes(sideView());
}
async function loadAltium(force) {
  if (altiumLoading || (ALTIUM_ERR && !force)) return;
  altiumLoading = true;
  if (force) { ALTIUM_ERR = null; if (pgShowsSettings()) renderCenter(true); }
  try {
    const r = await api('/api/altium', undefined, {soft: true});
    if (!r || r.error) throw new Error((r && r.error) || 'no answer from the server');
    ALTIUM_DATA = r;
    ALTIUM_ERR = null;
  } catch (e) {
    ALTIUM_ERR = e.message || 'no answer from the server';
  }
  altiumLoading = false;
  if (pgShowsSettings()) renderCenter(true);
}
async function loadConfig() {
  try {
    CONFIG = await api('/api/config', undefined, {soft: true});
  } catch (e) {
    CONFIG = {error: e.message};
  }
  if (pgShowsSettings()) renderCenter(true);
}

/* ================================ Library ================================
   There is no Library page any more: its table is the Models and Status columns of the BOM (views/bom.js), and the full notes of a
   line are in the part panel (views/inspector.js). These are the pieces both draw from, and the build actions. */
const PG_LIB = {ok: ['Verified', 'ok'], review: ['To review', 'warn'], missing: ['Missing', 'bad'], error: ['Footprint error', 'bad']};

const PG_SOURCE = {easyeda: 'EasyEDA', vendor: 'Vendor zip', kicad: 'KiCad', generated: 'Generated', missing: 'Missing'};
/* The four model icons of a library line: Symbol, Footprint, 3D, Pins. One state each, said in words in the title and the aria-label:
     ok = present and fine (green glyph), no = missing (grey glyph), bad = needs fixing (red glyph: pins unverified or conflicting,
     a footprint error). The glyph itself carries the colour: no frame, no background. A generated body or footprint counts as present
     (green) and says "basic, generated" in its title and aria-label only.
   libModelStates(r) is the one place that decides; the BOM table and the part panel both draw from it (libIconsHTML). The table
   leaves out the Built / Not built word (its Status column says it): libIconsHTML(r, {built: false}).
   A click opens the quick preview (views/modelpreview.js). */
const MIC_ICON = {symbol: 'model-symbol', footprint: 'chip', model: 'model-3d', pins: 'model-pins'};      // glyphs: KIT_ICONS in kit.js
const MIC_WORD = {ok: 'present', no: 'missing', bad: 'needs attention'};
const MIC_NAME = {symbol: 'Symbol', footprint: 'Footprint', model: '3D', pins: 'Pins'};
/* the part panel and the table read the same row: the Library row of the line, else what its library entry says */
function libRowOf(l) {
  const row = (S.library || []).find(r => r.line === l.key);
  if (row) return row;
  const e = l.library_entry || {};
  return {line: l.key, symbol: !!e.symbol, footprint: !!e.footprint, step: !!e.step, source: '', build_status: '', built: false, issues: e.issues || ''};
}
function libPinsState(r) {
  const l = (S.bom || []).find(b => b.key === r.line), st = l && l.pins_status;
  if (!r.symbol) return ['no', 'Pins are checked after you build the library and draw the schematic.'];
  if (st === 'unverified') return ['bad', 'Pins unverified: ' + (l.pins_issues || 'not checked against a datasheet') + ' Verify them or accept them.'];
  if (st === 'mismatch') return ['bad', 'Pins conflict with the datasheet: ' + (l.pins_issues || '')];
  if (st === 'accepted') return ['ok', 'Pins accepted by you (no datasheet pin table checked them)'];
  if (st === 'verified') {
    const ev = l.pins_evidence;
    if (l.pins_basis === 'agent_read' && ev) return ['ok', `Pins checked by the agent on the datasheet: ${ev.pins_compared} of ${ev.symbol_pins} pins are the same, ${ev.doc} page ${ev.page}`];
    if (l.pins_basis === 'datasheet' && ev) return ['ok', `Pins verified against the datasheet pin table: ${ev.pins_compared} of ${ev.symbol_pins} pins compared, ${ev.doc} page ${ev.page}`];
    return ['no', 'Pins match the library symbol only: no datasheet pin table checked them, so this is not a verification'];
  }
  if (st === 'not_applicable') return ['no', 'Pins: nothing to verify for an unpolarised two-terminal passive or a part with no signal pin'];
  if (r.build_status === 'missing') return ['no', 'Pins: the library build made no symbol for this line, so no pins to check'];       // after the decisions above: a recorded conflict stays red
  /* an empty or not_checked status is never green: no evidence, no tick */
  return ['no', 'Pins not checked: ' + (l && l.pins_issues ? l.pins_issues : 'no datasheet pin table was compared with this part')];
}
function libModelStates(r) {
  const fpErr = r.build_status === 'error';
  // the build made nothing for this line (it says so in the row, and the preview has nothing to draw): the icons agree with it, whatever the Altium project already holds
  const none = r.build_status === 'missing';
  const sym = none ? ['bad', 'Symbol: the library build made none for this line'] : r.symbol ? ['ok', 'Symbol is in the library'] : ['no', 'Symbol: missing'];
  const fp = none ? ['bad', 'Footprint: the library build made none for this line'] : fpErr ? ['bad', 'Footprint error: ' + (r.issues || 'the converter could not keep it truthfully')]
    : !r.footprint ? ['no', 'Footprint: missing']
    : r.source === 'generated' ? ['ok', 'Footprint is basic, generated (no vendor footprint)'] : ['ok', 'Footprint is in the library'];
  const m3 = r.model3d === 'unaligned' ? ['bad', '3D model position is wrong: its legs do not line up with the footprint holes']
    : r.step ? ['ok', '3D model from a STEP file']
    : (r.symbol || r.footprint) ? ['ok', '3D is basic, generated (no vendor STEP)'] : ['no', '3D: no model'];
  return [['symbol', ...sym], ['footprint', ...fp], ['model', ...m3], ['pins', ...libPinsState(r)]];
}
function libIconsHTML(r, o) {
  const icons = libModelStates(r).map(([kind, state, text]) => {
    const name = MIC_NAME[kind], say = `${text}. ${MIC_WORD[state]}. Click for a quick preview`;
    return `<button type="button" class="mic ${state}" data-act="lib-preview" data-line="${esc(r.line)}" data-kind="${kind}" title="${esc(say)}" aria-label="${esc(name + ': ' + say)}">` +
      `${icon(MIC_ICON[kind], 'mic-g')}</button>`;
  }).join('');
  const built = o && o.built === false ? '' : r.build_status ? (r.built ? `<span class="mic-built ok" title="In the compiled IntLib">Built</span>`
    : `<span class="mic-built" title="Not in the IntLib yet: build the library">Not built</span>`) : '';
  return `<div class="mdls" role="group" aria-label="Models of ${esc(r.line)}">${icons}${built}</div>`;
}
function libLegendHTML() {       // the icon legend: what the "?" by the Models column of the BOM table opens
  const k = (cls, t) => `<span class="mic-key"><i class="mic ${cls}" aria-hidden="true"><svg class="mic-g" viewBox="0 0 24 24"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/></svg></i>${t}</span>`;
  return `<p class="lib-legend" id="lib-legend">Icons, left to right: Symbol, Footprint, 3D, Pins. ${k('ok', 'present')}${k('no', 'missing')}${k('bad', 'needs fixing')} Click an icon for a quick preview.</p>`;
}
function libLegendBtn() {       // a small "?" with its own name: the legend in a popover (kit.js menu: Escape closes it, the focus goes back, aria-expanded)
  return menu({label: '?', kind: 'link', size: 'sm', cls: 'th-q', 'aria-label': 'What the model icons mean'}, [{html: `<div class="menu-note" role="note">${libLegendHTML()}</div>`}], {cls: 'th-q-anchor', role: 'dialog'});
}
/* a line the build pipeline knows: what the build made of it, in words */
function libBuildTag(r) {
  if (r.build_status === 'missing') return ['Missing', 'bad'];
  if (r.build_status === 'error') return ['Error', 'bad'];
  if ((r.findings || []).length) return [r.built ? 'Built, check placement' : 'Check placement', 'warn'];
  if (r.built) return r.build_status === 'warn' ? ['Built, check', 'warn'] : ['Built', 'ok'];
  return r.build_status === 'warn' ? ['To check', 'warn'] : ['Ready to build', ''];
}
const libPlainSentence = (r, plain) => `${plain.charAt(0).toUpperCase()}${plain.slice(1)} for ${refsLabel(r.refs || [r.line])}.`;
onAct('lib-find-another', async (el, d) => {       // C12: no footprint from the supplier's data: one click asks the agent for a replacement that can be built
  const l = lineByKey(d.line);
  const what = l ? [l.value || l.description, l.package].filter(v => v && !/^[-–—\s]+$/.test(v)).join(' ') : '';
  const text = `The library build could not make a footprint for ${l ? refsLabel(l.refs || []) : (d.line || 'this line')}${what ? ` (${what})` : ''}. Propose another part with the same function as a BOM proposal card, one whose supplier data the library can build (say which package and LCSC code).`;
  const busy = typeof pending !== 'undefined' && pending;
  if (busy && chatQueue.some(q => q.text === text)) { toast('Already asked: it waits for the agent to finish its current work.', null, {bad: false}); return; }
  if (typeof showChat === 'function') showChat();
  setView('chat');
  send(text, {ctx: null, generated: true});
  if (busy) toast('The agent is busy with another request. This one is queued and goes next.', null, {bad: false, turn: true});       // ends with the turn (kit.js naTurnEnded)
});
function libIssues(r) {
  const found = (r.findings || []).map(f => f.text);
  const list = (r.issue_list || (r.issues ? [r.issues] : [])).filter(t => !found.includes(t));
  // C12: a raw tool failure is said in plain words, with one way on inside the app; the tool's own text stays behind "details"
  const plainOf = t => { const i = (r.issue_list || []).indexOf(t); const p = i >= 0 && r.issue_plain ? r.issue_plain[i] : ''; return p && p !== t ? p : ''; };
  const raws = list.filter(plainOf), calm = list.filter(t => !plainOf(t));
  const plainHTML = raws.length ? `<div class="lib-issue lib-fail"><strong>${esc(libPlainSentence(r, plainOf(raws[0])))}</strong>
      <div class="acts">${btn('Find another part', {size: 'sm', kind: 'pri', act: 'lib-find-another', line: r.line, title: 'Ask the agent for a replacement with the same function that the library can build. You approve it as usual.'})}</div>
      <details class="lib-raw"><summary>details</summary><div class="muted">${raws.map(t => `<div>${esc(t)}</div>`).join('')}</div></details></div>` : '';
  return plainHTML + found.map(t => `<div class="lib-issue">${tag('DFM', 'warn', 'A production finding: it moves the pick-and-place point')} ${mdInline(t)}</div>`).join('') +
    calm.map(t => `<div class="lib-issue">${mdInline(t)}</div>`).join('') +
    (r.paste && r.paste.text ? `<div class="lib-issue muted">${esc(r.paste.text)}</div>` : '');
}
/* One quiet action: Verify until the part has passed, then Accept. A part with no symbol has nothing to verify. */
function libAction(r) {
  if (r.verify === 'pass' && !r.accepted) return btn('Accept', {size: 'sm', accept: r.line, title: 'It passed the datasheet check. Accept it for the library.'});
  const lb = (S.bom || []).find(b => b.key === r.line);
  // Verify only where a datasheet check can decide (an IC with a datasheet linked); the waiting parts are settled by the line on top, so a row
  // has a pin button of its own only when it needs its own look (a mismatch).
  const canVerify = lb && (lb.refs || []).some(x => !/^(R|C|L|D|LED|FB|Y|X|XTAL|J|P|H|TP|SW|F|FID|MH)\d/i.test(x)) && lb.datasheet && pinsOpen_(lb);
  if (r.verify !== 'pass' && r.symbol) return (canVerify ? btn('Verify', {size: 'sm', verify: r.line, title: 'Compare the pins with the datasheet'}) : '') + pinsOwnLookBtn(r.line, {size: 'sm'});
  return '';
}
/* shown after an export: how to get the package into Altium, and what is still unverified */
function libExportHTML() {       // after an export: how to get the package into Altium, and what is still unverified (an info chip, the steps in its panel)
  if (!libExport) return null;
  const w = libExport.warnings || [];
  const course = srcByName(PG_COURSE_LIB);
  return {k: 'bom:export', type: 'info', tone: '', label: 'How to install the library in Altium', title: 'The package was exported: the steps to use it',
    panel: `<div class="lib-how-b">
    <ol><li>Unzip <span class="m">${esc(libExport.file)}</span>. Its <span class="m">library/</span> folder holds the SchLib, PcbLib and STEP files.</li>
    <li>In Altium, add them to an Integrated Library package and compile it. Compiling needs Altium on Windows.</li>
    <li>Open the Components panel menu, then File-based Libraries Preferences, Installed, Install, and pick the IntLib.</li></ol>
    ${course ? `<p class="muted">See ${chip(PG_COURSE_LIB, 'Module 29, Integrated Library')}</p>` : ''}
    ${w.length ? `<h3>Still unverified (${w.length})</h3><ul>${w.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}</div>`};
}
/* ================================ Sources ================================ */
function srcTip(s) {
  return [s.name.includes('/') ? s.name : '', s.url ? 'Origin: ' + s.url : (s.origin ? 'Origin: ' + s.origin : ''), s.sha256 && s.sha256 !== '—' ? 'sha256 ' + s.sha256 : '', s.text ? 'Text extracted' : 'No extracted text']
    .filter(Boolean).join('\n');
}
// a general document is named by its path under shared/reference (the name a citation uses): the folders are shown quieter,
// and in a narrow sheet they give way first, so the file's own name stays readable
function srcLabel(name) {
  const cut = String(name).lastIndexOf('/') + 1;
  return (cut ? `<span class="dir">${esc(name.slice(0, cut))}</span>` : '') + `<span class="file">${esc(name.slice(cut))}</span>`;
}
function srcRow(s, showScope, cols) {
  const id = 'src-' + String(s.name).replace(/[^\w-]/g, '_');
  const name = s.present
    ? `<button type="button" class="src-name" data-src="${esc(s.name)}">${srcLabel(s.name)}</button>`
    : `<span class="src-name off">${srcLabel(s.name)}</span>${tag('Missing', 'warn', 'Not on this machine')}`;
  return `<tr id="${esc(id)}" class="${hitSrc === s.name ? 'flash' : ''}" title="${esc(srcTip(s))}">
    <td class="src-n"><div class="src-cell">${name}</div></td>
    ${cols.type ? `<td class="muted">${esc(s.kind || '')}</td>` : ''}
    <td class="num">${esc(s.size)}</td>
    ${cols.used ? `<td class="muted">${s.used_for && s.used_for !== '—' ? esc(s.used_for) : ''}</td>` : ''}</tr>`;
}
/* The "All" list says once where the shared documents start (a quiet group row), instead of a Shared tag on every one of them. */
function srcRowsHTML(shown, grouped, cols) {
  const span = 2 + (cols.type ? 1 : 0) + (cols.used ? 1 : 0);
  let last = null;
  return shown.map(s => {
    const head = grouped && s.scope !== last && (last !== null || s.scope === 'shared')
      ? `<tr class="src-group"><th colspan="${span}" scope="colgroup" title="${s.scope === 'shared' ? 'General reference material every project sees' : 'The documents of this project'}">${s.scope === 'shared' ? 'Shared with every project' : 'This project'}</th></tr>` : '';
    last = s.scope;
    return head + srcRow(s, false, cols);
  }).join('');
}
function sourcesHTML(container) {
  const all = S.sources || [];
  const missing = all.filter(s => !s.present).length;
  const shown = all.filter(s => srcFilter === 'all' || s.scope === srcFilter);
  if (srcFilter === 'all') shown.sort((a, b) => (a.scope === b.scope ? 0 : a.scope === 'project' ? -1 : 1));   // this project's documents first
  const mine = all.filter(s => s.scope === 'project').length;
  const meta = metaLine([{n: mine, label: 'in this project'}, {n: all.length - mine, label: 'shared', title: 'General reference material every project sees'}, {n: missing, label: 'missing', tone: 'warn', title: 'Listed by a sidecar but not on this machine'}]);
  const actions = seg([{value: 'all', label: 'All'}, {value: 'shared', label: 'Shared', title: 'General reference material every project sees'},
    {value: 'project', label: 'Project', title: 'The documents of this project'}], srcFilter, {act: 'src-filter', label: 'Show'});
  const primary = menu({label: 'Add', kind: 'pri', icon: 'plus', iconAfter: 'chev'}, [
    {label: 'Upload file', icon: 'upload', act: 'upload'}, {label: 'From URL', icon: 'ext', act: 'addurl'}]);
  const note = missing ? {k: 'src:missing', type: 'problem', tone: 'warn', label: `${pgPl(missing, 'file')} missing`, title: 'Listed by a sidecar but not on this machine',
    panel: `<p>${esc(pgPl(missing, 'file'))} missing from this computer. Restore downloads them again from the address saved with each one.</p><div class="acts">${btn(srcRestoring ? 'Restoring…' : 'Restore', {size: 'sm', act: 'src-restore', disabled: srcRestoring, title: 'Download the missing documents again'})}</div>`} : null;
  // a column that says the same thing on every row is left out: all PDFs need no Type, and no "used for" needs no column
  const cols = {type: shown.some(s => s.kind && s.kind !== 'PDF'), used: shown.some(s => s.used_for && s.used_for !== '—')};
  let body;
  if (!all.length) body = emptyState('No documents yet', 'Add a datasheet or a guide with Upload file or From URL. The agent can quote what is in here.');
  else if (!shown.length) body = `<p class="muted">${srcFilter === 'shared' ? 'No shared documents.' : 'This project has no documents of its own yet.'}</p>`;
  else body = `<div class="tbl-wrap"><table class="tbl dense rows src-tbl${cols.type || cols.used ? '' : ' slim'}"><thead><tr><th>Name</th>${cols.type ? '<th>Type</th>' : ''}<th class="num">Size</th>${cols.used ? '<th>Used for</th>' : ''}</tr></thead>
    <tbody>${srcRowsHTML(shown, srcFilter === 'all', cols)}</tbody></table></div>`;
  return `${viewHeader({title: 'Sources', meta, actions, primary})}${noticeArea('sources', [note, srcRefusalHTML(), srcAskHTML()])}<div class="vb"><div class="src-status" aria-live="polite">${srcBusy ? loadingLine(srcBusy) : ''}</div>${body}</div>`;
}
// a document no part claimed: which part is it for? ICs first, the passives need no datasheet
function srcAskHTML() {
  const names = srcUnmatched.filter(n => srcByName(n));
  if (!names.length) return null;
  const lines = (S.bom || []).filter(l => (l.refs || []).length && !l.datasheet);
  const isIc = l => !/^(R|C|L|D|LED|FB|Y|X|XTAL|J|P|H|TP|SW|F|FID|MH)\d/i.test(l.refs[0]);
  lines.sort((a, b) => isIc(b) - isIc(a));
  const opts = `<option value="">Which part is this for?</option>` + lines.map(l => `<option value="${esc(l.key)}">${esc(refsLabel(l.refs))} ${esc(l.mpn || l.value || '')}</option>`).join('');
  const rows = names.map(n => banner({tone: 'info', html: `<span class="m">${esc(n)}</span> is not linked to a part yet.`, actions: `<select class="in quiet" data-attach-doc="${esc(n)}" aria-label="Part for ${esc(n)}">${opts}</select>`})).join('');
  return {k: 'src:ask', type: 'problem', tone: 'warn', label: names.length === 1 ? '1 document is not linked to a part yet' : `${names.length} documents are not linked to a part yet`, title: 'Pick the part each document is for', panel: rows};
}
onChange(t => t.dataset && t.dataset.attachDoc !== undefined, async e => {
  if (!e.target.value) return;
  const r = await api('/api/parts/attach_datasheet', {line: e.target.value, name: e.target.dataset.attachDoc});
  srcUnmatched = srcUnmatched.filter(n => n !== e.target.dataset.attachDoc);
  setState(r); render(true);
  toast(attachMsg(r.attached));
});
function attachMsg(a) {
  return `${a.name} -> ${refsLabel(a.refs)}, ` + (a.status === 'verified' ? 'pins verified' : a.status === 'mismatch' ? 'pins conflict: ' + a.issues : 'not verified: ' + (a.issues || 'the pins were not checked'));
}
// a document the server just added shows where it landed: the new row is scrolled to and flashes once;
// what the matcher did with it is said in a toast, and a file nobody claimed gets a question
async function srcAdded(st) {
  const had = new Set((S.sources || []).map(s => s.name));
  const fresh = (st.sources || []).find(s => !had.has(s.name));
  if (st.matched || st.unmatched) {
    srcUnmatched = st.unmatched || [];
    const m = st.matched || [];
    if (m.length) setTimeout(() => toast(m.map(x => `${x.name} -> ${x.ref}, ` + (x.status === 'verified' ? 'pins verified' : x.status === 'mismatch' ? 'pins conflict: ' + x.issues : 'linked, not verified: ' + (x.issues || 'the pins were not checked'))).join('; ')), 50);
  }
  setState(st);
  if (fresh) hitSrc = fresh.name;
  srcBusy = '';
  render(true);
}

/* ================================ Settings ================================ */
function setRow(label, control, o) {
  o = o || {};
  return `<div class="set-row"><label${o.id ? ` for="${o.id}"` : ''}>${esc(label)}</label><div class="set-c">${control}${o.saved === false ? '' : '<span class="saved" aria-live="polite"></span>'}</div></div>`;
}
function setSel(id, attrs, options, value) {
  return `<select id="${id}" class="in" ${attrs}>${options.map(([v, text, extra]) => `<option value="${esc(v)}"${v === value ? ' selected' : ''}${extra || ''}>${text}</option>`).join('')}</select>`;
}
function setDetails(key, summary, body) {
  return `<details class="disc" data-open-key="${key}"${pgOpen[key] ? ' open' : ''}><summary>${esc(summary)}</summary>${body}</details>`;
}

/* Setup check: the same list as `python pcb.py doctor` (GET /api/doctor). The result is kept so a re-render keeps it. */
let PG_DOCTOR = null, PG_DOCTOR_BUSY = false, PG_REPORT = null, PG_REPORT_BUSY = false;
/* Save diagnostic report: a zip on this computer (POST /api/report); nothing is sent anywhere */
function reportNoteHTML() {
  const r = PG_REPORT;
  if (!r) return '';
  return `<div class="set-hint"><b>${esc(r.path)}</b> <a href="/api/report?file=${encodeURIComponent(r.name)}" download>Download</a><br>` +
    'Contains logs, your chat with the advisor, and what you clicked. No datasheets or Altium files. Nothing was sent. Attach this file when you report a problem.</div>';
}
function doctorHTML() {
  const run = btn(PG_DOCTOR_BUSY ? 'Checking…' : 'Run checks', {size: 'sm', act: 'doctor-run', disabled: PG_DOCTOR_BUSY}) + ' ' +
    btn(PG_REPORT_BUSY ? 'Saving…' : 'Save diagnostic report', {size: 'sm', act: 'report-save', disabled: PG_REPORT_BUSY});
  const dl = PROJECT ? setRow('Send to the developer', btn(PG_PROJ_REPORT_BUSY ? 'Preparing...' : 'Download activity report (zip)', {act: 'report-project', disabled: PG_PROJ_REPORT_BUSY}), {saved: false}) +
    '<div class="set-hint">One zip with everything you did in this project: your clicks, the chat, what the agent ran, Altium steps and every error. ' +
    'Nothing is sent anywhere; email the downloaded file to the developer.</div>' : '';
  if (!PG_DOCTOR) return dl + setRow('Setup', run, {saved: false}) + reportNoteHTML();
  const tone = {ok: 'ok-t', warn: 'warn-t', fix: 'bad-t', skip: ''};
  const mark = {ok: '✓', warn: '!', fix: '✗', skip: '–'};
  const rows = PG_DOCTOR.checks.map(c => `<li><span class="${tone[c.status]}">${mark[c.status]}</span> <b>${esc(c.title)}</b>` +
    (c.detail ? ` <span class="muted">${esc(c.detail)}</span>` : '') +
    (c.fix && c.fix.command && c.status !== 'ok' ? `<div class="m">${esc(c.fix.command)} ${btn('Copy', {kind: 'link', size: 'sm', act: 'doctor-copy', cmd: c.fix.command})}</div>` : '') + '</li>').join('');
  return dl + setRow('Setup', run, {saved: false}) + reportNoteHTML() + `<ul class="doctor-list" aria-live="polite">${rows}</ul>`;
}
/* one click: the report is fetched (so an error can be shown), then saved by the browser under the server's file name; a copy also stays in logs/ */
let PG_PROJ_REPORT_BUSY = false;
function reportFileName(r) {
  const d = r.headers.get('Content-Disposition') || '';
  const star = /filename\*=UTF-8''([^;]+)/i.exec(d);
  if (star) { try { return decodeURIComponent(star[1]); } catch (e) { /* use the plain name */ } }
  const plain = /filename="([^"]+)"/i.exec(d);
  return plain ? plain[1] : 'pcb-advisor-report.zip';
}
async function pgDownloadZip(endpoint, what) {
  if (!PROJECT || PG_PROJ_REPORT_BUSY) return;
  PG_PROJ_REPORT_BUSY = true; render(true);
  toast('Preparing the ' + what + '...');
  try {
    const r = await fetch(endpoint + '?project=' + encodeURIComponent(PROJECT), {headers: {'X-PCB-Report': '1'}});
    if (!r.ok) {
      let msg = 'The ' + what + ' could not be made (' + r.status + ')';
      try { const j = await r.json(); if (j && j.error) msg = j.error; } catch (e) { /* keep the status text */ }
      toast(msg);
      return;
    }
    const url = URL.createObjectURL(await r.blob());
    const a = document.createElement('a');
    a.href = url; a.download = reportFileName(r);
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    toast('Downloaded: ' + a.download);
  } catch (err) {
    toast('The ' + what + ' could not be made: ' + (err && err.message ? err.message : err));
  } finally { PG_PROJ_REPORT_BUSY = false; render(true); }
}
onAct('report-project', () => pgDownloadZip('/api/report/project', 'report'));
/* the project's full activity log (activity.jsonl, every per-project log and the chats) as a zip */
onAct('activity-export', () => pgDownloadZip('/api/activity/export', 'activity log'));
onAct('report-save', async () => {
  PG_REPORT_BUSY = true; render(true);
  try { PG_REPORT = await api('/api/report', {}); } finally { PG_REPORT_BUSY = false; render(true); }
});
async function pgDoctorRun() {
  PG_DOCTOR_BUSY = true; render(true);
  try { PG_DOCTOR = await api('/api/doctor?refresh=1'); } finally { PG_DOCTOR_BUSY = false; render(true); }
}
onAct('doctor-run', async () => { await pgDoctorRun(); });
onAct('doctor-copy', async (el, d) => {
  try { await navigator.clipboard.writeText(d.cmd); toast('Copied'); } catch (err) { toast(d.cmd); }
});

/* The model is a choice from the engine's own list, with "Engine default" first (the engine picks; nothing to type). A name saved
   earlier that the list lacks stays selectable as it is, so opening Settings never changes it. */
function setModelSel(c, cur) {
  const have = (c.agent && c.agent.model) || '', list = (cur && cur.models) || [];
  const opts = [['', 'Engine default']].concat(list.map(m => [m.id, esc(m.name || m.id)]));
  if (have && !list.some(m => m.id === have)) opts.push([have, esc(have) + ' (set earlier)']);
  return setSel('set-model', 'data-set="agent.model" aria-label="Model"', opts, have);
}
function setAgentHTML(c) {
  const all = c.engines || [];
  const cur = all.find(e => e.active);
  // an engine that cannot run in this version is not offered, unless it is the one already saved (so it can be changed away from)
  const engines = all.filter(e => e.status === 'implemented' || e.active);
  const opts = engines.map(e => [e.id, esc(e.title || e.id) + (e.available ? '' : ' (unavailable)'), e.status !== 'implemented' ? ' disabled' : '']);
  const lang = (c.user && c.user.language) || 'auto';
  return setRow('Engine', setSel('set-provider', 'data-set="agent.provider"', opts, cur ? cur.id : c.engine), {id: 'set-provider'}) +
    // the engine's own list as suggestions; any other name can still be typed
    setRow('Model', setModelSel(c, cur), {id: 'set-model'}) +
    setRow('Approvals', setSel('set-autonomy', 'data-set="agent.autonomy"', [
      ['ask', 'Ask me for every change'],
      ['important', 'Ask for anything that changes the design or the build'],
      ['auto', 'Do everything except ordering and deleting']], (c.agent && c.agent.autonomy) || 'important'), {id: 'set-autonomy'}) +
    setRow('Read datasheets', setSel('set-dsread', 'data-set="datasheet_reading.auto"', [
      ['on', 'By itself, when a part is wired'],
      ['off', 'Only when I ask']], ((c.datasheet_reading || {}).auto === false) ? 'off' : 'on'), {id: 'set-dsread'}) +
    doctorHTML() +
    setRow('Language', setSel('set-language', 'data-set="user.language"', PG_LANGS, lang), {id: 'set-language'}) +
    setRow('Your name', `<input id="set-name" class="in" data-set="user.name" value="${esc((c.user && c.user.name) || '')}" autocomplete="off">`, {id: 'set-name'});
}

// the linked project: "MyBoard.PrjPcb · Change · Unlink", and Change offers the recent projects and a typed path
function altLinkMenu(a, label) {
  const recent = (a.recent || []).map(r => ({label: r.name || pgBase(r.path), hint: r.exists ? '' : 'not found', act: 'altium-link', attrs: {path: r.path}, disabled: !r.exists, title: r.path}));
  return menu({label, kind: 'link'}, [...(recent.length ? [{group: 'Recent projects'}, ...recent, 'sep'] : []), {label: 'Browse path…', act: 'altium-browse'}]);
}
function altLinkedHTML(a) {
  const l = a.linked, sum = l.summary || {};
  const prjDir = (l.project_file || '').replace(/[\\/][^\\/]+$/, '');
  const sepc = (l.project_file || '').includes('\\') ? '\\' : '/';
  const abs = rel => (rel.includes(':') || rel.startsWith('/') || !prjDir) ? rel : prjDir + sepc + rel.replace(/[\\/]/g, sepc);
  const dotSep = '<span class="sep" aria-hidden="true">·</span>';
  let out = setRow('Project', `<span class="m set-prj" title="${esc(l.project_file)}">${esc(pgBase(l.project_file))}</span>${dotSep}${l.exists ? btn(altiumOpening() ? 'Waiting for Altium...' : 'Open in Altium', {kind: 'link', act: 'open-altium', title: 'Open this project in Altium', cls: altiumOpening() ? 'working' : ''}) + dotSep : ''}${altLinkMenu(a, 'Change')}${dotSep}${btn('Unlink', {kind: 'link', act: 'altium-unlink'})}`, {saved: false});
  if (!l.exists || sum.error) return out;       // the notice area under the header says why (settingsNotices)

  const pcbs = sum.pcbs || [];
  const pcbPath = l.pcb_file || (pcbs.length === 1 ? abs(pcbs[0]) : '');
  const open = (id, path) => btn('Open', {kind: 'link', id, 'altium-path': path, title: 'Look inside this PCB document'});
  if (pcbs.length > 1) {
    const cur = pcbs.find(p => l.pcb_file && l.pcb_file.toLowerCase().includes(p.toLowerCase())) || pcbs[0];
    out += setRow('PcbDoc', setSel('altium-pcb-select', 'data-link="pcb"', pcbs.map(p => [p, esc(pgBase(p))]), cur) + open('altium-pcb-open', pcbPath || abs(cur)), {id: 'altium-pcb-select'});
  } else {
    out += setRow('PcbDoc', pcbPath ? `<button type="button" class="btn link m" data-altium-path="${esc(pcbPath)}" title="${esc(pcbPath)}">${esc(pgBase(pcbPath))}</button>` : '<span class="muted">None</span>', {saved: false});
  }
  out += setRow('Output folder', `<input id="altium-outdir" class="in" data-link="out" value="${esc(l.outputs_dir || '')}" placeholder="Where Altium writes its outputs" autocomplete="off">`, {id: 'altium-outdir'});
  const sheets = (l.sheets && l.sheets.length) ? l.sheets : (sum.sheets || []).map(abs);
  if (sheets.length) out += setRow('Sheets', `<div class="set-links">${sheets.map(sh => `<button type="button" class="btn link m" data-altium-path="${esc(sh)}" title="${esc(sh)}">${esc(pgBase(sh))}</button>`).join('')}</div>`, {saved: false});
  return out;
}
function setAltiumHTML(c) {
  if (ALTIUM_ERR) return errorLine('load the Altium settings', ALTIUM_ERR, btn('Retry', {size: 'sm', act: 'altium-retry'}));
  const a = ALTIUM_DATA;
  if (!a) return loadingLine('Reading the Altium settings');
  const installs = a.installs || [];
  const have = (c.altium && c.altium.install_path) || '';
  const auto = (a.active_install && a.active_install.path) || (installs[0] && installs[0].path) || '';
  let out = a.linked ? altLinkedHTML(a)
    : setRow('Project', `<span class="muted">${altiumCreating ? 'Creating in Altium...' : 'Not linked'}</span><span class="sep" aria-hidden="true">·</span>${altLinkMenu(a, 'Link a project')}<span class="sep" aria-hidden="true">·</span>${btn(altiumCreating ? 'Creating the Altium project...' : 'Create an Altium project', {kind: 'link', act: 'altium-create', title: 'Altium makes the project, an empty PCB and one sheet per planned sheet, with no components'})}`, {saved: false});
  if (installs.length || have) {
    const opts = [['', 'Newest (auto)'], ...installs.map(i => [i.path, esc((i.version ? 'Altium ' + i.version : i.build || 'Altium') + (i.exe ? '' : ' (no X2.EXE)'))])];
    if (have && !installs.some(i => i.path === have)) opts.push([have, esc(pgBase(have) || have)]);
    out += setRow('Install', setSel('set-altium-install', 'data-set="altium.install_path"', opts, have), {id: 'set-altium-install'});
  } else {
    out += setRow('Install', '<span class="muted">No Altium Designer found</span>', {saved: false});
  }
  out += setDetails('adv', 'Advanced', setRow('Altium folder', `<input id="set-altium-path" class="in" data-set="altium.install_path" value="${esc(have)}" placeholder="${esc(auto || 'Newest install')}" autocomplete="off">`, {id: 'set-altium-path'})
    + setRow('New projects in', `<input id="set-altium-base" class="in" data-set="altium.projects_dir" value="${esc((c.altium && c.altium.projects_dir) || '')}" placeholder="Public Documents/Altium folder (default) profile" autocomplete="off">`, {id: 'set-altium-base'}));
  return out;
}
function setSkillsHTML() {
  const built = (SKILLS || []).filter(s => s.available);
  if (!built.length) return '';
  return section('Skills', `<ul class="skills">${built.map(s => `<li><span class="sk-n">${esc(s.name)}</span><span class="sk-d">${esc(s.what)}</span></li>`).join('')}</ul>`, {id: 'set-skills'});
}
/* Settings' notices, in the shared notice area under its header: the engine that cannot run, the linked project file that is gone or unreadable,
   the documents of the project that are missing. The form below keeps its fields only. */
function settingsNotices(c) {
  const chips = [], cur = ((c && c.engines) || []).find(e => e.active);
  if (cur && !cur.available) {
    const own = cur.status !== 'implemented' && cur.reason, name = cur.title || cur.id;
    const t = own ? cur.reason : `${name} can't run now${cur.reason ? ': ' + cur.reason : ''}.`;
    chips.push({k: 'set:engine', type: 'problem', tone: 'warn', label: own ? cur.reason : `${name} can't run now`, title: t, panel: `<p>${esc(t)}</p>`});
  }
  const l = ALTIUM_DATA && ALTIUM_DATA.linked, sum = (l && l.summary) || {};
  if (l && !l.exists) chips.push({k: 'set:prj', type: 'problem', tone: 'warn', label: 'The project file is not on this machine', title: 'Change the link or unlink it', panel: '<p>The project file is not on this machine. Change the link or unlink it.</p>'});
  else if (l && sum.error) chips.push({k: 'set:prj', type: 'problem', tone: 'bad', label: "Couldn't read the project", title: sum.error, panel: `<p>Couldn't read the project: ${esc(sum.error)}</p>`});
  else if (l && (sum.missing || []).length) {
    const gone = sum.missing, t = `${gone.length === 1 ? '1 document is' : gone.length + ' documents are'} missing: ${gone.slice(0, 3).map(pgBase).join(', ')}${gone.length > 3 ? ` and ${gone.length - 3} more` : ''}`;
    chips.push({k: 'set:gone', type: 'problem', tone: 'warn', label: `${gone.length === 1 ? '1 document' : gone.length + ' documents'} of the project missing`, title: gone.join(String.fromCharCode(10)), panel: `<p>${esc(t)}.</p>`});
  }
  return noticeArea('settings', chips);
}
function settingsHTML(container) {
  pgSkillsScrolled = false;
  return settingsBody();
}
function settingsBody() {
  const c = CONFIG;
  const head = viewHeader({title: 'Settings'});
  if (!c || c.error || !c.user) {
    return head + `<div class="vb">${c ? errorLine('load the settings', c.error || 'the server sent nothing usable', btn('Retry', {size: 'sm', act: 'settings-retry'})) : loadingLine('Loading')}</div>`;
  }
  const theme = seg([{value: 'system', label: 'System'}, {value: 'light', label: 'Light'}, {value: 'dark', label: 'Dark'}], getThemePref(), {act: 'set-theme', label: 'Theme'});
  const mem = setDetails('mem', 'This conversation\'s memory', `<div class="set-mem"><textarea id="mem" class="in" rows="8" dir="auto" data-mem aria-label="This conversation's memory">${esc(S.memory)}</textarea>
    <div class="acts">${btn('Rewrite', {act: 'rewritemem', title: 'Let the agent rewrite the memory from the conversation'})}<span class="saved" aria-live="polite"></span></div></div>`);
  return head + settingsNotices(c) + `<div class="vb set-page">
    ${section('Appearance', setRow('Theme', theme, {saved: false}))}
    ${section('Agent', setAgentHTML(c))}
    ${section('Altium', setAltiumHTML(c))}
    ${section('Memory', mem)}
    ${setSkillsHTML()}
    ${typeof aboutHTML === 'function' ? section('About', aboutHTML(), {id: 'set-about'}) : ''}
    <p class="set-foot">${btn('Reset layout', {kind: 'link', act: 'reset-layout', title: 'Restore the default panel sizes and close the side sheet'})}</p></div>`;
}
// the old Skills page: Settings, scrolled to the Skills section the first time it is drawn
function skillsHTML(container) {
  if (!ALTIUM_DATA) loadAltium();
  if (!pgSkillsScrolled && (ALTIUM_DATA || ALTIUM_ERR)) {      // wait until the page has its full height
    pgSkillsScrolled = true;
    requestAnimationFrame(() => { const s = document.getElementById('set-skills'); if (s) s.scrollIntoView({block: 'start'}); });
  }
  return settingsBody();
}

/* ---------- autosave: each field saves alone, then says Saved ---------- */
const pgTimers = new Map();
function pgDirty(el) {
  if (el.tagName === 'SELECT') { const o = [...el.options].find(x => x.defaultSelected); return !o || o.value !== el.value; }
  return el.value !== el.defaultValue;
}
function pgClean(el) {
  if (el.tagName === 'SELECT') [...el.options].forEach(o => { o.defaultSelected = o.selected; });
  else el.defaultValue = el.value;
}
function pgSaved(el, text) {
  const slot = el.closest('.set-row, .set-mem');
  const s = slot && slot.querySelector('.saved');
  if (!s) return;
  s.textContent = text || 'Saved';
  clearTimeout(s._t);
  s._t = setTimeout(() => { s.textContent = ''; }, 2000);
}
function pgSet(id, value) {                    // put a saved value into another control that shows the same setting
  const el = document.getElementById(id);
  if (!el || el.value === value) return;
  if (el.tagName === 'SELECT' && ![...el.options].some(o => o.value === value)) return;
  el.value = value;
  pgClean(el);
}
async function pgSave(el) {
  if (!pgDirty(el)) return;
  const link = el.dataset.link !== undefined, mem = el.dataset.mem !== undefined;
  try {
    if (mem) {
      const r = await api('/api/memory', {text: el.value});
      if (r.trimmed) { el.value = r.memory; pgSaved(el, 'Saved, shortened to fit'); } else pgSaved(el);
    } else if (link) {
      const prj = ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file;
      if (!prj) return;
      const pcb = document.getElementById('altium-pcb-select'), out = document.getElementById('altium-outdir');
      ALTIUM_DATA = await api('/api/altium/link', {path: prj, pcb_file: pcb ? pcb.value : undefined, outputs_dir: out && out.value.trim() ? out.value.trim() : undefined});
      const l = ALTIUM_DATA.linked || {};
      pgSet('altium-outdir', l.outputs_dir || '');
      const open = document.getElementById('altium-pcb-open');
      if (open && l.pcb_file) open.dataset.altiumPath = l.pcb_file;
      pgSaved(el);
      impFor = null;                          // the BOM's import candidates come from the output folder: ask again when it is drawn
    } else {
      const key = el.dataset.set, value = el.tagName === 'SELECT' ? el.value : el.value.trim();
      const r = await api('/api/config', {set: {[key]: value}});
      CONFIG = r.config;
      if (key === 'altium.install_path') { pgSet('set-altium-install', value); pgSet('set-altium-path', value); }
      if (key === 'agent.provider') {          // a model name belongs to one engine: draw the new engine's, and keep the focus
        renderCenter(true);
        el = document.getElementById('set-provider') || el;
        el.focus();
      }
      pgSaved(el);
    }
    pgClean(el);
  } catch (e) { /* api() already said what failed; the field keeps what was typed */ }
}
document.addEventListener('input', e => {
  const t = e.target;
  if (!t.matches || t.tagName === 'SELECT' || !t.matches('[data-set], [data-link], [data-mem]')) return;
  clearTimeout(pgTimers.get(t.id));
  pgTimers.set(t.id, setTimeout(() => pgSave(t), 700));
});
onChange(t => !!(t.matches && t.matches('[data-set], [data-link], [data-mem]')), async e => {
  clearTimeout(pgTimers.get(e.target.id));
  await pgSave(e.target);
});
document.addEventListener('toggle', e => {      // a disclosure the user opened stays open when the page is drawn again
  const d = e.target;
  if (d.matches && d.matches('details[data-open-key]')) pgOpen[d.dataset.openKey] = d.open;
}, true);
// the theme can also change from the command palette: keep the switch honest
new MutationObserver(() => {
  const v = getThemePref();
  document.querySelectorAll('[data-act="set-theme"]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.value === v)));
}).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});

/* ---------- action + change handlers (dispatched by the delegates in core.js) ---------- */
async function libRun(kind, path, done) {         // build or prepare (the BOM page's header): busy state while it runs, the result or the error in a note
  if (libBusy) return;
  libBusy = kind;
  libNote = null;
  libProg = null;
  libStartedAt = Date.now();
  renderCenter(true);
  const poll = kind === 'build' ? setInterval(async () => {       // what the build is doing now: its step and Altium's liveness
    try {
      const p = await api('/api/library/progress', undefined, {soft: true});
      if (libBusy === 'build' && p && p.started) libStartedAt = p.started * 1000;       // the server's start (a reload has none of its own)
      if (libBusy === 'build' && p && p.running && [p.what_now || p.text, p.done, p.total, JSON.stringify(p.phases)].join('|') !== [libProg && (libProg.what_now || libProg.text), libProg && libProg.done, libProg && libProg.total, libProg && JSON.stringify(libProg.phases)].join('|')) { libProg = p; renderCenter(true); }
    } catch (err) { /* the next poll tries again */ }
  }, 3000) : null;
  try {
    const r = await api(path, {}, {soft: true});
    libNote = r.error ? {tone: 'bad', text: r.error} : {tone: (r.issue_groups || []).length ? 'warn' : 'ok', text: done(r)};
  } catch (err) { libNote = {tone: 'bad', text: String(err.message || err)}; }
  if (poll) clearInterval(poll);
  libBusy = '';
  libProg = null;
  await refresh(true);
}
/* "J1, J2: 3D model offset; U1: ..." : the lines of a build that carry a note, by name */
function libIssueGroupsText(groups) {
  return (groups || []).map(g => `${refsLabel(g.refs)}: ${g.what}`).join('; ');
}
const libBuildRun = () => libRun('build', '/api/library/build', r => `Library built: ${r.built} of ${r.lines} lines, IntLib installed in Altium` +
    (r.issues_lines ? `. Check ${libIssueGroupsText(r.issue_groups) || r.issues_lines + (r.issues_lines === 1 ? ' line' : ' lines')} (see ${r.issues_lines === 1 ? 'its' : 'their'} Status).` : '.') +
    (r.notices && r.notices.length ? ' ' + r.notices.join(' ') : ''));
const libNoProject = () => !!(typeof ALTIUM_DATA !== 'undefined' && ALTIUM_DATA && !(ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file));
onAct('libbuild', async (el, d, e) => {
  if (altiumCreating) { toast('The Altium project is still being created. Wait for it to finish.'); return; }
  if (libNoProject()) {       // C11: no Altium project yet: make it and go on with the build, and say so (never a click that does nothing)
    libNote = {tone: 'warn', text: 'No Altium project is linked yet. It is being created now, and the library build goes on by itself.'};
    renderCenter(true);
    await altiumCreateRun(null, true);
    return;
  }
  await libBuildRun();
  if (libNote && /No Altium project is linked/.test(libNote.text)) toast(libNote.text, null, {bad: true});       // the server refused: the same words as a toast, beside the notice
});
onAct('libprepare', async (el, d, e) => {
  await libRun('prepare', '/api/library/prepare', m => `Library data ready for ${Object.keys(m).length} lines. Press Build library to put it in Altium.`);
});
onAct('libexport', async (el, d, e) => {
  if (libBusy) return;
  libBusy = 'export';
  try {
    libExport = await api('/api/library/export', {});
    await refresh(true);                      // the new file also shows up in Outputs
    const url = `/api/export/${encodeURIComponent(libExport.file)}?${q()}`, file = libExport.file;
    toast(`${file} exported`, {label: 'Download', onClick: () => fileDownload(url, file)});
  } finally { libBusy = ''; }
});
onAct('src-filter', async (el, d, e) => {
  srcFilter = d.value || 'all'; renderCenter(true);
});
onAct('src-restore', async () => {
  if (srcRestoring) return;
  srcRestoring = true; renderCenter(true);
  try {
    const r = await api('/api/sources/restore', {});
    setState(r);
    const x = r.restore || {};
    const hand = (x.skipped || []).length;       // uploaded by hand: no address to download from, only the student can add them again
    const parts = [`${pgPl(x.got, 'document')} restored`];
    if (x.failed) parts.push(`${x.failed} could not be downloaded (${(x.failures[0] || '').slice(0, 90)})`);
    if (hand) parts.push(`${hand} ${hand === 1 ? 'was' : 'were'} uploaded by hand: upload ${hand === 1 ? 'it' : 'them'} again`);
    toast(parts.join('; '), hand ? {label: 'Upload', onClick: () => $('#filepick').click()} : null, {bad: !!x.failed || (!x.got && !!hand)});
  } finally { srcRestoring = false; render(true); }
});
onAct('upload', async (el, d, e) => {
  $('#filepick').click();
});
onAct('addurl', async (el, d, e) => {
  const u = await askText({title: 'Add from URL', label: 'Address of the document', placeholder: 'https://', hint: 'A PDF or a text file. It is saved in this project.', confirm: 'Add'});
  if (!u) return;
  srcBusy = 'Fetching the document';
  renderCenter(true);
  try {
    const r = await api('/api/fetch_source', {url: u});
    if (r.error) { srcBusy = ''; srcUrlRefusal = {url: u, text: r.error, says: r.limit && r.limit.says, instead: r.limit && r.limit.instead, id: r.ledger_id}; ledgerLimitsKey = ''; await refresh(true); renderCenter(true); return; }
    srcUrlRefusal = null;
    await srcAdded(r);
  } catch (err) {       // the request itself failed: still a visible refusal on the control, never a silent return
    srcBusy = '';
    srcUrlRefusal = {url: u, text: 'could not fetch: ' + (err && err.message || 'no answer'), says: 'The server could not download the document.', instead: 'Save the PDF from your browser and add the file with Add file.'};
    try { await api('/api/limits/hit', {id: 'L01', context: u.slice(0, 160)}); ledgerLimitsKey = ''; await refresh(true); } catch (e2) { /* the banner below still shows */ }
    renderCenter(true);
  }
});
onChange(t => t.id === 'filepick', async e => {
  const f = e.target.files[0]; if (!f) return;
  srcBusy = `Adding ${f.name}`;
  renderCenter(true);
  try {
    const buf = new Uint8Array(await f.arrayBuffer()); let bin = '';
    for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
    await srcAdded(await api('/api/upload', {name: f.name, data_b64: btoa(bin)}));
  } catch (err) { srcBusy = ''; renderCenter(true); }
  e.target.value = '';
});

/* The link to the Altium project changed (linked, created, unlinked): everything that depends on it is read again, so no banner or
   picture waits for a reload: the BOM's import state, the pictures, the state (stage dots, Next buttons) and the readiness banner. */
async function pgLinkChanged() {
  impFor = null;                              // the BOM asks again whether a project is linked
  svgCache = {key: '', text: ''}; pcbSvgCache = {key: '', text: ''}; pvSchErr = ''; pvPcbErr = '';
  if (libNote && /No Altium project is linked/.test(libNote.text)) libNote = null;      // the build note on the BOM page is answered
  await refresh(true);
  renderCenter(true);
  if (typeof readyLoad === 'function') readyLoad();
}
async function pgLink(path) {
  ALTIUM_DATA = await api('/api/altium/link', {path});
  ALTIUM_ERR = null;
  await pgLinkChanged();
}
onAct('altium-link', async (el, d, e) => { if (d.path) { await pgLink(d.path); if (typeof NA_FAIL !== 'undefined') NA_FAIL = null; renderCenter(true); } });       // in place (C27): the page stays where it is
onAct('na-fail-dismiss', () => { NA_FAIL = null; renderCenter(true); });
onAct('altium-browse', async (el, d, e) => {
  const p = await askText({title: 'Link an Altium project', label: 'Path to the .PrjPcb file or its folder', placeholder: 'C:\\Projects\\MyBoard\\MyBoard.PrjPcb', confirm: 'Link'});
  if (p) await pgLink(p);
});
let altiumCreating = false;       // Altium is making the project now: the row says so (it stays "Not linked" for ~30 s otherwise), also after a redraw
onAct('altium-create', async (el, d, e) => {
  if (el.disabled || altiumCreating) return;
  // the click answers a refused Build library: the build the student asked for goes on by itself once the project is there
  const resume = !!(libNote && /No Altium project is linked/.test(libNote.text));
  await altiumCreateRun(el, resume);
});
async function altiumCreateRun(el, resume) {       // `el`: the button that was pressed (null when Build library started it); `resume`: build the library once the project is there
  if (altiumCreating) return;
  if (el) el.disabled = true;
  altiumCreating = true;
  if (typeof renderCenter === 'function') renderCenter(true);       // the BOM page shows its lasting "creating" row at once (bomLive)
  const was = el ? el.innerHTML : '', row = el && el.parentElement, note = row && row.querySelector('.muted'), noteWas = note ? note.textContent : '';
  if (el) el.textContent = 'Creating the Altium project...';
  if (note) note.textContent = 'Creating in Altium...';
  toast('Creating the Altium project. Altium may take a minute and flash while it works.');
  try {
    ALTIUM_DATA = await api('/api/altium/create', {});
    ALTIUM_ERR = null;
    if (typeof NA_FAIL !== 'undefined') NA_FAIL = null;
    toast('Altium project created: ' + pgBase(ALTIUM_DATA.linked.project_file)
      + (ALTIUM_DATA.warning ? '. ' + ALTIUM_DATA.warning : ''));
  } catch (err) {
    // a failure can come after Altium already wrote and linked the project: show what is there now
    try { ALTIUM_DATA = await api('/api/altium'); } catch (e2) { /* keep the old view */ }
    // C25/C26: the server's words stay in the notice line (core.js put them there); the way on: link the project it found, or try again
    if (typeof NA_FAIL === 'undefined') { /* no notice line loaded (a test slice): the toast said it */ } else if (NA_FAIL && !naFailActs(NA_FAIL.text) && !(ALTIUM_DATA && ALTIUM_DATA.linked)) NA_FAIL.acts = btn('Try again', {size: 'sm', kind: 'pri', act: 'altium-create'}) + btn('Link a project', {size: 'sm', act: 'pv-link'});
    if (typeof NA_FAIL !== 'undefined' && NA_FAIL && ALTIUM_DATA && ALTIUM_DATA.linked) NA_FAIL = null;       // it was made after all: nothing failed for the student
  } finally {
    altiumCreating = false;
    if (el && el.isConnected) { el.innerHTML = was; el.disabled = false; }
    if (note && note.isConnected) note.textContent = noteWas;
  }
  await pgLinkChanged();
  if (resume && ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file) await libBuildRun();
  else if (resume) { libNote = {tone: 'warn', text: 'No Altium project is linked: it could not be created. Press Create an Altium project to try again, or link one.'}; renderCenter(true); }
}
onAct('altium-unlink', async (el, d, e) => {
  ALTIUM_DATA = await api('/api/altium/unlink', {});
  await pgLinkChanged();
});
onAct('altium-retry', async (el, d, e) => { await loadAltium(true); });
onAct('settings-retry', async (el, d, e) => { await loadConfig(); });
onAct('set-theme', async (el, d, e) => { setThemePref(d.value); });
onAct('rewritemem', async (el, d, e) => {
  if (el.disabled) return;
  const label = el.querySelector('span'), was = label ? label.textContent : '';
  el.disabled = true;
  if (label) label.textContent = 'Rewriting';
  try {
    const r = await api('/api/memory', {});
    const ta = $('#mem');
    if (ta && r.memory != null) { ta.value = r.memory; pgClean(ta); pgSaved(ta, 'Rewritten'); }
    if (r.rewritten && r.rewritten.ok === false) toast('Memory not rewritten: ' + (r.rewritten.reason || 'nothing to do'));
  } finally {
    el.disabled = false;
    if (label) label.textContent = was;
  }
});

/* L01: the address could not be fetched. The refusal stays on the Add from URL control until it is dismissed or a fetch works; the same text is a Findings item. */
function srcRefusalHTML() {
  const r = srcUrlRefusal;
  if (!r) return null;
  const html = `<strong>The document at this address could not be added.</strong><br>${esc(r.says || r.text)} ${esc(r.instead || '')}<br><span class="muted">${esc(r.url)}</span>`;
  return {k: 'src:refusal', type: 'problem', tone: 'warn', label: 'The document at this address could not be added', title: r.says || r.text || '',
    panel: `<div data-limit-refusal="L01"><p>${html}</p><div class="acts">${btn('Add file instead', {size: 'sm', kind: 'pri', act: 'upload'})}${btn('Dismiss', {size: 'sm', kind: 'link', act: 'src-refusal-dismiss'})}</div></div>`};
}
onAct('src-refusal-dismiss', async () => { srcUrlRefusal = null; renderCenter(true); });
