// P1: the Download button of each Outputs row (BOM, CPL, Gerber zip) starts a browser download from the REAL export route and a notice
// names the file; a download the server refuses (404) never says "Downloaded". usage: node p_download.js <url>
const { chromium } = require('playwright');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1366, height: 768 }, acceptDownloads: true });
  const names = ['demo_BOM_jlc.csv', 'demo_CPL.csv', 'demo_gerbers.zip'];
  const toastText = () => pg.waitForFunction(() => { const r = document.querySelector('.pv-status .pv-result'); return r && r.textContent; }, null, { timeout: 4000 }).then(h => h.jsonValue()).catch(() => '');
  await pg.goto(url);
  await pg.waitForFunction(() => typeof S !== 'undefined' && !!S, null, { timeout: 15000 });
  await pg.evaluate(() => { go('workspace', 'outputs'); });
  await pg.waitForSelector('.out-tbl tbody tr', { timeout: 15000 });
  const problems = [];
  for (const n of names) {
    await pg.evaluate(() => { document.querySelectorAll('.pv-result').forEach(e => e.remove()); });       // R-#3: a success is a chip of the notice area, not a toast
    const [dl] = await Promise.all([pg.waitForEvent('download', { timeout: 8000 }).catch(() => null),
      pg.click('tr[data-file="' + n + '"] a.out-dl')]);
    if (!dl) { problems.push(n + ': no browser download'); continue; }
    if (dl.suggestedFilename() !== n) problems.push(n + ': saved as ' + dl.suggestedFilename());
    const t = await toastText();
    if (!t.includes('Downloaded ' + n)) problems.push(n + ': notice was "' + t + '"');
  }
  // a file the server does not have: no "Downloaded", a failure that names the file
  await pg.evaluate(() => { document.querySelector('#toast').hidden = true; fileDownload('/api/export/nope.csv?' + q(), 'nope.csv'); });
  await pg.waitForTimeout(1500);
  const bad = await pg.evaluate(() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.textContent; });
  if (/Downloaded/.test(bad)) problems.push('a 404 said Downloaded: ' + bad);
  if (!/Couldn.t download nope\.csv/.test(bad)) problems.push('a 404 gave no failure notice: "' + bad + '"');
  await b.close();
  if (problems.length) { console.log(problems.join('\n')); process.exit(1); }
})();
