// Confusion 4: at 1036x768 every action of an Outputs row (View, Make again, Download) is inside the table and visible without hover, and Download has a text label.
// usage: node outputs_actions.js <url> [shotdir]. Synthetic exports with a Gerber layer, a stale zip (Make again) and a BOM.
const { chromium } = require('playwright');
const url = process.argv[2], shots = process.argv[3];
(async () => {
  const b = await chromium.launch();
  const problems = [];
  for (const [w, h] of [[1036, 768], [1024, 768]]) {
    const pg = await b.newPage({ viewport: { width: w, height: h } });
    const errs = [];
    pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 500)));
    await pg.route('**/api/state*', async r => {
      const res = await r.fetch();
      let j; try { j = await res.json(); } catch (e) { return r.fulfill({ response: res }); }
      const now = new Date().toISOString().slice(0, 19);
      j.exports = [
        { name: 'demo_gerbers.zip', size: 123456, modified: now, lineage: { status: 'stale', reasons: ['a Gerber changed since'], tool: 'gerber_zip', written: now } },
        { name: 'demo_BOM_jlc.csv', size: 2345, modified: now, lineage: { status: 'fresh', reasons: [], tool: 'export_bom', written: now } },
        { name: 'demo.GTL', size: 999, modified: now, lineage: { status: 'fresh', reasons: [], tool: 'outjob', written: now } },
      ];
      return r.fulfill({ response: res, json: j });
    });
    await pg.goto(url);
    await pg.waitForFunction(() => typeof S !== 'undefined' && !!S, null, { timeout: 15000 });
    await pg.evaluate(() => { go('workspace', 'outputs'); });
    await pg.waitForSelector('.out-tbl tbody tr', { timeout: 15000 });
    const m = await pg.evaluate(() => {
      const tbl = document.querySelector('.out-tbl'), t = tbl.getBoundingClientRect();
      const rows = [...tbl.querySelectorAll('tbody tr')].map(tr => {
        const acts = [...tr.querySelectorAll('.row-acts .btn, .row-acts a')].map(el => { const r = el.getBoundingClientRect(); return { text: el.textContent.trim(), right: r.right, left: r.left, w: r.width }; });
        const ra = tr.querySelector('.row-acts');
        return { acts, opacity: ra ? getComputedStyle(ra).opacity : null };
      });
      const wrap = tbl.closest('.view') || document.body;
      return { right: t.right, vw: document.documentElement.clientWidth, sw: document.documentElement.scrollWidth, rows };
    });
    const tag = w + 'x' + h;
    if (shots) await pg.screenshot({ path: `${shots}/${tag}.png` });
    if (m.sw > m.vw + 1) problems.push(`${tag}: the page scrolls sideways (${m.sw} > ${m.vw})`);
    for (const r of m.rows) {
      if (!r.acts.length) continue;
      if (Number(r.opacity) < 1) problems.push(`${tag}: the actions are hidden until hover (opacity ${r.opacity})`);
      for (const a of r.acts) {
        if (a.right > m.right + 1 || a.right > m.vw + 1 || a.left < 0) problems.push(`${tag}: action "${a.text}" is cut off (right ${a.right}, table ${m.right}, viewport ${m.vw})`);
      }
      if (!r.acts.some(a => /Download/.test(a.text))) problems.push(`${tag}: no action is labelled Download`);
    }
    if (errs.length) problems.push(tag + ': page errors: ' + errs.join(' | '));
    await pg.close();
  }
  await b.close();
  if (problems.length) { console.error(problems.join('\n')); process.exit(1); }
  console.log('ok');
})();
