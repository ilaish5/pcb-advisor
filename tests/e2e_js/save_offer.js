// confusion 10: pvSaveOffer of ui/js/views/previews.js (the block between the SAVE-OFFER markers), run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'previews.js'), 'utf8');
const m = js.match(/\/\* SAVE-OFFER BEGIN \*\/([^]*?)\/\* SAVE-OFFER END \*\//);
assert(m, 'SAVE-OFFER block not found');
const {pvSaveOffer} = new Function(m[1] + '; return {pvSaveOffer};')();
assert.strictEqual(pvSaveOffer(null, ''), null);
assert.strictEqual(pvSaveOffer({kind: 'bad'}, ''), null, 'no offer unless the server made one');
assert.strictEqual(pvSaveOffer({saveOffer: {step: 'place'}}, 'place'), null, 'not while a step runs');
const o = pvSaveOffer({saveOffer: {step: 'place', replace: false, partial: false}}, '');
assert.strictEqual(o.step, 'place');
assert.strictEqual(o.replace, '');
// the re-run keeps the flags of the refused click (Replace, Route the rest)
const r = pvSaveOffer({saveOffer: {step: 'place', replace: true, partial: false}}, '');
assert.strictEqual(r.replace, '1');
assert.strictEqual(pvSaveOffer({saveOffer: {step: 'route', replace: false, partial: true}}, '').partial, '1');
assert(/pvRunStep\(d\.step, d\.replace === '1', d\.partial === '1', false, last\.resize, /.test(js), 'the handler re-runs with the same flags (and, since AG, the resize and ignoreHand of the refused click)');
assert(/pvFinish\(step, r, lost, \{replace: !!replace, partial: !!partial\}\)/.test(js), 'the flags reach the note');
assert(/Save in Altium/.test(o.label));
// the page wires it: the note keeps the offer, the action and its endpoint exist
assert(/saveOffer: r && r\.save_offer \? \{kind: r\.save_kind, byHand: r\.save_by_hand, step,/.test(js));
assert(/onAct\('altium-save-board'/.test(js) && /\/api\/altium\/save-board/.test(js));
console.log('ok');
