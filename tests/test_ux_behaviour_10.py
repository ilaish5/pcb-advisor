"""UX 10 (commit 7723386): (a) a proposal card that a newer card for the same new line replaced reads "Replaced", not "Rejected" (the card comes from a real
serve.py, drawn by the whole chat.js in node); (b) approving proposals runs one stock check for lines with no answer (the click action runs and the
requests it makes are counted); (c) the "Check stock for the whole BOM" chip is gone once every line is checked."""
import json
import threading
import urllib.request

import pytest

from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js", "js/views/bom.js")


@pytest.fixture
def server(home, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    monkeypatch.setattr(serve, "recheck_async", lambda project, key: None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


REPLACED = r"""
const st = %s;
PROJECT = 'p'; S = Object.assign({bom: [], chat: [], totals: {}}, st);
const ids = S.proposals.map(p => p.id);
const out = {statuses: S.proposals.map(p => [p.status, p.decided_by]), html: propsHTML(ids)};
console.log(JSON.stringify(out));
"""

ACTION = r"""
(async () => {
  PROJECT = 'p';
  const withSupply = {bom: [{key: 'R1', refs: ['R1'], mpn: 'RC0603', supply: {}}], totals: {buy: 1, checking: 0}, chat: [], proposals: [], idea: {}};
  const noSupply = {bom: [{key: 'R1', refs: ['R1'], mpn: 'RC0603', supply: null}], totals: {buy: 1, checking: 0}, chat: [], proposals: [], idea: {}};
  let after = noSupply, calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push(String(url).split('?')[0]);
    const body = String(url).startsWith('/api/skill') ? {state: withSupply, result: {results: []}} : Object.assign({results: [{ok: true}]}, after);
    return {ok: true, json: async () => body};
  };
  render = () => {}; renderCenter = () => {}; toast = () => {};
  S = noSupply;
  const box = {dataset: {pids: 'p1'}}; const el = {closest: () => box, dataset: {}};
  propTicked = () => true;
  await ACTIONS['prop-decide'](el, {scope: 'all', decision: 'approved'});
  await new Promise(r => setTimeout(r, 20));
  const approvedCalls = calls.slice();
  calls = []; S = withSupply; after = withSupply;
  await ACTIONS['prop-decide'](el, {scope: 'all', decision: 'approved'});    // every line already has an answer: no check
  await new Promise(r => setTimeout(r, 20));
  const answeredCalls = calls.slice();
  calls = []; await ACTIONS['prop-decide'](el, {scope: 'all', decision: 'rejected'});
  await new Promise(r => setTimeout(r, 20));
  const rejectedCalls = calls.slice();
  // the chip
  S = noSupply; S.totals = {buy: 1, checking: 0}; const stockedChips = chatSuggestionItems().map(i => i.text);
  S = Object.assign({}, noSupply, {totals: {buy: 1, checking: 1}}); const checkingChips = chatSuggestionItems().map(i => i.text);
  S = Object.assign({}, noSupply, {totals: {buy: 0, checking: 0}}); const emptyChips = chatSuggestionItems().map(i => i.text);
  console.log(JSON.stringify({approvedCalls, answeredCalls, rejectedCalls, stockedChips, checkingChips, emptyChips}));
})();
"""


def test_replaced_card_reads_replaced_and_a_student_rejection_reads_rejected(server, empty, tmp_path):
    import store
    for mpn in ("AAA111", "BBB222"):            # the second card for the same new line takes the first one's place
        store.propose_bom(empty, "SW1", {"mpn": mpn, "value": "switch", "qty": 1}, reason="x", new=True)
    with urllib.request.urlopen(f"{server}/api/state?project={empty}", timeout=20) as r:
        st = json.loads(r.read())
    props = [p for p in st["proposals"] if p.get("line") == "SW1"]
    assert sorted(p["status"] for p in props) == ["pending", "rejected"] and [p for p in props if p["status"] == "rejected"][0]["decided_by"] == "superseded"
    o = run_ui(FILES, REPLACED % json.dumps({"proposals": props}), tmp_path)
    assert "Replaced:" in o["html"] and "Rejected" not in o["html"]
    human = [dict(p, decided_by="student") if p["status"] == "rejected" else p for p in props]
    o = run_ui(FILES, REPLACED % json.dumps({"proposals": human}), tmp_path)
    assert "Rejected:" in o["html"] and "Replaced" not in o["html"]


def test_approval_runs_one_stock_check_and_the_chip_hides_when_all_are_checked(tmp_path):
    # NB: these cards were approved with no supply answer yet, so the click runs one /api/skill (check) call after the batch call
    o = run_ui(FILES, ACTION, tmp_path)
    assert o["approvedCalls"] == ["/api/proposals/batch", "/api/skill"]
    assert o["answeredCalls"] == ["/api/proposals/batch"] and o["rejectedCalls"] == ["/api/proposals/batch"]
    assert "Check stock for the whole BOM" not in o["stockedChips"]
    assert "Check stock for the whole BOM" in o["checkingChips"]          # still offered while a check is running / lines are unchecked
