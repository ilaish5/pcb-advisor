"""H23: an answer sent from the agent's question card is the student's decision, not a review question; a typed question stays one.
Real server and chat route; only the engine is faked (agent.respond)."""
import json
import threading
import urllib.request

import pytest

import store

CARD = "Should the MCU be programmed over USB-C, or through a separate programming header? Over USB-C"


@pytest.fixture
def server(home, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve

    monkeypatch.setattr(serve, "QUIET", True)
    monkeypatch.setattr(serve, "recheck_async", lambda project, key: None)
    monkeypatch.setattr(serve, "compact_if_due", lambda p, s: None)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _chat(base, project, body, monkeypatch):
    import serve

    def respond(model, message, history, backend=None, timeout=None, on_event=None, cancel=None, **_kw):
        return {"reply": "Done.", "actions": [{"type": "idea.propose", "topic": "Programming", "text": "Programmed over USB-C"}],
                "provider": "fake", "seconds": 1, "usage": {}, "steps": []}

    monkeypatch.setattr(serve.agent, "respond", respond)
    req = urllib.request.Request(f"{base}/api/chat?project={project}", method="POST", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()


def _agreed(project):
    return [i.get("topic") for i in store.load_idea_working(project).get("agreed", [])]


def test_card_answer_lets_idea_propose_run(server, empty, monkeypatch):
    _chat(server, empty, {"text": CARD, "answer": True}, monkeypatch)
    assert "Programming" in _agreed(empty)


def test_typed_question_still_refuses_changes(server, empty, monkeypatch):
    _chat(server, empty, {"text": "Why this part?"}, monkeypatch)
    assert "Programming" not in _agreed(empty)


def test_the_same_text_without_the_answer_flag_is_a_question(server, empty, monkeypatch):
    _chat(server, empty, {"text": CARD}, monkeypatch)
    assert "Programming" not in _agreed(empty)


def test_the_card_and_the_quick_replies_send_the_answer_flag_a_chip_does_not(tmp_path):
    import json as _json
    from ux_node import run_ui
    script = r"""
(async () => {
  PROJECT = 'p'; PROJECTS = [{name: 'p', title: 'P'}];
  const chat = [{role: 'agent', ts: '5', text: 'q', asks: [{question: 'Over USB-C?', options: ['Over USB-C', 'Header']}]}];
  S = {chat, idea: {agreed: []}, idea_draft: {}, proposals: [], bom: [], totals: {}};
  ideaRedraw = () => {};
  const calls = [];
  send = async (text, opts) => { calls.push({text, opts}); };
  ACTIONS['idea-q-pick']({}, {ts: '5', q: '0', a: 'Over USB-C'});
  await ACTIONS['idea-q-send']({}, {ts: '5'});
  await ACTIONS['suggest']({}, {text: 'Yes', answer: '1'}, {});
  await ACTIONS['suggest']({}, {text: 'Why this part?'}, {});
  console.log(JSON.stringify(calls));
})();
"""
    calls = run_ui(("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js", "js/views/idea.js"), script, tmp_path)
    assert calls[0]["opts"].get("answer") is True and calls[0]["text"] == "Over USB-C? Over USB-C"
    assert calls[1]["opts"].get("answer") is True
    assert calls[2]["opts"] == {"chip": True}
