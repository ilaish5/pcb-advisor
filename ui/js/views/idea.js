/* PCB Advisor UI - Idea view: the agreed requirements (a flat list), the block diagram (ui/diagram.js) and the agent's
   diagram proposals. Shell hooks: ideaHTML(container), updateIdeaContent(container), mountDiagramEditor(container). */

const ideaEditors = new Set();   // live DiagramEditors; one per Idea sheet on screen, destroyed when their canvas leaves the page
let ideaPreviewPid = '';         // id of the diagram proposal shown on the canvas ('' = none)
let ideaForce = false;           // set around my own redraws: the list is redrawn even while a form is open
let ideaExpandedFor = {};          // W2: projects whose requirement list shows in full (one click on "Show all N"), for this session
const ideaExpanded = () => !!ideaExpandedFor[PROJECT];
let ideaSplit = null;            // cap on the requirements list, percent of the sheet body (0 = the default); null = not read yet
let ideaSplitDrag = null;
const IDEA_SPLIT_KEY = 'pcb_advisor_idea_split';
const IDEA_SPLIT_MIN = 12, IDEA_SPLIT_MAX = 70, IDEA_SPLIT_STEP = 3;

/* ---------- small helpers ---------- */
const ideaDiagram = () => (S && S.idea && S.idea.diagram) || {shapes: [], connectors: [], frames: []};
const ideaItems = () => (S && S.idea && S.idea.agreed) || [];
const ideaGoal = () => ((S && S.idea && S.idea.goal) || '').trim();
const descProposed = () => !!ideaGoal() && S.idea.goal_status === 'proposed';
function pendingDiagramProposal() {
  return ((S && S.proposals) || []).find(p => p.kind === 'idea_diagram' && p.status === 'pending') || null;
}
function proposalDiagram(p) {
  return p && p.changes && p.changes.diagram && typeof p.changes.diagram === 'object' ? p.changes.diagram : null;
}
function ideaDate(iso) {
  const d = iso ? new Date(iso) : null;
  if (!d || isNaN(d)) return '';
  return whenText(iso);
}
function loadIdeaSplit() {
  try {
    const v = parseFloat(localStorage.getItem(IDEA_SPLIT_KEY));
    return v >= IDEA_SPLIT_MIN && v <= IDEA_SPLIT_MAX ? v : 0;
  } catch (e) {
    return 0;   // storage blocked: the default split
  }
}
function saveIdeaSplit(pct) {
  try {
    if (pct) localStorage.setItem(IDEA_SPLIT_KEY, String(Math.round(pct * 10) / 10));
    else localStorage.removeItem(IDEA_SPLIT_KEY);
  } catch (e) {
    /* storage blocked: the split lasts for this page only */
  }
}
function ideaSplitPct() {
  if (ideaSplit === null) ideaSplit = loadIdeaSplit();
  return ideaSplit;
}
// A call that changes the project: the new state replaces S. api() has already toasted an error answer; only a dead server is left to say.
async function ideaPost(url, body) {
  try {
    const res = await api(url, body);
    setState(res);
    return res;
  } catch (e) {
    if (e instanceof TypeError) toast("Couldn't reach the server");
    return null;
  }
}
function ideaRedraw() {
  ideaForce = true;
  try { render(true); } finally { ideaForce = false; }
}

/* ---------- the diagram editor: one per canvas, destroyed with it ---------- */
function releaseIdeaEditors(container) {
  for (const ed of [...ideaEditors]) {
    if (!ed.mountEl.isConnected || (container && container.contains(ed.mountEl))) {
      ed.destroy();
      ideaEditors.delete(ed);
    }
  }
}
// The proposal on the canvas, if there is one and it is still pending; otherwise the live diagram.
function syncIdeaCanvas() {
  const p = pendingDiagramProposal();
  const prev = p && ideaPreviewPid === p.id ? proposalDiagram(p) : null;
  if (!prev) ideaPreviewPid = '';
  for (const ed of ideaEditors) ed.setPreview(prev);
}
// Revert: every editor shows the diagram the server now has (the saved one) and drops its unsaved drags and pending save.
function ideaResetCanvas() {
  const d = ideaDiagram();
  for (const ed of ideaEditors) if (typeof ed.resetData === 'function') ed.resetData(d);
}
function mountDiagramEditor(container) {
  const mountEl = (container || document).querySelector('.diagram-mount-point');
  if (!mountEl) return;
  if (container) markIdeaCapped(container);          // W2: the first render knows already whether the list is cut (the Show all button)
  releaseIdeaEditors(null);
  if (mountEl._diagramEditor) return;
  if (typeof DiagramEditor === 'undefined') {
    const sc = document.createElement('script');
    sc.src = '/ui/diagram.js';
    sc.onload = () => mountDiagramEditor(container);
    document.head.appendChild(sc);
    return;
  }
  const mountProject = PROJECT;
  const ed = DiagramEditor.mount(mountEl, {
    project: PROJECT,
    session: SESSION,
    data: ideaDiagram(),
    onSave: async (diagData) => {
      // a save flushed as the project is switched must not land in the project that is now open
      if (PROJECT !== mountProject) return;
      if (S && S.idea) S.idea.diagram = diagData;
      await api('/api/idea/diagram', {diagram: diagData});
    },
    onServerUndo: async () => {
      const res = await api('/api/idea/diagram/undo', {});
      if (res && res.diagram) {
        setState(res);
        return res.diagram;
      }
    },
    // an editor that cleans up after itself (its canvas left the page) must not stay in the set
    onDestroy: e => { ideaEditors.delete(e); },
    // the editor left the preview by itself (the diagram changed under it): the bar must stop saying "previewing"
    onPreview: on => {
      if (on) return;
      ideaPreviewPid = '';
      const canvas = mountEl.closest('.idea-canvas');
      if (canvas) refreshIdeaBar(canvas);
    }
  });
  mountEl._diagramEditor = ed;
  ideaEditors.add(ed);
  syncIdeaCanvas();
}

/* ---------- pieces of the sheet ---------- */
// Everything the agent proposed that Accept all acts on (R5: ONE count for the header, the bulk button, the draft bar and the next line; see ideaBulkCounts).
function ideaOpenCount() { const r = typeof nowRecord === 'function' && S && Array.isArray(S.now) ? nowRecord('idea:waiting') : null; return r ? (r.n || 0) : 0; }       // the server's count (stages.idea_open_count): same rule as Accept all
const ideaUnverifiedCount = () => ideaItems().filter(i => i.status === 'unverified').length;     // a part changed under them: each needs its own "Still true"
// R5: what the two bulk buttons act on, counted from the same rules the server applies (store.accept_all_proposed).
// Accept all: requirements with status "proposed", a proposed description, every board constraint not yet confirmed.
// Dismiss all: requirements with status "proposed" and a proposed description. Not "unverified" items (each needs its own check), not constraints.
function ideaBulkCounts() {
  const proposedItems = ideaItems().filter(i => i.status === 'proposed').length + (descProposed() ? 1 : 0);
  const cons = typeof constraintItems === 'function' ? constraintItems().filter(c => c.status !== 'confirmed').length : 0;
  return {accept: proposedItems + cons, dismiss: proposedItems};
}
/* H11: a confirmed idea with a draft that changes it (or a saved change since) is out of date: the header says so and offers ONE next step,
   Confirm again (it saves the draft too). "Next: BOM" comes back once the idea is confirmed again. */
