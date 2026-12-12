// P3: the DFM page of an unfinished board: the top line names the one next step from Now; a step that is done shows as done;
// the steps on the JLC website say they are outside the app. usage: node p_dfm.js <url>
const { chromium } = require('playwright');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1366, height: 768 } });
  const problems = [], errs = [];
  pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 300)));
  let unfinished = true, zip = true, held = true, zipMissing = [];
  await pg.route('**/api/state*', async r => {
    const res = await r.fetch();
    let j; try { j = await res.json(); } catch (e) { return r.fulfill({ response: res }); }
    j.now = [{ id: 'pcb:route', what: 'Route the 3 open nets', why: 'x', page: 'pcb', act: 'go:pcb', blocks: true, tone: 'warn' }];
    j.stages = (j.stages || []).filter(s => s.id !== 'outputs').concat([{ id: 'outputs', gate: unfinished && held ? { blocked: true, why: 'Not made yet: 3 nets are not routed', page: 'pcb' } : { blocked: false },
      board_open: unfinished ? '3 net(s) not routed yet' : '', board_open_kind: unfinished ? 'unfinished' : '' }]);
    return r.fulfill({ response: res, json: j });
  });
  await pg.route('**/api/jlc/gerber-zip*', async r => {
    if (r.request().method() !== 'GET') return r.continue();
    return r.fulfill({ json: zip ? { exists: true, zip: 'p_gerbers.zip', files: [{ name: 'a.gtl' }], generated: '2026-12-11T10:00:00', missing: zipMissing } : { exists: false } });
  });
  await pg.goto(url);
  await pg.waitForFunction(() => typeof S !== 'undefined' && !!S && Array.isArray(S.now) && S.now.length === 1, null, { timeout: 15000 });
  const look = async () => {
    await pg.evaluate(() => { dfmZip = null; dfmZipAsked = false; dfmZipTried = undefined; });
    await pg.evaluate(() => go('workspace', 'checks'));
    await pg.waitForSelector('.dfm-steps', { timeout: 10000 });
    await pg.waitForFunction(() => typeof dfmZip !== 'undefined' && dfmZip !== null, null, { timeout: 10000 });
    await pg.waitForTimeout(300);
    return pg.evaluate(() => ({
      lead: (document.querySelector('.dfm-lead') || {}).textContent || '',
      steps: [...document.querySelectorAll('.dfm-steps .dfm-step')].map(s => ({ done: s.classList.contains('done'), outside: /outside the app|on the JLC website/i.test(s.querySelector('.dfm-step-h').textContent), text: s.querySelector('.dfm-step-h').textContent })),
    }));
  };
  const a = await look();
  if (a.lead.trim() !== 'Nothing more here until the board is finished: Route the 3 open nets') problems.push('top line: "' + a.lead + '"');
  if (!a.steps[0].done) problems.push('the zip exists but step 1 is not shown as done: ' + a.steps[0].text);
  if (a.steps[1].done || a.steps[2].done) problems.push('a JLC step shown as done');
  if (!a.steps[1].outside || !a.steps[2].outside) problems.push('steps 2-3 are not marked as outside the app');
  if (a.steps[0].outside || (a.steps[3] && a.steps[3].outside)) problems.push('an in-app step is marked outside');
  // a zip that lacks a required layer is not "done"
  zipMissing = [{ layer: 'Top copper', ext: 'GTL', level: 'problem', why: 'missing' }];
  const m = await look();
  if (m.steps[0].done) problems.push('step 1 is done although a required layer is missing');
  zipMissing = [];
  // unfinished but not held (Make anyway, or a zip from before): the page must not say there is nothing to do
  held = false;
  await pg.evaluate(() => go('workspace', 'idea'));
  await pg.evaluate(() => refresh(true));
  const h = await look();
  if (/Nothing more here/.test(h.lead)) problems.push('not held, yet the top line says nothing more here: ' + h.lead);
  if (!/not finished.*Route the 3 open nets.*rejected by JLC/i.test(h.lead)) problems.push('not held: top line is "' + h.lead + '"');
  unfinished = false; zip = false;
  await pg.evaluate(() => go('workspace', 'idea'));
  await pg.evaluate(() => refresh(true));
  const c = await look();
  if (/Nothing more here/.test(c.lead)) problems.push('finished board still says nothing more here');
  if (c.steps[0].done) problems.push('no zip but step 1 is done');
  if (errs.length) problems.push('page errors ' + errs.join(' | '));
  await b.close();
  if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
  console.log('ok');
})();
