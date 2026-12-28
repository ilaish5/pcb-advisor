/* PCB Advisor UI - Rules view: your board against the JLC preset, the .RUL export, extra rules and the calculators.
   Two segments (Rules | Calculators). The diff shows only the rows that need a look until "Show all" is on.
   Globals other files use: loadRules, rulesHTML, rulesSummary (the counts behind the header and the nav dot), runCalculator. */

const RULES_SEG_KEY = 'pcb_advisor_rules_seg';
const RULES_FRESH_MS = 15000;           // the board may change in Altium: read it again when the view is drawn after this long
const RULES_SRC = 'jlc/pcb-capabilities.en.md';    // a general source, named by its path under shared/reference: the document the preset values come from
let RULES_AT = 0, RULES_P = null;       // when RULES_DATA was read, and the read in flight
let rulesSeg = null;                    // 'rules' | 'calc', remembered as a UI preference
let rulesAll = false;                   // "Show all": every row of the diff, not only the ones that need attention
const rulesOpen = {};                   // which disclosures the user opened: howto, preset, standard, extra
const rulesDraft = {};                  // the extra-rule form, kept while the view redraws

/* ---------- loading ---------- */
function loadRules(quiet) {
  if (RULES_P) return RULES_P;
  RULES_P = (async () => {
    let next;
    try {
      next = await api('/api/rules', undefined, {soft: true});
    } catch (e) {
      next = {error: e.message || 'the server did not answer'};
    }
    RULES_AT = Date.now();
    const changed = JSON.stringify(next) !== JSON.stringify(RULES_DATA);
    RULES_DATA = next;
    if (changed) {
      if (typeof renderNav === 'function') renderNav();      // the Rules dot in the nav reads RULES_DATA
      if (mainView() === 'rules' || sideView() === 'rules') renderCenter(!quiet);
    }
  })().finally(() => { RULES_P = null; });
  return RULES_P;
}
addEventListener('focus', () => {       // back from Altium: show the board as it is now
  if (RULES_DATA && !RULES_DATA.error && (mainView() === 'rules' || sideView() === 'rules') && Date.now() - RULES_AT > 5000) loadRules(true);
});

/* ---------- the verdict of one diff row ---------- */
/* verdict (the server's numeric judgement against the JLC minimum) -> [tag tone, label] */
const VERDICT = {
  same: ['', 'Matches'],
  safer: ['ok', 'Stricter'],
  tighter_ok: ['warn', 'Tighter than preset'],
  below_fab_min: ['bad', 'Below JLC minimum'],
  unknown: ['', 'Not judged'],
};
/* One "Result" per row. Below the JLC minimum wins over everything; then the status says whether the rule is missing
   or an extra on the board; otherwise the verdict decides. attention: the row needs a look. */
function rulesResult(d) {
  const [vc, vl] = VERDICT[d.verdict] || VERDICT.unknown;
  const st = d.status || d.Status;
  if (vc === 'bad') return {key: 'below', tone: 'bad', text: vl, rank: 0, attention: true};
  if (d.tool_covered) return {key: 'covered', tone: '', text: 'Covered by the tool', rank: 4, attention: false};   // a tenting rule the script never writes: the tool tents the vias it draws
  if (st === 'missing_on_board') return {key: 'missing', tone: 'warn', text: 'Missing', rank: 1, attention: true};
  if (st === 'extra_on_board') return {key: 'extra', tone: '', text: 'Extra', rank: 5, attention: false};
  if (st === 'match' || d.verdict === 'same') return {key: 'match', tone: '', text: 'Matches', rank: 4, attention: false};
  if (vc === 'ok') return {key: 'stricter', tone: 'ok', text: vl, rank: 3, attention: false};
  if (d.verdict === 'tighter_ok') return {key: 'tighter', tone: 'warn', text: vl, rank: 2, attention: true};
  return {key: 'differs', tone: 'warn', text: 'Differs', rank: 2, attention: true};   // the numbers differ and no JLC minimum judges them
}
/* {below, differ, rows}: below the JLC minimum, and the others that need a look. shell.js stageStatus('rules') may use it. */
function rulesSummary(rd) {
  const out = {below: 0, differ: 0, rows: 0, preset: ((rd && rd.preset && rd.preset.rules) || []).length};      // the rows the preset table lists
  for (const d of (rd && rd.diff) || []) {
    const r = rulesResult(d);
    out.rows++;
    if (r.key === 'below') out.below++;
    else if (r.attention) out.differ++;
  }
  return out;
}
const rulesSegGet = () => {
  if (rulesSeg === null) rulesSeg = lsGet(RULES_SEG_KEY) === 'calc' ? 'calc' : 'rules';
  return rulesSeg;
};

