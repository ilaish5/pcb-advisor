/* PCB Advisor UI - Outputs view: the files the tool wrote into the project's exports folder (OutJob, BOM, pick and place),
   and the actions that write them. The BOM export itself is the `export` act in bom.js (one handler, one toast).
   Names here start with out* because every ui/js file shares one global scope. */

const OUT_NEW_MS = 12000;                     // a file written this recently flashes once when it shows up
const OUT_OUTJOB = 'The output settings file (an Altium OutJob) makes Gerber RS-274X, NC drill, BOM, pick and place (CPL) and a schematic PDF.';

const outFlashed = new Set();                 // 'name|written' of the files that have flashed already

/* The manufacturing files (Altium's outputs, the Gerber zip) are refused by the server while the board has unrouted nets (or was never
   routed or checked) or the design is unfinished. Unverified or conflicting pins are a WARNING only (owner decision 24/11/2026): the page
   names the parts (stage 'outputs' pins_warning) and the files are made all the same. */
/* The one gate is the server's: stages[] 'outputs' is blocked exactly when store.manufacturing_block is not empty (unrouted nets, open pins,
   pins missing from the netlist, a draft). Its text lists everything at once; the open pins come with one "Mark all N as NC" and an "Ask the agent" each. */
function outGate() {
  const st = typeof stageOf === 'function' ? stageOf('outputs') : null;
  return st && st.gate && st.gate.blocked ? st.gate : null;
}
function outBoardOpen() {
  const st = typeof stageOf === 'function' ? stageOf('outputs') : null;
  return (st && st.board_open) || '';
}
function outBoardKind() {                       // "unfinished" (really open) or "accepted" (only what Make anyway passed)
  const st = typeof stageOf === 'function' ? stageOf('outputs') : null;
  return (st && st.board_open_kind) || 'unfinished';
}
/* "Made" for the wording of the gate: files of the gated kind exist (Gerber, drill, OutJob outputs or the zip). A BOM or CPL alone does not make
   "Not made yet" into "Not made again yet". */
const OUT_GATED_FILE = /\.(gbr|gbl|gtl|gbo|gto|gbs|gts|gbp|gtp|gko|gml|gm\d+|g\d+|gp\d+|drl|outjob)$|gerber.*\.zip$/i;
function outGatedMade() {
  return (S.exports || []).some(f => OUT_GATED_FILE.test(f.name || '')) || !!(typeof OUT_ALT !== 'undefined' && OUT_ALT && OUT_ALT.files);
}
function outBlockWhy() {       // in the page's words: with files of the gated kind made, "Not made again yet" (outWhyWords), the same as the notice says
  const g = outGate();
  return g ? outWhyWords(g.why) : '';
}
const OUT_RISKY = ['shell', 'thermal', 'duplicate'];      // pin_model.RISKY_KINDS: never swept up by "Mark all as NC"
function outGapItems(g) {
  const gaps = (g && g.gaps) || {};
  return [...(gaps.open || []).map(i => ({...i, gap: 'open'})), ...(gaps.unlisted || []).map(i => ({...i, gap: 'unlisted'})),
    ...(gaps.pads || []).map(i => ({...i, gap: 'pad'})), ...(gaps.nopad || []).map(i => ({...i, gap: 'nopad'}))];
}
// the pins one click may mark NC: not a pin naming no pad (nothing to mark), not a shell / exposed / duplicate pad (each is its own decision)
// nor a pin whose name says it has a function or that may be the other end of a one-pin net (i.keep, the server's reason): Ask the agent
const outBulkItems = g => outGapItems(g).filter(i => i.gap !== 'nopad' && !OUT_RISKY.includes(i.kind) && !i.keep);
const OUT_KIND = {
  shell: 'is a shell / mounting pad: connect it to GND or mark it no-connect',
  thermal: 'is an exposed pad or a tab: it almost certainly needs a net',
  duplicate: 'has the same function as a connected pad of this part: it almost certainly needs the same net',
};
function outGapRow(i) {
  const pin = `<span class="m">${esc(i.ref)}</span> ${i.gap === 'pad' || i.kind ? 'pad' : 'pin'} ${esc(i.num || i.name)}${i.name && i.num && i.name !== i.num ? ` (${esc(i.name)})` : ''}`;
  const ask = btn('Ask the agent', {kind: 'link', size: 'sm', act: 'nc-ask', ref: i.ref, num: i.num, pname: i.name, why: i.gap});
  if (i.gap === 'nopad') {
    const shown = namesList(i.pads || [], 12);
    return `<li>${pin}${i.net ? ` on net ${esc(i.net)}` : ''} is in the netlist, but footprint ${esc(i.footprint)} has no such pad (its pads: ${esc(shown)}) ${ask}</li>`;
  }
  const what = OUT_KIND[i.kind] || (i.gap === 'open' ? 'has no net and is not marked NC' : i.gap === 'unlisted' ? 'is in the library symbol but missing from the netlist' : 'is on the footprint but in no net');
  const net = i.suggest_net || '';
  const conn = net && i.wirable !== false ? btn(`Connect to ${net}`, {kind: 'link', size: 'sm', act: 'net-set-one', sh: i.sheet, ref: i.ref, num: i.num, net, title: `Puts ${i.ref} pad ${i.num || i.name} on ${net}`}) + ' ' : '';
  const why = i.wirable === false ? ' The library symbol has no pin for it, so it cannot be wired: pick another LCSC code if it needs a net.' : '';
  return `<li>${pin} ${what}.${why} ${conn}` +
    btn('Mark NC', {kind: 'link', size: 'sm', act: 'nc-mark-one', sh: i.sheet, ref: i.ref, num: i.num, title: 'Marks just this pin no-connect'}) + ' ' + ask + '</li>';
}
const ncItem = i => ({sheet: i.sheet, ref: i.ref, num: i.num});
/* The agent's NC proposal: pins it wants NC, held until the student approves. One click for the whole list; untick a pin to leave it out. */
function outNcProposal(g) {
  const items = (g && g.nc_proposal) || (typeof S !== 'undefined' && S.nc_proposal) || [];
  if (!items.length) return '';
  const rows = items.map(i => `<li><label><input type="checkbox" checked data-nc-sheet="${esc(i.sheet)}" data-nc-ref="${esc(i.ref)}" data-nc-num="${esc(i.num)}"> ` +
    `<span class="m">${esc(i.ref)}</span> pin ${esc(i.num || i.name)}${i.name && i.name !== i.num ? ` (${esc(i.name)})` : ''}</label></li>`).join('');
  const text = `The agent proposes marking ${items.length} ${items.length === 1 ? 'pin' : 'pins'} no-connect (NC). Untick any that should be wired.`;
  const acts = btn(`Approve ${items.length === 1 ? 'the NC mark' : 'all ' + items.length}`, {kind: 'line', size: 'sm', act: 'nc-approve', title: 'Marks the ticked pins NC in one go'}) +
    btn('Dismiss', {kind: 'link', size: 'sm', act: 'nc-dismiss'});
  return `<div data-nc-prop="1">${banner({tone: 'info', html: `${esc(text)}<ul>${rows}</ul>`, actions: acts})}</div>`;
}
const OUT_GATE_PAGE = {sch: 'Open Schematic', pcb: 'Open Layout', checks: 'Open DFM'};
/* the pins warning (never a block): the parts whose pins nobody checked or that differ from the datasheet, named by the server */
function outPinsWarn() {
  const st = typeof stageOf === 'function' ? stageOf('outputs') : null;
  // the server's lead "(the outputs are still made)" means "this warning does not stop the outputs": say that, also where none were made
  // one sentence: while the gate refuses the files the warning must not also say they are made (doc#12)
  return ((st && st.pins_warning) || '').replace(/^Warning \(the outputs are still made\):/, outBlockWhy() ? 'Warning:' : 'Warning (this does not stop the outputs):');
}
function outPinsChip() {       // never a block: a chip with the server's words and the buttons in its panel
  const w = outPinsWarn();
  if (!w) return null;
  const acts = (typeof pinsConfirmAllBtn === 'function' ? pinsConfirmAllBtn() : '') + btn('Open DFM', {kind: 'link', page: 'checks'});
  return {k: 'out:pins', type: 'problem', tone: 'warn', label: outBlockWhy() ? 'Pins not checked' : 'Pins not checked (the outputs are still made)', title: w, panel: `<div data-pins-warn="1"><p>${esc(w)}</p><div class="acts">${acts}</div></div>`};
}
/* "Before you order": every open count the server read back (stage 'outputs' readiness), each with a link. No evidence is never "0 open":
   a check that was not run, is stale or was read in part is listed as such, and the dot in the nav is green only when this card has nothing open. */
