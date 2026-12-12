/* PCB Advisor UI - the Findings list (the ledger): what is open, what you did, what you accepted, and what the tool cannot do.
   State: S.ledger = {counts, items[]} from the server (scripts/ledger.py); the limits come from /api/limits (scripts/limits.py).
   A finding moves open -> "Done, check again" -> closed (only when the tool re-checked the file), or -> accepted with a reason. */

let ledgerLimits = [];          // [{id, title, page, says, instead, status, item}]
let ledgerLimitsKey = '';
let ledgerBusy = '';            // the id of the item whose check is running

const LEDGER_STATE = {open: ['Open', 'warn'], student_fixed: ['Waiting for the check', 'warn'], closed: ['Closed', 'ok'], accepted: ['Accepted', '']};

async function ledgerLoadLimits() {
  const key = String(PROJECT) + '|' + ((S && S.ledger && S.ledger.items) || []).map(i => i.id + i.state).join(',');
  if (key === ledgerLimitsKey) return;
  ledgerLimitsKey = key;
  try {
    const r = await api('/api/limits', undefined, {soft: true});
    if (r && Array.isArray(r.limits)) { ledgerLimits = r.limits; if (typeof render === 'function') render(true); }
  } catch (e) { /* the page works without the list */ }
}

/* ONE rule for what counts and where it shows: a finding is open when it is open or waiting and is not a limit; the badge, the card head, the
   rail and Outputs all count that set over the whole project. A page lists its own findings first, then the ones with no page or another page
   under "On other pages", so no finding is ever hidden (a finding with an empty page used to appear nowhere). */
function ledgerIsOpen(i) { return i.kind !== 'limit' && !i.passed_by_make_anyway && (i.state === 'open' || i.state === 'student_fixed'); }
function ledgerSplit(items, page) {
  const list = (items || []).filter(i => i && i.kind !== 'limit');
  if (page === 'outputs') return {mine: list, other: []};
  const mine = list.filter(i => i.page === page);
  return {mine, other: list.filter(i => i.page !== page)};
}
function ledgerOpenCount(items) { return (items || []).filter(ledgerIsOpen).length; }

function ledgerItemHTML(it) {
  const [stateText, tone] = LEDGER_STATE[it.state] || [it.state, ''];
  const busy = ledgerBusy === it.id;
  const check = it.check_result && it.check_result.detail ? `<p class="muted lg-check">${esc(it.check_result.status === 'pass' ? 'Checked: ' : it.check_result.status === 'fail' ? 'Checked, still there: ' : 'Not checked: ')}${esc(it.check_result.detail)}</p>` : '';
  const staleHow = (it.check || {}).type === 'placement' ? 'check again' : 'measure it again in Altium';       // only a placement check re-measures the distance; a DRC re-check does not
  const stale = it.stale_measure && (it.state === 'open' || it.state === 'student_fixed') ? `<p class="warn-t lg-stale">Measured on the previous placement: ${staleHow}.</p>` : '';
  const conflict = it.conflict ? `<p class="warn-t lg-conflict">Do not do this: it breaks a rule of this tool (${esc(it.conflict.rule)}). ${esc(it.conflict.why)}</p>` : '';
  const reason = it.state === 'accepted' ? `<p class="muted lg-reason">Accepted because: ${esc(it.reason)}${it.accepted_anyway ? ' (made anyway: the fab may reject this)' : ''}${it.reason_cut ? ` [${esc(it.reason_cut)}]` : ''}</p>` : '';
  const open = it.state === 'open' || it.state === 'student_fixed';
  const erc = (it.check || {}).type === 'erc';       // an ERC finding: Check schematic again re-runs it; accepting is one click
  const manual = it.kind === 'hand_step' && (it.check || {}).type === 'manual';       // the tool has no check for it: the student closes it by saying what they did
  const placement = it.kind === 'placement';       // a placement warning: the student decides; one click, nothing to type, no "I did it" (the tool cannot check a move)
  const acts = open && placement
    ? btn(busy ? 'Checking...' : 'Check again', {kind: 'line', size: 'sm', act: 'ledger-done', lid: it.id, disabled: busy || undefined,
        title: 'After moving the part in Altium and saving: the tool measures the saved board again. Only a passing measurement closes this.'}) +
      btn('Accept as designed', {kind: 'link', size: 'sm', act: 'ledger-accept', lid: it.id, plc: '1', title: 'Keep the placement as it is. Listed under accepted risks with the outputs.'})
    : open && manual
    ? btn('I did it', {kind: 'line', size: 'sm', act: 'ledger-accept', lid: it.id, did: '1', title: 'The tool cannot check this step. Pick what you did (one click); it is kept with the outputs.'})
    : open
    ? (it.kind === 'limit' || erc ? '' : btn(busy ? 'Checking...' : 'Done, check again', {kind: 'line', size: 'sm', act: 'ledger-done', lid: it.id, disabled: busy || undefined,
        title: 'The tool checks the file again as it is now. Only a check that passes closes this finding.'})) +
      btn(erc ? 'Accept ERC result' : 'Accept…', {kind: 'link', size: 'sm', act: 'ledger-accept', lid: it.id, erc: erc ? '1' : undefined, jlc: it.jlc_reject ? '1' : undefined,
        title: it.jlc_reject ? 'The fab may reject this. Pick why it is fine, then confirm making it anyway.' : 'Pick why it is fine (one click). It is kept with the outputs.'})
    : it.state === 'accepted' ? btn('Open it again', {kind: 'link', size: 'sm', act: 'ledger-reopen', lid: it.id}) : '';
  const fixFp = open && Array.isArray(it.fix_footprints) && it.fix_footprints.length    // the copper of a library footprint is below the fab's own minimum: the agent fixes the footprint
    ? btn('Ask the agent to fix this footprint', {kind: 'line', size: 'sm', act: 'ask-agent', ask: 'Fix the library footprint of ' + it.fix_footprints.join(', ') + ': it is below the fab minimum (' + it.title + '). Rebuild it with the datasheet land pattern and tell me what you changed.',
        title: 'Sends this to the agent in the chat'}) : '';
  const hist = (it.history || []).slice(-6).map(h => `<li><span class="m">${esc(String(h.ts || '').replace('T', ' ').slice(0, 16))}</span> ${esc(h.note || h.state)}</li>`).join('');
  return `<li class="lg-item" data-lg="${esc(it.id)}" data-state="${esc(it.state)}"><div class="lg-head"><span class="chip m">${esc(it.id)}</span> <strong>${esc(it.title)}</strong>
    <span class="tag ${tone}">${esc(stateText)}</span></div>${stale}${conflict}${check}${reason}
    <details class="lg-more"><summary>Details</summary><p>${esc(it.detail || 'No more detail.')}</p><ul class="lg-hist">${hist}</ul></details>
    <div class="acts">${acts}${fixFp}</div></li>`;
}

