/* kit.js: shared UI building blocks (icons, buttons, segmented controls, menus, view header, tags,
   empty and loading states, theme). Pure helpers with no app state; loaded before core.js.
   Every helper returns an HTML string; values are escaped here, labels passed as `html:` are not. */

const KIT_ICONS = {
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  chev: '<path d="m6 9 6 6 6-6"/>',
  chevr: '<path d="m9 6 6 6-6 6"/>',
  chevl: '<path d="m15 6-6 6 6 6"/>',
  chevu: '<path d="m18 15-6-6-6 6"/>',
  more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  side: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M12 4v16"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M15 4v16"/>',
  up: '<path d="M12 19V5M5 12l7-7 7 7"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M2 12h3M19 12h3M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1"/>',
  book: '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>',
  file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  upload: '<path d="M12 20V9M7 14l5-5 5 5M5 4h14"/>',
  ext: '<path d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
  chat: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.9-3M4 4v4h4M4 13a8 8 0 0 0 14.9 3M20 20v-4h-4"/>',
  zoomin: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5M11 8v6M8 11h6"/>',
  zoomout: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5M8 11h6"/>',
  fit: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5z"/><path d="m3 13 9 5 9-5"/>',
  eye: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
  grip: '<circle cx="9" cy="6" r="1"/><circle cx="15" cy="6" r="1"/><circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><circle cx="9" cy="18" r="1"/><circle cx="15" cy="18" r="1"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
  alert: '<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17v.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>',
  /* Library model icons. Drawn inline, nothing is loaded from the network. 'chip' (footprint) is above; box and list-check follow the
     Tabler Icons (MIT, v3) shapes, redrawn in this 24px stroke grid; the symbol glyph is our own. */
  'model-symbol': '<rect x="7" y="5" width="10" height="14" rx="1.5"/><path d="M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  'model-3d': '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
  'model-pins': '<path d="M3.5 5.5l1.5 1.5 2.5-2.5M3.5 11.5l1.5 1.5 2.5-2.5M3.5 17.5l1.5 1.5 2.5-2.5"/><path d="M11 6h9M11 12h9M11 18h9"/>',
  chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
};

function kesc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
}
function icon(name, cls) {
  return `<svg class="i${cls ? ' ' + cls : ''}" viewBox="0 0 24 24" aria-hidden="true">${KIT_ICONS[name] || ''}</svg>`;
}
/* {act: "x", ref: "C1", title: "..", disabled: true, id: "..", "aria-label": ".."} -> attribute string.
   Plain keys become data-* except id/title/type/disabled/hidden and aria-* / role. */
function kattrs(o) {
  if (!o) return '';
  let s = '';
  for (const [k, v] of Object.entries(o)) {
    if (v === false || v == null) continue;
    const name = /^(id|title|type|disabled|hidden|role|tabindex|draggable|dir)$/.test(k) || /^(aria|data)-/.test(k) ? k : 'data-' + k;
    s += v === true ? ` ${name}` : ` ${name}="${kesc(v)}"`;
  }
  return s;
}
/* btn("Check stock", {kind: "pri", act: "check-all"}); btn("", {icon: "more", title: "More"}) is icon-only.
   kind: 'pri' | 'line' | 'danger' | 'link'; size: 'sm'. Other keys go through kattrs. */
function btn(label, o) {
  o = o || {};
  const {kind, size, icon: ic, iconAfter, html, cls, ...rest} = o;
  const iconOnly = !label && !html;
  if (iconOnly && rest.title && !rest['aria-label']) rest['aria-label'] = rest.title;
  if (rest.disabled) {       // not a dead button: it stays focusable and a click says why (data-why, shown by the handler below)
    rest['aria-disabled'] = 'true';
    rest.why = rest.why || rest.title || 'Not available right now.';
    delete rest.disabled;
  } else delete rest.why;
  if (label && !rest.title && String(label).length > 32) rest.title = label;       // a long label may wrap in a narrow slot: its full words on hover too
  const c = ['btn', kind, size, iconOnly ? 'icon' : '', cls].filter(Boolean).join(' ');
  return `<button type="button" class="${c}"${kattrs(rest)}>${ic ? icon(ic) : ''}${html || (label ? `<span>${kesc(label)}</span>` : '')}${iconAfter ? icon(iconAfter, 's') : ''}</button>`;
}
/* Turn a btn() button on or off after it was drawn. btn({disabled}) draws aria-disabled + data-why (a click says why); setting only
   .disabled would leave the capture handler below swallowing every click. This keeps the attribute, the property and the reason in step. */
function kitSetDisabled(b, off, why) {
  if (!b) return;
  b.disabled = false;
  if (off) { b.setAttribute('aria-disabled', 'true'); if (why) b.dataset.why = why; }
  else { b.removeAttribute('aria-disabled'); delete b.dataset.why; }
}
/* seg([{value: "top", label: "Top"}, ...], "top", {act: "layer", label: "Layers"}) -> segmented control.
   Each button gets data-act and data-value; the current one aria-pressed="true". Multi-select: pass an array as value. */
function seg(items, value, o) {
  o = o || {};
  const on = v => Array.isArray(value) ? value.includes(v) : v === value;
  return `<div class="seg" role="group"${o.label ? ` aria-label="${kesc(o.label)}"` : ''}>` + items.map(it =>
    `<button type="button" aria-pressed="${on(it.value)}"${kattrs({act: o.act, value: it.value, title: it.title, ...(it.attrs || {})})}>${it.icon ? icon(it.icon, 's') : ''}${kesc(it.label)}</button>`).join('') + '</div>';
}
/* menu(trigger, items): trigger is btn() options plus label, e.g. {label:'Export', iconAfter:'chev'} or {icon:'more', title:'More'}.
   items: {label, act, hint, danger, checked, disabled, attrs} | 'sep' | {group:'Label'}.
   Items are ordinary buttons with data-act, so the app's click delegate runs them; the menu closes itself afterwards. */