function outReady() {
  const st = typeof stageOf === 'function' ? stageOf('outputs') : null;
  return st && st.readiness ? st.readiness : null;
}
/* "0 open conditions" is a claim about a measured board only when there are confirmed requirements AND the board was measured. With none
   recorded, or no board check, say that: never "every requirement is met". */
function outNoConditionsText(r, drc) {
  const n = r && r.requirement_total;
  if (n === 0) return 'No requirement conditions are set yet: nothing to measure on the board.';
  if (typeof n !== 'number' || (drc && drc.state === 'not_checked')) return 'Requirement conditions: not measured yet. The board has not been checked.';
  return `0 open conditions: all ${n} confirmed requirement${n === 1 ? ' is' : 's are'} met on the measured board.`;
}
function outReadyCard(inPanel) {
  const r = outReady();
  if (!r) return '';
  const item = id => (r.items || []).find(i => i.id === id);
  const drc = r.drc || {}, bc = drc.by_class || {};
  const unknown = item('unknown');
  const drcText = !drc.state
    ? `DRC: not checked. ${esc(unknown ? unknown.why || '' : 'The server sent no board check state.')}`
    : drc.state !== 'checked'
    ? `DRC: the board check is ${esc(String(drc.state).replace('_', ' '))}. ${esc(drc.why || '')}`
    : `DRC: ${drc.not_routed > 0 ? `${drc.not_routed} not routed yet (press Route board) · ` : ''}${(bc['JLC-reject'] || 0) + (bc.unclassified || 0)} to fix · ${bc['JLC-accept'] || 0} OK at JLC · ${bc.cosmetic || 0} cosmetic${/in all/.test(drc.scope || '') ? '' : ` (${drc.total} violation${drc.total === 1 ? '' : 's'} in all)`}. ${esc(drc.scope || '')}`;       // the same words and numbers as the board-check chip on Layout and Rules
  const row = (open, html, link, cls) => `<li class="${cls || (open ? 'warn' : 'ok')}"><span class="out-rd-t">${html}</span> <span class="out-rd-acts">${link}</span></li>`;
  const pins = item('unverified_parts'), conds = item('open_conditions'), nopn = item('no_supplier_pn');
  // C40: every BOM line with no supplier part number is an open order check (the JLC BOM csv has an empty LCSC Part # for it), with its own action
  const nopnRow = nopn ? row(true, `${nopn.count} BOM line${nopn.count === 1 ? '' : 's'} without a supplier part number: ${esc((nopn.lines || []).slice(0, 12).join(', '))}. JLC cannot match ${nopn.count === 1 ? 'it' : 'them'} to a part.`,
    (nopn.lines || []).slice(0, 6).map(k => (((typeof lineByKey === 'function' && lineByKey(k)) || {}).mpn ? btn(`Find the LCSC code for ${k}`, {kind: 'link', size: 'sm', act: 'bom-find-lcsc', line: k, title: 'The line has a part number but no supplier code. Ask the agent for the LCSC code of that same part. You approve it as usual.'}) : btn(`Find a part for ${k}`, {kind: 'link', size: 'sm', act: 'bom-find-mpn', line: k, title: 'Ask the agent to propose a part number for this line. You approve it as usual.'}))).join(' ') + ' ' + btn('Open BOM', {kind: 'link', size: 'sm', page: 'bom'})) : '';
  const unch = item('route_unchecked');       // the check cannot say whether every net is routed: never a pass; Make anyway is recorded as "not checked"
  const rej = bc['JLC-reject'] || 0;       // listed rejects count whatever the state of the report (a partial read still shows them)
  const anyway = (rej ? ' ' + btn(outAnywayLabel('reject', rej), {kind: 'link', size: 'sm', act: 'out-make-anyway', what: 'reject', title: 'Makes the files once with these rejects open and lists them in the order manifest'}) : '')
    + (unch && !unch.made_anyway ? ' ' + btn(outAnywayLabel('unchecked'), {kind: 'link', size: 'sm', act: 'out-make-anyway', what: 'unchecked', title: 'Makes the files once; routing stays "not checked" in every record'}) : '');
  return `<section class="out-ready" data-ready="1">${inPanel ? '' : '<h3>Before you order</h3>'}<ul>` +
    (unknown ? row(true, `${esc(unknown.label || 'Readiness could not be worked out')}: ${esc(unknown.why || '')}`, btn('Open DFM', {kind: 'link', size: 'sm', page: 'checks'})) : '') +
    row(!drc.state || !!(item('drc_state') || item('drc_reject') || item('drc_unclassified') || item('drc_cosmetic') || item('not_routed') || unch), drcText + (unch ? ` Not checked: ${esc(unch.why)}${unch.made_anyway ? ' (the files were made anyway)' : ''}.` : ''), btn('Open Layout', {kind: 'link', size: 'sm', page: 'pcb'}) + anyway.trim()) +
    nopnRow +
    row(!!pins || !!unknown, pins ? `Waiting on DFM: ${pins.count} unverified part${pins.count === 1 ? '' : 's'}: pins not checked against a datasheet (${esc(pins.why)}).` : unknown ? `Unverified parts: not checked. ${esc(unknown.why || '')}` : '0 unverified parts: every part is checked, accepted or has no pins to check.', btn('Open DFM', {kind: 'link', size: 'sm', page: 'checks'}), pins ? 'note' : '') +
    row(!!conds || !!unknown, conds && conds.state === 'not_checked' ? `Open conditions not checked: ${esc(conds.why)}.` : conds ? `${conds.count} open condition${conds.count === 1 ? '' : 's'}: requirements not met or not measured on this board (${esc(conds.why)}).` : unknown ? `Open conditions: not checked. ${esc(unknown.why || '')}` : outNoConditionsText(r, drc), btn('Open Layout', {kind: 'link', size: 'sm', page: 'pcb'})) +
    `</ul></section>`;
}
function outReadyChip() {       // every open count the server read back, in one chip: its panel keeps the whole list (DRC, unverified parts, open conditions)
  const h = outReadyCard(true);
  if (!h) return null;
  const n = (h.match(/<li class="warn"/g) || []).length;
  return {k: 'out:ready', type: 'check', tone: n ? 'warn' : 'ok', label: n ? `Before you order: ${n} check${n === 1 ? '' : 's'} open` : 'Before you order: no checks open', title: 'The checks to settle before ordering', panel: h};
}
/* What the Make anyway button does, in words: it makes the files for a board JLC will not take. The reasons are the gate's own (board_open). */
function outAnywayLabel(what, n) {
  if (what === 'unchecked') return 'Make files although routing was not checked (JLC may reject the board)';
  return `Make files for an unfinished board (JLC will reject it: ${outBoardOpen() || plural(n, 'DRC item') + ' it rejects'})`;
}
/* MADE-ANYWAY BEGIN */
/* What Make anyway covers, in words, from the record the server read back (readiness.made_anyway): the issues accepted, nothing else. */
function outAnywayWords(ma) {
  if (!ma) return '';
  const parts = [];
  const rj = ma.reject;
  if (rj) {
    const rules = Object.keys(rj.open_by_rule || {}).map(k => `${k} ${rj.open_by_rule[k]}`).join(', ');
    parts.push(`${rj.count} JLC-reject item${rj.count === 1 ? '' : 's'} accepted${rules ? ' (' + rules + ')' : ''}`);
  }
  if (ma.unchecked) parts.push(`routing completeness not checked${ma.unchecked.reason ? ' (' + ma.unchecked.reason + ')' : ''}`);
  return parts.join('; ');
}
/* MADE-ANYWAY END */
onAct('out-make-anyway', async (el, d) => {
  const open = outBoardOpen();
  const r = await api('/api/outputs/make-anyway', {kind: (d && d.what) || 'reject'}, {soft: true});
  toast(r && !r.error ? 'Okay: the files will be made for an unfinished board' + (open ? ' (' + open + ')' : '') + (d && d.what === 'unchecked' ? '. JLC may reject it' : '. JLC will reject it') + (r.unchecked ? '; routing stays "not checked" in the order note and manifest' : '') + '. Press Generate outputs.' : ((r && r.error) || "Couldn't record it."), null, r && !r.error ? {} : {bad: true});
  if (r && !r.error) { try { await refresh(true); } catch (err) { /* the toast already said it */ } }
});
/* The server's refusal starts "Not made yet:". Once files are in the list (made before, maybe out of date) that is not true: it says
   "Not made again yet:". The words are the page's; the server's text (and its tests) stay as they are. */