function ledgerLimitHTML(l) {
  const tracked = l.item ? `<span class="chip m">${esc(l.item.id)}</span> <span class="tag">${esc((LEDGER_STATE[l.item.state] || [l.item.state])[0])}</span>` : '';
  if (l.status === 'works') return '';
  return `<li class="lg-limit" data-limit="${esc(l.id)}"><strong>${esc(l.title)}</strong> <span class="tag">Not automated</span> ${tracked}
    <p class="muted">${esc(l.says)} ${esc(l.instead)}</p>${l.item ? '' : btn('Add to my list', {kind: 'link', size: 'sm', act: 'ledger-limit', lid: l.id, title: 'Keeps this on your Findings list so it is not forgotten'})}</li>`;
}

/* On a page with a drawing (Schematic, Layout) the Findings are a DOCK under the drawing: one slim bar that is always visible ("Findings 2 open"),
   a real button (aria-expanded). Every visit to the page starts folded, so the drawing has the whole pane; open, the list takes a bounded panel under
   it and the drawing gives that much back. "Full height" hides the drawing for a long list. The open state lasts for the visit only (not saved):
   a link from the chat opens the dock without making it the default. Escape closes it (from the bar or from inside the panel). */
let ledgerDockOn = false, ledgerDockFull = false, ledgerDockPage = '';
function ledgerDockSet(on, full) {
  if (typeof pvStageSync === 'function') pvStageSync();       // the open body floats over the drawing: its height is a share of the stage's
  ledgerDockOn = on;
  ledgerDockFull = on && full !== undefined ? !!full : on && ledgerDockFull;
  document.querySelectorAll('.pv-fd').forEach(d => {
    d.classList.toggle('open', ledgerDockOn);
    d.classList.toggle('full', ledgerDockFull);
    const b = d.querySelector('.pv-fd-bar'), body = d.querySelector('.pv-fd-body'), f = d.querySelector('.pv-fd-full');
    if (b) b.setAttribute('aria-expanded', String(ledgerDockOn));
    if (body) body.hidden = !ledgerDockOn;
    if (f) { f.hidden = !ledgerDockOn; f.setAttribute('aria-pressed', String(ledgerDockFull)); f.firstElementChild.textContent = ledgerDockFull ? 'Show drawing' : 'Full height'; }
  });
}
function ledgerDockHTML(page, noFull) {
  const card = ledgerCardHTML(page);
  if (!card) return '';
  const L = (S && S.ledger) || {items: []};
  const open = ledgerOpenCount(L.items);       // the same set on every page and on Outputs
  const lims = ledgerLimits.filter(l => l.page === page && l.status !== 'works').length;
  const acc = page === 'outputs' && L.counts && L.counts.accepted ? `, ${L.counts.accepted} accepted` : '';
  const sum = L.error ? 'could not be read' : open ? `${open} open ${open === 1 ? 'finding' : 'findings'}${acc}` : lims ? `${lims} not automated here${acc}` : `none open${acc}`;
  const tone = L.error ? 'bad' : open ? 'warn' : '';
  const on = ledgerDockOn || !!L.error;       // an unreadable list is never folded away: the alert must be seen
  return `<div class="pv-fd${on ? ' open' : ''}${on && ledgerDockFull ? ' full' : ''}" data-ledger-auto="${esc(page)}"><div class="pv-fd-head"><button type="button" class="pv-fd-bar" data-act="pv-findings" aria-expanded="${on}" aria-controls="pv-fd-body-${esc(page)}">` +
    `<span class="pv-chev" aria-hidden="true"></span><strong>Findings</strong><span class="tag ${tone}">${esc(sum)}</span></button>` +
    (noFull ? '' : `<button type="button" class="pv-fd-full btn line sm" data-act="pv-findings-full" aria-pressed="${on && ledgerDockFull}"${on ? '' : ' hidden'} title="Hide the drawing so the list has the whole pane"><span>${ledgerDockFull ? 'Show drawing' : 'Full height'}</span></button>`) + `</div>` +
    `<div class="pv-fd-body" id="pv-fd-body-${esc(page)}"${on ? '' : ' hidden'}>${card}</div></div>`;
}
onAct('pv-findings', el => ledgerDockSet(el.getAttribute('aria-expanded') !== 'true'));
onAct('pv-findings-full', el => ledgerDockSet(true, el.getAttribute('aria-pressed') !== 'true'));
/* Escape closes the open dock from the bar or from inside the panel. It is anchored to the Escape key in the CAPTURE phase so it runs before the chat
   drawer's own Escape (shell.js) and marks the key handled: one Escape closes one thing. */
