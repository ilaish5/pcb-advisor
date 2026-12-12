// E-M3: "Find a part" never does nothing: it sends (the chat opens and shows the run), and while the agent is busy it says the request is queued (once).
const fs = require('fs'), path = require('path'), assert = require('assert');
const js = fs.readFileSync(path.join(__dirname, '..', '..', 'ui', 'js', 'views', 'bom.js'), 'utf8');
const i = js.indexOf("onAct('bom-find-mpn'");
assert(i > 0, 'handler not found');
const src = js.slice(i, js.indexOf('\nonAct(', i + 10));
function run(busy, queue) {
  const handlers = {}, log = {sent: [], toasts: []};
  const env = {
    onAct: (n, f) => { handlers[n] = f; },
    lineByKey: () => ({refs: ['U9'], value: 'Mystery IC', package: 'SOIC-8'}),
    refsLabel: r => r.join(', '),
    showChat: () => { log.chat = true; }, setView: () => {},
    send: (t) => { log.sent.push(t); }, toast: (t) => { log.toasts.push(t); },
  };
  new Function(...Object.keys(env), 'pending', 'chatQueue', src)(...Object.values(env), busy, queue);
  return handlers['bom-find-mpn']({}, {line: 'U9'}).then(() => log);
}
(async () => {
  const idle = await run(false, []);
  assert.strictEqual(idle.sent.length, 1); assert(idle.chat);
  assert.strictEqual(idle.toasts.length, 0);
  const busy = await run(true, []);
  assert.strictEqual(busy.sent.length, 1);
  assert.strictEqual(busy.toasts.length, 1); assert(/busy|queued/i.test(busy.toasts[0]), busy.toasts[0]);
  const again = await run(true, [{text: idle.sent[0]}]);       // the same ask is already waiting: not sent twice, said so
  assert.strictEqual(again.sent.length, 0); assert.strictEqual(again.toasts.length, 1);
  console.log('ok');
})().catch(e => { console.error(e); process.exit(1); });
