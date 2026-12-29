/* Pin decisions (stream B). One click confirms a part's pins: a dialog shows the datasheet page next to the pin table, with one
   "Pins match" button and an optional "this pin is wrong" per row. No reason is asked for and no pin has to be ticked; the server
   records the basis itself (scripts/pin_decisions.py). "Accept all remaining" is one confirm for every part still open.
   S.pin_decisions = {accepted: [{line, refs, mpn, basis, ts, reason, evidence}], remaining: [{line, refs, mpn, issues}]}. */
const PIN_BASIS = {datasheet_page: 'checked against a datasheet page', polarity: 'polarity accepted by you', blind: 'accepted without a datasheet', user_knowledge: 'accepted from your own knowledge, no datasheet', legacy: 'accepted earlier', library_model: 'matches the library model of its LCSC part'};
function pinsWhen(ts) { return ts ? whenText(ts) : ''; }

/* the accepted pins, with Revoke: DFM and Outputs show them so an accepted risk never disappears from view. Split by basis: a part the
   student checked against a datasheet page is NOT "not verified by a datasheet" (E12, 24/11/2026); the rest (polarity, blind, legacy) are. */
const PIN_PAGE_CHECKED = r => r.basis === 'datasheet_page';
function pinRisksList(rows, head, note) {
  if (!rows.length) return '';
  const item = r => `<li class="unv-row"><span class="m">${esc(refsLabel(r.refs))}</span> ${esc(r.mpn || '')}
    <span class="unv-why">${esc(PIN_BASIS[r.basis] || r.basis)}${r.ts ? ' on ' + esc(pinsWhen(r.ts)) : ''}${r.reason ? ': ' + esc(r.reason) : r.note ? ' (' + esc(r.note) + ')' : ''}</span>
    ${btn('Revoke', {kind: 'line', size: 'sm', act: 'revoke-pins', line: r.line, title: 'Take your decision back: the part is unverified again'})}</li>`;
  return `<section class="dfm-unv pin-risks"><h3>${head} <span class="muted">(${rows.length}) ${note}</span></h3>
    <ul>${rows.map(item).join('')}</ul></section>`;
}
function pinRisksHTML() {
  const rows = (S.pin_decisions || {}).accepted || [];
  if (!rows.length) return '';
  return pinRisksList(rows.filter(PIN_PAGE_CHECKED), 'Checked by you', 'pins you checked against a datasheet page')
    + pinRisksList(rows.filter(r => !PIN_PAGE_CHECKED(r)), 'Accepted risks', 'pins you accepted without checking a datasheet page');
}
/* the line of the part panel: what the student decided, and the way back */
function pinsInspHTML(l) {
  const d = l.pin_decision;
  if (!d && l.pins_basis === 'library_model') return `<p class="insp-foot pin-dec">Pins ${esc(PIN_BASIS.library_model)}${l.lcsc ? ' (' + esc(l.lcsc) + ')' : ''}: nothing to confirm.</p>`;
  if (!d && l.pins_basis === 'agent_read' && l.pins_evidence) return `<p class="insp-foot pin-dec">Pins checked by the agent on ${esc(l.pins_evidence.doc)}, page ${l.pins_evidence.page}. ${pcBtn(l.key, {kind: 'link', size: 'sm'})}</p>`;
  if (!d) return typeof pcBtn === 'function' ? `<p class="insp-foot pin-dec">${pcBtn(l.key, {kind: 'link', size: 'sm'})}</p>` : '';
  const up = d.basis !== 'datasheet_page' && d.basis !== 'legacy' && d.can_cite ? ' ' + btn('Check the datasheet', {kind: 'link', size: 'sm', act: 'confirm-pins', line: l.key, title: 'Pick a datasheet page: the decision becomes a datasheet check'}) : '';
  return `<p class="insp-foot pin-dec">Pins ${esc(PIN_BASIS[d.basis] || d.basis)}${d.ts ? ' on ' + esc(pinsWhen(d.ts)) : ''}. ${btn('Revoke', {kind: 'link', size: 'sm', act: 'revoke-pins', line: l.key})}${up}</p>`;
}
/* The Verify button, only where Verify can decide: a part with a linked datasheet that is not a diode/LED. Otherwise the way
   forward is to look at the page (Confirm pins), which also takes a datasheet attached later. */