/* ---------- header ---------- */
function rulesHeader(rd) {
  if (!rd || rd.error) return viewHeader({title: 'Rules'});
  const linked = rd.linked_pcb, sm = rulesSummary(rd);
  const meta = metaLine([
    {n: sm.preset, label: `${(rd.preset && rd.preset.name) || 'JLC'} preset rule${sm.preset === 1 ? '' : 's'}`, title: 'Picked from this board\'s layer count, copper weight and mask colour'},
    !linked && {always: true, label: 'No board linked'},
    linked && {n: sm.differ, label: 'differ on your board', tone: 'warn', title: 'Missing from the board, or different from the preset with no JLC minimum to judge them by'},
    linked && {n: (rd.missing_in_pcb || []).length, label: 'missing from the PcbDoc', tone: 'bad', title: (rd.missing_in_pcb || []).join(', ') + ": DRC and outputs use Altium's defaults for these. Apply the rules in Altium again."},
    linked && {n: sm.below, label: 'below JLC minimum', tone: 'bad', title: 'The fab may reject or alter these'},
    linked && !sm.differ && !sm.below && !(rd.missing_in_pcb || []).length && {always: true, label: 'Your board matches the preset'},
  ]);
  const nowHere = typeof nowList === 'function' && (nowList()[0] || {}).page === 'rules';       // C42: while the Now is this page's step, applying the rules is the call to action, not the download
  const actions = linked ? (nowHere ? pvStepBtn('rules', {kind: 'pri'}) : pvStepBtn('rules'))       // a step button like Draw / Place / Route: live list, Stop, the answer after a reload
    + menu({icon: 'more', title: 'More'}, [{label: 'Preset only (.RUL)', act: 'rules-preset'}]) : '';
  const primary = `<a class="btn ${linked && nowHere ? 'line' : 'pri'}" href="/api/rules/export?${q()}" download="${esc(PROJECT)}-rules${linked ? '-board' : ''}.RUL" title="${linked ? 'All the rules of your board, with the JLC values filled in' : 'The JLC preset rules'}">${icon('download')}<span>Download .RUL</span></a>`;
  // E2E 21/12: what the press does, said before it in plain words (the rule names below are Altium's own; the student need not know them)
  const fix = sm.below + sm.differ + (rd.missing_in_pcb || []).length;
  const what = linked && fix ? `<p class="muted rules-what">${esc(`Apply rules in Altium writes the values of the manufacturer (JLC) into your board file: ${[sm.below && plural(sm.below, 'rule') + ' below what JLC can make ' + (sm.below === 1 ? 'is' : 'are') + ' raised to its minimum', sm.differ && plural(sm.differ, 'rule') + ' that differ' + (sm.differ === 1 ? 's' : '') + ' from the preset ' + (sm.differ === 1 ? 'is' : 'are') + ' set to it', !sm.below && !sm.differ && 'the rules missing from it are added'].filter(Boolean).join(', ')}. Rules you added yourself stay. Route and the board check then use these widths and clearances. Nothing to decide row by row.`)}</p>` : '';
  return viewHeader({title: 'Rules', meta, actions, primary}) + what;
}
/* The notices of the page, in the shared notice area (kit.js noticeArea): the board's own design rule check (kept apart from the rule set: a
   matching rule set says nothing about the board), the answer of the last step, and, with no board, the way to link one.
   The live line of a step (m:ss clock, Stop) comes first; the DRC step is Layout's, so its line is Layout's too. */
function rulesNotices(rd) {
  const linked = !!(rd && rd.linked_pcb);
  return (pvBusy === 'drc' ? pvStepNote('pcb', true) : '') + pvPageNotices('rules', [
    linked ? drcChip('rules') : {k: 'rules:link', type: 'info', label: 'No board linked: link one in Settings to compare its rules', title: 'Link a project in Settings to compare its rules', page: 'settings'}]);
}

/* ---------- the diff ---------- */
function rulesDiffRow(d) {
  const r = rulesResult(d);
  const name = d.rule || d.Rule || '', kind = d.kind || d.Kind || '';
  const bv = d['board value'] || d.board_value || '', pv = d['preset value'] || d.preset_value || '';
  const none = v => v && !/^[-–—\s]+$/.test(v) ? lenText(v).split(', ').map(esc).join('<br>') : '<span class="muted">—</span>';    // "Min: 5mil, Max: 40mil" on two lines
  const gone = r.key === 'missing' && (RULES_DATA && RULES_DATA.missing_in_pcb || []).includes(name);
  if (gone) r.text = 'Missing from the PcbDoc';
  const tagHTML = r.key === 'match' ? `<span class="muted" title="Matches">${icon('check', 's')}<span class="sr">Matches</span></span>` : tag(r.text, r.tone);
  const inline = d.detail && (r.attention || r.key === 'stricter');     // a match or an extra says it all in its tag; the title has the text
  return `<tr>
    <td><span class="rn">${esc(name)}</span>${kind && kind !== name ? `<span class="sub">${esc(kind)}</span>` : ''}</td>
    <td class="val" data-label="Your board">${none(bv)}</td>
    <td class="val" data-label="JLC preset">${none(pv)}</td>
    <td class="res" title="${esc(d.detail || '')}">${tagHTML}${inline ? `<span class="why">${esc(srcTags(d.detail))}</span>` : ''}</td>
    <td><div class="row-acts">${btn('', {icon: 'chat', size: 'sm', title: `Ask about ${name}`, act: 'rules-ask', rule: name})}</div></td></tr>`;
}
function rulesDiffSection(rd) {
  const diff = rd.diff || [];
  const rated = diff.map(d => ({d, r: rulesResult(d)})).sort((a, b) => a.r.rank - b.r.rank);   // stable: the server's order within a rank
  const need = rated.filter(x => x.r.attention), shown = rulesAll ? rated : need;
  const toggle = rated.length > need.length
    ? `<label class="check"><input type="checkbox" id="rules-all"${rulesAll ? ' checked' : ''}>Show all ${rated.length}</label>` : '';
  let body;
  if (!diff.length) body = '<p class="muted">No rules found on the board.</p>';
  else if (!shown.length) body = '<p class="muted">Every rule matches the JLC preset or is stricter.</p>';
  else body = `<table class="tbl rules-tbl rules-diff"><thead><tr><th>Rule</th><th>Your board</th><th>JLC preset</th><th>Result</th><th><span class="sr">Actions</span></th></tr></thead>
    <tbody>${shown.map(x => rulesDiffRow(x.d)).join('')}</tbody></table>`;
  const listed = new Set(diff.map(d => d.rule || d.Rule || ''));
  const unlisted = (rd.missing_in_pcb || []).filter(n => !listed.has(n));
  if (unlisted.length) body += `<p class="muted">Also missing from the PcbDoc: ${unlisted.map(esc).join(', ')}.</p>`;
  return section('Your board vs JLC preset', body, {meta: `<span class="m">${esc(rd.linked_pcb)}</span>`, actions: toggle});
}

