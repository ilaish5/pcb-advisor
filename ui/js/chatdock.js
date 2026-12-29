/* The chat inside a window. A window that covers the page (the pin plan, Confirm pins, a model preview, a Gerber preview) is a modal <dialog>:
   the chat column behind it cannot be reached. So such a window gets a small round button at its side, and a click brings THE chat (the same
   element, conversation and draft, not a second one) into the window, beside what it shows. Closing the window puts it back in its column.
   A window calls chatDock(dlg, {read, changed}) right after showModal():
     read()     what is on it now: {title, part, text}; sent with each message, so "this" and "here" mean what the student sees
     changed()  optional: the project changed while the window is open (a card was approved in the chat): draw it again
   A window that draws itself again uses dlgPaint(), never dlg.innerHTML, which would throw the chat away.
   Small questions (askConfirm, askPick, ...) have no button: they are one click. */
const dock = {dlg: null, opts: null, open: false, bubble: null, seen: 0, key: '', fromChat: false};

function dlgPaint(dlg, html) {
  [...dlg.childNodes].forEach(n => { if (n !== chatPane && n !== dock.bubble) n.remove(); });
  dlg.insertAdjacentHTML('afterbegin', html);
  if (dock.open && dock.dlg === dlg) renderChatChip();       // another pin or page: the chat says what it is about now
}
/* the window that has the chat button, while it is the one on top (a question asked over it blocks its chat too) */
function dockHost() {
  if (!dock.dlg || !dock.dlg.open) return null;
  return [...document.querySelectorAll('dialog[open]')].pop() === dock.dlg ? dock.dlg : null;
}
function dockKey() { return S ? JSON.stringify([S.bom, S.sheets, S.pin_decisions]) : ''; }

function chatDock(dlg, opts) {
  dockEnd();
  const b = document.createElement('button');
  b.type = 'button';
  b.className = 'chat-bubble';
  b.title = 'Ask the agent about this screen (Ctrl J)';
  b.setAttribute('aria-label', b.title);
  b.dataset.act = 'toggle-chat';
  b.innerHTML = icon('chat') + '<span class="chat-bubble-dot" aria-hidden="true"></span>';
  Object.assign(dock, {dlg, opts: opts || {}, open: false, bubble: b, seen: S.chat.length, key: dockKey()});
  dlg.classList.add('has-chat');
  dlg.appendChild(b);
  dlg.addEventListener('close', () => { if (dock.dlg === dlg) dockEnd(); }, {capture: true});      // before the window's own handler, which removes it with everything inside
  dockSync();
}
/* the chat element moves; where the student was in the thread stays */
function dockMove(put) {
  const m = $('#msgs'), top = m ? m.scrollTop : 0, end = chatAtEnd;
  put();
  if (m) m.scrollTop = end ? m.scrollHeight : top;
  chatAtEnd = end;
}
function dockOpen(on) {
  if (!dock.dlg || dock.open === on) return;
  dock.open = on;
  dock.seen = S.chat.length;
  if (on) dockMove(() => { chatPane.classList.add('docked'); dock.dlg.appendChild(chatPane); });
  else dockHome();
  dock.dlg.classList.toggle('chat-in', on);
  renderChat(true);
  dockSync();
  const to = on ? $('#input') : dock.bubble;
  if (to) to.focus({preventScroll: true});
}
function dockHome() {
  dockMove(() => { chatPane.classList.remove('docked'); $('#app').insertBefore(chatPane, $('#app > .chat-tab')); });
}
function dockEnd() {
  if (!dock.dlg) return;
  if (dock.open) dockHome();
  dock.dlg.classList.remove('has-chat', 'chat-in');
  if (dock.bubble) dock.bubble.remove();
  Object.assign(dock, {dlg: null, opts: null, open: false, bubble: null});
  if (S) renderChatChip();
}
/* the button says when the agent works and when an answer waits */
function dockSync() {
  const b = dock.bubble;
  if (!b || !S) return;
  if (dock.open) dock.seen = S.chat.length;
  b.classList.toggle('busy', pending);
  b.classList.toggle('new', !pending && S.chat.length > dock.seen && S.chat.at(-1).role === 'agent');
}
/* core.js render() does not draw the page under an open window; the chat in the window and the window's own data still follow the project */
function dockRender(force) {
  if (!dock.dlg) return;
  if (dock.open) renderChat(force);
  dockSync();
  const k = dockKey();
  if (k !== dock.key) { dock.key = k; if (dock.opts.changed) dock.opts.changed(); }
}
/* a link in the chat that shows something on the page (a part, a file, Settings): the window gives way to it */
function dockLeave() {
  const dlg = dock.dlg;
  if (!dlg || !dock.open || !dock.fromChat) return;
  dockEnd();
  dlg.close('cancel');
}
document.addEventListener('click', e => { dock.fromChat = !!(e.target.closest && e.target.closest('.chat')); }, true);
chatPane.addEventListener('keydown', e => {      // Escape in the chat closes the chat, not the window with it
  if (e.key !== 'Escape' || !dock.open || convsOpen || e.isComposing) return;
  e.preventDefault();
  e.stopPropagation();
  dockOpen(false);
});

/* What the student is looking at, for the message being sent: {title, part, text, window}. On a page: its name and what is picked on it. */
function chatScreen() {
  const clip = (t, n) => String(t || '').trim().slice(0, n);
  if (dock.dlg && dock.opts.read) {
    const r = dock.opts.read() || {};
    return {title: clip(r.title, 120), part: clip(r.part, 80), text: clip(r.text, 6000), window: true};
  }
  const title = mainItem ? itemTitle(mainItem) : '';
  if (!title) return null;
  const det = $('#detail'), l = det && !det.hidden && sel ? lineByKey(sel) : null;
  const more = [mainView() === 'sch' && sheetId ? `Sheet ${sheetId}` : '', l && l.refs && l.refs.length ? `Open part: ${l.refs.join(', ')}` : '', sideItem ? `Beside it: ${itemTitle(sideItem)}` : ''];
  return {title: clip(title, 120), part: '', text: clip(more.filter(Boolean).join('\n'), 600)};
}
