"""H8/H14: files that changed in the install folder while the agent worked are a quiet one-line notice, never a "(Not applied: ...)" paragraph."""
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


def _chips(stub_next, tmp_path):
    import json
    import pathlib
    chat = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    src = chat[chat.index("const CHAT_PROMPTS"):chat.index("function chatAnnounce(")]
    state = {"chat": [], "stage": "pcb", "stages": [{"id": "pcb", "state": "issues", "open": 424, "next": {"label": "Fix the board", "act": "go:pcb"}}], "now": [{"id": "stage:pcb", "what": "Fix the board", "page": "pcb"}]}
    stub = ("const S = " + json.dumps(state) + "; const currentRow = () => ({}); const chatStage = () => 'pcb'; const nowList = () => S.now || []; const STAGE_TITLES = {bom: 'BOM', sch: 'Schematic', pcb: 'Layout'}; const stageNextBtn = " + stub_next + ";\n")
    return _node(stub + src + "\nconsole.log(JSON.stringify(chatSuggestionItems().map(i => i.text)));", tmp_path)


def test_the_chat_does_not_repeat_the_pages_own_next_step(tmp_path):
    with_page_next = _chips("() => '<button>Next: Rules</button>'", tmp_path)
    assert not any("next step" in t for t in with_page_next)
    assert "What is wrong in the layout, and how do I fix it?" in with_page_next
    last_stage = _chips("() => ''", tmp_path)                  # a page with no Next of its own (DFM) keeps the chip
    assert "Help me with the next step: Fix the board" in last_stage


def _card(err, tmp_path):
    import pathlib
    chat = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    src = chat[chat.index("function chatErrorCard"):chat.index("function renderComposer")]
    stub = ("const esc = s => String(s); const btn = (label, o) => `<button data-act=\"${o.act}\">${label}</button>`; const chatResetAt = () => '';\n")
    stub += "const banner = o => `<div class='note bad chat-card'><span>${o.html}</span><span class='acts'>${o.actions || ''}</span></div>`;" + chr(10)
    return _node(stub + src + "\nconsole.log(JSON.stringify(chatErrorCard(" + __import__("json").dumps(err) + ")));", tmp_path)


def test_a_missing_engine_card_names_the_same_cause_as_the_banner_and_one_next_step(tmp_path):
    html = _card({"kind": "not_installed", "message": "`no-such-engine` is not on PATH", "text": "hi"}, tmp_path)
    assert "no-such-engine" in html and "was not found" in html and "is not installed" not in html
    assert html.count("<button") == 2 and "chat-settings" in html and 'data-act="retry"' in html and "chat-checks" not in html   # the one step + the Retry every card has
    default = _card({"kind": "not_installed", "message": "`claude` is not on PATH", "text": "hi"}, tmp_path)
    assert "Install it" in default and "chat-checks" not in default and "chat-settings" not in default


def test_the_card_finds_the_command_when_the_message_lost_its_backticks(tmp_path):
    html = _card({"kind": "not_installed", "message": "no-such-engine is not on PATH", "text": "hi"}, tmp_path)
    assert "no-such-engine" in html and "chat-settings" in html


def _quick(chat, sheets, tmp_path):
    import json
    import pathlib
    src_all = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    src = src_all[src_all.index("const CHAT_PROMPTS"):src_all.index("function chatAnnounce(")]
    state = {"chat": chat, "sheets": sheets, "stage": "bom", "stages": []}
    stub = "const S = " + json.dumps(state) + "; const currentRow = () => ({}); const chatStage = () => 'bom'; const stageNextBtn = () => '';\n"
    return _node(stub + src + "\nconsole.log(JSON.stringify(chatSuggestionItems().filter(i => i.quick).map(i => i.text)));", tmp_path)


ASK = {"role": "agent", "text": "Parts chosen. Draw an example schematic?",
       "ask": {"question": "Draw an example schematic?", "yes": "Yes, draw it", "no": "Not yet", "keep": "draw"}}


def test_the_draw_buttons_stay_after_other_messages_until_answered_or_drawn(tmp_path):
    """A6: any other question used to push the "Yes, draw it" button out of the chat."""
    other = [{"role": "user", "text": "Which parts still need models?"}, {"role": "agent", "text": "R1 and C1."}]
    assert _quick([ASK] + other, [], tmp_path) == ["Yes, draw it", "Not yet"]
    assert _quick([ASK] + other + [{"role": "user", "text": "Not yet"}], [], tmp_path) == []        # answered
    assert _quick([ASK] + other, [{"id": "Main"}], tmp_path) == []                                  # a sheet exists: nothing to draw
    plain = {"role": "agent", "text": "Pick one", "ask": {"question": "Pick?", "yes": "A", "no": "B"}}
    assert _quick([plain, {"role": "user", "text": "hi"}, {"role": "agent", "text": "ok"}], [], tmp_path) == []   # only the marked question stays