function menu(trigger, items, o) {
  o = o || {};
  const t = Object.assign({}, trigger);
  const label = t.label || '';
  delete t.label;
  t['aria-haspopup'] = o.role || 'menu';
  t['aria-expanded'] = 'false';
  t['data-menu'] = true;
  const body = items.filter(Boolean).map(it => {
    if (it === 'sep') return '<hr>';
    if (it.group) return `<div class="lbl">${kesc(it.group)}</div>`;
    if (it.html) return it.html;                  // a block the caller built (a search box, a collapsed group): kit-escaped by the caller
    const a = Object.assign({act: it.act, disabled: it.disabled, title: it.title}, it.attrs || {});
    if (a.disabled) { a['aria-disabled'] = 'true'; a.why = it.why || it.title || 'Not available right now.'; if (!a.title) a.title = a.why; delete a.disabled; }      // a click says why (see the handler above)
    const role = it.checked != null ? 'menuitemradio' : 'menuitem';
    return `<button type="button" role="${role}"${it.checked != null ? ` aria-checked="${!!it.checked}"` : ''}${it.danger ? ' class="danger"' : ''}${kattrs(a)}>${it.icon ? icon(it.icon) : ''}<span>${kesc(it.label)}</span>${it.hint ? `<span class="d">${kesc(it.hint)}</span>` : ''}</button>`;
  }).join('');
  return `<span class="menu-anchor${o.cls ? ' ' + o.cls : ''}">${btn(label, t)}<div class="menu"${o.role ? ` role="${o.role}"` : ' role="menu"'} hidden>${body}</div></span>`;
}
function tag(text, tone, title) {
  return `<span class="tag${tone ? ' ' + tone : ''}"${title ? ` title="${kesc(title)}"` : ''}>${kesc(text)}</span>`;
}
function dot(tone, title) {
  return `<span class="dot${tone ? ' ' + tone : ''}"${title ? ` title="${kesc(title)}" role="img" aria-label="${kesc(title)}"` : ' aria-hidden="true"'}></span>`;
}
/* metaLine([{n:60, label:'lines'}, {n:'$41.37', label:'per board'}, {n:60, label:'to verify', tone:'warn', title:'...'}])
   Items with a falsy n and no `always` are skipped, so zero problems print nothing. A string item is used as is (escaped). */
function metaLine(items) {
  return items.filter(it => it && (typeof it === 'string' || it.always || (it.n !== 0 && it.n !== '' && it.n != null))).map(it => {
    if (typeof it === 'string') return `<span>${kesc(it)}</span>`;
    const cls = it.tone ? ` class="${it.tone}-t"` : '';
    return `<span${cls}${it.title ? ` title="${kesc(it.title)}"` : ''}>${it.n != null && it.n !== '' ? `<b>${kesc(it.n)}</b> ` : ''}${kesc(it.label || '')}</span>`;
  }).join('');
}
/* viewHeader({title, meta: metaLine(...) html, actions: html, primary: btn(...) html, next: btn(...) html, side: true})
   side:true adds the "Side by side" icon button (data-act="side-open"); the side pane hides it itself.
   The stage's Next button has ONE place: its own slot (.vh-next), the top-right corner of the header's first row, the same on every page
   and tab. A page cannot put it anywhere else: `actions` and `primary` are in the block beside the title, which wraps and gives way first. */
function viewHeader(o) {
  const side = o.side === false ? '' : btn('', {icon: 'side', title: 'Side by side', act: 'side-open', cls: 'side-btn'});
  // the Next button of a stage's page comes from the server's stages[] (shell.js stageNextBtn); Idea passes its own (o.next: Confirm idea
  // stays an action until the idea is agreed), a page that is already where the next step is (go:<itself>) has none
  const sid = o.stage || (typeof STAGES !== 'undefined' && (STAGES.find(s => s[1] === o.title) || [])[0]);
  const hasNow = typeof nextStepOf === 'function' && !!nextStepOf();       // Idea's own Next gives way to the Now, so the button and the header say one thing
  const next = o.next && hasNow ? stageNextBtn(sid) : o.next != null ? o.next : sid ? (sid !== 'idea' && typeof stageNextBtn === 'function' ? stageNextBtn(sid) : '')
    : o.title === 'Sources' && typeof stageNextBtn === 'function' ? stageNextBtn('') : '';
  // ONE filled button per header, and it is the last one on the right: when the stage's Next is the filled one, the page's own
  // action steps down to the outlined style (a done stage keeps "Download" or "Check" as a secondary action, not a second call to action)
  const primary = next && /class="btn pri\b/.test(next) && o.primary ? o.primary.replace(/class="btn pri\b/, 'class="btn line') : (o.primary || '');
  const why = typeof kitWhyNote === 'function' ? kitWhyNote(next) || kitWhyNote(primary) : '';      // under the title, never inside the fixed Next slot
  return `<header class="vh"><div class="vh-main"><div class="vh-t"><div class="vh-tt"><h1>${kesc(o.title)}</h1>${typeof nowHeaderHTML === 'function' ? nowHeaderHTML(sid || '', next) : ''}</div>${o.meta ? `<div class="meta">${o.meta}</div>` : ''}${why}</div>` +
    `<div class="acts">${side}${o.actions || ''}${primary}</div></div><div class="vh-next">${next}</div></header>`;
}
/* A disabled step button (Next, Confirm idea) says what is missing in plain sight, not only on hover: the reason from its data-why, short. */
function kitWhyNote(html) {
  const m = /<button[^>]*aria-disabled="true"[^>]*>/.exec(html || '');
  const w = m && /data-why="([^"]*)"/.exec(m[0]);
  return w && w[1] ? `<span class="vh-why" role="note">${w[1]}</span>` : '';       // already escaped by kattrs
}
function section(title, body, o) {
  o = o || {};
  return `<section class="sec"${o.id ? ` id="${kesc(o.id)}"` : ''}><div class="sec-h"><h2>${kesc(title)}</h2>${o.meta ? `<div class="meta">${o.meta}</div>` : ''}${o.actions ? `<div class="acts">${o.actions}</div>` : ''}</div>${body}</section>`;
}
function emptyState(title, text, actions, limits) {      // limits: one honest line on what the system cannot do yet
  return `<div class="empty"><h2>${kesc(title)}</h2>${text ? `<p>${kesc(text)}</p>` : ''}${limits ? `<p class="limits">${kesc(limits)}</p>` : ''}${actions ? `<div class="acts">${actions}</div>` : ''}</div>`;
}
function loadingLine(text) {
  return `<div class="loading" role="status"><span class="spin" aria-hidden="true"></span>${kesc(text || 'Loading')}</div>`;
}
/* banner({tone: 'info' | 'ok' | 'warn' | 'bad', text | html, actions, cls, title, role}) -> THE message strip of every page: an icon that
   says the severity, the message, the buttons on the right. The tone is the caller's structured fact (a failure is bad, an
   answer with warnings is warn, nothing else is), never guessed from the words. Nothing else draws class="note" (tests/test_ui_clarity.py). */