/* ---------- the three disclosures ---------- */
function rulesDisc(id, title, body, open) {
  return `<details class="disc rules-disc" data-disc="${id}"${open ? ' open' : ''}><summary>${esc(title)}</summary><div class="rules-dbody">${body}</div></details>`;
}
function rulesHowTo(linked) {
  const steps = linked ? [
    'In Altium open Design » Rules, right-click Default Rule Set and choose Import Rules.',
    'Pick the .RUL and choose Replace existing. It holds all your board’s rules, with the JLC values filled in.',
    'Come back here to see the diff.',
  ] : [
    'In Altium open Design » Rules, right-click Default Rule Set and choose Import Rules.',
    'Pick the .RUL and choose Merge with existing. Altium adds the imported rules below your own, named like Clearance_1.',
    'Open Priorities and move each imported rule to the top, or delete the old rule of the same kind.',
    'Link your PcbDoc in Settings, then come back here to see the diff.',
  ];
  return `<ol class="rules-steps">${steps.map(s => `<li>${esc(s)}</li>`).join('')}</ol>` +
    (linked ? '<p class="muted">Preset only (.RUL) holds just the JLC rules: choose Merge with existing for that one.</p>' : '');
}
function rulesPresetTable(rd) {
  const p = (rd.preset && rd.preset.rules) || [];
  const cite = chip(RULES_SRC);                 // opens the document in the side sheet; marked broken if Sources does not list it
  const off = rd.preset_off || [];
  return `<p class="muted">${p.length - p.filter(r => off.includes(r.name)).length} of ${p.length} preset rules on. A rule turned off is left out of the .RUL and the comparison.</p>
    <table class="tbl dense rules-tbl"><thead><tr><th>On</th><th>Rule</th><th>Constraints</th><th>Scope</th><th>Description</th></tr></thead><tbody>
    ${p.map(r => `<tr${off.includes(r.name) ? ' class="rule-off"' : ''}><td><input type="checkbox" data-preset-toggle="${esc(r.name)}" aria-label="Rule ${esc(r.name)} on"${off.includes(r.name) ? '' : ' checked'}></td><td><span class="rn">${esc(r.name)}</span></td><td class="val">${esc(r.value || '—')}</td><td>${esc(r.scope1 || 'All')}</td><td class="muted wrapcell">${esc(r.description || '')}</td></tr>`).join('')}
    </tbody></table><p class="muted rules-src">Values from JLC&rsquo;s capabilities page, summarised in ${cite}.</p>`;
}
function rulesKindFields(rd, kind) {      // the value inputs of one kind, from the server's list
  const k = (rd.kinds || []).find(x => x.kind === kind) || (rd.kinds || [])[0];
  return k || {kind, label: kind, hint: '', fields: []};
}
function rulesFieldHTML(f, dr) {
  const v = dr['v_' + f.key] ?? '';
  if (f.type === 'choice') {
    return `<label class="field"><span>${esc(f.label)}</span><select class="in" data-draft="v_${f.key}" data-field="${f.key}">${f.choices.map(c => `<option value="${esc(c)}"${(v || f.default) === c ? ' selected' : ''}>${esc(c)}</option>`).join('')}</select></label>`;
  }
  return `<label class="field"><span>${esc(f.label)}${f.optional ? ' (optional)' : ''}</span><input class="in" data-draft="v_${f.key}" data-field="${f.key}" value="${esc(v)}" placeholder="${esc(f.placeholder || '')}" autocomplete="off" title="mil or mm, e.g. 10mil or 0.25mm"></label>`;
}
function rulesExtraBody(rd) {
  const ex = rd.extra || [];
  const dr = rulesDraft;
  const kinds = rd.kinds || [];
  const kind = rulesKindFields(rd, dr.kind || 'Width');
  const table = ex.length
    ? `<p class="muted">Added to every .RUL you download; a rule turned off stays here but is left out.</p><table class="tbl dense rules-tbl"><thead><tr><th>On</th><th>Rule</th><th>Kind</th><th>Scope</th><th>Value</th><th><span class="sr">Actions</span></th></tr></thead><tbody>
      ${ex.map(r => `<tr${r.enabled === false ? ' class="rule-off"' : ''}><td><input type="checkbox" data-extra-toggle="${esc(r.name)}" aria-label="Rule ${esc(r.name)} on"${r.enabled === false ? '' : ' checked'}></td><td><span class="rn">${esc(r.name)}</span>${r.source ? `<span class="sub">${chip(r.source)}</span>` : ''}</td><td>${esc(r.kind)}</td><td>${esc(r.scope1 || 'All')}</td><td class="val">${esc(r.value || '')}${r.skipped ? `<span class="warn-t rule-skip" role="status"> ${esc(r.skipped)}</span>` : ''}</td>
        <td><div class="row-acts">${btn('', {icon: 'trash', size: 'sm', title: `Remove ${r.name}`, act: 'remove-extra-rule', rule: r.name})}</div></td></tr>`).join('')}</tbody></table>`
    : '<p class="muted">No extra rules yet. Rules you add here go into every .RUL you download.</p>';
  return `${table}
    <div class="rules-add" role="group" aria-label="Add an extra rule">
      <label class="field"><span>Name</span><input class="in" id="er-name" data-draft="name" value="${esc(dr.name || '')}" placeholder="PowerNets_Width" autocomplete="off"></label>
      <label class="field"><span>Kind</span><select class="in" id="er-kind" data-draft="kind">${kinds.map(k => `<option value="${esc(k.kind)}"${kind.kind === k.kind ? ' selected' : ''}>${esc(k.label)}</option>`).join('')}</select></label>
      <label class="field"><span>Scope</span><input class="in" id="er-scope" data-draft="scope" value="${esc(dr.scope || '')}" placeholder="InNetClass('PowerNets')" autocomplete="off"></label>
      ${kind.fields.map(f => rulesFieldHTML(f, dr)).join('')}
      ${btn('Add rule', {kind: 'line', act: 'add-extra-rule'})}
    </div>
    ${(rd.refused_kinds || []).length ? `<p class="muted" data-limit-refusal="L02">Not offered, because Apply rules in Altium cannot write them to the board: ${rd.refused_kinds.map(k => esc(k.label)).join(', ')}. Add such a rule in Altium (Design, Rules). ${btn('Keep as an open item', {kind: 'link', act: 'rules-limit'})}</p>` : ''}
    <p class="muted rules-hint">${esc(kind.hint)} Lengths in mil or mm (a bare number is mil). Scope blank means All.</p>`;
}