function outWhyWords(why) {
  const made = outGatedMade();
  // E2E 21/12 (c): the one Next is the header's (the server's now[0]); a gate text's own "Next: press Route board, ..." is a second one and is not said
  const clean = String(why).replace(/;\s*open nets:\s*Constraint:?(?=\s*\.)/, '').replace(/\s*Next:\s[^\n]*$/, '');       // "open nets: Constraint:." names no net: an empty internal name is not said
  return made ? clean.replace(/^Not made yet:/, 'Not made again yet:') : clean;
}
/* The gate as a chip of the notice area. On Outputs it is this page's own problem (why the files are not made); on the Schematic page only what the
   schematic itself can act on (pins to decide) is shown: a gate that belongs to Layout or DFM is that page's, not a chip here. */
const OUT_WAITS = {sch: 'the schematic', pcb: 'the board (route and check it)', checks: 'the DFM check'};
function outBlockNote(where) {
  const g = outGate();
  if (!g) return null;
  // a board that was never placed, routed or checked is "not started", not an error: neutral on Outputs, and nothing at all on the Schematic page
  if (g.quiet) return where === 'sch' ? null : {k: 'out:gate', type: 'info', tone: '', label: 'Not started yet', title: 'The board has not been placed, routed or checked',
    panel: '<p>Not started yet: the board has not been placed, routed or checked. The manufacturing files are made once it is routed and checked.</p>'};
  const why = where === 'sch' && g.board_started === false ? g.design : g.why;      // on the Schematic page only the design's own blockers count, not the board that is not there yet
  if (!why) return null;
  const items = outGapItems(g), bulk = outBulkItems(g);
  const pageBtn = btn(OUT_GATE_PAGE[g.page] || OUT_GATE_PAGE.checks, {kind: 'link', page: OUT_GATE_PAGE[g.page] ? g.page : 'checks'});
  const anyway = g.unchecked ? btn(outAnywayLabel('unchecked'), {kind: 'line', size: 'sm', act: 'out-make-anyway', what: 'unchecked', title: 'Routing is marked "not checked" in the order note and manifest'}) : '';
  const rejBtn = g.reject ? btn(outAnywayLabel('reject', g.reject), {kind: 'line', size: 'sm', act: 'out-make-anyway', what: 'reject', title: 'Makes the files once with these rejects open and lists them in the order manifest'}) : '';
  const acts = pageBtn + rejBtn + anyway + outNcActs(bulk, items.filter(i => i.keep).length);
  const list = items.length ? `<details class="pv-more"><summary>Show the ${items.length} ${items.length === 1 ? 'pin' : 'pins'}</summary><ul>${items.map(outGapRow).join('')}</ul></details>` : '';
  const panel = `<p>${esc(outWhyWords(why))}</p>${list}<div class="acts">${acts}</div>`;
  if (where === 'sch') {
    const mine = items.length || bulk.length || g.page === 'sch';
    return mine ? {k: 'sch:gate', now: 'stage:outputs', type: 'problem', tone: 'warn', label: items.length ? `Outputs wait: ${plural(items.length, 'pin')} to decide` : 'Outputs wait for the schematic', title: outWhyWords(why), panel} : null;
  }
  const made = outGatedMade();
  const did = outAnywayWords((outReady() || {}).made_anyway);       // Make anyway was pressed: say what it covers, then what the files still wait for
  const waits = g.reject ? `${plural(g.reject, 'DRC item')} JLC would reject` : items.length ? `${plural(items.length, 'open pin')} to decide` : `waiting for ${OUT_WAITS[g.page] || OUT_WAITS.checks}`;       // C47: the cause by name, the words of the Now
  const head = did ? `Make anyway accepts: ${did}. Outputs not made yet: ${waits}` : `${made ? 'Not made again yet' : 'Not made yet'}: ${waits}`;
  return {k: 'out:gate', now: 'stage:outputs', type: 'problem', tone: 'warn', label: head, title: outWhyWords(why), panel: did ? `<p>Make anyway covers: ${esc(did)}.</p>` + panel : panel};
}
/* N6 (C21): the bulk NC button says when no datasheet backs it, and the safe way out is one click beside it: the agent checks each pin against the datasheet. */
function outNcActs(bulk, kept) {
  const ask = btn('Ask the agent to check each pin against the datasheet', {kind: 'line', size: 'sm', act: 'nc-ask-ds', title: 'The agent reads the datasheet for each open pin and proposes its net or NC; nothing is marked without your approval'});
  if (!bulk.length) return kept ? ask : '';       // pins that have a function (or may be a net's other end) are never marked in bulk: the agent's way stays
  const lineOf = i => (S.bom || []).find(b => (b.refs || []).includes(i.ref));
  const missing = new Set(bulk.filter(i => !(lineOf(i) && lineOf(i).datasheet)).map(i => i.ref)).size;
  return btn(`Mark all ${bulk.length} as NC${missing ? ` (no datasheet for ${missing})` : ''}`, {kind: 'line', size: 'sm', act: 'nc-mark-all',
    title: (missing ? 'No datasheet backs the NC decision for ' + plural(missing, 'part') + ' here. ' : '') + 'Marks these pins no-connect in the netlist (a No ERC cross when drawn). Shell, exposed and duplicate pads are not in it: decide each one' + (kept ? `; nor are the ${kept} pins whose name says they have a function (or that may be the other end of a net): ask the agent about those` : '') + '. Connect any pin that is not meant to be NC first.'}) + ask;
}
function outNcChip() {       // the agent's NC proposal waits for the student's approval: a chip, its card (tick, Approve, Dismiss) in the panel
  const g = outGate();
  const n = ((g && g.nc_proposal) || (typeof S !== 'undefined' && S.nc_proposal) || []).length;
  return n ? {k: 'out:nc', type: 'problem', tone: 'warn', label: `The agent proposes ${plural(n, 'NC pin')}`, title: 'Approve or dismiss the proposal', panel: outNcProposal(g)} : null;
}
function outRisksChip() {       // the pin decisions the student made (Checked by you, Accepted risks): kept where the files are made, one info chip
  const h = typeof pinRisksHTML === 'function' ? pinRisksHTML() : '';
  if (!h) return null;
  const n = (S.bom || []).filter(l => l.pin_decision).length;
  return {k: 'out:risks', type: 'info', tone: '', label: n ? `Pin decisions: ${n}` : 'Pin decisions', title: 'The pins you checked against a datasheet and the risks you accepted', panel: h};
}
function outCplChip() {       // the CPL centre-gap findings: they stay until the CPL is made again (the server drops them when the file no longer matches)
  const st = typeof stageOf === 'function' ? stageOf('outputs') : null;
  const fl = (st && st.cpl_flags) || [];
  if (!fl.length) return null;
  return {k: 'out:cpl', type: 'problem', tone: 'warn', label: `Pick and place: check ${plural(fl.length, 'part')} in JLC's preview`, title: fl.join(' '),
    panel: `<ul>${fl.map(t => `<li>${esc(t)}</li>`).join('')}</ul><p>Fix the parts in Altium and export the pick and place file again, or check them in JLC's placement preview.</p>`};
}
function outAltChip(files) {       // the last run's note (the zip was written / failed); once a file is out of date it would contradict "Out of date"
  return outAltNote && !outOld(files || []).length ? {k: 'out:alt', type: 'check', tone: outAltNote.bad ? 'bad' : 'ok', label: outAltNote.text, title: outAltNote.text} : null;
}
function outNotices(files) {
  return pvPageNotices('outputs', [outBlockNote(), outNcChip(), outPinsChip(), outReadyChip(), outCplChip(), outAltChip(files), outRisksChip()]);
}
async function outNcPost(path, items, said, bulk) {
  const r = await api(path, items ? {items, ...(bulk ? {bulk: true} : {})} : {}, {soft: true});
  if (!r || r.error) { toast((r && r.error) || "Couldn't mark the pins NC.", null, {bad: true}); return; }
  toast(said(r));
  await refresh(true);
}
const outMarked = r => `Marked ${r.marked} ${r.marked === 1 ? 'pin' : 'pins'} NC` + ((r.kept || []).length ? `; ${r.kept.length} left open for you or the agent (they have a function)` : '');
onAct('nc-mark-all', () => outNcPost('/api/nc/mark', outBulkItems(outGate()).map(ncItem), outMarked, true));     // exactly the pins the button counts
onAct('net-set-one', async (el, d) => {      // a shell pad to GND, a duplicate pad to its twin's net
  const r = await api('/api/nc/mark', {items: [{sheet: d.sh, ref: d.ref, num: d.num}], net: d.net}, {soft: true});
  if (!r || r.error) { toast((r && r.error) || "Couldn't set the net.", null, {bad: true}); return; }
  toast(`${d.ref} pad ${d.num} is on ${d.net}`);
  await refresh(true);
});
onAct('nc-mark-one', (el, d) => outNcPost('/api/nc/mark', [{sheet: d.sh, ref: d.ref, num: d.num}], outMarked));
onAct('nc-approve', el => {
  const box = el.closest('[data-nc-prop]');
  const items = [...box.querySelectorAll('input[data-nc-ref]:checked')].map(c => ({sheet: c.dataset.ncSheet, ref: c.dataset.ncRef, num: c.dataset.ncNum}));
  return outNcPost('/api/nc/approve', items, r => r.marked ? outMarked(r) : 'No pin was ticked: the proposal is dropped');
});
onAct('nc-dismiss', () => outNcPost('/api/nc/dismiss', null, () => 'Dropped the NC proposal'));
onAct('nc-ask-ds', () => {
  const refs = [...new Set(outBulkItems(outGate()).map(i => i.ref))];
  if (typeof showChat === 'function') showChat();
  setView('chat');
  send(`Check each open pin of ${refs.join(', ')} against its datasheet: say which net it belongs to or whether it is NC, with the datasheet page. If a datasheet is missing, say so and do not guess. Propose the result as an NC proposal card for me to approve.`, {ctx: null, generated: true});
});
onAct('nc-ask', (el, d) => {
  const what = d.why === 'open' ? 'has no net and is not marked NC' : d.why === 'nopad' ? 'is in the netlist but is not a pad of the footprint' : d.why === 'pad' ? 'is a pad of the footprint with no net' : 'is in the library symbol but missing from the netlist';
  askAbout({kind: 'part', id: d.ref, label: d.ref, text: `Pin ${d.num || d.pname} (${d.pname || ''}) of ${d.ref} ${what}. Which net does it belong to, or should it be NC? If NC, propose the NC list for all such pins in one go.`});
});

