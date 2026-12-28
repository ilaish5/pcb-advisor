"""C10: "(part N of M)" only with an honest total: the BOM lines a button's request names one by one. Never estimated."""
from gateway import events
from test_chat_turns import call, server  # noqa: F401  (the server fixture)


def test_asked_objects_reads_a_full_list_only():
    assert events.asked_objects("Check each open pin of U1, U2, U7 against its datasheet") == ["U1", "U2", "U7"]
    assert events.asked_objects("Check U1 and U1 again") == ["U1"]
    for t in ("Propose a part number (MPN) for C1–C3 as a BOM proposal card.", "for R1, R2, R3 … (12)", "for C1-C4", "U1, U2...",
              "Find the LCSC part number (C-code) of ESP32-S3 for U1."):
        assert len(events.asked_objects(t)) < 2, t


def test_with_progress_counts_by_key_when_given():
    seen = []
    assert events.with_progress("Searching JLC", "C1", seen, 2, key="decap") == "Searching JLC for C1 (part 1 of 2)"
    assert events.with_progress("Searching JLC", "C2", seen, 2, key="decap") == "Searching JLC for C2 (part 1 of 2)"     # same line
    assert events.with_progress("Searching JLC", "U1", seen, 2, key="mcu") == "Searching JLC for U1 (part 2 of 2)"


def test_asked_lines_needs_every_part_on_the_bom_and_two_lines(monkeypatch):
    import serve
    bom = [{"key": "mcu", "refs": ["U1"]}, {"key": "flash", "refs": ["U2"]}, {"key": "dc", "refs": ["C1", "C2"]}]
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: bom)
    assert serve.asked_lines("p", "Check each open pin of U1, U2 against its datasheet") == {"U1": "mcu", "U2": "flash"}
    assert serve.asked_lines("p", "Propose a part number for C1, C2") == {}            # one line: no count to give
    assert serve.asked_lines("p", "Check each open pin of U1, U9") == {}               # U9 is not on the BOM: the set is not known
    assert serve.asked_lines("p", "Check U1") == {}


def test_turn_event_shows_part_n_of_m_only_for_the_named_parts(monkeypatch):
    import serve
    key = ("p", "s")
    turn = serve._turn_start(key)
    turn["asked"] = {"U1": "mcu", "U2": "flash", "U3": "flash"}
    try:
        serve._turn_event(key, {"kind": "tool", "label": "Running verify_part.py U2", "tool": "Bash", "ts": 1})
        assert turn["current"] == "Checking the part's pins against its datasheet for U2 (part 1 of 2)"
        serve._turn_event(key, {"kind": "tool", "label": "Running verify_part.py U1", "tool": "Bash", "ts": 2})
        assert turn["current"].endswith("for U1 (part 2 of 2)")
        serve._turn_event(key, {"kind": "tool", "label": "Running verify_part.py R9", "tool": "Bash", "ts": 3})
        assert turn["current"].endswith("for R9")                                    # not named by the request: no count
    finally:
        serve._turn_end(key)
    plain = serve._turn_start(key)
    try:
        serve._turn_event(key, {"kind": "tool", "label": "Running verify_part.py U2", "tool": "Bash", "ts": 1})
        assert plain["current"].endswith("for U2")                                    # a typed message: no total, no "part N"
    finally:
        serve._turn_end(key)


def test_chat_endpoint_gives_a_button_turn_its_named_lines(server, empty, monkeypatch):
    import serve
    monkeypatch.setattr(serve.store, "bom_lines", lambda p: [{"key": "mcu", "refs": ["U1"]}, {"key": "flash", "refs": ["U2"]}])
    seen = []

    def respond(model, message, history, backend=None, on_event=None, **_kw):
        on_event({"kind": "tool", "label": "Running verify_part.py U2", "tool": "Bash", "ts": 1})
        with serve.TURNS_LOCK:
            seen.append(next(t["current"] for t in serve.TURNS.values()))
        return {"reply": "checked", "actions": [], "provider": "fake", "seconds": 0, "usage": {}}
    monkeypatch.setattr(serve.agent, "respond", respond)
    text = "Check each open pin of U1, U2 against its datasheet: say which net it belongs to or whether it is NC."
    assert call(server, "POST", "/api/chat", empty, {"text": text, "generated": True})[0] == 200
    assert call(server, "POST", "/api/chat", empty, {"text": text})[0] == 200                   # typed: the student's words give no total
    # (the button turn may run twice: a reply with no action is sent back once by the turn contract)
    assert seen[0] == "Checking the part's pins against its datasheet for U2 (part 1 of 2)"
    assert seen[-1] == "Checking the part's pins against its datasheet for U2"
