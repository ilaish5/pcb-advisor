// E-M1: the Altium-down notice sits NEXT TO the gated Altium buttons, never as a page-wide block; BOM actions that need no Altium are never gated.
const fs = require('fs'), path = require('path'), assert = require('assert');
const ui = path.join(__dirname, '..', '..', 'ui', 'js');
const js = fs.readFileSync(path.join(ui, 'shell.js'), 'utf8');
const m = js.match(/\/\* ALTIUM-REACH BEGIN \*\/([^]*?)\/\* ALTIUM-REACH END \*\//);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const btn = (label, o) => `<button data-act="${o.act}">${label}</button>`;
const api = new Function('esc', 'btn', m[1] + '; return {altiumGateApply, setReach: r => { altiumReach = r; }, ACTS: ALTIUM_ACTS};')(esc, btn);
for (const a of ['check-all', 'bom-find-mpn', 'prop-decide', 'compare', 'export', 'alts']) assert(!api.ACTS.includes(a), a);
const inserted = [];
const els = ['check-all', 'libbuild', 'bom-find-mpn'].map(a => ({dataset: {}, act: a, setAttribute() {}, insertAdjacentHTML(where, h) { inserted.push([a, where, h]); }}));
const root = {querySelectorAll: sel => els.filter(e => sel.includes(`"${e.act}"`)),
  querySelector: sel => sel === '[data-altium-down]' ? (inserted.length ? {} : null) : {insertAdjacentHTML() { throw new Error('page-wide header notice'); }}};
api.setReach({reachable: false, state: 'closed', detail: ''});
assert.strictEqual(api.altiumGateApply(root), 1);
assert(!els[0].disabled && els[1].disabled && !els[2].disabled);
assert.strictEqual(inserted.length, 1); assert.strictEqual(inserted[0][0], 'libbuild'); assert.strictEqual(inserted[0][1], 'beforebegin');
assert(/altium-recheck/.test(inserted[0][2]));
console.log('ok');
