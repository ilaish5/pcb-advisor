"""C14: the "Idea requirement needs re-checking" note in the chat carries its actions: each requirement's own words with its own Still true
(that click confirms only the text shown) and one Open Idea. An answered, changed or newer note keeps no live button, after a reload too.
A real serve.py on a temp project; the chat is drawn by the whole chat.js in node."""
import json
import threading
import urllib.error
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
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


DRAW = r"""
const st = %s;
PROJECT = 'p'; S = Object.assign({bom: [], chat: [], proposals: []}, st);
const notes = S.chat.filter(m => m.role === 'agent' && Array.isArray(m.recheck));
const out = notes.map(m => {
  const h = msgHTML(m);
  return {text: m.text, oks: [...h.matchAll(/data-act="chat-recheck-ok"[^>]*data-topic="([^"]*)"[^>]*data-seen="([^"]*)"/g)].map(x => [x[1], x[2]]),
          open: (h.match(/data-act="chat-recheck-open"/g) || []).length};
});
console.log(JSON.stringify(out));
"""


def _swap(project, mpn_old, mpn_new):
    import store
    store.propose_bom(project, "U1", {"mpn": mpn_old, "value": "MCU", "refs": ["U1"], "role": "MCU"}, new=True)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")
    return store.propose_bom(project, "U1", {"mpn": mpn_new})


def test_the_note_has_a_still_true_per_requirement_and_one_open_idea(server, empty, tmp_path):
    import store
    (store.pdir(empty) / "idea.json").write_text(json.dumps({"goal": "x", "blocks": [], "links": [], "confirmed": True, "agreed": [
        {"topic": "DFU", "text": "U1 enters DFU via BOOT0", "by": "agent", "status": "confirmed", "assumed": False, "ts": 1},
        {"topic": "Memory", "text": "U1 has 512 kB flash", "by": "agent", "status": "confirmed", "assumed": False, "ts": 1},
        {"topic": "LED", "text": "One green status LED", "by": "agent", "status": "confirmed", "assumed": False, "ts": 1}]}), encoding="utf-8")
    rec = _swap(empty, "STM32L476RGT6", "STM32F411CEU6")
    code, st = _call(server, "/api/proposal", empty, {"id": rec["id"], "decision": "approved"})
    assert code == 200
    note = next(m for m in st["chat"] if m.get("recheck"))
    assert note["recheck"] == ["DFU", "Memory"] and "Still true" in note["text"] and "Open Idea:" not in note["text"]
    drawn = run_ui(FILES, DRAW % json.dumps(st), tmp_path)
    assert drawn[0]["oks"] == [["DFU", "U1 enters DFU via BOOT0"], ["Memory", "U1 has 512 kB flash"]] and drawn[0]["open"] == 1

    # a text that is not the one shown is never confirmed: 409, nothing changes
    code, body = _call(server, "/api/idea/item/confirm", empty, {"topic": "DFU", "seen": "U1 enters DFU some other way"})
    assert code == 409 and "Open Idea" in body["error"]
    assert next(i for i in store.load_idea_working(empty)["agreed"] if i["topic"] == "DFU")["status"] == "unverified"
    # the one shown is: only that one
    code, st = _call(server, "/api/idea/item/confirm", empty, {"topic": "DFU", "seen": "U1 enters DFU via BOOT0"})
    assert code == 200
    agreed = {i["topic"]: i["status"] for i in store.load_idea_working(empty)["agreed"]}
    assert agreed == {"DFU": "confirmed", "Memory": "unverified", "LED": "confirmed"}
    _code, st = _call(server, "/api/state", empty)                                  # a reload: drawn from the idea as it is now
    assert run_ui(FILES, DRAW % json.dumps(st), tmp_path)[0]["oks"] == [["Memory", "U1 has 512 kB flash"]]
    code, _ = _call(server, "/api/idea/item/confirm", empty, {"topic": "DFU", "seen": "U1 enters DFU via BOOT0"})
    assert code == 409                                                               # answered already: a second click confirms nothing new
    # answered on the Idea page instead: the note keeps no live button
    store.confirm_idea_item(empty, topic="Memory")
    _code, st = _call(server, "/api/state", empty)
    assert run_ui(FILES, DRAW % json.dumps(st), tmp_path) == [{"text": note["text"], "oks": [], "open": 0}]


def test_an_older_note_has_no_live_button_when_a_newer_one_lists_the_topic(server, empty, tmp_path):
    import store
    (store.pdir(empty) / "idea.json").write_text(json.dumps({"goal": "x", "blocks": [], "links": [], "confirmed": True, "agreed": [
        {"topic": "DFU", "text": "U1 enters DFU via BOOT0", "by": "agent", "status": "confirmed", "assumed": False, "ts": 1}]}), encoding="utf-8")
    rec = _swap(empty, "STM32L476RGT6", "STM32F411CEU6")
    _code, st = _call(server, "/api/proposal", empty, {"id": rec["id"], "decision": "approved"})
    assert [d["oks"] for d in run_ui(FILES, DRAW % json.dumps(st), tmp_path)] == [[["DFU", "U1 enters DFU via BOOT0"]]]
    import serve
    import session as session_mod
    serve._say_idea_recheck(empty, session_mod.current(empty, None), set())          # a later part change lists DFU again
    _code, st = _call(server, "/api/state", empty)
    drawn = run_ui(FILES, DRAW % json.dumps(st), tmp_path)
    assert [d["oks"] for d in drawn] == [[], [["DFU", "U1 enters DFU via BOOT0"]]]      # only the newest note acts


def test_the_thread_is_drawn_again_when_a_noted_requirement_is_answered_elsewhere():
    """The chat redraws only when its key changes: the open items of the notes are part of it, so a Still true clicked on the Idea page takes
    the note's button away without a reload."""
    import pathlib
    import re
    src = (pathlib.Path(__file__).resolve().parents[1] / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    key = re.search(r"const key = JSON\.stringify\(\[S\.session.*?\]\);", src, re.S).group(0)
    assert "chatRecheckItems(m)" in key
