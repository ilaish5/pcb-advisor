/* The pin plan of a part: every pin, the net it goes to, what is connected to it, and what the datasheet says about it with the piece of the
   page it was read from. The agent reads the datasheet, the server compares in plain code (scripts/part_card.py, GET /api/part-card).
   Left: the part with its pins. Right: the pin that was clicked, or the list of what the datasheet asks to connect.
   S.part_cards = {lines: {key: {state, say, verdict, missing, check}}, reading, auto, can}: can is false for an engine that cannot read datasheets. */
const PC_RESULT = {same: ['ok', 'Same as the datasheet'], differs: ['bad', 'Not as in the datasheet'], disputed: ['warn', 'Two readings of the datasheet do not agree'],
  not_listed: ['warn', 'Not found in the datasheet'], unnamed: ['warn', 'No name on the sheet, nothing to compare'], by_mark: ['warn', 'The datasheet prints no pin number, only a drawing']};
const PC_NEED = {missing: ['bad', 'Missing'], check: ['warn', 'Not as asked'], advice: ['warn', 'Recommended, not found'], maybe: ['warn', 'Not found, needed only for some uses'],
  ok: ['ok', 'Found'], waived: ['', 'Not needed (you said)'], not_here: ['', 'Does not apply to this board'], info: ['', 'Good to know']};