/* ---------- by a standard: IPC-2221B voltage clearance, IPC class annular ring ---------- */
const rulesStd = {preview: null, error: '', off: new Set()};      // the last preview (what "Add these rules" would add)
function rulesStandardBody(rd) {
  const info = rd.standards;
  if (!info || !(info.standards || []).length) return '<p class="muted">No standards available.</p>';
  const dr = rulesDraft, std = info.standards.find(x => x.id === (dr.std || 'ipc2221b')) || info.standards[0];
  const opts = (items, cur) => items.map(i => `<option value="${esc(i.id)}"${i.id === cur ? ' selected' : ''}>${esc(i.label)}</option>`).join('');
  const inputs = std.id === 'ipc2221b'
    ? `<label class="field"><span>Peak voltage (V)</span><input class="in" type="number" inputmode="decimal" min="0" max="${std.max_volts}" step="any" data-draft="s_volts" value="${esc(dr.s_volts || '')}" placeholder="60" title="Peak voltage between the two conductors"></label>
       <label class="field"><span>Location</span><select class="in" data-draft="s_location">${opts(std.locations, dr.s_location || 'B2')}</select></label>
       <label class="field"><span>Scope</span><input class="in" data-draft="s_scope" value="${esc(dr.s_scope || '')}" placeholder="InNetClass('HV')" autocomplete="off"></label>`
    : `<label class="field"><span>Class</span><select class="in" data-draft="s_class">${opts(std.classes, dr.s_class || '2')}</select></label>`;
  const pv = rulesStd.preview;
  let prev = '';
  if (rulesStd.error) prev = `<p class="warn-t">${esc(rulesStd.error)}</p>`;
  else if (pv) {
    prev = `<table class="tbl dense rules-tbl"><thead><tr><th>Add</th><th>Rule</th><th>Kind</th><th>Scope</th><th>Value</th><th>Source</th></tr></thead><tbody>
      ${pv.rules.map(r => `<tr><td><input type="checkbox" data-std-pick="${esc(r.name)}" aria-label="Add ${esc(r.name)}"${rulesStd.off.has(r.name) ? '' : ' checked'}></td><td><span class="rn">${esc(r.name)}</span>${r.note ? `<span class="why">${esc(srcTags(r.note))}</span>` : ''}</td><td>${esc(r.kind)}</td><td>${esc(r.scope1)}</td>
        <td class="val">${esc(lenText(r.value))}<span class="sub">standard ${+r.standard_mm.toFixed(4)} mm${r.jlc_mm != null ? `, JLC ${+r.jlc_mm.toFixed(4)} mm` : ''}</span></td><td>${chip(pv.source)}</td></tr>`).join('')}</tbody></table>
      ${(pv.notes || []).map(n => `<p class="muted">${esc(srcTags(n))}</p>`).join('')}
      <div class="rules-add">${btn('Add the ticked rules', {kind: 'pri', act: 'add-standard-rules'})}${btn('Select all', {kind: 'link', act: 'std-pick', value: 'all'})}${btn('Select none', {kind: 'link', act: 'std-pick', value: 'none'})}</div>`;
  }
  return `<p class="muted">${esc(std.hint)} On top of the fab&rsquo;s limits: a value below the JLC preset is never used, the stricter one is kept. Source: ${chip(std.source)}, checked ${esc(info.checked)}.</p>
    <div class="rules-add rules-std" role="group" aria-label="Rules by a standard">
      <label class="field"><span>Standard</span><select class="in" id="sd-std" data-draft="std">${info.standards.map(x => `<option value="${esc(x.id)}"${x.id === std.id ? ' selected' : ''}>${esc(x.label)}</option>`).join('')}</select></label>
      ${inputs}
      ${btn('Preview', {kind: 'line', act: 'preview-standard'})}
    </div>${prev}`;
}
/* ---------- net currents: the current of each supply net sizes its track (IPC-2221) when the board is routed ---------- */
let rulesNets = null, rulesNetsP = null, rulesNetsKey = '', rulesNetsAt = 0;   // /api/net-currents: {nets, all_nets, copper_oz, temp_rise_c}; null = not read yet
function netsKey() { return PROJECT + '|' + ((typeof S !== 'undefined' && S && S.proposals) || []).map(p => p.id + p.status).join(','); }
function loadNetCurrents() {
  if (rulesNetsP) return rulesNetsP;
  const key = netsKey();
  rulesNetsP = api('/api/net-currents', undefined, {soft: true}).then(r => { rulesNets = r && r.nets ? r : {nets: [], all_nets: []}; rulesNetsKey = key; })
    .catch(() => { rulesNets = {nets: [], all_nets: []}; rulesNetsKey = key; })
    .finally(() => { rulesNetsP = null; rulesNetsAt = Date.now(); renderCenter(true); });
  return rulesNetsP;
}
function rulesNetCurrentsBody() {
  if (rulesNets !== null && rulesNetsKey !== netsKey()) rulesNets = null;      // another project, or a proposal was decided: read again
  if (rulesNets === null) { loadNetCurrents(); return loadingLine('Reading the supply nets'); }
  if (!rulesNetsP && Date.now() - rulesNetsAt > RULES_FRESH_MS) loadNetCurrents();      // a route may have drawn new widths: keep the rows, refresh quietly
  const rows = rulesNets.nets || [];
  const src = {set: 'set', regulator: "regulator's rating", 'rail default': 'unknown: default', rule: 'board rule'};
  const add = `<div class="rules-add" role="group" aria-label="Add a net">
      <label class="field"><span>Add a net</span><input class="in" id="nc-net" list="nc-nets" placeholder="VMOT" autocomplete="off"></label>
      <datalist id="nc-nets">${(rulesNets.all_nets || []).map(n => `<option value="${esc(n)}">`).join('')}</datalist>
      <label class="field"><span>Current (A)</span><input class="in" id="nc-amps" type="number" inputmode="decimal" min="0" step="any" placeholder="1.5"></label>
      ${btn('Set', {kind: 'line', act: 'add-net-current'})}</div>`;
  const table = rows.length
    ? `<table class="tbl dense rules-tbl"><thead><tr><th>Net</th><th>Current (A)</th><th>Source</th><th>Width wanted</th><th>Drawn</th></tr></thead><tbody>
    ${rows.map(n => `<tr><td><span class="rn">${esc(n.net)}</span></td>
      <td><input class="in" type="number" inputmode="decimal" min="0" step="any" data-net-amps="${esc(n.net)}" value="${n.current_a == null ? '' : esc(n.current_a)}" aria-label="Current of ${esc(n.net)} in amps" placeholder="unknown"></td>
      <td>${esc(src[n.source] || n.source)}</td>
      <td class="val" title="${esc(n.note || '')}">${n.width_mm == null ? '<span class="warn-t">outside IPC-2221 range</span>' : esc(+(+n.width_mm).toFixed(3)) + ' mm'}</td>
      <td class="val">${n.drawn_mm == null ? '<span class="muted">&mdash;</span>' : esc(+(+n.drawn_mm).toFixed(3)) + ' mm'}</td></tr>`).join('')}</tbody></table>`
    : '<p class="muted">No supply nets in the netlist yet. Add a net below.</p>';
  const pairs = (rulesNets.pairs || []).map(x => `<p class="muted">Pair ${esc(x.p)} / ${esc(x.n)}: the router tries to draw it coupled, about ${esc(x.width_mm)} mm wide and ${esc(x.gap_mm)} mm apart, and keeps the two lengths close. If it does not fit, it routes them as two nets and says why after routing. There is no 90 ohm control: for USB full speed on a short board a coupled pair with short, equal tracks is enough; high speed needs a controlled impedance, so route it by hand.</p>`).join('');
  return `<p class="muted">The router draws each net as wide as its current needs (IPC-2221, external layer, ${esc(rulesNets.temp_rise_c ?? 10)} &deg;C rise, ${esc(rulesNets.copper_oz ?? 1)} oz copper). Leave a current empty when you do not know it.</p>${pairs}${table}${add}`;
}
async function setNetCurrent(net, amps) {
  const res = await api('/api/net-currents', {net, amps});     // your own edit applies at once; the server says what is wrong
  if (res && Array.isArray(res.nets)) { rulesNets = res; rulesNetsKey = netsKey(); rulesNetsAt = Date.now(); }
  renderCenter(true);
}
onChange(t => t.dataset && t.dataset.netAmps !== undefined, async e => { await setNetCurrent(e.target.dataset.netAmps, e.target.value.trim()); });
onAct('add-net-current', async (el, d, e) => {
  const net = ($('#nc-net')?.value || '').trim(), amps = ($('#nc-amps')?.value || '').trim();
  if (!net || !amps) { toast('Enter a net and its current.', null, {bad: true}); return; }
  await setNetCurrent(net, amps);
});
function rulesDiscs(rd) {
  const linked = !!rd.linked_pcb, n = ((rd.preset && rd.preset.rules) || []).length, ex = (rd.extra || []).length;
  return `<div class="rules-discs">
    ${rulesDisc('howto', 'How to import in Altium', rulesHowTo(linked), !!rulesOpen.howto)}
    ${rulesDisc('preset', `JLC preset (${n - (rd.preset_off || []).length} of ${n} rules on)`, rulesPresetTable(rd), rulesOpen.preset ?? !linked)}
    ${rulesDisc('standard', 'By a standard (IPC)', rulesStandardBody(rd), !!rulesOpen.standard)}
    ${rulesDisc('netcur', 'Net currents', rulesNetCurrentsBody(), !!rulesOpen.netcur)}
    ${rulesDisc('extra', ex ? `Extra rules (${ex})` : 'Extra rules', rulesExtraBody(rd), !!rulesOpen.extra)}
  </div>`;
}

