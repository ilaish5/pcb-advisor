// confusion 5: pvReplaceAction of ui/js/views/previews.js (the block between the REPLACE-ACTION markers), run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'previews.js'), 'utf8');
const m = js.match(/\/\* REPLACE-ACTION BEGIN \*\/([^]*?)\/\* REPLACE-ACTION END \*\//);
assert(m, 'REPLACE-ACTION block not found');
const {pvReplaceAction, PV_REPLACE_WORDS} = new Function(m[1] + '; return {pvReplaceAction, PV_REPLACE_WORDS};')();
assert.strictEqual(pvReplaceAction('place', null, ''), null);
assert.strictEqual(pvReplaceAction('place', {replace: 'route'}, ''), null, 'another step\'s note offers nothing here');
assert.strictEqual(pvReplaceAction('place', {replace: 'place'}, 'place'), null, 'not while a step runs');
const a = pvReplaceAction('place', {replace: 'place'}, '');
assert(a && /hand moves are lost/.test(a.label), 'the label says hand moves are replaced');
assert(Object.keys(PV_REPLACE_WORDS).every(k => /lost/.test(PV_REPLACE_WORDS[k])), 'every replace says what is lost');
// the step text itself says it too
assert(/including any part you moved by hand/.test(js), 'the Place ask names hand moves');
// one way forward, one button: the replace button stands in for the step's own button
assert(/if \(rep\) return btn\(rep\.label/.test(js) && !/\(rep \? btn\(rep\.label/.test(js));
console.log('ok');