/* a line waits on its pins when the server's list (store.pins_waiting_lines) holds it; before that list is in: the same three statuses */
function pinsOpen_(l) {
  if (!l) return false;
  const w = typeof pinsWaiting === 'function' ? pinsWaiting() : null;
  if (w && w.groups) return w.groups.some(g => (g.lines || []).includes(l.key)) || (w.later || []).some(r => r.line === l.key);
  return l.pins_status === 'unverified' || l.pins_status === 'mismatch' || l.pins_status === 'not_checked' || (l.pins_status === 'verified' && l.pins_basis === 'library_model');
}
function pinsCanVerify(l) {      // Verify is foregone for a diode/LED (text cannot tell anode from cathode) and for a part with no datasheet
  if (!pinsOpen_(l)) return true;
  return !!l.datasheet && !((l.refs || []).length && (l.refs || []).every(r => /^(D|LED)\d/i.test(r)));
}
/* a part the server lists under "later" (off every sheet, or no pin wired) cannot be asked about yet: no button that only toasts "Nothing to confirm yet" */
function pinsLater(l) { const w = pinsWaiting(); return !!(l && w && (w.later || []).some(r => r.line === l.key)); }
function pinsConfirmBtn(key, o) {
  const l = (S.bom || []).find(b => b.key === key);
  if (pinsLater(l)) return '<span class="m pins-later" title="Pins are asked about once a pin of this part is wired on the schematic">Asked once a pin is wired</span>';
  const read = typeof pcLine === 'function' && pcLine(key);       // the agent read this datasheet (or is reading it): its card has the pins, the proof and the same one click
  if (pinsOpen_(l) && read && read.state !== 'not_read') return pcBtn(key, o);
  return pinsOpen_(l) ? btn('Confirm pins', {...o, act: 'confirm-pins', line: key, title: 'Look at the datasheet page next to the pins, then one click'}) : '';
}
/* what the Verify toast says: the result and its first reason, never the bare word "unchecked" */
function verifyToast(v) {
  v = v || {};
  const head = {pass: 'Pins verified against the datasheet', mismatch: 'Pins conflict with the datasheet', unchecked: 'Could not verify the pins'}[v.verify] || ('Result: ' + v.verify);
  const why = String(v.issues || '').split(/;\s|\.\s/)[0].trim();
  return head + (why && v.verify !== 'pass' ? ': ' + why.slice(0, 170) : '') + (v.verify === 'unchecked' ? '. Use Choose file on the Datasheet row, or Confirm pins.' : '');
}
/* The waiting line, on every page that shows the waiting parts (Library, DFM, Outputs): one sentence and one button for everything the
   server cannot settle itself. S.pin_decisions.waiting = {questions, own_look, auto_verified, fetchable, groups: [{id, lines, refs, mpn,
   status, issues, kind, blind, own_look, count}], bulk: [line], blind: [ref]} (scripts/pin_decisions.py waiting). Identical parts are one
   group, so five LEDs read "D1-D5" and count as one question. A mismatch is never in the bulk: its own row has its own button. */
function pinsWaiting() { return (S.pin_decisions || {}).waiting || null; }
function pinsBulkGroups() { const w = pinsWaiting(); return w ? (w.groups || []).filter(g => !g.own_look) : []; }
/* THE counts (E11): the server's store.pin_counts, never one of our own. While a decision or a re-check is on its way to the server the
   numbers on screen are old, so they are not shown at all until the fresh state is in (pinsBusy): no 26, then 8, then 1. */
