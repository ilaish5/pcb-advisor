"""H8/H14: files that changed in the install folder while the agent worked are a quiet one-line notice, never a "(Not applied: ...)" paragraph."""
import session as session_mod
from test_chat_followup import chat_records, idle, scripted_respond
from test_chat_turns import call, server, wait_for  # noqa: F401  (server is a fixture)


def _guard(monkeypatch, foreign=(), unknown=()):
    import serve
    serve._ANNOUNCED.clear()
    real = serve.tool_guard.end_report

    def end_report(*a, **k):
        v = real(*a, **k)
        return {**v, "foreign": list(foreign), "unknown": list(unknown)}
    monkeypatch.setattr(serve.tool_guard, "end_report", end_report)


def _agent_texts(project):
    return [r for r in chat_records(project) if r.get("role") == "agent"]


def test_foreign_files_are_one_plain_notice_not_a_not_applied_paragraph(server, empty, monkeypatch):
    _guard(monkeypatch, foreign=["docs/notes/w3-06a.md"])
    scripted_respond(monkeypatch, [{"reply": "Hello, tell me about your board.", "actions": []}])
    assert call(server, "POST", "/api/chat", empty, {"text": "hi"})[0] == 200
    assert wait_for(lambda: _agent_texts(empty)) and idle(server, empty)
    rec = _agent_texts(empty)[0]
    assert rec["text"].strip() == "Hello, tell me about your board."
    for bad in ("Not applied", "nobody is blamed", "writer is unknown", "w3-06a.md"):
        assert bad not in rec["text"]
    notes = rec.get("refused") or []
    assert len(notes) == 1 and "w3-06a.md" in notes[0] and "Nothing was changed back or deleted" in notes[0]
    assert "writer is unknown" not in notes[0] and "nobody is blamed" not in notes[0]


def test_the_same_files_are_not_announced_again_in_the_next_reply(server, empty, monkeypatch):
    _guard(monkeypatch, foreign=["docs/notes/w3-06a.md"])
    scripted_respond(monkeypatch, [{"reply": "First.", "actions": []}, {"reply": "Second.", "actions": []}])
    for t in ("one", "two"):
        assert call(server, "POST", "/api/chat", empty, {"text": t})[0] == 200
        assert idle(server, empty)
        wait_for(lambda: len([r for r in _agent_texts(empty) if not r.get("followup")]) >= (1 if t == "one" else 2))
    recs = [r for r in _agent_texts(empty) if not r.get("followup")]
    assert len(recs) == 2 and recs[0].get("refused") and not recs[1].get("refused")


def test_a_picture_nobody_wrote_through_a_call_is_not_announced_at_all(server, empty, monkeypatch):
    _guard(monkeypatch, foreign=["docs/shots/w3-06a.png"])
    scripted_respond(monkeypatch, [{"reply": "Hello.", "actions": []}])
    assert call(server, "POST", "/api/chat", empty, {"text": "hi"})[0] == 200
    assert wait_for(lambda: _agent_texts(empty)) and idle(server, empty)
    rec = _agent_texts(empty)[0]
    assert rec["text"].strip() == "Hello." and not rec.get("refused")


def _node(script, tmp_path):
    import json
    import subprocess
    from test_wave4_verify_fixes import _node_bin
    node = _node_bin()
    if not node:
        import pytest
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_a_button_message_is_a_marker_in_the_conversations_language(tmp_path):
    import pathlib
    chat = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    i = chat.index("const CHAT_MARKER_HE")
    src = chat[i:chat.index("function msgHTML", i)]
    o = _node(src + """
const t = 'Propose the parts for the confirmed idea.';
console.log(JSON.stringify([chatMarkerText(t, [{role:'user', text:'שלום, אני רוצה לבנות לוח'}]), chatMarkerText(t, [{role:'user', text:'hello there'}]),
  chatMarkerText(t, [{role:'user', text:'שלום'}, {role:'user', generated:true, text:t}, {role:'user', text:'ok'}]), chatMarkerText('Something new.', [{role:'user', text:'שלום'}])]));""", tmp_path)
    assert o == ["הצעת חלקים לרעיון שאושר", "Propose the parts for the confirmed idea", "הצעת חלקים לרעיון שאושר", "Something new"]