function outSize(n) {                         // 7467 -> "7.3 KB"
  n = Number(n) || 0;
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(n < 10240 ? 1 : 0)} KB`;
  return `${(n / 1048576).toFixed(1)} MB`;
}
function outAgo(iso) {                        // "just now", "5 min ago", "2 h ago", "3 days ago", then the date
  const t = new Date(iso).getTime();
  if (isNaN(t)) return '';
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 45) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  if (s < 7 * 86400) return `${Math.round(s / 86400)} days ago`;
  return whenText(new Date(t).toISOString());
}
const outFull = iso => (iso || '').replace('T', ' ').slice(0, 16);
const outUrl = name => `/api/export/${encodeURIComponent(name)}?${q()}`;
// Lineage (scripts/lineage.py): whether each file still matches what it was made from.
const OUT_LIN = {fresh: ['Current', 'ok'], stale: ['Out of date', 'warn'], edited: ['Edited by hand', 'bad']};
const outOld = files => files.filter(f => f.lineage && (f.lineage.status === 'stale' || f.lineage.status === 'edited'));
function outLineage(f) {
  const l = f.lineage;
  // the manufacturing files carry the board's own state whatever their lineage says (out of date, or no record at all): JLC sees the board, not the stamp
  const gated = OUT_GATED_FILE.test(f.name || '') && outBoardOpen() && outBoardKind() !== 'accepted';
  if (gated && !(l && OUT_LIN[l.status])) return tag('Board unfinished: JLC may reject it', 'warn', outBoardOpen());
  if (!l || !OUT_LIN[l.status]) return '';
  const [text, tone] = OUT_LIN[l.status];
  const made = l.written ? `Made ${outFull(l.written)}${l.tool ? ' by ' + l.tool : ''}${l.version ? ' (version ' + l.version + ')' : ''}.` : '';
  const why = (l.reasons || []).join('; ');
  const t = tag(text, tone, [made, why].filter(Boolean).join(' ') || (l.status === 'fresh' ? 'Matches the design it was made from' : ''));
  // "Current" only says the file matches the design; while the server's gate is closed the board itself is not finished (not routed or checked)
  const open = l.status === 'fresh' || gated ? outBoardOpen() : '';       // the board's own state from the server, whatever the gate page or a Make anyway says
  if (!open) return t;
  if (l.status === 'fresh' && outBoardKind() !== 'accepted') return tag(gated ? 'Board unfinished: JLC may reject it' : 'Board unfinished', 'warn', open);   // live 20/12: never a green "Current" beside it
  return t + ' ' + (outBoardKind() === 'accepted' ? tag('Made with accepted risks', '', open) : tag(gated ? 'Board unfinished: JLC may reject it' : 'Board unfinished', 'warn', open));
}

/* ---------- Make again: rerun the exporter that made a stale or edited file (the lineage record's `tool`) ---------- */
const OUT_REMAKE_NO = {
  export_bom: 'a BOM export', export_cpl: 'the pick and place export', outjob: 'the OutJob generator',
  export_library: 'the library package export', gerber_zip: 'the Gerber zip',
};
const outAltiumLinked = () => !!(ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file);
// What "Make again" does for one file: {kind: 'api' | 'altium' | 'none', label, why, edited}. Pure: only reads the lineage row.
function outRemakePlan(f) {
  const l = f && f.lineage;
  if (!l || (l.status !== 'stale' && l.status !== 'edited')) return {kind: 'none', label: '', why: '', edited: false};
  const edited = l.status === 'edited', tool = l.tool || '';
  if (tool === 'gerber_zip') {       // the zip is built from Altium's Gerbers: when the board was saved after them, Altium must write them again
    if (l.needs_generate)
      return {kind: 'altium', label: 'Generate in Altium', edited,      // short: the row keeps its Download button whole at 1366 px
        why: 'The board was saved after these Gerbers were generated. Altium writes the Gerbers; then the zip is made again.'};
    return {kind: 'api', label: 'Make again', why: 'Zips the newest Gerber and NC drill set of the linked Altium project again.', edited};
  }
  if (tool === 'export_bom' && !/_BOM_([a-z0-9]+)\.csv$/i.test(f.name || ''))
    return {kind: 'none', label: '', why: `Can't tell which BOM format ${f.name} is. Export it from the Export menu.`, edited};
  if (OUT_REMAKE_NO[tool]) return {kind: 'api', label: 'Make again', why: 'Runs the same export again.', edited};
  return {kind: 'none', label: '', why: tool ? `Made by "${tool}", which this view can't run again.` : 'No record of what made this file.', edited};
}
function outRemakeBlock(f) {
  const tool = (f && f.lineage && f.lineage.tool) || '';
  return tool === 'export_bom' ? exportBomWhy() : tool === 'export_cpl' ? exportCplWhy() : outBlockWhy();
}
function outRemakeBtn(f) {
  const p = outRemakePlan(f);
  if (p.kind === 'none') return p.why ? `<span class="out-remake-why muted" title="${esc(p.why)}">No Make again</span>` : '';
  const altium = p.kind === 'altium', block = outRemakeBlock(f);       // ONE rule per file kind: BOM / CPL rows read the Export menu's gate (bom.js), the rest the header's
  const title = block || (altium && !outAltiumLinked() ? 'Link an Altium project in Settings first: Altium has to write the Gerbers.' : p.why);
  return btn(block ? 'Make again' : p.label, {kind: 'line', size: 'sm', act: 'remake', name: f.name, title, disabled: (altium && !outAltiumLinked()) || !!block || !!pvBusy, cls: 'out-remake'});
}
// An in-page confirm dialog, not the browser one: resolves true on the confirm button, false on Cancel or Esc.
function outConfirm({title, body, confirm}) {
  return new Promise(resolve => {
    const dlg = document.createElement('dialog');
    dlg.className = 'dlg';
    dlg.setAttribute('aria-labelledby', 'dlg-title');
    dlg.innerHTML = `<form method="dialog"><h2 id="dlg-title">${esc(title)}</h2><p>${esc(body)}</p>
      <div class="acts"><button type="button" class="btn" data-cancel>Cancel</button><button type="submit" class="btn pri" value="ok">${esc(confirm || 'OK')}</button></div></form>`;
    dlg.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel'));
    dlg.addEventListener('close', () => { const ok = dlg.returnValue === 'ok'; dlg.remove(); resolve(ok); });
    document.body.appendChild(dlg);
    dlg.showModal();
  });
}
const OUT_EDITED_ASK = 'This file was edited by hand; making it again replaces your edits.';
async function outRunExporter(f) {         // one api exporter; returns true when it wrote the file
  const tool = (f.lineage && f.lineage.tool) || '';
  if (tool === 'export_bom') {
    const m = /_BOM_([a-z0-9]+)\.csv$/i.exec(f.name);
    await api('/api/skill', {name: 'export_bom', args: [m[1]]});
  } else if (tool === 'export_cpl') {
    const r = await api('/api/cpl/export', {});
    ((r && r.warnings) || []).forEach(w => toast(w, null, {bad: true}));
  }
  else if (tool === 'outjob') await api('/api/outjob/generate', {filename: f.name});
  else if (tool === 'export_library') await api('/api/library/export', {});
  else if (tool === 'gerber_zip') {
    const r = await outMakeZip();
    if (!r) { toast(outZipErr || "Couldn't make the Gerber zip.", null, {bad: true}); return false; }
    outAltNote = {text: `Gerber zip written, ${r.files.length} files.`, bad: false};
  } else return false;
  return true;
}
async function outRunAltium() {            // Altium writes the Gerbers; true when it did. The same step button as the header's: live list, Stop, one answer
  if (pvBusy) return false;
  await pvRunStep('outputs');
  const n = pvNote.outputs;
  return !!n && n.kind !== 'bad' && !n.stopped;      // stopped: Altium made nothing, so nothing is packed again
}
let outRemaking = false;
async function outRemake(files) {          // files: the lineage rows to make again, in order; one confirm for the edited ones
  if (outRemaking || !files.length) return;
  const plans = files.map(f => [f, outRemakePlan(f)]).filter(([, p]) => p.kind !== 'none');
  const edited = plans.filter(([, p]) => p.edited).map(([f]) => f.name);
  if (edited.length && !await outConfirm({title: 'Replace your edits?', confirm: 'Make again',
      body: edited.length === 1 ? OUT_EDITED_ASK : `${OUT_EDITED_ASK} (${edited.join(', ')})`})) return;
  outRemaking = true;
  let done = 0;
  try {
    let altium = false;
    for (const [f, p] of plans) {
      if (p.kind === 'altium') { altium = altium || outAltiumLinked(); continue; }
      if (await outRunExporter(f)) done++;
    }
    if (altium && await outRunAltium()) {  // then the zip, which is what the student asked for
      for (const [f, p] of plans) if (p.kind === 'altium' && await outRunExporter(f)) done++;
    } else if (plans.some(([, p]) => p.kind === 'altium') && !altium) toast('Link an Altium project first: Altium has to write the Gerbers.', null, {bad: true});
  } finally { outRemaking = false; }
  await refresh(true);                   // the lineage is read again, so the tag clears
  if (done) toast(done === 1 ? 'Made again' : `Made ${done} files again`);
}

