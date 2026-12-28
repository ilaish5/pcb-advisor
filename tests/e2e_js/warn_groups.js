// W17: groupWarnings / pvWarnGroupsHTML of ui/js/views/previews.js (the block between the WARN-GROUPS markers), run in node with no DOM.
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'previews.js'), 'utf8');
const m = js.match(/\/\* WARN-GROUPS BEGIN \*\/([^]*?)\/\* WARN-GROUPS END \*\//);
assert(m, 'WARN-GROUPS block not found');
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const api = new Function('esc', m[1] + '; return {PV_WARN_KINDS, groupWarnings, pvWarnGroupsHTML, pvWarnLabel, pvWarnNeedsYou};')(esc);
const {groupWarnings, pvWarnGroupsHTML, pvWarnLabel, pvWarnNeedsYou, PV_WARN_KINDS} = api;
const it = (kind, text) => ({kind, text});

// the kinds mirror the python constant (the python wrapper compares the lists)
if (process.argv[2] === 'kinds') { console.log(JSON.stringify(PV_WARN_KINDS)); process.exit(0); }

// order, titles, counts; only item.kind is read: a text that looks like another kind does not move
let g = groupWarnings([it('other', 'placement error: C1 is far'), it('decap_distance', 'C2 is 5 mm'), it('requirement', 'J1 not on the left edge'),
  it('regression', 'C3 worse'), it('holes', 'holes note'), {text: 'no kind'}, it('nonsense', 'unknown kind'), 'bare string']);
assert.deepStrictEqual(g.map(x => x.title), ['Requirements not met', 'Decoupling distance', 'Worse than the previous placement', 'Other']);
assert.deepStrictEqual(g.map(x => x.count), [1, 1, 1, 5]);       // holes, missing, unknown kind and a bare string all land in Other
assert.strictEqual(g[0].rows[0].text, 'J1 not on the left edge');
assert.deepStrictEqual(groupWarnings([]), []);
assert.deepStrictEqual(groupWarnings(null), []);
assert.deepStrictEqual(groupWarnings([it('other', 'x')]).map(x => x.title), ['Other']);        // empty groups are not drawn

// exact duplicates merge into one row with a count
g = groupWarnings([it('other', 'same'), it('other', 'same'), it('other', 'same'), it('other', 'different')]);
assert.strictEqual(g[0].count, 4);
assert.deepStrictEqual(g[0].rows, [{text: 'same', n: 3}, {text: 'different', n: 1}]);

// label: "Place: N warnings" and " (k need you)" only when k > 0
assert.strictEqual(pvWarnLabel(groupWarnings([it('other', 'a'), it('other', 'b')])), 'Place: 2 warnings');
assert.strictEqual(pvWarnLabel(groupWarnings([it('other', 'a')])), 'Place: 1 warning');
assert.strictEqual(pvWarnLabel(groupWarnings([it('requirement', 'a'), it('requirement', 'b'), it('other', 'c')])), 'Place: 3 warnings (2 need you, 1 for information)');

// render: one <details> per group, only the requirement group open, ×N, first 5 rows then "Show all N"
const many = [];
for (let i = 0; i < 8; i++) many.push(it('decap_distance', 'cap ' + i));
const items = [it('requirement', 'req A'), it('requirement', 'req A'), ...many, it('regression', 'worse <b>'), it('other', 'o1')];
const html = pvWarnGroupsHTML(groupWarnings(items), 'pcb', {});
const groups = html.match(/<details class="pv-wg"/g) || [];
assert.strictEqual(groups.length, 4, 'one details per group');
const open = html.match(/<details class="pv-wg"[^>]*\sopen/g) || [];
assert.strictEqual(open.length, 1, 'only one group starts open');
assert(/<details class="pv-wg"[^>]*data-pvk="pcb:wg:requirement"[^>]*\sopen/.test(html), 'the requirement group is the open one');
assert(html.includes('req A') && html.includes('×2'), 'duplicates merged with ×N');
assert(html.includes('worse &lt;b&gt;') && !html.includes('worse <b>'), 'text is escaped');
const decap = html.slice(html.indexOf('pcb:wg:decap_distance'), html.indexOf('pcb:wg:regression'));
assert.strictEqual((decap.match(/<li>/g) || []).length, 8, 'all 8 rows exist');
assert(decap.includes('Show all 8'), 'toggle names the number of rows');
assert.strictEqual((decap.split('Show all 8')[0].match(/<li>/g) || []).length, 5, 'first 5 rows before the toggle');
assert(!html.slice(html.indexOf('pcb:wg:requirement'), html.indexOf('pcb:wg:decap_distance')).includes('Show all'), 'a short group has no toggle');
// the student's own toggles win over the defaults
const h2 = pvWarnGroupsHTML(groupWarnings(items), 'pcb', {'pcb:wg:requirement': false, 'pcb:wg:other': true});
assert.strictEqual((h2.match(/<details class="pv-wg"[^>]*\sopen/g) || []).length, 1);
assert(/pcb:wg:other"[^>]*\sopen/.test(h2));
// O6: a warning that asks for parts the BOM lacks has its own group, counts as "need you" and carries the agent button; a size warning carries the resize button
const need = groupWarnings([{kind: 'needs_parts', text: 'U1: add 2', ask: 'Propose 2 more decoupling capacitors on +3V3 for U1'}, it('other', 'o')]);
assert.deepStrictEqual(need.map(x => x.title), ['Parts to add to the BOM', 'Other']);
assert.strictEqual(pvWarnLabel(need), 'Place: 2 warnings (1 needs you, 1 for information)');
const nh = pvWarnGroupsHTML(need, 'pcb', {});
assert(/data-act="ask-agent" data-ask="Propose 2 more decoupling capacitors on \+3V3 for U1"/.test(nh) && nh.includes('Ask the agent to add them'));
assert(/pcb:wg:needs_parts"[^>]*\sopen/.test(nh), 'the group that needs you starts open');
assert(!pvWarnGroupsHTML(groupWarnings([it('other', 'plain')]), 'pcb', {}).includes('ask-agent'), 'no ask, no button');
const sz = pvWarnGroupsHTML(groupWarnings([{kind: 'other', text: 'too tight', size: [70, 70]}]), 'pcb', {});
assert(sz.includes('data-act="pcb-size-set" data-w="70" data-h="70"') && sz.includes('Set board to 70 × 70 mm'));
// warnings that only inform are not orange; any other kind needs you
assert.strictEqual(pvWarnNeedsYou([it('decap_distance', 'a'), it('holes', 'b'), it('chance', 'c')]), false);
assert.strictEqual(pvWarnNeedsYou([it('decap_distance', 'a'), it('needs_parts', 'b')]), true);
assert.strictEqual(pvWarnNeedsYou([it('decap_distance', 'a'), 'bare string']), true);
console.log('ok');
