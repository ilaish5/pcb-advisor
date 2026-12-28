// boot.js with no project at all: the page is the "Create a project" start, not an error about a missing project and not a 'demo' project
// the student never made; the button opens the New project dialog, and the new project opens.
// usage: node no_project_start.js <url> (the real server on an empty projects folder: tests/e2e_js/no_project_server.py)
const { chromium } = require('playwright');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  const pg = await b.newPage({ viewport: { width: 1280, height: 800 } });
  const errs = [], asked = [];
  pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 500)));
  pg.on('request', r => { if (r.url().includes('/api/state')) asked.push(r.url()); });
  await pg.goto(url);
  await pg.waitForSelector('.boot-start', { timeout: 15000 }).catch(() => {});
  const text = await pg.evaluate(() => document.body.innerText.replace(/\s+/g, ' ').trim());
  if (!/No project yet/.test(text)) problems.push('no start page: ' + text.slice(0, 300));
  if (/could not be opened|There is no project named|demo/i.test(text)) problems.push('an error or a demo project: ' + text.slice(0, 300));
  if (asked.length) problems.push('the page asked for a project state with no project: ' + asked.join(', '));
  const projects = await pg.evaluate(async () => (await (await fetch('/api/projects')).json()).projects.length);
  if (projects !== 0) problems.push('a project was made without the student asking: ' + projects);
  const btn = await pg.$('.boot-start button[data-act="newproj"]');
  if (!btn) problems.push('no Create a project button');
  else {
    await btn.click();
    await pg.waitForSelector('dialog.dlg[open] input[name="v"]', { timeout: 5000 });
    await pg.fill('dialog.dlg[open] input[name="v"]', 'Start Board');
    await Promise.all([pg.waitForURL(/project=Start-Board/, { timeout: 15000 }), pg.click('dialog.dlg[open] button[value="ok"]')]);
    await pg.waitForFunction(() => typeof S !== 'undefined' && !!S && PROJECT === 'Start-Board', null, { timeout: 15000 });
  }
  if (errs.length) problems.push('page errors: ' + errs.join(' | '));
  await b.close();
  if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
  console.log('ok');
})().catch(e => { console.error(e); process.exit(1); });