const ideaDraftOpen = () => { const D = (S && S.idea_draft) || {}; return !!(D.active && (D.changes || 0) > 0); };
function ideaHeaderHTML() {
  const I = (S && S.idea) || {}, items = ideaItems();
  const proposed = ideaOpenCount();
  const unverifiedN = ideaUnverifiedCount();     // C48: a part changed under it: not "proposed"
  const when = ideaDate(I.confirmed_at);
  const D0 = (S && S.idea_draft) || {}, draftOpen = !!(D0.active && (D0.changes || 0) > 0);      // H11: a pending change to a confirmed idea
  const meta = metaLine([
    {n: items.length, label: items.length === 1 ? 'requirement' : 'requirements'},
    {n: proposed, label: 'proposed', tone: 'warn', title: 'The agent proposed these. Accept all, or one by one.'},
    {n: unverifiedN, label: 'unverified', tone: 'warn', title: 'A part changed. Check each against the new part, then click Still true.'},
    I.confirmed ? (I.changed_since_confirm ? 'changed since confirm' : 'confirmed') + (when ? ' ' + when : '') + (!I.changed_since_confirm && draftOpen ? ', changes pending' : '') : ''
  ]);
  let primary = '', next = '';
  if (I.confirmed && (I.changed_since_confirm || draftOpen)) {
    primary = btn('Confirm again', {kind: proposed || unverifiedN ? 'line' : 'pri', act: 'confirmidea', title: I.changed_since_confirm ? 'An agreed requirement changed after you confirmed the idea: confirm it again' : 'The idea changed after you confirmed it: confirm it again (this saves the draft too)'});
  } else if (I.confirmed) {
    next = btn('Next: BOM', {kind: 'pri', act: 'idea-next'});       // only while the project has no Now: viewHeader puts the header's Now here, as on every other page
  } else {
    const D = (S && S.idea_draft) || {};
    const why = !items.length ? 'Add a requirement first' : (D.active ? 'Saves the draft and marks the idea as agreed' : 'Mark the idea as agreed');
    primary = btn('Confirm idea', {kind: proposed || unverifiedN ? 'line' : 'pri', act: 'confirmidea', disabled: !items.length, title: why});
  }
  return viewHeader({title: 'Idea', meta, primary, next});
}

// The draft bar: what the agent and you changed since the last save, with Save and Revert; a quiet "Previous version"
// when nothing is pending but an earlier saved version exists.
// W2: the diagram's own texts that name a value the project no longer has (the server's idea_stale marks, field "diagram ..."): listed under the draft bar.
function diagStaleHTML() {
  const ms = (((S && S.idea_stale) || {}).marks || []).filter(m => String(m.field).indexOf('diagram') === 0);
  const stale = ms.length
    ? `<p class="desc-stale" data-stale="diagram">${tag('Diagram out of date', 'warn')} ` + ms.map(m => esc(`${m.field}: ${m.said} (${m.kind}) — now: ${m.now}`)).join('; ') + '</p>'
    : '';
  return stale;
}
// W3: requirement pairs that cannot both hold, each line naming both items. Only informs: Confirm stays available.
function ideaConflictsHTML() {
  const cs = (((S && S.idea_conflicts) || {}).items || []);
  if (!cs.length) return '';
  return `<div class="desc-stale idea-conflicts" role="status" data-conflicts="${cs.length}">` +
    cs.map(c => `<p class="idea-conflict">${tag('Conflict', 'warn')} ${esc(c.message)}</p>`).join('') + '</div>';
}

/* The agent's open questions (its chat.ask, up to 3), answered in place: pick an answer per question, then one "Send answers" click puts them in the chat
   as one message. A question can also be answered by writing in the chat. Shown while the agent's newest chat message is the unanswered one. */
let ideaPicks = {};      // {message ts: {question index: chosen answer}}
const ideaAsksDismissed = new Set();      // message ts of questions the student closed with Dismiss
/* H13: a question stays until it is answered or dismissed, also when the student asks something else first and the agent answers that.
   The newest agent message that asked something is the one; a later message of the student's own that is not itself a question
   (it does not end in "?") counts as the answer, as does one that repeats the question or equals a choice. */
function ideaOpenAsks() {
  const chat = (S && S.chat) || [];
  let k = chat.length - 1;
  while (k >= 0 && !(chat[k].role === 'agent' && Array.isArray(chat[k].asks) && chat[k].asks.length)) k--;
  if (k < 0 || ideaAsksDismissed.has(String(chat[k].ts))) return null;
  const qs = chat[k].asks;
  const answered = chat.slice(k + 1).some(m => {
    if (m.role !== 'user' || m.generated) return false;
    const t = String(m.text || '').trim(), low = t.toLowerCase();
    return !!t && (!/[?\u061f]\s*$/.test(t) || qs.some(q => low.includes(String(q.question).toLowerCase()) || (q.options || []).some(a => String(a).toLowerCase() === low)));
  });
  return answered ? null : {ts: String(chat[k].ts), qs};
}
function ideaQuestionsHTML() {
  const o = ideaOpenAsks();
  if (!o) return '';
  const picks = ideaPicks[o.ts] || {};
  // a question that came with no answer choices gets a box to write the answer in; a written answer counts like a picked one
  const rows = o.qs.map((q, i) => `<div class="idea-q"><span class="idea-q-text" dir="auto">${esc(q.question)}</span>
    <span class="acts">${(q.options || []).length ? q.options.map(a => btn(a, {size: 'sm', kind: 'line', cls: picks[i] === a ? 'is-picked' : '', act: 'idea-q-pick', ts: o.ts, q: String(i), a, 'aria-pressed': picks[i] === a ? 'true' : 'false'})).join('')
      : `<input type="text" class="idea-q-in" dir="auto" data-ts="${esc(o.ts)}" data-q="${i}" value="${esc(picks[i] || '')}" placeholder="Your answer" aria-label="${esc('Your answer to: ' + q.question)}">`}</span></div>`).join('');
  const n = Object.keys(picks).length;
  return `<div class="idea-questions" role="group" aria-label="Open questions"><p class="idea-q-head">${o.qs.length} ${o.qs.length === 1 ? 'question' : 'questions'} from the agent. ${o.qs.some(q => !(q.options || []).length) ? 'Pick or write an answer, or write in the chat.' : 'Pick an answer, or write in the chat.'}</p>${rows}
    <div class="acts">${btn(n ? `Send ${n === 1 ? 'answer' : n + ' answers'}` : 'Send answers', {size: 'sm', kind: 'pri', act: 'idea-q-send', ts: o.ts, disabled: !n, title: 'Answer a question first'})}${btn('Dismiss', {size: 'sm', act: 'idea-q-dismiss', ts: o.ts, title: 'Close these questions without answering'})}</div></div>`;
}
function ideaQuestionTyped(el) {       // typing counts at once, without a redraw that would take the caret away
  const p = ideaPicks[el.dataset.ts] || (ideaPicks[el.dataset.ts] = {});
  const v = el.value.trim();
  if (v) p[el.dataset.q] = v; else delete p[el.dataset.q];
  const n = Object.keys(p).length, b = document.querySelector('.idea-questions [data-act="idea-q-send"]');
  if (b) { b.textContent = n ? `Send ${n === 1 ? 'answer' : n + ' answers'}` : 'Send answers'; kitSetDisabled(b, !n, 'Answer a question first'); }
}
/* The Idea page's notices are chips of the shared notice area (kit.js noticeArea), not strips: the saved version, what is out of date (the diagram's
   texts and the description, ONE chip with a fix for each), requirement pairs that conflict, and the values the agent only assumed. The Next line, the
   agent's questions and the draft bar stay as they are: they are what to do next, not a notice. */
function descStaleHTML() {       // the description's words that name a part the BOM no longer has, each with its one-click fix
  const stale = (((S.idea_stale || {}).marks) || []).filter(m => m.field === 'goal' && m.fix !== 'size');
  return stale.length
    ? `<p class="desc-stale" data-stale="1">${tag('Out of date', 'warn')} ` + stale.map(m => esc(`${m.said} (${m.kind}) — now: ${m.now}`)).join('; ') +
      stale.filter(m => m.replaced_by).map(m => ' ' + btn(`Use ${m.replaced_by}`, {size: 'sm', kind: 'line', act: 'stale-fix', said: m.said, to: m.replaced_by,
        title: `Replace ${m.said} with ${m.replaced_by} in the description (the BOM's own record says ${m.replaced_by} replaced it)`})).join('') + '</p>'
    : '';
}
/* The student's own size words that still say the board's OLD size with no "board" word next to them ("I want about 50x50 mm"): the server lists
   them at the size change (idea.size_text_left), as marks with the same one click. Shown only while the text still says it and the board is
   not that size again; never rewritten without the click. */
