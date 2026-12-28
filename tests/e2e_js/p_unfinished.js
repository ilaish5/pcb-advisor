// P2: the Make anyway button says what "anyway" means; the Gerber zip row carries the unfinished-board warning; "No record" is plain words.
// Functions are cut out of ui/js/views/outputs.js by name and run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'outputs.js'), 'utf8');
const cut = (a, b) => { const i = js.indexOf(a); assert(i >= 0, a + ' not found'); const j = js.indexOf(b, i); assert(j > i, b + ' not found'); return js.slice(i, j); };
const env = (open, kind) => new Function('S', 'stageOf', `
  const esc = x => String(x), tag = (t, tone, why) => '[' + t + '|' + why + ']', outFull = x => x, plural = (n, w) => n + ' ' + w + (n === 1 ? '' : 's'); let OUT_ALT = null;
  ${cut('function outBoardOpen', 'function outBlockWhy')}
  ${cut('const OUT_LIN', '/* ---------- Make again')}
  ${cut('function outAnywayLabel', '/* MADE-ANYWAY BEGIN')}
  return {outLineage, outAnywayLabel};`)({exports: []}, () => ({board_open: open, board_open_kind: kind}));

const E = env('2 net(s) not routed yet; 3 DRC violation(s) JLC would reject', 'unfinished');
// the button: what "anyway" means, with the gate's own reasons
let label = E.outAnywayLabel('reject', 3);
assert(/unfinished board/.test(label) && /JLC will reject/.test(label) && label.includes('2 net(s) not routed yet; 3 DRC violation(s)'), label);
assert(!/^Make anyway/.test(label), label);
// no reason text from the gate: the count it was given
assert(/3 DRC items/.test(env('', '').outAnywayLabel('reject', 3)));
// routing not checked is not a certain reject
label = E.outAnywayLabel('unchecked', 0);
assert(/routing/.test(label) && /not checked/.test(label) && !/will reject/.test(label), label);

// the zip row: the warning shows whatever the lineage status, and with no lineage record at all
const zip = status => ({name: 'board_gerbers.zip', lineage: status ? {status, written: '2026-12-08T10:00'} : null});
for (const st of ['fresh', 'stale', null]) {
  const out = E.outLineage(zip(st));
  assert(/Board unfinished/.test(out) && /JLC may reject/.test(out) && /not routed yet/.test(out), st + ': ' + out);
}
// a BOM that is fresh keeps the old tag; a stale BOM stays as it was (no new tag)
assert(/Board unfinished/.test(E.outLineage({name: 'x_BOM_jlc.csv', lineage: {status: 'fresh'}})));
assert(!/Board unfinished/.test(E.outLineage({name: 'x_BOM_jlc.csv', lineage: {status: 'stale'}})));
// a finished board: no warning on the zip
assert(!/Board unfinished/.test(env('', '').outLineage(zip('fresh'))));
// an unknown origin carries no label
const unk = E.outLineage({name: 'order-note.md', lineage: {status: 'unknown'}});
assert(!/No record|Origin unknown/.test(unk), unk);       // Q-#9: an unknown origin says nothing
console.log('ok');