/* ---------- calculators: the inputs update the result as you type ---------- */
function fmtOhm(n) {
  n = +n;
  if (!isFinite(n)) return String(n);
  if (n >= 1e6) return +(n / 1e6).toPrecision(3) + ' MΩ';
  if (n >= 1e3) return +(n / 1e3).toPrecision(3) + ' kΩ';
  return +n.toPrecision(3) + ' Ω';
}
/* id -> inputs (k = the field, step, def = the value it starts with), the /api/calc query, and the answer to show */
const CALCS = [
  {id: 'tw', title: 'Trace width',
    fields: [{k: 'current', label: 'Current (A)', step: 0.1, def: 1.5}, {k: 'rise', label: 'Temperature rise (°C)', step: 1, def: 10}, {k: 'oz', label: 'Copper (oz)', step: 0.5, def: 1}],
    query: v => `type=trace_width&current=${v.current}&rise=${v.rise}&oz=${v.oz}`,
    show: r => ({main: `${r.width_mm} mm`, sub: `${r.width_mil} mil, the minimum width`})},
  {id: 'div', title: 'Voltage divider',
    fields: [{k: 'vin', label: 'Vin (V)', step: 0.1, def: 5}, {k: 'vout', label: 'Target Vout (V)', step: 0.1, def: 3.3}],
    query: v => `type=divider&vin=${v.vin}&vout=${v.vout}`,
    show: r => ({main: `R1 ${fmtOhm(r.r1)}, R2 ${fmtOhm(r.r2)}`, sub: `E24 values, Vout ${r.vout} V (${r.error_pct}% off the target)`})},
  {id: 'led', title: 'LED resistor',
    fields: [{k: 'vs', label: 'Supply (V)', step: 0.1, def: 5}, {k: 'vf', label: 'LED forward voltage (V)', step: 0.1, def: 2}, {k: 'ma', label: 'LED current (mA)', step: 1, def: 20}],
    query: v => `type=led&v_supply=${v.vs}&v_forward=${v.vf}&i_forward_ma=${v.ma}`,
    show: r => ({main: fmtOhm(r.r_standard_ohm), sub: `${r.r_standard_ohm === r.r_exact_ohm ? 'an E24 value' : 'next E24 value up from ' + fmtOhm(r.r_exact_ohm)}, dissipates ${r.power_w} W`})},
  {id: 'via', title: 'Via current',
    fields: [{k: 'drill', label: 'Drill (mm)', step: 0.05, def: 0.3}, {k: 'rise', label: 'Temperature rise (°C)', step: 1, def: 10}],
    query: v => `type=via&drill_mm=${v.drill}&rise=${v.rise}`,
    show: r => ({main: `${r.current_a} A`, sub: `maximum through the barrel (area ${r.barrel_area_mil2} mil², assumed ${r.plating_thickness_um} µm plating)`})},
  {id: 'ms', title: 'Microstrip impedance',
    fields: [{k: 'w', label: 'Trace width (mm)', step: 0.05, def: 0.3}, {k: 'h', label: 'Height above plane (mm)', step: 0.05, def: 0.2}, {k: 'er', label: 'Dielectric constant', step: 0.1, def: 4.4}],
    query: v => `type=microstrip&width_mm=${v.w}&height_mm=${v.h}&er=${v.er}`,
    show: r => ({main: `${r.z0_ohm} Ω`, sub: 'characteristic impedance, Z0'})},
];
const calcVals = {};            // id -> {field: text typed}, kept while the view redraws
const calcOut = {};             // id -> {main, sub, formula, source} | {error} | {note}: the last answer
const calcSeq = {}, calcTimer = {};

