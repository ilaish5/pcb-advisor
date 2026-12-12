/* PCB Advisor UI - DFM view: the JLCDFM reports of the bare board and the assembly, the findings list (one verdict each),
   and the report slices. The findings are triage rows (projects/<p>/checks/<stem>/triage.json); every change goes through
   /api/checks/triage and is saved silently. Names here start with dfm* because every ui/js file shares one global scope. */

// the verdict a finding gets: [stored value, label, what it means]. 'model' is JLC's own model being off, not the board.
const DFM_VERDICTS = [
  ['unknown', 'Not reviewed', 'Nobody has judged this finding yet'],
  ['real', 'Real issue', 'The board needs a change'],
  ['model', 'False alarm', "JLC's model of the part or board is off; the files are right"],
  ['by design', 'By design', 'The finding is true and intended'],
];
const DFM_SEGS = [{value: 'pcb', label: 'Bare board'}, {value: 'smt', label: 'Assembly'}];
// the report a segment shows; with nothing for its own kind, the other one's (a project with only an assembly report)
const dfmStemFor = kind => (kind === 'smt' ? curSmtCheckStem : curPcbCheckStem) || curPcbCheckStem || curSmtCheckStem;
const DFM_VCLASS = {'unknown': 'v-open', 'real': 'v-real', 'model': 'v-done', 'by design': 'v-done'};

let dfmSeg = 'pcb';          // the segment on show: 'pcb' (bare board) or 'smt' (assembly)
let dfmSegUser = false;      // the user chose it, so it is not switched for them
let dfmOpen = '';            // the finding that shows its fix and evidence: 'stem|index'
let dfmBusy = false;         // a report is being uploaded and sliced
let dfmErr = {};             // 't:'+stem / 'i:'+stem -> why the findings or the slices did not load
let dfmTried = {};           // what was asked for already, so a failure is not asked again on every render
let dfmSig = {};             // stem -> fingerprint of the findings as loaded or last saved
let dfmSeen = {};            // stem -> the fingerprint the state carried last
let dfmSaving = {};          // stem -> saves in flight
let dfmQueue = {};           // stem -> the last save, so two saves of one table go out in order

// the JLC check done together: the guide, the Gerber zip, and finding the report the student exported
let dfmGuide = false;        // the guide shows above the findings (header menu); with no report at all it is the whole view
let dfmFor = null;           // the project the state below belongs to
let dfmZip = null;           // the Gerber zip as it is on disk ({exists, files, missing, ...}); null until asked
let dfmZipBusy = false;      // the zip is being made
let dfmZipErr = '';          // why it could not be made
let dfmZipAsked = false, dfmZipTried = null, dfmZipLoading = false;
let dfmLooking = false;      // "Find my report" is running; the look when the window regains focus stays silent
let dfmFindBusy = false, dfmFindAt = 0;
let dfmPending = [];         // reports found whose header does not say what they cover: [{name, bytes, arrived}]
let dfmFolder = '';          // the Downloads folder the last look used, or the one the server says it will use
let dfmFolderAsked = null;   // the project the folder was asked for
let dfmRecheckBusy = false;  // Re-check datasheets is running
let dfmOrder = null, dfmOrderFor = null;   // {boards, assembly, set}: the order's own choices (N boards, assembly), asked once per project
const dfmAutoAsked = new Set();   // reports the agent was already asked to list: once each
const DFM_JLC = 'https://jlcdfm.com';
const DFM_FOCUS_MS = 4000;   // the look on focus runs at most this often

const dfmVerdict = r => {
  const v = String((r && r.verdict) || 'unknown').toLowerCase();
  return DFM_VERDICTS.some(x => x[0] === v) ? v : 'unknown';
};
const dfmReport = stem => (S.checks || []).find(c => c.stem === stem);
const dfmVisible = () => typeof mainView === 'function' && (mainView() === 'checks' || sideView() === 'checks');
function dfmRepaint() {           // never rebuilds a field the user is typing in (renderCenter checks the focus)
  if (dfmVisible()) renderCenter();
  if (typeof renderNav === 'function') renderNav();
}
function dfmFail(err) {           // api() has toasted the reasons the server gave; a lost connection has none
  if (err instanceof TypeError) toast("Couldn't reach the app. Check that it is still running.");
}

/* ---------- loading: once per report, and again when the agent or a script changes a table ---------- */
async function dfmFetchTriage(stem) {
  triageLoading[stem] = true;
  dfmTried['t:' + stem] = true;
  try {
    const r = await api('/api/checks/triage?stem=' + encodeURIComponent(stem), undefined, {soft: true});
    if (r && Array.isArray(r.triage)) { triageMap[stem] = r.triage; dfmSig[stem] = r.sig || ''; delete dfmErr['t:' + stem]; }
    else dfmErr['t:' + stem] = (r && r.error) || 'no answer';
  } catch (err) { dfmErr['t:' + stem] = err.message || 'no answer'; }
  triageLoading[stem] = false;
  dfmRepaint();
}
async function dfmFetchIndex(stem) {
  indexLoading[stem] = true;
  dfmTried['i:' + stem] = true;
  try {
    const r = await api('/api/checks/index?stem=' + encodeURIComponent(stem), undefined, {soft: true});
    if (r && !r.error) { indexMap[stem] = r; delete dfmErr['i:' + stem]; }
    else dfmErr['i:' + stem] = (r && r.error) || 'no answer';
  } catch (err) { dfmErr['i:' + stem] = err.message || 'no answer'; }
  indexLoading[stem] = false;
  dfmRepaint();
}
// called when the view is drawn; every request is guarded, so drawing again asks for nothing twice
function dfmSync() {
  for (const c of S.checks || []) {
    const st = c.stem, have = triageMap[st];
    if (have && !dfmSig[st]) dfmSig[st] = c.triage_sig || '';        // the nav loaded it: take it as current
    else if (have && c.triage_sig && c.triage_sig !== dfmSig[st] && c.triage_sig !== dfmSeen[st] && !dfmSaving[st]) dfmFetchTriage(st);   // changed from outside
    dfmSeen[st] = c.triage_sig;
    if (!have && !triageLoading[st] && !dfmTried['t:' + st]) dfmFetchTriage(st);
  }
  const shown = dfmSeg === 'smt' ? curSmtCheckStem : curPcbCheckStem;
  if (shown && !indexMap[shown] && !indexLoading[shown] && !dfmTried['i:' + shown]) dfmFetchIndex(shown);
}

/* ---------- saving: silent; the table is saved whole, in order, and a failed save loads the table again ---------- */
function dfmSave(stem) {
  dfmSaving[stem] = (dfmSaving[stem] || 0) + 1;
  const run = () => api('/api/checks/triage', {stem, rows: triageMap[stem]});
  const p = (dfmQueue[stem] || Promise.resolve()).then(run, run);
  dfmQueue[stem] = p.catch(() => {});
  return p.then(r => { if (r && r.sig) dfmSig[stem] = r.sig; return r; }).finally(() => { dfmSaving[stem]--; });
}
async function dfmSaveOrReload(stem) {
  try { await dfmSave(stem); return true; }
  catch (err) { dfmFail(err); dfmFetchTriage(stem); return false; }
}
function dfmSaved(field) {        // a small "Saved" beside the field for two seconds
  const mark = field.closest('.field') && field.closest('.field').querySelector('.saved');
  if (!mark) return;
  mark.textContent = 'Saved';
  clearTimeout(mark._t);
  mark._t = setTimeout(() => { mark.textContent = ''; }, 2000);
}

