"""UX 12 (commit 1e32ffd): (a) a part whose role names two chips is not changed behind the student's back on the direct propose route, even in auto mode
(a one-chip control is applied, so the mode really is on); (b) swapping a part that Idea requirements rest on says so in the chat and the Idea header
then says "unverified", not "proposed". A real serve.py on a temp project; the header is drawn by the whole idea.js in node."""
import json
import threading
import urllib.request

import pytest

from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js", "js/views/idea.js")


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


def _call(base, path, project, body=None):
    req = urllib.request.Request(f"{base}{path}{'&' if '?' in path else '?'}project={project}", method="POST" if body is not None else "GET",
                                 data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _line(project, key, role, refs, mpn="OLDPART1"):
    import store
    store.propose_bom(project, key, {"mpn": mpn, "value": "100nF", "refs": refs, "role": role}, new=True)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


def _status(state, pid):
    return next(p["status"] for p in state["proposals"] if p["id"] == pid)


def test_a_role_for_two_chips_on_one_part_waits_for_the_student_in_auto_mode(server, empty):
    import workspace
    workspace.set_value("agent.autonomy", "auto")
    _line(empty, "C22", "MCU VDDA HF decoupling and IMU VDDIO decoupling", ["C22"])
    _line(empty, "C30", "Bulk capacitor", ["C30"])
    two = _call(server, "/api/bom/propose", empty, {"line": "C22", "changes": {"mpn": "NEWPART2"}, "reason": "alt"})
    one = _call(server, "/api/bom/propose", empty, {"line": "C30", "changes": {"mpn": "NEWPART3"}, "reason": "alt"})
    assert _status(two, two["proposed"]["id"]) == "pending"
    assert _status(one, one["proposed"]["id"]) == "approved"


HEADER = r"""
const st = %s;
PROJECT = 'p'; S = Object.assign({bom: [], chat: [], proposals: []}, st);
const msgs = S.chat.map(m => m.text || '').filter(t => /re-checking/.test(t));
console.log(JSON.stringify({header: ideaHeaderHTML(), msgs}));
"""


def test_a_swap_that_unverifies_idea_requirements_is_said_in_the_chat_and_the_header_says_unverified(server, empty, tmp_path):
    import store
    (store.pdir(empty) / "idea.json").write_text(json.dumps({"goal": "x", "blocks": [], "links": [], "confirmed": True, "agreed": [
        {"topic": "DFU", "text": "U1 enters DFU via BOOT0", "by": "agent", "status": "confirmed", "assumed": False, "ts": 1},
        {"topic": "LED", "text": "One green status LED", "by": "agent", "status": "confirmed", "assumed": False, "ts": 1}]}), encoding="utf-8")
    _line(empty, "U1", "MCU", ["U1"], mpn="STM32L476RGT6")
    rec = store.propose_bom(empty, "U1", {"mpn": "STM32F411CEU6"})
    st = _call(server, "/api/proposal", empty, {"id": rec["id"], "decision": "approved"})
    said = [m["text"] for m in st["chat"] if "re-checking" in (m.get("text") or "")]
    assert len(said) == 1 and said[0].startswith("1 Idea requirement needs re-checking") and "DFU" in said[0] and "LED" not in said[0]
    o = run_ui(FILES, HEADER % json.dumps(st), tmp_path)
    assert "<b>1</b> unverified" in o["header"] and "proposed" not in o["header"]