function calcValue(c, k) {
  const v = calcVals[c.id] && calcVals[c.id][k];
  return v !== undefined ? v : String(c.fields.find(f => f.k === k).def);
}
function calcOutHTML(o) {
  if (!o) return '';
  if (o.note) return `<p class="muted">${esc(o.note)}</p>`;
  if (o.error) return `<p class="warn-t">${esc(o.error)}</p>`;
  const warns = (o.warnings || []).map(w => `<p class="calc-warn" role="alert"><b>Check this:</b> ${esc(w)}</p>`).join('');
  const lim = o.limits ? `<br>${esc(o.limits)}` : '';
  return `<p class="calc-main"><b>${esc(o.main)}</b> <span class="muted">${esc(o.sub)}</span></p>${warns}<p class="calc-src muted">${esc(o.formula)}<br>${esc(o.source)}${lim}</p>`;
}
function calcPaint(id) {
  const box = $('#res-' + id);
  if (box) box.innerHTML = calcOutHTML(calcOut[id]);
}
async function runCalculator(d) {      // d.calc = the calculator id; the inputs come from what was typed
  const c = CALCS.find(x => x.id === d.calc);
  if (!c) return;
  const v = {};
  for (const f of c.fields) {
    const n = parseFloat(calcValue(c, f.k));
    if (!(n > 0)) { calcOut[c.id] = {note: 'Enter a number above zero in every field.'}; calcPaint(c.id); return; }
    v[f.k] = n;
  }
  const seq = calcSeq[c.id] = (calcSeq[c.id] || 0) + 1;
  let res;
  try {
    res = await api('/api/calc?' + c.query(v), undefined, {soft: true});
  } catch (e) {
    res = {error: 'The calculator did not answer. Try again.'};
  }
  if (seq !== calcSeq[c.id]) return;   // a newer entry is already on its way
  calcOut[c.id] = res && !res.error ? {...c.show(res), formula: res.formula, source: res.source, limits: res.limits, warnings: res.warnings} : {error: (res && res.error) || 'No answer.'};
  calcPaint(c.id);
}
function calcSchedule(id) {            // about 300 ms after the last keystroke
  clearTimeout(calcTimer[id]);
  calcTimer[id] = setTimeout(() => runCalculator({calc: id}), 300);
}
function calcSection(c) {
  const fields = c.fields.map(f => `<label class="field"><span>${esc(f.label)}</span><input class="in" type="number" inputmode="decimal" step="any" data-calc="${c.id}" data-k="${f.k}" value="${esc(calcValue(c, f.k))}"></label>`).join('');
  return section(c.title, `<div class="calc-in">${fields}</div><div class="calc-out" id="res-${c.id}" role="status" aria-live="polite">${calcOutHTML(calcOut[c.id])}</div>`);
}
function calcsHTML() {
  for (const c of CALCS) if (!calcOut[c.id] && !calcSeq[c.id]) runCalculator({calc: c.id});    // first time: answer for the starting values
  return `<div class="rules-calcs">${CALCS.map(calcSection).join('')}</div>`;
}
document.addEventListener('input', e => {
  const t = e.target;
  if (!t || !t.closest) return;
  const c = t.dataset && t.dataset.calc;
  if (c) {
    (calcVals[c] = calcVals[c] || {})[t.dataset.k] = t.value;
    calcSchedule(c);
  } else if (t.dataset && t.dataset.draft) {
    rulesDraft[t.dataset.draft] = t.value;
  }
});
document.addEventListener('keydown', e => {      // Enter in the extra-rule form adds the rule
  if (e.key !== 'Enter' || !e.target.closest || e.target.tagName !== 'INPUT' || !e.target.closest('.rules-add')) return;
  e.preventDefault();
  const b = e.target.closest('.rules-std') ? $('[data-act="preview-standard"]') : $('[data-act="add-extra-rule"]');
  if (b) b.click();
});
document.addEventListener('click', e => {       // a disclosure the user opened stays open when the view redraws
  const s = e.target.closest && e.target.closest('details[data-disc] > summary');
  if (s) rulesOpen[s.parentElement.dataset.disc] = !s.parentElement.open;      // the click has not toggled it yet
}, true);