/* ---------- the numbers ---------- */
// across every report once (a 'both' report is one report): a table that is loaded counts from its rows, else from the state
function dfmTotals() {
  let n = 0, open = 0, real = 0, known = true;
  for (const c of S.checks || []) {
    const rows = triageMap[c.stem];
    if (rows) {
      n += rows.length;
      for (const r of rows) { const v = dfmVerdict(r); if (v === 'unknown') open++; else if (v === 'real') real++; }
    } else if (c.triage_open != null) { n += c.triage_count || 0; open += c.triage_open; real += c.triage_real || 0; }
    else known = false;
  }
  return {n, open, real, known};
}
function dfmRemakeAll() {       // more than one output to make again: one button for all of them
  const again = outOld(S.exports || []).filter(f => outRemakePlan(f).kind !== 'none');
  const block = typeof outBlockWhy === 'function' ? outBlockWhy() : '';       // the same gate as every row and the Outputs header
  return again.length > 1 ? btn('Make all again', {kind: 'line', act: 'remake-all', title: block || 'Runs the exporter again for every output that is out of date or edited', disabled: block ? true : undefined}) : '';
}
function dfmHeader(reports) {
  if (!reports) return viewHeader({title: 'DFM', next: vhNext('checks')});
  const t = dfmTotals();
  const unv = dfmUnverifiedCount();
  const gaps = dfmGaps();
  const old = outOld(S.exports || []).length;
  const ready = t.known && t.n > 0 && !t.open && !t.real && !unv && !gaps.open_pins.length && !gaps.parts.length && !old;     // reports alone do not make a board ready: every finding is judged, every output is current
  const meta = metaLine([
    {n: t.n, label: t.n === 1 ? 'finding' : 'findings'},
    {n: t.open, label: 'to review', tone: 'warn', title: 'Findings nobody has judged yet'},
    {n: t.real, label: t.real === 1 ? 'real issue' : 'real issues', tone: 'bad', title: 'Findings that need a change on the board'},
    {n: unv, label: 'unverified', tone: 'warn', title: 'Parts whose pins no datasheet has checked yet (the reason on each says where the pin numbers came from)'},
    {n: gaps.open_pins.length, label: gaps.open_pins.length === 1 ? 'open pin' : 'open pins', tone: 'warn', title: 'Pins on the schematic with no net yet'},
    {n: gaps.parts.length, label: 'not in BOM', tone: 'warn', title: 'Schematic parts missing from the BOM or waiting for approval'},
    {n: old, label: old === 1 ? 'output out of date' : 'outputs out of date', tone: 'warn', title: 'Files in Outputs made from a design that changed since, or edited by hand'},
    ready && {always: true, label: 'Ready to order', tone: 'ok', title: 'Every finding is judged and none is a real issue'},
    t.known && !t.n && {always: true, label: 'No findings listed yet', title: 'Add the findings of the report, or ask the agent to list them'},
  ]);
  const more = menu({icon: 'more', title: 'More'}, [{label: dfmGuide ? 'Hide how to check at JLC' : 'How to check at JLC', act: 'dfm-guide'},
    {label: 'Make the design report', act: 'dfm-report', attrs: {archive: '0'}}, {label: 'Make an archive of the project', act: 'dfm-report', attrs: {archive: '1'}}]);
  return viewHeader({title: 'DFM', meta, actions: dfmRemakeAll() + more, primary: dfmUpload({kind: 'pri'}), next: vhNext('checks')});
}
// Parts placed with pins from the agent: the one place the missing datasheet blocks. Resolved by a verified datasheet or an explicit accept.
function dfmUnverified() {
  return (S.bom || []).filter(l => (l.refs || []).length && !l.dnp && !l.nobuy && pinsOpen_(l));
}
// THE number of parts waiting on their pins (E11): the server's store.pin_counts, the same on every page; the BOM lines above are the list
function dfmUnverifiedCount() {
  return typeof pinsWaiting === 'function' && pinsWaiting() ? pinsCount('parts') : dfmUnverified().length;
}
function dfmUnverifiedHTML() {
  const rows = dfmUnverified();
  if (!rows.length) return '';
  const w = typeof pinsWaiting === 'function' ? pinsWaiting() : null;
  if (w && w.groups) return dfmWaitingHTML(w);
  // only this project's own documents: the shared reference library (course material, guides) holds no datasheet of a part
  const docs = (S.sources || []).filter(s => s.scope === 'project' && s.present !== false && /\.pdf$/i.test(s.name)).map(s => s.name);
  const item = l => `<li class="unv-row"><span class="m">${esc(refsLabel(l.refs))}</span> ${esc(l.mpn || l.value || '')}
    <span class="unv-why" title="${esc(l.pins_issues || '')}">${l.pins_status === 'mismatch' ? 'Pins conflict with ' + esc(l.datasheet || 'the datasheet') + ': ' + esc(l.pins_issues || '') : esc(l.pins_issues || 'Pins not checked against a datasheet')}</span>
    ${btn('Confirm pins', {kind: 'line', size: 'sm', act: 'confirm-pins', line: l.key, title: 'See the datasheet page next to the pins; one click records your decision'})}
    ${docs.length ? `<select class="in quiet" data-pick-ds="${esc(l.key)}" aria-label="Pick a datasheet for ${esc(refsLabel(l.refs))}"><option value="">Pick datasheet</option>${docs.map(d => `<option value="${esc(d)}"${d === l.datasheet ? ' selected' : ''}>${esc(d)}</option>`).join('')}</select>` : ''}</li>`;
  return `<section class="dfm-unv"><h3>Unverified parts <span class="muted">(${dfmUnverifiedCount()}) to resolve before ordering</span></h3>
    <p class="muted">Drop each datasheet in Sources and re-check, or confirm the pins yourself (one click, undoable).</p>
    <ul>${rows.map(item).join('')}</ul>${btn(dfmRecheckBusy ? 'Checking…' : 'Re-check datasheets', {kind: 'line', size: 'sm', act: 'recheck-pins', disabled: dfmRecheckBusy})} ${typeof pinsAcceptAllBtn === 'function' ? pinsAcceptAllBtn() : ''}</section>`;
}
// One row per question (identical parts are one): the line on top confirms everything that can be confirmed; a row has its own button
// only when it needs its own look (a mismatch). A part the library model already verified is not listed at all.
function dfmWaitingHTML(w) {
  const docs = (S.sources || []).filter(s => s.scope === 'project' && s.present !== false && /\.pdf$/i.test(s.name)).map(s => s.name);
  const item = g => {
    const line = (S.bom || []).find(b => b.key === g.id) || {};
    const curDs = line.datasheet || '';
    const needBtn = true;       // every row has its own confirm: a row that only looked dead (a diode or LED, a part with no datasheet) did nothing when clicked (C58 C65 C81 C82)
    const polar = g.kind === 'polarised';
    const title = g.own_look ? 'See the conflict next to the pins; one click records your decision' : 'See the datasheet page next to the pins; one click records your decision';
    return `<li class="unv-row"><span class="m">${esc(refsLabel(g.refs))}</span> ${esc(g.mpn || '')}${g.count > 1 ? ` <span class="muted">×${g.count}</span>` : ''}
    <span class="unv-why" title="${esc(g.issues || '')}">${g.own_look ? 'Pins conflict: ' + esc(g.issues || '') : esc(g.issues || 'Pins not checked against a datasheet')}</span>
    ${needBtn ? btn(polar ? 'Confirm polarity' : 'Confirm pins', {kind: 'line', size: 'sm', act: 'confirm-pins', line: g.id, title: polar ? 'Check which pin is the anode and which the cathode, then one click records your decision' : title}) : ''}
    ${g.kind === 'ic' && docs.length ? `<select class="in quiet" data-pick-ds="${esc(g.id)}" aria-label="Pick a datasheet for ${esc(refsLabel(g.refs))}"><option value="">${curDs ? 'Change datasheet' : 'Pick datasheet'}</option>${docs.map(d => `<option value="${esc(d)}"${d === curDs ? ' selected' : ''}>${esc(d)}</option>`).join('')}</select>` : ''}</li>`;
  };
  const recheck = btn(dfmRecheckBusy ? 'Checking…' : 'Check datasheets', {kind: 'line', size: 'sm', act: 'recheck-pins', disabled: dfmRecheckBusy, title: 'Fetches the datasheets it can find itself and checks the pins against them'});
  // the parts that cannot be decided yet (off every sheet, or nothing wired): listed, because the gate counts them, never asked
  const later = (w.later || []).map(r => `<li class="unv-row"><span class="m">${esc(refsLabel(r.refs))}</span> ${esc(r.mpn || '')}
    <span class="unv-why" title="${esc(r.issues || '')}">${esc(r.issues || 'Not on a sheet or not wired yet')}</span></li>`).join('');
  const nLater = pinsCount('not_yet');
  const words = [pinsCount('designators') > pinsCount('parts') ? `${pinsNum(pinsCount('designators'))} designators` : '',
    nLater ? `${pinsNum(nLater)} ${nLater === 1 ? 'is' : 'are'} not on a sheet or not wired yet, so ${nLater === 1 ? 'it' : 'they'} cannot be confirmed now` : ''].filter(Boolean).join('; ');
  return `<section class="dfm-unv"><h3>Unverified parts <span class="muted">(${pinsNum(pinsCount('parts'))}) to resolve before ordering${words ? ` (${words})` : ''}</span></h3>
    ${pinsWaitingBar()}<ul>${w.groups.map(item).join('')}${later}</ul>${recheck}</section>`;
}
// The order: how many boards, and whether JLC assembles them (then the outputs must hold the BOM and the CPL).
async function dfmOrderLoad() {
  const p = PROJECT;
  dfmOrderFor = p;
  try {
    const r = await api('/api/order/options', undefined, {soft: true});
    if (p === PROJECT && r && !r.error) { dfmOrder = r; dfmRepaint(); }
  } catch (err) { /* the section stays hidden until the server answers */ }
}
function dfmOrderHTML() {
  if (dfmOrderFor !== PROJECT) dfmOrderLoad();
  if (!dfmOrder) return '';
  const o = dfmOrder;
  return `<section class="dfm-order"><h3>Order</h3>
    <label class="field"><span>Boards</span><input class="in quiet" type="number" min="1" max="100000" step="1" value="${esc(o.boards)}" data-order-boards aria-label="Number of boards"></label>
    <label class="check"><input type="checkbox" data-order-assembly ${o.assembly ? 'checked' : ''}> <span>JLC assembles the boards (adds the BOM and the CPL to the outputs)</span></label>
    ${o.set ? '' : '<p class="muted">Not chosen yet: the stock check assumes ' + esc(o.boards) + ' boards, bare.</p>'}</section>`;
}
onChange(t => t.dataset && (t.dataset.orderBoards !== undefined || t.dataset.orderAssembly !== undefined), async e => {
  const body = e.target.dataset.orderAssembly !== undefined ? {assembly: e.target.checked} : {boards: e.target.value};
  let r = null;
  try { r = await api('/api/order/options', body, {soft: true}); } catch (err) { dfmFail(err); }
  if (r && !r.error) { dfmOrder = {boards: r.boards, assembly: r.assembly, set: r.set}; if (r.state) setState(r.state); renderCenter(true); }
  else { if (r && r.error) toast(r.error, null, {bad: true}); dfmOrderLoad(); }
});
onAct('dfm-report', async (el, d) => {
  let r = null;
  try { r = await api('/api/design-report', {archive: d.archive === '1'}, {soft: true}); } catch (err) { dfmFail(err); }
  if (!r || r.error) { toast((r && r.error) || 'The report could not be made.', null, {bad: true}); return; }
  await refresh(true);
  toast(r.archive ? `Archive ${r.archive} made (${r.files} files)` : `Design report ${r.file} made` + (r.changed && r.changed.length ? '. Changed since the last one: ' + r.changed.map(c => c.name).join(', ') : ''));
});
// A partial schematic is welcome while designing; before ordering, every pin has a net and every part is in the BOM.
function dfmGaps() {
  const g = S.sheet_gaps || {};
  return {open_pins: g.open_pins || [], parts: g.parts || []};
}
function dfmStaleHTML() {        // an order must not go out with files the design has moved on from
  const rows = outOld(S.exports || []);
  if (!rows.length) return '';
  const item = f => `<li class="unv-row"><span class="m">${esc(f.name)}</span> ${outLineage(f)} <span class="unv-why">${esc((f.lineage.reasons || []).join('; '))}</span> ${outRemakeBtn(f)}</li>`;
  return `<section class="dfm-unv"><h3>Outputs out of date <span class="muted">(${rows.length}) to export again before ordering</span></h3>
    <p class="muted">Each was made from a design that has changed since, or was edited after the tool wrote it. Make each again here (Gerbers: Altium writes them first).</p><ul>${rows.map(item).join('')}</ul></section>`;
}
/* Production findings of the built footprints (library offsets): the pick-and-place point can be wrong. One row per footprint. */
function dfmPlacementHTML() {
  const by = new Map();
  for (const r of S.library || []) {
    for (const f of r.findings || []) {
      const row = by.get(f.text) || {text: f.text, refs: []};
      row.refs.push(...(r.refs || []));
      by.set(f.text, row);
    }
  }
  if (!by.size) return '';
  const item = g => `<li class="unv-row"><span class="m">${esc(refsLabel(g.refs))}</span> ${esc(g.text)}</li>`;
  return `<section class="dfm-unv"><h3>Placement <span class="muted">(${by.size}) from the library's footprints</span></h3>
    <p class="muted">Check these parts in JLC's placement preview before ordering assembly.</p><ul>${[...by.values()].map(item).join('')}</ul></section>`;
}
/* Design findings (checks/coverage.py): interface pins left NC, Idea requirements whose parts are on no sheet. One click marks one
   intended; it comes back if the finding changes. The agent sees the open ones. */