function outLinked() {       // only when an Altium project is linked; the link is read once, then the view redraws
  if (!ALTIUM_DATA && !ALTIUM_ERR && typeof loadAltium === 'function') loadAltium().then(() => { if (ALTIUM_DATA && ALTIUM_DATA.linked) renderCenter(true); });
  return !!(ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file);
}
/* The automatic route is the primary one: Altium writes the files (a step button with the live list and Stop). Without a linked Altium
   project the manual route (the OutJob to copy) stays primary. While the server's gate is closed (an unrouted board, an unfinished design) the
   generate button is held back, with the reason; unverified pins do not hold it. */
function outAltiumBtn(primary) {
  if (!outLinked()) return '';
  const why = outBlockWhy();
  return pvStepBtn('outputs', {kind: primary ? 'pri' : 'line', disabled: !!why, title: why || undefined});
}
const outOutjobBtn = primary => btn('Make the output settings file', {kind: primary && !outBlockWhy() ? 'pri' : 'line', act: 'gen-outjob', title: OUT_OUTJOB + ' With a linked Altium project it is saved into that folder; without one you download it.'});
function outHeader(files, hasAlt) {
  if (!files.length && !hasAlt) return viewHeader({title: 'Outputs'});
  const linked = outLinked();
  const actions = (linked ? outOutjobBtn(false) + outJlcZipBtn() : '') + menu({label: 'Export', iconAfter: 'chev'}, outExportItems());
  const primary = linked ? outAltiumBtn(true) : outOutjobBtn(true);
  const old = outOld(files).length;
  let meta = metaLine([...(files.length ? [{n: files.length, label: files.length === 1 ? 'file' : 'files'}, {label: 'in exports/', always: true, title: 'The exports folder of this project'}] : []),
    {n: old, label: 'out of date', tone: 'warn', title: 'Made from a design that has changed since, or edited by hand: export again before ordering'}]);
  return viewHeader({title: 'Outputs', meta, actions, primary});
}
/* C41: ONE download for JLC: the Gerbers, the drill, the BOM and the CPL in one zip. The files Altium wrote stay "In Altium's outputs folder"; this is the way to take them. */
const outJlcZipBtn = () => btn('Download for JLC (zip)', {kind: 'line', act: 'jlc-order-zip', disabled: !!outBlockWhy(), title: outBlockWhy() || 'One zip with the Gerbers, the drill file, the BOM and the pick and place file, as JLC wants them'});
const outExportItems = () => [       // BOM and CPL items: bom.js's one renderer and rule; the Gerber zip reads the header's gate (outBlockWhy)
  {label: 'Download for JLC (zip)', hint: 'Gerber, drill, BOM, CPL', act: 'jlc-order-zip', disabled: !!outBlockWhy(), why: outBlockWhy()},
  ...exportBomItems(),
  exportCplItem(),
  {label: 'Gerber zip for JLC', hint: outBlockWhy() ? 'blocked' : 'from Altium', act: 'gen-gerber-zip', disabled: !!outBlockWhy(), why: outBlockWhy()},
];
function outRow(f, showTimes, showLin) {
  const at = f.modified, key = f.name + '|' + at;          // the state lists each file with its size and when it was written (ISO)
  const fresh = !!at && !outFlashed.has(key) && Date.now() - new Date(at).getTime() < OUT_NEW_MS;
  if (at) outFlashed.add(key);
  return `<tr data-file="${esc(f.name)}"${fresh ? ' class="flash"' : ''}>
    <td class="out-n"><button type="button" class="out-open" data-act="view-export" data-name="${esc(f.name)}" title="Open ${esc(f.name)} beside this sheet">${esc(f.name)}</button>${f.zip_stale && !showLin ? ' ' + tag('Out of date', 'warn', f.zip_stale) : ''}</td>
    ${showTimes ? `<td class="muted c-mod" title="${esc(outFull(at))}">${at ? `<time datetime="${esc(at)}" data-ago>${esc(outAgo(at))}</time>` : ''}</td>` : ''}
    ${showLin ? `<td class="c-lin">${f.zip_stale ? tag('Out of date', 'warn', f.zip_stale) : outLineage(f)}</td>` : ''}
    <td class="num">${esc(outSize(f.size))}</td>
    <td><div class="row-acts">${typeof GERBER_FILE !== 'undefined' && GERBER_FILE.test(f.name || '') ? btn('View', {kind: 'line', size: 'sm', act: 'gerber-view', name: f.name, title: 'Look at this Gerber layer in the app (basic viewer)'}) : ''}${showLin ? outRemakeBtn(f) : ''}<a class="btn line sm out-dl" href="${esc(outUrl(f.name))}" download="${esc(f.name)}" title="Download ${esc(f.name)}" aria-label="Download ${esc(f.name)}">${icon('download')}<span>Download</span></a></div></td></tr>`;
}
/* ---------- what Altium wrote into its own outputs folder ("Project Outputs for ..."), read from the server ---------- */
let OUT_ALT = null, outAltFor = null, outAltNote = null;      // OUT_ALT: {root, folders:[{folder, files, newest}], files, newest}; outAltNote: {text, bad} of the last run
async function outLoadAlt() {
  const p = PROJECT;
  outAltFor = p;
  let r = null;
  try { r = await api('/api/altium/outputs', undefined, {soft: true}); } catch (err) { r = null; }
  if (p !== PROJECT) return;
  OUT_ALT = r && !r.error ? r : {root: '', folders: [], files: 0, newest: ''};
  if (mainView() === 'outputs' || sideView() === 'outputs') renderCenter(true);
}
/* ONE list: the files in exports/ and Altium's own output folders are rows of the same table. A folder row says where it is
   ("In Altium's outputs folder") in the status column, the file count in the size column; the top-level folder is not called ".". */
