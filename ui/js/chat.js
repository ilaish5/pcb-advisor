/* PCB Advisor UI - chat: header and conversation list, messages, proposal cards, composer, suggestions, askAbout, sending.
   The chat is one column that shows on every view. State it owns: askCtx (the context chip), chatError, the working timer,
   the progress poll, the queue of messages typed while the agent works.
   Server data it reads: S.chat, S.sessions (each with `last`), S.proposals. Globals other files rely on: askAbout, send,
   renderChat, renderChatChip, switchSession, openPart, diffHTML.
   Names here are prefixed (chat*, CHAT_*, prop*) because every ui/js file shares one global scope. */

/* ---------- the context chip ---------- */
/* What an "Ask" can point at. `mono`: the label is a designator, net or file name. `q`: the question put in an empty box. */
const CHAT_CHIPS = {
  part: {name: 'Part', mono: true, q: 'What should I check on this part?'},
  net: {name: 'Net', mono: true, q: 'What is this net connected to?'},
  file: {name: 'File', mono: true, q: 'What does this file say that matters for my board?'},
  dfm: {name: 'DFM finding', mono: false, q: 'Is this a real issue, and how would I fix it?'},
  rule: {name: 'Rule', mono: false, q: 'Should I change this rule?'},
  zone: {name: 'Zone', mono: false, q: 'Is this a good place for these parts?'},
};
let askCtx = null;                        // the chip in the composer: {kind, id, label}
let chatError = null;                     // a send that never reached an answer: {message, text, ctx, session}
let chatTimer = null, chatSince = 0;      // the "Working… 12 s" clock
const CHAT_IDLE_SAY = 60;       // seconds with no new step before the page says so
let chatProgAt = 0;
let chatPoller = null, chatPolling = false, chatProg = null;   // GET /api/chat/progress, once a second while pending: {current, steps, ...}
let chatStopping = false, chatStepsOpen = false;               // Stop was pressed; the turn's "Steps (n)" list is open (closed at each new turn)
let chatAtEnd = true;                     // the student is at the end of the thread: new content keeps it in view
let chatQueue = [], chatQid = 0;          // typed while the agent works: [{id, text, ctx, session}], sent as one message when the turn ends
let chatTail = null;                      // while the thread is drawn: the newest agent record, the only one whose cards have buttons
let chatSeen = {session: null, count: 0}; // what the thread showed last, so only really new messages are announced
let chatHtml = '';                        // the thread's markup as last written, to leave the DOM alone when nothing changed
let chatLead = null;                      // while the thread is drawn: the one pending proposal whose Approve is the primary button

function chatSetChip(ctx) {
  askCtx = ctx;
  renderChatChip();
  chatSugs();
}
function chatChip() { return askCtx; }
function renderChatChip() {
  const el = $('#chat-chip');
  if (!el) return;
  const scr = !chatChip() && typeof dock !== 'undefined' && dock.open ? chatScreen() : null;       // in a window: what the message will be about
  const c = chatChip() || (scr && scr.title ? {kind: 'screen', id: scr.title, label: scr.title} : null);
  const key = c ? [c.kind, c.id, c.label].join('|') : '';
  if (el.dataset.k === key) return;                           // the poll must not rebuild a chip whose × has focus
  el.dataset.k = key;
  if (!c) { el.hidden = true; el.innerHTML = ''; return; }
  const k = CHAT_CHIPS[c.kind] || {};
  el.hidden = false;
  el.innerHTML = `<span class="chip-t${k.mono ? ' m' : ''}" title="${esc((k.name || 'About') + ': ' + c.id)}">${esc(c.label)}</span>` +
    (c.kind === 'screen' ? '' : `<button type="button" class="chip-x" data-act="clear-chip" title="Remove context" aria-label="Remove context: ${esc(c.label)}">${icon('x', 's')}</button>`);
}

/* The one entry point for every "Ask" button in the app.
   ctx = {kind: 'part'|'net'|'file'|'dfm'|'rule'|'zone', id, label, text?}. Sets the chip, shows the chat, focuses the box.
   An empty box gets a default question (ctx.text, else one per kind); a draft is never overwritten. */
function askAbout(ctx) {
  if (!ctx) return;
  const kind = CHAT_CHIPS[ctx.kind] ? ctx.kind : null;
  const id = String(ctx.id ?? ctx.label ?? '').trim();
  if (ctx.send && ctx.text && kind && id) {      // a button's own question: sent at once, marked generated (the reply language follows what the student typed)
    if (typeof showChat === 'function') showChat();
    setView('chat');
    send(ctx.text, {ctx: {kind, id, label: String(ctx.label || id)}, generated: true});
    return;
  }
  if (kind && id) chatSetChip({kind, id, label: String(ctx.label || id)});
  if (typeof showChat === 'function') showChat();
  setView('chat');
  const inp = $('#input');
  if (!inp) return;
  const fresh = !inp.value.trim();
  if (fresh) {
    const q = ctx.text || (kind ? CHAT_CHIPS[kind].q : '');
    if (q) inp.value = q;
  }
  chatAutosize();
  chatUpdateSend();
  inp.focus({preventScroll: true});
  if (fresh && inp.value) inp.select(); else inp.setSelectionRange(inp.value.length, inp.value.length);
}