const BANNER_ICON = {ok: 'check', warn: 'alert', bad: 'alert', info: 'info'};
function banner(o) {
  const tone = BANNER_ICON[o.tone] ? o.tone : 'info';
  const role = o.role || (tone === 'bad' ? 'alert' : 'status');
  const c = ['note', tone === 'info' ? '' : tone, o.cls].filter(Boolean).join(' ');
  return `<div class="${c}" role="${role}"${o.title ? ` title="${kesc(o.title)}"` : ''}>${icon(BANNER_ICON[tone], 'note-i')}` +
    `<span>${o.html != null ? o.html : kesc(o.text)}</span>${o.actions ? `<span class="acts">${o.actions}</span>` : ''}</div>`;
}
function errorLine(what, message, actions) {
  return banner({tone: 'bad', text: `Couldn't ${what}: ${message}`, actions});
}
/* noticeArea(page, items, aside) -> THE ONE place every screen keeps its notices: ONE line of small chips right under the page header, on the
   page's own 24 px column, the details of a chip in a panel under the row (a real button, aria-expanded, Escape closes it, the focus goes back).
   At rest the line holds at most: the ONE leading notice (what the student must do now: the header's Now item when it is on this page, else the
   worst tone, else the producers' order), the answer of the last action or run, "N open findings" (small, grey), and a quiet "N more" that
   opens everything else as a list under the row, each row with its words and its own buttons (grouped under a heading by type).
   A chip is {k, type, tone, label, title, panel, acts, keep, page, cls, extra, result, quiet}:
     type   'problem' (needs you: a decision or a fault), 'check' (the answer of a check or a run) or 'info' (a fact, a limit, a tip).
            Default: warn/bad tones are problems, anything else is info. Only the "more" list shows the type, as its headings.
     tone   'ok' | 'warn' | 'bad' | '' (the dot). Only a real problem is amber or red: counts and tips stay neutral.
     panel  the html the chip opens; acts: its buttons, drawn in its panel (and in its row of the "more" list), never loose in the line.
     keep   a one-click decision that stays beside the chip in the line (Save in Altium and run again, or Set board to W x H mm, after a refusal: see pvResultChip).
     result the answer of the last action or run (a step's answer, a toast that succeeded, the stock check's end): it has its own place in the line.
     quiet  never the leading notice and never in the line at rest: it waits in "more" (e.g. the BOM count while a BOM proposal waits).
     page   the chip is a link to that page instead of a panel.  extra: html shown under the row (a card that is more than a note).
   The previews' status row (pvStatusRow) is this same function; Rules, Outputs, DFM, BOM, Sources, Settings and Idea call it too. */