let pinsBusy = 0;
function pinsCount(kind) { const w = pinsWaiting(); return w ? (w[kind || 'parts'] || 0) : 0; }
function pinsNum(n) { return pinsBusy ? '…' : String(n); }
async function pinsWhile(fn) { pinsBusy++; try { return await fn(); } finally { pinsBusy--; } }
function pinsConfirmAllBtn(o) {
  const g = pinsBulkGroups();
  const n = pinsCount('to_confirm');
  return n ? btn(g.length > 1 || n > 1 ? `Accept all (${pinsNum(n)}) without checking` : 'Accept without checking', {kind: 'line', size: 'sm', act: 'accept-all-pins', disabled: !!pinsBusy, ...(o || {}),
    title: 'Accepts on your word, without a datasheet check: the pins of every part named here as they are drawn. Each stays listed as an accepted risk and can be revoked.'}) : '';
}
function pinsAcceptAllBtn() { return pinsConfirmAllBtn(); }       // the name the DFM list used
function pinsWaitingBar() {
  const w = pinsWaiting();
  if (!w || !w.questions) return '';
  const g = pinsBulkGroups(), own = (w.groups || []).filter(x => x.own_look);
  const n = pinsCount('to_confirm'), nOwn = pinsCount('conflicts');
  const names = g.slice(0, 6).map(x => refsLabel(x.refs)).join(', ') + (g.length > 6 ? ` and ${g.length - 6} more` : '');
  const head = n ? `<strong>${pinsNum(n)} ${n === 1 ? 'part waits' : 'parts wait'} for your confirmation</strong> <span class="m">${esc(names)}</span>` : '';
  const ownTxt = nOwn ? `${n ? ' · ' : ''}<strong>${pinsNum(nOwn)} ${nOwn === 1 ? 'part needs' : 'parts need'} your own look</strong> <span class="m">${esc(own.map(x => refsLabel(x.refs)).join(', '))}</span>` : '';
  const auto = '';       // a part that matches only its library model waits like any other (W14): no separate count
  const fetch = w.fetchable ? btn(dfmRecheckBusyNow() ? 'Fetching…' : 'Fetch datasheets', {kind: 'line', size: 'sm', act: 'recheck-pins', title: 'The tool downloads the datasheet itself and checks the pins against it'}) : '';
  return `<div class="pins-bar" role="status"><span class="pins-bar-t">${head}${ownTxt}${auto}</span>${pinsConfirmAllBtn()}${fetch}</div>`;
}
/* ONE list "check these by hand before the schematic": the parts whose linked datasheet the tool could not read (server: waiting.by_hand, a subset of the
   waiting parts, so never a second count). Shown inside the waiting chip's own panel; each name opens its datasheet, fitted to the width. */