function dfmDesignHTML() {
  const df = S.design_findings || {};
  const open = df.open || [], done = df.intended || [];
  if (!open.length && !done.length) return '';
  const row = f => `<li class="unv-row"><span class="m">${esc((f.refs || []).join(', '))}</span> ${esc(f.message)} <span class="unv-why">${esc(f.fix || '')}</span> ` +
    btn('Intended', {kind: 'link', size: 'sm', act: 'design-intended', key: f.key, title: 'This is on purpose: hide it until the finding changes'}) + '</li>';
  const back = f => `<li class="unv-row done"><span class="m">${esc((f.refs || []).join(', '))}</span> ${esc(f.message)} ` +
    btn('Undo', {kind: 'link', size: 'sm', act: 'design-unintended', key: f.key, title: 'Show this finding again'}) + '</li>';
  const more = done.length ? `<details class="pv-more"><summary>Marked intended (${done.length})</summary><ul>${done.map(back).join('')}</ul></details>` : '';
  return `<section class="dfm-unv"><h3>Design review <span class="muted">(${open.length}) from the netlist and the Idea</span></h3>
    <p class="muted">Interface pins left NC, and requirements whose parts are in the BOM but on no sheet.</p><ul>${open.map(row).join('')}</ul>${more}</section>`;
}
async function dfmDesignMark(key, intended) {
  let r;
  try { r = await api('/api/design-findings/intended', {key, intended}, {soft: true}); } catch (err) { dfmFail(err); return; }
  if (!r || r.error) { toast((r && r.error) || 'The finding could not be marked.', null, {bad: true}); return; }
  toast(intended ? 'Marked intended' : 'Shown again');
  await refresh(true);
}
onAct('design-intended', (el, d) => dfmDesignMark(d.key, true));
onAct('design-unintended', (el, d) => dfmDesignMark(d.key, false));
function dfmGapsHTML() {
  const g = dfmGaps();
  if (!g.open_pins.length && !g.parts.length) return '';
  const row = (ref, what, why) => `<li class="unv-row"><span class="m">${esc(ref)}</span> ${esc(what)} <span class="unv-why">${esc(why)}</span></li>`;
  const items = g.parts.map(p => row(p.ref, `sheet ${p.sheet}`, p.status === 'pending' ? 'Waits for your approval in the BOM' : 'Not in the BOM yet'))
    .concat(Object.values(g.open_pins.reduce((by, p) => {      // one row per part, not one per pin
      const k = p.sheet + ' ' + p.ref; (by[k] = by[k] || {ref: p.ref, sheet: p.sheet, pins: []}).pins.push(p.pin); return by; }, {}))
      .map(p => row(p.ref, `sheet ${p.sheet}`, `Open pin${p.pins.length > 1 ? 's' : ''}: ${p.pins.join(', ')}`)));
  return `<section class="dfm-unv"><h3>Unfinished schematic <span class="muted">(${items.length}) to resolve before ordering</span></h3>
    <p class="muted">Give each open pin a net (or NC), and approve or add each part in the BOM.</p><ul>${items.join('')}</ul></section>`;
}
onChange(t => t.dataset && t.dataset.pickDs !== undefined, async e => {
  if (!e.target.value) return;
  const r = await api('/api/parts/attach_datasheet', {line: e.target.dataset.pickDs, name: e.target.value});
  setState(r); render(true);
  toast(attachMsg(r.attached));
});
// A part's pins are confirmed in a modal dialog (views/pins.js): one part at a time by construction, one click, no reason asked.
onAct('recheck-pins', async () => {
  if (dfmRecheckBusy) return;
  dfmRecheckBusy = true;
  if (typeof pinsBusy !== 'undefined') pinsBusy++;      // the counts on screen are old until the fresh state is in (E11)
  if (dfmVisible()) renderCenter(true);
  let r = null;
  try {
    try { r = await api('/api/final/unverified', {}); } catch (err) { dfmFail(err); }      // a POST: it links documents, verifies and writes logs
    dfmRecheckBusy = false;
    await refresh(true);
  } finally { dfmRecheckBusy = false; if (typeof pinsBusy !== 'undefined') pinsBusy--; }
  render(true);
  toast(r && r.message ? r.message : r ? 'Datasheets checked: nothing new was found.' : 'The datasheet check did not answer. Try again.');       // a control always answers
});
function dfmUpload(trigger) {
  if (dfmBusy || dfmLooking) return btn(dfmLooking ? 'Looking…' : 'Uploading…', {kind: trigger.kind, disabled: true});
  return menu(Object.assign({label: 'Upload report', icon: 'upload', iconAfter: 'chev', title: 'Add the PDF report from jlcdfm.com'}, trigger), [
    {label: 'Find my report', hint: 'in Downloads', act: 'dfm-find'},
    'sep',
    {group: 'From a file'},
    {label: 'Bare board', act: 'upload-dfm', attrs: {kind: 'pcb'}},
    {label: 'Assembly', act: 'upload-dfm', attrs: {kind: 'smt'}},
    {label: 'Both in one report', act: 'upload-dfm', attrs: {kind: 'both'}},
  ]);
}

