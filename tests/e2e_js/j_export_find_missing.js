// Lane J3/J4 in the real page. usage: node j_export_find_missing.js <url>
// J3: the Export menu is gated the same on the BOM page and on Outputs (an unfinished board), and a gated item is greyed (aria-disabled).
// J4: "Find a part" on a BOM row with no part number asks for a proposal; "Propose the missing refs" on a role that names more parts than exist
//     (BOM line inspector, proposal card in the chat) calls the server and says what it did.
const { chromium } = require('playwright');
const assert = require('assert');
const url = process.argv[2];
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1280, height: 800 } });
  const errs = [];
  pg.on('pageerror', e => errs.push(String(e.stack || e).slice(0, 500)));
  await pg.goto(url);
  await pg.waitForFunction(() => typeof S !== 'undefined' && !!S && typeof exportBomItems === 'function', null, { timeout: 15000 });
  const r = await pg.evaluate(async () => {
    const out = {};
    const WHY = 'Not made yet: the board has unrouted nets.';
    S.stages = [{ id: 'outputs', gate: { blocked: true, why: WHY }, board_open: WHY }];
    S.bom = [{ key: 'U1' }]; ALTIUM_DATA = { linked: { pcb_file: 'b.PcbDoc' } };
    const grey = html => { const d = document.createElement('div'); d.innerHTML = html; return [...d.querySelectorAll('[data-act="export"]')].map(x => ({ off: x.getAttribute('aria-disabled') === 'true', title: x.title, why: x.dataset.why })); };
    out.bom = grey(bomHeader({ lines: 2, parts: 2 }));
    out.outputs = grey(menu({ label: 'Export' }, outExportItems()));
    out.outAll = [...(() => { const d = document.createElement('div'); d.innerHTML = menu({ label: 'Export' }, outExportItems()); return d.querySelectorAll('button[data-act]'); })()].map(x => ({ act: x.dataset.act, off: x.getAttribute('aria-disabled') === 'true' }));
    S.bom = []; ALTIUM_DATA = null;
    out.bomNone = grey(bomHeader({ lines: 0, parts: 0 }));   // an empty BOM page has no Export menu at all (its empty state's button is the one way on, since 2efca28)
    out.bomNoneAny = (() => { const d = document.createElement('div'); d.innerHTML = bomHeader({ lines: 0, parts: 0 }); return d.querySelectorAll('[data-act="export"],[data-act="gen-cpl"],[data-act="libexport"]').length; })();
    out.itemsNone = exportBomItems().map(x => ({ off: !!x.disabled, why: x.why || '' }));
    out.outputsNone = grey(menu({ label: 'Export' }, outExportItems()));
    S.bom = [{ key: 'U1' }]; ALTIUM_DATA = { linked: { pcb_file: 'b.PcbDoc' } };
    out.css = (() => { const m = document.createElement('div'); m.className = 'menu'; const x = document.createElement('button'); x.setAttribute('aria-disabled', 'true'); m.appendChild(x); document.body.appendChild(m); const o = getComputedStyle(x).opacity; m.remove(); return o; })();
    S.stages = [{ id: 'outputs', gate: { blocked: false } }];
    out.open = grey(bomHeader({ lines: 2, parts: 2 }));
    // J4: the row of a line with no part number
    const bare = { key: 'U9', refs: ['U9'], value: 'Mystery IC', package: 'SOIC-8' };
    const withPn = { key: 'U8', refs: ['U8'], value: 'Known IC', mpn: 'ABC123', lcsc: 'C1' };
    out.rowBare = bomRow(bare).includes('data-act="bom-find-mpn"');
    out.rowPn = bomRow(withPn).includes('bom-find-mpn');
    S.bom = [bare];
    const sent = [];
    const realSend = window.send;
    window.send = (text) => { sent.push(text); };
    document.body.insertAdjacentHTML('beforeend', bomRow(bare).replace('<tr', '<table><tbody><tr').replace('</tr>', '</tr></tbody></table>'));
    const bt = [...document.querySelectorAll('[data-act="bom-find-mpn"]')].pop();
    bt.click();
    await new Promise(res => setTimeout(res, 300));
    window.send = realSend;
    out.sent = sent;
    // J4: the role names more parts than exist
    const line = { key: 'R1', refs: ['R1'], value: '10k', role: '3 pull-ups', role_finding: 'The role names 3 parts but the line has 1.', role_missing: 2 };
    const card = { id: 'p1', line: 'R1', changes: { refs: ['R1', 'R2', 'R3'] }, role_finding: line.role_finding, role_missing: 2 };
    try { out.card = diffHTML(card).includes('data-act="bom-propose-missing"'); } catch (e) { out.card = 'threw: ' + e.message; }
    try { out.insp = inspPartHTML(line).includes('data-act="bom-propose-missing"'); } catch (e) { out.insp = 'threw: ' + e.message; }
    out.noneWhenNothingMissing = (() => { try { return !inspPartHTML({ ...line, role_missing: 0 }).includes('bom-propose-missing'); } catch (e) { return 'threw: ' + e.message; } })();
    return out;
  });
  try {
    assert.deepStrictEqual(r.bom.map(x => x.off), [false, false], 'BOM page: a BOM never waits for the board: ' + JSON.stringify(r.bom));
    assert.deepStrictEqual(r.outputs.map(x => x.off), [false, false], 'Outputs: the same two BOM items, enabled');
    // C41 (0aa5e20) put the one JLC zip first in the menu: it holds the Gerbers, so it keeps the board gate as the Gerber zip does
    assert.deepStrictEqual(r.outAll.map(x => x.act), ['jlc-order-zip', 'export', 'export', 'gen-cpl', 'gen-gerber-zip'], 'Outputs: the Export menu items, in order: ' + JSON.stringify(r.outAll));
    assert.deepStrictEqual(r.outAll.map(x => x.off), [true, false, false, false, true], 'Outputs: BOM, BOM, CPL enabled; the JLC zip and the Gerber zip keep the board gate');
    assert.deepStrictEqual(r.bomNone, [], 'no BOM lines: the BOM page offers no export to click');
    assert.strictEqual(r.bomNoneAny, 0, 'no BOM lines: no export item of any kind on the BOM page');
    assert.deepStrictEqual(r.itemsNone.map(x => x.off), [true, true], 'no BOM lines: the shared BOM items are gated');
    assert.deepStrictEqual(r.outputsNone.map(x => x.off), [true, true], 'no BOM lines: gated on Outputs');
    assert(r.outputsNone.every((x, i) => x.title && x.title === r.itemsNone[i].why && /No BOM lines/.test(x.title)), 'one reason: Outputs shows the shared rule\'s words');
    assert.strictEqual(r.css, '0.5', 'a gated menu item is greyed');
    assert.deepStrictEqual(r.open.map(x => x.off), [false, false], 'a finished board: not gated');
    assert.strictEqual(r.rowBare, true, 'Find a part is on a row with no part number');
    assert.strictEqual(r.rowPn, false, 'no Find a part when the line has a part number');
    assert.strictEqual(r.sent.length, 1, 'one click asks once');
    assert(/Propose a part number \(MPN\) for U9/.test(r.sent[0]) && /Mystery IC/.test(r.sent[0]), r.sent[0]);
    assert.strictEqual(r.card, true, 'the proposal card offers the missing refs: ' + r.card);
    assert.strictEqual(r.insp, true, 'the line inspector offers the missing refs: ' + r.insp);
    assert.strictEqual(r.noneWhenNothingMissing, true, 'nothing is offered when nothing is missing');
    assert.deepStrictEqual(errs, [], 'page errors: ' + errs.join(' | '));
  } catch (e) { console.error(e.message, JSON.stringify(r)); await b.close(); process.exit(1); }
  await b.close();
  console.log('ok');
})();
