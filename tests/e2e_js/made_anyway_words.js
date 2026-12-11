// confusion 2: outAnywayWords of ui/js/views/outputs.js (the block between the MADE-ANYWAY markers), run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'outputs.js'), 'utf8');
const m = js.match(/\/\* MADE-ANYWAY BEGIN \*\/([^]*?)\/\* MADE-ANYWAY END \*\//);
assert(m, 'MADE-ANYWAY block not found');
const {outAnywayWords} = new Function(m[1] + '; return {outAnywayWords};')();
assert.strictEqual(outAnywayWords(null), '');
assert.strictEqual(outAnywayWords({reject: {count: 3, open_by_rule: {Sliver: 2, Short: 1}}, unchecked: null}), '3 JLC-reject items accepted (Sliver 2, Short 1)');
assert.strictEqual(outAnywayWords({reject: {count: 1, open_by_rule: {}}, unchecked: null}), '1 JLC-reject item accepted');
assert.strictEqual(outAnywayWords({reject: null, unchecked: {reason: 'rule not run'}}), 'routing completeness not checked (rule not run)');
assert.strictEqual(outAnywayWords({reject: {count: 1, open_by_rule: {}}, unchecked: {reason: ''}}), '1 JLC-reject item accepted; routing completeness not checked');
// Make anyway records an acceptance; it makes no files, so the chip never says "made"
assert(/Make anyway accepts: \$\{did\}\. Outputs not made yet:/.test(js) && !/Made anyway: \$\{did\}/.test(js));
console.log('ok');