function sizeLeftMarks() {
  const I = (S && S.idea) || {}, b = I.board || {};
  const w = +b.width_mm, h = +b.height_mm;
  if (!(w > 0 && h > 0)) return [];
  const now = [w, h].sort((x, y) => x - y), items = I.agreed || [];
  const textOf = f => f === 'goal' ? String(I.goal || '') : String((items.find((it, i) => 'requirement ' + (it.topic || i + 1) === f) || {}).text || '');
  return (I.size_text_left || []).filter(e => e && e.said && textOf(e.field).includes(e.said) &&
    !(Array.isArray(e.was) && e.was.length === 2 && +e.was[0] === now[0] && +e.was[1] === now[1]))
    .map(e => ({field: e.field, said: e.said, now: `${w} x ${h} mm`, fix: 'size', kind: 'board size'}));
}
function sizeStaleMarks() {
  const ms = (((S && S.idea_stale) || {}).marks || []).filter(m => m.fix === 'size');
  return ms.concat(sizeLeftMarks().filter(e => !ms.some(m => m.field === e.field && m.said === e.said)));
}
function sizeStaleHTML() {       // the size words of the description or a requirement that the board's size no longer matches: ONE click puts the board's size in
  const ms = sizeStaleMarks();
  if (!ms.length) return '';
  const name = f => f === 'goal' ? 'The description' : 'Requirement "' + f.replace(/^requirement /, '') + '"';
  return '<p class="desc-stale" data-stale="size">' + tag('Out of date', 'warn') + ' ' + ms.map(m => esc(`${name(m.field)} says ${m.said}, but the board is now ${m.now}.`)).join(' ') + ' ' +
    btn('Update the text', {size: 'sm', kind: 'line', act: 'stale-size', title: 'Replaces only the size words in these texts with the board size'}) + '</p>';
}
function ideaNotices() {
  const D = (S && S.idea_draft) || {}, v = D.versions || [];
  const saved = !(D.active && (D.changes || 0) > 0) && v.length >= 2
    ? {k: 'idea:saved', type: 'info', label: `Saved · version ${v[0].n}`, title: 'The idea is saved; the previous version can come back as a draft',
      panel: `<p>Saved · version ${esc(String(v[0].n))}. The previous saved version can be brought back as a draft.</p><div class="acts">${btn('Previous version', {size: 'sm', act: 'idea-restore', n: v[1].n, title: 'Bring the previous saved version back as a draft'})}</div>`} : null;
  const diag = diagStaleHTML(), goal = descStaleHTML() + sizeStaleHTML();
  const nStale = ((((S && S.idea_stale) || {}).marks) || []).filter(m => String(m.field).indexOf('diagram') === 0 || m.field === 'goal' || m.fix === 'size').length +
    sizeStaleMarks().length - (((S && S.idea_stale) || {}).marks || []).filter(m => m.fix === 'size').length;      // the marks the panel shows (+ the listed own words)
  const stale = diag || goal ? {k: 'idea:stale', type: 'problem', tone: 'warn', label: nStale === 1 ? '1 text is out of date' : `${nStale} texts are out of date`, title: 'Words in the idea or the diagram name a part the BOM no longer has', panel: goal + diag} : null;
  const cs = (((S && S.idea_conflicts) || {}).items || []);
  const conflicts = cs.length ? {k: 'idea:conflicts', type: 'problem', tone: 'warn', label: cs.length === 1 ? '1 conflict between requirements' : `${cs.length} conflicts between requirements`, title: 'Requirements that cannot both hold (Confirm stays available)', panel: ideaConflictsHTML()} : null;
  const nAssumed = ideaItems().filter(i => i.status === 'confirmed' && reqAssumed(i)).length;
  const assumed = nAssumed ? {k: 'idea:assumed', type: 'info', label: nAssumed === 1 ? "1 value is the agent's guess" : `${nAssumed} values are the agent's guesses`, title: ASSUMED_TIP,
    panel: `<p>${esc(nAssumed === 1 ? "One requirement was accepted in bulk but is still the agent's guess" : nAssumed + " requirements were accepted in bulk but are still the agent's guesses")}. They do not stop you: you can confirm the idea and go on. ${esc(ASSUMED_TIP)} (Confirm on its row, or Mark all guesses as checked before the idea is confirmed).</p>`} : null;
  return noticeArea('idea', [nowChip('idea:changed', 'idea'), nowChip('idea:waiting', 'idea'), saved, stale, conflicts, assumed]);
}
const ideaTopHTML = () => ideaNotices() + ideaQuestionsHTML();       // F3: the draft bar is not here: it lives in the fixed dock below, so notices and questions coming and going never move it       // the notice area is first, under the header, like on every other page

function ideaBulkHTML() {
  const {accept, dismiss} = ideaBulkCounts();
  const guesses = ideaItems().filter(i => i.status === 'confirmed' && reqAssumed(i)).length;      // U08: Accept all leaves guesses behind: one click confirms them all
  return accept > 0 || dismiss > 0 || (guesses > 0 && !(S.idea && S.idea.confirmed))       // E2E 21/12: never beside 'Idea: Confirmed' (it reads as a second confirm)
    ? `<div class="req-bulk">${guesses > 0 && !(S.idea && S.idea.confirmed) ? btn(`Mark all guesses as checked (${guesses})`, {size: 'sm', kind: accept > 0 ? 'line' : 'pri', icon: 'check', act: 'confirm-guesses', title: 'The agent guessed these values and Accept all kept them as guesses. Confirm every one as yours.'}) : ''}${accept > 0 ? btn(`Accept all and save`, {size: 'sm', kind: 'pri', icon: 'check', act: 'accept-save', title: 'One click: agree to every proposal, and save the idea. The guesses stay marked as guesses.'}) + btn(`Accept all (${accept})`, {size: 'sm', kind: 'line', icon: 'check', act: 'accept-all', title: 'Agree to every proposed requirement, the proposed description and the proposed board constraints, including what the agent marked as an assumption. Items to re-check ("unverified") are not included: use Still true on each.'}) : ''}${dismiss > 0 ? btn(`Dismiss all (${dismiss})`, {size: 'sm', act: 'dismiss-all', title: 'Remove every proposed requirement and the proposed description. Board constraints and items to re-check ("unverified") stay.'}) : ''}</div>`
    : '';
}
function draftBarHTML() {
  const D = (S && S.idea_draft) || {};
  if (D.active && (D.changes || 0) > 0) {        // a draft that differs from nothing is no draft: no bar (it appeared as "Draft · 0/1 change" while the agent worked)
    const open = ideaOpenCount();      // plain words: the proposals still to answer, never the internal count of every changed object
    const said = (D.first ? 'Not saved yet' : 'Draft, not saved') + (open ? ` · ${open} ${open === 1 ? 'proposal' : 'proposals'} to accept` : ' · Save keeps it');
    return `<div class="idea-draft is-active" role="status">${dot('warn')}<span class="idea-draft-msg">${said}</span>
      <span class="acts">${btn('Save', {size: 'sm', kind: 'line', act: 'draft-save', title: 'Make the draft the idea'})}${btn('Revert', {size: 'sm', act: 'draft-revert', title: 'Throw the draft away and go back to the last saved version'})}</span></div>`;
  }
  return '';
}