function pinsByHandHTML(w) {
  const h = (w && w.by_hand) || [];
  if (!h.length) return '';
  const one = x => (x.datasheet ? btn('', {kind: 'link', src: x.datasheet, html: `<span class="m">${esc(refsLabel(x.refs))}</span>`, title: 'Open the datasheet: look at the pin table yourself'}) : `<span class="m">${esc(refsLabel(x.refs))}</span>`);
  return `<p><strong>Check by hand: ${h.length} ${h.length === 1 ? 'datasheet' : 'datasheets'} the tool could not read</strong> ${h.map(one).join(' ')}</p>`;
}
/* a part whose datasheet the agent read opens its pin plan, where the proof is */
function pcRead(lines) { const k = (lines || [])[0], c = typeof pcLine === 'function' && pcLine(k); return c && c.verdict ? pcBtn(k, {kind: 'line', size: 'sm'}) : ''; }
function pinsWaitingChip() {       // the same facts as the bar, as a chip of the notice area; its two buttons are in its panel: Fetch datasheets first (filled), Accept all as the second way
  const w = pinsWaiting();
  if (!w || !(w.questions || (w.by_hand || []).length)) return null;
  const n = pinsCount('to_confirm'), nOwn = pinsCount('conflicts');
  const fetch = w.fetchable ? btn(dfmRecheckBusyNow() ? 'Fetching…' : 'Fetch datasheets', {kind: 'pri', size: 'sm', act: 'recheck-pins', title: 'The tool downloads the datasheet itself and checks the pins against it'}) : '';
  const hand = (w.by_hand || []).length;
  const label = [n ? `${pinsNum(n)} ${n === 1 ? 'part waits' : 'parts wait'} for your confirmation` : '', nOwn ? `${pinsNum(nOwn)} ${nOwn === 1 ? 'part needs' : 'parts need'} your own look` : '', !n && !nOwn && hand ? `${hand} ${hand === 1 ? 'datasheet' : 'datasheets'} to check by hand` : ''].filter(Boolean).join(' · ');
  const g = pinsBulkGroups(), own = (w.groups || []).filter(x => x.own_look);
  const names = g.slice(0, 6).map(x => refsLabel(x.refs)).join(', ') + (g.length > 6 ? ` and ${g.length - 6} more` : '');
  const panel = `<p>${n ? `<strong>${esc(label.split(' · ')[0])}</strong> <span class="m">${esc(names)}</span>` : ''}${nOwn ? `${n ? '<br>' : ''}<strong>${pinsNum(nOwn)} ${nOwn === 1 ? 'part needs' : 'parts need'} your own look</strong> <span class="m">${esc(own.map(x => refsLabel(x.refs)).join(', '))}</span>` : ''}</p>${pinsByHandHTML(w)}<p class="muted">Pins nobody has checked against a datasheet. Accept them as drawn (each stays listed as an accepted risk and can be revoked), or fetch the datasheets.</p>`;
  // C42: one clear action per part inside the chip's own panel, so the header's "N parts' pins to check" leads to the place where they are checked
  const rowsHTML = (w.groups || []).map(x => `<li class="unv-row"><span class="m">${esc(refsLabel(x.refs))}</span> ${esc(x.mpn || '')}${x.count > 1 ? ` <span class="muted">×${x.count}</span>` : ''} ${(typeof pcRead === 'function' && pcRead(x.lines)) || btn(x.own_look ? 'Look at the conflict' : (x.kind === 'polarised' ? 'Confirm polarity' : 'Confirm pins'), {kind: 'line', size: 'sm', act: 'confirm-pins', line: x.id, title: 'See the datasheet page next to the pins; one click records your decision'})}</li>`).join('');
  const panel2 = panel + (rowsHTML ? `<ul class="pins-rows">${rowsHTML}</ul>` : '');
  const mine = {k: 'pins:wait', type: 'problem', tone: 'warn', label, title: 'Pins nobody has checked against a datasheet', panel: panel2, acts: (fetch + (typeof pcReadAllBtn === 'function' ? pcReadAllBtn(fetch ? {kind: 'line'} : {}) : '') + pinsConfirmAllBtn()) || undefined};
  return (typeof nowChip === 'function' && nowChip('bom:pins', 'bom', {k: 'pins:wait', panel: panel2, acts: mine.acts})) || mine;       // the header's words for the same fact
}
function dfmRecheckBusyNow() { return typeof dfmRecheckBusy !== 'undefined' && dfmRecheckBusy; }
/* a row that needs its own look (a mismatch): its own pin button (the quick preview and the part panel) */
function pinsOwnLookBtn(key, o) {
  const l = (S.bom || []).find(b => b.key === key);
  return l && l.pins_status === 'mismatch' ? btn('Confirm pins', {...o, act: 'confirm-pins', line: key, title: 'Look at the conflict, then one click'}) : '';
}

/* The datasheet opens at the pin page, fitted to the width of the frame with the viewer's own sidebar closed (PDF open parameters), in a
   dialog that takes nearly the whole window: the page is readable without a click or a scroll. The pin table sits beside it in sheet
   order, so each row can be compared with the page one after the other. */
