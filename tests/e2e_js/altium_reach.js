// E-#5+#2: the one "Altium not reachable" state of ui/js/shell.js (block between the ALTIUM-REACH markers) and the Outputs sentence, run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const ui = path.join(__dirname, '..', '..', 'ui', 'js');
const js = fs.readFileSync(path.join(ui, 'shell.js'), 'utf8');
const m = js.match(/\/\* ALTIUM-REACH BEGIN \*\/([^]*?)\/\* ALTIUM-REACH END \*\//);
assert(m, 'ALTIUM-REACH block not found');
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const btn = (label, o) => `<button data-act="${o.act}">${label}</button>`;
const api = new Function('esc', 'btn', m[1] + '; return {altiumFailPlain, altiumGateApply, setReach: r => { altiumReach = r; }, REASON: ALTIUM_REACH_REASON, ACTION: ALTIUM_REACH_ACTION, ACTS: ALTIUM_ACTS};')(esc, btn);

const raw = [
  'altium.draw_schematic: not run. student_said must be a verbatim quote (most of it) of ONE student message',
  'library.build: No Altium project is linked',
  'altium.create_project: bridge works on Windows only',
];
const bad = /student_said|verbatim|bridge|altium\.|library\.build|Windows/i;
const quote = api.altiumFailPlain(raw[0], {linked: true, reachable: true});
assert.strictEqual(quote.kind, 'quote'); assert(!bad.test(quote.plain), quote.plain); assert.strictEqual(quote.retry, false); assert.strictEqual(quote.raw, raw[0]);
const proj = api.altiumFailPlain(raw[1], {linked: false, reachable: true});
assert.strictEqual(proj.kind, 'project'); assert(!bad.test(proj.plain), proj.plain); assert.strictEqual(proj.retry, false);
assert.strictEqual(api.altiumFailPlain(raw[1], {linked: true, reachable: true}).retry, true);      // a project is linked now: the cause is gone
api.setReach({reachable: false, state: 'closed'});
const down = api.altiumFailPlain(raw[2], {linked: true, reachable: false});
assert.strictEqual(down.kind, 'altium'); assert(!bad.test(down.plain), down.plain);
assert.strictEqual(down.plain, api.REASON + ' ' + api.ACTION); assert.strictEqual(down.retry, false);
const up = api.altiumFailPlain(raw[2], {linked: true, reachable: true});
assert.strictEqual(up.kind, ''); assert.strictEqual(up.retry, true);       // Altium is up: the row stays as it is
const miss = api.altiumFailPlain('altium.place_pcb: bridge script missing: x.pas', {linked: true, reachable: true});
assert(!miss.plain.includes(api.REASON) && miss.kind === '' && miss.retry === true);
assert(!api.altiumFailPlain('bridge script missing', {linked: true, reachable: null}).plain.includes(api.REASON));
assert.strictEqual(api.altiumFailPlain('something else broke', {}).kind, '');       // unknown text stays as it is
// the two causes stay distinct
assert.notStrictEqual(proj.plain, down.plain);

// gating: nothing happens until the server says "not reachable"; then every Altium-only control is disabled with the one sentence, with ONE Check again
assert(!api.ACTS.includes('gen-gerber-zip') && !api.ACTS.includes('gen-outjob'));       // they need no running Altium
const mk = () => {
  const els = ['libbuild', 'altium-step', 'check-all'].map(a => ({dataset: {}, attrs: {}, act: a, setAttribute(k, v) { this.attrs[k] = v; }, insertAdjacentHTML: (_, h) => { inserted += h; }}));
  let inserted = '';
  const head = {};
  return {els, get inserted() { return inserted; }, root: {
    querySelectorAll: sel => els.filter(e => sel.includes(`"${e.act}"`)),
    querySelector: sel => sel === '[data-altium-down]' ? (inserted ? {} : null) : head}};
};
api.setReach({reachable: null, state: 'unknown', detail: ''});
let g = mk();
assert.strictEqual(api.altiumGateApply(g.root), 0); assert.strictEqual(g.inserted, '');
api.setReach({reachable: true, state: 'ok'});
assert.strictEqual(api.altiumGateApply(g.root), 0);
api.setReach({reachable: false, state: 'modal', reason: 'Altium is showing its Sign In window: sign in, then click again.', action: '', detail: 'x'});
assert.strictEqual(api.altiumGateApply(g.root), 2);
assert(g.els[0].disabled && g.els[1].disabled && !g.els[2].disabled);
const z = {dataset: {}, act: 'gen-gerber-zip', setAttribute() {}};
assert.strictEqual(api.altiumGateApply({querySelectorAll: sel => sel.includes('"gen-gerber-zip"') ? [z] : [], querySelector: () => ({})}), 0); assert(!z.disabled);
assert.strictEqual(g.els[0].title, 'Altium is showing its Sign In window: sign in, then click again.');
assert.strictEqual((g.inserted.match(/altium-recheck/g) || []).length, 1);
api.altiumGateApply(g.root);
assert.strictEqual((g.inserted.match(/altium-recheck/g) || []).length, 1);       // one notice, never stacked

// Outputs: never "still made" and "refused" together
const out = fs.readFileSync(path.join(ui, 'views', 'outputs.js'), 'utf8');
assert(/outBlockWhy\(\) \? 'Pins not checked' : 'Pins not checked \(the outputs are still made\)'/.test(out));
assert(/outBlockWhy\(\) \? 'Warning:'/.test(out));
const oj = out.match(/const outOutjobBtn = [^\n]*/)[0];
assert(/kind: primary && !outBlockWhy\(\) \? 'pri' : 'line'/.test(oj) && !/disabled/.test(oj));       // demoted while the gate holds, never disabled: it never failed
console.log('ok');