// What the draft changed since the last Save: a quiet tag, so the student sees what Save would keep.
// An agent proposal the student accepted reads "Accepted" (not "New"); one the student wrote reads "Added".
function draftMark(kind, accepted) {
  return kind ? tag(accepted ? 'Accepted' : kind === 'new' ? 'Added' : 'Changed', 'sig', 'Not saved yet: Save keeps it, Revert drops it') + ' ' : '';
}
// An agent's assumption (the assumed field or "(assumed)" at the end of its text) stays marked, accepted or not, until the student edits
// it or confirms that one item; Accept all alone does not make it theirs. The server drops the field and the mark on edit or confirm.
function reqAssumed(i) { return i.assumed === true || /[(\[]\s*assumed\s*[)\]]\s*\.?\s*$/i.test(String(i.text || '')); }
function reqTextShown(i) { return i.status === 'confirmed' && !reqAssumed(i) ? String(i.text || '').replace(/\s*[(\[]\s*assumed\s*[)\]]\s*\.?\s*$/i, '') : i.text; }
const ASSUMED_TIP = 'The agent guessed this; you have not set it. Confirm it or edit it to make it yours';
function reqRowHTML(i, idx) {
  const proposed = i.status !== 'confirmed';
  const unverified = i.status === 'unverified';       // R3 / W4: a part changed and this item's cite does not name the new part
  const mark = ((S.idea_draft || {}).marks || {}).items || {};
  const by = i.by === 'student' ? 'Written by you' : 'Suggested by the agent';
  const assumed = !proposed && reqAssumed(i);       // accepted in bulk, still the agent's guess
  const acts = proposed
    ? btn(unverified ? 'Still true' : 'Accept', {size: 'sm', icon: 'check', act: 'confirm-req', title: unverified ? 'You checked it against the new part: keep it' : 'Agree to this requirement'}) +
      btn('Dismiss', {size: 'sm', act: 'delete-req', title: 'Remove this proposal'})
    : (assumed ? btn('Confirm', {size: 'sm', icon: 'check', act: 'confirm-req', title: 'This value is a guess by the agent: confirm it as yours'}) : '') +
      btn('', {size: 'sm', icon: 'edit', act: 'edit-req', title: 'Edit requirement'}) +
      btn('', {size: 'sm', icon: 'trash', act: 'delete-req', title: 'Delete requirement'});
  return `<li class="req-row${proposed ? ' is-proposed' : ''}${assumed ? ' is-assumed' : ''}" tabindex="${idx === 0 ? 0 : -1}" data-index="${idx}" data-topic="${esc(i.topic)}" title="${esc(by)}">
      <span class="req-drag-handle" title="Drag to reorder" aria-label="Drag to reorder">${icon('grip')}</span>
      <div class="req-main">
        <div class="req-view"><p class="req-line" dir="auto">${unverified ? tag('Unverified', 'warn', i.unverified_reason || 'A part changed: check this against the new part') + ' ' : proposed ? tag('Proposed', 'warn') + ' ' : assumed ? tag('Accepted · assumed', '', ASSUMED_TIP) + ' ' : draftMark(mark[i.topic], !!i.agent_origin)}<b class="req-topic">${esc(i.topic)}</b> <span class="req-text" dir="auto">${esc(reqTextShown(i))}</span></p>${unverified && i.unverified_reason ? `<p class="why" dir="auto">${esc(i.unverified_reason)}</p>` : ''}</div>
        <div class="req-edit-form" hidden>
          <input type="text" class="in req-edit-topic" value="${esc(i.topic)}" maxlength="60" placeholder="Topic" aria-label="Topic">
          <textarea class="in req-edit-text" maxlength="1000" rows="3" placeholder="Requirement" aria-label="Requirement" title="Enter saves, Shift+Enter adds a line, Esc cancels" dir="auto">${esc(i.text)}</textarea>
          <div class="acts">${btn('Save', {size: 'sm', kind: 'line', act: 'save-req'})}${btn('Cancel', {size: 'sm', act: 'cancel-req'})}</div>
        </div>
      </div>
      <div class="req-acts">${acts}</div>
    </li>`;
}

function descHTML() {
  const I = (S && S.idea) || {};
  const goal = (I.goal || '').trim();
  const proposed = descProposed();
  const by = I.goal_by === 'agent' ? 'Suggested by the agent' : 'Written by you';
  const titleAttr = goal ? ` title="${esc(by)}"` : '';
  const acts = proposed
    ? btn('Accept', {size: 'sm', icon: 'check', act: 'confirm-desc', title: 'Agree to this description'}) +
      btn('Dismiss', {size: 'sm', act: 'dismiss-desc', title: 'Remove this proposal'})
    : (goal ? btn('', {size: 'sm', icon: 'edit', act: 'edit-desc', title: 'Edit description'}) : '');
  const content = goal
    ? `<p class="desc-text" dir="auto">${proposed ? tag('Proposed', 'warn') + ' ' : draftMark(((S.idea_draft || {}).marks || {}).goal, I.goal_by === 'agent')}<span dir="auto">${esc(goal)}</span></p>`
    : `<button type="button" class="desc-empty" data-act="describe-in-chat" title="The agent writes the description here from what you tell it">Describe the board in the chat</button>`;
  // no description yet: the chat is the one place to describe the board (no second box to type it in); an existing description is edited in place
  const form = !goal ? '' : `<div class="desc-edit-form" hidden>
          <textarea class="in desc-edit-text" maxlength="3000" rows="3" placeholder="Describe the board in a few sentences" aria-label="Board description" title="Ctrl+Enter saves, Esc cancels" dir="auto">${esc(goal)}</textarea>
          <div class="acts">${btn('Save', {size: 'sm', kind: 'line', act: 'save-desc'})}${btn('Cancel', {size: 'sm', act: 'cancel-desc'})}</div>
        </div>`;
  return `<div class="desc-block${proposed ? ' is-proposed' : ''}"${titleAttr}>
      <div class="desc-main">
        <div class="desc-view">${content}</div>
        ${form}
      </div>
      <div class="desc-acts">${acts}</div>
    </div>`;
}

// The copper layer count the project holds (board.layers in project.json): 2 or 4; anything else reads as 2, the tool's default.
function boardLayers() {
  const n = Number(((S && S.board) || {}).layers);
  return n === 4 ? 4 : 2;
}

// The board size, typed directly: it does not wait for "Confirm idea". Placement reads it from the saved idea.
function boardSizeHTML() {
  const b = ((S && S.idea) || {}).board || {};
  const has = b.width_mm && b.height_mm;
  return `<div class="board-size" aria-label="Board size">
      <span class="board-size-label">Board size</span>
      <input type="number" class="in board-w" min="10" max="500" step="any" inputmode="decimal" placeholder="e.g. 30" aria-label="Board width" title="e.g. 30 x 20 mm" value="${has ? esc(String(b.width_mm)) : ''}">
      <span aria-hidden="true">x</span>
      <input type="number" class="in board-h" min="10" max="500" step="any" inputmode="decimal" placeholder="e.g. 20" aria-label="Board height" title="e.g. 30 x 20 mm" value="${has ? esc(String(b.height_mm)) : ''}">
      <span class="board-size-unit">mm</span>
      ${has && b.source === 'text' ? '<span class="muted board-size-src" title="Read from the board size the idea states; Set with other numbers to choose your own">from the idea text</span>' : ''}
      ${has && b.source === 'agent_goal' ? '<span class="muted board-size-src" title="Only the description the agent wrote states this size; Set with the same or other numbers to make it yours">from the agent\'s description</span>' : ''}
      ${has && b.source === 'assumed' ? tag('Assumed', 'warn', 'The agent guessed this size; you have not set it. Press Set to make it yours') : ''}
      ${btn('Set', {size: 'sm', kind: 'line', act: 'set-board-size', title: 'Use this board size (10 to 500 mm per side); no need to confirm the idea first'})}
      <span class="board-size-label board-layers-label">Copper layers</span>
      <select class="in board-layers" aria-label="Copper layers" title="2: top and bottom. 4: signal, ground plane, power plane, signal (JLC 4-layer stack-up). Other counts are not built by this tool.">
        ${[2, 4].map(n => `<option value="${n}"${n === boardLayers() ? ' selected' : ''}>${n}</option>`).join('')}
      </select>
    </div>`;
}