function outAltState() {
  if (outAltFor !== PROJECT) { OUT_ALT = null; outAltNote = null; }
  if (OUT_ALT === null && outAltFor !== PROJECT) outLoadAlt();
  return OUT_ALT && OUT_ALT.files ? OUT_ALT : null;
}
/* W11: a folder row lists its files on a click ("Show files"), each with View (Gerber layers) and Download. The listing is read from the server
   when the row is opened: it names only folders the summary above lists. */
const outAltOpen = new Set(), outAltFiles = {};
const outAltUrl = (folder, name, dl) => `/api/altium/outputs/file?${q()}&folder=${encodeURIComponent(folder)}&name=${encodeURIComponent(name)}${dl ? '&download=1' : ''}`;
function outAltFileRows(f, showTimes, showLin) {
  const got = outAltFiles[f.folder];
  const cols = 3 + (showTimes ? 1 : 0) + (showLin ? 1 : 0);
  if (!got) return `<tr class="out-alt-file"><td class="out-n muted" colspan="${cols}">Reading the folder...</td></tr>`;
  return got.map(x => `<tr class="out-alt-file" data-alt-file="${esc(x.name)}"><td class="out-n">${esc(x.name)}</td>`
    + (showTimes ? `<td class="muted c-mod" title="${esc(outFull(x.modified))}">${esc(outAgo(x.modified))}</td>` : '')
    + (showLin ? '<td class="c-lin"></td>' : '')
    + `<td class="num">${esc(outSize(x.size))}</td><td><div class="row-acts">`
    + (typeof GERBER_FILE !== 'undefined' && GERBER_FILE.test(x.name) ? btn('View', {kind: 'line', size: 'sm', act: 'gerber-view', name: x.name, folder: f.folder, title: 'Look at this Gerber layer in the app (basic viewer)'}) : '')
    + `<a class="btn line sm out-dl" href="${esc(outAltUrl(f.folder, x.name, true))}" download="${esc(x.name)}" title="Download ${esc(x.name)}" aria-label="Download ${esc(x.name)}">${icon('download')}<span>Download</span></a></div></td></tr>`).join('');
}
function outAltRows(a, showTimes, showLin) {
  if (!a) return '';
  return a.folders.map(f => {
    const name = f.folder === '.' ? 'Altium outputs (top level)' : f.folder;
    const open = outAltOpen.has(f.folder);
    const toggle = btn(open ? 'Hide files' : 'Show files', {kind: 'link', size: 'sm', act: 'out-alt-files', folder: f.folder, cls: 'out-alt-toggle', title: 'List the files of this folder, to look at a Gerber layer or download one'});
    return `<tr class="out-alt" data-folder="${esc(f.folder)}"><td class="out-n">${esc(name)}${toggle}</td>`
      + (showTimes ? `<td class="muted c-mod" title="${esc(outFull(f.newest))}"><time datetime="${esc(f.newest)}" data-ago>${esc(outAgo(f.newest))}</time></td>` : '')
      + (showLin ? `<td class="c-lin">${tag("In Altium's outputs folder", '', (a.roots && a.roots.length ? a.roots : [a.root]).join('\n'))}</td>` : '')
      + `<td class="num">${f.files} ${f.files === 1 ? 'file' : 'files'}</td><td></td></tr>` + (open ? outAltFileRows(f, showTimes, showLin) : '');
  }).join('');
}
function outTable(files, a, timed) {
  const showTimes = timed || !!a, showLin = files.some(f => f.lineage) || !!a;
  return `<table class="tbl rows out-tbl"><thead><tr><th>Name</th>${showTimes ? '<th class="c-mod">Modified</th>' : ''}${showLin ? '<th class="c-lin">Status</th>' : ''}<th class="num">Size</th><th><span class="sr">Actions</span></th></tr></thead>
    <tbody>${files.map(f => outRow(f, showTimes, showLin)).join('')}${outAltRows(a, showTimes, showLin)}</tbody></table>`;
}
function outLimits(linked) {                  // only the reasons that are true now: no Altium project linked, the server's gate
  const r = [];
  if (!linked) r.push('The automatic run needs a linked Altium project.');
  if (outBlockWhy()) r.push('The Altium outputs and the Gerber zip are refused until the blocker above is fixed.');
  return r.join(' ');
}
function outputsHTML(container) {
  const files = S.exports || [];
  const a = outAltState();
  if (!files.length && a) {
    return outHeader([], true) + outNotices(files) + `<div class="vb">${outTable([], a)}</div>`;
  }
  if (!files.length) {
    const linked = outLinked();
    return viewHeader({title: 'Outputs'}) + outNotices(files) + emptyState('Nothing exported yet', linked ? 'Generate outputs makes, in Altium, every file the factory needs: the board drawings (Gerber), the drill file, the BOM, the pick and place file and a schematic PDF. Export makes only the BOM and the pick and place file.' : 'No Altium project is linked. Make the output settings file downloads the settings file that makes the factory files when you open and run it in Altium; Export makes only the BOM and the pick and place file.',
      (linked ? outAltiumBtn(true) : outOutjobBtn(true)) + menu({label: 'Export', iconAfter: 'chev'}, outExportItems()),
      outLimits(linked));
  }
  // O5: the files are what the page is for: they come right after the header and the notice area; every note (the gate, the pins, what to settle before ordering) is a chip of that area
  return `${outHeader(files)}${outNotices(files)}<div class="vb">${outTable(files, a, files.some(f => f.modified))}</div>`;
}

