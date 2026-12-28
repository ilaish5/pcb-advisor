// E-M7: after an agent run's re-render, a page header that is scrolled out of its view is brought back; a visible one is left alone.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'shell.js'), 'utf8');
const i = js.indexOf('function pageHeaderReveal');
assert(i > 0, 'pageHeaderReveal not found');
const src = js.slice(i, js.indexOf('\n}\n', i) + 3);
function run(headBottom, viewTop) {
  const calls = [];
  const head = {getBoundingClientRect: () => ({top: headBottom - 60, bottom: headBottom}), scrollIntoView: o => calls.push(o),
    closest: () => ({getBoundingClientRect: () => ({top: viewTop, bottom: 800})})};
  const document = {querySelector: sel => (sel === '#center .vh, .view .vh' || /\.vh/.test(sel) ? head : null)};
  new Function('document', src + '; pageHeaderReveal();')(document);
  return calls;
}
assert.strictEqual(run(-10, 0).length, 1);          // scrolled out above the view: back into view
assert.strictEqual(run(60, 0).length, 0);           // visible: untouched
console.log('ok');