/* ---------- the guide: four steps, the zip, the report ---------- */
function dfmProjectGuard() {       // the zip and the pending reports belong to one project
  if (dfmFor === PROJECT) return;
  dfmFor = PROJECT; dfmZip = null; dfmZipErr = ''; dfmZipAsked = false; dfmZipTried = null; dfmPending = []; dfmFolder = ''; dfmFolderAsked = null; dfmOrder = null; dfmOrderFor = null; dfmGuide = false;
}
function dfmZipSet(r) { dfmZip = r; dfmZipErr = ''; dfmZipAsked = true; }
async function dfmZipLoad() {
  const p = PROJECT;
  dfmZipLoading = true;
  try {
    const r = await api('/api/jlc/gerber-zip', undefined, {soft: true});
    if (p === PROJECT) dfmZip = r && !r.error ? r : {exists: false};
  } catch (err) { if (p === PROJECT) dfmZip = {exists: false}; }
  dfmZipLoading = false;
  dfmRepaint();
}
// the zip step shows the zip as it is on disk: asked once, and again when its file changes (the agent can make it too)
function dfmZipSync() {
  const ex = (S.exports || []).find(f => /_gerbers\.zip$/i.test(f.name));
  const mark = ex ? ex.modified || ex.name : '';
  if (dfmZipLoading || (dfmZipAsked && mark === dfmZipTried)) return;
  dfmZipTried = mark; dfmZipAsked = true;
  dfmZipLoad();
}
// builds the zip from the Altium outputs; the one place that does it (the guide and Outputs > Export). Returns the result or null.
async function dfmMakeZip() {
  if (dfmZipBusy) return null;
  const p = PROJECT;
  dfmZipBusy = true; dfmZipErr = '';
  if (dfmVisible()) renderCenter(true);
  let r = null;
  try { r = await api('/api/jlc/gerber-zip', {}, {soft: true}); } catch (err) { dfmFail(err); }
  dfmZipBusy = false;
  if (p !== PROJECT) return null;
  if (r && !r.error) { dfmZipSet(r); await refresh(true); }
  else dfmZipErr = (r && r.error) || 'no answer';
  if (dfmVisible()) renderCenter(true);
  return r && !r.error ? r : null;
}
const dfmNames = names => `<p class="dfm-files">${names.map(n => `<span class="m">${esc(n)}</span>`).join(' ')}</p>`;
function dfmZipNoteHTML() {       // the zip's problems (a missing layer, a geometry finding, the checker's warnings), for the notice area
  const z = dfmZip;
  if (!z || !z.exists) return null;
  const gaps = z.missing || [];
  const rows = gaps.filter(m => m.level === 'problem').map(m => `<li><b>${esc(m.layer)}</b> (<span class="m">${esc(m.ext)}</span>) is missing. ${esc(m.why)}</li>`)
    .concat(gaps.filter(m => m.level === 'geometry').map(m => `<li><b>${esc(m.layer)}</b>: ${esc(m.why)}</li>`), (z.warnings || []).map(w => `<li>${esc(w)}</li>`));
  return rows.length ? {n: rows.length, html: `<ul>${rows.join('')}</ul>`} : null;
}
function dfmZipBody() {
  if (dfmZipBusy) return loadingLine('Reading your Altium outputs');
  const err = dfmZipErr ? errorLine('make the zip', dfmZipErr) : '';
  const z = dfmZip;
  if (!z) return err || loadingLine('Looking for the zip');
  if (!z.exists) return err || '<p>Writes one zip with the newest Gerber and NC drill files of your Altium project. Altium\'s own folder is only read.</p>';
  const gaps = z.missing || [], problems = gaps.filter(m => m.level === 'problem'), geo = gaps.filter(m => m.level === 'geometry'), notes = gaps.filter(m => m.level !== 'problem' && m.level !== 'geometry');
  const url = `/api/export/${encodeURIComponent(z.zip)}?${q()}`;
  let out = err;
  out += `<p class="dfm-zip"><span class="m">${esc(z.zip)}</span><span>${(z.files || []).length} files, written <time datetime="${esc(z.generated)}" title="${esc(outFull(z.generated))}">${esc(outAgo(z.generated))}</time></span>` +
    `<a class="btn icon sm" href="${esc(url)}" download="${esc(z.zip)}" title="Download ${esc(z.zip)}" aria-label="Download ${esc(z.zip)}">${icon('download')}</a></p>`;
  out += dfmNames((z.files || []).map(f => f.name));
  const geoSkip = (z.content_check && z.content_check.geometry_not_checked) || [];
  if (geoSkip.length) out += `<p class="muted">Not checked for mask webs, copper to NPTH and copper to the edge: ${geoSkip.map(esc).join('; ')}.</p>`;
  if (notes.length) out += `<p class="muted">${notes.map(m => `${esc(m.layer)} (<span class="m">${esc(m.ext)}</span>) is not in the set. ${esc(m.why)}`).join(' ')}</p>`;
  const a = z.assembly || {};
  out += a.bom && a.cpl
    ? `<p>For assembly, also upload <span class="m">${esc(a.bom)}</span> and <span class="m">${esc(a.cpl)}</span> (Outputs).</p>`
    : '<p>For assembly you also need the BOM and the pick and place file. Export them from Outputs.</p>';
  return out;
}
// o.done: the step is finished ("Done"); o.outside: it happens on the JLC website, not in this app
const dfmStep = (title, actions, body, o) => `<li class="dfm-step${o && o.done ? ' done' : ''}"><div class="dfm-step-h"><h3>${esc(title)}</h3>${o && o.done ? tag('Done', 'ok') : ''}${o && o.outside ? tag('On the JLC website, outside this app', '') : ''}${actions ? `<div class="acts">${actions}</div>` : ''}</div>` +
  `${body ? `<div class="dfm-step-b">${body}</div>` : ''}</li>`;