document.addEventListener('keydown', function ledgerEscape(e) {
  if (e.key !== 'Escape' || e.defaultPrevented) return;
  const dock = e.target && e.target.closest && e.target.closest('.pv-fd.open');
  if (!dock) return;
  e.preventDefault();
  ledgerDockSet(false);
  const b = dock.querySelector('.pv-fd-bar');
  if (b) b.focus();
}, true);

/* The card of one page: its open findings, the limits that belong to it. On Outputs: every open finding of the project. */
function ledgerCardHTML(page) {
  ledgerLoadLimits();
  const L = (S && S.ledger) || {counts: {}, items: []};
  if (L.error) return `<section class="lg-card" data-ledger="${esc(page)}" aria-label="Findings"><h3>Findings</h3><p class="warn-t lg-error" role="alert">${esc(L.error)}</p></section>`;
  const all = page === 'outputs';
  const sp = ledgerSplit(L.items, page);
  const items = all ? (L.items || []) : sp.mine;
  const open = ledgerOpenCount(L.items);
  const lims = ledgerLimits.filter(l => l.page === page && l.status !== 'works');       // Outputs too: its own limits (README, JLC's PCBA preview) are said at the control
  if (!items.length && !sp.other.length && !lims.length) return '';
  const head = `Findings: ${open} open${L.counts && L.counts.accepted ? `, ${L.counts.accepted} accepted` : ''}`;
  const other = sp.other.length ? `<details class="lg-other"${sp.other.some(ledgerIsOpen) && !items.length ? ' open' : ''}><summary>On other pages (${ledgerOpenCount(sp.other)} open)</summary><ul class="lg-list">${sp.other.map(ledgerItemHTML).join('')}</ul></details>` : '';
  return `<section class="lg-card" data-ledger="${esc(page)}" aria-label="Findings"><h3>${esc(head)}</h3>
    ${items.length ? `<ul class="lg-list">${items.map(ledgerItemHTML).join('')}</ul>` : ''}${other}
    ${lims.length ? `<details class="lg-limits"${items.length && !lims.some(l => l.item) ? '' : ' open'}><summary>What the tool does not do here (${lims.length})</summary><ul class="lg-list">${lims.map(ledgerLimitHTML).join('')}</ul></details>` : ''}</section>`;
}