/* ---------- action + change handlers (dispatched by the delegates in core.js) ---------- */
// the BOM exports (`export`) are in bom.js; the OutJob and the pick and place file say what they wrote the same way:
// refresh the list, then a toast with a Download action
async function outWrote(message, file) {
  await refresh(true);
  toast(message, file ? {label: 'Download', onClick: () => bomDownload(file)} : undefined);
}
onAct('gen-outjob', async (el, d, e) => {
  const r = await api('/api/outjob/generate', {});
  await outWrote(r.message || 'OutJob generated.', r.file || String(r.path || '').split(/[\\/]/).pop());
  return;
});
onAct('gen-cpl', async (el, d, e) => {
  const held = exportCplWhy();       // the same gate as the menu item; the board's own state never blocks a CPL
  if (held) { toast(held, null, {bad: true}); return; }
  const r = await api('/api/cpl/export', {});
  (r.warnings || []).forEach(w => toast(w, null, {bad: true}));
  await outWrote('Pick and place (CPL) exported', r.name);
  return;
});
let outZipBusy = false;
async function outMakeZip() {       // the one place the Gerber zip is made (Export menu and the remake); DFM only reads what is on disk. Returns the result or null.
  if (outZipBusy) return null;
  const p = PROJECT;
  outZipBusy = true;
  let r = null, err = '';
  try { r = await api('/api/jlc/gerber-zip', {}, {soft: true}); } catch (e) { err = (e && e.message) || ''; }
  outZipBusy = false;
  if (p !== PROJECT) return null;
  if (r && !r.error) { await refresh(true); return r; }
  outZipErr = (r && r.error) || err || 'no answer';
  return null;
}
let outZipErr = '';
onAct('gen-gerber-zip', async (el, d, e) => {     // the newest Gerber and NC drill set of the linked Altium project, in one zip for JLC
  const held = outBlockWhy();
  if (held) { toast(held, null, {bad: true}); return; }       // the server refuses it too; the menu item is disabled, this is for the palette
  const r = await outMakeZip();
  if (!r) {
    if (!naFail(outZipErr || "Couldn't make the Gerber zip.")) toast(outZipErr || "Couldn't make the Gerber zip.", null, {bad: true});
    return;
  }
  const gaps = (r.missing || []).filter(m => m.level === 'problem').map(m => m.layer.toLowerCase());
  outAltNote = {text: `Gerber zip written, ${r.files.length} files.`, bad: false};     // stays on the page until the next run
  await outWrote(`Gerber zip written, ${r.files.length} files${gaps.length ? `. Missing: ${gaps.join(', ')}` : ''}`, r.zip);
  return;
});
/* C43: DFM step 1 only opens Outputs; it must be visible what to press there. The button is flashed and focused, and one notice says so. */
document.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('[data-hl="out-zip"]');
  if (!b) return;
  setTimeout(() => {
    const t = document.querySelector('[data-act="jlc-order-zip"]');
    if (t) { t.classList.add('flash'); try { t.scrollIntoView({block: 'center'}); t.focus({preventScroll: true}); } catch (err) { /* focus is a courtesy */ } }
    toast(t ? 'Press "Download for JLC (zip)" here: it makes the zip that step 1 needs.' : 'The zip is made on this page once the outputs exist.', null, {bad: false});
  }, 250);
});
let outJlcBusy = false;
onAct('jlc-order-zip', async (el, d, e) => {       // C41: BOM + CPL are made fresh, then the Gerbers + drill + BOM + CPL are zipped once and downloaded
  const held = outBlockWhy();
  if (held) { toast(held, null, {bad: true}); return; }
  if (outJlcBusy) return;
  outJlcBusy = true;
  const p = PROJECT;
  toast('Making the JLC zip…');
  try {
    try { await api('/api/skill', {name: 'export_bom', args: ['jlc']}, {soft: true}); } catch (err) { /* the zip names what is missing */ }
    if (!exportCplWhy()) { try { await api('/api/cpl/export', {}, {soft: true}); } catch (err) { /* same */ } }
    let r = null, err = '';
    try { r = await api('/api/jlc/order-zip', {}, {soft: true}); } catch (x) { err = (x && x.message) || ''; }
    if (p !== PROJECT) return;
    if (!r || r.error) { const t = (r && r.error) || err || "Couldn't make the JLC zip."; if (!naFail(t)) toast(t, null, {bad: true}); return; }       // C51: the refusal stays on this page's notice area, not over the next pages
    await refresh(true);
    const gaps = (r.missing || []).filter(m => m.level === 'problem').map(m => m.layer.toLowerCase());
    const miss = r.missing_assembly || [];
    const warns = (r.warnings || []).filter(w => typeof w === 'string' && w);       // the pins warning, the unmade or old BOM/CPL, lines with no LCSC code: a zip with open items is never said in a calm tone
    toast(`JLC zip made: ${(r.order_zip_files || []).length} files${miss.length ? `. Without the ${miss.join(' and ')}: not made yet` : ''}${gaps.length ? `. Gerber layers missing: ${gaps.join(', ')}` : ''}${warns.length ? `. Open: ${warns.slice(0, 3).join(' ')}` : ''}`,
      {label: 'Download', onClick: () => bomDownload(r.order_zip)}, {tone: outZipTone(r, miss, gaps, warns)});
    bomDownload(r.order_zip);
  } finally { outJlcBusy = false; }
});
/* E2E 20/12 #7: the zip was made, so its notice is never red: amber while something is still open (a missing layer, the BOM or CPL not made,
   a warning, open pins), else calm. Red stays for a zip that could not be made (the refusal above). */
