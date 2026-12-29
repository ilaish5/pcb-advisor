// E-#8 and the DFM lock, on a fresh project, in a real browser. usage: node e8_now_dfm.js <url>
// (a) BOM proposals waiting: the header's Now names the count ("N proposed parts waiting for your approval"); it is gone once none wait.
// (b) DFM steps 2-4 say they need a Gerber zip while none exists, and are never locked: the student may have exported it by hand.
const { chromium } = require('playwright');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1600, height: 1000 } });
  const problems = [], errs = [];
  pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 300)));
  let waiting = 2, zip = false;
  await pg.route('**/api/state*', async r => {
    const res = await r.fetch();
    let j; try { j = await res.json(); } catch (e) { return r.fulfill({ response: res }); }
    j.now = waiting ? [{ id: 'bom:proposals', what: `${waiting} proposed parts waiting for your approval`, why: 'Approve or dismiss them on the BOM page', page: 'bom', act: 'go:bom', blocks: false, tone: 'warn' }] : [];
    return r.fulfill({ response: res, json: j });
  });
  await pg.route('**/api/jlc/gerber-zip*', async r => {
    if (r.request().method() !== 'GET') return r.continue();
    return r.fulfill({ json: zip ? { exists: true, zip: 'p_gerbers.zip', files: ['a.gtl'], generated: '2026-12-11T10:00:00' } : { exists: false } });
  });
  await pg.goto(url);
  await pg.waitForFunction(() => typeof S !== 'undefined' && !!S && Array.isArray(S.now) && S.now.length === 1, null, { timeout: 15000 });
  await pg.evaluate(() => go('workspace', 'idea'));
  await pg.waitForSelector('.vh .vh-now', { timeout: 10000 });
  const t1 = await pg.textContent('.vh .vh-now-t');
  if (!/^2 proposed parts waiting for your approval$/.test(t1.trim())) problems.push(`(a) the Now item says "${t1}"`);
  waiting = 0;
  await pg.evaluate(() => refresh(true));
  await pg.waitForFunction(() => !document.querySelector('.vh .vh-now'), null, { timeout: 10000 }).catch(() => problems.push('(a) the Now item stays after the proposals are gone'));

  const dfm = async () => {
    await pg.evaluate(() => { dfmZip = null; dfmZipAsked = false; dfmZipTried = undefined; });
    await pg.evaluate(() => go('workspace', 'checks'));
    await pg.waitForSelector('.dfm-steps', { timeout: 10000 });
    await pg.waitForFunction(() => typeof dfmZip !== 'undefined' && dfmZip !== null, null, { timeout: 10000 });
    await pg.waitForTimeout(300);
    return pg.evaluate(() => {
      const steps = [...document.querySelectorAll('.dfm-steps .dfm-step')];
      const off = el => !!el && (el.disabled || el.getAttribute('aria-disabled') === 'true');
      const open = steps[1] && steps[1].querySelector('.dfm-step-h .acts > *'), find = steps[3] && steps[3].querySelector('.dfm-step-h button');
      return { n: steps.length, locks: document.querySelectorAll('.dfm-lock').length, open: off(open), find: off(find), openIsLink: !!open && open.tagName === 'A' };
    });
  };
  zip = false;
  const a = await dfm();
  if (a.n !== 4 || a.locks !== 3 || a.open || a.find || !a.openIsLink) problems.push(`(b) without a zip: ${JSON.stringify(a)}`);
  zip = true;
  await pg.evaluate(() => go('workspace', 'idea'));
  const c = await dfm();
  if (c.locks !== 0 || c.open || c.find || !c.openIsLink) problems.push(`(b) with a zip: ${JSON.stringify(c)}`);
  if (errs.length) problems.push('page errors ' + errs.join(' | '));
  await b.close();
  if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
  console.log('ok');
})();