// W2: the list box shows a few rows; this button lets it take its full height (the page then scrolls) and back. Visible only while the list is cut or open.
const ideaExpandBtn = n => btn(ideaExpanded() ? 'Show less' : `Show all ${n}`, {size: 'sm', cls: 'idea-expand', act: 'idea-expand', 'aria-expanded': ideaExpanded() ? 'true' : 'false',
  title: ideaExpanded() ? 'Back to the short list' : 'Show every requirement; the page scrolls'});
function requirementsHTML() {
  const items = ideaItems(), cap = ideaSplitPct();
  const desc = descHTML();
  const body = items.length
    ? `<ul class="req-list" aria-label="Requirements">${items.map(reqRowHTML).join('')}</ul>`
    : `<p class="req-empty">Nothing agreed yet. Describe your idea in the chat, or add a requirement yourself.</p>`;
  const split = items.length
    ? `<div class="idea-split" role="separator" aria-orientation="horizontal" aria-label="Resize the requirements list" tabindex="0" aria-valuemin="${IDEA_SPLIT_MIN}" aria-valuemax="${IDEA_SPLIT_MAX}" aria-valuenow="${cap || 30}" title="Drag to resize, double-click to reset"></div>`
    : '';
  return `<section class="idea-reqs${ideaExpanded() ? ' is-expanded' : ''}"${cap ? ` style="max-height:${cap}%"` : ''} aria-label="Agreed requirements">
      <div class="req-scroll">${desc}${boardSizeHTML()}${body}${typeof constraintsHTML === 'function' ? constraintsHTML() : ''}</div>
      <div class="req-add-row">
        <button type="button" class="btn sm" data-act="show-add-req">+ Add requirement</button>
        ${items.length ? ideaExpandBtn(items.length) : ''}
        <div class="req-add-form" hidden>
          <input type="text" class="in req-add-topic" maxlength="60" placeholder="Topic" aria-label="Topic">
          <textarea class="in req-add-text" maxlength="1000" rows="2" placeholder="Requirement" aria-label="Requirement" title="Enter adds it, Shift+Enter adds a line, Esc cancels" dir="auto"></textarea>
          <div class="acts">${btn('Add', {size: 'sm', kind: 'line', act: 'create-req'})}${btn('Cancel', {size: 'sm', act: 'cancel-add-req'})}</div>
        </div>
      </div>
      ${split}
    </section>`;
}

// The agent's pending diagram proposal, as a slim bar on top of the canvas.
function proposalBarHTML() {
  const p = pendingDiagramProposal();
  if (!p) return '';
  const hasDiagram = !!proposalDiagram(p);
  const previewing = hasDiagram && ideaPreviewPid === p.id;
  const decide = (label, what, kind) => btn(label, {size: 'sm', kind, pid: p.id, decide: what});
  const acts = previewing
    ? decide('Apply', 'approved', 'line') + btn('Back', {size: 'sm', act: 'idea-review-back'})
    : (hasDiagram ? btn('Review', {size: 'sm', kind: 'line', act: 'idea-review', pid: p.id}) : decide('Apply', 'approved', 'line')) + decide('Dismiss', 'rejected');
  return `<div class="idea-prop" role="status" data-key="${esc(p.id)}:${previewing ? 'p' : 'n'}"${p.reason ? ` title="${esc(p.reason)}"` : ''}>
      ${dot('warn')}<span class="idea-prop-msg">${previewing ? "Previewing the agent's changes" : 'The agent suggests changes to the diagram'}</span>
      <span class="acts">${acts}</span>
    </div>`;
}
function refreshIdeaBar(canvas) {
  const bar = canvas.querySelector('.idea-prop');
  const html = proposalBarHTML();
  if (!html) { if (bar) bar.remove(); return; }
  const key = (html.match(/data-key="([^"]*)"/) || [])[1];
  if (bar && bar.getAttribute('data-key') === key) return;
  if (bar) bar.outerHTML = html;
  else canvas.insertAdjacentHTML('afterbegin', html);
}
// A list that scrolls shows its handle; one that fits has nothing to resize.
function markIdeaCapped(container) {
  const reqs = container.querySelector('.idea-reqs'), scroll = reqs && reqs.querySelector('.req-scroll');
  if (reqs && scroll) reqs.classList.toggle('is-capped', scroll.scrollHeight > scroll.clientHeight + 1);
}

/* ---------- the shell hooks ---------- */
function ideaHTML(container) {
  if (container) releaseIdeaEditors(container);   // the canvas below replaces the old one
  const head = ideaHeaderHTML(), reqs = requirementsHTML(), draft = ideaTopHTML(), dock = ideaBulkHTML() + draftBarHTML();
  if (container) container._ideaSig = {head, reqs, draft, dock};
  // the placeholder svg is what a test (and a slow script load) sees until DiagramEditor.mount() builds the editor in its place
  return `<div class="idea-view${ideaExpanded() ? ' is-expanded' : ''}">
    ${head}
    <div class="idea-draftwrap">${draft}</div>
    <div class="idea-body">
      ${reqs}
      <div class="idea-canvas">
        ${proposalBarHTML()}
        <div class="diagram-mount-point">
          <svg class="diag-svg" id="diag-svg" viewBox="0 0 860 520" width="100%" height="100%" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Interactive block diagram"></svg>
        </div>
      </div>
    </div>
    <div class="idea-dock" data-dock="idea">${dock}</div>
  </div>`;
}

// The poll and every action redraw only what changed; the canvas (and its pan, zoom and selection) stays.
function updateIdeaContent(container) {
  if (!container.querySelector('.idea-view')) return;
  const sig = container._ideaSig || (container._ideaSig = {});
  const head = ideaHeaderHTML();
  if (head !== sig.head) {
    sig.head = head;
    const vh = container.querySelector('.idea-view > .vh');
    if (vh) vh.outerHTML = head;
  }
  const draft = ideaTopHTML();
  if (draft !== sig.draft) {
    sig.draft = draft;
    const wrap = container.querySelector('.idea-draftwrap');
    if (wrap) wrap.innerHTML = draft;
  }
  const dock = ideaBulkHTML() + draftBarHTML();
  if (dock !== sig.dock) {
    sig.dock = dock;
    const dk = container.querySelector('.idea-dock');
    if (dk) dk.innerHTML = dock;
  }
  const reqs = requirementsHTML();
  const open = container.querySelector('.req-edit-form:not([hidden]), .req-add-form:not([hidden]), .desc-edit-form:not([hidden])');   // never eat what is being typed
  if (reqs !== sig.reqs && (!open || ideaForce)) {
    sig.reqs = reqs;
    const old = container.querySelector('.idea-reqs');
    if (old) {
      const top = (old.querySelector('.req-scroll') || {}).scrollTop || 0;
      old.outerHTML = reqs;
      const fresh = container.querySelector('.req-scroll');
      if (fresh) fresh.scrollTop = top;
    }
  }
  const iv = container.querySelector('.idea-view');
  if (iv && iv.classList) iv.classList.toggle('is-expanded', ideaExpanded());
  markIdeaCapped(container);
  const canvas = container.querySelector('.idea-canvas');
  if (canvas) refreshIdeaBar(canvas);
  const mountEl = container.querySelector('.diagram-mount-point');
  if (mountEl && mountEl._diagramEditor) {
    mountEl._diagramEditor.updateData(ideaDiagram());
    syncIdeaCanvas();
  }
}