function outZipTone(r, miss, gaps, warns) { return (miss || []).length || (gaps || []).length || (warns || []).length || (r && r.pins_warning) ? 'warn' : 'ok'; }
onAct('gen-altium-outputs', async (el, d, e) => {      // the palette's way in: the same step button as the header's
  if (outBlockWhy()) { toast(outBlockWhy(), null, {bad: true}); return; }
  await pvRunStep('outputs');
});
onAct('remake', async (el, d, e) => {
  const f = (S.exports || []).find(x => x.name === d.name);
  if (f) await outRemake([f]);
  return;
});
onAct('remake-all', async (el, d, e) => {
  await outRemake(outOld(S.exports || []));
  return;
});
onAct('out-alt-files', async (el, d) => {
  const folder = d.folder;
  if (outAltOpen.has(folder)) { outAltOpen.delete(folder); renderCenter(true); return; }
  outAltOpen.add(folder);
  delete outAltFiles[folder];
  renderCenter(true);
  let r = null;
  try { r = await api(`/api/altium/outputs/files?folder=${encodeURIComponent(folder)}`, undefined, {soft: true}); } catch (err) { r = null; }
  outAltFiles[folder] = r && !r.error ? r.files || [] : [];
  renderCenter(true);
});
onAct('view-export', async (el, d, e) => {
  openFileAsTab({name: d.name, path: d.name, fileType: 'export'});
  return;
});
document.addEventListener('click', e => {       // a click anywhere on the row opens the file; the name and the download keep their own
  const tr = e.target.closest && e.target.closest('.out-tbl tbody tr[data-file]');
  if (tr && !e.target.closest('button, a')) openFileAsTab({name: tr.dataset.file, path: tr.dataset.file, fileType: 'export'});
});
setInterval(() => {                              // "5 min ago" keeps counting while the view stays open
  document.querySelectorAll('.out-tbl time[data-ago]').forEach(t => { t.textContent = outAgo(t.getAttribute('datetime')); });
}, 30000);
