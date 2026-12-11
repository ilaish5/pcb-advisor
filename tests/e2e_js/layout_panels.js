// W17: the open chip panel and the open Findings body float over the drawing; the drawing keeps its size.
// usage: node layout_panels.js <url> [shotdir]. A synthetic Layout page (drawing routed in, 25 warnings of mixed kinds, 20 findings).
const { chromium } = require('playwright');
const url = process.argv[2], shots = process.argv[3];
const SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 60" data-copper-layers="2"><rect x="1" y="1" width="98" height="58" fill="#123" stroke="#fff"/></svg>';
const KINDS = ['requirement', 'decap_distance', 'regression', 'other', 'holes'];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  for (const [w, h] of [[1600, 1000], [1366, 768]]) {
    const pg = await b.newPage({ viewport: { width: w, height: h } });
    const errs = [];
    pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 500)));
    await pg.route('**/api/preview/pcb.svg*', r => r.fulfill({ status: 200, contentType: 'image/svg+xml', body: SVG }));
    await pg.route('**/api/state*', async r => {
      const res = await r.fetch();
      let j; try { j = await res.json(); } catch (e) { return r.fulfill({ response: res }); }
      j.ledger = { counts: { open: 20 }, items: Array.from({ length: 20 }, (_, i) => ({ id: 'F' + i, page: 'pcb', state: 'open', kind: 'placement', title: 'Finding ' + i + ' ' + 'long text '.repeat(6), says: 'x' })) };
      return r.fulfill({ response: res, json: j });
    });
    await pg.goto(url);
    await pg.waitForFunction(() => typeof S !== 'undefined' && !!S, null, { timeout: 15000 });
    await pg.evaluate(() => { go('workspace', 'pcb'); });
    await pg.waitForSelector('.pv[data-pv="pcb"] svg', { timeout: 15000 });
    await pg.evaluate((KINDS) => {
      const items = [];
      for (let i = 0; i < 25; i++) items.push({ kind: KINDS[i % KINDS.length], text: (i % KINDS.length === 0 ? 'placement error: ' : '') + 'warning number ' + i + ' ' + 'words '.repeat(i % 7) });
      pvNote.pcb = { kind: 'warn', text: 'Altium: 12 parts placed, saved and checked against the netlist', warnings: items.map(x => x.text), items, step: 'place', at: Date.now() };
      pvChipOpen.pcb = '';
      renderCenter(true);
    }, KINDS);
    await pg.waitForSelector('[data-act="pv-chip"][data-k="pcb:step"]', { timeout: 5000 });
    const tag = w + 'x' + h;
    const m = () => pg.evaluate(() => {
      const r = e => { const x = e && e.getBoundingClientRect(); return x ? { t: x.top, b: x.bottom, h: x.height } : null; };
      const pv = document.querySelector('.pv[data-pv="pcb"]'), st = pv.querySelector('.pv-stage'), svg = pv.querySelector('.pv-canvas svg');
      const panel = pv.querySelector('.pv-status-panel:not([hidden])'), chip = pv.querySelector('[data-act="pv-chip"][data-k="pcb:step"]');
      const c = r(chip), hit = c && document.elementFromPoint((chip.getBoundingClientRect().left + chip.getBoundingClientRect().right) / 2, (c.t + c.b) / 2);
      return { pv: r(pv), stage: r(st), svg: r(svg), panel: r(panel), chipVisible: !!c && c.h > 0, chipHit: !!hit && (hit === chip || chip.contains(hit)),
        open: chip.getAttribute('aria-expanded'), groups: pv.querySelectorAll('.pv-status-panel details.pv-wg').length,
        openGroups: pv.querySelectorAll('.pv-status-panel details.pv-wg[open]').length, label: chip.textContent.trim() };
    });
    const closed = await m();
    if (closed.open !== 'false') problems.push(tag + ': a chip with no requirement-free answer must start closed unless a requirement is unmet: ' + closed.open);
    // the answer has requirement items, so pvFinish would open it; here the chip is closed by hand (pvChipOpen ''), then clicked
    if (shots) await pg.screenshot({ path: `${shots}/${tag}-closed.png` });
    await pg.click('[data-act="pv-chip"][data-k="pcb:step"]');
    const open = await m();
    if (shots) await pg.screenshot({ path: `${shots}/${tag}-open.png` });
    if (open.open !== 'true' || !open.panel) problems.push(tag + ': the chip did not open its panel');
    else {
      if (Math.abs(open.svg.h - closed.svg.h) > 1) problems.push(`${tag}: drawing height changed ${closed.svg.h} -> ${open.svg.h} with the panel open`);
      if (Math.abs(open.stage.h - closed.stage.h) > 1) problems.push(`${tag}: stage height changed ${closed.stage.h} -> ${open.stage.h}`);
      if (open.svg.h < 0.75 * open.pv.h) problems.push(`${tag}: drawing ${open.svg.h} < 75% of .pv ${open.pv.h}`);
      if (open.panel.h > open.stage.h * 0.5 + 1) problems.push(`${tag}: panel ${open.panel.h} > 50% of the stage ${open.stage.h}`);
      if (!open.chipVisible || !open.chipHit) problems.push(tag + ': the chip is covered or hidden while the panel is open');
      if (open.groups !== 4 || open.openGroups !== 1) problems.push(`${tag}: groups ${open.groups}, open ${open.openGroups} (want 4 and 1)`);
      if (!/^Place: 25 warnings \(\d+ need you\)$/.test(open.label)) problems.push(tag + ': chip label ' + open.label);
    }
    // a click on the drawing does not close it
    await pg.mouse.click(w / 2, h / 2 - 60);
    const afterDraw = await m();
    if (afterDraw.open !== 'true') problems.push(tag + ': a click on the drawing closed the panel');
    // the close button in the panel
    await pg.click('.pv-status-panel:not([hidden]) .pv-panel-x');
    if ((await m()).open !== 'false') problems.push(tag + ': the x button did not close the panel');
    // Esc closes it, from anywhere
    await pg.click('[data-act="pv-chip"][data-k="pcb:step"]');
    await pg.mouse.click(w / 2, h / 2 - 60);
    await pg.keyboard.press('Escape');
    if ((await m()).open !== 'false') problems.push(tag + ': Escape did not close the panel');
    // the Findings body floats too
    const dock = await pg.$('.pv-fd');
    if (!dock) problems.push(tag + ': no Findings dock');
    else {
      await pg.click('.pv-fd-bar');
      const f = await pg.evaluate(() => {
        const pv = document.querySelector('.pv[data-pv="pcb"]'), st = pv.querySelector('.pv-stage'), svg = pv.querySelector('.pv-canvas svg'), body = pv.querySelector('.pv-fd-body');
        const bar = pv.querySelector('.pv-fd-bar'), rb = bar.getBoundingClientRect(), rs = st.getBoundingClientRect();
        return { stage: rs.height, svg: svg.getBoundingClientRect().height, body: body.getBoundingClientRect().height, pv: pv.getBoundingClientRect().height,
          barVisible: rb.height > 0 && rb.bottom <= innerHeight, hidden: body.hidden, over: body.getBoundingClientRect().bottom <= rb.top + 2 && body.getBoundingClientRect().top >= rs.top - 1 };
      });
      if (f.hidden) problems.push(tag + ': the Findings body did not open');
      else {
        if (Math.abs(f.svg - closed.svg.h) > 1) problems.push(`${tag}: drawing height ${closed.svg.h} -> ${f.svg} with the Findings body open`);
        if (f.body > f.stage * 0.5 + 1) problems.push(`${tag}: Findings body ${f.body} > 50% of the stage ${f.stage}`);
        if (!f.barVisible) problems.push(tag + ': the Findings bar is not visible while open');
        if (!f.over) problems.push(tag + ': the Findings body does not sit over the bottom edge of the drawing');
      }
      // full-height mode still works: the drawing steps aside and the list takes the pane
      await pg.click('.pv-fd-full');
      const full = await pg.evaluate(() => { const pv = document.querySelector('.pv[data-pv="pcb"]'); const st = pv.querySelector('.pv-stage'), body = pv.querySelector('.pv-fd-body');
        return { stage: getComputedStyle(st).display, body: body.getBoundingClientRect().height, pv: pv.getBoundingClientRect().height }; });
      if (full.stage !== 'none' || full.body < 0.4 * full.pv) problems.push(`${tag}: full-height Findings broke: stage ${full.stage}, body ${full.body} of ${full.pv}`);
      await pg.click('.pv-fd-full');
    }
    // the REAL pvFinish decides whether the chip opens by itself: only a requirement-kind item opens it (refresh stubbed, no server round trip)
    if (w === 1600) {
      const finish = (items, openBefore) => pg.evaluate(async ([items, openBefore]) => {
        window.refresh = async () => {}; window.loadAltium = () => {};
        pvChipOpen.pcb = openBefore ? 'pcb:step' : '';
        await pvFinish('place', { summary: '12 parts placed', warnings: items.map(i => i.text), warning_items: items }, false);
        const chip = document.querySelector('.pv[data-pv="pcb"] [data-act="pv-chip"][data-k="pcb:step"]');
        const groups = [...document.querySelectorAll('.pv[data-pv="pcb"] .pv-status-panel details.pv-wg')];
        return { expanded: chip && chip.getAttribute('aria-expanded'), state: pvChipOpen.pcb, open: groups.filter(g => g.open).map(g => g.dataset.pvk) };
      }, [items, openBefore]);
      const none = await finish([{ kind: 'decap_distance', text: 'C1 far' }, { kind: 'other', text: 'note' }, { kind: 'holes', text: 'holes' }], true);
      if (none.state === 'pcb:step' || none.expanded !== 'false') problems.push(tag + ': no requirement item, yet the chip stayed open: ' + JSON.stringify(none));
      const need = await finish([{ kind: 'other', text: 'note' }, { kind: 'requirement', text: 'placement error: C1 far' }, { kind: 'decap_distance', text: 'C2 far' }], false);
      if (need.expanded !== 'true' || need.state !== 'pcb:step') problems.push(tag + ': a requirement item did not open the chip: ' + JSON.stringify(need));
      if (need.open.length !== 1 || !need.open[0].endsWith(':wg:requirement')) problems.push(tag + ': after pvFinish the open groups are ' + JSON.stringify(need.open));
    }
    if (errs.length) problems.push(tag + ': page errors: ' + errs.join(' | '));
    await pg.close();
  }
  await b.close();
  if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
  console.log('ok');
})();