const PC_OPEN = ['missing', 'check', 'advice', 'maybe'];
let pcOpen = null;      // {d, pin, dlg, timer}: the card on screen
function pcLine(key) { return ((S.part_cards || {}).lines || {})[key] || null; }
/* why the pins still wait, in the few words of a BOM row; '' until the agent was asked to read the datasheet */
function pcWhy(key) {
  const c = pcLine(key);
  const more = c && c.missing ? `, ${c.missing} missing by the datasheet` : '';
  return !c ? '' : c.state === 'queued' || c.state === 'reading' ? 'the agent is reading it' : c.state === 'failed' ? 'the reading failed' : ({look: 'one look needed', unclear: 'the agent is not sure', conflict: 'not as in the datasheet'}[c.verdict] + more).replace(/^undefined.*/, '');
}
/* one button wherever a part is named: what it says is what the card will show */
function pcBtn(key, o) {
  const c = pcLine(key);
  if (!c) return '';
  const busy = c.state === 'queued' || c.state === 'reading';
  return btn(busy ? 'Open the pin plan' : c.verdict && c.verdict !== 'match' ? 'Look at the pins' : 'Pin plan', {...o, act: 'part-card', line: key, title: busy ? 'The agent is reading the datasheet of this part. Open its pin plan' : 'Every pin, what it is connected to and what the datasheet asks for'});
}
function pcMissingBtn(key) {        // the BOM row: something the datasheet requires is not on the schematic
  const c = pcLine(key), n = c ? c.missing : 0;
  return n ? btn(`${n} missing by the datasheet`, {kind: 'line', size: 'sm', act: 'part-card', line: key, cls: 'pc-miss', title: 'The datasheet asks for something the schematic does not have. Open the pin plan'}) : '';
}
/* the parts whose datasheet nobody read yet (reading by itself is off, the engine was away, or a reading failed): one button for all of them */
function pcTodo() { return Object.entries((S.part_cards || {}).lines || {}).filter(([, c]) => c.state === 'not_read' || c.state === 'failed').map(([k]) => k); }
function pcReadAllBtn(o) {
  const n = (S.part_cards || {}).can === false ? 0 : pcTodo().length;
  return n ? btn(n === 1 ? 'Let the agent read it' : `Let the agent read ${n} datasheets`, {kind: 'pri', size: 'sm', act: 'part-card-read-all', ...(o || {}), title: 'The agent reads each datasheet and compares the pins. About one or two minutes for each part, in the background'}) : '';
}
/* everything the datasheet checks found, in one request: the agent proposes, each change waits for approval */
function pcFixes() {
  return (S.bom || []).map(l => { const c = pcLine(l.key) || {}; return {l, missing: c.missing || 0, conflict: c.verdict === 'conflict' && l.pins_status === 'mismatch'}; }).filter(x => x.missing || x.conflict);
}
function pcFixAsk(rows) {
  const one = x => `${refsLabel(x.l.refs)} (${x.l.mpn || x.l.value || ''}): ${[x.conflict ? `the pins are not as in the datasheet (${x.l.pins_issues})` : '', x.missing ? `${x.missing} missing, see datasheet_requirements_open` : ''].filter(Boolean).join('; ')}`;
  return `The datasheet checks found these:\n${rows.map(x => '- ' + one(x)).join('\n')}\nPropose a fix for each one: the part, how it is wired and the datasheet page that asks for it. For a pin conflict, check first which side is right. If one is not needed on this board, say why instead. Do not change anything before I approve.`;
}
function pcFixChip() {
  const rows = pcFixes();
  if (!rows.length) return null;
  const list = rows.map(x => `<li class="unv-row"><span class="m">${esc(refsLabel(x.l.refs))}</span> ${esc(x.l.mpn || '')} <span class="muted">${esc([x.conflict ? 'pins not as in the datasheet' : '', x.missing ? `${x.missing} missing` : ''].filter(Boolean).join(', '))}</span> ${pcBtn(x.l.key, {kind: 'line', size: 'sm'})}</li>`).join('');
  return {k: 'pc:fixes', type: 'problem', tone: 'bad', label: `${rows.length} ${rows.length === 1 ? 'part needs' : 'parts need'} a fix by the datasheet`, title: 'What the datasheets ask for and the schematic does not have',
    panel: `<p class="muted">The agent can propose a fix for each one. Nothing changes until you approve it.</p><ul class="pins-rows">${list}</ul>`,
    acts: btn('Ask the agent to propose fixes', {kind: 'pri', size: 'sm', act: 'part-card-ask', ask: pcFixAsk(rows)})};
}
function pcDocUrl(d, page) { return `/api/source/${encodeURIComponent(d.doc.name)}?${q()}#page=${page || 1}&zoom=page-width&view=FitH&pagemode=none&navpanes=0`; }
function pcPage(d, page) { return d.doc && page ? `<a class="pc-page" href="${esc(pcDocUrl(d, page))}" target="_blank" rel="noopener" title="Open this page of ${esc(d.doc.name)}">page ${page}</a>` : ''; }
function pcProof(d, row, what) {
  if (!row || !row.pic) return '';
  return `<a class="pc-proof" href="${esc(pcDocUrl(d, row.page))}" target="_blank" rel="noopener" title="From ${esc(d.doc.name)}, page ${row.page}. Click for the whole page"><img loading="lazy" alt="${esc(`${what}, cut out of the datasheet, page ${row.page}`)}" src="/api/part-card/picture/${esc(row.pic)}?${q()}"></a>`;
}
function pcNets(p) {        // what else is on the net: two parts by name, the rest as a number
  if (!p.wired) return `<span class="pc-nc">${/^nc$/i.test(p.net || '') ? 'no connect' : 'not connected'}</span>`;
  const ground = /^[AD]?GND|^VSS/i.test(p.net), refs = [...new Map(p.to.map(t => [t.ref, t])).values()];
  const some = ground ? '' : refs.slice(0, 2).map(t => `<span class="pc-on">${esc(t.ref)}</span>`).join('') + (refs.length > 2 ? `<span class="pc-on more">+${refs.length - 2}</span>` : '');
  return `${some}<span class="pc-net${ground ? ' gnd' : ''}">${esc(p.net)}</span>`;
}
function pcPinHTML(p, side, d) {
  const tone = !p.result ? '' : p.result === 'by_mark' && d.status === 'accepted' ? 'ok' : PC_RESULT[p.result][0];
  const open = d.needs.filter(n => n.at.includes(p.num) && PC_OPEN.includes(n.status));
  const mark = open.some(n => n.status === 'missing') ? 'bad' : open.length ? 'warn' : tone;
  const say = [`Pin ${p.num} ${p.name}`, p.wired ? `net ${p.net}` : 'not connected', p.result ? PC_RESULT[p.result][1] : '', open.length ? open.map(n => PC_NEED[n.status][1] + ': ' + n.say).join(' ') : ''].filter(Boolean).join('. ');
  const inside = `<span class="pc-in"><span class="pc-num">${esc(p.num)}</span><span class="pc-name">${esc(p.name)}</span></span>`;
  const out = `<span class="pc-out">${pcNets(p)}</span><span class="pc-leg${p.wired ? '' : ' off'}" aria-hidden="true"></span>`;
  return `<button type="button" class="pc-pin ${side}${mark ? ' ' + mark : ''}" data-pc-pin="${esc(p.num)}" aria-pressed="${!!(pcOpen && pcOpen.pin === p.num)}" title="${esc(say)}">${out}<span class="pc-dot" aria-hidden="true"></span>${inside}</button>`;
}
function pcChipHTML(d) {
  const half = Math.ceil(d.pins.length / 2);       // like the part itself: down the left side, up the right side
  const left = d.pins.slice(0, half), right = d.pins.slice(half).reverse();
  return `<div class="pc-chip"><div class="pc-side">${left.map(p => pcPinHTML(p, 'l', d)).join('')}</div><div class="pc-side r">${left.length > right.length ? '<span class="pc-pin r pc-fill" aria-hidden="true"><span></span><span></span><span></span><span class="pc-in"></span></span>' : ''}${right.map(p => pcPinHTML(p, 'r', d)).join('')}</div></div>`;
}
function pcAsk(d, n) {
  return `The datasheet of ${d.ref} (${d.mpn}), page ${n.page}, says about pin ${n.pins.join(', ')}: "${n.say}" The schematic does not have it${n.words ? ` (${n.words})` : ''}. Propose the change: the part and how it is wired. Do not change anything before I approve.`;
}
function pcNeedHTML(d, n, full) {
  const [tone, word] = PC_NEED[n.status], open = PC_OPEN.includes(n.status);
  const pins = n.at.length ? n.at.slice(0, 8).map(x => `<button type="button" class="pc-ref" data-pc-pin="${esc(x)}">${esc(x)} ${esc((d.pins.find(p => p.num === x) || {}).name || '')}</button>`).join('') + (n.at.length > 8 ? ` +${n.at.length - 8}` : '') : esc(n.pins.join(', '));
  const facts = [n.when ? `Only when: ${n.when}` : '', n.near ? 'Close to the pin' : '', n.words && n.status !== 'waived' ? (n.status === 'ok' ? 'On the schematic: ' : '') + n.words : '', n.status === 'waived' ? n.words : '', n.why || ''].filter(Boolean);
  const acts = open ? `<div class="pc-acts">${btn('Ask the agent to propose it', {kind: 'line', size: 'sm', act: 'part-card-ask', ask: pcAsk(d, n)})}${btn('Not needed', {kind: 'link', size: 'sm', act: 'part-card-waive', need: n.id})}</div>`
    : n.status === 'waived' ? `<div class="pc-acts">${btn('Take it back', {kind: 'link', size: 'sm', act: 'part-card-waive', need: n.id, undo: true})}</div>` : '';
  return `<li class="pc-need ${tone}"><div class="pc-need-h">${tag(word, tone)}<span class="pc-need-p">${pins}</span>${pcPage(d, n.page)}</div>
    <p>${esc(n.say)}</p>${facts.length ? `<p class="muted pc-facts">${facts.map(esc).join(' · ')}</p>` : ''}${full || n.status === 'missing' ? pcProof(d, n, 'Requirement') : ''}${acts}</li>`;
}
/* the datasheet prints no pin numbers: the drawing itself is what the student compares, so it is on screen without a click */
function pcDrawingHTML(d) {
  const ends = d.verdict === 'look' ? d.ends : [];
  if (!ends.length) return '';
  return `<h3>Which end is which</h3><ul class="pc-list pc-ends">${ends.map(r => `<li class="pc-need"><div class="pc-need-h"><strong>${esc(r.name)}</strong>${pcPage(d, r.page)}</div>${r.does ? `<p>${esc(r.does)}</p>` : ''}${pcProof(d, r, r.name)}</li>`).join('')}</ul>`;
}
function pcListHTML(d) {
  const open = d.needs.filter(n => PC_OPEN.includes(n.status)), ok = d.needs.filter(n => n.status === 'ok'), rest = d.needs.filter(n => !PC_OPEN.includes(n.status) && n.status !== 'ok');
  const block = (title, rows, shut) => rows.length ? `<details class="pc-block"${shut ? '' : ' open'}><summary>${title} <span class="muted">${rows.length}</span></summary><ul>${rows.map(n => pcNeedHTML(d, n)).join('')}</ul></details>` : '';
  if (d.state !== 'read') return '';
  return `${pcDrawingHTML(d)}<h3>What the datasheet asks to connect</h3>${d.needs.length ? '' : '<p class="muted">The agent found no such requirement on the pages it read.</p>'}
    ${block('Needs a look', open)}${block('Found on the schematic', ok, open.length > 0)}${block('Other uses and good to know', rest, true)}
    ${d.not_found.length ? `<details class="pc-block"><summary>Looked for and not found <span class="muted">${d.not_found.length}</span></summary><ul class="pc-nf">${d.not_found.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}`;
}
function pcPinDetailHTML(d, p) {
  const refs = [...new Map(p.to.map(t => [t.ref + t.pin, t])).values()], needs = d.needs.filter(n => n.at.includes(p.num));
  const res = p.result && PC_RESULT[p.result];
  return `<button type="button" class="btn link sm pc-back" data-pc-pin="">${icon('chevl')}<span>All requirements</span></button>
    <h3><span class="pc-num">${esc(p.num)}</span> ${esc(p.name)} ${res ? tag(res[1], res[0]) : ''}</h3>
    <p class="pc-goes">${p.wired ? `Net <span class="pc-net">${esc(p.net)}</span>${refs.length ? ', with ' + refs.slice(0, 12).map(t => `<span class="pc-on" title="${esc(t.value)}">${esc(t.ref)}${t.pin ? '.' + esc(t.pin) : ''}</span>`).join(' ') + (refs.length > 12 ? ` and ${refs.length - 12} more` : '') : ', with nothing else on it'}` : 'Not connected on the schematic.'}</p>
    ${p.ds ? `<div class="pc-says"><div class="pc-need-h"><strong>In the datasheet: ${esc(p.ds.num ? p.ds.num + ' ' : '')}${esc(p.ds.name)}</strong>${pcPage(d, p.ds.page)}</div>${p.ds.does ? `<p>${esc(p.ds.does)}</p>` : ''}${pcProof(d, p.ds, 'Pin ' + p.num)}</div>` : d.state === 'read' ? '<p class="muted">The agent did not find this pin on the pages it read.</p>' : ''}
    ${needs.length ? `<ul class="pc-list">${needs.map(n => pcNeedHTML(d, n, true)).join('')}</ul>` : d.state === 'read' ? '<p class="muted">No requirement for this pin on the pages the agent read.</p>' : ''}`;
}
function pcHeadline(d) {        // one sentence on the pins, and the one thing to do about it
  const page = d.page ? ' on ' + (d.pages.length ? 'page ' + d.page : 'the datasheet') : '';
  if (d.state === 'queued') return banner({tone: 'info', text: 'Waiting for its turn: the agent reads the datasheet of another part.'});
  if (d.state === 'reading') return banner({tone: 'info', html: `<span class="spin" aria-hidden="true"></span> ${esc(d.say || 'The agent is reading the datasheet')}… You can go on working.`});
  if (d.state === 'failed') return banner({tone: 'bad', text: `The datasheet was not read: ${d.say}`, actions: btn('Try again', {kind: 'line', size: 'sm', act: 'part-card-read'})});
  if (d.state === 'no_datasheet') return banner({tone: 'warn', text: 'No PDF datasheet is linked to this part, so there is nothing to read.', actions: btn('Choose file', {kind: 'line', size: 'sm', act: 'part-card-file'})});
  if (d.state === 'not_read') return banner({tone: d.engine ? 'warn' : 'info', text: d.engine ? `The agent cannot read the datasheet now: ${d.engine}.` : 'The agent has not read this datasheet yet. It takes a minute or two.', actions: d.engine ? '' : btn('Read the datasheet', {kind: 'pri', size: 'sm', act: 'part-card-read'})});
  const mine = d.status === 'accepted', onSheet = d.pins.slice(0, 4).map(p => `pin ${p.num} is ${p.name}`).join(', ');
  const ok = btn('I looked, the pins match', {kind: 'pri', size: 'sm', act: 'part-card-ok'}), page2 = btn('Compare with the whole page', {kind: 'line', size: 'sm', act: 'part-card-compare'});
  if (d.verdict === 'match' && d.status === 'verified') return banner({tone: 'ok', text: `Pins checked by the agent: all ${d.pins.length} are as the datasheet has them${page}.`});
  if (d.verdict === 'match') return banner({tone: mine ? 'ok' : 'warn', text: `The agent finds all ${d.pins.length} pins as in the datasheet${page}${mine ? ', and you confirmed them.' : `, but another check does not: ${d.issues}`}`, actions: mine ? '' : ok + page2});
  if (d.verdict === 'conflict') return banner({tone: 'bad', text: `The pins are not as in the datasheet: ${d.verdict_words}.${mine ? ' You accepted them.' : ''}`, actions: btn('Ask the agent to correct them', {kind: 'pri', size: 'sm', act: 'part-card-ask', ask: `The pins of ${d.ref} (${d.mpn}) are not as in its datasheet ${d.doc.name}, page ${d.page}: ${d.verdict_words}. Check which side is right and propose the correction. Do not change anything before I approve.`}) + page2});
  if (d.verdict === 'look') return banner({tone: mine ? 'ok' : 'warn', text: mine ? 'You looked at the drawing and confirmed these pins.' : `One look is needed: the datasheet prints no pin numbers, only a drawing. On the sheet ${onSheet}. Compare with the drawing.`, actions: mine ? '' : ok + page2});
  return banner({tone: mine ? 'ok' : 'warn', text: (mine ? 'You confirmed these pins. ' : '') + `The agent is not sure: ${d.verdict_words}.`, actions: mine ? '' : ok + page2});
}
function pcHTML(d) {
  const p = pcOpen.pin && d.pins.find(x => x.num === pcOpen.pin);
  const read = d.pages.length ? `The agent read ${d.pages.length === d.total_pages ? `all ${d.total_pages} pages` : `${d.pages.length} of ${d.total_pages} pages (${d.pages.join(', ')})`}${d.readings > 1 ? ', twice' : ''}. ${d.pages.length === d.total_pages ? '' : 'What stands on the other pages was not checked. '}An agent can misread: the pictures are there so you can check it.` : '';
  const refs = d.refs.length > 1 ? seg(d.refs.slice(0, 12).map(r => ({value: r, label: r})), d.ref, {act: 'part-card-ref', label: 'Which part'}) : '';
  return `<div class="pc-h"><h2>Pin plan of ${esc(d.ref)} <span class="muted">${esc(d.mpn)}${d.package ? ' · ' + esc(d.package) : ''}</span></h2>${refs}
      <span class="pc-h-acts">${d.doc ? `<a class="btn line sm" href="${esc(pcDocUrl(d, d.page))}" target="_blank" rel="noopener">Open the datasheet</a>` : ''}${d.state === 'read' ? btn('Read again', {kind: 'line', size: 'sm', act: 'part-card-read', again: true, title: 'Let the agent read the datasheet again from the start'}) : ''}${btn('', {icon: 'x', title: 'Close', act: 'part-card-close'})}</span></div>
    ${pcHeadline(d)}
    <div class="pc-body"><div class="pc-plan">${d.pins.length ? pcChipHTML(d) : '<p class="muted">This part is on no schematic sheet yet, so it has no pins to show.</p>'}</div><aside class="pc-side-panel" aria-live="polite">${p ? pcPinDetailHTML(d, p) : pcListHTML(d) || (d.pins.length ? '<p class="muted">Click a pin to see what is connected to it.</p>' : '')}</aside></div>
    ${read ? `<p class="muted pc-foot">${esc(read)}</p>` : ''}`;
}
function pcPaint() {
  const {dlg, d} = pcOpen, plan = dlg.querySelector('.pc-plan'), side = dlg.querySelector('.pc-side-panel'), keep = [plan && plan.scrollTop, side && side.scrollTop], shut = side && [...side.querySelectorAll('details')].map(x => x.open);
  const same = dlg.dataset.view === (pcOpen.pin || '');
  dlgPaint(dlg, pcHTML(d));       // the chat may be open in this window: it stays
  dlg.dataset.view = pcOpen.pin || '';
  if (plan) dlg.querySelector('.pc-plan').scrollTop = keep[0];
  if (side && same) { const s = dlg.querySelector('.pc-side-panel'), now = s.querySelectorAll('details'); if (shut.length === now.length) now.forEach((x, i) => { x.open = shut[i]; }); s.scrollTop = keep[1]; }
}
function pcWatch() {        // while the agent reads: ask again every few seconds, and stop with the dialog
  if (!pcOpen) return;
  clearTimeout(pcOpen.timer);
  if (!['queued', 'reading'].includes(pcOpen.d.state)) return;
  pcOpen.timer = setTimeout(async () => {
    const at = pcOpen;
    if (!at) return;
    try { const d = await api(`/api/part-card?line=${encodeURIComponent(at.d.line)}&ref=${encodeURIComponent(at.d.ref)}`, undefined, {soft: true}); if (pcOpen === at && d && !d.error) { const was = at.d.state; at.d = d; if (JSON.stringify([was, d.say]) !== JSON.stringify([d.state, at.said])) { at.said = d.say; pcPaint(); } if (d.state === 'read') refresh(true); } } catch (e) { /* the next try */ }
    pcWatch();
  }, 3000);
}
/* what the window shows, in words, for the chat opened beside it */
function pcScreen() {
  const {d, pin, dlg} = pcOpen, note = dlg.querySelector('.note')?.cloneNode(true), p = pin && d.pins.find(x => x.num === pin);
  if (note) note.querySelectorAll('button').forEach(b => b.remove());       // the words, not the buttons' names: "I looked, the pins match" is not a fact
  const row = x => `${x.num} ${x.name}: ${x.wired ? 'net ' + x.net + (x.to.length ? ' with ' + [...new Set(x.to.map(t => t.ref))].slice(0, 12).join(', ') : '') : 'not connected'}${x.result ? '; ' + PC_RESULT[x.result][1] : ''}`;
  const need = n => `${PC_NEED[n.status][1]}: pin ${n.pins.join(', ')}, page ${n.page}: ${n.say}${n.words ? ' (' + n.words + ')' : ''}`;
  return {title: `Pin plan of ${d.ref}${p ? ', pin ' + p.num : ''}`, part: d.ref, text: [note ? 'Message at the top: ' + note.textContent.trim().replace(/\s+/g, ' ') : '',
    d.doc ? `Datasheet: ${d.doc.name}` : '', p ? `The student clicked pin ${row(p)}` : '', 'Pins on the schematic, and what the datasheet reading says:', ...d.pins.map(row), d.needs.length ? 'What the datasheet asks to connect:' : '', ...d.needs.map(need)].filter(Boolean).join('\n')};
}
/* the project changed under the window (a card approved in the chat beside it): the same card, read again */
async function pcAgain() {
  const at = pcOpen;
  if (!at) return;
  try { const d = await api(`/api/part-card?line=${encodeURIComponent(at.d.line)}&ref=${encodeURIComponent(at.d.ref)}`, undefined, {soft: true}); if (pcOpen === at && d && !d.error && JSON.stringify(d) !== JSON.stringify(at.d)) { at.d = d; at.said = d.say; pcPaint(); pcWatch(); } } catch (e) { /* what is on screen stays */ }
}
async function pcShow(key, pin) {
  if (pcOpen) return;
  const d = await api('/api/part-card?line=' + encodeURIComponent(key));
  const dlg = document.createElement('dialog');
  dlg.className = 'dlg pc-dlg';
  dlg.setAttribute('aria-label', `Pin plan of ${d.ref || key}`);
  pcOpen = {d, pin: pin || '', dlg, timer: null, said: d.say};
  pcPaint();
  dlg.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('[data-pc-pin]');
    if (!b) return;
    pcOpen.pin = pcOpen.pin === b.dataset.pcPin ? '' : b.dataset.pcPin;
    pcPaint();
    const back = dlg.querySelector(pcOpen.pin ? `.pc-pin[data-pc-pin="${CSS.escape(pcOpen.pin)}"]` : '.pc-pin');
    if (back) back.focus({preventScroll: true});
  });
  dlg.addEventListener('close', () => { clearTimeout(pcOpen && pcOpen.timer); pcOpen = null; dlg.remove(); render(true); });
  dlg.tabIndex = -1;
  document.body.appendChild(dlg);
  dlg.showModal();
  chatDock(dlg, {read: pcScreen, changed: pcAgain});
  dlg.focus();
  pcWatch();
}
async function pcTake(d) { if (!pcOpen) return; pcOpen.d = d; pcOpen.said = d.say; pcPaint(); await refresh(true); pcWatch(); }
onAct('part-card', async (el, d) => { await pcShow(d.line, d.pin); });
onAct('part-card-close', () => { if (pcOpen) pcOpen.dlg.close(); });
onAct('part-card-ref', async (el, d) => { pcOpen.pin = ''; pcOpen.d = await api(`/api/part-card?line=${encodeURIComponent(pcOpen.d.line)}&ref=${encodeURIComponent(d.value)}`); pcPaint(); });
onAct('part-card-read', async (el, d) => { pcOpen.pin = ''; await pcTake(await api('/api/part-card/read', {line: pcOpen.d.line, ref: pcOpen.d.ref, ...(d.again ? {again: true} : {})})); });
onAct('part-card-read-all', async () => {        // every part whose datasheet the agent has not read, one click
  const todo = pcTodo();
  for (const line of todo) await api('/api/part-card/read', {line});
  await refresh(true);
  render(true);
  toast(`The agent reads ${todo.length === 1 ? 'one datasheet' : todo.length + ' datasheets'} in the background. You can go on working.`);
});
onAct('part-card-waive', async (el, d) => {
  const c = pcOpen.d;
  const reason = d.undo ? '' : await askPick({title: 'Why is it not needed?', text: 'It is kept with the part, and you can take it back.', choices: ['This board does not use it', 'It is solved in another way', 'Accept the risk: not critical']});
  if (!d.undo && !reason) return;
  await pcTake(await api('/api/part-card/not-needed', {line: c.line, ref: c.ref, need: d.need, reason}));
});
onAct('part-card-ask', (el, d) => { if (pcOpen && !dock.open) pcOpen.dlg.close();       // with the chat already open beside the plan, the answer comes there
  ACTIONS['ask-agent'](el, d); });
onAct('part-card-file', async (el) => { const line = pcOpen.d.line; pcOpen.dlg.close(); await ACTIONS['datasheet-file'](el, {line}); });
onAct('part-card-compare', async () => { const line = pcOpen.d.line; pcOpen.dlg.close(); await pinsConfirm(line); });
/* the student's own word, with the page they looked at: the same record Confirm pins writes. A page the server cannot take as evidence goes to that dialog, which asks why. */
onAct('part-card-ok', async () => {
  const c = pcOpen.d, r = await api('/api/pins/confirm', {line: c.line, evidence: [{doc: c.doc.name, sha256: c.doc.sha256, page: c.page || (c.pins.map(p => p.ds && p.ds.page).find(Boolean)) || c.pages[0]}]}, {soft: true});
  if (!r || r.error) { pcOpen.dlg.close(); await pinsConfirm(c.line); return; }
  toast('Pins confirmed');
  await pcTake(await api(`/api/part-card?line=${encodeURIComponent(c.line)}&ref=${encodeURIComponent(c.ref)}`));
});
