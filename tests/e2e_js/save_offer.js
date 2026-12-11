// confusion 10: pvSaveOffer of ui/js/views/previews.js (the block between the SAVE-OFFER markers), run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'previews.js'), 'utf8');
const m = js.match(/\/\* SAVE-OFFER BEGIN \*\/([^]*?)\/\* SAVE-OFFER END \*\//);
assert(m, 'SAVE-OFFER block not found');
const {pvSaveOffer} = new Function(m[1] + '; return {pvSaveOffer};')();
assert.strictEqual(pvSaveOffer(null, ''), null);
assert.strictEqual(pvSaveOffer({kind: 'bad'}, ''), null, 'no offer unless the server made one');
assert.strictEqual(pvSaveOffer({saveOffer: 'place'}, 'place'), null, 'not while a step runs');
const o = pvSaveOffer({saveOffer: 'place'}, '');
assert.strictEqual(o.step, 'place');
assert(/Save in Altium/.test(o.label));
// the page wires it: the note keeps the offer, the action and its endpoint exist
assert(/saveOffer: r && r\.save_offer \? step/.test(js));
assert(/onAct\('altium-save-board'/.test(js) && /\/api\/altium\/save-board/.test(js));
console.log('ok');