/* ---------- the view ---------- */
function rulesHTML(container) {
  const rd = RULES_DATA;
  if (!rd) {
    if (!RULES_P) loadRules();
    return viewHeader({title: 'Rules'}) + `<div class="vb">${loadingLine('Reading the design rules')}</div>`;
  }
  if (rd.error) {
    return viewHeader({title: 'Rules'}) + `<div class="vb">${errorLine('load the design rules', rd.error, btn('Retry', {size: 'sm', act: 'rules-retry'}))}</div>`;
  }
  if (!RULES_P && Date.now() - RULES_AT > RULES_FRESH_MS) loadRules(true);
  const linked = !!rd.linked_pcb, segv = rulesSegGet();
  const switcher = `<div class="rules-seg">${seg([{value: 'rules', label: 'Rules'}, {value: 'calc', label: 'Calculators'}], segv, {act: 'rules-seg', label: 'Rules view'})}</div>`;
  let body;
  if (segv === 'calc') body = calcsHTML();
  else body = (linked ? rulesDiffSection(rd)
    : '') + rulesDiscs(rd);
  return rulesHeader(rd) + rulesNotices(rd) + `<div class="vb rules-vb">${switcher}${body}</div>`;
}
function rulesFocus(sel) {       // a redraw drops the focus; give it back to the control the user just used
  const el = $(sel);
  if (el) el.focus({preventScroll: true});
}

