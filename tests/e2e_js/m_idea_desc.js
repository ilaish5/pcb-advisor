// E-M9: with no description yet the Idea page has no box to type it in: one button sends the student to the chat (the one place the flow uses).
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'idea.js'), 'utf8');
const i = js.indexOf('function descHTML');
const src = js.slice(i, js.indexOf('\n}\n', i) + 3);
const esc = s => String(s), btn = (l, o) => `<button data-act="${o.act}">${l}</button>`, tag = l => `<i>${l}</i>`;
function html(goal) {
  const S = {idea: {goal}, idea_draft: {}};
  return new Function('S', 'esc', 'btn', 'tag', 'descProposed', 'draftMark', src + '; return descHTML();')(S, esc, btn, tag, () => false, () => '');
}
const empty = html('');
assert(!/<textarea/.test(empty), 'no second place to type the description');
assert(/data-act="describe-in-chat"/.test(empty) && !/data-act="edit-desc"/.test(empty));
const full = html('A small sensor board.');
assert(/<textarea/.test(full) && /data-act="edit-desc"/.test(full));       // an existing description is still edited in place
assert(/onAct\('describe-in-chat'/.test(js));
console.log('ok');
