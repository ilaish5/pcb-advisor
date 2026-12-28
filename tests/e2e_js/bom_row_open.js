// C8 / C9: a BOM row opens the part panel only from its Ref button (or Enter / Space on the focused row), never from a click elsewhere on the row;
// a pin tag that asks for a click says its short reason in the row, and a state that needs nothing now stays quiet.
// usage: node bom_row_open.js <url>. The real UI on the real server; /api/state gets two synthetic BOM lines.
const { chromium } = require('playwright');
const url = process.argv[2];
const LINES = [
  { key: 'L1', refs: ['U1'], value: 'MCU', mpn: 'PART-A', qty: 1, library: 'ok', pins_status: 'not_checked',
    pins_issues: 'no datasheet pin check exists for this kind of part: confirm its pins yourself or accept them' },
  { key: 'L2', refs: ['U2'], value: 'Sensor', mpn: 'PART-B', qty: 1, library: 'ok', pins_status: 'not_checked',
    pins_issues: 'no pin of this part is wired on a sheet yet: its pins were not checked' },
];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  const pg = await b.newPage({ viewport: { width: 1600, height: 1000 } });
  const errs = [];
  pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 500)));
  await pg.route('**/api/state*', async r => {
    const res = await r.fetch();
    let j; try { j = await res.json(); } catch (e) { return r.fulfill({ response: res }); }
    j.bom = LINES;
    j.totals = Object.assign({}, j.totals || {}, { lines: 2, parts: 2, buy: 2, in_stock: 0, checking: 0 });
    j.library = LINES.map(l => ({ line: l.key, status: 'ok', build_status: 'ok', built: true }));
    // L1 waits for a pin decision now; L2 is asked about only once a pin is wired (nothing to do now)
    j.pin_decisions = Object.assign({}, j.pin_decisions || {}, { waiting: { questions: 1, groups: [{ id: 'g1', lines: ['L1'], refs: ['U1'], count: 1 }], later: [{ line: 'L2' }] } });
    return r.fulfill({ response: res, json: j });
  });
  await pg.goto(url);
  await pg.waitForFunction(() => typeof S !== 'undefined' && !!S && Array.isArray(S.bom) && S.bom.length === 2, null, { timeout: 15000 });
  await pg.evaluate(() => { sel = null; go('workspace', 'bom'); });
  await pg.waitForSelector('.bom-view tbody tr[data-key="L1"]', { timeout: 15000 });
  const selNow = () => pg.evaluate(() => sel);

  // C8: a click on the Part cell, the Qty cell and the Status tag opens nothing
  for (const cell of ['td.c-part', 'td.num', 'td.c-st .tag']) {
    try { await pg.click(`.bom-view tbody tr[data-key="L1"] ${cell}`, { timeout: 3000 }); } catch (e) { problems.push(`${cell} could not be clicked (covered by the part panel?)`); break; }
    await pg.waitForTimeout(150);
    if (await selNow()) { problems.push(`a click on ${cell} opened the part panel (sel=${await selNow()})`); break; }
  }
  // the Ref button (with its chevron) opens it
  const refBtn = '.bom-view tbody tr[data-key="L1"] td.bom-ref button[data-act="bom-show-row"]';
  if (!(await pg.$(refBtn))) { await b.close(); console.error(problems.concat('no Ref button in the row').join('\n')); process.exit(1); }
  if (!(await pg.$(refBtn + ' svg'))) problems.push('the Ref button has no chevron');
  await pg.click(refBtn);
  await pg.waitForTimeout(200);
  if ((await selNow()) !== 'L1') problems.push('the Ref button did not open the part panel: sel=' + (await selNow()));
  // Enter on a focused row still opens it
  await pg.evaluate(() => { sel = null; });
  await pg.focus('.bom-view tbody tr[data-key="L2"]');
  await pg.keyboard.press('Enter');
  await pg.waitForTimeout(200);
  if ((await selNow()) !== 'L2') problems.push('Enter on a focused row did not open the part panel: sel=' + (await selNow()));
  await pg.evaluate(() => { sel = null; });
  await pg.focus('.bom-view tbody tr[data-key="L1"]');
  await pg.keyboard.press(' ');
  await pg.waitForTimeout(200);
  if ((await selNow()) !== 'L1') problems.push('Space on a focused row did not open the part panel: sel=' + (await selNow()));

  // C9: the row that asks for a click says why in the row; the row that needs nothing now does not
  const cellText = k => pg.evaluate(k => { const c = document.querySelector(`.bom-view tbody tr[data-key="${k}"] td.c-st`); return c ? c.innerText.replace(/\s+/g, ' ').trim() : ''; }, k);
  const t1 = await cellText('L1'), t2 = await cellText('L2');
  if (!/Pins not checked/.test(t1) || !/no automatic check for this part/.test(t1) || !/Confirm pins/.test(t1)) problems.push('L1 status cell: ' + t1);
  if (/no automatic check|no pin wired yet|Confirm pins/.test(t2)) problems.push('L2 (nothing to do now) is not quiet: ' + t2);
  const whyShown = await pg.evaluate(() => { const e = document.querySelector('.bom-view tbody tr[data-key="L1"] .st-why'); const r = e && e.getBoundingClientRect(); return !!r && r.width > 0 && r.height > 0; });
  if (!whyShown) problems.push('the short reason of L1 is not visible');

  if (errs.length) problems.push('page errors: ' + errs.join(' | '));
  await b.close();
  if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
  console.log('ok');
})().catch(e => { console.error(e); process.exit(1); });