const NA_OPEN = {};       // page -> the key of the chip whose panel is open ('more' = the list, '' = closed), kept across redraws
const NA_TYPES = {problem: 'Needs you', check: 'Checks', info: 'Good to know'};
/* a chip label is short: the first sentence, cut at a word; the whole text is the chip's title and its panel */
const naShort = (t, n) => { t = String(t || '').trim(); const one = t.split(/(?<=[.!?])\s/)[0].replace(/[.:]$/, ''); n = n || 64; if (one.length <= n) return one;
  const cut = one.slice(0, n - 1).replace(/\s+\S*$/, '').replace(/[\s,;:(\-–—]*(…|\.{3})?[\s,;:(\-–—]*$/, '');   // never a second ellipsis, nor a dangling comma before it
  return cut + '…'; };
const naChipId = (page, k) => `pvsp-${page}-${String(k).replace(/[^\w]/g, '-')}`;
/* the tooltip of a chip: only when it says something the label does not (never the same words again); a label cut by the width gets its own words on hover (below) */
const naWords = s => String(s || '').toLowerCase().replace(/…/g, ' ').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const naTip = c => { const t = naWords(c.title), l = naWords(c.label); return t && !l.includes(t) ? String(c.title) : ''; };
const NA_ROW_CHARS = 96;       // a hidden notice shows itself instead of "1 more" when the line's words stay under this
/* R-#3: the result of an action (a toast that succeeded) is ONE chip of the page's notice area, replaced by the next result and kept across redraws for a minute.
   naResult(msg) puts it in the area on screen and says so (true); without an area on the page, or while the line shows a run's answer (it is never
   pushed out), the toast shows as before. */
let NA_RESULT = null;
const naResultChip = r => ({k: 'result', fact: 'result', result: true, type: 'check', tone: '', cls: 'pv-result', label: naShort(r.text, 64), title: r.text});
function naResult(msg, opts) {
  const v = typeof $ === 'function' ? $('#view') : null, st = v && v.querySelector('.pv-status'), page = st && st.getAttribute('data-page-of');
  if (!page || st.querySelector('.na-result:not(.pv-result)')) return false;
  NA_RESULT = {page, text: String(msg), at: Date.now(), turn: !!(opts && opts.turn)};
  if (NA_FAIL && NA_FAIL.page === page) NA_FAIL = null;
  st.querySelectorAll('.pv-result').forEach(e => e.remove());
  const c = naResultChip(NA_RESULT), tip = naTip(c);
  const html = `<span class="pv-chip pv-result na-result"${NA_RESULT.turn ? ' data-turn="1"' : ''}${tip ? ` title="${kesc(tip)}"` : ''}><span class="pv-dot" aria-hidden="true"></span><span>${kesc(c.label)}</span></span>`;       // neutral: a toast does not say whether it succeeded
  const after = st.querySelector('.na-lead');
  if (after) after.insertAdjacentHTML('afterend', html); else st.insertAdjacentHTML('afterbegin', html);
  return true;
}
/* A notice that is true only while the agent's current turn runs ("The agent is busy… queued") ends with that turn, on every path (answer, error,
   Stop, a queued send): such a toast carries {turn: true}, and chat.js calls naTurnEnded() wherever `pending` goes back to false. Nothing else is cleared. */
function naTurnEnded() {
  if (NA_RESULT && NA_RESULT.turn) NA_RESULT = null;
  const v = typeof $ === 'function' ? $('#view') : null;
  if (v) v.querySelectorAll('.pv-result[data-turn]').forEach(e => e.remove());
  const t = typeof $ === 'function' ? $('#toast') : null;
  if (t && !t.hidden && t.dataset && t.dataset.turn) { t.hidden = true; delete t.dataset.turn; }
}
/* C25-C27: the failure of an action (an Altium action that answered with an error) is ONE lasting notice of the page: the server's own words in the
   line, its panel open at once with the way on as buttons, until the student dismisses it or the next answer replaces it. naFail(text, acts)
   returns false without a notice area on the page (the caller then toasts). A folder that already holds an Altium project is linked in place. */
let NA_FAIL = null;
function naFailActs(text) {
  const m = /^(.+?) already holds an Altium project/.exec(String(text || ''));
  return m && typeof btn === 'function' ? btn('Link this project', {size: 'sm', kind: 'pri', act: 'altium-link', path: m[1].trim(), title: 'Links the Altium project that is already in ' + m[1].trim()}) : '';
}
function naFail(text, acts) {
  const v = typeof $ === 'function' ? $('#view') : null, st = v && v.querySelector('.pv-status[data-page-of]');
  const mi = typeof mainItem !== 'undefined' && mainItem ? (mainItem.stage || mainItem.page || '') : '';       // the page on screen, also before it has a row
  const page = st ? st.getAttribute('data-page-of') : mi;
  if (!page) return false;
  NA_FAIL = {page, text: String(text), acts: naFailActs(text) || acts || '', at: Date.now()};
  NA_OPEN[page] = 'fail';
  if (typeof renderCenter === 'function') renderCenter(true);
  return true;
}
const naFailChip = f => ({k: 'fail', result: true, type: 'problem', tone: 'bad', cls: 'na-fail', label: naShort(f.text, 90), title: f.text, panel: `<p>${kesc(f.text)}</p>`,
  acts: f.acts + (typeof btn === 'function' ? btn('Dismiss', {size: 'sm', kind: 'line', act: 'na-fail-dismiss'}) : '')});
const NA_RANK = {bad: 3, warn: 2};
function noticeArea(page, items, aside) {
  // U10: one notice per key or per fact (c.fact, e.g. 'erc'): the same fact offered by two producers shows once; two notices that only share wording both show
  const seenN = new Set();
  const lastResult = [NA_FAIL && NA_FAIL.page === page ? naFailChip(NA_FAIL) : null, NA_RESULT && NA_RESULT.page === page && Date.now() - NA_RESULT.at < 60000 && !(NA_FAIL && NA_FAIL.at > NA_RESULT.at) ? naResultChip(NA_RESULT) : null].filter(Boolean);
  const fd = typeof ledgerChip === 'function' ? ledgerChip(page) : null;       // R-#8: the page's Findings are one chip of this area
  const chips = [...(items || []), ...lastResult, ...(fd ? [fd] : [])].filter(c => {
    if (!c || !c.label) return false;
    const ids = [c.k ? 'k:' + c.k : '', c.fact ? 'f:' + c.fact : ''].filter(Boolean);       // a key, or the fact the chip is about: never the wording
    if (ids.some(i => seenN.has(i))) return false;
    ids.forEach(i => seenN.add(i));
    return true;
  });
  const extra = chips.map(c => c.extra || '').join('');
  if (!chips.length && !aside) return extra ? `<div class="pv-status-extra">${extra}</div>` : '';
  chips.forEach(c => { if (!c.k) c.k = 'n' + chips.indexOf(c); if (c.acts && !c.panel && !c.page) c.panel = `<p>${kesc(c.title || c.label)}</p>`; });       // buttons always have a panel to live in
  // the line: (b) the answer of the last action, a run's answer first; (c) the open findings; (a) the one leading notice
  const isResult = c => !!c.result || /:step$/.test(c.k);
  const rp = c => c.k === 'fail' ? 2 : /:step$/.test(c.k) ? 1 : 0;       // a failure that just happened, then a run's answer, then the rest
  const result = chips.filter(isResult).sort((x, y) => rp(y) - rp(x))[0] || null;
  const finds = chips.find(c => c.k === 'findings' && c.type === 'problem') || null;       // open findings (or an unreadable list): their place in the line
  const cands = chips.filter(c => c !== result && c.k !== 'findings' && !c.quiet);
  const nowRec = typeof nowList === 'function' ? (nowList()[0] || {}) : {}, nowTop = nowRec.id || '';
  const rank = c => NA_RANK[c.tone] || 0;
  // item 4: ONE next step. The lead is the notice that answers the header's Now (its fact, or c.now); else only a fault (red) leads: a warning or
  // a fact never competes with the Now and the filled button, it waits in "more"
  const answers = (c, id) => !!id && (c.fact === 'now:' + id || c.now === id);
  // a Now on this very page ("Fix the BOM") is about this page's problems: then the worst of them leads, and the header's words open it
  const own = nowRec.page === page;
  const lead = (nowTop && cands.find(c => answers(c, nowTop))) || cands.filter(c => c.tone === 'bad' || (own && c.tone === 'warn')).sort((x, y) => rank(y) - rank(x))[0] || null;
  let rest = chips.filter(c => c !== lead && c !== result && c !== finds);
  let shown = null;       // one hidden notice that fits: itself instead of "1 more"
  if (lead && rest.length === 1 && !rest[0].quiet && [lead, result, finds, rest[0]].filter(Boolean).reduce((n, c) => n + String(c.label).length + 4, 0) <= NA_ROW_CHARS) { shown = rest[0]; rest = []; }
  const inLine = [lead, result, shown, finds].filter(Boolean);       // the grey count and "N more" always close the line
  const typeOf = c => c.type || (c.tone === 'warn' || c.tone === 'bad' ? 'problem' : 'info');
  rest = Object.keys(NA_TYPES).flatMap(t => rest.filter(c => typeOf(c) === t));
  let open = NA_OPEN[page] || '';
  if (open && open !== 'more' && !chips.some(c => c.k === open && c.panel && !c.page)) open = '';
  const hiddenOpen = !!open && rest.some(c => c.k === open);
  const moreOpen = open === 'more' || hiddenOpen;
  const one = (c, listed) => {
    const dot = `<span class="pv-dot ${c.tone || ''}" aria-hidden="true"></span>`;
    const cls = 'pv-chip' + (listed ? ' na-item' : '') + (c.cls ? ' ' + c.cls : '') + (c === lead ? ' na-lead' : '') + (c === result ? ' na-result' : '') + (c === finds ? ' na-findings' : '');
    const nid = c.now || (/^now:/.test(c.fact || '') ? c.fact.slice(4) : '');
    const tip = naTip(c), t = (tip ? ` title="${kesc(tip)}"` : '') + (nid ? ` data-now="${kesc(nid)}"` : '');
    if (c.page) return `<button type="button" class="${cls} pv-chip-link" data-page="${kesc(c.page)}"${t}>${dot}<span>${kesc(c.label)}</span></button>`;
    if (!c.panel) return `<span class="${cls}"${t}>${dot}<span>${kesc(c.label)}</span></span>`;
    return `<button type="button" class="${cls}" data-act="pv-chip" data-k="${kesc(c.k)}" aria-expanded="${open === c.k}" aria-controls="${naChipId(page, c.k)}"${t}>${dot}<span>${kesc(c.label)}</span><span class="pv-chev" aria-hidden="true"></span></button>`;
  };
  const x = '<button type="button" class="pv-panel-x" data-act="pv-panel-close" aria-label="Close" title="Close (Esc)">✕</button>';
  const panelOf = (c, sub) => `<div class="pv-status-panel${sub ? ' na-sub' : ''}" id="${naChipId(page, c.k)}" data-k="${kesc(c.k)}" role="region" aria-label="${kesc(c.label)}"${open === c.k ? '' : ' hidden'}>${sub ? '' : x}` +
    c.panel + (c.acts && !sub ? `<div class="acts na-acts">${c.acts}</div>` : '') + '</div>';
  // item 2 (16/12): the line never wraps. What does not fit at the width on screen leaves the line for "N more" (naFit, after the draw): each chip
  // of the line has a twin row in the list, hidden until its chip is cut. The lead is never cut; the extra one goes first, then findings, then the answer.
  const drop = c => c === shown ? 1 : c === finds ? 2 : c === result ? 3 : 0;
  const row = inLine.map(c => { const d = drop(c) ? ` data-na-drop="${drop(c)}"` : ''; return one(c).replace(/^<(\w+) /, `<$1${d} `) + (c.keep ? `<span class="pv-chip-acts"${d}>${c.keep}</span>` : ''); }).join('') +
    `<button type="button" class="pv-chip na-more-btn" data-act="pv-chip" data-k="more" data-na-rest="${rest.length}" aria-expanded="${moreOpen}" aria-controls="${naChipId(page, 'more')}"${rest.length ? '' : ' hidden'}>${kesc(rest.length + ' more')}<span class="pv-chev" aria-hidden="true"></span></button>` +
    (aside ? `<span class="pv-aside">${kesc(aside)}</span>` : '');
  const rowOf = (c, sub) => `<li class="na-row"${sub ? '' : ` data-na-twin="${drop(c)}" hidden`}>${one(c, true)}${c.keep || c.acts ? `<span class="na-row-acts">${c.keep || ''}${c.acts || ''}</span>` : ''}${sub && c.panel && !c.page ? panelOf(c, true) : ''}</li>`;
  const twins = inLine.filter(drop);
  const groups = Object.keys(NA_TYPES).map(t => [t, rest.filter(c => typeOf(c) === t)]).filter(g => g[1].length);
  const list = (twins.length ? `<ul class="na-list na-twins">${twins.map(c => rowOf(c)).join('')}</ul>` : '') + groups.map(([t, l]) => (groups.length > 1 ? `<h3 class="na-h">${kesc(NA_TYPES[t])}</h3>` : '') +
    `<ul class="na-list">${l.map(c => rowOf(c, true)).join('')}</ul>`).join('');
  const more = `<div class="pv-status-panel na-more" id="${naChipId(page, 'more')}" data-k="more" role="region" aria-label="More notices"${moreOpen ? '' : ' hidden'}>${x}${list}</div>`;
  const panels = inLine.filter(c => c.panel && !c.page).map(c => panelOf(c)).join('');
  return `<div class="pv-status" data-page-of="${kesc(page)}"${lead && answers(lead, nowTop) ? ` data-now-lead="${kesc(nowTop)}"` : ''} role="group" aria-label="Notices on this page">${row}</div>${panels}${more}${extra ? `<div class="pv-status-extra">${extra}</div>` : ''}`;
}
/* The open state of a page's area, applied to what is on screen: one panel at a time; a panel inside "more" keeps the list open around it. */
function naApply(page) {
  const open = NA_OPEN[page] || '';
  document.querySelectorAll(`.pv-status[data-page-of="${CSS.escape(page)}"]`).forEach(row => {
    const root = row.parentElement, moreP = root.querySelector(':scope > .na-more');
    const inMore = !!(open && moreP && moreP.querySelector(`.na-row:not([hidden]) > [data-k="${CSS.escape(open)}"]`));
    root.querySelectorAll('.pv-status-panel').forEach(p => {
      const k = p.dataset.k;
      p.hidden = !(k === open || (k === 'more' && (open === 'more' || inMore)));
      root.querySelectorAll(`[data-act="pv-chip"][aria-controls="${p.id}"]`).forEach(chip => chip.setAttribute('aria-expanded', String(!p.hidden)));
    });
  });
}
/* item 2: the line is one line high at any width. Chips that do not fit leave it, last first (data-na-drop: 1 the extra one, 2 findings, 3 the answer),
   and show as rows of "N more"; the leading notice stays and may end in an ellipsis past its readable minimum width (CSS). */
function naFit(row) {
  if (!row || !row.isConnected || !row.clientWidth) return;
  const more = row.querySelector(':scope > .na-more-btn'), list = row.parentElement.querySelector(':scope > .na-more');
  const base = more ? Number(more.dataset.naRest || 0) : 0;
  row.querySelectorAll('[data-na-drop]').forEach(e => { e.hidden = false; });
  if (list) list.querySelectorAll('[data-na-twin]').forEach(e => { e.hidden = true; });
  const cut = new Set();
  const label = () => { if (!more) return; const n = base + cut.size; more.hidden = !n; more.firstChild.textContent = n + ' more'; };
  label();
  const over = () => row.scrollWidth > row.clientWidth + 1;
  for (const d of ['1', '2', '3']) {
    if (!over()) break;
    const els = row.querySelectorAll(`[data-na-drop="${d}"]`);
    if (!els.length) continue;
    els.forEach(e => { e.hidden = true; });
    cut.add(d);
    if (list) list.querySelectorAll(`[data-na-twin="${d}"]`).forEach(e => { e.hidden = false; });
    label();
  }
}
const naFitSeen = typeof WeakSet === 'function' ? new WeakSet() : null;
function naFitAll() {
  document.querySelectorAll('.pv-status').forEach(row => {
    naFit(row);
    const lead = row.dataset.nowLead, view = row.closest('#view, #view-side');       // item 4: the line leads with the Now: the header does not say the same words twice
    if (view) view.querySelectorAll('.vh-now .vh-now-t').forEach(t => t.classList.toggle('dup-lead', !!lead && t.closest('.vh-now').dataset.now === lead));
    if (naFitSeen && !naFitSeen.has(row) && typeof ResizeObserver === 'function') { naFitSeen.add(row); new ResizeObserver(() => naFit(row)).observe(row); }
  });
}
if (typeof MutationObserver === 'function' && typeof document !== 'undefined') {       // after every draw of a page, the line is fitted before it is painted
  let naFitQ = false;
  const drawn = recs => recs.some(r => [...r.addedNodes].some(n => n.nodeType === 1 && (n.matches('.pv-status') || n.querySelector('.pv-status'))));       // a new line only: naFit's own changes add no element
  new MutationObserver(recs => { if (naFitQ || !drawn(recs)) return; naFitQ = true; requestAnimationFrame(() => { naFitQ = false; naFitAll(); }); }).observe(document.documentElement, {childList: true, subtree: true});
}
/* a click on a chip: its panel opens (any other closes), a second click closes it; a chip of the "more" list closes back to the list */
function naToggle(el) {
  const row = el.closest('.pv-status'), list = el.closest('.na-more');
  const page = (row || (list && list.parentElement.querySelector(':scope > .pv-status')) || {dataset: {}}).dataset.pageOf;
  if (!page) return;
  const k = el.dataset.k, was = el.getAttribute('aria-expanded') === 'true';
  NA_OPEN[page] = !was ? k : list && k !== 'more' ? 'more' : '';
  naApply(page);
}
/* item 4, C48: a Now item ("Decide 18 open pins") opens the notice that answers it on the page it leads to (page '' = the page on screen) */
function naOpenNow(page, id) {
  const open = () => {
    const c = document.querySelector(`#view [data-act="pv-chip"][data-now="${CSS.escape(id)}"]`) || (page ? null : document.querySelector('#view .pv-status [data-act="pv-chip"].na-lead')), list = c && c.closest('.na-more');       // on its own page: else the lead
    const host = c && (c.closest('.pv-status') || (list && list.parentElement.querySelector(':scope > .pv-status')));
    if (host) naOpen(host.dataset.pageOf, c.dataset.k, true);
  };
  setTimeout(open, page ? 350 : 0);       // after a Go to, once the page it leads to is drawn
}
/* a link or a Now button that leads to a chip opens it wherever it sits (in the line or inside "more"); flash: draw the eye to it */
function naOpen(page, k, flash) {
  NA_OPEN[page] = k;
  const show = () => {
    naApply(page);
    const p = document.getElementById(naChipId(page, k));
    if (p && !p.hidden && flash) { p.classList.add('flash'); try { p.scrollIntoView({block: 'nearest'}); } catch (err) { /* a courtesy */ } }
    return p;
  };
  if (!show() || flash) setTimeout(show, 300);       // the page may still be drawing (a Go to before it)
}
/* A sentence that ends in a period before the next is added (live 21/12: "...or use fewer parts The board ..."); the rule of names_text.sentence */
const endDot = t => { t = String(t || '').trim(); return !t || /[.!?:]$/.test(t) ? t : t + '.'; };
/* A finding's words without markdown, the rule of scripts/ledger.py plain(): items stored before it still read plain (live 21/12: "IC pins:**") */
const lgPlain = t => String(t || '').replace(/\{\{src:[^}]*\}\}|\{\{ref:([^}]*)\}\}|\*\*|__|`|\[([^\]]*)\]\([^)]*\)/g, (m, r, l) => r || l || '').replace(/\s+/g, ' ').trim();
/* A finding named by its words, its id after them (never the id alone: "F-001" told the student nothing) */
function lgName(id) {
  const it = (((typeof S !== 'undefined' && S && S.ledger) || {}).items || []).find(i => i && i.id === id);
  return it && it.title ? `${lgPlain(it.title)} (${id})` : id;
}
/* E2E 21/12: the trade words a student meets in the BOM, explained where they stand (a tooltip on the word itself) */
const TERM_TIPS = {MPN: 'Manufacturer part number: the exact part, as its maker names it (the BOM orders by it)',
  LCSC: 'LCSC part code (a C-number): the same part in the stock of LCSC, the shop JLC takes its parts from'};
const termAttr = k => TERM_TIPS[k] ? ` title="${kesc(TERM_TIPS[k])}" class="th-term"` : '';
function kv(pairs) {
  return '<dl class="kv">' + pairs.filter(p => p && p[1] != null && p[1] !== '').map(([k, v, raw]) => `<dt${termAttr(k)}>${kesc(k)}</dt><dd>${raw ? v : kesc(v)}</dd>`).join('') + '</dl>';
}

/* proposalTable(rows, {decided, cls}) -> the proposed parts as a real table, ONE ROW PER PROPOSAL, so every checkbox sits
   beside the one part it belongs to. Used by the chat group card and the BOM page (one component, one look).
   A row: {id, ref, isNew, mpn, manufacturer, package, lcsc, value, role, reason, checked, unverified, short, struck, action}.
   action = html for the last cell of a decided row (Undo). Pending rows get a tick; an unverified row is flagged. */
const PTBL_COLS = [['mpn', 'MPN', 'c-mpn'], ['manufacturer', 'Manufacturer', 'c-mfr'], ['package', 'Package', 'c-pkg'],
  ['lcsc', 'LCSC', 'c-lcsc'], ['value', 'Value', 'c-val'], ['qty', 'Qty', 'c-qty'], ['role', 'Role', 'c-role']];
/* B5: a reason that states a number WITH a unit ("3.3 V", "500 mA", "10 µF", "±1 %", "72 MHz") is a spec claim. When the card lists no source
   (no datasheet page), the student must see that at a glance. Trigger: sources is empty AND the reason holds such a number+unit. A reason with
   no figure ("fits the footprint") or a sourced card gets no mark. */
const SPEC_CLAIM = /(?:^|[^A-Za-z0-9_.])[±+\-]?\d+(?:[.,]\d+)?\s*(?:k|M|G|m|µ|u|n|p)?(?:V|A|W|Hz|F|H|Ω|ohms?|%|°C|dB|bits?|pins?|mm|mil|ppm|[kM]?B)(?![A-Za-z])/;
/* A reason that cites an Idea requirement ("Idea requirement: ...", "Idea: ...", "per the Idea ...") has a source: the student's own requirement. */
const IDEA_CITE = /\bIdea\b(?:\s+page)?\s*(?::|requirement|row|item|says|lists|states)|\b(?:requirement|agreed)\b[^.\n]{0,40}\bIdea\b|\b(?:per|from|in|see)\s+the\s+Idea\b/;       // `Idea` is the page's name: capitalised, never the word
function propCitesIdea(p) {
  return IDEA_CITE.test(String((p && p.reason) || '')) || ((p && p.sources) || []).some(s => /^\s*Idea\b/i.test(String(s)));
}
function propNoSource(p) {
  return !((p && p.sources) || []).length && SPEC_CLAIM.test(String((p && p.reason) || '')) && !propCitesIdea(p);
}
const NO_SOURCE_TIP = 'The card states a figure but names no datasheet page or Idea requirement: check it before you approve.';
function noSourceTag(on) { return on ? tag('Value not backed by a datasheet', 'warn', NO_SOURCE_TIP) : ''; }       // says what is missing, in plain words
function fixQtyBtn(pid, line) { return `<div class="acts">${btn('Ask the agent to fix the quantity', {kind: 'line', size: 'sm', act: 'prop-fix-qty', pid, line, title: 'Asks the agent in the chat to correct this card. You approve it as usual.'})}</div>`; }
function proposalRow(r, decided, stack) {
  const cells = PTBL_COLS.map(([k, , c]) => `<td class="${c}" dir="auto">${r[k] || r[k] === 0 ? `<span class="${k === 'mpn' || k === 'lcsc' ? 'm' : ''}">${kesc(r[k])}</span>` : '<span class="muted">·</span>'}</td>`).join('');
  const flag = r.unverified ? '<span class="tag warn ptr-flag" title="The agent could not confirm this part number. Check it before you approve.">Unverified</span>' : '';
  const short = r.short ? `<span class="tag warn ptr-flag" title="${kesc(r.short)}">Check qty</span>` : '';
  const tick = decided ? '' : `<td class="c-tick"><input type="checkbox" data-ptick="${kesc(r.id)}"${r.checked ? ' checked' : ''} aria-label="Include ${kesc(r.ref)}"></td>`;
  const tail = decided ? `<td class="c-act">${r.action || ''}</td>` : '';
  if (stack) {       // the narrow chat card: what the student must read goes on a line of its own under the part, wrapped, never in a column that scrolls away
    const cols = PTBL_COLS.length + 2 + (decided ? 1 : 0);
    const notes = [...new Set([r.short, ...(r.warns || [])].filter(Boolean))].map(t => `<p class="ptr-warn" dir="auto"><span class="tag warn ptr-flag">Check qty</span> <span>${kesc(t)}</span></p>`).join('') +
      (r.fixQty ? fixQtyBtn(r.id, r.line) : '') +
      (r.unverified ? '<p class="ptr-warn" dir="auto"><span class="tag warn ptr-flag">Unverified</span> <span>The agent could not confirm this part number. Check it before you approve.</span></p>' : '') +
      (r.reason ? `<p class="ptr-reason muted" dir="auto">${kesc(r.reason)}</p>` : '');
    const cells2 = PTBL_COLS.map(([k, , c]) => `<td class="${c}" dir="auto">${r[k] || r[k] === 0 ? `<span class="${k === 'mpn' || k === 'lcsc' ? 'm' : ''}">${kesc(r[k])}</span>` : '<span class="muted">·</span>'}</td>`).join('');
    const main = `<tr class="ptr${r.unverified ? ' unv' : ''}${r.struck ? ' struck' : ''}${notes ? ' has-note' : ''}" data-pid="${kesc(r.id)}">${tick}` +
      `<th scope="row" class="c-ref">${r.isNew ? '<span class="t">New</span> ' : ''}<b>${kesc(r.ref)}</b>${r.nosrc ? '<br>' + noSourceTag(true) : ''}</th>${cells2}${tail}</tr>`;
    return main + (notes ? `<tr class="ptr-note${r.unverified ? ' unv' : ''}" data-pid-note="${kesc(r.id)}"><td colspan="${cols}">${notes}</td></tr>` : '');
  }
  const why = r.reason ? `<details class="ptr-why"><summary dir="auto">${kesc(r.reason)}</summary></details>` : '';
  return `<tr class="ptr${r.unverified ? ' unv' : ''}${r.struck ? ' struck' : ''}" data-pid="${kesc(r.id)}">${tick}` +
    `<th scope="row" class="c-ref">${r.isNew ? '<span class="t">New</span> ' : ''}<b>${kesc(r.ref)}</b>${r.nosrc ? '<br>' + noSourceTag(true) : ''}</th>${cells}<td class="c-why">${flag}${short}${why}</td>${tail}</tr>`;
}
/* THE words for a count of BOM rows: a line is one BOM row, parts are the sum of their quantities (stages.count_words says the same on the server) */
function lineCountText(lines, parts) { return `${lines} ${lines === 1 ? 'line' : 'lines'}, ${parts} ${parts === 1 ? 'part' : 'parts'}`; }
function proposalTable(rows, o) {
  o = o || {};
  const head = (o.decided ? '' : '<th class="c-tick"><span class="sr">Include</span></th>') + '<th class="c-ref">Ref</th>' +
    PTBL_COLS.map(([, label, c]) => `<th class="${c}"${TERM_TIPS[label] ? ` title="${kesc(TERM_TIPS[label])}"` : ''}>${label}</th>`).join('') + (o.stack ? '' : '<th class="c-why">Why</th>') + (o.decided ? '<th class="c-act"><span class="sr">Actions</span></th>' : '');
  const total = rows.reduce((n, r) => n + (r.qty || 0), 0);
  const sum = total ? `<p class="ptbl-total muted">${lineCountText(rows.length, total)}</p>` : '';
  return `${sum}<div class="ptbl-wrap${o.cls ? ' ' + kesc(o.cls) : ''}" tabindex="0" role="region" aria-label="Proposed parts"><table class="tbl ptbl"><thead><tr>${head}</tr></thead>` +
    `<tbody>${rows.map(r => proposalRow(r, o.decided, o.stack)).join('')}</tbody></table></div>`;
}

/* ---------- menus: open, place, keyboard, close ---------- */
let kitOpenMenu = null;
function kitMenuClose(focusTrigger) {
  if (!kitOpenMenu) return;
  const {menu: m, trigger} = kitOpenMenu;
  m.hidden = true;
  trigger.setAttribute('aria-expanded', 'false');
  kitOpenMenu = null;
  if (focusTrigger) trigger.focus();
}
function kitMenuOpen(trigger) {
  const m = trigger.parentElement && trigger.parentElement.querySelector(':scope > .menu');
  if (!m) return;
  kitMenuClose();
  m.hidden = false;
  trigger.setAttribute('aria-expanded', 'true');
  const r = trigger.getBoundingClientRect(), mw = m.offsetWidth, mh = m.offsetHeight;
  let left = r.right - mw;
  if (left < 8) left = Math.min(r.left, innerWidth - mw - 8);
  let top = r.bottom + 4;
  if (top + mh > innerHeight - 8) top = Math.max(8, r.top - mh - 4);
  m.style.left = left + 'px';
  m.style.top = top + 'px';
  kitOpenMenu = {menu: m, trigger};
  const search = m.querySelector('[data-menu-search]');
  if (search) { search.value = ''; search.dispatchEvent(new Event('input', {bubbles: true})); search.focus(); return; }
  const first = m.querySelector('button:not([disabled])');
  if (first) first.focus();
}
/* true while a menu or a modal surface is open: the render loop must not rebuild the DOM under it */
function uiBusy() {
  return !!kitOpenMenu || !!document.querySelector('.palette-scrim, dialog[open]');
}
/* A button that cannot be used now (aria-disabled, from btn({disabled})) is not dead: the click says why and does nothing else.
   It runs first (capture) so no handler of the app sees the click. */
document.addEventListener('click', e => {
  const el = e.target.closest && e.target.closest('[aria-disabled="true"]');
  if (!el) return;
  e.preventDefault();
  e.stopImmediatePropagation();
  if (el.closest('.menu') && typeof kitMenuClose === 'function') kitMenuClose();
  if (typeof toast === 'function') toast(el.dataset.why || el.getAttribute('title') || 'Not available right now.', null, {bad: false});
}, true);
document.addEventListener('click', e => {
  const trig = e.target.closest && e.target.closest('[data-menu]');
  if (trig) {
    e.preventDefault();
    e.stopPropagation();
    if (kitOpenMenu && kitOpenMenu.trigger === trig) kitMenuClose(); else kitMenuOpen(trig);
    return;
  }
  if (kitOpenMenu) {
    const inMenu = kitOpenMenu.menu.contains(e.target);
    if (!inMenu) kitMenuClose();
    else if (e.target.closest('button')) setTimeout(() => kitMenuClose(), 0);   // let the app's delegate run the item first
  }
}, true);
document.addEventListener('keydown', e => {
  if (!kitOpenMenu) return;
  const items = [...kitOpenMenu.menu.querySelectorAll('button:not([disabled])')].filter(b => b.offsetParent !== null);       // not the filtered-out or the collapsed
  if (document.activeElement && document.activeElement.matches('[data-menu-search]') && ['Home', 'End', 'ArrowUp'].includes(e.key)) { if (e.key === 'ArrowUp') e.preventDefault(); return; }       // the box keeps its own cursor keys
  const i = items.indexOf(document.activeElement);
  if (!items.length && e.key !== 'Escape' && e.key !== 'Tab') return;       // a menu that only says something (a legend): no items to move between
  if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); kitMenuClose(true); }
  else if (e.key === 'ArrowDown') { e.preventDefault(); (items[i + 1] || items[0]).focus(); }
  else if (e.key === 'ArrowUp') { e.preventDefault(); (items[i - 1] || items[items.length - 1]).focus(); }
  else if (e.key === 'Home') { e.preventDefault(); items[0] && items[0].focus(); }
  else if (e.key === 'End') { e.preventDefault(); items[items.length - 1] && items[items.length - 1].focus(); }
  else if (e.key === 'Tab') kitMenuClose();
}, true);
addEventListener('resize', () => kitMenuClose());
/* a label the width cut short says its own words on hover; one that is whole has no tooltip of its own words */
document.addEventListener('mouseover', e => {
  const c = e.target.closest && e.target.closest('.pv-status .pv-chip');
  if (!c || c.dataset.naTip) return;
  const s = [...c.children].find(x => !x.matches('.pv-dot, .pv-chev'));
  if (s && s.scrollWidth > s.clientWidth + 1 && !c.title) { c.title = s.textContent; c.dataset.naTip = '1'; }
});
addEventListener('scroll', e => { if (kitOpenMenu && !kitOpenMenu.menu.contains(e.target)) kitMenuClose(); }, true);

/* ---------- theme: 'system' | 'light' | 'dark' (the <head> bootstrap applies it before first paint) ---------- */
const THEME_KEY = 'pcb_advisor_theme';
function getThemePref() {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === 'light' || v === 'dark' ? v : 'system';
  } catch (e) {
    return 'system';
  }
}
function setThemePref(v) {
  try {
    if (v === 'light' || v === 'dark') localStorage.setItem(THEME_KEY, v);
    else localStorage.removeItem(THEME_KEY);
  } catch (e) {
    /* storage blocked: the choice lasts for this page only */
  }
  applyTheme(v);
}
function applyTheme(v) {
  const root = document.documentElement;
  if (v === 'light' || v === 'dark') root.dataset.theme = v;
  else delete root.dataset.theme;
}
