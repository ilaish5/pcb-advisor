// confusion 6: pvPlaceSeed of ui/js/views/previews.js (the block between the PLACE-SEED markers), run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'previews.js'), 'utf8');
const m = js.match(/\/\* PLACE-SEED BEGIN \*\/([^]*?)\/\* PLACE-SEED END \*\//);
assert(m, 'PLACE-SEED block not found');
const w = js.match(/\/\* WARN-GROUPS BEGIN \*\/([^]*?)\/\* WARN-GROUPS END \*\//);
assert(w, 'WARN-GROUPS block not found');       // pvPlaceSeed uses pvWarnNeedsYou from that block
const {pvPlaceSeed} = new Function(w[1] + ';' + m[1] + '; return {pvPlaceSeed};')();
const lp = {ts: '2026-12-11T10:00:00.000', summary: 'Placed 3 parts.', warnings: ['C1 is far', 'J1 off edge'],
  warning_items: [{kind: 'decap_distance', text: 'C1 is far'}, {kind: 'requirement', text: 'J1 off edge'}]};
assert.strictEqual(pvPlaceSeed(null, null, ''), null);
let n = pvPlaceSeed(lp, null, '');
assert.strictEqual(n.step, 'place');           // the chip groups its warnings (step place + items) exactly as after the live step
assert.strictEqual(n.kind, 'warn');
assert.strictEqual(n.items.length, 2);
assert.deepStrictEqual(n.warnings, ['C1 is far', 'J1 off edge']);
assert(/Placed 3 parts/.test(n.text));
assert.strictEqual(pvPlaceSeed({...lp, warnings: [], warning_items: []}, null, '').kind, 'ok');
assert.strictEqual(pvPlaceSeed(lp, {ts: '2026-12-11T11:00:00.000'}, ''), null, 'a newer board check is the note shown');
assert(pvPlaceSeed(lp, {ts: '2026-12-11T09:00:00.000'}, ''), 'an older board check does not hide it');
assert.strictEqual(pvPlaceSeed(lp, null, lp.ts), null, 'dismissed');
assert(/changed after this placement/.test(pvPlaceSeed({...lp, stale: true}, null, '').text), 'a changed board is said');
assert.strictEqual(pvPlaceSeed(lp, null, '', true), null, 'no board file: no old Place chip');
assert(/pvPlaceSeed\(S\.last_place, S\.board_check, pvSeedGone\['pcb:place'\], pcbFileGone\(\)\)/.test(js));
console.log('ok');