const PINS_PDF_PARAMS = 'zoom=page-width&view=FitH&pagemode=none&navpanes=0';
function pinsDocUrl(doc, page) { return `/api/source/${encodeURIComponent(doc.name)}?${q()}#page=${page || 1}&${PINS_PDF_PARAMS}`; }
function pinsNoCite(doc) { return `${doc.name} cannot be recorded as evidence: ${doc.cite_why || 'the tool cannot read the file'}.`; }
/* what the on-your-word question says first: why no datasheet page can be recorded */
function pinsWordText(doc) {
  return (doc && doc.citable === false ? pinsNoCite(doc) : 'There is no datasheet page to record.') + ' This is kept as an accepted risk. Pick why it is fine.';
}
function pinsDialogHTML(d, page) {
  const doc = (d.docs || [])[0];
  const pages = doc ? doc.candidate_pages : [];
  const nopin = doc && doc.no_pin_text ? `<p class="warn-t pins-note">${esc(doc.name)} has no pin table (it may be a drawing). It cannot be cited as a datasheet page.</p>` : '';
  const bad = doc && doc.quality && doc.quality.state !== 'good'
    ? `<p class="warn-t pins-note">${esc(doc.quality.why || 'The text of this datasheet cannot be read by the tool')}. Look at the page yourself.</p>` : '';
  const left = doc
    ? `<div class="pins-doc"><div class="pins-pages">${pages.length ? 'Pin pages: ' + pages.map(p => `<button type="button" class="btn sm${p === page ? ' pri' : ''}" data-pins-page="${p}">p.${p}</button>`).join(' ') : '<span class="muted">No pin page found by text: scroll the datasheet.</span>'}
       <a class="pins-open" href="${pinsDocUrl(doc, page)}" target="_blank" rel="noopener">Open in a new tab</a></div>
       <iframe class="pins-frame" title="${esc(doc.name)}" src="${pinsDocUrl(doc, page)}"></iframe></div>`
    : `<div class="pins-doc pins-nodoc"><p class="muted">${d.missing_doc
      ? `The datasheet ${esc(d.missing_doc)} is linked to this part but its file is not on this computer, so there is no page to compare with. Attach the file on the Sources page.`
      : 'No datasheet is linked to this part, so there is no page to compare with.'}</p>
       <p class="muted">Pins match accepts the pins as they are drawn. It is kept as an accepted risk and can be revoked.</p></div>`;
  const rows = (d.pins || []).map(p => `<tr><td class="m">${esc(p.ref)}</td><td class="m">${esc(p.num)}</td><td class="m">${esc(p.name)}</td><td>${p.net ? `<span class="m">${esc(p.net)}</span>` : '<span class="muted">—</span>'}</td>
    <td><label class="pins-wrong"><input type="checkbox" data-pin-wrong="${esc(p.num)}"> wrong</label></td></tr>`).join('');
  const noCite = doc && doc.citable === false
    ? `<p class="warn-t pins-note">${esc(pinsNoCite(doc))} Pins match will keep this as an accepted risk, not as a datasheet check.</p>` : '';
  const why = d.polarised ? '<p class="muted pins-note">Diode or LED: check which pin is the anode and which the cathode.</p>' : (d.issues ? `<p class="muted pins-note">${esc(d.issues)}</p>` : '');
  const pc = d.pad_check;
  const pads = pc ? `<div class="pins-pads"><p class="muted pins-note">${esc(pc.note)}</p>${pc.rows.length ? `<ul class="pins-padrows">${pc.rows.map(r => `<li><span class="m">${esc(r.pad)}</span> ${esc(r.why)}</li>`).join('')}</ul>` : ''}</div>` : '';
  return `<form method="dialog"><h2>Confirm pins of ${esc(refsLabel(d.refs))} <span class="muted">${esc(d.mpn)}</span></h2>
    <div class="pins-body">${left}<div class="pins-tbl-w"><table class="tbl pins-tbl"><thead><tr><th>Part</th><th>Pin</th><th>Name</th><th>Net</th><th></th></tr></thead><tbody>${rows}</tbody></table>${pads}${why}${nopin}${bad}${noCite}</div></div>
    <div class="acts"><button type="button" class="btn" data-cancel>Cancel</button><button type="submit" class="btn pri" value="ok">Pins match</button></div></form>`;
}
/* The reason a risk is accepted is PICKED, never typed (one click); the choice is stored exactly as worded. */
const PINS_KNOW = 'I know this pinout (a standard pinout)';
const PINS_WHY = [PINS_KNOW, 'Will check on the assembled board', 'Same part as a verified one', 'Accept the risk: not critical'];
/* what the window shows, in words, for the chat opened beside it (the page itself is a PDF the browser draws) */
function pinsScreen(d, page, dlg) {
  const doc = (d.docs || [])[0], wrong = [...dlg.querySelectorAll('[data-pin-wrong]:checked')].map(x => x.dataset.pinWrong);
  return {title: `Confirm pins of ${refsLabel(d.refs)}`, part: (d.refs || [])[0] || '', text: [doc ? `Datasheet beside the pins: ${doc.name}, opened at page ${page}` : 'No datasheet page to compare with',
    ...(d.pins || []).map(p => `${p.ref} pin ${p.num} ${p.name}: ${p.net ? 'net ' + p.net : 'not connected'}`), wrong.length ? 'Ticked as wrong: ' + wrong.join(', ') : '', d.issues || ''].filter(Boolean).join('\n')};
}
let pinsOpen = false;
async function pinsConfirm(key) {
  if (pinsOpen) return;
  pinsOpen = true;
  try {
    const d = await api('/api/pins/confirm-data?line=' + encodeURIComponent(key));
    if (!d.wired) { toast(`Nothing to confirm yet: no pin of ${refsLabel(d.refs)} is wired. It is asked about once a pin is connected.`); return; }
    const doc = (d.docs || [])[0];
    let page = doc && doc.candidate_pages.length ? doc.candidate_pages[0] : 1;
    const dlg = document.createElement('dialog');
    dlg.className = 'dlg pins-dlg';
    const paint = () => { dlgPaint(dlg, pinsDialogHTML(d, page)); dlg.querySelector('[data-cancel]').addEventListener('click', () => dlg.close('cancel')); };
    paint();
    dlg.addEventListener('click', e => {
      const b = e.target.closest && e.target.closest('[data-pins-page]');
      if (b) { const wrong = [...dlg.querySelectorAll('[data-pin-wrong]:checked')].map(x => x.dataset.pinWrong); page = Number(b.dataset.pinsPage); paint(); wrong.forEach(n => { const c = dlg.querySelector(`[data-pin-wrong="${CSS.escape(n)}"]`); if (c) c.checked = true; }); }
    });
    const result = await new Promise(resolve => {
      dlg.addEventListener('close', () => {
        const wrong = [...dlg.querySelectorAll('[data-pin-wrong]:checked')].map(x => x.dataset.pinWrong);
        const ok = dlg.returnValue === 'ok';
        dlg.remove();
        resolve(ok ? {wrong, page} : null);
      });
      document.body.appendChild(dlg);
      dlg.showModal();
      chatDock(dlg, {read: () => pinsScreen(d, page, dlg)});
      dlg.querySelector('button[value="ok"]').focus();
    });
    if (!result) return;
    if (doc && doc.pages && result.page > doc.pages && !result.wrong.length) { toast(`Page ${result.page} is past the last page of ${doc.name} (${doc.pages} pages): pick a page inside the datasheet`); return; }       // never cite a page other than the one the student picked
    const ev = doc && doc.citable !== false && !result.wrong.length ? [{doc: doc.name, sha256: doc.sha256, page: result.page}] : [];     // a file the server will not take as evidence goes through the one-click reason
    let reason = '';
    if (!ev.length && !result.wrong.length) {        // no datasheet page to cite: the student's own sentence is the record
      reason = await askPick({title: `Accept ${refsLabel(d.refs)} on your word?`, text: pinsWordText(doc), choices: PINS_WHY});
      if (!reason) return;
    }
    const r = await pinsWhile(async () => { const x = await api('/api/pins/confirm', {line: key, evidence: ev, wrong: result.wrong, ...(reason ? {reason} : {}), ...(reason === PINS_KNOW ? {basis: 'user_knowledge'} : {})}); await refresh(true); return x; });
    render(true);
    toast(r.flagged ? `Marked pin ${r.flagged.join(', ')} as wrong: the part stays in the list`
      : r.changed === false && r.decision ? `Nothing changed: no datasheet page was cited, the decision stays ${PIN_BASIS[r.decision.basis] || r.decision.basis}` : 'Pins confirmed');
  } finally { pinsOpen = false; }
}
onAct('confirm-pins', async (el, d) => { await pinsConfirm(d.line); });
/* One part, reversible: done at once with Undo (the product's rule for a one-item change: BOM delete, chat changes, accept-all).
   Undo puts the exact record back (basis, reason, evidence, time), not a new decision. */