async function dfmFolderLoad() {
  const p = PROJECT;
  dfmFolderAsked = p;
  try {
    const r = await api('/api/jlc/downloads', undefined, {soft: true});
    if (p === PROJECT && r && r.folder && !dfmFolder) { dfmFolder = r.folder; dfmRepaint(); }
  } catch (err) { /* the guide says "your Downloads folder" */ }
}
function dfmGuideHTML(empty) {
  dfmZipSync();
  const folder = 'your Downloads folder';      // never a machine path: the student knows their Downloads folder, not the path to it
  const held = typeof outBlockWhy === 'function' ? outBlockWhy() : '';      // the server's gate (unrouted board, unfinished design): the zip is refused, so the button says why before the click
  const zipBtn = btn(dfmZip && dfmZip.exists ? 'Make it again' : 'Get the zip', {kind: 'line', size: 'sm', act: 'dfm-zip', disabled: dfmZipBusy || !!held, title: held || undefined});
  const lock = !(dfmZip && dfmZip.exists), lockWhy = 'Get the Gerber zip first (step 1).';      // steps 2-4 need the zip: they stay locked until it exists
  const lockNote = lock ? `<p class="muted dfm-lock">${lockWhy}</p>` : '';
  const open = typeof outBoardOpen === 'function' ? outBoardOpen() : '';
  const unfinished = !!held || (!!open && (typeof outBoardKind !== 'function' || outBoardKind() === 'unfinished'));      // the board is not finished: JLC would reject what is uploaded
  const next = unfinished && typeof nowList === 'function' ? nowList()[0] : null;
  const steps = [
    dfmStep('Get the Gerber zip', zipBtn, (held ? `<p class="muted dfm-zip-why">The zip is held back: the reason is on Outputs.</p>` : '') + dfmZipBody(), {done: !lock && !(dfmZip.missing || []).some(m => m.level === 'problem')}),
    dfmStep('Open jlcdfm.com and sign in', lock ? btn('Open jlcdfm.com', {kind: 'line', size: 'sm', disabled: true, title: lockWhy}) : `<a class="btn line sm" href="${DFM_JLC}" target="_blank" rel="noopener"><span>Open jlcdfm.com</span>${icon('ext', 's')}</a>`,
      lockNote + '<p>Use your own JLCPCB account. The advisor never asks for your password.</p>', {outside: true}),
    dfmStep('Upload and run the checks', '', lockNote + '<p>Upload the zip and run PCB DFM. For assembly, also run SMT DFM with the BOM and CPL. Then export the PDF report.</p>', {outside: true}),
    dfmStep('Find my report', btn('Find my report', {kind: 'line', size: 'sm', act: 'dfm-find', disabled: dfmLooking || lock, title: lock ? lockWhy : undefined}),
      lockNote + `<p>Save the PDF in ${folder}. The advisor looks there when you come back to this window.</p>`),
  ];
  const ask = btn('Ask', {kind: 'line', size: 'sm', icon: 'chat', act: 'ask-jlc-upload', title: 'Ask the agent to walk you through the upload'});
  const hide = empty ? '' : btn('Hide', {kind: 'line', size: 'sm', act: 'dfm-guide'});
  const lead = held ? `<p class="dfm-lead">Nothing more here until the board is finished${next ? ': ' + esc(next.what) : ''}</p>`
    : unfinished ? `<p class="dfm-lead">The board is not finished${next ? ': ' + esc(next.what) : ''}. A zip made now will be rejected by JLC.</p>`
    : empty ? '<p class="dfm-lead">No report yet. The advisor prepares the files and picks up the report; you sign in and upload at JLC.</p>' : '';
  return section('How to check at JLC', `${lead}<ol class="dfm-steps">${steps.join('')}</ol>`, {id: 'dfm-guide', actions: ask + hide});
}
function dfmPendingHTML() {        // a report whose header does not say what it covers: ask, never guess
  return dfmPending.map(p => banner({tone: 'info', html: `<span class="m">${esc(p.name)}</span> is in Downloads. What does it cover?`, actions:
    [['pcb', 'Bare board'], ['smt', 'Assembly'], ['both', 'Both']].map(([k, l]) => btn(l, {kind: 'line', size: 'sm', act: 'dfm-kind', 'data-kind': k, 'data-file': p.name})).join('')})).join('');
}