/* ---------- requirements: edit, add, delete, move ---------- */
const reqRowOf = el => (el && el.closest ? el.closest('.req-row') : null);
const reqIndex = row => parseInt(row.dataset.index, 10);
function focusReq(idx) {
  const row = document.querySelector(`.req-row[data-index="${idx}"]`);
  if (row) row.focus();
}
function openReqEdit(row, field) {
  const view = row.querySelector('.req-view'), form = row.querySelector('.req-edit-form');
  if (!view || !form) return;
  view.hidden = true;
  form.hidden = false;
  row.classList.add('is-editing');
  const target = form.querySelector(field === 'topic' ? '.req-edit-topic' : '.req-edit-text');
  if (!target) return;
  target.focus();
  const n = target.value.length;
  target.setSelectionRange(field === 'topic' ? 0 : n, n);
}
function closeReqEdit(row) {
  const view = row.querySelector('.req-view'), form = row.querySelector('.req-edit-form');
  if (view) view.hidden = false;
  if (form) form.hidden = true;
  row.classList.remove('is-editing');
  row.focus();
}
async function saveReq(row) {
  const topic = (row.querySelector('.req-edit-topic')?.value || '').trim();
  const text = (row.querySelector('.req-edit-text')?.value || '').trim();
  if (!topic || !text) { toast('A requirement needs a topic and some text'); return; }
  const idx = reqIndex(row);
  if (await ideaPost('/api/idea/item/update', {index: idx, old_topic: row.dataset.topic, topic, text})) {
    ideaRedraw();
    focusReq(idx);
  }
}
async function deleteReq(row) {
  const idx = reqIndex(row), topic = row.dataset.topic, proposed = row.classList.contains('is-proposed');
  const res = await ideaPost('/api/idea/item/delete', {index: idx, topic});
  if (!res) return;
  const gone = res.deleted;
  ideaRedraw();
  focusReq(Math.min(idx, ideaItems().length - 1));
  toast((proposed ? 'Dismissed "' : 'Deleted "') + topic + '"', gone && {
    label: 'Undo',
    onClick: async () => {
      const back = await ideaPost('/api/idea/item', {topic: gone.topic, text: gone.text});
      if (!back) return;
      const last = ideaItems().length - 1;
      if (last !== idx) await ideaPost('/api/idea/item/move', {from: last, to: idx});   // back where it was
      ideaRedraw();
    }
  });
}
async function moveReq(row, delta) {
  const idx = reqIndex(row), to = idx + delta;
  if (to < 0 || to >= ideaItems().length) return;
  if (await ideaPost('/api/idea/item/move', {from: idx, to})) {
    ideaRedraw();
    focusReq(to);
  }
}
async function createReq(addRow) {
  const topic = (addRow.querySelector('.req-add-topic')?.value || '').trim();
  const text = (addRow.querySelector('.req-add-text')?.value || '').trim();
  if (!topic || !text) { toast('A requirement needs a topic and some text'); return; }
  if (await ideaPost('/api/idea/item', {topic, text})) ideaRedraw();
}
function closeAddReq(addRow) {
  const form = addRow.querySelector('.req-add-form'), btn0 = addRow.querySelector('[data-act="show-add-req"]');
  if (form) form.hidden = true;
  if (btn0) { btn0.hidden = false; btn0.focus(); }
}

/* ---------- description: edit, save ---------- */
const descBlockOf = el => (el && el.closest ? el.closest('.desc-block') : null);
function openDescEdit(block) {
  const view = block.querySelector('.desc-view'), form = block.querySelector('.desc-edit-form');
  if (!view || !form) return;
  view.hidden = true;
  form.hidden = false;
  block.classList.add('is-editing');
  const ta = form.querySelector('.desc-edit-text');
  if (!ta) return;
  ta.focus();
  const n = ta.value.length;
  ta.setSelectionRange(n, n);
}
function closeDescEdit(block) {
  const view = block.querySelector('.desc-view'), form = block.querySelector('.desc-edit-form');
  if (view) view.hidden = false;
  if (form) form.hidden = true;
  block.classList.remove('is-editing');
  const btn0 = block.querySelector('[data-act="edit-desc"], .desc-text');
  if (btn0) btn0.focus();
}
async function saveDesc(block) {
  const text = (block.querySelector('.desc-edit-text')?.value || '').trim();
  if (await ideaPost('/api/idea/goal', {text})) ideaRedraw();
}

// Keyboard: Enter saves (Shift+Enter is a new line), Esc cancels; on a row Enter edits, Delete removes, Alt+arrows move.
document.addEventListener('keydown', e => {
  const t = e.target;
  if (!t || !t.matches || e.isComposing) return;
  if (t.matches('.desc-edit-text')) {
    const block = descBlockOf(t);
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      if (block) saveDesc(block);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      if (block) closeDescEdit(block);
    }
  } else if (t.matches('.req-edit-text, .req-edit-topic')) {
    const row = reqRowOf(t);
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (row) saveReq(row); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); if (row) closeReqEdit(row); }
  } else if (t.matches('.req-add-topic, .req-add-text')) {
    const addRow = t.closest('.req-add-row');
    if (e.key === 'Enter' && !e.shiftKey && t.matches('.req-add-text')) { e.preventDefault(); if (addRow) createReq(addRow); }
    else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); if (addRow) closeAddReq(addRow); }
  } else if (t.matches('.req-row')) {
    if (e.altKey && (e.key === 'ArrowUp' || e.key === 'ArrowDown')) {
      e.preventDefault();
      e.stopPropagation();
      moveReq(t, e.key === 'ArrowUp' ? -1 : 1);
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault();
      const next = e.key === 'ArrowUp' ? t.previousElementSibling : t.nextElementSibling;
      if (next) next.focus();
    } else if (e.key === 'Enter' || e.key === 'F2') {
      e.preventDefault();
      openReqEdit(t, 'text');
    } else if (e.key === 'Delete' || e.key === 'Backspace') {
      e.preventDefault();
      e.stopPropagation();   // the diagram editor listens on window and must not delete a block as well
      deleteReq(t);
    }
  } else if (t.matches('.idea-split')) {
    splitKey(e, t);
  }
});
document.addEventListener('focusin', e => {
  const row = e.target.matches && e.target.matches('.req-row') ? e.target : null;
  if (!row) return;
  const list = row.parentElement;
  list.querySelectorAll('.req-row[tabindex="0"]').forEach(r => { if (r !== row) r.tabIndex = -1; });   // one tab stop for the whole list
  row.tabIndex = 0;
});

// Reorder by dragging the grip (only the grip starts a drag, so the text stays selectable).
document.addEventListener('pointerdown', e => {
  const grip = e.target.closest ? e.target.closest('.req-drag-handle') : null;
  const row = grip && reqRowOf(grip);
  if (row) row.draggable = true;
});
document.addEventListener('dragstart', e => {
  const row = e.target.closest ? e.target.closest('.req-row') : null;
  if (row && e.dataTransfer) {
    e.dataTransfer.setData('text/plain', row.dataset.index);
    e.dataTransfer.effectAllowed = 'move';
  }
});
document.addEventListener('dragover', e => {
  const row = e.target.closest ? e.target.closest('.req-row') : null;
  if (row && e.dataTransfer) {
    e.preventDefault();
    e.dataTransfer.dropEffect = 'move';
    row.classList.add('drag-over');
  }
});
document.addEventListener('dragleave', e => {
  const row = e.target.closest ? e.target.closest('.req-row') : null;
  if (row) row.classList.remove('drag-over');
});
document.addEventListener('dragend', () => {
  document.querySelectorAll('.req-row[draggable="true"]').forEach(r => { r.draggable = false; r.classList.remove('drag-over'); });
});
document.addEventListener('drop', async e => {
  const row = e.target.closest ? e.target.closest('.req-row') : null;
  if (!row || !e.dataTransfer) return;
  e.preventDefault();
  row.classList.remove('drag-over');
  const fromIdx = parseInt(e.dataTransfer.getData('text/plain'), 10);
  const toIdx = reqIndex(row);
  if (!isNaN(fromIdx) && !isNaN(toIdx) && fromIdx !== toIdx) {
    if (await ideaPost('/api/idea/item/move', {from: fromIdx, to: toIdx})) {
      ideaRedraw();
      focusReq(toIdx);
    }
  }
});