/* ---------- small helpers ---------- */
/* a message as one line of plain text: citations and refs lose their markup */
const chatPlain = t => String(t || '').replace(/\{\{src:([^|}]+)(?:\|[^}]*)?\}\}/g, '$1').replace(/\{\{ref:([^}]+)\}\}/g, '$1')
  .replace(/[*`]/g, '').replace(/\s+/g, ' ').trim();
function chatWhen(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return '';
  return d.toDateString() === new Date().toDateString()
    ? d.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'})
    : whenText(iso);          // the one date rule (kit/core): the year is always there
}
const chatDir = html => html.replace(/<(p|ul|ol)>/g, '<$1 dir="auto">');    // each paragraph picks its own direction
function currentRow() { return (S.sessions || []).find(r => r.id === S.session) || {}; }
/* the readable name of what a conversation is anchored to: a part's refs ("F1", "C3 +21"); a DFM or net conversation says it in its title */
function chatAnchor(row) {
  if (!row.anchor || /^dfm:/.test(row.anchor)) return '';
  const l = lineByKey(row.anchor) || lineOfRef(row.anchor);
  if (!l || !l.refs || !l.refs.length) return '';
  return l.refs.length > 2 ? `${l.refs[0]} +${l.refs.length - 1}` : l.refs.join(', ');
}
function chatLastUser() {
  for (let i = S.chat.length - 1; i >= 0; i--) if (S.chat[i].role === 'user') return S.chat[i];
  return null;
}
const chatCtxOf = m => m.source ? {kind: 'file', id: m.source, label: m.source} : m.about ? {...m.about} : null;

/* ---------- proposal cards ---------- */
const PROP_LABEL = {lcsc: 'LCSC code', mpn: 'MPN', manufacturer: 'Manufacturer', package: 'Package', value: 'Value', description: 'Description',
  note: 'Note', datasheet: 'Datasheet', dnp: 'Not-fitted flag', nobuy: 'Not-bought flag', refs: 'Designators', role: 'Role', library: 'Library', sheet: 'Sheet', cpl_rotation: 'CPL rotation (added in pick and place)'};
const propLabel = k => PROP_LABEL[k] || FIELD[k] || k;
const propLower = s => /^[A-Z]{2,}/.test(s) ? s : s.charAt(0).toLowerCase() + s.slice(1);
const propShow = (v, k) => k === 'cpl_rotation' ? (Number(v) ? `${Number(v) > 0 ? '+' : ''}${Number(v)}°` : 'none') : Array.isArray(v) ? v.join(', ') : typeof v === 'boolean' ? (v ? 'yes' : 'no') : (v === null || v === undefined) ? '' : String(v);
const propPlural = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;

/* A delete proposal (store.delete_spec): null, or {whole, refs} - the refs it takes off its line (all of them for the whole line). */
function propDelete(p) {
  if (!p || p.kind === 'idea_diagram') return null;
  const c = p.changes || {};
  if (!(c.deleted || c.remove || String(p.kind || '').startsWith('delete'))) return null;
  const all = (p.before && p.before.refs) || ((lineByKey(p.line) || {}).refs) || [p.line];
  const part = Array.isArray(c.remove) ? c.remove : Array.isArray(c.refs) ? c.refs : null;
  return part && part.length && part.length < all.length ? {whole: false, refs: part} : {whole: true, refs: all};
}
const propDeleteText = (p, del) => del.whole ? `delete line ${p.line} (${del.refs.join(', ')})` : `remove ${del.refs.join(', ')} from line ${p.line}`;

/* The fields a proposal really changes: a value equal to the current one (after trimming) is not a change and is not listed or counted. */
function propChangedKeys(p) {
  const keys = Object.keys(p.changes || {});
  if (p.new || !p.before) return keys;
  return keys.filter(k => propShow(p.before[k], k).trim() !== propShow(p.changes[k], k).trim());
}

/* The title word of a changed field. A list that grows or shrinks says by how much: the designators are the quantity ("quantity 3 to 4"). */
function propKeyLabel(p, k) {
  const was = p.before && p.before[k], now = p.changes && p.changes[k];
  if (p.new || !Array.isArray(was) || !Array.isArray(now) || was.length === now.length) return propLabel(k);
  return k === 'refs' ? `quantity ${was.length} to ${now.length}` : `${propLabel(k)} (${was.length} to ${now.length})`;
}

/* How many blocks and links a diagram proposal touches: added, removed or moved/renamed, compared with what is on the canvas now. */
function propDiagramDelta(p) {
  const ch = p.changes || {}, bf = p.before || {};
  const nd = ch.diagram || {shapes: ch.shapes, connectors: ch.connectors};
  const od = bf.diagram || {};
  const touched = (next, prev, sig) => {
    if (!Array.isArray(next)) return 0;
    const before = new Map((prev || []).map(x => [x.id, sig(x)]));
    const seen = new Set();
    let n = 0;
    for (const x of next) { seen.add(x.id); if (before.get(x.id) !== sig(x)) n++; }
    for (const id of before.keys()) if (!seen.has(id)) n++;
    return n;
  };
  const shape = s => JSON.stringify([s.type, s.text, Math.round(s.x), Math.round(s.y), Math.round(s.w), Math.round(s.h)]);
  const conn = c => JSON.stringify([c.from, c.to, c.label || '']);
  let blocks = touched(nd.shapes, od.shapes, shape), links = touched(nd.connectors, od.connectors, conn);
  if (Array.isArray(ch.blocks)) blocks += touched(ch.blocks, bf.blocks, b => JSON.stringify(b));      // the older block/link format
  if (Array.isArray(ch.links)) { const lk = l => `${l.from}>${l.to}`; links += touched(ch.links.map(l => ({...l, id: lk(l)})), (bf.links || []).map(l => ({...l, id: lk(l)})), l => JSON.stringify(l)); }
  return {blocks, links};
}
function propDiagramText(p) {
  const {blocks, links} = propDiagramDelta(p);
  const bits = [blocks && propPlural(blocks, 'block'), links && propPlural(links, 'link')].filter(Boolean);
  return bits.length ? `Diagram: ${bits.join(', ')} changed` : 'Diagram: update proposed';
}

/* The card for one agent proposal (a BOM line change or a diagram change). Pending: heading, the change, why, Approve / Reject.
   Decided: one line. Approve and Reject carry data-decide + data-pid, the generic route in core.js. */
function diffHTML(p) {
  if (!p) return '';
  const diagram = p.kind === 'idea_diagram';
  const keys = propChangedKeys(p);
  const ref = diagram ? '' : ((lineByKey(p.line) || {}).refs || [p.line])[0];
  const refBtn = ref ? `<button type="button" class="ref" data-ref="${esc(ref)}">${esc(p.new ? p.line : ref)}</button>` : '';
  const labels = keys.map(k => propKeyLabel(p, k));
  const del = propDelete(p);
  if (del) return propDeleteHTML(p, del);
  const what = labels.length > 2 ? propPlural(labels.length, 'field') : labels.map(propLower).join(' and ');
  if (p.status === 'approved' || p.status === 'rejected' || p.status === 'undone') {
    const ok = p.status === 'approved', undone = p.status === 'undone';
    const subj = diagram ? 'diagram changes' : `${refBtn} ${esc(p.new ? 'new line' : propLower(labels.join(', ')) || 'change')}`;
    const word = undone ? 'Undone' : ok ? (p.decided_by === 'auto' ? 'Done' : 'Approved') : p.decided_by === 'superseded' ? 'Replaced' : 'Rejected';
    const undo = ok ? btn('Undo', {kind: 'link', size: 'sm', icon: 'undo', act: 'undo-change', pid: p.id, title: 'Put it back how it was'}) : '';
    return `<div class="prop-done ${ok ? 'ok' : 'no'}"><span class="${ok ? 'ok-t' : ''}">${icon(ok ? 'check' : p.decided_by === 'superseded' ? 'minus' : 'x', 's')}</span><span>${word}: ${subj}</span>${undo}</div>`;
  }
  const pid = esc(p.id);
  const why = p.reason ? `<p class="why" dir="auto">${propNoSource(p) ? noSourceTag(true) + ' ' : ''}${esc(p.reason)}</p>` : '';
  const srcs = (p.sources || []).length ? `<p class="srcs">${p.sources.map(s => chip(s, '')).join(' ')}</p>` : '';
  // one primary in the thread: with several cards waiting, only the newest (nearest the box) has the filled Approve
  const lead = chatLead === null || chatLead === p.id;
  const acts = (extra) => `<div class="acts">${btn('Approve', {kind: lead ? 'pri' : 'line', size: 'sm', decide: 'approved', pid: p.id})}${btn('Reject', {size: 'sm', decide: 'rejected', pid: p.id})}${extra || ''}</div>`;
  if (diagram) {
    return `<div class="prop" data-pid="${pid}"><h4>${esc(propDiagramText(p))}</h4>${why}${srcs}` +
      acts(btn('Review on the canvas', {kind: 'link', act: 'review-diagram', cls: 'go'})) + '</div>';
  }
  const rows = keys.map(k => {
    const old = p.before ? propShow(p.before[k], k) : '', now = propShow(p.changes[k], k);
    const label = keys.length > 1 || p.library ? `<span class="k">${esc(propLabel(k))}</span> ` : '';
    return `<div class="row" dir="auto">${label}${old && !p.new ? `<s>${esc(old)}</s> &rarr; ` : ''}<b>${esc(now)}</b></div>`;
  });
  if (p.clears_offset) rows.push(`<div class="row"><span class="k">${esc(propLabel('cpl_rotation'))}</span> <span class="t">${esc(propShow(p.clears_offset, 'cpl_rotation'))} will be cleared (the part changes)</span></div>`);
  if (p.library) rows.push(`<div class="row"><span class="k">Library</span> <span class="t">Model from ${esc(p.library.model_source || 'the agent')}, needs your check</span></div>`);
  const title = p.new ? 'add a new line' : keys.length ? 'change the ' + what : 'change';
  const short = (p.role_finding ? `<p class="why" dir="auto">${tag('Check qty', 'warn')} ${esc(p.role_finding)}</p>` : '') +
    (p.role_finding && p.role_missing > 0 && p.line ? `<div class="acts">${btn('Propose the missing refs', {kind: 'line', size: 'sm', act: 'bom-propose-missing', line: p.line, title: 'Raises this card with the missing refs. You approve it as usual.'})}</div>` : '') +
    (p.linked_note ? `<p class="why" dir="auto">${tag('One move', 'warn')} ${esc(p.linked_note)}</p>` : '') +
    (p.count_warning ? `<p class="why" dir="auto">${tag('Check qty', 'warn')} ${esc(p.count_warning)}</p>${fixQtyBtn(p.id, p.line)}` : '') +
    (p.build_note ? `<p class="why" dir="auto">${tag(p.build_known ? 'Known to build' : 'Build not known', p.build_known ? 'ok' : 'warn')} ${esc(p.build_note)}</p>` : '');       // C13: a swap says whether the library build is known to make the replacement       // R3: the role suggests more parts than the card has: a warning, the card is not blocked
  const ck = p.checks || {};   // R3 / W13: the datasheet-mandated checks (crystal gm_crit, regulator Tj); they inform, Approve stays available
  const checks = (ck.flags || []).map(t => `<p class="why" dir="auto">${tag('Fails a datasheet check', 'warn')} ${esc(t)}</p>`).join('') +
    (ck.not_determined || []).map(t => `<p class="why" dir="auto">${tag('Not checked', '')} ${esc(t)}</p>`).join('');
  return `<div class="prop" data-pid="${pid}"><h4>${refBtn}: ${esc(title)}</h4><div class="chg">${rows.join('')}</div>${short}${checks}${why}${srcs}${acts()}</div>`;
}

/* A delete card: what goes (the line, its part, its refs). Approve is always the student's click (store: critical). */
function propDeleteHTML(p, del) {
  const text = propDeleteText(p, del);
  if (p.status === 'approved' || p.status === 'rejected' || p.status === 'undone') {
    const ok = p.status === 'approved', undone = p.status === 'undone';
    const word = undone ? 'Undone' : ok ? 'Approved' : 'Rejected';
    const undo = ok ? btn('Undo', {kind: 'link', size: 'sm', icon: 'undo', act: 'undo-change', pid: p.id, title: 'Put the line back'}) : '';
    return `<div class="prop-done ${ok ? 'ok' : 'no'}"><span class="${ok ? 'ok-t' : ''}">${icon(ok ? 'check' : p.decided_by === 'superseded' ? 'minus' : 'x', 's')}</span><span>${word}: ${esc(text)}</span>${undo}</div>`;
  }
  const b = p.before || {}, name = [b.value || b.description, b.mpn].filter(v => v && !/^[-–—\s]+$/.test(v)).join(' · ');
  const why = (p.linked_note ? `<p class="why" dir="auto">${tag('One move', 'warn')} ${esc(p.linked_note)}</p>` : '') + (p.reason ? `<p class="why" dir="auto">${esc(p.reason)}</p>` : '');
  const lead = chatLead === null || chatLead === p.id;
  return `<div class="prop" data-pid="${esc(p.id)}"><h4>${esc(text.charAt(0).toUpperCase() + text.slice(1))}</h4>` +
    `<div class="chg"><div class="row" dir="auto"><s>${esc(name || p.line)}</s></div></div>${why}` +
    `<div class="acts">${btn(del.whole ? 'Delete' : 'Remove', {kind: lead ? 'pri' : 'line', size: 'sm', decide: 'approved', pid: p.id})}${btn('Keep', {size: 'sm', decide: 'rejected', pid: p.id})}</div></div>`;
}

/* One-line summary of a proposal, for the lists inside a group. */
function propSummary(p) {
  if (p.kind === 'idea_diagram') return 'Diagram changes';
  const del = propDelete(p);
  if (del) return propDeleteText(p, del);
  const ref = ((lineByKey(p.line) || {}).refs || [p.line])[0];
  const keys = propChangedKeys(p).filter(k => k !== 'refs' || p.new);
  return `${p.new ? 'New ' : ''}${ref}: ${keys.map(k => propLabel(k).toLowerCase() + ' ' + propShow(p.changes[k], k)).join(', ')}`;
}
/* THE count of proposed BOM rows: lines = proposals that add or change a line (a delete and a diagram change are neither), parts = the refs they hold
   (stages.proposed_counts says the same on the server) */
function propRefsOf(p) { const c = p.changes || {}; return (Array.isArray(c.refs) && c.refs.length ? c.refs : null) || (lineByKey(p.line) || {}).refs || [p.line]; }
function propCounts(ps) {
  const rows = (ps || []).filter(p => p.kind !== 'idea_diagram' && !propDelete(p));
  return {lines: rows.length, parts: rows.reduce((n, p) => n + propRefsOf(p).length, 0)};
}
function propGroupTitle(ps) {
  const c = propCounts(ps), dia = ps.filter(p => p.kind === 'idea_diagram').length, del = ps.filter(propDelete).length;
  return [c.lines && lineCountText(c.lines, c.parts), del && propPlural(del, 'deletion'), dia && propPlural(dia, 'diagram change')].filter(Boolean).join(', ');
}
/* ---- the proposed parts as ONE list, shared by this card and the BOM page ----
   Ticks are kept per proposal id, not per place, so unticking a row on the BOM page also unticks it in the chat card.
   A part whose MPN or notes say "unverified" starts unticked until the student ticks it. */
const PROP_ALREADY = /already (approved|rejected|undone)/i;       // the server's answer to a second click on the same card
let propTicks = {};
function propIsUnverified(p) {
  const c = p.changes || {};
  return /unverified/i.test([c.mpn, c.notes, p.notes].filter(Boolean).join(' '));
}
function propTicked(id) {
  if (Object.prototype.hasOwnProperty.call(propTicks, id)) return propTicks[id];
  return false;          // U14: no card starts ticked; Approve all is the one-click batch, Approve selected takes what the student ticks
}
/* the line's own code stands beside the proposal only while the MPN stays; a code that names another part (code_mismatch) never does */
function propKnownLcsc(c, known) {
  if (c.mpn && c.mpn !== known.mpn) return '';
  const s = (known.supply || {}).LCSC || {};          // only LCSC's answer: another supplier's code is its own part number
  if (s.code_mismatch) return '';
  return known.lcsc || s.code || '';
}
function propRowOf(p, extra) {
  const c = p.changes || {}, f = k => (c[k] === undefined || c[k] === null ? '' : propShow(c[k], k));
  if (p.kind === 'idea_diagram') return {id: p.id, ref: 'Diagram', role: 'Diagram changes', reason: p.reason, checked: propTicked(p.id), ...extra};
  const del = propDelete(p);
  if (del) return {id: p.id, ref: refsLabel(del.refs) || p.line, role: propDeleteText(p, del), reason: p.reason, checked: propTicked(p.id), ...extra};
  const refs = propRefsOf(p);
  const ref = refs[0];
  // the LCSC code the proposal does not carry is the one the line already has, or the code the stock check found (the export has it too)
  const known = lineByKey(p.line) || lineOfRef(ref) || {};
  const lcsc = f('lcsc') || propKnownLcsc(c, known) || p.lcsc_match || '';
  // an edit names only what changes: the rest reads from the current line (unless the part number itself changes)
  const same = !p.new && (!c.mpn || c.mpn === known.mpn);
  const g = k => (c[k] === undefined && same && known[k] != null ? propShow(known[k], k) : f(k));
  return {id: p.id, ref: refsLabel(refs), qty: refs.length, isNew: !!p.new, mpn: g('mpn'), manufacturer: g('manufacturer'), package: g('package'), lcsc, value: g('value'),
    role: g('role'), reason: p.reason, nosrc: propNoSource(p), short: p.role_finding, warns: [p.count_warning], fixQty: !!p.count_warning, line: p.line, unverified: propIsUnverified(p), checked: propTicked(p.id), ...extra};
}
/* pending list: one row per proposal, with its tick */
/* C15: two or more cards of a list whose quantity is in doubt get ONE button for all of them, above the table, not one per row */
function propListHTML(ps, cls) {
  const rows = ps.map(p => propRowOf(p)), qty = rows.filter(r => r.fixQty);
  if (qty.length > 1) rows.forEach(r => { r.fixQty = false; });
  const all = qty.length > 1 ? `<div class="acts">${btn(`Ask the agent to fix the quantities (${qty.length})`, {kind: 'line', size: 'sm', act: 'prop-fix-qty-all', lines: qty.map(r => r.line).join(','), title: 'Asks the agent in the chat to correct these cards. You approve them as usual.'})}</div>` : '';
  return all + proposalTable(rows, {cls, stack: true});
}
onAct('prop-fix-qty-all', async (el, d) => {       // the same request as each card's own button, once for every card it names
  const lines = String(d.lines || '').split(',').filter(Boolean);
  if (!lines.length) return;
  const text = `The quantity on the proposal cards for ${lines.join(', ')} does not match each card's own text. Count the parts the requirements and each card's note describe, then send each card again with the right quantity (all refs).`;
  if (typeof pending !== 'undefined' && pending && chatQueue.some(q => q.text === text)) { toast('Already asked: it waits for the agent to finish its current work.', null, {bad: false}); return; }
  if (typeof showChat === 'function') showChat();
  setView('chat');
  send(text, {ctx: null, generated: true});
});
/* The same three buttons under every list: Approve selected (N), Reject selected, Approve all. `ids` are the list's proposals. */
function propUnverifiedIds(ids) {
  return ids.filter(id => { const p = (S.proposals || []).find(x => x.id === id); return p && propIsUnverified(p); });
}
function propActsHTML(ids, lead) {
  const n = ids.filter(propTicked).length;
  const unv = propUnverifiedIds(ids).length;       // Approve all takes these too, so the button says so
  const doubt = ids.filter(id => { const p = (S.proposals || []).find(x => x.id === id); return p && p.count_warning; }).length;      // C14: and the quantities still in doubt
  const allSays = [unv ? `${unv} unverified` : '', doubt ? `${doubt} ${doubt === 1 ? 'quantity' : 'quantities'} in doubt` : ''].filter(Boolean).join(', ');
  // the filled one is a button that works now: Approve selected once something is ticked, else Approve all (no card starts ticked, U14)
  return `<div class="acts prop-acts"${lead ? ' data-lead="1"' : ''}>${btn(`Approve selected (${n})`, {kind: lead && n ? 'pri' : 'line', size: 'sm', act: 'prop-decide', decision: 'approved', scope: 'selected', disabled: !n, why: 'Tick at least one change first.'})}` +
    `${btn('Reject selected', {size: 'sm', act: 'prop-decide', decision: 'rejected', scope: 'selected', disabled: !n, why: 'Tick at least one change first.'})}` +
    `${btn(allSays ? `Approve all (${allSays})` : 'Approve all', {kind: lead && !n ? 'pri' : 'line', size: 'sm', act: 'prop-decide', decision: 'approved', scope: 'all'})}</div>`;
}
/* after a tick changes: every copy of that tick, and every count and enabled state, follows the one shared state */
function propSyncUI() {
  document.querySelectorAll('input[data-ptick]').forEach(i => { i.checked = propTicked(i.dataset.ptick); });
  document.querySelectorAll('[data-pids]').forEach(box => {
    const n = box.dataset.pids.split(',').filter(Boolean).filter(propTicked).length;
    box.querySelectorAll('button[data-act="prop-decide"][data-scope="selected"]').forEach(b => {
      kitSetDisabled(b, !n, 'Tick at least one change first.');
      if (b.dataset.decision === 'approved') { const sp = b.querySelector('span'); if (sp) sp.textContent = `Approve selected (${n})`; }
    });
    box.querySelectorAll('.prop-acts[data-lead] button[data-act="prop-decide"][data-decision="approved"]').forEach(b => {       // the filled one follows the ticks
      const pri = (b.dataset.scope === 'selected') === n > 0;
      b.classList.toggle('pri', pri); b.classList.toggle('line', !pri);
    });
  });
}
onChange(t => t.dataset && t.dataset.ptick !== undefined, async e => { propTicks[e.target.dataset.ptick] = e.target.checked; propSyncUI(); });
onAct('prop-decide', async (el, d) => {
  const box = el.closest('[data-pids]');
  const all = box ? box.dataset.pids.split(',').filter(Boolean) : [];
  const ids = d.scope === 'all' ? all : all.filter(propTicked);
  if (!ids.length) { toast('Tick at least one change'); return; }
  // Approve all also approves the parts flagged Unverified (they start unticked): one confirm names them, once
  const unv = d.scope === 'all' && d.decision === 'approved' ? propUnverifiedIds(ids) : [];
  if (unv.length) {
    const list = unv.map(id => { const r = propRowOf((S.proposals || []).find(p => p.id === id)); return `${r.ref}: ${r.mpn || '(no part number)'}`; });
    const ok = await askChoice({title: `Approve ${unv.length} unverified ${unv.length === 1 ? 'part' : 'parts'}?`,
      text: 'The agent could not confirm these part numbers. They are approved with the rest.', list, yes: `Approve all ${ids.length}`, no: false});
    if (ok !== true) return;
  }
  const r = await api('/api/proposals/batch', {ids, decision: d.decision});
  setState(r); render(true);
  if (d.decision === 'approved' && typeof bomAutoCheckAfterApproval === 'function') bomAutoCheckAfterApproval();
  const bad = (r.results || []).filter(x => !x.ok);
  const real = bad.filter(x => !PROP_ALREADY.test(x.error || ''));
  if (real.length) toast(`${real.length} not applied: ${real[0].error}`, null, {bad: true});
  else if (bad.length) toast('Already decided', null, {bad: false});       // a second click on a card that was just decided: nothing to do
});

/* Several proposals from one turn: ONE card. Pending: a table, one row per part with its tick; Approve selected / Reject selected
   / Approve all. Decided together (autonomy): one "Done" line with the table and an Undo per row. */
function propGroupHTML(ps, pending) {
  if (pending) {
    const lead = chatLead === null || ps.some(p => p.id === chatLead);
    // E2E 21/12: the BOM page counts every waiting card, a chat card only its own turn's: when they differ the card says both, and where the whole list is
    const all = (S.proposals || []).filter(p => p.status === 'pending' && p.kind === 'bom'), mine = ps.filter(p => p.kind === 'bom');
    const whole = all.length > mine.length && mine.length ? ` (${lineCountText(propCounts(all).lines, propCounts(all).parts)} wait in all: the full list is on the BOM page)` : '';
    return `<div class="prop batch" data-pids="${esc(ps.map(p => p.id).join(','))}"><h4>${esc(propGroupTitle(ps) + whole)}</h4>` +
      propActsHTML(ps.map(p => p.id), lead) + propListHTML(ps, 'ptbl-chat') + '</div>';       // the buttons above the table (and sticky): never out of view while the thread scrolls
  }
  const rows = ps.map(p => propRowOf(p, {struck: p.status === 'undone',
    action: p.status === 'approved' ? btn('Undo', {kind: 'link', size: 'sm', icon: 'undo', act: 'undo-change', pid: p.id}) : '<span class="muted">undone</span>'}));
  const decidedBy = ps.every(p => p.decided_by === 'auto') ? 'Done' : 'Approved';
  const live = ps.filter(p => p.status === 'approved').length;
  return `<details class="prop-done ok prop-glist"><summary><span class="ok-t">${icon('check', 's')}</span><span>${decidedBy}: ${esc(propGroupTitle(ps))}${live < ps.length ? ` (${ps.length - live} undone)` : ''}</span></summary>${proposalTable(rows, {decided: true, cls: 'ptbl-chat', stack: true})}</details>`;
}
/* The cards under one agent message: decided ones as lines (grouped from two up), pending ones as one group card. */
function propsHTML(ids) {
  const ps = ids.map(id => (S.proposals || []).find(p => p.id === id)).filter(Boolean);
  const pending = ps.filter(p => p.status === 'pending');
  const done = ps.filter(p => p.status === 'approved' || p.status === 'undone');
  const other = ps.filter(p => p.status === 'rejected' && p.decided_by !== 'superseded');
  const gone = ps.filter(p => p.status === 'rejected' && p.decided_by === 'superseded');       // UX 10: a newer card took their place; the student rejected nothing
  const goneLine = gone.length ? `<div class="prop-done no"><span>${icon('minus', 's')}</span><span>Replaced: ${gone.length} older ${gone.length === 1 ? 'change' : 'changes'} (a newer one took ${gone.length === 1 ? 'its' : 'their'} place)</span></div>` : '';
  // a delete is never part of Approve all: each pending delete is its own card (Delete / Keep), the rest is the group card
  // E2E 21/12 (c): the BOM page is where the parts waiting for approval are shown (the whole list, one table); the chat only points to it. A diagram change stays a card here.
  const pendBom = pending.filter(p => p.kind !== 'idea_diagram'), pendDia = pending.filter(p => p.kind === 'idea_diagram');
  const pendDel = pendDia.filter(p => propDelete(p)), pendRest = pendDia.filter(p => !propDelete(p));
  return (done.length > 1 ? propGroupHTML(done, false) : done.map(diffHTML).join('')) +
    other.map(diffHTML).join('') + goneLine + (pendBom.length ? propBomLinkHTML() : '') +
    (pendRest.length > 1 ? propGroupHTML(pendRest, true) : pendRest.map(diffHTML).join('')) + pendDel.map(diffHTML).join('');
}
/* One line instead of a second copy of the table: the total waiting (the same count the BOM page and the header say), and the way there. */
function propBomLinkHTML() {
  const all = (S.proposals || []).filter(p => p.status === 'pending' && p.kind !== 'idea_diagram');
  if (!all.length) return '';
  return `<div class="prop prop-link"><span>${esc(propGroupTitle(all))} waiting for your approval.</span> ${btn('Review on the BOM page', {size: 'sm', kind: 'line', act: 'stage-next', to: 'bom', nowid: 'bom:proposals', title: 'The proposed parts are listed on the BOM page: approve or dismiss them there'})}</div>`;
}

/* ---------- partial turns, denials, queue ---------- */
const CHAT_PARTIAL = ['stopped', 'idle_timeout', 'total_timeout', 'interrupted'];       // error kinds that keep the text and are drawn in the thread
const chatIsPartial = m => !!(m.partial || m.stopped || m.timed_out || CHAT_PARTIAL.includes(m.error_kind));
const chatStepName = x => String((x && typeof x === 'object' ? x.label : x) || '').trim();
const chatStepNames = m => (m.steps || []).map(chatStepName).filter(Boolean);
/* seconds the turn took: the record's own, else the gap between the student's message and the reply */
function chatElapsed(m) {
  if (typeof m.seconds === 'number') return Math.round(m.seconds);
  for (let j = S.chat.indexOf(m) - 1; j >= 0; j--) {
    if (S.chat[j].role !== 'user') continue;
    const a = Date.parse(S.chat[j].ts), b = Date.parse(m.ts);
    return isNaN(a) || isNaN(b) ? null : Math.max(0, Math.round((b - a) / 1000));
  }
  return null;
}
function chatPartialLine(m) {
  const n = chatElapsed(m), steps = chatStepNames(m);
  let head;
  if (m.error_kind === 'interrupted') {
    return 'Interrupted: no answer was recorded for this message (the server stopped or failed while working on it). Check what changed before you send it again.';
  }
  if (m.error_kind === 'idle_timeout') {
    const s = m.idle_seconds ?? (CONFIG && CONFIG.agent && CONFIG.agent.idle_timeout_seconds);
    head = s ? `No output for ${s} s — stopped` : 'No output for a while — stopped';
  } else if (m.error_kind === 'total_timeout' || (m.timed_out && m.error_kind !== 'stopped')) {
    head = n != null ? `Stopped after ${n} s (time limit)` : 'Stopped at the time limit';
  } else head = n != null ? `Stopped after ${n} s` : 'Stopped';
  const shown = steps.slice(0, 5).join(', ') + (steps.length > 5 ? ` +${steps.length - 5} more` : '');
  return head + (steps.length ? ` · steps: ${shown}` : '');
}
/* A turn that did not finish: what it wrote, one muted line, and (on the newest one) Continue and Retry. */
function chatPartialHTML(m, live) {
  const raw = m.error && /^\[[^\]]+\]/.test(String(m.text || '')) ? '' : m.text;      // an engine error line is not an answer
  const steps = chatStepNames(m).slice(-12);
  const cont = 'Continue from where you stopped.' + (steps.length ? ' Steps already done: ' + steps.join('; ') : '');
  const acts = live ? `<div class="acts">${btn('Continue', {size: 'sm', act: 'chat-continue', text: cont})}${btn('Retry', {size: 'sm', act: 'retry'})}</div>` : '';
  return (raw ? `<div class="msg agent"><div class="txt" dir="auto">${chatDir(fmt(raw))}</div></div>` : '') +
    `<div class="chat-stopped" role="status"><span>${esc(chatPartialLine(m))}</span>${acts}</div>`;
}
/* what the advisor tried to run, as one line: the command, the file or the address, else the tool's name */
function chatDeniedLabel(d) {
  const i = d.input || {};
  return String(d.label || i.command || i.file_path || i.path || i.url || d.tool || 'a command');
}
/* One card per command the engine refused. A single command can be allowed for good; a combined one cannot. */
/* A refused shell command that is not one of the tool's own scripts (`python -c ...`, a heredoc, `ls`) is the agent's business:
   the server flags it `internal`, and an older record without the flag is judged the same way. Never offered as "Allow", never drawn. */
const chatDeniedInternal = d => d.internal != null ? !!d.internal
  : /^(Bash|PowerShell)$/.test(d.tool || '') && !/scripts[\\/]/.test((d.input || {}).command || '') || /(^|\s)(python[\d.]*|py)(\.exe)?\s+-[a-z]*c\b/i.test((d.input || {}).command || '');
function chatDeniedHTML(m, live) {
  if (!live) return '';
  return (m.denied || []).map((d, k) => {
    if (chatDeniedInternal(d)) return '';
    const id = d.id ?? k;
    const why = d.reason ? `<p class="why" dir="auto">${esc(d.reason)}</p>` : '';
    const body = d.compound
      ? `<p class="why">${m.split_retry ? 'It tried a combined command; the advisor is asked to run the parts one by one. Retry if it does not.' : 'It tried a combined command; Retry asks it to run them one by one.'}</p><div class="acts">${btn('Retry', {size: 'sm', act: 'retry'})}</div>`
      : `<div class="acts">${btn('Allow and retry', {kind: 'pri', size: 'sm', act: 'chat-allow', ts: m.ts, idx: id})}</div>`;
    return `<div class="prop chat-deny"><h4>The advisor wanted to run: <span class="m">${esc(chatDeniedLabel(d))}</span></h4>${why}${body}</div>`;
  }).join('');
}
const chatQueueOf = session => chatQueue.filter(q => q.session === session);
/* the messages typed while the agent works: muted bubbles under the thread, each removable */
function chatQueueHTML() {
  return chatQueueOf(S.session).map(q => `<div class="msg user queued"><div class="about">Queued${btn('', {kind: 'link', size: 'sm', icon: 'x', act: 'queue-remove', qid: q.id, title: 'Remove from the queue'})}</div>` +
    `<div class="bubble" dir="auto">${esc(q.text)}</div></div>`).join('');
}
/* what the student saw when they wrote it: given (a queued or repeated message), else the screen now; a button's own text says itself what it is about */
function chatScreenOf(opts) {
  if (opts && 'screen' in opts) return opts.screen;
  return (opts && opts.generated) || typeof chatScreen !== 'function' ? null : chatScreen();
}
function chatEnqueue(text, opts) {
  if (window.usage) window.usage('queued', {text});
  // a button's own context (opts.ctx, even null) is used as given and the student's chip in the box is left alone; typed text takes the box's chip
  const own = !(opts && 'ctx' in opts);
  const ctx = own ? chatChip() : opts.ctx;
  if (own && ctx) chatSetChip(null);
  chatQueue = [...chatQueue, {id: ++chatQid, text, ctx, screen: chatScreenOf(opts), session: S.session, answer: !!(opts && opts.answer), chip: !!(opts && opts.chip), generated: !!(opts && opts.generated)}];
  chatAtEnd = true;                     // the student's own words: show them
  renderThread(true);
}
/* how a turn ended, for the queue: 'ok', 'stopped' (the student pressed Stop) or 'error' (nothing is sent) */
function chatOutcome(m) {
  if (!m || m.role !== 'agent') return 'ok';
  if (m.stopped || m.error_kind === 'stopped') return 'stopped';
  return m.error || chatIsPartial(m) ? 'error' : 'ok';
}
/* the queue of one conversation goes out as ONE message, texts joined by a blank line */
async function chatFlush(session) {
  const mine = chatQueueOf(session);
  if (!mine.length || !S || S.session !== session) return;
  chatQueue = chatQueue.filter(q => q.session !== session);
  const withCtx = mine.find(q => q.ctx);
  await send(mine.map(q => q.text).join('\n\n'), {ctx: withCtx ? withCtx.ctx : null, screen: mine.at(-1).screen, queued: true, generated: mine.every(q => q.generated)});
}

/* ---------- messages ---------- */
/* the part card that opens a part conversation, as the one line at the top of the thread */
function ctxHTML(part) {
  if (!part) return '';
  const sec = (part.where || [])[0];
  const where = sec ? `Sheet ${sec.sheet}${sec.title ? ' · ' + sec.title : ''}` : '';
  const tip = [part.mpn, part.manufacturer, part.package, (part.nets || []).length ? 'Nets: ' + part.nets.join(', ') : ''].filter(Boolean).join(' · ');
  return `<div class="thread-h" title="${esc(tip)}"><button type="button" class="ref" data-ref="${esc(part.ref)}">${esc(part.ref)}</button>` +
    `${part.mpn ? `<span class="m">${esc(part.mpn)}</span>` : ''}${where ? `<span>${esc(where)}</span>` : ''}</div>`;
}
/* what the agent ran: one muted line, expanding to the steps when there are several */
const CLAIMED_TIP = 'reported by the agent, not confirmed by the engine';
function toolMark(t) {
  if (t.s === 'claimed') return `<span class="dim-t" title="${CLAIMED_TIP}">${icon('check', 's')}</span>`;
  if (t.st === 'bad') return `<span class="bad-t">${icon('x', 's')}</span>`;
  if (t.st === 'skip') return `<span class="dim-t" title="Skipped: nothing was checked">${icon('minus', 's')}</span>`;      // ran, checked nothing: no tick
  return t.st === 'warn' ? `<span class="warn-t">${icon('alert', 's')}</span>` : `<span class="ok-t">${icon('check', 's')}</span>`;
}
/* "Worked: 3 steps", closed. Inside: each step in plain words; the command line (`raw`) is the last, muted detail. */
function toolsHTML(items) {
  if (!items || !items.length) return '';
  const mark = toolMark(items.find(t => t.st === 'bad') || items.find(t => t.st === 'warn') || items.find(t => t.st !== 'skip') || items[0]);
  const fail = chatToolsFailLine(items);
  const tip = items.every(t => t.s === 'claimed') ? ` title="${CLAIMED_TIP}"` : '';
  const step = t => `<li${t.s === 'claimed' ? ` title="${CLAIMED_TIP}"` : ''}>${toolMark(t)}<span>${esc(t.t)}${t.d ? ` <span class="d">${esc(t.d)}</span>` : ''}${t.raw ? ` <span class="d raw">${esc(t.raw)}</span>` : ''}</span></li>`;
  return `<details class="runs"${tip}><summary>${mark}<span>Worked: ${items.length} step${items.length > 1 ? 's' : ''}${fail ? ` <span class="d bad-t">· ${esc(fail)}</span>` : ''}</span></summary><ul>${items.map(step).join('')}</ul></details>`;
}
/* The chip under an agent reply, in words: "bom.propose:R1" is "BOM proposal: R1". The server's text after the kind
   (counts, file names) is kept as the detail; an unknown kind is its name, humanised. */
const CHAT_ACT_LABELS = {
  'bom.propose': 'BOM proposal', 'netlist.write': 'Netlist written: sheet', 'library.add': 'Library: part added',
  'library.build': 'Library built', 'part.attach_datasheet': 'Datasheet attached', 'thread.open': 'Conversation opened',
  'idea.propose': 'Idea proposal', 'idea.describe': 'Idea described', 'idea.confirm': 'Idea confirmed', 'idea.diagram': 'Diagram drawn',
  'idea.diagram.edit': 'Diagram changed', 'altium.draw_schematic': 'Altium: schematic drawn', 'altium.place_pcb': 'Altium: place parts',
  'altium.route_pcb': 'Altium: route', 'altium.skeleton': 'Altium: project skeleton', 'altium.add_sheet': 'Altium: sheet added',
  'jlc.gerber_zip': 'Gerber zip made', 'jlc.pickup': 'JLC report picked up', 'order.check': 'Order check', 'dfm.triage': 'DFM findings sorted',
  'idea.constrain': 'Constraint proposed', 'altium.create_project': 'Altium: project created', 'altium.add_pcb': 'Altium: board file added',
  'altium.import_rules': 'Altium: rules imported', 'altium.run_outjob': 'Altium: outputs generated', 'altium.run_drc': 'Altium: board checked',
  'net.set_current': 'Net current proposed', 'outjob.generate': 'OutJob added', 'ledger.track': 'Step added to your list', 'notes.write': 'Written in notes.md',
};
/* Several chips of one kind are one chip with a count: "13 requirements proposed", never 13 green copies. */
const CHAT_ACT_MANY = {
  'idea.propose': n => `${n} requirements proposed`, 'idea.constrain': n => `${n} constraints proposed (confirm them on the Idea page)`,
  'bom.propose': n => `${n} BOM proposals`, 'net.set_current': n => `${n} net currents proposed`,
};
/* What a chip may count: only what really happened, under its own verb. A constraint removed or changed is not "proposed"; a requirement the server
   kept unchanged ("... is unchanged: it already says this") is not "proposed" either. The group key is the kind plus that verb. */
const CHAT_KEPT = /is unchanged: it already says this/i;
function chatActVerb(a) {
  const s = String(a), kind = s.split(/[:( ]/)[0];
  if (kind === 'idea.constrain') return (/^idea\.constrain\s*:\s*(add|update|remove)(?![a-z])/i.exec(s) || [])[1] || 'add';
  if (kind === 'idea.propose' && CHAT_KEPT.test(s)) return 'kept';
  return '';
}
const CHAT_ACT_VERB_MANY = {
  'idea.constrain:update': n => `${n} constraints changed (confirm them on the Idea page)`, 'idea.constrain:remove': n => `${n} constraints removed (confirm them on the Idea page)`,
  'idea.propose:kept': n => `${n} requirements already there, unchanged`,
};
/* The same groups in Hebrew: each count says what really happened (a kept requirement and a removed constraint are not "added"). */
const CHAT_SAVE_HE = ' (\u05e9\u05de\u05d5\u05e8 \u05d1\u05d3\u05e3 \u05d4\u05e8\u05e2\u05d9\u05d5\u05df \u05db\u05d3\u05d9 \u05dc\u05d0\u05e9\u05e8)';
const CHAT_ACT_MANY_HE = {
  'idea.propose': n => `${n} \u05d3\u05e8\u05d9\u05e9\u05d5\u05ea \u05e0\u05d5\u05e1\u05e4\u05d5`, 'idea.constrain': n => `${n} \u05d0\u05d9\u05dc\u05d5\u05e6\u05d9\u05dd \u05d4\u05d5\u05e6\u05e2\u05d5${CHAT_SAVE_HE}`,
  'bom.propose': n => `${n} \u05d4\u05e6\u05e2\u05d5\u05ea \u05d1-BOM`, 'net.set_current': n => `${n} \u05d6\u05e8\u05de\u05d9\u05dd \u05d4\u05d5\u05e6\u05e2\u05d5 \u05dc\u05e8\u05e9\u05ea`,
};
const CHAT_ACT_VERB_MANY_HE = {
  'idea.constrain:update': n => `${n} \u05d0\u05d9\u05dc\u05d5\u05e6\u05d9\u05dd \u05e9\u05d5\u05e0\u05d5${CHAT_SAVE_HE}`, 'idea.constrain:remove': n => `${n} \u05d0\u05d9\u05dc\u05d5\u05e6\u05d9\u05dd \u05d4\u05d5\u05e1\u05e8\u05d5${CHAT_SAVE_HE}`,
  'idea.propose:kept': n => `${n} \u05d3\u05e8\u05d9\u05e9\u05d5\u05ea \u05db\u05d1\u05e8 \u05e7\u05d9\u05d9\u05de\u05d5\u05ea, \u05dc\u05dc\u05d0 \u05e9\u05d9\u05e0\u05d5\u05d9`,
};
function chatActsGrouped(list, warned) {
  const out = [], at = {};
  for (const a of list) {
    const kind = String(a).split(/[:( ]/)[0], verb = chatActVerb(a), key = verb && verb !== 'add' ? kind + ':' + verb : kind;
    if (warned[a] || kind === 'bom.propose') { out.push({a}); continue; }      // a warning and a part button stay single
    if (key in at) { at[key].n++; at[key].all.push(a); } else { at[key] = {a, n: 1, all: [a], key}; out.push(at[key]); }
  }
  return out;
}
/* A chip that names a part ("BOM proposal: R1") is a button: it opens the part, or the card that waits for it. Other chips stay text. */
const CHAT_ACT_REF = /^bom\.propose\s*:\s*([A-Za-z]+\d+[A-Za-z0-9_]*)/i;
const CHAT_ACT_NOTES = /^notes\.write\b/;      // the agent wrote notes.md: the chip opens it in the side sheet
/* "(confirm them on the Idea page)": a real link from the same `now` record when the idea has changes waiting, else plain text */
const CHAT_ACT_IDEA = /^idea\.(?:propose|constrain)\b/;
function chatIdeaLink(kind, cls, label, tip) {
  const n = CHAT_ACT_IDEA.test(String(kind)) && typeof nowRecord === 'function' ? nowRecord('idea:waiting') : null;
  return n ? `<button type="button" class="chat-act ${cls}" data-act="stage-next" data-to="${esc(n.page)}" title="${esc(n.why || 'Open the Idea page')}">${esc(label)}</button>` : '';
}
function chatActChip(a, cls, tip, he) {
  if (CHAT_ACT_NOTES.test(String(a))) return `<button type="button" class="chat-act ${cls}" data-act="chat-act-notes" title="${esc(tip && tip !== a ? tip : 'Open notes.md')}">${esc(chatActLabel(a, he))}</button>`;
  const m = CHAT_ACT_REF.exec(String(a));
  const label = esc(chatActLabel(a, he));
  const idea = !m && chatIdeaLink(a, cls, chatActLabel(a, he), tip);
  if (idea) return idea;
  return m ? `<button type="button" class="chat-act ${cls}" data-act="chat-act-open" data-ref="${esc(m[1])}" title="${esc(tip || 'Show it')}">${label}</button>`
    : `<span class="chat-act ${cls}" title="${esc(tip || a)}">${label}</span>`;
}
/* E2E 21/12 (c): the page says "6 idea proposals waiting"; the chat chip says the same words (the total waiting, not this turn's own count) */
function chatIdeaTotalLabel(kind) {
  const r = CHAT_ACT_IDEA.test(String(kind)) && typeof nowRecord === 'function' ? nowRecord('idea:waiting') : null;
  return r && r.n ? String(r.label || '') : '';
}
function chatActGroupChip(g, he) {
  const kind0 = String(g.a).split(/[:( ]/)[0], total = !he && kind0 === 'idea.propose' && !chatActVerb(g.a) && typeof chatIdeaTotalLabel === 'function' ? chatIdeaTotalLabel(kind0) : '';
  if (total) return (typeof chatIdeaLink === 'function' && chatIdeaLink(kind0, 'ok', total)) || `<span class="chat-act ok">${esc(total)}</span>`;
  if (!g.n || g.n < 2) return chatActChip(g.a, 'ok', g.a, he);
  const kind = String(g.a).split(/[:( ]/)[0], many = he ? (CHAT_ACT_VERB_MANY_HE[g.key] || CHAT_ACT_MANY_HE[kind]) : (CHAT_ACT_VERB_MANY[g.key] || CHAT_ACT_MANY[kind]);
  const label = many ? many(g.n) : `${chatActLabel(kind, he)} ×${g.n}`;
  const lk = chatIdeaLink(kind, 'ok', label);
  if (lk) return lk;
  return `<span class="chat-act ok" title="${esc(g.all.map(x => chatActLabel(x, he)).join('\n'))}">${esc(label)}</span>`;
}
onAct('chat-act-notes', () => openFileAsTab({name: 'notes.md', path: 'notes.md', fileType: 'notes'}));
onAct('chat-act-open', async (el, d) => {
  const ref = d.ref, l = lineOfRef(ref);
  const pend = (S.proposals || []).find(p => p.status === 'pending' && (p.line === ref || ((p.changes || {}).refs || []).includes(ref)));
  if (!pend && l) { select(l.key); return; }
  if (!pend) { toast(`${ref} is not in the BOM and no proposal for it is waiting`, null, {bad: false}); return; }
  const flash = () => {
    // the same card can also be listed on a page that is not shown (a phone shows one at a time): only a row on screen counts, the chat's first
    const rows = [...document.querySelectorAll(`tr[data-pid="${CSS.escape(pend.id)}"]`)].filter(r => r.getClientRects().length);
    const row = rows.find(r => r.closest('.chat')) || rows[0];
    if (!row) return false;
    const sc = row.closest('#msgs');
    if (sc) sc.scrollTop += row.getBoundingClientRect().top - sc.getBoundingClientRect().top - (sc.clientHeight - row.offsetHeight) / 2;     // the thread scrolls itself; scrollIntoView would also move the clipped chat pane
    else row.scrollIntoView({block: 'center'});
    row.classList.add('flash');
    setTimeout(() => row.classList.remove('flash'), 1800);
    return true;
  };
  if (flash()) return;                       // the card is in the chat: stay (on a phone another view would hide it)
  go('workspace', 'bom');
  setTimeout(flash, 150);
});
/* The language of a result line: Settings > Language when it is he/en (final, as on the server), else Hebrew letters in the text it sits under. */
function chatIsHe(ctx) {
  const set = String((CONFIG && CONFIG.user && CONFIG.user.language) || 'auto').toLowerCase();
  if (set === 'he' || set === 'hebrew' || set === 'iw') return true;
  if (set === 'en' || set === 'english') return false;
  return /[\u0590-\u05ff]/.test(ctx || '');
}
const CHAT_DONE_HE = {'library.build': '\u05e0\u05d1\u05e0\u05ea\u05d4 \u05d4\u05e1\u05e4\u05e8\u05d9\u05d9\u05d4', 'altium.create_project': '\u05e0\u05d5\u05e6\u05e8 \u05e4\u05e8\u05d5\u05d9\u05e7\u05d8 Altium', 'altium.skeleton': '\u05e0\u05e9\u05e8\u05d8\u05d8\u05d5 \u05de\u05e1\u05d2\u05e8\u05d5\u05ea \u05d4\u05d3\u05e4\u05d9\u05dd', 'altium.add_sheet': '\u05e0\u05d5\u05e1\u05e3 \u05d3\u05e3', 'altium.add_pcb': '\u05e0\u05d5\u05e1\u05e3 \u05e7\u05d5\u05d1\u05e5 \u05d4\u05dc\u05d5\u05d7', 'netlist.write': '\u05e0\u05db\u05ea\u05d1\u05d4 \u05e8\u05e9\u05d9\u05de\u05ea \u05d4\u05d7\u05d9\u05d1\u05d5\u05e8\u05d9\u05dd', 'altium.draw_schematic': '\u05e0\u05e9\u05e8\u05d8\u05d8\u05d4 \u05d4\u05e1\u05db\u05de\u05d4', 'altium.place_pcb': '\u05de\u05d5\u05e7\u05de\u05d5 \u05d4\u05d7\u05dc\u05e7\u05d9\u05dd', 'altium.route_pcb': '\u05e0\u05d5\u05ea\u05d1 \u05d4\u05dc\u05d5\u05d7', 'altium.import_rules': '\u05d9\u05d5\u05d1\u05d0\u05d5 \u05d4\u05db\u05dc\u05dc\u05d9\u05dd', 'altium.run_outjob': '\u05d4\u05d5\u05e4\u05e7\u05d5 \u05e7\u05d1\u05e6\u05d9 \u05d4\u05e4\u05dc\u05d8', 'altium.run_drc': '\u05e0\u05d1\u05d3\u05e7 \u05d4\u05dc\u05d5\u05d7', 'idea.propose': '\u05e0\u05d5\u05e1\u05e4\u05d4 \u05d3\u05e8\u05d9\u05e9\u05d4', 'idea.describe': '\u05e9\u05d5\u05e0\u05d4 \u05d4\u05ea\u05d9\u05d0\u05d5\u05e8', 'idea.confirm': '\u05d4\u05e8\u05e2\u05d9\u05d5\u05df \u05d0\u05d5\u05e9\u05e8', 'bom.propose': '\u05d4\u05d5\u05e6\u05e2 \u05e9\u05d9\u05e0\u05d5\u05d9 \u05d1-BOM', 'net.set_current': '\u05d4\u05d5\u05e6\u05e2 \u05d6\u05e8\u05dd \u05dc\u05e8\u05e9\u05ea', 'idea.diagram': '\u05d4\u05d5\u05e6\u05e2 \u05e9\u05d9\u05e0\u05d5\u05d9 \u05d1\u05d3\u05d9\u05d0\u05d2\u05e8\u05de\u05d4', 'idea.diagram.edit': '\u05d4\u05d3\u05d9\u05d0\u05d2\u05e8\u05de\u05d4 \u05e0\u05e2\u05e8\u05db\u05d4', 'outjob.generate': '\u05e0\u05d5\u05e1\u05e3 \u05d4-OutJob', 'ledger.track': '\u05e0\u05d5\u05e1\u05e3 \u05e6\u05e2\u05d3 \u05dc\u05e8\u05e9\u05d9\u05de\u05d4 \u05e9\u05dc\u05da', 'idea.constrain': '\u05d4\u05d5\u05e6\u05e2 \u05d0\u05d9\u05dc\u05d5\u05e5', 'notes.write': '\u05e0\u05db\u05ea\u05d1 \u05d1-notes.md'};
const CHAT_KEPT_HE = '\u05d3\u05e8\u05d9\u05e9\u05d4 \u05db\u05d1\u05e8 \u05e7\u05d9\u05d9\u05de\u05ea, \u05dc\u05dc\u05d0 \u05e9\u05d9\u05e0\u05d5\u05d9';
const CHAT_CONSTRAIN_HE = {add: '\u05d0\u05d9\u05dc\u05d5\u05e5 \u05e0\u05d5\u05e1\u05e3', update: '\u05d0\u05d9\u05dc\u05d5\u05e5 \u05e9\u05d5\u05e0\u05d4', remove: '\u05d0\u05d9\u05dc\u05d5\u05e5 \u05d4\u05d5\u05e1\u05e8'};
function chatActLabel(a, he) {
  const s = String(a), m = s.match(/^([a-z_]+(?:\.[a-z_]+)+)\s*(?::\s*(.*))?$/is);
  if (!m) return s.length > 120 ? s.slice(0, 120) + '…' : s;
  const name = CHAT_ACT_LABELS[m[1]] || (m[1].replace(/[._]+/g, ' ').replace(/^./, c => c.toUpperCase()));
  let rest = (m[2] || '').trim();
  if (m[1] === 'ledger.track' && /^F-\d+$/.test(rest) && typeof lgName === 'function') rest = lgName(rest);       // the step by its words, never "F-001" alone
  if (he) {          // Hebrew keeps the structure: the Hebrew name, then the same detail (cut to 120, English text in an isolate)
    const hn = CHAT_DONE_HE[m[1]], iso = t => /[\u0590-\u05ff]/.test(t) ? t : '\u2068' + t + '\u2069', cut = t => t.length > 120 ? t.slice(0, 120) + '…' : t;
    if (m[1] === 'idea.propose' && CHAT_KEPT.test(rest)) return CHAT_KEPT_HE + ': ' + iso(cut(rest.replace(/\s*\(.*$/s, '')));
    if (m[1] === 'idea.constrain') {
      const op = (/^(add|update|remove)(?![a-z])/i.exec(rest) || [])[1];
      return (CHAT_CONSTRAIN_HE[(op || '').toLowerCase()] || hn) + CHAT_SAVE_HE;
    }
    if (hn) {
      if (m[1] === 'netlist.write' && rest) return hn + ' (\u05d3\u05e3 \u2068' + rest.split(/[,\s(]/)[0] + '\u2069)';
      return rest ? hn + ': ' + iso(cut(rest)) : hn;
    }
  }
  if (m[1] === 'idea.propose' && CHAT_KEPT.test(rest)) return 'Requirement already there, unchanged: ' + rest.replace(/\s*\(.*$/s, '');
  if (m[1] === 'idea.constrain') {         // "add h1 (proposed; the student confirms with Save)": the id is the tool's, the student reads what was done
    const op = (/^(add|update|remove)(?![a-z])/i.exec(rest) || [])[1];
    return ({add: 'Constraint added', update: 'Constraint changed', remove: 'Constraint removed'}[(op || '').toLowerCase()] || 'Constraint proposed') + ' (confirm them on the Idea page)';
  }
  return rest ? `${name}${name.endsWith(':') || /sheet$/.test(name) ? ' ' : ': '}${rest.length > 120 ? rest.slice(0, 120) + '…' : rest}` : name;
}
/* A notice about files that changed outside the project while the agent worked is not a failed step: it is told once, in neutral words,
   with the changed paths shown in the notice itself. A notice that also says the agent edited system files stays a failure (it has a Restore button). */
const CHAT_FILE_NOTICE = /^(?:Other files changed|changed) while the agent worked/i;
function chatRefusedSplit(refused) {
  const notices = [], fails = [];
  for (const a of refused || []) (CHAT_FILE_NOTICE.test(String(a).trim()) && !/edited system files/i.test(String(a)) ? notices : fails).push(a);
  return {notices, fails};
}
function chatNoticeHTML(a) {
  const s = String(a), i = s.indexOf(':', s.search(/not part of your board|unknown/)), files = i >= 0 ? s.slice(i + 1).replace(/\.?\s*(?:Nothing was changed back|;\s*left exactly)[\s\S]*$/i, '').trim() : '';
  const he = chatIsHe(arguments[1]);       // the notice follows the language of the reply it sits under
  const head = he ? '\u05e7\u05d1\u05e6\u05d9\u05dd \u05d0\u05d7\u05e8\u05d9\u05dd \u05d4\u05e9\u05ea\u05e0\u05d5 \u05d1\u05d6\u05de\u05df \u05e9\u05d4\u05e1\u05d5\u05db\u05df \u05e2\u05d1\u05d3 (\u05dc\u05d0 \u05d7\u05dc\u05e7 \u05de\u05d4\u05dc\u05d5\u05d7 \u05e9\u05dc\u05da). \u05e9\u05d5\u05dd \u05d3\u05d1\u05e8 \u05dc\u05d0 \u05d4\u05d5\u05d7\u05d6\u05e8 \u05d0\u05d5 \u05e0\u05de\u05d7\u05e7, \u05d5\u05d0\u05d9\u05df \u05e6\u05d5\u05e8\u05da \u05d1\u05e4\u05e2\u05d5\u05dc\u05d4.'
    : 'Other files changed while the agent worked (not part of your board). Nothing was changed back or deleted, and nothing is needed from you.';
  return `<span class="chat-act" title="Not part of your board">${esc(head)}${files ? ' <b>' + esc(files) + '</b>' : ''}</span>`;      // the changed path is shown, not folded away (A15)
}
/* The red mark on "Worked: N steps" says in one line what failed: how many, and which step (and file, if one is named). */
function chatToolsFailLine(items) {
  const bad = (items || []).filter(t => t.st === 'bad');
  if (!bad.length) return '';
  const f = bad[0], file = (/([\w.\-]+\.(?:pdf|json|csv|txt|md|brd|pcbdoc|schdoc))/i.exec(f.raw || f.d || '') || [])[1];
  const what = String(f.t || 'a step').replace(/^./, c => c.toLowerCase());
  return `${bad.length} step${bad.length > 1 ? 's' : ''} failed: ${what}${file ? ' (' + file + ')' : ''}`;
}
/* A refused action: what failed and why, short. Altium's own text (a DRC list runs to 600 characters) opens on a click, so
   nothing is hidden and nothing has to be read to find the reason. */
const CHAT_NOT_RUN_HE = {
  'altium.route_pcb': '\u05e0\u05d9\u05ea\u05d5\u05d1 \u05d4\u05dc\u05d5\u05d7', 'altium.place_pcb': '\u05de\u05d9\u05e7\u05d5\u05dd \u05d4\u05d7\u05dc\u05e7\u05d9\u05dd', 'altium.draw_schematic': '\u05e9\u05e8\u05d8\u05d5\u05d8 \u05d4\u05e1\u05db\u05de\u05d4', 'altium.run_outjob': '\u05d4\u05e4\u05e7\u05ea \u05e7\u05d1\u05e6\u05d9 \u05d4\u05e4\u05dc\u05d8',
  'altium.run_drc': '\u05d1\u05d3\u05d9\u05e7\u05ea \u05d4\u05dc\u05d5\u05d7', 'library.build': '\u05d1\u05e0\u05d9\u05d9\u05ea \u05d4\u05e1\u05e4\u05e8\u05d9\u05d9\u05d4', 'altium.create_project': '\u05d9\u05e6\u05d9\u05e8\u05ea \u05e4\u05e8\u05d5\u05d9\u05e7\u05d8 Altium', 'altium.skeleton': '\u05e9\u05e8\u05d8\u05d5\u05d8 \u05de\u05e1\u05d2\u05e8\u05d5\u05ea \u05d4\u05d3\u05e4\u05d9\u05dd',
  'altium.add_sheet': '\u05d4\u05d5\u05e1\u05e4\u05ea \u05d3\u05e3', 'altium.add_pcb': '\u05d4\u05d5\u05e1\u05e4\u05ea \u05e7\u05d5\u05d1\u05e5 \u05d4\u05dc\u05d5\u05d7', 'netlist.write': '\u05db\u05ea\u05d9\u05d1\u05ea \u05e8\u05e9\u05d9\u05de\u05ea \u05d4\u05d7\u05d9\u05d1\u05d5\u05e8\u05d9\u05dd', 'altium.import_rules': '\u05d9\u05d9\u05d1\u05d5\u05d0 \u05d4\u05db\u05dc\u05dc\u05d9\u05dd',
  'idea.propose': '\u05d4\u05d5\u05e1\u05e4\u05ea \u05d3\u05e8\u05d9\u05e9\u05d4', 'idea.describe': '\u05e9\u05d9\u05e0\u05d5\u05d9 \u05d4\u05ea\u05d9\u05d0\u05d5\u05e8', 'idea.confirm': '\u05d0\u05d9\u05e9\u05d5\u05e8 \u05d4\u05e8\u05e2\u05d9\u05d5\u05df', 'bom.propose': '\u05d4\u05e6\u05e2\u05ea \u05e9\u05d9\u05e0\u05d5\u05d9 \u05d1-BOM',
  'net.set_current': '\u05d4\u05e6\u05e2\u05ea \u05d6\u05e8\u05dd \u05dc\u05e8\u05e9\u05ea', 'idea.diagram': '\u05d4\u05e6\u05e2\u05ea \u05e9\u05d9\u05e0\u05d5\u05d9 \u05d1\u05d3\u05d9\u05d0\u05d2\u05e8\u05de\u05d4', 'idea.diagram.edit': '\u05e2\u05e8\u05d9\u05db\u05ea \u05d4\u05d3\u05d9\u05d0\u05d2\u05e8\u05de\u05d4', 'outjob.generate': '\u05d4\u05d5\u05e1\u05e4\u05ea \u05d4-OutJob',
  'ledger.track': '\u05d4\u05d5\u05e1\u05e4\u05ea \u05e6\u05e2\u05d3 \u05dc\u05e8\u05e9\u05d9\u05de\u05d4 \u05e9\u05dc\u05da', 'idea.constrain': '\u05d4\u05e6\u05e2\u05ea \u05d0\u05d9\u05dc\u05d5\u05e5', 'notes.write': '\u05db\u05ea\u05d9\u05d1\u05d4 \u05d1-notes.md',
};
/* In a Hebrew reply a red box starts with the action in words ("\u05dc\u05d0 \u05e8\u05e5: \u05db\u05ea\u05d9\u05d1\u05ea \u05e8\u05e9\u05d9\u05de\u05ea \u05d4\u05d7\u05d9\u05d1\u05d5\u05e8\u05d9\u05dd (\u05d3\u05e3 Main):"), never the internal id; the tool's own reason
   stays as it is, in a left-to-right isolate so its English is not reordered inside the Hebrew line. */
/* English: the same rule, the tool id is never shown ("altium.draw_schematic: not run" reads "Drawing the schematic: not run") */
const CHAT_NOT_RUN_EN = {
  'altium.route_pcb': 'Routing the board', 'altium.place_pcb': 'Placing the parts', 'altium.draw_schematic': 'Drawing the schematic', 'altium.run_outjob': 'Generating the outputs',
  'altium.run_drc': 'Checking the board', 'library.build': 'Building the library', 'altium.create_project': 'Creating the Altium project', 'altium.skeleton': 'Drawing the sheet frames',
  'altium.add_sheet': 'Adding a sheet', 'altium.add_pcb': 'Adding the PcbDoc', 'netlist.write': 'Writing the netlist', 'altium.import_rules': 'Importing the rules',
  'idea.propose': 'Adding a requirement', 'idea.describe': 'Changing the description', 'idea.confirm': 'Confirming the idea', 'bom.propose': 'Proposing a BOM change',
  'net.set_current': 'Proposing a net current', 'idea.diagram': 'Proposing a diagram change', 'idea.diagram.edit': 'Editing the diagram', 'outjob.generate': 'Adding the OutJob',
  'ledger.track': 'Adding a step to your list', 'idea.constrain': 'Proposing a constraint', 'notes.write': 'Writing in notes.md',
  'netlist.remove': 'Removing the sheet', 'netlist.rename': 'Renaming the sheet', 'thread.open': 'Opening a part thread', 'library.add': 'Adding to the library',
  'bom.delete': 'Deleting a BOM line', 'board.plane_nets': 'Setting the plane nets', 'part.attach_datasheet': 'Attaching the datasheet',
};
/* an id the table does not know yet is never shown either: it reads "A step" */
function chatStepWords(id, he) {
  if (!he && CHAT_NOT_RUN_EN[id]) return CHAT_NOT_RUN_EN[id];
  if (he && CHAT_NOT_RUN_HE[id]) return CHAT_NOT_RUN_HE[id];
  return he ? '\u05e6\u05e2\u05d3' : 'A step';
}
/* the engine's own reasons ("(no clear yes)") said in plain words, in the reply's language; any other reason stays as the tool wrote it */
function chatInternalWhy(why, he) {
  const w = String(why || '').trim();
  if (/^\(?\s*no clear yes\s*\)?\.?$/i.test(w)) return he ? '\u05d4\u05e6\u05e8\u05d9\u05da \u05d0\u05d9\u05e9\u05d5\u05e8 \u05e9\u05dc\u05da (\u05dc\u05d0 \u05e0\u05d0\u05de\u05e8 "\u05db\u05df" \u05d1\u05d1\u05d9\u05e8\u05d5\u05e8)' : 'It needs your yes first (no clear yes was given)';
  return w.replace(/\(\s*no clear yes\s*\)/ig, he ? '(\u05dc\u05d0 \u05e0\u05d0\u05de\u05e8 "\u05db\u05df" \u05d1\u05d1\u05d9\u05e8\u05d5\u05e8)' : '(no clear yes was given)');
}
/* a raw "x.y: not run ..." line inside a reply's own text is shown as the step in words, never the id */
function chatScrubRawSteps(text, he) {
  return String(text || '').replace(/^([ \t]*(?:[-*\u2022][ \t]*)?)([a-z_]+(?:\.[a-z_]+)+)[ \t]*:[ \t]*not run\b[^\n]*$/gim, (all, lead, id) => {
    const r = chatRefusedParts(all.slice(lead.length), he);
    return r.head ? lead + r.head + r.why : all;
  });
}
function chatRefusedParts(s, he) {
  const m = /^\s*([a-z_]+(?:\.[a-z_]+)+)\s*:\s*([\s\S]*)$/.exec(s);
  /* only a tool id (its namespace is one the table knows) is a step; "notes.md: ..." is plain text */
  if (!m || !Object.keys(CHAT_NOT_RUN_EN).some(k => k.split('.')[0] === m[1].split('.')[0])) return {head: '', why: s};
  let why = m[2].replace(/^not run\.?\s*/i, ''), sheet = '';
  const sh = /^([\w.\-]+) refused:\s*([\s\S]*)$/i.exec(why);
  if (sh) { sheet = sh[1]; why = sh[2]; }
  why = chatInternalWhy(why, he);
  if (!he) return {head: chatStepWords(m[1], false) + (sheet ? ' (sheet ' + sheet + ')' : '') + ' did not run: ', why: why || 'nothing was changed'};
  return {head: '\u05dc\u05d0 \u05e8\u05e5: ' + chatStepWords(m[1], true) + (sheet ? ' (\u05d3\u05e3 \u2068' + sheet + '\u2069)' : '') + ': ', why: why || '\u05dc\u05d0 \u05d4\u05e9\u05ea\u05e0\u05d4 \u05d3\u05d1\u05e8'};
}
/* the words Retry sends as the student's own message: the step in plain words, never its id */
function chatRetryWords(a, he) {
  const p = chatRefusedParts(String(a), he);
  return p.head ? p.head.replace(/:\s*$/, '').replace(/^\u05dc\u05d0 \u05e8\u05e5: /, '').replace(/ did not run$/, '') : String(a).slice(0, 300);
}
/* what the Retry of a failed row may know: whether an Altium project is linked (never loads anything) and whether Altium was last found reachable */
let chatReachAsked = false;
function chatFailCtx() {
  return {linked: typeof ALTIUM_DATA !== 'undefined' && !!(ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file),
    reachable: typeof altiumReach !== 'undefined' ? altiumReach.reachable : null};
}
function chatRefusedHTML(a, ctx) {
  const s = String(a), he = chatIsHe(ctx);
  const pf = typeof altiumFailPlain === 'function' ? altiumFailPlain(s, chatFailCtx()) : null;
  if (pf && pf.kind) {         // a cause the student knows (Altium closed, no project linked, an unmatched quote): plain words; the raw text stays as the row's title
    if (pf.kind === 'altium' && !chatReachAsked && altiumReach.reachable === null) { chatReachAsked = true; altiumProbe().then(() => { if (typeof renderThread === 'function') renderThread(true); }); }
    return `<span class="chat-act bad" title="${esc(pf.raw.slice(0, 600))}">${esc(pf.plain)}</span>`;
  }
  const {head, why} = chatRefusedParts(s, he);
  const bidi = t => head ? `<bdi dir="ltr">${esc(t)}</bdi>` : esc(t);
  const dir = head ? ' dir="auto"' : '';
  if (why.length <= 220) return `<span class="chat-act bad" title="Not applied"${dir}>${esc(head)}${bidi(why)}</span>`;
  let cut = why.slice(0, 220).replace(/[\s;,(:][^\s;,(:]*$/, '');
  if (cut.length < 160) cut = why.slice(0, 220);          // no place to break (a long path): the reason still shows
  return `<details class="chat-act bad" title="Not applied"${dir}><summary>${esc(head)}${bidi(cut)}<span class="more">… more</span></summary>${bidi(why.slice(cut.length))}</details>`;
}
/* An applied result with a warning: amber, the first part in a few lines, the whole text one click away (nothing is dropped). */
/* C28 / C30: the reply says parts or part numbers were set that the BOM does not hold: one click asks the agent again (the server drops the
   line once the BOM holds them) */
function chatAskAgainBtn(a, text) {
  if (!/^bom\.check:/.test(String(a))) return '';
  const named = /^(.+?) named in the reply but in no BOM line/.exec(String(text || ''));       // E2E 21/12 (c): the note has one click: the agent sends the card, or says the part is not in the BOM
  if (named) return btn('Ask the agent again', {kind: 'link', size: 'sm', act: 'ask-agent', ask: `Your reply names ${named[1]}, but no BOM line holds it. Send the BOM proposal card for it (all refs), or say plainly that it is not part of the BOM.`,
    title: 'Sends this to the agent in the chat. You approve its cards as usual.'});
  const what = String(text || '').replace(/^the reply says these are set, but no BOM line or waiting card holds them:\s*/, '');
  return btn('Ask the agent again', {kind: 'link', size: 'sm', act: 'ask-agent', ask: `Your reply says these are set, but the BOM does not hold them: ${what}. Send the BOM proposal cards that set them (all refs), or say plainly what is not set.`,
    title: 'Sends this to the agent in the chat. You approve its cards as usual.'});
}
function chatWarnHTML(name, text, he) {
  const s = String(text || '').replace(/\s*\(add it to the line's refs\)/g, '');       // the student cannot edit refs: the button asks the agent instead
  const head = `<b>${esc(name)} ${he ? '\u05d4\u05d5\u05d7\u05dc \u05e2\u05dd \u05d0\u05d6\u05d4\u05e8\u05d5\u05ea' : 'applied with warnings'}:</b> `;
  if (s.length <= 200) return `<span class="chat-act warn" title="Applied with warnings">${head}${esc(s)}</span>`;
  // E2E 21/12: several notes ("U1: ...; SW1: ...") fold to their count and the parts they name; the text of each is one click away
  const items = s.split(/;\s+(?=[A-Z][A-Za-z0-9_+-]*\d*:\s)|\n+/).map(x => x.trim()).filter(Boolean);
  if (items.length > 1) {
    const refs = [...new Set(items.map(x => (x.match(/^([A-Z][A-Za-z0-9_+-]*\d*):\s/) || [])[1]).filter(Boolean))];
    return `<details class="chat-act warn" title="Applied with warnings"><summary>${head}${esc(items.length + ' notes' + (refs.length ? ' (' + refs.slice(0, 6).join(', ') + (refs.length > 6 ? ', …' : '') + ')' : ''))}<span class="more"> · show</span></summary><ul>${items.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>`;
  }
  let cut = s.slice(0, 200).replace(/[\s;,(:][^\s;,(:]*$/, '');
  if (cut.length < 120) cut = s.slice(0, 200);
  return `<details class="chat-act warn" title="Applied with warnings"><summary>${head}${esc(cut)}<span class="more">… more</span></summary>${esc(s.slice(cut.length))}</details>`;
}
/* which engine and model wrote an answer: "Claude Code · sonnet", muted under it */
function chatEngineName(id) {
  const e = ((CONFIG && CONFIG.engines) || []).find(x => x.id === id);
  return (e && (e.title || e.name)) || String(id || '').replace(/_/g, ' ');
}
function chatEngineLabel(id, model) { return id ? chatEngineName(id) + (model ? ' · ' + model : '') : ''; }
/* R2/W22: the "no check ran" footer goes on an agent answer that states a zero count of errors, issues, problems or violations as a claim about the
   design when no CHECK ran in its turn. "A check ran" is read from what the server recorded on the message (a tool chip with `check: true`, the
   script it ran, or an applied action that is a check), never from the words of a label. A document read or a web look-up is not a check. The same
   holds for an earlier agent message of the turn, or a "Scope:" line (the tool's own review).
   The claim: a zero count next to the word ("0 errors", "no ERC errors", "0 DRC violations", "Errors: 0", and the Hebrew forms with or without a digit).
   Numbers that are not such a count ("0 ohm", "PA0 and", "keep BOOT0 low") never match. Hebrew words are built from character codes (no Hebrew
   literal in the source). */
const CHAT_CHECK_SCRIPT = /^(?:verify_part|schematic|schematic_review|board|lint|validate_netlist|rules|order_check|requirements|dfm|drc_origin|drc_jlc_map|verify_sources)\.py$/i;
const CHAT_CHECK_ACTION = /^(?:altium\.run_drc|order\.check|dfm\.triage)\b/;
const CHAT_SCH_SCRIPT = /^(?:schematic|schematic_review|validate_netlist)\.py$/i;      // what an ERC or schematic claim needs
const CHAT_BOARD_SCRIPT = /^(?:board|drc_[\w-]+)\.py$/i;                              // what a DRC or board claim needs
const CHAT_BOARD_ACTION = /^altium\.run_drc\b/;
const heWord = (...codes) => String.fromCharCode(...codes);
const HE_ERRORS = [heWord(1513, 1490, 1497, 1488, 1493, 1514), heWord(1489, 1506, 1497, 1493, 1514), heWord(1492, 1508, 1512, 1493, 1514),
  heWord(1502, 1502, 1510, 1488, 1497, 1501),
  heWord(1513, 1490, 1497, 1488, 1492), heWord(1489, 1506, 1497, 1492), heWord(1492, 1508, 1512, 1492), heWord(1502, 1502, 1510, 1488)].join('|');
const HE_NONE = [heWord(1488, 1497, 1503), heWord(1493, 1488, 1497, 1503), heWord(1500, 1488, ' '.charCodeAt(0), 1504, 1502, 1510, 1488, 1493), heWord(1500, 1500, 1488),
  heWord(1488, 1508, 1505), heWord(1500, 1488, 32, 1502, 1510, 1488, 1514, 1497),
  heWord(1500, 1488, 32, 1504, 1502, 1510, 1488), heWord(1500, 1488, 32, 1504, 1502, 1510, 1488, 1492)].join('|');          // ... "no", "none", "not found" (m., f.)
/* a sentence that states a condition ("if the route succeeds there would be no errors", "shown as success only if the DRC shows 0 ...") is a rule or a
   hypothesis, not a claim about the design */
const CHAT_CONDITIONAL = new RegExp('\\b(?:if|unless|would|whether|in case)\\b|(?:^|[\\s(,;:-])' + heWord(1493) + '?' + heWord(1488, 1501) + '(?=[\\s,])', 'iu');
const CHAT_ZERO_CLAIM = [
  /(?:^|[^\w.,\/-])(?:0|zero|no)\s+(?:[\w\/-]+\s+){0,2}(?:errors?|issues?|problems?|violations?|findings?)\b/i,
  /\b(?:errors?|issues?|problems?|violations?|findings?)\s*[:=]\s*(?:0|zero|none)\b/i,
  new RegExp('(?:^|[^\\w.,/-])0\\s+(?:' + HE_ERRORS + ')', 'u'),
  new RegExp('(?:^|\\s)(?:' + HE_NONE + ')\\s+(?:\\S+\\s+)?(?:' + HE_ERRORS + ')', 'u'),
  new RegExp('(?:' + HE_ERRORS + ')\\s*:\\s*0'),
  /(?:^|[^\w.,\/-])0\s+(?:fehler|probleme|verstöße|erreurs|problèmes|errores|problemas)(?![\p{L}])/iu,
];
const CHAT_ANY_SCRIPT = /([\w.-]+\.py)\b/;
/* The kinds of check this message's chips record: 'sch' (a schematic or ERC check), 'board' (a board or DRC check), 'other' (any other check script).
   A chip says its script in data; an older chip without it is judged from the command it kept in `raw`. A chip that is not ok, or a claimed chip
   (the model's word, no run behind it), is no check. */
function chatCheckKinds(m) {
  const k = new Set();
  (m.tools || []).forEach(x => {
    if (!x || x.s === 'claimed' || (x.st && x.st !== 'ok')) return;
    const name = String(x.script || ((CHAT_ANY_SCRIPT.exec(String(x.raw || '')) || [])[1]) || '');
    if (CHAT_SCH_SCRIPT.test(name)) k.add('sch');
    else if (CHAT_BOARD_SCRIPT.test(name)) k.add('board');
    else if (CHAT_CHECK_SCRIPT.test(name) || (x.check === true && !name)) k.add('other');
  });
  (m.applied || []).forEach(a => {
    if (CHAT_BOARD_ACTION.test(String(a))) k.add('board');
    else if (CHAT_CHECK_ACTION.test(String(a))) k.add('other');
  });
  if (/\bScope:/.test(m.text || '')) k.add('sch');      // the tool's own review of the sheet
  return k;
}
function chatHasCheck(m) { return chatCheckKinds(m).size > 0; }
const CHAT_KIND_SCH = new RegExp('\\bERC\\b|schematic|electrical rule|' + heWord(1505, 1499, 1502), 'i');
const CHAT_KIND_BOARD = new RegExp('\\bDRC\\b|design rule|\\bboard\\b|\\bpcb\\b|layout|routing|clearance|' + heWord(1500, 1493, 1495), 'i');
const CHAT_CLAUSE = new RegExp('[;\\u060c]|,(?!\\d)|(?<!(?:errors?|issues?|problems?|violations?|findings?|' + HE_ERRORS + '))\\s*:', 'iu');      // "Errors: 0" is one clause
/* a sentence states a zero count unless a condition ("if", "only if", "would") opens it before the count: "0 errors, and tell me if you want a re-run" still does */
function chatStatesZero(sn) {
  /* judged clause by clause (; , : and the Arabic comma; a colon before a zero is the "Errors: 0" form): a condition counts only inside the clause that
     holds the count, so "If you want I can re-run; the schematic has 0 errors" and "I checked whether the nets connect: 0 errors" still state it */
  return sn.split(CHAT_CLAUSE).some(cl => {
    const at = CHAT_ZERO_CLAIM.map(rx => cl.search(rx)).filter(i => i >= 0);
    if (!at.length) return false;
    const c = cl.search(CHAT_CONDITIONAL);
    return !(c >= 0 && c <= Math.min(...at));
  });
}
function chatUncheckedClaim(m) {
  const t = m.text || '';
  if (m.role !== 'agent' || m.by === 'button' || m.followup) return false;
  const claims = t.split(/(?<=[.!?])\s+|\n+/).filter(chatStatesZero);
  if (!claims.length) return false;
  const have = chatCheckKinds(m);
  const chat = (typeof S !== 'undefined' && S && S.chat) || [];
  const at = chat.indexOf(m);
  for (let i = at > 0 ? at - 1 : chat.length - 1; i >= 0 && at !== 0; i--) {
    const p = chat[i];
    if (p.role === 'user') break;
    if (p.role === 'agent') chatCheckKinds(p).forEach(k => have.add(k));
  }
  /* each sentence that states a zero count needs a check of ITS kind: an ERC or schematic claim a schematic check, a DRC or board claim a board check
     (both words: both), a claim of neither kind any check; rules.py, verify_sources.py, verify_part.py are checks of something else */
  return claims.some(sn => {
    const need = [CHAT_KIND_SCH.test(sn) ? 'sch' : '', CHAT_KIND_BOARD.test(sn) ? 'board' : ''].filter(Boolean);
    return need.length ? need.some(k => !have.has(k)) : have.size === 0;
  });
}
function chatNotChecked(m) {      // the tool's own review lists what it did not check: a click shows every item, never only the first few
  const l = m.not_checked || [];
  return l.length > 8 ? `<details class="chat-act"><summary>All ${l.length} things not checked</summary><ul>${l.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : '';
}
function chatAnnounceNote(m) {      // a sentence the server replaced with "Not done yet" is kept here, labelled not done: nothing disappears silently
  const l = (m.announce_removed || []).filter(Boolean);
  if (!l.length) return '';
  const he = /[\u0590-\u05ff]/.test(l.join(' '));
  return `<details class="chat-act chat-removed"><summary>${he ? '\u05de\u05d4 \u05e0\u05db\u05ea\u05d1 \u05d1\u05d8\u05d9\u05d5\u05d8\u05d4 (\u05dc\u05d0 \u05d1\u05d5\u05e6\u05e2):' : 'What the draft said (not done):'}</summary><ul>${l.map(x => `<li dir="auto">${esc(x)}</li>`).join('')}</ul></details>`;
}
function chatEngineFoot(m) {
  const l = chatEngineLabel(m.engine, m.model);
  const claim = chatUncheckedClaim(m);
  const scope = claim ? '<div class="eng" title="R2/W22">No check ran behind this sentence: the model read the sheet and wrote it. It is not a statement that the sheet is correct.</div>' : '';
  return (l ? `<div class="eng" title="The engine and model that wrote this answer">${esc(l)}</div>` : '') + scope;
}
/* A message a button sent (generated: true) is not the student's own words: it shows as a small action marker, in the language of the conversation
   (the text sent to the engine stays as it is; the reply language follows what the student typed). */
const CHAT_MARKER_HE = {
  'Propose the parts for the confirmed idea.': '\u05d4\u05e6\u05e2\u05ea \u05d7\u05dc\u05e7\u05d9\u05dd \u05dc\u05e8\u05e2\u05d9\u05d5\u05df \u05e9\u05d0\u05d5\u05e9\u05e8',
  'Draw the schematic from the approved parts.': '\u05e6\u05d9\u05d5\u05e8 \u05d4\u05e1\u05db\u05de\u05d4 \u05de\u05d4\u05d7\u05dc\u05e7\u05d9\u05dd \u05e9\u05d0\u05d5\u05e9\u05e8\u05d5',
  'List the findings of this report in the DFM table, then tell me which ones look real.': '\u05e8\u05d9\u05e9\u05d5\u05dd \u05d4\u05de\u05de\u05e6\u05d0\u05d9\u05dd \u05e9\u05dc \u05d4\u05d3\u05d5\u05d7 \u05d1\u05d8\u05d1\u05dc\u05ea DFM',
};
function chatMarkerText(text, history) {
  const typed = (history || []).filter(x => x.role === 'user' && !x.generated && x.text).map(x => x.text);
  const he = /[\u0590-\u05ff]/.test(typed.slice(-3).join(' '));
  if (he && CHAT_MARKER_HE[text]) return CHAT_MARKER_HE[text];
  // E2E 21/12: a button's long request to the agent is not shown as if the student wrote it: the marker says what was asked in a few words
  // (its first clause, before the list of parts or the instructions to the agent); the whole text stays in the marker's tooltip
  const t = String(text).replace(/\.$/, '');
  if (t.length <= 80) return t;
  const head = t.split(/:\s|\.\s/)[0].replace(/\s*\([^)]*\)/g, '').trim();
  return (head.length > 90 ? head.slice(0, 88).replace(/\s+\S*$/, '') + '…' : head) || t.slice(0, 80) + '…';
}
/* The language of the conversation: what the student typed last (a button's own text is the tool's English, never a hint). */
function chatConvIsHe(history) {
  const typed = (history || []).filter(x => x.role === 'user' && !x.generated && x.text).map(x => x.text);
  return chatIsHe(typed.slice(-3).join(' '));
}
/* C14: the server's "re-checking" note (record.recheck = the topics a part change un-verified) carries its actions here: each requirement's own
   words with its own Still true (the click confirms that text only, never one the student did not see), and one Open Idea. Drawn from the
   idea as it is now: a requirement no longer waiting (answered on either page, changed, gone) or listed again by a newer note has no live
   button, after a reload too. */
function chatRecheckItems(m) {
  if (!m || !Array.isArray(m.recheck) || !m.recheck.length) return [];
  const chat = (typeof S !== 'undefined' && S && S.chat) || [], at = chat.findIndex(x => x === m || (x && x.recheck === m.recheck));      // msgHTML draws a copy: its recheck list is the record's own
  const items = (S && S.idea && S.idea.agreed) || [];
  const newer = t => chat.slice(at + 1).some(x => x && x.role === 'agent' && Array.isArray(x.recheck) && x.recheck.includes(t));
  return m.recheck.map(t => items.find(i => i && i.topic === t))
    .filter(i => i && i.status === 'unverified' && !(at >= 0 && newer(i.topic)));
}
function chatRecheckHTML(m) {
  const open = chatRecheckItems(m);
  if (!open.length) return '';
  const he = chatConvIsHe(S.chat);
  const rows = open.map(i => `<li class="chat-recheck-row" data-topic="${esc(i.topic)}"><span dir="auto"><b>${esc(i.topic)}</b>: ${esc(i.text || '')}</span>` +
    (i.unverified_reason ? ` <span class="muted" dir="auto">(${esc(i.unverified_reason)})</span>` : '') + ' ' +
    btn(he ? '\u05e2\u05d3\u05d9\u05d9\u05df \u05e0\u05db\u05d5\u05df' : 'Still true', {size: 'sm', kind: 'line', icon: 'check', act: 'chat-recheck-ok', topic: i.topic, seen: i.text || '',
      title: he ? '\u05d1\u05d3\u05e7\u05ea \u05de\u05d5\u05dc \u05d4\u05d7\u05dc\u05e7 \u05d4\u05d7\u05d3\u05e9: \u05d4\u05d3\u05e8\u05d9\u05e9\u05d4 \u05e0\u05e9\u05d0\u05e8\u05ea \u05db\u05de\u05d5 \u05e9\u05d4\u05d9\u05d0' : 'You checked it against the new part: keep this requirement as written'}) + '</li>').join('');
  const openIdea = btn(he ? '\u05e4\u05ea\u05d9\u05d7\u05ea \u05d4\u05e8\u05e2\u05d9\u05d5\u05df' : 'Open Idea', {size: 'sm', kind: 'link', act: 'chat-recheck-open', title: he ? '\u05dc\u05e9\u05e0\u05d5\u05ea \u05d0\u05ea \u05d4\u05d3\u05e8\u05d9\u05e9\u05d4 \u05d1\u05d3\u05e3 \u05d4\u05e8\u05e2\u05d9\u05d5\u05df' : 'Change the requirement on the Idea page'});
  return `<div class="chat-recheck" role="group" aria-label="${esc(he ? '\u05d3\u05e8\u05d9\u05e9\u05d5\u05ea \u05dc\u05d1\u05d3\u05d9\u05e7\u05d4 \u05de\u05d7\u05d3\u05e9' : 'Requirements to re-check')}"><ul>${rows}</ul><div class="acts">${openIdea}</div></div>`;
}
function msgHTML(m, undoTs) {
  if (m.role === 'user' && m.generated) {
    const about = m.about ? ` <span${(CHAT_CHIPS[m.about.kind] || {}).mono ? ' class="m"' : ''}>${esc(m.about.label)}</span>` : '';
    return `<div class="msg agent note"><div class="acts"><span class="chat-act" dir="auto" title="${esc(String(m.text || '').length > 80 ? 'Sent by a button. The request in full: ' + m.text : 'Sent by a button')}">${esc(chatMarkerText(m.text, S.chat))}${about}</span></div></div>`;
  }
  if (m.role === 'user') {
    const about = m.source ? `<div class="about">About ${chip(m.source, '')}</div>`
      : m.about ? `<div class="about">About <span${(CHAT_CHIPS[m.about.kind] || {}).mono ? ' class="m"' : ''}>${esc(m.about.label)}</span></div>` : m.screen ? `<div class="about">About ${esc(m.screen)}</div>` : '';
    return `<div class="msg user">${about}<div class="bubble" dir="auto">${esc(m.text)}</div></div>`;
  }
  if (m.role === 'ctx') return ctxHTML(m.part);
  if (m.role === 'agent') {
    const live = m === chatTail;
    if (chatIsPartial(m)) return toolsHTML(m.tools) + chatPartialHTML(m, live) + propsHTML(m.proposals || (m.proposal ? [m.proposal] : [])) + chatDeniedHTML(m, live);
    if (m.error || m.decision) return '';      // a failed reply becomes Retry under the box; a decision is the proposal card's own state
    if (m.by === 'button') {                    // the note the server wrote for the agent after a button step: its text is not for the student, the chips are
      const he = chatConvIsHe(S.chat), chips = chatActsGrouped(m.applied || [], m.warned || {}).map(g => (m.warned || {})[g.a]
        ? chatWarnHTML(chatActLabel(g.a.split(/[:( ]/)[0], he), m.warned[g.a], he)
        : chatActGroupChip(g, he)).join('');
      return chips ? `<div class="msg agent note"><div class="acts">${chips}</div></div>` : '';
    }
    const props = propsHTML(m.proposals || (m.proposal ? [m.proposal] : []));
    const undo = m.ts === undoTs && ((m.applied || []).includes('idea.diagram.edit') || m.diagram_edit)
      ? `<div class="undo">${btn('Undo diagram change', {size: 'sm', icon: 'undo', act: 'undo-diagram', title: 'Undo diagram change'})}</div>` : '';
    // the agent thinks the idea is agreed: the student confirms with one click (no quote check)
    const ready = '';       // E2E 21/12 (c): the Idea page's Confirm idea is the one way; the chat does not offer a second button
    // an applied result that carries a warning is amber and shows it in full: "done" must never hide what Altium or a check flagged
    const warned = m.warned || {};
    // a step held for the student's yes (consent refusal) with the one-click question showing is not a failure: the question is the answer
    const heldForYes = a => (m.held || []).includes(a);      // only the refusals the server itself answered with that question (record.held)
    const {notices: chatNotices, fails} = chatRefusedSplit((m.refused || []).filter(a => !heldForYes(a)));
    const he = chatIsHe(m.text);
    const done = chatActsGrouped((m.applied || []).filter(a => a !== 'idea.ready'), warned).map(g => warned[g.a]
      ? chatWarnHTML(chatActLabel(g.a.split(/[:( ]/)[0], he), warned[g.a], he) + chatAskAgainBtn(g.a, warned[g.a])
      : chatActGroupChip(g, he))
      .concat(chatNotices.map(a => chatNoticeHTML(a, m.text)), fails.map(a => chatRefusedHTML(a, m.text) +
        (/^(altium|library)\./.test(a) && live && (typeof altiumFailPlain !== 'function' || altiumFailPlain(a, chatFailCtx()).retry) ? btn(he ? '\u05e9\u05d5\u05d1' : 'Retry', {kind: 'link', size: 'sm', act: 'suggest', answer: '1', text: (he ? '\u05dc\u05d4\u05e8\u05d9\u05e5 \u05e9\u05d5\u05d1: ' : 'Run this again: ') + chatRetryWords(a, he)}) : '') +
        (/the agent edited system files/.test(a) && /could NOT be restored|the rest could NOT be/.test(a) ? btn('Restore system files', {kind: 'pri', size: 'sm', act: 'tool-restore', title: 'Puts the tool\'s own files that the agent changed back to the installed version. Your projects are not touched.'}) : '')));
    const acts = done.length ? `<div class="acts">${done.join('')}</div>` : '';
    // the stored text ends with "(Not applied: ...)" for older readers; the red chips say it here
    if ((m.refused || []).length && m.text) m = {...m, text: m.text.replace(/\n*\((?:Not applied|\u05dc\u05d0 \u05d4\u05d5\u05d7\u05dc): [\s\S]*\)\s*$/, '')};
    if (m.text) m = {...m, text: chatScrubRawSteps(m.text, he)};
    // the engine writes its text before the actions run, so "placed" may stand above a red chip: say so before the text
    const nRef = fails.length;
    const after = m.followup ? '<div class="chat-followup" role="note">After the results</div>' : '';     // the server's own second turn, written once the actions had answered
    const head = after + (nRef && m.text ? `<div class="acts"><span class="chat-act bad" role="note">${he ? `\u05dc\u05d0 \u05d4\u05db\u05dc \u05d4\u05ea\u05d1\u05e6\u05e2: ${nRef} ${nRef > 1 ? '\u05e6\u05e2\u05d3\u05d9\u05dd' : '\u05e6\u05e2\u05d3'} \u05e0\u05db\u05e9\u05dc\u05d5 (\u05d1\u05d0\u05d3\u05d5\u05dd, \u05dc\u05de\u05d8\u05d4)` : `Not all of this happened: ${nRef} step${nRef > 1 ? 's' : ''} failed (red, below)`}</span></div>` : '');
    return toolsHTML(m.tools) + (m.text ? `<div class="msg agent">${head}<div class="txt" dir="auto">${chatDir(fmt(chatScrub(m.text), m.cites))}</div>${chatNotChecked(m)}${chatAnnounceNote(m)}${acts}${chatRecheckHTML(m)}${undo}${ready}${chatEngineFoot(m)}</div>` : '') + props + chatDeniedHTML(m, live);
  }
  return '';
}

/* ---------- conversation list ---------- */
function renderConvs() {
  const box = $('#convs'), trigger = $('[data-act="convs"]');
  if (!box) return;
  box.hidden = !convsOpen;
  if (trigger) trigger.setAttribute('aria-expanded', String(convsOpen));
  if (!convsOpen) { box.innerHTML = ''; delete box.dataset.html; return; }
  const item = r => {
    const last = r.id === S.session ? [...S.chat].reverse().find(m => (m.role === 'user' || m.role === 'agent') && m.text && !m.error && !m.decision) : r.last;
    const prev = last ? (last.role === 'user' ? 'You: ' : '') + chatPlain(last.text) : 'No messages yet';
    const anc = chatAnchor(r);
    return `<button type="button" class="conv" data-thread="${esc(r.id)}" aria-current="${r.id === S.session}">` +
      `<span class="ct"><span class="cn">${anc ? `<span class="anc">${esc(anc)}</span>` : ''}${esc(r.title || 'New chat')}</span><small>${esc(chatWhen(r.updated))}</small></span>` +
      `<span class="cp${last ? '' : ' none'}" dir="auto">${esc(prev)}</span></button>`;
  };
  const html = (S.sessions || []).map(item).join('');
  if (html !== box.dataset.html) {
    if (box.contains(document.activeElement) && box.dataset.html) return;      // never rebuild the list under the user's focus
    box.innerHTML = html;
    box.dataset.html = html;
  }
}
function chatCloseConvs(focusTrigger) {
  if (!convsOpen) return;
  convsOpen = false;
  renderConvs();
  if (focusTrigger) { const t = $('[data-act="convs"]'); if (t) t.focus({preventScroll: true}); }
}

/* ---------- the thread ---------- */
function chatStage() {
  let v = typeof mainView === 'function' ? mainView() : null;
  if (v && typeof v === 'object') v = v.tab || v.page || v.id || v.stage;
  if (!v) v = page === 'workspace' ? tab : page;
  return String(v || '').split(/[:/]/).pop();
}
const CHAT_PROMPTS = {
  idea: ['What is still open?', 'What should I decide first?'],
  bom: ['Check stock for the whole BOM', 'Which parts still need models?', 'Which parts need a second look?'],
  sch: ['Review this sheet', 'Check the power and ground connections'],
  pcb: ['What should I place first?', 'Which nets are critical?'],
  rules: ['Which rules are below the JLC minimum?', 'Why do my rules differ from the preset?'],
  outputs: ['What do I send to JLC?', 'Is the BOM ready to export?'],
  checks: ['What is still open?', 'Which findings are real issues?'],
  sources: ['Which parts have no datasheet?'],
};
/* The chips come from the project's state: the server's stages[] (the stage where the work goes on: its open issues, or its next step),
   then the page's own starter questions. When the agent's last turn asked a yes/no (its structured `ask`), the two answers come first
   as one-click quick replies. [{text, label, quick}] */
const CHAT_STAGE_NAMES = {idea: 'the idea', bom: 'the BOM', sch: 'the schematic', pcb: 'the layout', rules: 'the rules', outputs: 'the outputs', checks: 'DFM'};
function chatSuggestionItems() {
  const items = [];
  let last = S.chat.at(-1);
  if (!(last && last.role === 'agent' && last.ask && last.ask.question)) {
    // a question marked keep (the schematic one) stays reachable after other messages, until it is answered or its sheet exists (A6)
    const i = S.chat.findLastIndex(m => m && m.role === 'agent' && m.ask && m.ask.keep);
    const open = i >= 0 && !(S.sheets && S.sheets.length) && !S.chat.slice(i + 1).some(m => m && m.role === 'user' && !m.generated && [S.chat[i].ask.yes, S.chat[i].ask.no].includes(String(m.text || '').trim()));
    last = open ? S.chat[i] : null;
  }
  const onPage = chatStage() === 'idea' && typeof ideaOpenAsks === 'function' && !!ideaOpenAsks();       // E2E 21/12: the Idea page answers the agent's questions in place: one place, not chips too
  if (last && last.role === 'agent' && last.ask && last.ask.question && !onPage) {
    const ch = Array.isArray(last.ask.options) && last.ask.options.length ? last.ask.options : [last.ask.yes || 'Yes', last.ask.no || 'No'];
    ch.forEach(text => items.push({text, quick: true}));
  }
  if (typeof dock !== 'undefined' && dock.open) {      // in a window: about what it shows
    items.push({text: 'Explain what I see here'}, {text: 'What should I check here?'});
    return items;
  }
  if (currentRow().anchor) {
    items.push(...['Why did we pick this part?', 'Find an in-stock alternative', 'What should I check in the datasheet?'].map(text => ({text})));
    return items.slice(0, items.some(i => i.quick) ? 4 : 3);
  }
  const stages = Array.isArray(S.stages) ? S.stages : [];
  const here = stages.find(x => x && x.id === chatStage());       // U8: a chip speaks about the page the student is on, never about another stage
  const name = here && (CHAT_STAGE_NAMES[here.id] || here.id);
  if (here && here.state === 'issues') items.push({text: `What is wrong in ${name}, and how do I fix it?`});
  const nh = typeof nowList === 'function' ? nowList()[0] : null;       // S1: the chip says the header's Now, never another stage's own next
  const hereId = here && here.id;       // NEW-1: on Sources, Skills or Settings there is no stage here
  const nxt = nh ? nh.what + (STAGE_TITLES[nh.page] && nh.page !== hereId ? ' (' + STAGE_TITLES[nh.page] + ')' : '') : '';
  // one next step per screen: a page that has its own Next button (every stage page but the last) is not given a second one here (X8)
  const pageNext = here && typeof stageNextBtn === 'function' ? stageNextBtn(here.id) : '';
  if (nxt && !pageNext) items.push({text: `Help me with the next step: ${nxt}`});
  const stocked = !!(S.totals && S.totals.buy > 0 && S.totals.checking === 0);       // UX 10: stock was checked for every line: the chip would repeat it
  items.push(...(CHAT_PROMPTS[chatStage()] || CHAT_PROMPTS.checks).filter(text => !(stocked && text === 'Check stock for the whole BOM')).map(text => ({text})));
  const seen = new Set();
  return items.filter(i => !seen.has(i.text) && seen.add(i.text)).slice(0, items.some(i => i.quick) ? 4 : 3);
}
/* A chip shows in the language of the conversation (Hebrew when the student's last typed messages are Hebrew); the label it shows is also the text it sends, so the bubble and the reply follow the same language. */
const CHAT_CHIP_HE = {
  'Explain what I see here': '\u05d4\u05e1\u05d1\u05e8 \u05dc\u05d9 \u05de\u05d4 \u05d0\u05e0\u05d9 \u05e8\u05d5\u05d0\u05d4 \u05db\u05d0\u05df', 'What should I check here?': '\u05de\u05d4 \u05db\u05d3\u05d0\u05d9 \u05dc\u05d1\u05d3\u05d5\u05e7 \u05db\u05d0\u05df?',
  'What is still open?': '\u05de\u05d4 \u05e2\u05d3\u05d9\u05d9\u05df \u05e4\u05ea\u05d5\u05d7?', 'What should I decide first?': '\u05e2\u05dc \u05de\u05d4 \u05db\u05d3\u05d0\u05d9 \u05dc\u05d4\u05d7\u05dc\u05d9\u05d8 \u05e7\u05d5\u05d3\u05dd?',
  'Check stock for the whole BOM': '\u05d1\u05d3\u05d9\u05e7\u05ea \u05de\u05dc\u05d0\u05d9 \u05dc\u05db\u05dc \u05d4-BOM', 'Which parts still need models?': '\u05dc\u05d0\u05d9\u05dc\u05d5 \u05d7\u05dc\u05e7\u05d9\u05dd \u05e2\u05d3\u05d9\u05d9\u05df \u05d7\u05e1\u05e8\u05d9\u05dd \u05de\u05d5\u05d3\u05dc\u05d9\u05dd?',
  'Which parts need a second look?': '\u05d0\u05d9\u05dc\u05d5 \u05d7\u05dc\u05e7\u05d9\u05dd \u05d3\u05d5\u05e8\u05e9\u05d9\u05dd \u05e2\u05d5\u05d3 \u05de\u05d1\u05d8?', 'Review this sheet': '\u05e1\u05e7\u05d9\u05e8\u05ea \u05d4\u05d3\u05e3 \u05d4\u05d6\u05d4',
  'Check the power and ground connections': '\u05d1\u05d3\u05d9\u05e7\u05ea \u05d7\u05d9\u05d1\u05d5\u05e8\u05d9 \u05d4\u05de\u05ea\u05d7 \u05d5\u05d4\u05d0\u05e8\u05e7\u05d4', 'What should I place first?': '\u05de\u05d4 \u05db\u05d3\u05d0\u05d9 \u05dc\u05de\u05e7\u05dd \u05e7\u05d5\u05d3\u05dd?',
  'Which nets are critical?': '\u05d0\u05d9\u05dc\u05d5 \u05e8\u05e9\u05ea\u05d5\u05ea \u05e7\u05e8\u05d9\u05d8\u05d9\u05d5\u05ea?', 'Which rules are below the JLC minimum?': '\u05d0\u05d9\u05dc\u05d5 \u05db\u05dc\u05dc\u05d9\u05dd \u05de\u05ea\u05d7\u05ea \u05dc\u05de\u05d9\u05e0\u05d9\u05de\u05d5\u05dd \u05e9\u05dc JLC?',
  'Why do my rules differ from the preset?': '\u05dc\u05de\u05d4 \u05d4\u05db\u05dc\u05dc\u05d9\u05dd \u05e9\u05dc\u05d9 \u05e9\u05d5\u05e0\u05d9\u05dd \u05de\u05d4\u05e7\u05d1\u05d5\u05e2 \u05de\u05e8\u05d0\u05e9?', 'What do I send to JLC?': '\u05de\u05d4 \u05e9\u05d5\u05dc\u05d7\u05d9\u05dd \u05dc-JLC?',
  'Is the BOM ready to export?': '\u05d4\u05d0\u05dd \u05d4-BOM \u05de\u05d5\u05db\u05df \u05dc\u05d9\u05d9\u05e6\u05d5\u05d0?', 'Which findings are real issues?': '\u05d0\u05d9\u05dc\u05d5 \u05de\u05de\u05e6\u05d0\u05d9\u05dd \u05d4\u05dd \u05d1\u05e2\u05d9\u05d5\u05ea \u05d0\u05de\u05d9\u05ea\u05d9\u05d5\u05ea?',
  'Which parts have no datasheet?': '\u05dc\u05d0\u05d9\u05dc\u05d5 \u05d7\u05dc\u05e7\u05d9\u05dd \u05d0\u05d9\u05df \u05d3\u05e3 \u05e0\u05ea\u05d5\u05e0\u05d9\u05dd?', 'Why did we pick this part?': '\u05dc\u05de\u05d4 \u05d1\u05d7\u05e8\u05e0\u05d5 \u05d1\u05d7\u05dc\u05e7 \u05d4\u05d6\u05d4?',
  'Find an in-stock alternative': '\u05de\u05e6\u05d0 \u05d7\u05dc\u05d5\u05e4\u05d4 \u05d1\u05de\u05dc\u05d0\u05d9', 'What should I check in the datasheet?': '\u05de\u05d4 \u05dc\u05d1\u05d3\u05d5\u05e7 \u05d1\u05d3\u05e3 \u05d4\u05e0\u05ea\u05d5\u05e0\u05d9\u05dd?', 'Yes': '\u05db\u05df', 'No': '\u05dc\u05d0',
};
const CHAT_STAGE_HE = {'the idea': '\u05d4\u05e8\u05e2\u05d9\u05d5\u05df', 'the BOM': '\u05d4-BOM', 'the schematic': '\u05d4\u05e1\u05db\u05de\u05d4', 'the layout': '\u05d4\u05dc\u05d5\u05d7', 'the rules': '\u05d4\u05db\u05dc\u05dc\u05d9\u05dd', 'the outputs': '\u05d4\u05e4\u05dc\u05d8\u05d9\u05dd', 'DFM': '\u05d4-DFM'};
const CHAT_NEXT_HE = {
  'Ask the agent to write the schematic': '\u05db\u05ea\u05d9\u05d1\u05ea \u05e8\u05e9\u05d9\u05de\u05ea \u05d4\u05d7\u05d9\u05d1\u05d5\u05e8\u05d9\u05dd',   'Write the netlist': '\u05db\u05ea\u05d9\u05d1\u05ea \u05e8\u05e9\u05d9\u05de\u05ea \u05d4\u05d7\u05d9\u05d1\u05d5\u05e8\u05d9\u05dd', 'Run ERC': '\u05d4\u05e8\u05e6\u05ea \u05d4-ERC', 'Review ERC': '\u05e1\u05e7\u05d9\u05e8\u05ea \u05d4-ERC',
  'Confirm the idea': '\u05d0\u05d9\u05e9\u05d5\u05e8 \u05d4\u05e8\u05e2\u05d9\u05d5\u05df', 'Approve the proposed parts': '\u05d0\u05d9\u05e9\u05d5\u05e8 \u05d4\u05d7\u05dc\u05e7\u05d9\u05dd \u05e9\u05d4\u05d5\u05e6\u05e2\u05d5', 'Propose the parts': '\u05d4\u05e6\u05e2\u05ea \u05d7\u05dc\u05e7\u05d9\u05dd', 'Fix the BOM': '\u05ea\u05d9\u05e7\u05d5\u05df \u05d4-BOM',
  'Review the BOM': '\u05e1\u05e7\u05d9\u05e8\u05ea \u05d4-BOM', 'Fix the schematic': '\u05ea\u05d9\u05e7\u05d5\u05df \u05d4\u05e1\u05db\u05de\u05d4', 'Draw in Altium': '\u05e9\u05e8\u05d8\u05d5\u05d8 \u05d1-Altium', 'Place parts': '\u05de\u05d9\u05e7\u05d5\u05dd \u05d4\u05d7\u05dc\u05e7\u05d9\u05dd', 'Place the parts again': '\u05de\u05d9\u05e7\u05d5\u05dd \u05d4\u05d7\u05dc\u05e7\u05d9\u05dd \u05de\u05d7\u05d3\u05e9',
  'Route the board': '\u05e0\u05d9\u05ea\u05d5\u05d1 \u05d4\u05dc\u05d5\u05d7', 'Finish the routing': '\u05d4\u05e9\u05dc\u05de\u05ea \u05d4\u05e0\u05d9\u05ea\u05d5\u05d1', 'See the problems': '\u05e6\u05e4\u05d9\u05d9\u05d4 \u05d1\u05d1\u05e2\u05d9\u05d5\u05ea', 'Build the library, draw again': '\u05d1\u05e0\u05d9\u05d9\u05ea \u05d4\u05e1\u05e4\u05e8\u05d9\u05d9\u05d4 \u05d5\u05e9\u05e8\u05d8\u05d5\u05d8 \u05de\u05d7\u05d3\u05e9',
  'Check the board': '\u05d1\u05d3\u05d9\u05e7\u05ea \u05d4\u05dc\u05d5\u05d7', 'Check the board again': '\u05d1\u05d3\u05d9\u05e7\u05ea \u05d4\u05dc\u05d5\u05d7 \u05e9\u05d5\u05d1', 'Fix the board': '\u05ea\u05d9\u05e7\u05d5\u05df \u05d4\u05dc\u05d5\u05d7', 'Apply the rules': '\u05d4\u05d7\u05dc\u05ea \u05d4\u05db\u05dc\u05dc\u05d9\u05dd', 'Generate outputs': '\u05d4\u05e4\u05e7\u05ea \u05e7\u05d1\u05e6\u05d9 \u05d4\u05e4\u05dc\u05d8',
  'Export again': '\u05d9\u05d9\u05e6\u05d5\u05d0 \u05de\u05d7\u05d3\u05e9', 'Add a DFM report': '\u05d4\u05d5\u05e1\u05e4\u05ea \u05d3\u05d5\u05d7 DFM', 'Review the DFM report': '\u05e1\u05e7\u05d9\u05e8\u05ea \u05d3\u05d5\u05d7 \u05d4-DFM', 'Resolve the blocker': '\u05e4\u05ea\u05e8\u05d5\u05df \u05d4\u05d7\u05e1\u05dd',
  'Idea': '\u05d4\u05e8\u05e2\u05d9\u05d5\u05df', 'BOM': '\u05d4-BOM', 'Schematic': '\u05d4\u05e1\u05db\u05de\u05d4', 'Layout': '\u05d4\u05dc\u05d5\u05d7', 'Rules': '\u05d4\u05db\u05dc\u05dc\u05d9\u05dd', 'Outputs': '\u05d4\u05e4\u05dc\u05d8\u05d9\u05dd', 'DFM': '\u05d4-DFM',
};
function chatChipLabel(text) {
  if (!chatConvIsHe(S.chat)) return text;
  if (CHAT_CHIP_HE[text]) return CHAT_CHIP_HE[text];
  let m = /^What is wrong in (.+), and how do I fix it\?$/.exec(text);
  if (m) return `\u05de\u05d4 \u05dc\u05d0 \u05ea\u05e7\u05d9\u05df \u05d1${(CHAT_STAGE_HE[m[1]] || m[1]).replace(/^\u05d4/, '')}, \u05d5\u05d0\u05d9\u05da \u05de\u05ea\u05e7\u05e0\u05d9\u05dd?`;
  m = /^Help me with the next step: (.+)$/.exec(text);
  return m ? `\u05e2\u05d6\u05e8\u05d4 \u05d1\u05e6\u05e2\u05d3 \u05d4\u05d1\u05d0: ${CHAT_NEXT_HE[m[1]] || m[1]}` : text;
}
const chatSuggestions = () => chatSuggestionItems().map(i => i.text);
function chatAnnounce(text) {
  const live = $('#chat-live');
  if (!live) return;
  live.textContent = '';
  setTimeout(() => { live.textContent = text; }, 40);
}
/* Where the thread rests at its end: the bottom, except when the newest agent answer is taller than the window: then its first line,
   so the question it asks is never above the view with only its log lines and chips in it. */
function chatFollowTarget(sc) {
  const bottom = sc.scrollHeight - sc.clientHeight;
  const agents = sc.querySelectorAll ? sc.querySelectorAll('.msg.agent:not(.note)') : [];
  const last = agents.length ? agents[agents.length - 1] : null;
  if (!last || !last.getBoundingClientRect) return bottom;
  const users = sc.querySelectorAll('.msg.user');
  const lu = users.length ? users[users.length - 1] : null;
  if (lu && (lu.compareDocumentPosition(last) & 4) === 0) return bottom;      // the student's own words are the newest: show them
  const top = last.getBoundingClientRect().top - sc.getBoundingClientRect().top + sc.scrollTop - 8;
  return sc.scrollHeight - top > sc.clientHeight + 4 ? Math.max(0, Math.min(top, bottom)) : bottom;
}
/* The thread follows its end only while the student is there. Scrolled up, they keep their place and "Jump to latest" shows. */
function chatFollow() {
  const sc = $('#msgs');
  if (!sc) return;
  if (chatAtEnd) {
    const to = chatFollowTarget(sc);
    if (Math.abs(sc.scrollTop - to) > 1) sc.scrollTop = to;
  }
  // "Jump to latest" follows the real geometry (not only scroll events): while an answer grows below the fold it stays visible
  const j = $('#chat-jump');
  const away = sc.scrollHeight - sc.scrollTop - sc.clientHeight > 48;
  const hide = chatAtEnd && !away;
  if (j && j.hidden !== hide) j.hidden = hide;
}
function chatJump() {
  const sc = $('#msgs'), j = $('#chat-jump');
  const hadFocus = j && document.activeElement === j;
  chatAtEnd = true;
  chatFollow();
  if (hadFocus && sc) sc.focus({preventScroll: true});      // the button hides: focus stays in the chat
}
/* a render error must never blank the conversation: keep what is on screen and offer a retry */
function renderThread(force) {
  if (!S || !Array.isArray(S.chat)) return;       // C52: the Altium probe can answer before the project is read: nothing to draw yet, which is no failure
  try { renderThreadInner(force); chatRenderFailed(false); }
  catch (e) { console.error('chat render failed', e); lastChatKey = ''; chatRenderFailed(true); }
}
function chatRenderFailed(bad) {
  const box = $('#chat-thread');
  if (!box || !box.parentNode) return;
  let n = document.getElementById('chat-render-retry');
  if (!bad) { if (n) n.remove(); return; }
  if (n) return;
  n = document.createElement('div');
  n.id = 'chat-render-retry';
  n.className = 'chat-render-retry';
  n.setAttribute('role', 'alert');
  n.innerHTML = 'The conversation could not be redrawn; what you see is the last good version. ' + btn('Retry', {kind: 'line', size: 'sm', act: 'chat-render-retry'});
  box.parentNode.insertBefore(n, box.nextSibling);
}
function renderThreadInner(force) {
  const box = $('#chat-thread');
  if (!box) return;
  const key = JSON.stringify([S.session, S.chat.length, S.chat.at(-1)?.ts, S.proposals.map(p => p.status), (S.sources || []).length, chatQueueOf(S.session).map(q => q.id),
    S.chat.filter(m => m.cites).map(m => [m.ts, m.cites.state, Object.values(m.cites.items || {}).map(i => i.status)]),
    S.chat.filter(m => m.recheck).map(m => chatRecheckItems(m).map(i => [i.topic, i.text]))]);      // C14: a requirement answered on the Idea page takes its button off the note
  if (!force && key === lastChatKey) return;
  lastChatKey = key;
  let undoTs = null;                                         // only the newest diagram edit can be undone
  for (const m of S.chat) if (m.role === 'agent' && ((m.applied || []).includes('idea.diagram.edit') || m.diagram_edit)) undoTs = m.ts;
  chatLead = null;
  chatTail = [...S.chat].reverse().find(m => m.role === 'agent') || null;
  for (const m of S.chat) for (const id of (m.proposals || (m.proposal ? [m.proposal] : []))) {
    const p = (S.proposals || []).find(x => x.id === id);
    if (p && p.status === 'pending') chatLead = id;
  }
  const html = (S.chat.length ? S.chat.map(m => msgHTML(m, undoTs)).join('') : '<p class="hint">Ask about parts, nets or rules. Routine changes are done for you and can be undone; important ones (parts, Altium, ordering) wait for your approval.</p>') + chatQueueHTML();
  chatLead = null;
  chatTail = null;
  // another conversation, or the student's own new message: show the end. An answer that arrives while they read above does not move them.
  if (chatSeen.session !== S.session || (S.chat.length > chatSeen.count && S.chat.at(-1).role === 'user')) chatAtEnd = true;
  if (html !== chatHtml) {
    box.innerHTML = html;
    chatHtml = html;
    chatFollow();
    document.fonts?.ready.then(chatFollow);      // fonts settle after this: still at the end, or the last reply's chips sit below the fold
    chatSplitLong(box);                          // a long answer reads as several short messages (T-E)
    document.fonts?.ready.then(() => chatSplitLong(box));
    setTimeout(() => chatSplitLong(box), 600);       // the layout settles after the first paint
  }
  if (chatSeen.session === S.session && S.chat.length > chatSeen.count) {       // announce only what arrived, never a re-render
    const fresh = S.chat.slice(chatSeen.count).filter(m => m.role === 'agent' && m.text && !m.error && !m.decision);
    if (fresh.length) chatAnnounce(chatPlain(fresh.at(-1).text).slice(0, 600));
  }
  chatSeen = {session: S.session, count: S.chat.length};
}

/* ---------- the composer ---------- */
function chatAutosize() {
  const t = $('#input');
  if (!t) return;
  t.style.height = 'auto';
  const cs = getComputedStyle(t);
  const lh = parseFloat(cs.lineHeight) || 20, pad = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
  const max = lh * 8 + pad;                                   // one line up to eight, then it scrolls
  t.style.height = Math.min(t.scrollHeight, max) + 'px';
  t.style.overflowY = t.scrollHeight > max ? 'auto' : 'hidden';
}
function chatUpdateSend() {
  const b = $('#sendbtn'), t = $('#input');
  if (b) {
    b.disabled = pending ? chatStopping : !(t && t.value.trim());
    const mode = pending ? 'stop' : 'send';
    if (b.dataset.m !== mode) {                                // while the agent works the button is Stop; Enter still queues the text
      b.dataset.m = mode;
      b.classList.toggle('stop', pending);
      b.title = pending ? 'Stop' : 'Send';
      b.setAttribute('aria-label', b.title);
      b.innerHTML = icon(pending ? 'stop' : 'up');
    }
  }
  chatSugs();
}
/* what went wrong with the last message, if anything: {what, message, text, ctx} */
function chatCurrentError() {
  if (pending) return null;
  if (chatError && chatError.session === S.session) return {what: 'send your message', ...chatError};
  const last = S.chat.at(-1);
  if (last && last.role === 'agent' && (last.error || (last.error_kind && !CHAT_PARTIAL.includes(last.error_kind)) || chatIsPartial(last))) {
    const u = chatLastUser();
    if (chatIsPartial(last)) return null;                      // drawn in the thread, with its own Continue and Retry
    return {what: 'get an answer', message: chatPlain(last.text).replace(/^\[[^\]]+\]\s*/, '').slice(0, 160), text: u && u.text, ctx: u && chatCtxOf(u),
      kind: last.error_kind, retry_at: last.retry_at};
  }
  return null;
}
/* the starter questions: only when the box is free, so they never sit beside a question being written */
function chatSugs() {
  const sugs = $('#sugs'), inp = $('#input');
  if (!sugs || !S) return;
  const last = S.chat.at(-1);
  const show = !pending && !chatCurrentError() && !(inp && inp.value.trim()) && !chatChip() && (!last || last.role === 'agent' || last.role === 'ctx');
  const html = show ? chatSuggestionItems().map(s => `<button type="button" class="sug${s.quick ? ' quick' : ''}" data-act="suggest"${s.quick ? ' data-answer="1"' : ''} data-text="${esc(chatChipLabel(s.text))}">${esc(chatChipLabel(s.text))}</button>`).join('') : '';
  if (sugs.dataset.html !== html) { sugs.innerHTML = html; sugs.dataset.html = html; chatFollow(); }
}
/* the local time a usage limit lifts: a clock time today, else the date too */
function chatResetAt(iso) {
  const d = new Date(iso);
  if (!iso || isNaN(d)) return '';
  const t = d.toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit'});
  return d.toDateString() === new Date().toDateString() ? t : whenText(iso, true);
}
/* One friendly card for an engine failure the server named; '' for any other kind, which keeps the plain error line. */
function chatErrorCard(err) {
  const retry = err.text ? btn('Retry', {size: 'sm', act: 'retry'}) : '';
  const card = (html, acts) => banner({tone: 'bad', cls: 'chat-card', html, actions: (acts || '') + retry});       // the one message strip (kit.js banner), like every other failure
  const settings = label => btn(label, {kind: 'link', size: 'sm', act: 'chat-settings', title: 'Settings › Engine'});
  const checks = btn('Run checks', {kind: 'link', size: 'sm', act: 'chat-checks', title: 'Check what is missing and how to fix it'});
  const agy = ((typeof S !== 'undefined' && S) || {}).engine === 'antigravity';
  if (err.kind === 'not_logged_in' && agy) return card('Antigravity is not signed in. Open a terminal, run <span class="m">agy</span> and sign in with Google, then press Retry.', checks);
  if (err.kind === 'not_logged_in') return card('Claude Code is not signed in. Open a terminal, run <span class="m">claude auth login</span>, then press Retry.', checks);
  if (err.kind === 'not_installed') {
    // one cause (the same one the page banner names: the engine command is not found), one next step
    const cmd = (/`?([^`\s]+)`? is not on PATH/.exec(err.message || '') || [])[1] || '';
    if (cmd && !/^claude(\.exe|\.cmd)?$/i.test(cmd)) {
      return card(`The AI engine command <span class="m">${esc(cmd)}</span> was not found on this computer. Correct it in Settings › Engine, then press Retry.`, settings('Open Settings › Engine'));
    }
    return card('Claude Code was not found on this computer. <a href="https://github.com/ilaish5/pcb-advisor#install-about-5-minutes" target="_blank" rel="noopener">Install it</a>, then press Retry.');
  }
  if (err.kind === 'usage_limit') {
    const at = chatResetAt(err.retry_at);
    return card(`Your ${agy ? 'Antigravity' : 'Claude'} plan limit is reached` + (at ? `; it resets at ${esc(at)}` : '') + '.', settings('Switch engine'));
  }
  if (err.kind === 'model_unavailable') return card('Your account cannot use the chosen AI model. Pick another one in Settings › Engine, then press Retry.', settings('Choose a model'));
  return '';
}
function renderComposer() {
  const err = chatCurrentError();
  // the last item of the thread, right above the composer: the turn in flight, the follow-up round, or what went wrong
  const st = $('#chat-status');
  if (st) {
    const steps = chatProg && Array.isArray(chatProg.steps) ? chatProg.steps.map(chatStepName).filter(Boolean) : [];
    const fu = !pending && S && S.followup_running;       // the server's second turn checks the results of the actions (text only)
    const k = pending ? 'work' : fu ? 'followup' : err ? 'err:' + err.what + err.message + (err.kind || '') + (err.retry_at || '') : '';
    if (st.dataset.k !== k) {
      st.dataset.k = k;
      st.innerHTML = pending ? chatWorkHTML()
        : fu ? `<div class="chat-work chat-followup-run"><div class="chat-line"><span class="spin" aria-hidden="true"></span><span>Checking the results…</span>${btn('Stop', {size: 'sm', act: 'chat-followup-stop'})}</div></div>`
        : err ? (chatErrorCard(err) || errorLine(err.what, err.message, err.text ? btn('Retry', {size: 'sm', act: 'retry'}) : '')) : '';
    }
    if (pending) chatStepsSync(st, steps);
    chatFollow();
  }
  chatUpdateSend();
  renderChatChip();
  if (pending) chatTick();
}
/* The turn in flight, drawn once per turn and then patched, so an open list, the focus and the hover survive each poll:
   "Talking to Altium · 17 s" on one line, and under it "Steps (n)", closed until the student opens it. */
function chatWorkHTML() {
  return `<div class="chat-work live"><div class="chat-line"><span class="spin" aria-hidden="true"></span><span id="chat-clock">Working…</span></div><div class="chat-idle" id="chat-idle" role="status" hidden></div>` +
    `<details class="chat-steps"${chatStepsOpen ? ' open' : ''} hidden><summary>Steps (<span class="n">0</span>)</summary><ul></ul></details></div>`;
}
function chatStepsSync(st, steps) {
  const d = st.querySelector('.chat-steps');
  if (!d) return;
  const k = steps.join('\n');
  if (d.dataset.k === k) return;
  d.dataset.k = k;
  d.hidden = !steps.length;
  d.querySelector('.n').textContent = steps.length;
  d.querySelector('ul').innerHTML = steps.map(x => `<li dir="auto" title="${esc(x)}">${esc(x)}</li>`).join('');
}
/* E2E 21/12: while the agent works (Propose parts, write the schematic) the PAGE says what it is doing now, from its tool calls (the same
   words the chat's working line shows), under the page title like the Altium steps' own progress; gone when the turn ends. The chat may be closed. */
let pageAgentWas = false;
function pageAgentSync() {
  // E2E 21/12 (c): the page's own buttons that the agent's work disables (Propose parts) follow it: drawn again when it starts and when it ends
  if (!!pending !== pageAgentWas) {
    pageAgentWas = !!pending;
    if (document.querySelector('#view [data-act="bom-propose-parts"]') && typeof render === 'function') setTimeout(() => render(true), 0);
  }
  let el = document.getElementById('vh-agent');
  const head = document.querySelector('#view .vh .vh-t');
  if (!pending || !head) { if (el) el.remove(); return; }
  if (!el || !head.contains(el)) { if (el) el.remove(); el = document.createElement('span'); el.id = 'vh-agent'; el.className = 'vh-why vh-agent'; el.setAttribute('role', 'status'); head.appendChild(el); }
  const s = Math.floor((Date.now() - chatSince) / 1000), cur = chatProg && chatProg.current ? String(chatProg.current) : '';
  el.textContent = chatStopping ? 'The agent is stopping…' : `The agent is working: ${cur || 'reading the project'} · ${s} s (the steps are in the chat)`;
}
function chatTick() {
  pageAgentSync();
  const el = $('#chat-clock');
  if (!el) return;
  const s = Math.floor((Date.now() - chatSince) / 1000);
  const cur = chatProg && chatProg.current ? String(chatProg.current) : '';
  el.textContent = chatStopping ? 'Stopping…' : (cur || 'Working…') + (s >= 2 ? (cur ? ' · ' : ' ') + s + ' s' : '');
  // nothing new from the engine for the spec's 60 s: say so, from the server's own last-event time (plus the time since we read it)
  const idleEl = $('#chat-idle');
  if (idleEl) {
    const idle = chatProg && chatProg.idle_seconds != null ? Math.round(chatProg.idle_seconds + (Date.now() - (chatProgAt || Date.now())) / 1000) : 0;
    const quiet = !chatStopping && idle >= CHAT_IDLE_SAY;
    idleEl.hidden = !quiet;
    idleEl.textContent = quiet ? `No progress for ${idle} s. Still running${cur ? ': ' + cur : ''}. You can keep waiting or press Stop.` : '';
  }
}
/* one look at the server's progress for the turn in flight; a failed look is ignored, the next second asks again */
async function chatPoll() {
  if (!pending || chatPolling) return;
  chatPolling = true;
  try {
    const p = await api('/api/chat/progress', undefined, {soft: true});
    if (pending && chatResumed && p && !p.error && !p.running) { chatPolling = false; await chatResumeEnd(); return; }       // the reply of a turn started before a reload has arrived
    if (pending && p && !p.error) { chatProg = p; chatProgAt = Date.now(); chatFails = 0; renderComposer(); }
    else if (pending && chatResumed && ++chatFails >= 8) { chatPolling = false; await chatResumeEnd(); return; }       // the server does not answer: never stay busy for good
  } catch (e) { if (pending && chatResumed && ++chatFails >= 8) { chatPolling = false; await chatResumeEnd(); return; } }
  chatPolling = false;
}
/* A page loaded while the server is still working on a reply (the page that sent it was reloaded): show the working line until it arrives. */
let chatResumed = false, chatFails = 0;
async function chatResume() {
  if (pending) return;
  let p = null;
  try { p = await api('/api/chat/progress', undefined, {soft: true}); } catch (e) { return; }
  if (pending || !p || p.error || !p.running) return;
  pending = true;
  chatResumed = true;
  chatSince = Date.now() - (p.seconds || 0) * 1000;
  chatFails = 0;
  chatProg = p;
  chatProgAt = Date.now();
  chatStopping = false;
  chatStepsOpen = false;
  clearInterval(chatTimer); chatTimer = setInterval(chatTick, 1000);
  clearInterval(chatPoller); chatPoller = setInterval(chatPoll, 1000);
  renderChat(true);
}
async function chatResumeEnd() {
  pending = false;
  if (typeof naTurnEnded === 'function') naTurnEnded();       // "busy… queued" was about the turn that just ended
  chatResumed = false;
  chatStopping = false;
  clearInterval(chatTimer); setTimeout(pageAgentSync, 0);
  clearInterval(chatPoller);
  chatProg = null;
  const before = S.chat.length;
  for (let i = 0; i < 6; i++) {       // the answer is written just after the turn ends: read until it is there (about 5 s at most)
    try { await refresh(true); } catch (e) { /* the next refresh reads it */ }
    if (S.chat.length > before) break;
    await new Promise(r => setTimeout(r, 1000));
  }
  render(true);
  await chatFlush(S.session);       // what was typed while it worked goes now
}
async function chatStop() {
  if (!pending || chatStopping) return;
  chatStopping = true;
  chatUpdateSend();
  chatTick();
  try {
    const r = await api('/api/chat/stop', {}, {soft: true});
    if (r && r.error && pending) { chatStopping = false; chatUpdateSend(); chatTick(); }      // 409: the turn was over already (its answer is on the way): never stay on "Stopping…"
  } catch (e) { if (pending) { chatStopping = false; chatUpdateSend(); chatTick(); } }       // the click did not reach the server: Stop is offered again
}

function renderChat(force) {
  if (!S) return;
  const row = currentRow();
  const anc = chatAnchor(row);
  const title = $('#convtitle');
  if (title) title.textContent = (anc ? anc + ' · ' : '') + (row.title || 'New chat');
  const eng = $('#chat-engine');
  if (eng && CONFIG) eng.textContent = chatEngineLabel(CONFIG.engine, (CONFIG.agent && CONFIG.agent.model) || '');
  renderThread(force);
  renderConvs();
  renderComposer();
  chatDraftRestore();
}

/* ---------- sending ---------- */
/* An action that changed Altium or the library leaves the pictures in the open Schematic / Layout view stale:
   drop what they cached so the next render draws them again (the BOM view already reads the new state). */
const CHAT_REDRAW = /^(altium\.(place_pcb|draw_schematic|route_pcb)|library\.build)\b/;
async function chatReloadViews(m) {
  if (!m || m.role !== 'agent' || !(m.applied || []).some(a => CHAT_REDRAW.test(String(a)))) return;
  svgCache = {key: '', text: ''};
  pcbSvgCache = {key: '', text: ''};
  pvSchErr = '';
  pvPcbErr = '';
  try { await loadAltium(true); } catch (e) { /* the pictures are drawn from the old link */ }
}
/* send(text) uses the chip in the composer; send(text, {ctx}) uses that context instead (Retry). */
async function send(text, opts) {
  text = (text || '').trim();
  if (!text || !S) return;      // no project loaded yet: pending must never be set for a turn that cannot run
  if (pending) { chatEnqueue(text, opts); return; }       // never drop the text: it waits in the queue
  const own = !(opts && 'ctx' in opts);   // (opts.chip does not change the context)
  const ctx = own ? chatChip() : opts.ctx;
  const screen = chatScreenOf(opts);
  if (own) chatSetChip(null);
  chatError = null;
  pending = true;
  chatResumed = false;
  chatSince = Date.now();
  chatProg = null;
  chatStopping = false;
  chatStepsOpen = false;                // each turn's steps start closed
  const turnSession = S.session;
  let outcome = 'ok', busy = false;
  clearInterval(chatTimer); setTimeout(pageAgentSync, 0);
  chatTimer = setInterval(chatTick, 1000);
  clearInterval(chatPoller);
  chatPoller = setInterval(chatPoll, 1000);
  const entry = {role: 'user', text, ts: new Date().toISOString()};
  if (ctx && ctx.kind === 'file') entry.source = ctx.id;
  else if (ctx) entry.about = {kind: ctx.kind, id: ctx.id, label: ctx.label};
  else if (screen && screen.window) entry.screen = screen.title;
  if (opts && opts.generated) entry.generated = true;
  S.chat = [...S.chat, entry];
  renderChat(true);
  try {
    const payload = {text, project: PROJECT};
    if (ctx && ctx.kind === 'file') { payload.file = ctx.id; payload.source = ctx.id; }
    else if (ctx) payload.about = entry.about;
    if (screen) payload.screen = screen;
    if (entry.generated) payload.generated = true;
    const ns = S ? nextStepOf() : null;      // U03: the agent hears the step the page shows
    if (ns && ns.to && ns.label) payload.next_step = {to: ns.to, label: ns.label};      // the server puts now[0] in front itself (chat_now_ask)
    if (opts && opts.queued) payload.queued = true;
    if (opts && opts.chip) payload.chip = true;
    if (opts && opts.answer) payload.answer = true;      // a button answered the agent's question: the student's decision, not a question
    const res = await api('/api/chat', payload, {soft: true});      // soft: the error is drawn under the box, not toasted
    if (res && res.busy === 'answering') { busy = true; throw new Error(res.error); }      // the server still answers (a follow-up, another tab): queued below, no error
    if (!res || res.error) throw new Error((res && res.error) || 'no answer');
    setState(res);
    outcome = chatOutcome(S.chat.at(-1));
    chatReloadViews(S.chat.at(-1)).catch(() => {});      // not awaited: a hung Altium read must not block send()
    const mountEl = document.querySelector('.diagram-mount-point');
    if (mountEl && mountEl._diagramEditor && res && res.idea && res.idea.diagram) {
      mountEl._diagramEditor.updateData(res.idea.diagram, res.diagram_touched || []);
    }
  } catch (e) {
    outcome = 'error';
    S.chat = S.chat.filter(m => m !== entry);
    if (busy) {        // the message waits in the queue and goes by itself when the running answer ends (chatResume polls it)
      pending = false; clearInterval(chatTimer); clearInterval(chatPoller); chatProg = null; setTimeout(pageAgentSync, 0);
      chatEnqueue(text, {ctx, screen, generated: !!(opts && opts.generated), answer: !!(opts && opts.answer), chip: !!(opts && opts.chip)});
      await chatResume();
      if (!pending) { await new Promise(r => setTimeout(r, 1000)); if (!pending) await chatFlush(turnSession); }      // it ended in between: send it now (never a tight loop)
      return;
    }
    const msg = /failed to fetch|networkerror/i.test(e.message) ? 'no connection to the server' : e.message;
    chatError = {message: msg, text, ctx, screen, session: S.session};
    const inp = $('#input');
    if (inp && !inp.value.trim()) { inp.value = text; chatAutosize(); if (ctx && !chatChip()) chatSetChip(ctx); }     // the text is not lost
  }
  pending = false;
  if (typeof naTurnEnded === 'function') naTurnEnded();       // done, error or Stop: the "busy… queued" notice ends with the turn, before a queued send
  chatStopping = false;
  clearInterval(chatTimer); setTimeout(pageAgentSync, 0);
  clearInterval(chatPoller);
  chatProg = null;
  render(true);
  if (typeof pageHeaderReveal === 'function') pageHeaderReveal();
  if (outcome !== 'error') await chatFlush(turnSession);      // an error keeps the queue; Retry or the next answer sends it
}
/* the draft in the box is kept per conversation (sessionStorage), so a re-render, a switch of conversation or a reload never drops typed text */
const CHAT_DRAFT_KEY = 'chat-draft:';
function chatDraftSave() {
  const t = $('#input');
  try { const sid = chatDraftOf !== null ? chatDraftOf : (S && S.session); if (t && sid) { if (t.value) sessionStorage.setItem(CHAT_DRAFT_KEY + sid, t.value); else sessionStorage.removeItem(CHAT_DRAFT_KEY + sid); } } catch (e) { /* storage off: the box itself still keeps the text */ }
}
let chatDraftOf = null;       // the conversation the text in the box belongs to
function chatDraftRestore() {
  const t = $('#input');
  if (!t || !S) return;
  if (chatDraftOf !== null && chatDraftOf !== S.session) {      // another conversation: the box's text is saved under the old one, then the new one's draft replaces it
    try { if (t.value) sessionStorage.setItem(CHAT_DRAFT_KEY + chatDraftOf, t.value); else sessionStorage.removeItem(CHAT_DRAFT_KEY + chatDraftOf); } catch (e) { /* ignore */ }
    t.value = '';
  }
  chatDraftOf = S.session;
  if (t.value) return;                                    // same conversation: never overwrite what is in the box
  let d = '';
  try { d = sessionStorage.getItem(CHAT_DRAFT_KEY + S.session) || ''; } catch (e) { /* ignore */ }
  if (d) t.value = d;
  chatAutosize();
}
function chatSubmit() {
  const inp = $('#input');
  const t = inp.value.trim();
  if (!t) return;
  if (!S) return;      // the project has not loaded yet: the text stays in the box, and no turn is started that could never end
  inp.value = '';
  chatAutosize();
  chatDraftSave();
  if (pending) { chatEnqueue(t); chatUpdateSend(); return; }      // typed while the agent works: it waits in the queue
  send(t);
}
async function openPart(anchor) {
  const r = await api('/api/thread/open', {anchor});
  SESSION = r.session; convsOpen = false;
  await refresh(true); setView('chat');
}
async function switchSession(id) { SESSION = id; convsOpen = false; await refresh(true); setView('chat'); }

/* ---------- events ---------- */
$('#form').addEventListener('submit', e => { e.preventDefault(); if (pending) chatStop(); else chatSubmit(); });      // the button is Stop while the agent works
$('#chat-status').addEventListener('toggle', e => { if (e.target.matches('.chat-steps')) { chatStepsOpen = e.target.open; chatFollow(); } }, true);
// a browser without overflow:clip could still scroll the pane itself (focus, scrollIntoView): put it back at once
const chatPane = document.querySelector('.chat');
if (chatPane) chatPane.addEventListener('scroll', () => { chatPane.scrollTop = 0; chatPane.scrollLeft = 0; });
$('#msgs').addEventListener('scroll', e => {
  const sc = e.currentTarget;
  const sugsH = ($('#sugs') && $('#sugs').offsetHeight) || 0;
  chatAtEnd = sc.scrollHeight - sc.scrollTop - sc.clientHeight < Math.max(48, sugsH + 24);
  const j = $('#chat-jump');
  if (j && j.hidden !== chatAtEnd) j.hidden = chatAtEnd;
}, {passive: true});
// anything that changes the height of the thread or of the box (a reply, an open list, a font, the chat resized): follow the end if the student is there
if (window.ResizeObserver) { const ro = new ResizeObserver(() => chatFollow()); ['#msgs', '#chat-thread', '#chat-status', '#sugs'].forEach(q => { const el = $(q); if (el) ro.observe(el); }); }
$('#input').addEventListener('input', () => { chatAutosize(); chatUpdateSend(); chatDraftSave(); });
$('#input').addEventListener('keydown', e => {
  // Enter sends, Shift+Enter is a new line, and Enter that confirms an IME composition (Hebrew, Chinese, ...) is left alone
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); chatSubmit(); }
});
document.addEventListener('click', e => {
  if (convsOpen && !e.target.closest('#convs, [data-act="convs"]')) chatCloseConvs();
});
document.addEventListener('keydown', e => {
  if (!convsOpen) return;
  if (e.key === 'Escape') { e.preventDefault(); chatCloseConvs(true); return; }
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
  const rows = [...document.querySelectorAll('#convs .conv')];
  const i = rows.indexOf(document.activeElement);
  if (!rows.length || (i < 0 && !document.activeElement.closest('[data-act="convs"]'))) return;
  e.preventDefault();
  const next = e.key === 'ArrowDown' ? rows[i + 1] || rows[0] : (i > 0 ? rows[i - 1] : rows[rows.length - 1]);
  next.focus({preventScroll: true});
});

/* ---------- action handlers (dispatched by the delegates in core.js) ---------- */
onAct('clear-chip', async (el, d, e) => {
  chatSetChip(null);
  const inp = $('#input');
  if (inp) inp.focus({preventScroll: true});
});
onAct('convs', async (el, d, e) => {
  convsOpen = !convsOpen;
  renderConvs();
  if (convsOpen) { const cur = document.querySelector('#convs .conv[aria-current="true"]') || document.querySelector('#convs .conv'); if (cur) cur.focus({preventScroll: true}); }
});
onAct('new', async (el, d, e) => {
  const r = await api('/api/sessions/new', {});
  SESSION = r.created; convsOpen = false;
  await refresh(true);
  const inp = $('#input');
  if (inp) inp.focus({preventScroll: true});
});
onAct('rename', async (el, d, e) => {
  const row = currentRow();
  const t = (window.prompt('Name this conversation', row.title || '') || '').trim();
  if (!t || t === row.title) return;
  const r = await api('/api/sessions/rename', {title: t});
  if (r && r.sessions) S.sessions = r.sessions;
  await refresh(true);
});
// A starter question only asks (the server answers or proposes, it runs nothing). The answer buttons of a question the agent asked (Yes / No) and Retry are
// the student's own instruction: they act (data-answer).
onAct('tool-restore', async el => {       // one click: the files the agent changed in the tool itself, back from the installed version
  if (el.disabled) return;
  const r = await api('/api/system/restore-files', {}, {soft: true});
  if (!r) { toast("Couldn't restore the system files.", null, {bad: true}); return; }
  toast(r.message || r.error || 'Done.', null, r.error ? {bad: true} : {});
});
onAct('suggest', async (el, d, e) => { send(d.text, d.answer ? {answer: true} : {chip: true}); });
onAct('retry', async (el, d, e) => {
  let err = chatCurrentError();
  if (!err || !err.text) {                                  // a partial record or a denial: the last student message again
    const u = chatLastUser();
    err = u ? {text: u.text, ctx: chatCtxOf(u)} : null;
  }
  if (!err || !err.text) return;
  const inp = $('#input');
  if (inp && inp.value.trim() === err.text) { inp.value = ''; chatAutosize(); }
  chatError = null;
  await send(err.text, {ctx: err.ctx || null, ...(err.screen ? {screen: err.screen} : {})});
});
onAct('chat-jump', async () => chatJump());
onAct('chat-followup-stop', async () => { try { await api('/api/chat/stop', {}, {soft: true}); } catch (e) { /* it ends on its own */ } });
onAct('chat-continue', async (el, d, e) => { await send(d.text, {ctx: null}); });
// Allow the one command the engine refused (the server builds the rule from its own record), then ask again
onAct('chat-allow', async (el, d, e) => {
  const u = chatLastUser();
  if (!u || pending) return;
  el.disabled = true;
  let r = null;
  try { r = await api('/api/chat/allow', {turn_ts: d.ts, index: Number(d.idx)}, {soft: true}); } catch (err) { r = {error: 'no connection to the server'}; }
  if (!r || r.error) { el.disabled = false; toast("Couldn't allow it: " + ((r && r.error) || 'no answer'), null, {bad: true}); return; }
  await send(u.text, {ctx: chatCtxOf(u)});
});
onAct('chat-render-retry', () => { renderThread(true); });
/* C14: the re-check note's buttons (chatRecheckHTML) */
onAct('chat-recheck-ok', async (el, d) => {
  let st;
  try { st = await api('/api/idea/item/confirm', {topic: d.topic, seen: d.seen}); } catch (e) {
    // a changed or already checked requirement: the server said why (409); the note is drawn again from the idea as it is now
    try { st = await api('/api/state'); } catch (e2) { return; }
  }
  setState(st);
  render(true);
});
onAct('chat-recheck-open', () => go('workspace', 'idea'));
onAct('queue-remove', async (el, d, e) => { chatQueue = chatQueue.filter(q => String(q.id) !== d.qid); renderThread(true); });
// Settings › Engine: the page, then the row that picks the engine
onAct('chat-settings', async (el, d, e) => {
  go('settings');
  setTimeout(() => { const row = $('#set-provider'); if (row) row.scrollIntoView({block: 'center'}); }, 200);
});
onAct('chat-checks', async () => { go('settings'); setTimeout(() => { if (typeof pgDoctorRun === 'function') pgDoctorRun(); }, 200); });
onAct('chat-confirm-idea', () => { if (typeof go === 'function') go('idea'); });
onAct('review-diagram', async (el, d, e) => { go('workspace', 'idea'); });
// Undo one applied change: the server appends a compensating entry; if later changes depend on it, it says so (409)
onAct('undo-change', async (el, d, e) => {
  const r = await api('/api/undo', {id: d.pid}); setState(r); render(true);
  // the delete threw out the pending changes for that line: an undo brings the line back, not those
  toast(r.superseded && r.superseded.length ? `Undone. ${r.superseded.length} pending change${r.superseded.length === 1 ? '' : 's'} for that line ${r.superseded.length === 1 ? 'was' : 'were'} dropped when it was deleted and ${r.superseded.length === 1 ? 'is' : 'are'} not back` : 'Undone');
});

/* ---------- what the student reads (T-E): no internal names, no wide tables, no message over 10 lines ----------
   Display only: the stored record is untouched. A name the tool uses inside (bom.propose, chat.ask, a script file) is said in words; a pipe
   table becomes a list (one row per bullet) so it never runs wider than the column; a long answer is shown as several messages of at most
   CHAT_MAX_LINES lines, each of which can be read on its own (the actions and the engine line stay under the last one). */
const CHAT_MAX_LINES = 10;
const CHAT_SCRUB = [
  [/\bbom\.propose\b/g, 'BOM proposal'], [/\bstudent_said\b/g, 'your words'], [/\bchat\.ask\b/g, 'question'],
  [/\bp20\d{12,}\b/g, 'this proposal'], [/\bchecks\//g, 'the checks '], [/\b[\w-]+\.py\b/g, 'the tool'],
];
/* E2E 21/12 (c): a finding in student text is named by its words; "(F-001)" after the words is dropped, a bare "F-001" becomes the words (or "a finding"). The id stays on the Findings page's chip. */
function chatFindingWords(id) {
  const w = typeof lgName === 'function' ? lgName(id) : id;
  return w && w !== id ? w : 'a finding';
}
function chatScrub(text) {
  let t = String(text || '');
  for (const [rx, to] of CHAT_SCRUB) t = t.replace(rx, to);
  t = t.replace(/[ \t]*\(\s*F-\d+(?:\s*(?:,|;|\/|and)\s*F-\d+)*\s*\)/g, '').replace(/\bF-\d{3,}\b/g, id => typeof chatFindingWords === 'function' ? chatFindingWords(id) : 'a finding');       // standalone block: no helper without a typeof guard
  // E2E 21/12 (c): notes the student cannot act on are not said ("the denied command was not run again": the denied row under the message has its own words), and a note line is said once
  t = t.replace(/\n*\((?:Not run|\u05dc\u05d0 \u05d4\u05d5\u05e8\u05e5): (?:the denied command was not run again|\u05d4\u05e4\u05e7\u05d5\u05d3\u05d4 \u05e9\u05e0\u05d3\u05d7\u05ea\u05d4)[^)\n]*\)/g, '');
  const seenNote = new Set();
  t = t.split('\n').filter(ln => { const k = ln.trim(); if (k.length < 25 || !/^(?:\(|Note:|\u05d4\u05e2\u05e8\u05d4:)/.test(k)) return true; if (seenNote.has(k)) return false; seenNote.add(k); return true; }).join('\n');
  const out = [];
  for (const ln of t.split('\n')) {
    if (/^\s*\|.*\|\s*$/.test(ln)) {                       // a table row: its cells, one bullet per row; the |---| line goes
      if (/^\s*\|[\s:|-]+\|\s*$/.test(ln)) continue;
      // the | inside a {{src:file|label}} marker belongs to the marker, not to the table: it is hidden while the cells are cut
      const safe = ln.trim().replace(/\{\{[^}]*\}\}/g, m => m.replace(/\|/g, '\u0001'));
      out.push('- ' + safe.replace(/^\||\|$/g, '').split('|').map(c => c.trim().replace(/\u0001/g, '|')).filter(Boolean).join(' · '));
    } else out.push(ln);
  }
  return out.join('\n');
}
function chatLinesOf(el) {
  const cs = getComputedStyle(el);
  const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.4 || 20;
  return el.getBoundingClientRect().height / lh;
}
function chatSplitLong(box) {
  if (!box || !box.querySelectorAll) return;
  for (let guard = 0; guard < 200; guard++) {
    const over = [...box.querySelectorAll('.msg.agent > .txt')].find(t => chatLinesOf(t) > CHAT_MAX_LINES - 0.5 && (t.children.length > 1 || chatSplittable(t)));
    if (!over) return;
    const msg = over.parentElement;
    const rest = [];
    if (over.children.length > 1) {
      while (chatLinesOf(over) > CHAT_MAX_LINES - 0.5 && over.children.length > 1) rest.unshift(over.lastElementChild), over.lastElementChild.remove();
    } else {
      let only = over.firstElementChild || over;
      if ((only.tagName === 'UL' || only.tagName === 'OL') && only.children.length === 1) {       // one item: read it as a paragraph, so it can be cut between sentences
        const para = document.createElement('p');
        para.setAttribute('dir', 'auto');
        para.innerHTML = only.firstElementChild.innerHTML;
        over.replaceChild(para, only);
        only = para;
      }
      if (only.tagName === 'UL' || only.tagName === 'OL') {
        const tail = document.createElement(only.tagName);
        while (chatLinesOf(over) > CHAT_MAX_LINES - 0.5 && only.children.length > 1) tail.prepend(only.lastElementChild);
        if (only.tagName === 'OL') tail.start = (only.start || 1) + only.children.length;       // the numbering goes on, it does not restart at 1
        rest.push(tail);
      } else if (only.querySelector && only.querySelector('br')) {       // lines of one paragraph (a single newline in the text)
        const parts = only.innerHTML.split(/<br\s*\/?>/);
        const keep = parts.slice();
        const moved = [];
        while (keep.length > 1) { moved.unshift(keep.pop()); only.innerHTML = keep.join('<br>'); if (chatLinesOf(over) <= CHAT_MAX_LINES - 0.5) break; }
        const tail = document.createElement('p');
        tail.innerHTML = moved.join('<br>');
        rest.push(tail);
      } else {
        const tail = document.createElement('p');
        const moved = [];
        const cuttable = () => only.childNodes.length > 1 || (only.childNodes.length === 1 && only.lastChild.nodeType === 3 && /[.!?]\s+\S/.test(only.lastChild.textContent.trim()));       // one long text node is cut between its sentences
        while (chatLinesOf(over) > CHAT_MAX_LINES - 0.5 && cuttable()) {       // from the end: whole nodes (a source chip stays whole), a long text one sentence at a time
          const last = only.lastChild;
          if (last.nodeType === 3) {
            const ss = last.textContent.trim().split(/(?<=[.!?])\s+/);
            if (ss.length > 1) { moved.unshift(document.createTextNode(ss.pop())); last.textContent = ss.join(' ') + ' '; continue; }
          }
          moved.unshift(last);
          only.removeChild(last);
        }
        if (!moved.length) return;
        moved.forEach((n, i) => {
          if (n.nodeType === 3 && moved[i + 1] && moved[i + 1].nodeType === 3 && !/\s$/.test(n.textContent)) n.textContent += ' ';       // the space between moved sentences stays
          tail.appendChild(n);
        });
        rest.push(tail);
      }
    }
    if (!rest.length) return;
    const next = document.createElement('div');
    next.className = 'msg agent chat-part';
    const txt = document.createElement('div');
    txt.className = 'txt';
    txt.setAttribute('dir', 'auto');
    rest.forEach(r => txt.appendChild(r));
    next.appendChild(txt);
    while (over.nextElementSibling) next.appendChild(over.nextElementSibling);       // the chips and the engine line belong under the last part
    msg.after(next);
  }
}
function chatSplittable(t) {
  const only = t.firstElementChild || t;       // a long plain-text paragraph has no child element
  if (only === t && !(t.childNodes && t.childNodes.length)) return false;
  if (only.tagName === 'UL' || only.tagName === 'OL') return only.children.length > 1 || /[.!?]\s+\S/.test(only.textContent || '');
  return /[.!?]\s+\S/.test(only.textContent || '') || !!(only.querySelector && only.querySelector('br'));
}
