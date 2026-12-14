/* PCB Advisor UI - "Saved in Altium" banner and Update from Altium.
   The state the page polls every few seconds carries S.altium_changes (scripts/altium_watch.py): the SchDoc / PcbDoc files the student
   saved in Altium that the system has not taken in yet. Only saved files count: what is not saved in Altium never shows here.
   The banner shows by itself, with no reload. Update from Altium first shows what it would change in the netlist (GET /api/altium/sync),
   then applies it on the student's click (POST /api/altium/sync). */

let altPreview = null, altBusy = false, altErr = '';

const altList = (items, n) => items.slice(0, n || 6).join(', ') + (items.length > (n || 6) ? ` and ${items.length - (n || 6)} more` : '');

function altPreviewHTML(pv) {
  const rows = [];
  for (const p of pv.pins || []) rows.push(`<li><b>${esc(p.ref)}</b> pin ${esc(p.pin)}${p.name && p.name !== p.pin ? ' (' + esc(p.name) + ')' : ''}: ${esc(p.before || 'open')} → <b>${esc(p.after || 'open')}</b></li>`);
  for (const a of pv.added || []) rows.push(`<li><b>${esc(a.ref)}</b> added${a.comment ? ' (' + esc(a.comment) + ')' : ''}${a.in_bom ? '' : ' — not in the BOM yet'}</li>`);
  for (const r of pv.removed || []) rows.push(`<li><b>${esc(r.ref)}</b> deleted${r.in_bom ? ' — its BOM line gets a delete card to approve' : ''}</li>`);
  // the student's own change comes first and in full: a value they changed in Altium is a row like the others (the BOM keeps its value)
  // no baseline (an Altium project the system never drew): the differences are listed under one plain heading, not as "your changes"
  const vrows = (pv.values || []).map(v => `<li><b>${esc(v.ref)}</b> value ${esc(v.altium)} in Altium, the BOM says ${esc(v.bom)} (the BOM is not changed)</li>`);
  if (!pv.no_baseline) rows.push(...vrows);
  const noBase = pv.no_baseline && vrows.length ? `<p>Differences between Altium and the system:</p><ul class="alt-rows">${vrows.join('')}</ul>` : '';
  const extra = [];
  if ((pv.untracked || []).length) extra.push('On a sheet the system does not track (not taken in): ' + esc(altList(pv.untracked.map(u => u.ref))));
  if (pv.board_changed) extra.push('The board was saved too: earlier board check results are out of date. Run Check board again after the update.');
  const body = (rows.length ? `<p>The netlist will follow the saved schematic:</p><ul class="alt-rows">${rows.join('')}</ul>`
    : (noBase ? '' : '<p>The schematic netlist does not change.</p>')) + noBase;
  const before = (pv.values_before || []).length
    ? `<details class="alt-before"><summary>Already different before (${pv.values_before.length})</summary><ul class="alt-rows">` +
      pv.values_before.map(v => `<li><b>${esc(v.ref)}</b> value ${esc(v.altium)} in Altium, the BOM says ${esc(v.bom)}</li>`).join('') + '</ul></details>' : '';
  return `<div class="alt-pv">${body}${before}${extra.map(t => `<p class="alt-x">${t}</p>`).join('')}` +
    `<div class="acts">${btn('Apply', {kind: 'pri', size: 'sm', 'data-alt-apply': '1'})}${btn('Cancel', {size: 'sm', kind: 'link', 'data-alt-cancel': '1'})}</div></div>`;
}

function altiumChangesShow() {
  const host = $('#altium-changes');
  if (!host) return;
  const ch = (S && S.altium_changes) || {};
  const files = (ch.changed || []).map(c => c.file);
  if (ch.busy || (!files.length && !altPreview && !altErr)) {
    if (!host.hidden) { host.hidden = true; host.innerHTML = ''; host.dataset.k = ''; }
    return;
  }
  let html;
  if (altPreview) {
    html = banner({tone: 'info', html: `<b>Update from Altium</b>${altPreviewHTML(altPreview)}`, cls: 'alt-bar'});
  } else {
    const what = (ch.kinds || []).length === 1 ? (ch.kinds[0] === 'board' ? 'the board' : 'the schematic') : 'the schematic and the board';
    const msg = `<b>Saved in Altium:</b> ${esc(altList(files, 3))}. The system still shows ${what} as it was before. ` +
      (altErr ? `<span class="alt-err">${esc(altErr)}</span>` : '');
    html = banner({tone: 'warn', html: msg, cls: 'alt-bar',
                   actions: btn(altBusy ? 'Reading…' : 'Update from Altium', {kind: 'pri', size: 'sm', 'data-alt-update': '1', disabled: altBusy, why: 'Reading the files'})});
  }
  if (host.dataset.k !== html) { host.dataset.k = html; host.innerHTML = html; }
  host.hidden = false;
  host.onclick = altiumChangesClick;
}

async function altiumChangesClick(e) {
  if (e.target.closest('[data-alt-cancel]')) { altPreview = null; altiumChangesShow(); return; }
  if (e.target.closest('[data-alt-update]')) {
    if (altBusy) return;
    altBusy = true; altErr = ''; altiumChangesShow();
    try {
      const pv = await api('/api/altium/sync');
      if (!pv.ok) { altErr = pv.why || 'The files could not be read. Nothing was changed.'; }
      else if (!pv.count && !(pv.values || []).length && !(pv.untracked || []).length && !pv.board_changed) { await altiumApply(); return; }
      else altPreview = pv;
    } catch (err) { altErr = 'The files could not be read. Nothing was changed.'; }
    finally { altBusy = false; }
    altiumChangesShow();
    return;
  }
  if (e.target.closest('[data-alt-apply]')) await altiumApply();
}

async function altiumApply() {
  altBusy = true;
  try {
    const r = await api('/api/altium/sync', {});
    altPreview = null; altErr = '';
    if (r && r.state) { setState(r.state); render(true); }
    toast(r && r.pins !== undefined ? 'Updated from Altium.' : 'Updated.');
  } catch (err) {
    altPreview = null;
    altErr = (err && err.message) || 'The update did not happen. Nothing was changed.';
  } finally { altBusy = false; }
  altiumChangesShow();
}
