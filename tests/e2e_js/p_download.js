// P1: the Download button of each Outputs row (BOM, CPL, Gerber zip) starts a browser download and a notice names the file.
// usage: node p_download.js <url>
const { chromium } = require('playwright');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1366, height: 768 }, acceptDownloads: true });
  const names = ['demo_BOM_jlc.csv', 'demo_CPL.csv', 'demo_gerbers.zip'];
  const now = new Date().toISOString().slice(0, 19);
  await pg.route('**/api/state*', async r => {
    const res = await r.fetch(); let j; try { j = await res.json(); } catch (e) { return r.fulfill({ response: res }); }
    j.exports = names.map(n => ({ name: n, size: 10, modified: now, lineage: { status: 'fresh', reasons: [], tool: 'export_bom', written: now } }));
    return r.fulfill({ response: res, json: j });
  });
  await pg.route('**/api/export/*', r => {
    const n = decodeURIComponent(r.request().url().split('/api/export/')[1].split('?')[0]);
    return r.fulfill({ status: 200, body: 'x', headers: { 'Content-Type': 'application/octet-stream', 'Content-Disposition': 'attachment; filename="' + n + '"' } });
  });
  await pg.goto(url);
  await pg.waitForFunction(() => typeof S !== 'undefined' && !!S, null, { timeout: 15000 });
  await pg.evaluate(() => { go('workspace', 'outputs'); });
  await pg.waitForSelector('.out-tbl tbody tr', { timeout: 15000 });
  const problems = [];
  for (const n of names) {
    const [dl] = await Promise.all([pg.waitForEvent('download', { timeout: 8000 }).catch(() => null),
      pg.click('tr[data-file="' + n + '"] a.out-dl')]);
    if (!dl) { problems.push(n + ': no browser download'); continue; }
    if (dl.suggestedFilename() !== n) problems.push(n + ': saved as ' + dl.suggestedFilename());
    const t = await pg.waitForFunction(() => { const t = document.querySelector('#toast'); return !t.hidden && t.textContent; }, null, { timeout: 3000 }).then(h => h.jsonValue()).catch(() => '');
    if (!t.includes('Downloaded ' + n)) problems.push(n + ': notice was "' + t + '"');
  }
  await b.close();
  if (problems.length) { console.log(problems.join('\n')); process.exit(1); }
})();