/* ---------- findings ---------- */
function dfmLevel(r) {            // the report's level as a dot: danger is bad, warning is warn, good is ok, anything else says nothing
  const l = String(r.level || '').toLowerCase();
  if (l === 'danger') return ['bad', 'Danger'];
  if (l === 'warning') return ['warn', 'Warning'];
  if (l === 'good') return ['ok', 'Good'];
  return ['none', r.level ? String(r.level) : 'Info'];
}
// the findings of a report that belong in a segment: a 'both' report holds the bare board and the assembly analyses
// (sections 'PCB DFM>...' and 'SMT DFM>...'), the others are one kind
function dfmRows(stem, segKind) {
  const c = dfmReport(stem), both = !!c && c.kind === 'both';
  return (triageMap[stem] || []).map((r, i) => ({r, i})).filter(({r}) => !both || (/^\s*smt\b/i.test(r.section || '') ? segKind === 'smt' : segKind === 'pcb'));
}
function dfmField(label, field, stem, i, value, hint) {
  return `<label class="field"><span>${esc(label)}<small class="saved" aria-live="polite"></small></span>
    <textarea class="in quiet" rows="2" dir="auto" data-triage-field="${field}" data-stem="${esc(stem)}" data-idx="${i}" placeholder="${esc(hint)}">${esc(value || '')}</textarea></label>`;
}
function dfmDetailRow(stem, i) {
  const r = (triageMap[stem] || [])[i];
  if (!r) return '';
  const facts = [r.worst && !/^(null|—|-)$/.test(r.worst) ? `Worst ${r.worst}` : '', r.level ? `Level ${String(r.level).toLowerCase()}` : ''].filter(Boolean).join(' · ');
  return `<tr class="dfm-x"><td></td><td colspan="7"><div class="dfm-xb">
    ${dfmField('Fix', 'fix', stem, i, r.fix, 'What to change, or why nothing needs to')}
    ${dfmField('Evidence', 'evidence', stem, i, r.evidence, 'What you checked: slice, crop, designator')}
    <div class="dfm-xf"><span>${esc(facts)}</span>${btn('Remove finding', {kind: 'danger', size: 'sm', icon: 'trash', act: 'del-triage-row', stem, idx: i})}</div>
  </div></td></tr>`;
}
// the agent's proposed verdict of a finding nobody judged yet: shown beside the select, one click takes it
function dfmSuggestion(stem, i, r, v) {
  const s = String((r && r.suggested_verdict) || '').toLowerCase(), hit = DFM_VERDICTS.find(x => x[0] === s);
  if (!hit || v !== 'unknown') return '';
  return `<span class="dfm-sug muted">Agent: ${esc(hit[1])} ${btn('Accept', {kind: 'line', size: 'sm', act: 'dfm-accept', stem, idx: i, title: 'Take the agent\'s verdict as yours'})}</span>`;
}
function dfmRow(stem, x) {
  const {r, i} = x, v = dfmVerdict(r), open = dfmOpen === stem + '|' + i;
  const [tone, level] = dfmLevel(r), name = r.check || 'Check ' + (i + 1);
  const count = (n, cls) => `<td class="num${cls ? ' ' + cls : ''}${n ? '' : ' z'}">${num(n || 0)}</td>`;
  const opts = DFM_VERDICTS.map(([val, label, tip]) => `<option value="${esc(val)}" title="${esc(tip)}"${v === val ? ' selected' : ''}>${esc(label)}</option>`).join('');
  return `<tr class="dfm-r${open ? ' open' : ''}${v === 'model' || v === 'by design' ? ' done' : ''}" data-stem="${esc(stem)}" data-idx="${i}" tabindex="0" aria-expanded="${open}">
    <td class="lv">${dot(tone, `${level} in the report`)}</td>
    <td class="ck"><span class="main">${esc(name)}</span></td>
    <td class="ly c-layer" title="${esc(r.layer || '')}">${esc(r.layer || '')}</td>
    ${count(r.danger)}${count(r.warning, 'c-warn')}<td class="num c-good${r.good ? '' : ' z'}">${num(r.good || 0)}</td>
    <td><select class="in quiet dfm-v ${DFM_VCLASS[v]}" data-triage-field="verdict" data-stem="${esc(stem)}" data-idx="${i}" aria-label="Verdict for ${esc(name)}">${opts}</select>${dfmSuggestion(stem, i, r, v)}</td>
    <td class="c-ask"><div class="row-acts">${btn('', {icon: 'chat', size: 'sm', title: `Ask about ${name}`, act: 'ask-dfm', stem, check: name})}</div></td></tr>${open ? dfmDetailRow(stem, i) : ''}`;
}
function dfmFindings(stem, segKind) {
  if (!triageMap[stem]) {
    return dfmErr['t:' + stem] ? errorLine('load the findings', dfmErr['t:' + stem], btn('Retry', {size: 'sm', act: 'dfm-retry', stem})) : loadingLine('Loading findings');
  }
  const list = dfmRows(stem, segKind), groups = [];
  for (const x of list) {
    const s = x.r.section || '';
    let g = groups.find(h => h.s === s);
    if (!g) groups.push(g = {s, rows: []});
    g.rows.push(x);
  }
  const add = btn('Add finding', {icon: 'plus', size: 'sm', act: 'add-triage-row', stem, 'data-kind': segKind});
  if (!list.length) {
    return `<p class="muted dfm-none">Nothing is listed for this report yet.</p><div class="acts dfm-end">${add}${btn('Ask the agent to list them', {size: 'sm', act: 'ask-dfm-report', stem})}</div>`;
  }
  const head = s => esc(s.includes('>') ? s.slice(s.indexOf('>') + 1).trim() : s || 'Other');     // 'PCB DFM>Routing layer analysis'
  return `<table class="tbl rows dfm-tbl"><thead><tr><th class="lv"><span class="sr">Level</span></th><th class="ck-h">Check</th><th class="c-layer">Layer</th>
      <th class="num">Danger</th><th class="num c-warn">Warning</th><th class="num c-good">Good</th><th>Verdict</th><th class="c-ask"><span class="sr">Actions</span></th></tr></thead>
    <tbody>${groups.map(g => `<tr class="grp"><td colspan="8" title="${esc(g.s)}">${head(g.s)}<span class="n">${g.rows.length}</span></td></tr>${g.rows.map(x => dfmRow(stem, x)).join('')}`).join('')}</tbody></table>
    <div class="acts dfm-end">${add}</div>`;
}

/* ---------- slices ---------- */
function dfmSlices(stem) {
  const idx = indexMap[stem];
  if (!idx) return dfmErr['i:' + stem] ? errorLine('load the report slices', dfmErr['i:' + stem], btn('Retry', {size: 'sm', act: 'dfm-retry', stem})) : loadingLine('Loading slices');
  const files = (idx.slices || []).map(s => (typeof s === 'string' ? s : s && s.file) || '').filter(Boolean);
  if (!files.length) return '';
  const url = f => `/api/checks/slice?stem=${encodeURIComponent(stem)}&slice=${encodeURIComponent(f)}&${q()}`;
  return section('Report slices', `<div class="dfm-strip">${files.map((f, n) =>
    `<button type="button" class="dfm-th" data-act="view-slice" data-stem="${esc(stem)}" data-slice="${esc(f)}" title="Open slice ${n + 1} beside the findings" aria-label="Open slice ${n + 1}">
      <img src="${esc(url(f))}" alt="" loading="lazy"><span class="num">${n + 1}</span></button>`).join('')}</div>`);
}

function checksHTML(container) {
  const checks = S.checks || [];
  // one JLCDFM report can cover the bare board and the assembly (kind 'both'): it is listed in either segment
  const pcbChecks = checks.filter(c => ['pcb', 'both'].includes(c.kind || 'pcb'));
  const smtChecks = checks.filter(c => ['smt', 'both'].includes(c.kind));

  if (!curPcbCheckStem && pcbChecks.length) curPcbCheckStem = pcbChecks[0].stem;
  if (!curSmtCheckStem && smtChecks.length) curSmtCheckStem = smtChecks[0].stem;
  if (curPcbCheckStem && !pcbChecks.some(c => c.stem === curPcbCheckStem)) {
    curPcbCheckStem = pcbChecks.length ? pcbChecks[0].stem : null;
  }
  if (curSmtCheckStem && !smtChecks.some(c => c.stem === curSmtCheckStem)) {
    curSmtCheckStem = smtChecks.length ? smtChecks[0].stem : null;
  }
  if (!dfmSegUser && !pcbChecks.length && smtChecks.length) dfmSeg = 'smt';    // only an assembly report so far

  dfmProjectGuard();
  if (!checks.length) {          // nothing to review yet: the view is the guide to getting a report
    return `${viewHeader({title: 'DFM', actions: dfmRemakeAll(), primary: dfmUpload({kind: 'pri'}), next: vhNext('checks')})}${dfmNotices()}<div class="vb dfm-vb">${dfmGuideHTML(true)}</div>`;
  }
  dfmSync();

  const kind = dfmSeg === 'smt' ? 'smt' : 'pcb';
  const list = kind === 'smt' ? smtChecks : pcbChecks;
  const stem = kind === 'smt' ? curSmtCheckStem : curPcbCheckStem;
  const cur = list.find(c => c.stem === stem);
  const picker = list.length > 1
    ? `<select class="in quiet check-stem-select" data-kind="${kind}" aria-label="Report">${list.map(c => `<option value="${esc(c.stem)}"${c.stem === stem ? ' selected' : ''}>${esc(c.stem)}</option>`).join('')}</select>`
    : (cur ? `<span class="m dfm-rep" title="${esc(cur.original_name || cur.stem)}">${esc(cur.stem)}</span>` : '');
  let body;
  if (!cur) {
    body = emptyState(`No ${kind === 'smt' ? 'assembly' : 'bare board'} report yet`,
      `Upload the ${kind === 'smt' ? 'assembly' : 'bare board'} report from jlcdfm.com, or one report that covers both.`,
      dfmBusy ? '' : btn(`Upload ${kind === 'smt' ? 'assembly' : 'bare board'} report`, {kind: 'line', act: 'upload-dfm', 'data-kind': kind}));
  } else {
    body = dfmFindings(stem, kind) + dfmSlices(stem);
  }
  return `${dfmHeader(checks.length)}${dfmNotices()}<div class="vb dfm-vb">${dfmOrderHTML()}${dfmGuide ? dfmGuideHTML(false) : ''}<div class="dfm-bar">${seg(DFM_SEGS, kind, {act: 'dfm-seg', label: 'Report type'})}${picker}</div>${body}</div>`;
}

