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