/* ---------- the split between the list and the canvas ---------- */
function applyIdeaSplit(reqs, pct) {
  reqs.style.maxHeight = pct ? pct + '%' : '';
  const sp = reqs.querySelector('.idea-split');
  if (sp) sp.setAttribute('aria-valuenow', String(Math.round(pct || 30)));
}
function ideaSplitNow(reqs) {   // the height the list has now, as a percent of the sheet body
  const body = reqs.parentElement;
  return body && body.clientHeight ? reqs.offsetHeight / body.clientHeight * 100 : 30;
}
function splitKey(e, sp) {
  const reqs = sp.closest('.idea-reqs');
  if (!reqs) return;
  let pct = null;
  if (e.key === 'ArrowUp') pct = ideaSplitNow(reqs) - IDEA_SPLIT_STEP;
  else if (e.key === 'ArrowDown') pct = ideaSplitNow(reqs) + IDEA_SPLIT_STEP;
  else if (e.key === 'Home') pct = IDEA_SPLIT_MIN;
  else if (e.key === 'End') pct = IDEA_SPLIT_MAX;
  else if (e.key === 'Enter') pct = 0;
  else return;
  e.preventDefault();
  ideaSplit = pct ? Math.min(IDEA_SPLIT_MAX, Math.max(IDEA_SPLIT_MIN, pct)) : 0;
  saveIdeaSplit(ideaSplit);
  applyIdeaSplit(reqs, ideaSplit);
}
document.addEventListener('pointerdown', e => {
  const sp = e.target.closest ? e.target.closest('.idea-split') : null;
  const reqs = sp && sp.closest('.idea-reqs');
  if (!reqs || e.button !== 0) return;
  e.preventDefault();
  const scroll = reqs.querySelector('.req-scroll'), add = reqs.querySelector('.req-add-row');
  ideaSplitDrag = {sp, reqs, y: e.clientY, h: reqs.offsetHeight, bodyH: reqs.parentElement.clientHeight,
    natural: scroll.scrollHeight + (add ? add.offsetHeight : 0)};   // a list never grows past its content
  sp.classList.add('is-drag');
  try { sp.setPointerCapture(e.pointerId); } catch (err) { /* the window listeners below still follow the pointer */ }
});
document.addEventListener('pointermove', e => {
  const d = ideaSplitDrag;
  if (!d) return;
  const h = Math.min(Math.max(d.h + e.clientY - d.y, d.bodyH * IDEA_SPLIT_MIN / 100), Math.min(d.natural, d.bodyH * IDEA_SPLIT_MAX / 100));
  ideaSplit = Math.round(h / d.bodyH * 1000) / 10;
  applyIdeaSplit(d.reqs, ideaSplit);
});
document.addEventListener('pointerup', () => {
  const d = ideaSplitDrag;
  if (!d) return;
  ideaSplitDrag = null;
  d.sp.classList.remove('is-drag');
  saveIdeaSplit(ideaSplit);
  const c = d.reqs.closest('#view, #view-side');
  if (c) markIdeaCapped(c);
});
document.addEventListener('dblclick', e => {
  const sp = e.target.closest ? e.target.closest('.idea-split') : null;
  const reqs = sp && sp.closest('.idea-reqs');
  if (!reqs) return;
  ideaSplit = 0;
  saveIdeaSplit(0);
  applyIdeaSplit(reqs, 0);
  const c = reqs.closest('#view, #view-side');
  if (c) markIdeaCapped(c);
});
window.addEventListener('resize', () => {
  document.querySelectorAll('#view, #view-side').forEach(c => { if (c.querySelector('.idea-reqs')) markIdeaCapped(c); });
});

/* ---------- action handlers (dispatched by the delegates in core.js) ---------- */
/* The size the text states fills the Board size fields while the text is typed, not only after its Save (E19). Only fields that are
   empty or still hold a size read from the text; a size the student typed in the fields is never replaced, and a field being typed in is left alone. */