/* ---------- action + change handlers (dispatched by the delegates in core.js) ---------- */
onAct('upload-dfm', async (el, d, e) => {
  uploadDfmKind = el.dataset.kind || d.kind || 'pcb';
  $('#dfmpick').click();
  return;
});
onAct('dfm-seg', async (el, d) => {
  dfmSeg = d.value === 'smt' ? 'smt' : 'pcb';
  dfmSegUser = true;
  dfmOpen = '';
  renderCenter(true);
});
onAct('dfm-retry', async (el, d) => {
  for (const k of ['t:', 'i:']) { delete dfmTried[k + d.stem]; delete dfmErr[k + d.stem]; }
  delete indexMap[d.stem];
  renderCenter(true);
});
onAct('view-slice', async (el, d, e) => {
  openFileAsTab({name: d.slice, path: d.stem + '/' + d.slice, stem: d.stem, slice: d.slice, fileType: 'dfm'});
  return;
});
onAct('dfm-accept', async (el, d) => {
  const stem = d.stem, idx = parseInt(d.idx, 10);
  let r = null;
  try { r = await api('/api/checks/accept-suggestion', {stem, idx}, {soft: true}); } catch (err) { dfmFail(err); }
  if (r && r.triage) { triageMap[stem] = r.triage; dfmSig[stem] = r.sig; renderCenter(true); renderNav(); }
  else if (r && r.error) toast(r.error, null, {bad: true});
});
onAct('ask-dfm', async (el, d, e) => {
  askAbout({kind: 'dfm', id: d.stem + ':' + d.check, label: d.check});
  return;
});
onAct('ask-dfm-report', async (el, d, e) => {
  askAbout({kind: 'dfm', id: d.stem, label: d.stem, send: true, text: 'List the findings of this report in the DFM table, then tell me which ones look real.'});
  return;
});
onAct('ask-jlc-upload', async (el, d, e) => {
  askAbout({kind: 'dfm', id: 'jlc-upload', label: 'JLC upload', text: 'Walk me through the JLC DFM upload'});
  return;
});
onAct('dfm-guide', async (el, d, e) => {
  dfmGuide = !dfmGuide;
  renderCenter(true);
  return;
});
onAct('dfm-zip', async (el, d, e) => {
  await dfmMakeZip();
  return;
});
onAct('dfm-find', async (el, d, e) => {
  await dfmFindReports(true);
  return;
});
onAct('dfm-kind', async (el, d, e) => {           // the answer to "what does it cover?" for a report the header did not settle
  await dfmFindReports(true, {name: d.file, kind: d.kind});
  return;
});
onAct('add-triage-row', async (el, d, e) => {
  const stem = d.stem || dfmStemFor(d.kind);
  if (!stem || !triageMap[stem]) return;
  const kind = d.kind === 'smt' ? 'smt' : 'pcb';
  const name = await askText({title: 'Add finding', label: 'Check name', placeholder: kind === 'smt' ? 'Pin outer edge' : 'Silkscreen to pad', confirm: 'Add'});
  if (!name) return;
  const rows = triageMap[stem];
  const section = (dfmRows(stem, kind).slice(-1)[0] || {r: {}}).r.section || (kind === 'smt' ? 'SMT DFM>Component assembly analysis' : 'PCB DFM>Routing layer analysis');
  rows.push({section, check: name, worst: '', level: 'Info', danger: 0, warning: 0, good: 0, layer: '', verdict: 'unknown', fix: '', evidence: ''});
  dfmOpen = stem + '|' + (rows.length - 1);
  renderCenter(true);
  const fix = $(`textarea[data-triage-field="fix"][data-stem="${CSS.escape(stem)}"][data-idx="${rows.length - 1}"]`);
  if (fix) { fix.focus({preventScroll: true}); fix.scrollIntoView({block: 'nearest'}); }
  await dfmSaveOrReload(stem);
  return;
});
onAct('del-triage-row', async (el, d, e) => {
  const stem = d.stem || dfmStemFor(d.kind);
  const idx = parseInt(d.idx, 10);
  if (!stem || isNaN(idx) || !triageMap[stem] || !triageMap[stem][idx]) return;
  const [gone] = triageMap[stem].splice(idx, 1);
  dfmOpen = '';
  renderCenter(true);
  if (!await dfmSaveOrReload(stem)) return;
  toast(`Removed ${gone.check || 'the finding'}`, {label: 'Undo', onClick: async () => {
    const rows = triageMap[stem] || (triageMap[stem] = []);
    rows.splice(Math.min(idx, rows.length), 0, gone);
    renderCenter(true);
    await dfmSaveOrReload(stem);
  }});
  return;
});

onChange(t => t.id === 'dfmpick', async e => {
  const f = e.target.files[0]; if (!f) return;
  const kind = uploadDfmKind || 'pcb';
  dfmBusy = true;
  renderCenter(true);
  try {
    const buf = new Uint8Array(await f.arrayBuffer()); let bin = ''; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
    const r = await api('/api/checks/upload', {name: f.name, data_b64: btoa(bin), kind: kind});
    dfmAdopt([{stem: r.stem, kind}]);
  } catch (err) { dfmFail(err); }
  dfmBusy = false;
  e.target.value = '';
  await refresh(true);
  return;
});
/* ---------- a report that came in (uploaded, or found in Downloads): show it, then keep looking when the student comes back ---------- */
function dfmAdopt(found) {
  for (const f of found) {
    for (const k of ['t:', 'i:']) { delete dfmTried[k + f.stem]; delete dfmErr[k + f.stem]; }
    delete indexMap[f.stem]; delete triageMap[f.stem]; delete dfmSig[f.stem];
    if (f.kind !== 'smt') curPcbCheckStem = f.stem;
    if (f.kind !== 'pcb') curSmtCheckStem = f.stem;
  }
  const last = found[found.length - 1];
  if (last && last.kind !== 'both') { dfmSeg = last.kind; dfmSegUser = true; }
  dfmOpen = '';
  dfmAutoList(found);
}
// A report is a picture: its findings are listed by the agent reading the slices. That turn starts by itself for the
// report that just came in (once per report), so the table is not left at "No findings listed yet".
function dfmAutoList(found) {
  const f = found.filter(x => x.stem && !dfmAutoAsked.has(PROJECT + '|' + x.stem)).pop();
  if (!f || typeof askAbout !== 'function') return;
  dfmAutoAsked.add(PROJECT + '|' + f.stem);
  askAbout({kind: 'dfm', id: f.stem, label: f.stem, send: true,
            text: 'List the findings of this report in the DFM table, then tell me which ones look real.'});
}
// pick = {name, kind} adds that one file of Downloads; with nothing, the reports that arrived since the last one.
// manual: the student asked, so an empty result is said; the look on focus stays quiet unless it finds something.
async function dfmFindReports(manual, pick) {
  if (dfmFindBusy) return;
  const p = PROJECT;
  dfmFindBusy = true; dfmFindAt = Date.now();
  if (manual) { dfmLooking = true; if (dfmVisible()) renderCenter(true); }
  let r = null;
  try { r = await api('/api/jlc/pickup', pick || {}, {soft: true}); } catch (err) { if (manual) dfmFail(err); }
  dfmFindBusy = false; dfmLooking = false;
  if (p !== PROJECT) return;
  if (!r || r.error) {
    if (manual && r) toast(r.error, null, {bad: true});
    if (dfmVisible()) renderCenter(true);
    return;
  }
  if (r.folder) dfmFolder = r.folder;
  const pending = JSON.stringify(dfmPending);
  const handled = new Set([...(r.pending || []), ...(r.found || []), ...(r.skipped || [])].map(x => x.name));
  if (pick) handled.add(pick.name);                  // asked about by name: answered, or gone
  // a report waits for its answer even when a later look no longer lists it (it is older than the report added meanwhile)
  dfmPending = (r.pending || []).concat(dfmPending.filter(x => !handled.has(x.name)));
  const found = r.found || [];
  if (found.length) {
    dfmAdopt(found);
    await refresh(true);
    toast(found.length === 1 ? `Found ${found[0].name}, added` : `Found ${found.length} reports, added`);
    return;
  }
  if (manual && !dfmPending.length) {
    const skipped = (r.skipped || []).find(s => !/already added/.test(s.reason));
    const older = r.older_files || [];
    if (!r.folder_exists) toast('Your Downloads folder was not found. Add the report from a file instead.', null, {bad: true});
    else if (skipped) toast(`${skipped.name}: ${skipped.reason}`);
    else if ((r.skipped || []).length) toast('That report is already added.');
    else if (older.length) toast(`No new JLCDFM report in Downloads. ${older.length === 1 ? 'An older one is' : 'Older ones are'} there.`,
      {label: 'Add the newest', onClick: () => dfmFindReports(true, {name: older[0].name})});
    else toast('No new JLCDFM report in Downloads yet.');
  }
  if (pending !== JSON.stringify(dfmPending) || manual) { if (dfmVisible()) renderCenter(true); }
}
function dfmLookOnFocus() {
  if (!dfmVisible() || document.hidden || Date.now() - dfmFindAt < DFM_FOCUS_MS) return;
  dfmFindReports(false);
}
addEventListener('focus', dfmLookOnFocus);
document.addEventListener('visibilitychange', dfmLookOnFocus);

