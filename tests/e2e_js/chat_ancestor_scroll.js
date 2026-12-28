// No ancestor of the chat thread (other than the thread's own scroller) may ever be scrolled: element.focus() and scrollIntoView() scroll overflow:hidden
// ancestors, which leaves the chat pane blank or squeezed to its top. Forces the chat content taller than its pane, then runs the focus/scroll paths.
// usage: node chat_ancestor_scroll.js <url>
const { chromium } = require('playwright');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  for (const [w, h] of [[1280, 800], [900, 700], [1280, 420]]) {
    const pg = await b.newPage({ viewport: { width: w, height: h } });
    await pg.goto(url);
    await pg.waitForSelector('#input', { state: 'attached', timeout: 15000 });
    await pg.waitForFunction(() => typeof S !== 'undefined' && !!S, null, { timeout: 15000 });
    if (!(await pg.isVisible('#input'))) await pg.click('[data-act="toggle-chat"]');
    await pg.waitForSelector('#input', { timeout: 15000 });
    const anc = () => pg.evaluate(() => {
      const out = []; let e = document.querySelector('#chat-thread').parentElement;
      for (; e; e = e.parentElement) if (e.id !== 'msgs' && (e.scrollTop || e.scrollLeft)) out.push((e.id || e.className || e.tagName) + ':' + e.scrollTop + ',' + e.scrollLeft);
      const c = document.querySelector('.chat'), r = c.getBoundingClientRect(), hd = document.querySelector('.chat-h').getBoundingClientRect();
      if (hd.top < r.top - 1) out.push('header scrolled out of the pane');
      return out;
    });
    const check = async (what) => { const a = await anc(); if (a.length) problems.push(w + 'x' + h + ' ' + what + ': scrolled ancestors ' + a.join(' ')); };
    // make the pane's content taller than the pane: a tall answer, a tall composer text and a tall card in the thread
    await pg.evaluate(() => {
      const t = document.querySelector('#chat-thread');
      const d = document.createElement('div'); d.className = 'msg'; d.id = 'tall-probe'; d.style.cssText = 'height:3000px;flex:none'; t.appendChild(d);
      const s = document.querySelector('#msgs'); s.style.minHeight = (innerHeight + 400) + 'px';     // a child that refuses to shrink: the pane overflows
    });
    await pg.fill('#input', 'line\n'.repeat(30));
    await pg.evaluate(() => document.querySelector('#input').blur());
    await pg.focus('#input'); await check('focus input');
    await pg.evaluate(() => { document.querySelector('#input').blur(); document.querySelector('#input').focus(); }); await check('focus() from script');
    await pg.evaluate(() => { const e = document.querySelector('#tall-probe'); e.scrollIntoView({ block: 'center' }); }); await check('scrollIntoView on a thread child');
    await pg.keyboard.press('Control+j'); await pg.keyboard.press('Control+j'); await check('toggle chat twice');
    if (await pg.$('[data-act="convs"]')) { await pg.click('[data-act="convs"]'); await check('open conversations'); await pg.keyboard.press('Escape'); await check('close conversations'); }
    await pg.fill('#input', 'hello'); await pg.keyboard.press('Enter'); await pg.waitForTimeout(2500); await check('send');
    if (await pg.isVisible('#chat-jump')) { await pg.click('#chat-jump'); await check('jump to latest'); }
    await pg.close();
  }
  await b.close();
  console.log(JSON.stringify({ problems }));
  process.exit(problems.length ? 1 : 0);
})();
