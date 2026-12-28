// NEW-1: a project must open whatever page was remembered for it (a non-stage page, an unknown name) and on ?page= of each page.
// usage: node nonstage_reload.js <url>. Exit 1 with the list of problems.
const { chromium } = require('playwright');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  const pg = await b.newPage({ viewport: { width: 1366, height: 768 } });
  const errs = [];
  pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 300)));
  await pg.goto(url);
  await pg.waitForFunction(() => typeof S !== 'undefined' && !!S && typeof PROJECT === 'string', null, { timeout: 15000 });
  const project = await pg.evaluate(() => PROJECT);
  const pages = await pg.evaluate(() => Object.keys(PAGE_TITLES));
  const cases = [...pages.map(p => ['saved', 'page:' + p]), ['saved', 'stage:rules'], ['saved', 'stage:bom'], ['saved', 'page:nosuchpage'], ['saved', 'stage:nosuchstage'], ['saved', 'garbage'],
    ...pages.map(p => ['query', p])];
  for (const [how, ref] of cases) {
    errs.length = 0;
    if (how === 'saved') {
      await pg.evaluate(([k, v]) => localStorage.setItem(k, v), ['pcb_advisor_main:' + project, ref]);
      await pg.goto(url);
    } else {
      await pg.goto(url + (url.includes('?') ? '&' : '?') + 'page=' + encodeURIComponent(ref));
    }
    await pg.waitForTimeout(1200);
    const r = await pg.evaluate(() => ({ failed: /could not be opened/.test(document.body.innerText), main: typeof mainItem !== 'undefined' && mainItem ? mainItem.id || mainItem.kind : null,
      saved: localStorage.getItem('pcb_advisor_main:' + PROJECT) }));
    if (r.failed) problems.push(`${how} ${ref}: "could not be opened"`);
    if (!r.main) problems.push(`${how} ${ref}: no main sheet`);
    const want = how === 'query' ? 'page:' + ref : /^(page:(sources|skills|settings)|stage:(rules|bom))$/.test(ref) ? ref : null;
    if (want && r.main !== want) problems.push(`${how} ${ref}: reopened on ${r.main}, not the remembered ${want}`);
    if (errs.length) problems.push(`${how} ${ref}: page errors: ${errs.join(' | ')}`);
  }
  // the class: a page whose drawing throws must not lock the project out; it opens the default page and forgets the remembered one
  {
    const p2 = await b.newPage({ viewport: { width: 1366, height: 768 } });
    await p2.route('**/js/views/pages.js*', async r => {
      const res = await r.fetch();
      return r.fulfill({ response: res, body: (await res.text()) + "\nsourcesHTML = function () { throw new Error('injected render error'); };\n" });
    });
    await p2.goto(url);
    await p2.waitForFunction(() => typeof PROJECT === 'string', null, { timeout: 15000 });
    await p2.evaluate(([k]) => localStorage.setItem(k, 'page:sources'), ['pcb_advisor_main:' + project]);
    await p2.goto(url);
    await p2.waitForTimeout(1500);
    const r = await p2.evaluate(() => ({ failed: /could not be opened/.test(document.body.innerText), main: typeof mainItem !== 'undefined' && mainItem ? mainItem.id : null,
      saved: localStorage.getItem('pcb_advisor_main:' + PROJECT) }));
    if (r.failed) problems.push('injected render error on Sources: "could not be opened"');
    if (!r.main || r.main === 'page:sources') problems.push(`injected render error: main sheet is ${r.main}, not the default page`);
    if (r.saved === 'page:sources') problems.push('injected render error: the broken page is still remembered');
    await p2.close();
  }
  await b.close();
  if (problems.length) { console.log(problems.join('\n')); process.exit(1); }
  console.log('ok', cases.length);
})().catch(e => { console.log(String(e.stack || e)); process.exit(1); });