onChange(t => t.classList.contains('check-stem-select') || t.id === 'check-stem-select', async e => {
  const kind = e.target.dataset.kind || 'pcb';
  if (kind === 'smt') curSmtCheckStem = e.target.value;
  else curPcbCheckStem = e.target.value;
  dfmOpen = '';
  renderCenter(true);
  return;
});
// a verdict, a fix or an evidence text: the triage row is changed and the table saved; no toast per change
onChange(t => t.closest && t.closest('[data-triage-field]'), async e => {
  const field = e.target.closest('[data-triage-field]');
  const stem = field.dataset.stem || dfmStemFor(field.dataset.kind);
  const idx = parseInt(field.dataset.idx, 10), name = field.dataset.triageField;
  const row = stem && triageMap[stem] && triageMap[stem][idx];
  if (!row || isNaN(idx) || row[name] === field.value) return;
  row[name] = field.value;
  if (name === 'verdict') {      // the counts in the header and the row's look follow the verdict at once; the select keeps the focus
    const again = `select[data-triage-field="verdict"][data-stem="${CSS.escape(stem)}"][data-idx="${idx}"]`;
    renderCenter(true);
    const n = $(again);
    if (n) n.focus({preventScroll: true});
    renderNav();
    await dfmSaveOrReload(stem);
    return;
  }
  if (await dfmSaveOrReload(stem)) dfmSaved(field);
});

/* ---------- a finding opens and closes in place: its fix and evidence; the row is a keyboard stop ---------- */
function dfmToggle(tr) {
  const stem = tr.dataset.stem, idx = parseInt(tr.dataset.idx, 10), key = stem + '|' + idx, was = dfmOpen === key;
  const body = tr.parentElement;
  body.querySelectorAll('tr.dfm-x').forEach(x => x.remove());
  body.querySelectorAll('tr.dfm-r.open').forEach(r => { r.classList.remove('open'); r.setAttribute('aria-expanded', 'false'); });
  dfmOpen = was ? '' : key;
  if (!was) {
    tr.classList.add('open');
    tr.setAttribute('aria-expanded', 'true');
    tr.insertAdjacentHTML('afterend', dfmDetailRow(stem, idx));
  }
}
document.addEventListener('click', e => {
  const tr = e.target.closest && e.target.closest('.dfm-tbl tr.dfm-r');
  if (tr && !e.target.closest('button, a, select, input, textarea, label')) dfmToggle(tr);
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && e.target.closest && e.target.closest('.dfm-tbl tr.dfm-x') && dfmOpen) {      // Esc inside an open finding closes it
    const open = e.target.closest('tbody').querySelector('tr.dfm-r.open');
    if (!open) return;
    e.preventDefault();
    if (e.target.blur) e.target.blur();                  // a text that was just typed is saved by its change event
    dfmToggle(open);
    open.focus();
    return;
  }
  const tr = e.target.closest && e.target.closest('.dfm-tbl tr.dfm-r');
  if (!tr || e.target !== tr) return;
  if (e.key === 'Escape' && dfmOpen && tr.classList.contains('open')) { e.preventDefault(); dfmToggle(tr); return; }
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); dfmToggle(tr); return; }
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
  const rows = [...tr.closest('tbody').querySelectorAll('tr.dfm-r')], next = rows[rows.indexOf(tr) + (e.key === 'ArrowDown' ? 1 : -1)];
  if (next) { e.preventDefault(); next.focus(); }
});

/* L03: JLC shows its DFM verdict only after a sign-in on its site, so the tool cannot fetch it. Said at the upload control, not in chat. */
function dfmSigninChip() {
  return {k: 'dfm:signin', type: 'info', tone: '', label: "JLC's own verdict needs your sign-in", title: "The tool cannot fetch JLC's DFM verdict",
    panel: "<div data-limit-refusal=\"L03\"><p><strong>JLC's own verdict needs your sign-in.</strong> The tool cannot fetch it. Upload the Gerbers on JLC's DFM page, sign in there, save the JLCDFM report as a PDF, then add that PDF here with Upload report.</p></div>"};
}
/* Everything this page has to say is in the notice area under its header (kit.js noticeArea): what to resolve before ordering (each list is a chip
   whose panel keeps the list and its buttons), the reports waiting to be told apart, the Gerber zip's problems, and the sign-in limit.
   The pin decisions are Outputs' (the chip links there); the zip button's own reason and the failures that replace a body stay where they happen. */
const dfmRowCount = h => (String(h).match(/<li class="unv-row"/g) || []).length;
function dfmSecChip(k, label, html, n) {
  return html ? {k: 'dfm:' + k, type: 'problem', tone: 'warn', label: `${label} (${n != null ? n : dfmRowCount(html)})`, title: label, panel: html} : null;
}
function dfmNotices() {
  const pend = dfmPendingHTML();
  const zip = dfmZipNoteHTML();
  const decisions = (S.bom || []).filter(l => l.pin_decision).length;
  return noticeArea('checks', [
    dfmSecChip('unv', 'Unverified parts', dfmUnverifiedHTML(), dfmUnverifiedCount()),
    dfmSecChip('stale', 'Outputs out of date', dfmStaleHTML()),
    dfmSecChip('gaps', 'Unfinished schematic', dfmGapsHTML()),
    dfmSecChip('placement', 'Placement', dfmPlacementHTML()),
    dfmSecChip('design', 'Design review', dfmDesignHTML()),
    pend ? {k: 'dfm:pending', type: 'problem', tone: 'warn', label: `${plural(dfmPending.length, 'report')} to sort: what does it cover?`, title: 'A report whose header does not say what it covers', panel: pend} : null,
    zip ? {k: 'dfm:zip', type: 'problem', tone: 'warn', label: 'Gerber zip: ' + (zip.n === 1 ? '1 problem' : zip.n + ' problems'), title: 'What is wrong with the Gerber zip', panel: zip.html} : null,
    decisions ? {k: 'dfm:pins', type: 'info', label: `${plural(decisions, 'pin decision')}: listed on Outputs`, title: 'The pins you checked and the risks you accepted are listed on the Outputs page', page: 'outputs'} : null,
    dfmSigninChip()]);
}
