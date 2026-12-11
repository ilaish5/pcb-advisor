// S1: the one Now in the header's fixed slot, on Idea, BOM and Layout, at 1600x1000 and 1366x768.
// usage: node s1_now.js <url>. The server's state gets a synthetic `now` list (a long first item, three more).
const { chromium } = require('playwright');
const url = process.argv[2];
const NOW = [
  { id: 'idea:changed', what: 'Idea changed after you confirmed it: re-confirm it, then look at the parts, the schematic and the layout again', why: 'Re-confirming re-reads the board size and the layer count; nothing else is redone.', page: 'idea', act: 'go:idea', blocks: false, tone: 'warn' },
  { id: 'bom:proposals', what: '2 proposed parts waiting for your approval', why: 'Approve or dismiss them on the BOM page', page: 'bom', act: 'go:bom', blocks: false, tone: 'warn' },
  { id: 'bom:pins', what: "3 parts' pins to check", why: 'Confirm them against the datasheet', page: 'bom', act: 'go:bom', blocks: false, tone: 'warn' },
  { id: 'stage:pcb', what: 'Place parts', why: 'Parts not placed yet', page: 'pcb', act: 'go:pcb', blocks: false, tone: '' },
];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  for (const [w, h] of [[1600, 1000], [1366, 768]]) {
    const pg = await b.newPage({ viewport: { width: w, height: h } });
    const errs = [];
    pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 400)));
    await pg.route('**/api/state*', async r => {
      const res = await r.fetch();
      let j; try { j = await res.json(); } catch (e) { return r.fulfill({ response: res }); }
      j.now = NOW;
      return r.fulfill({ response: res, json: j });
    });
    await pg.goto(url);
    await pg.waitForFunction(() => typeof S !== 'undefined' && !!S && Array.isArray(S.now) && S.now.length === 4, null, { timeout: 15000 });
    for (const page of ['idea', 'bom', 'pcb']) {
      const tag = `${w}x${h} ${page}`;
      await pg.evaluate(p => { go('workspace', p); }, page);
      await pg.waitForSelector('.vh .vh-now', { timeout: 10000 });
      await pg.waitForTimeout(300);
      const m = await pg.evaluate(() => {
        const r = e => { const x = e && e.getBoundingClientRect(); return x ? { l: x.left, r: x.right, t: x.top, b: x.bottom, w: x.width, h: x.height } : null; };
        const vh = document.querySelector('.vh'), now = document.querySelector('.vh .vh-now'), t = now.querySelector('.vh-now-t'), more = now.querySelector('.vh-now-more .btn, .vh-now-more button');
        const st = document.querySelector('.pv-stage');
        return { vh: r(vh), now: r(now), t: r(t), more: r(more), moreText: more ? more.textContent.trim() : '', title: t.getAttribute('title'), cut: t.scrollWidth > t.clientWidth,
          text: t.textContent, count: document.querySelectorAll('.vh .vh-now').length, stage: r(st), vw: innerWidth };
      });
      if (m.count !== 1) problems.push(`${tag}: ${m.count} Now items in the header`);
      if (!m.now || m.now.r > m.vw || m.now.l < 0) problems.push(`${tag}: the item is outside the window ${JSON.stringify(m.now)}`);
      if (!m.cut && m.text.length > 60) problems.push(`${tag}: a long item is not truncated`);
      if (!m.title || !m.title.includes(NOW[0].why.slice(0, 20))) problems.push(`${tag}: no full tooltip: ${m.title}`);
      if (!m.more || m.more.w <= 0 || m.more.r > m.vw) problems.push(`${tag}: "+N more" is not visible`);
      if (m.moreText !== (page === 'pcb' ? '+2 more' : '+3 more')) problems.push(`${tag}: more says "${m.moreText}"`);
      if (m.now && m.vh && m.now.h > 31) problems.push(`${tag}: the item is ${m.now.h}px high`);
      // the header and the stage keep their size without the item
      {
        if (page === 'pcb' && !m.stage) problems.push(`${tag}: no .pv-stage`);
        else {
          await pg.addStyleTag({ content: '.vh-now{display:none !important}' });
          await pg.waitForTimeout(150);
          const m2 = await pg.evaluate(() => { const st = document.querySelector('.pv-stage'), s = st ? st.getBoundingClientRect() : { height: 0 }, v = document.querySelector('.vh').getBoundingClientRect(); return { sh: s.height, vh: v.height }; });
          if (m.stage && Math.abs(m2.sh - m.stage.h) > 1) problems.push(`${tag}: .pv-stage height ${m2.sh} without the item, ${m.stage.h} with it`);
          if (Math.abs(m2.vh - m.vh.h) > 1) problems.push(`${tag}: header height ${m2.vh} without the item, ${m.vh.h} with it`);
          await pg.evaluate(() => { document.querySelectorAll('style').forEach(s => { if (s.textContent.includes('.vh-now{display:none !important}')) s.remove(); }); });
        }
      }
      // the list opens and an item goes to its page
      await pg.click('.vh-now-more [data-menu]');
      const items = await pg.$$eval('.vh-now-more .menu button', bs => bs.map(x => x.textContent.trim()));
      if (items.length !== (page === 'pcb' ? 2 : 3)) problems.push(`${tag}: the list has ${items.length} items`);
      await pg.keyboard.press('Escape');
    }
    if (errs.length) problems.push(`${w}x${h}: page errors ${errs.join(' | ')}`);
    await pg.close();
  }
  await b.close();
  if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
  console.log('ok');
})();