/* ---------- action + change handlers (dispatched by the delegates in core.js) ---------- */
onAct('rules-seg', async (el, d, e) => {
  rulesSeg = d.value === 'calc' ? 'calc' : 'rules';
  lsSet(RULES_SEG_KEY, rulesSeg);
  renderCenter(true);
  rulesFocus(`.rules-seg button[data-value="${rulesSeg}"]`);
});
onChange(t => t.id === 'rules-all', async e => {
  rulesAll = e.target.checked;
  renderCenter(true);
  rulesFocus('#rules-all');
});
onAct('rules-retry', async (el, d, e) => {
  RULES_DATA = null;
  renderCenter(true);
});
onAct('rules-preset', async (el, d, e) => {      // the JLC rules alone, for Merge
  const a = document.createElement('a');
  a.href = `/api/rules/export?${q({plain: 1})}`;
  a.download = `${PROJECT}-rules.RUL`;
  document.body.appendChild(a);
  a.click();
  a.remove();
});
onAct('rules-ask', async (el, d, e) => {
  const row = ((RULES_DATA && RULES_DATA.diff) || []).find(x => (x.rule || x.Rule) === d.rule);
  const bv = row && (row['board value'] || row.board_value), pv = row && (row['preset value'] || row.preset_value);
  const r = row ? rulesResult(row) : null;
  const text = r ? `Should I change the ${d.rule} rule? My board has ${bv || 'nothing'}, the JLC preset has ${pv || 'nothing'} (${r.text.toLowerCase()}).` : '';
  askAbout({kind: 'rule', id: d.rule, label: d.rule, text});
});
onChange(t => t.id === 'er-kind' || t.id === 'sd-std', async e => {      // another kind or standard: other inputs
  const id = e.target.id;
  rulesDraft[id === 'er-kind' ? 'kind' : 'std'] = e.target.value;
  rulesStd.preview = null;
  rulesStd.error = '';
  renderCenter(true);
  rulesFocus('#' + id);
});
onAct('add-extra-rule', async (el, d, e) => {
  const name = ($('#er-name')?.value || '').trim();
  const kind = $('#er-kind')?.value || 'Width';
  const scope1 = ($('#er-scope')?.value || 'All').trim() || 'All';
  const values = {};
  for (const inp of document.querySelectorAll('.rules-add [data-field]')) values[inp.dataset.field] = inp.value.trim();
  if (!name) { toast('Enter a name for the rule.', null, {bad: true}); return; }
  const res = await api('/api/rules/extra', {rule: {name, kind, scope1, values}});     // the server says what is wrong with a value
  if (RULES_DATA && res && Array.isArray(res.extra)) RULES_DATA.extra = res.extra;
  for (const k of Object.keys(rulesDraft)) if (k !== 'std') delete rulesDraft[k];
  renderCenter(true);       // the new rule shows in the table
  rulesFocus('#er-name');
});
onAct('rules-limit', async () => {
  await api('/api/limits/hit', {id: 'L02', context: 'asked at the Extra rules form'});
  toast('Added to the open items.');
  await refresh(true);
});
onAct('remove-extra-rule', async (el, d, e) => {
  const res = await api('/api/rules/extra/delete', {name: d.rule});
  if (RULES_DATA && res && Array.isArray(res.extra)) RULES_DATA.extra = res.extra;
  renderCenter(true);
});
function rulesStdParams() {
  const dr = rulesDraft, id = dr.std || 'ipc2221b';
  if (id === 'ipc2221b') return {standard: id, volts: dr.s_volts || '', location: dr.s_location || 'B2', scope: (dr.s_scope || '').trim()};
  return {standard: id, class: dr.s_class || '2'};
}
onAct('preview-standard', async (el, d, e) => {
  const p = new URLSearchParams(rulesStdParams());
  const res = await api('/api/rules/standard?' + p, undefined, {soft: true});
  rulesStd.error = res && res.error ? res.error : '';
  rulesStd.preview = rulesStd.error ? null : res;
  rulesStd.off = new Set();
  renderCenter(true);
});
onChange(t => t.dataset && t.dataset.stdPick !== undefined, async e => {
  rulesStd.off[e.target.checked ? 'delete' : 'add'](e.target.dataset.stdPick);
});
onAct('std-pick', async (el, d, e) => {
  rulesStd.off = d.value === 'all' ? new Set() : new Set(((rulesStd.preview && rulesStd.preview.rules) || []).map(r => r.name));
  renderCenter(true);
});
onChange(t => t.dataset && t.dataset.extraToggle !== undefined, async e => {
  const res = await api('/api/rules/extra/enabled', {name: e.target.dataset.extraToggle, enabled: e.target.checked});
  if (RULES_DATA && res && Array.isArray(res.extra)) RULES_DATA.extra = res.extra;
  renderCenter(true);
});
onChange(t => t.dataset && t.dataset.presetToggle !== undefined, async e => {
  const res = await api('/api/rules/preset/enabled', {name: e.target.dataset.presetToggle, enabled: e.target.checked});
  if (RULES_DATA && res && Array.isArray(res.preset_off)) RULES_DATA.preset_off = res.preset_off;
  loadRules(true);          // the comparison changes with the rules that are on
  renderCenter(true);
});
onAct('add-standard-rules', async (el, d, e) => {
  const p = rulesStdParams();
  const names = ((rulesStd.preview && rulesStd.preview.rules) || []).map(r => r.name).filter(n => !rulesStd.off.has(n));
  if (!names.length) { toast('Tick at least one rule to add.', null, {bad: true}); return; }
  const res = await api('/api/rules/standard', {standard: p.standard, params: p, names});
  if (RULES_DATA && res && Array.isArray(res.extra)) RULES_DATA.extra = res.extra;
  const n = (res.added || []).length;
  rulesStd.preview = null;
  rulesOpen.extra = true;
  toast(`Added ${n} rule${n === 1 ? '' : 's'} to the extra rules.`);
  renderCenter(true);
});
