// Drives a chat turn that streams for ~6 s and checks the thread never blanks. usage: node chat_stream.js <url> [shotdir]
const { chromium } = require('playwright');
const url = process.argv[2], shots = process.argv[3];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  for (const [w, h] of [[1280, 800], [900, 700]]) {
    const pg = await b.newPage({ viewport: { width: w, height: h } });
    const errs = [];
    pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 700)));
    pg.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
    if (w === 1280) await pg.route('**/api/state*', async r => { await new Promise(f => setTimeout(f, 1500)); r.continue(); });      // the project loads late
    await pg.goto(url);
    await pg.waitForSelector('#input', { state: 'attached', timeout: 15000 });
    if (!(await pg.isVisible('#input'))) await pg.click('[data-act="toggle-chat"]');
    await pg.waitForSelector('#input', { timeout: 15000 });
    const snap = () => pg.evaluate(() => {
      const r = e => { const x = e && e.getBoundingClientRect(); return x ? { t: Math.round(x.top), b: Math.round(x.bottom), h: Math.round(x.height), w: Math.round(x.width) } : null; };
      const m = document.querySelector('#msgs'), c = document.querySelector('#input');
      const wk = document.querySelector('.chat-work'), clk = document.querySelector('#chat-clock');
      return {
        msgs: r(m), input: r(c), work: r(wk), clock: clk && clk.textContent,
        kids: document.querySelectorAll('#chat-thread > *').length,
        text: ((m && m.innerText) || '').length, vh: innerHeight,
        retry: !!document.querySelector('#chat-render-retry'),
      };
    });
    await pg.fill('#input', 'explain everything about the board in detail');
    if (w === 1280) {      // Enter before the project has loaded must not start a turn that never ends
      await pg.keyboard.press('Enter');
      if ((await pg.inputValue('#input')) === '' || (await pg.evaluate(() => pending))) problems.push('Enter before the state loaded lost the text or left the chat busy');
    }
    await pg.waitForFunction(() => !!S, null, { timeout: 15000 });
    await pg.keyboard.press('Enter');
    const t0 = Date.now();
    let i = 0, base = null, scrolled = false, sawWork = false;
    while (Date.now() - t0 < 12000) {
      await pg.waitForTimeout(300); i++;
      const s = await snap();
      if (shots) await pg.screenshot({ path: shots + '/' + w + '-' + String(i).padStart(2, '0') + '.png' });
      if (!base && s.input) base = s;
      if (s.work && s.work.h > 0) sawWork = true;
      if (i === 5 && !scrolled) { await pg.evaluate(() => { document.querySelector('#msgs').scrollTop = 0; }); scrolled = true; }
      const tag = w + 'x' + h + ' t' + i + ' ' + JSON.stringify(s);
      if (!s.msgs || s.msgs.h < 100) problems.push(tag + ': thread squeezed or missing');
      if (s.kids === 0 && i > 1) problems.push(tag + ': thread empty');
      if (s.input && s.input.b > s.vh + 2) problems.push(tag + ': composer below the viewport');
      if (s.retry) problems.push(tag + ': render failed, Retry shown');
    }
    if (!sawWork) problems.push(w + ': the Working line was never visible');
    if (errs.length) problems.push(w + ': console errors ' + JSON.stringify(errs.slice(0, 3)));
    await pg.close();
  }
  await b.close();
  console.log(JSON.stringify({ problems }));
  process.exit(problems.length ? 1 : 0);
})();