let boardReadTimer = null, boardReadSeq = 0;
function boardFieldsFollowText(text) {
  clearTimeout(boardReadTimer);
  boardReadTimer = setTimeout(async () => {
    const seq = ++boardReadSeq;
    let r = null;
    try { r = await api('/api/idea/board/read', {text}, {soft: true}); } catch (e) { return; }
    if (seq !== boardReadSeq || !r || !r.width_mm || !r.height_mm) return;
    const cur = ((S && S.idea) || {}).board || {};
    if (cur.width_mm && cur.height_mm && cur.source !== 'text') return;       // the student's own size
    document.querySelectorAll('.board-size').forEach(row => {
      const wi = row.querySelector('.board-w'), hi = row.querySelector('.board-h');
      if (!wi || !hi || row.contains(document.activeElement)) return;
      wi.value = String(r.width_mm);
      hi.value = String(r.height_mm);
    });
  }, 350);
}
document.addEventListener('input', e => {
  const t = e.target;
  if (t && t.matches && t.matches('.idea-q-in')) ideaQuestionTyped(t);
  if (t && t.matches && t.matches('.desc-edit-text, .req-edit-text, .req-add-text, .req-edit textarea')) boardFieldsFollowText(t.value);
});
onAct('set-board-size', async (el) => {
  const row = el.closest('.board-size');
  const wi = row.querySelector('.board-w'), hi = row.querySelector('.board-h');
  const w = wi.value.trim(), h = hi.value.trim();
  const showSaved = () => {       // the fields show the saved size again (empty when none is saved), never the refused value
    const sb = ((S && S.idea) || {}).board || {}, ok = sb.width_mm && sb.height_mm;
    wi.value = ok ? String(sb.width_mm) : '';
    hi.value = ok ? String(sb.height_mm) : '';
  };
  if (wi.validity.badInput || hi.validity.badInput) { toast('The board size must be numbers in mm'); showSaved(); return; }   // letters read as empty: not "clear the size"
  if (!w !== !h) { toast('Give both the width and the height in mm'); showSaved(); return; }
  const cur = ((S && S.idea) || {}).board || {};
  if (!w && !h && !(cur.width_mm || cur.height_mm)) return;       // nothing typed and nothing saved: nothing to clear, so nothing to announce
  // the same numbers again: nothing changes, and a size read from the idea text stays one (it follows the text)
  if (w && cur.width_mm && cur.height_mm && Number(w) === Number(cur.width_mm) && Number(h) === Number(cur.height_mm) && cur.source !== 'assumed' && cur.source !== 'agent_goal') {
    toast('Board size unchanged'); return;
  }
  try {
    setState(await api('/api/idea/board', {width: w, height: h, unit: 'mm'}));
    ideaRedraw();
    toast(w ? 'Board size set' : 'Board size cleared');
  } catch (e) {
    // rejected: the fields show the saved size again, never the refused value
    if (e instanceof TypeError) { toast("Couldn't reach the server"); return; }       // nothing was refused: what was typed stays
    showSaved();      // api() already showed the server's reason
  }
});
onChange(t => t.classList && t.classList.contains('board-layers'), async e => {
  const sel = e.target;
  try {
    setState(await api('/api/idea/layers', {layers: Number(sel.value)}));
    ideaRedraw();
    toast(`Board set to ${sel.value} copper layers`);
  } catch (err) {
    if (err instanceof TypeError) { toast("Couldn't reach the server"); return; }
    sel.value = String(boardLayers());       // refused: the select shows the saved count again (api() showed the reason)
  }
});
onAct('confirmidea', async () => {
  if (await ideaPost('/api/idea/confirm', {})) {
    ideaRedraw();
    const n = (((S && S.idea_conflicts) || {}).items || []).length;      // W3: confirmed, and the conflicts stay on the page
    if (n) toast(`Idea confirmed. ${n} possible ${n === 1 ? 'conflict' : 'conflicts'} between requirements are listed above the diagram`);
  }
});
onAct('idea-q-pick', (el, d) => {
  const p = ideaPicks[d.ts] || (ideaPicks[d.ts] = {});
  if (p[d.q] === d.a) delete p[d.q]; else p[d.q] = d.a;
  ideaRedraw();
});
onAct('idea-q-dismiss', (el, d) => { ideaAsksDismissed.add(String(d.ts)); delete ideaPicks[d.ts]; ideaRedraw(); });
onAct('idea-q-send', async (el, d) => {
  const o = ideaOpenAsks();
  const p = ideaPicks[d.ts] || {};
  if (!o || o.ts !== d.ts || !Object.keys(p).length) return;
  const text = o.qs.map((q, i) => p[i] ? `${q.question} ${p[i]}` : '').filter(Boolean).join('\n');
  delete ideaPicks[d.ts];
  await send(text, {answer: true});
});
onAct('draft-save', async () => {
  if (await ideaPost('/api/idea/draft/save', {})) { ideaRedraw(); toast('Saved'); }
});
onAct('draft-revert', async () => {
  const res = await ideaPost('/api/idea/draft/revert', {});
  if (!res) return;
  ideaRedraw();
  ideaResetCanvas();          // the editor still holds the dragged positions: it takes the saved diagram, and saves nothing
  toast('Back to your last saved version');
});
onAct('idea-restore', async (el, d) => {
  if (await ideaPost('/api/idea/version/restore', {n: parseInt(d.n, 10)})) {
    ideaRedraw();
    toast('Previous version is in the draft. Save it, or Revert.');
  }
});
onAct('accept-save', async () => {       // F3/C4: three decisions, one click
  if (!(await ideaPost('/api/idea/items/accept-all', {include_assumed: true}))) return;
  if (await ideaPost('/api/idea/draft/save', {})) toast('Accepted and saved');
  else toast('Accepted, but not saved yet: press Save');
  ideaRedraw();
});
onAct('accept-all', async () => {
  if (await ideaPost('/api/idea/items/accept-all', {include_assumed: true})) ideaRedraw();
});
onAct('dismiss-all', async () => {
  if (await ideaPost('/api/idea/items/dismiss-all', {})) ideaRedraw();
});
onAct('idea-next', () => go('workspace', 'bom'));
onAct('idea-review', (el, d) => {
  ideaPreviewPid = d.pid;
  syncIdeaCanvas();
  ideaRedraw();
});
onAct('idea-review-back', () => {
  ideaPreviewPid = '';
  syncIdeaCanvas();
  ideaRedraw();
});
onAct('undo-diagram', async () => {
  const res = await ideaPost('/api/idea/diagram/undo', {});
  if (!res || !res.diagram) return;
  const mountEl = document.querySelector('.diagram-mount-point');
  if (mountEl && mountEl._diagramEditor) mountEl._diagramEditor.updateData(res.diagram);
  render(true);
  toast('Diagram change undone');
});
onAct('describe-in-chat', () => { if (typeof showChat === 'function') showChat(true); });
onAct('edit-desc', (el) => {
  const block = descBlockOf(el);
  if (block) openDescEdit(block);
});
onAct('cancel-desc', (el) => {
  const block = descBlockOf(el);
  if (block) closeDescEdit(block);
});
onAct('save-desc', (el) => {
  const block = descBlockOf(el);
  if (block) return saveDesc(block);
});
onAct('confirm-desc', async () => {
  if (await ideaPost('/api/idea/goal/confirm', {})) ideaRedraw();
});
// B12: the description names a part the BOM replaced; the BOM log says by what. One click writes the new MPN where the old one stood (the student can still edit it).
function staleFixText(goal, said, to) {
  const esc_ = String(said).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return String(goal).replace(new RegExp('(^|[^A-Za-z0-9])' + esc_ + '(?![A-Za-z0-9])', 'gi'), (m, pre) => pre + to);
}
onAct('stale-size', async () => { if (await ideaPost('/api/idea/size-text', {})) ideaRedraw(); });
onAct('stale-fix', async (el) => {
  const said = el.dataset.said, to = el.dataset.to, goal = ((S && S.idea) || {}).goal || '';
  const text = staleFixText(goal, said, to);
  if (!said || !to || text === goal) return;
  if (await ideaPost('/api/idea/goal', {text, keep_status: true})) ideaRedraw();
});
onAct('idea-expand', (el) => {
  ideaExpandedFor[PROJECT] = !ideaExpanded();
  const view = el.closest('.idea-view'), reqs = el.closest('.idea-reqs');
  if (view) view.classList.toggle('is-expanded', ideaExpanded());
  if (reqs) reqs.classList.toggle('is-expanded', ideaExpanded());
  el.setAttribute('aria-expanded', String(ideaExpanded()));
  const n = el.closest('.idea-reqs').querySelectorAll('.req-row').length;
  el.querySelector('span').textContent = ideaExpanded() ? 'Show less' : `Show all ${n}`;
  if (view) view.closest('.view').scrollTop = 0;
  markIdeaCapped(el.closest('.view'));
});
onAct('dismiss-desc', async () => {
  if (await ideaPost('/api/idea/goal/dismiss', {})) ideaRedraw();
});
onAct('edit-req', (el) => {
  const row = reqRowOf(el);
  if (row) openReqEdit(row, 'text');
});
// The words themselves are not buttons (the app's click handler only routes buttons), so a click on the topic or the text opens the edit.
document.addEventListener('click', e => {
  const words = e.target.closest ? e.target.closest('.req-topic, .req-text') : null;
  const row = words && reqRowOf(words);
  if (!row || row.classList.contains('is-editing')) return;
  const sel = window.getSelection && window.getSelection();
  if (sel && !sel.isCollapsed) return;   // dragging over the words to copy them is not an edit
  openReqEdit(row, words.classList.contains('req-topic') ? 'topic' : 'text');
});
document.addEventListener('click', e => {
  const words = e.target.closest ? e.target.closest('.desc-text') : null;
  const block = words && descBlockOf(words);
  if (!block || block.classList.contains('is-editing')) return;
  const sel = window.getSelection && window.getSelection();
  if (sel && !sel.isCollapsed) return;
  openDescEdit(block);
});
onAct('cancel-req', (el) => {
  const row = reqRowOf(el);
  if (row) closeReqEdit(row);
});
onAct('save-req', (el) => {
  const row = reqRowOf(el);
  if (row) return saveReq(row);
});
onAct('confirm-guesses', async () => {
  const rows = ideaItems().map((i, idx) => ({i, idx})).filter(x => x.i.status === 'confirmed' && reqAssumed(x.i));
  let ok = false;
  for (const x of rows) ok = (await ideaPost('/api/idea/item/confirm', {index: x.idx, topic: x.i.topic})) || ok;
  if (ok) ideaRedraw();
});
onAct('confirm-req', async (el) => {
  const row = reqRowOf(el);
  if (!row) return;
  const idx = reqIndex(row);
  if (await ideaPost('/api/idea/item/confirm', {index: idx, topic: row.dataset.topic})) {
    ideaRedraw();
    focusReq(idx);
  }
});
onAct('delete-req', (el) => {
  const row = reqRowOf(el);
  if (row) return deleteReq(row);
});
onAct('show-add-req', (el) => {
  const addRow = el.closest('.req-add-row'), form = addRow && addRow.querySelector('.req-add-form');
  if (!form) return;
  el.hidden = true;
  form.hidden = false;
  form.querySelector('.req-add-topic').focus();
});
onAct('cancel-add-req', (el) => {
  const addRow = el.closest('.req-add-row');
  if (addRow) closeAddReq(addRow);
});
onAct('create-req', (el) => {
  const addRow = el.closest('.req-add-row');
  if (addRow) return createReq(addRow);
});
