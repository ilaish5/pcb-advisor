"""UX 3 (commit cb7a875): the agent's open questions (up to 3) show on the Idea page with their answer choices; the student picks answers and one
"Send answers" click puts them in the chat as one message; the chat offers the first question's choices as quick replies; the next-step line
names the open questions. The chat record comes from a real serve.py (faked engine), the page logic from the whole kit, core, shell, chat
and idea files run in node."""
import json
import threading
import urllib.request

import pytest

from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js", "js/views/idea.js")

SCRIPT = r"""
(async () => {
  const chat = %s;
  PROJECT = 'p'; PROJECTS = [{name: 'p', title: 'P'}];
  S = {chat, now: [{id: 'idea:waiting', what: '1 idea proposal waiting', page: 'idea', n: 1}], idea: {agreed: [{status: 'proposed'}, {status: 'confirmed'}]}, idea_draft: {}, proposals: [], bom: [], totals: {}};
  ideaRedraw = () => {};
  const sent = [];
  send = async (text) => { sent.push(text); };
  const out = {};
  const last = chat[chat.length - 1];
  const ts = String(last.ts);
  out.q0 = ideaQuestionsHTML();
  out.next0 = ideaNextHTML();
  ACTIONS['idea-q-send']({}, {ts});                                  // nothing picked: nothing is sent
  out.sent_empty = sent.slice();
  ACTIONS['idea-q-pick']({}, {ts, q: '0', a: last.asks[0].options[1]});
  out.q1 = ideaQuestionsHTML();
  ACTIONS['idea-q-pick']({}, {ts, q: '1', a: last.asks[1].options[0]});
  await ACTIONS['idea-q-send']({}, {ts, });
  out.sent = sent.slice();
  out.quick = chatSuggestionItems().filter(i => i.quick).map(i => i.text);
  S.chat = chat.concat([{role: 'user', ts: '9999', text: 'x'}]);      // the student answered in the chat: the questions are closed
  out.q_after = ideaQuestionsHTML();
  console.log(JSON.stringify(out));
})();
"""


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


def _post(base, path, project, body):
    req = urllib.request.Request(f"{base}{path}?project={project}", method="POST", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def test_open_questions_are_answered_in_place_and_sent_as_one_message(server, empty, monkeypatch, tmp_path):
    import serve
    acts = [{"type": "chat.ask", "question": "Board size?", "options": ["50 x 50", "60 x 40"]},
            {"type": "chat.ask", "question": "Cables?", "options": ["USB-C", "None"]}]
    monkeypatch.setattr(serve.agent, "respond", lambda *a, **k: {"reply": "Two questions.", "actions": acts, "provider": "fake", "seconds": 1, "usage": {}})
    st = _post(server, "/api/chat", empty, {"text": "start"})
    chat = [m for m in st["chat"]]
    last = chat[-1]
    assert last["role"] == "agent" and [q["question"] for q in last["asks"]] == ["Board size?", "Cables?"]
    o = run_ui(FILES, SCRIPT % json.dumps(chat), tmp_path)
    assert "Board size?" in o["q0"] and "Cables?" in o["q0"] and "2 questions" in o["q0"]
    assert "50 x 50" in o["q0"] and "USB-C" in o["q0"] and "disabled" in o["q0"]
    assert "2 questions to answer" in o["next0"] and "1 proposed item" in o["next0"] and "Confirm idea" in o["next0"]
    assert o["sent_empty"] == []
    assert "is-picked" in o["q1"] and "Send answer" in o["q1"]
    assert o["sent"] == ["Board size? 60 x 40\nCables? USB-C"]
    assert o["quick"] == ["50 x 50", "60 x 40"]
    assert o["q_after"] == ""