onAct('ledger-done', async (el, d) => {
  ledgerBusy = d.lid;
  if (typeof render === 'function') render(true);
  try {
    const r = await api('/api/ledger/done', {id: d.lid}, {soft: true});
    if (r && r.error) toast(r.error, null, {bad: true});
    else if (r && r.check_result) toast(r.state === 'closed' ? `${r.id} closed: the file was checked again.` : `${r.id}: ${r.check_result.detail}`, null, {bad: r.state !== 'closed'});
  } catch (e) { toast('The check could not run: ' + e.message, null, {bad: true}); }
  ledgerBusy = '';
  await refresh(true);
});
const LEDGER_PLC = 'Accepted as designed (placement practice not met)', LEDGER_ERC = 'Accepted ERC result';       // = ledger.PLACEMENT_DEFAULT_REASON / ERC_DEFAULT_REASON
function ledgerPresetsOf(id) { const it = (((S && S.ledger) || {}).items || []).find(i => i.id === id); return it && it.presets && it.presets.length ? it.presets : null; }
onAct('ledger-accept', async (el, d) => {
  // The reasons come with the finding (ledger.REASON_PRESETS, by kind; ERC and placement are one-click). One preset = one click accepts at once; several = one pick, "Other" is optional.
  // Without them (stale card) nothing is claimed on the student's behalf: the list is refreshed and the right presets are used, else nothing is stored.
  let presets = ledgerPresetsOf(d.lid);
  if (!presets && d.plc) presets = [LEDGER_PLC];
  else if (!presets && d.erc) presets = [LEDGER_ERC];
  if (!presets) { await refresh(true); presets = ledgerPresetsOf(d.lid); }
  if (!presets) return;
  const reason = presets.length === 1 ? presets[0]
    : await askPick({title: d.did ? 'Mark it as done' : 'Accept this finding',
        text: d.did ? 'The tool cannot check this step. Pick what you did; it is kept with the outputs.' : 'Pick why it is fine. If you change the board file afterwards, the finding opens again.', choices: presets});
  if (!reason) return;
  let anyway = false;
  if (d.jlc) {
    const ok = await askChoice({title: 'The fab may reject this', text: 'JLC may refuse or change the board because of this finding. Accept this risk?', yes: 'Accept risk', no: false});
    if (!ok) return;
    anyway = true;
  }
  const r = await api('/api/ledger/accept', {id: d.lid, reason, make_anyway: anyway}, {soft: true});
  if (r && r.error) { toast(r.error, null, {bad: true}); return; }
  await refresh(true);
});
onAct('ledger-reopen', async (el, d) => { await api('/api/ledger/reopen', {id: d.lid}); await refresh(true); });
onAct('ledger-limit', async (el, d) => {
  await api('/api/limits/hit', {id: d.lid, context: 'added from the page'});
  ledgerLimitsKey = '';
  await refresh(true);
});
onAct('ledger-show', () => {
  const el = document.querySelector('[data-ledger]');
  if (el && el.closest('.pv-fd') && !el.closest('.pv-fd').classList.contains('open')) ledgerDockSet(true);       // the dock opens first (a hidden card cannot take focus), for this visit only
  if (el) { el.scrollIntoView({block: 'start', behavior: 'smooth'}); el.setAttribute('tabindex', '-1'); el.focus({preventScroll: true}); }
});

/* Every stage and page shows its Findings card, whatever its own renderer drew (so a limit is stated on the page where its control lives, not in chat only). */
function ledgerAppendCard(container, page) {
  if (!container || !page || typeof ledgerCardHTML !== 'function') return;
  if (ledgerDockPage !== page) { ledgerDockPage = page; ledgerDockOn = false; ledgerDockFull = false;
    if (typeof pvChipOpen === 'object') {       // the chip panels start closed too (they were drawn from last visit's state)
      pvChipOpen[page] = '';
      container.querySelectorAll('.pv-status-panel').forEach(p => { p.hidden = true; });
      container.querySelectorAll('[data-act=\"pv-chip\"]').forEach(b => b.setAttribute('aria-expanded', 'false'));
    }
  }       // each visit to a page starts folded
  const old = container.querySelector('[data-ledger-auto]');
  if (old) old.remove();
  if (container.querySelector('[data-ledger="' + page + '"]')) return;       // the page drew its own
  const pv = container.querySelector(':scope > .pv[data-pv]:not(.pv-empty)');
  if (pv) {       // a page with a drawing: the folded dock inside the frame, under the drawing
    const html = ledgerDockHTML(page);
    if (html) pv.insertAdjacentHTML('beforeend', html);
    return;
  }
  const html = ledgerDockHTML(page, true);       // every page folds its Findings the same way (one slim bar, the list opens under it)
  if (!html) return;
  const w = document.createElement('div');
  w.setAttribute('data-ledger-auto', page);
  w.className = 'fd-wrap';
  w.innerHTML = html;
  (container.querySelector(':scope > .bom-view') || container).appendChild(w);       // the BOM page is a flex column that clips its overflow: the dock lives inside it, under the table
}