onAct('revoke-pins', async (el, d) => {
  let r = null;
  await pinsWhile(async () => { r = await api('/api/pins/revoke', {line: d.line}); await refresh(true); });
  render(true);
  const prev = r && r.previous;
  toast('Decision revoked: the pins are unverified again; the order gate counts this part again', prev && r.changed ? {label: 'Undo', onClick: async () => {
    const x = await api('/api/pins/restore', {line: d.line, previous: prev}, {soft: true});
    if (!x || x.error) { toast((x && x.error) || "Couldn't put the decision back.", null, {bad: true}); return; }
    await refresh(true); render(true);
    toast('Decision restored: the part is checked again');
  }} : undefined);
});
/* One click. Only when the line holds a part nothing but the student's word settles (an IC with no datasheet check) is the click
   asked once more, naming those parts: that is a real engineering check the click would skip. Anything else is done at once, with Undo. */
function pinsAcceptTitle(n, w) {
  const one = (pinsBulkGroups()[0] || {}).refs || [];
  return `Accept ${n === 1 && one.length === 1 ? one[0] : n + ' parts'} on your word?`;
}
function pinsAcceptText(blind) {
  return `${blind.join(', ')}: no datasheet pin table was checked for ${blind.length === 1 ? 'this part' : 'these parts'}. Every part accepted here stays listed as an accepted risk and can be revoked.`;
}
onAct('accept-all-pins', async () => {
  const w = pinsWaiting();
  const lines = w ? w.bulk || [] : ((S.pin_decisions || {}).remaining || []).map(r => r.line);
  if (!lines.length) return;
  const blind = w ? w.blind || [] : [];
  // No datasheet pin table backs this click, so the student says in a sentence why it is fine: that sentence is the record. Never invented.
  const n = pinsCount('to_confirm') || blind.length || lines.length;
  const named = blind.length > 0;
  const ask = {title: named ? pinsAcceptTitle(n, w) : `Accept ${n === 1 ? 'this part' : n + ' parts'} on your word?`,
    text: (named ? pinsAcceptText(blind) : 'It stays listed as an accepted risk and can be revoked.') + ' One pick covers all of them.', choices: PINS_WHY};
  const reason = await askPick(ask);
  if (!reason) return;
  let r = null;
  await pinsWhile(async () => { if (typeof render === 'function') render(true); r = await api('/api/pins/accept-all', {confirm: true, lines, reason, ...(reason === PINS_KNOW ? {basis: 'user_knowledge'} : {})}); await refresh(true); });
  if (typeof render === 'function') render(true);
  const done = (r && r.accepted) || lines;
  toast(`${done.length} ${done.length === 1 ? 'part' : 'parts'} accepted on your word (listed as accepted risks)`, {label: 'Undo', onClick: async () => {
    for (const l of done) await api('/api/pins/revoke', {line: l});
    await refresh(true);
    toast('Decisions revoked: the pins are unverified again');
  }});
});

/* C42: the header's "N parts' pins to check" opens the BOM page with the pins chip already open and flashing: the list of parts, each with its own button, is right there. */

