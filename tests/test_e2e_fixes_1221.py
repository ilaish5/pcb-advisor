"""E2E 21/12 fixes: the friction points of the student run (idea to JLC zip). One section per item of the report."""
import pathlib
import re

import pytest

import stages

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI = ROOT / "ui" / "js"


def _js(name):
    return (UI / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------- 1. Altium crashes mid-batch: said at once, logged, Retry offered

def test_1_a_gone_altium_is_a_crash_only_when_it_is_known_gone(monkeypatch):
    from altium import bridge
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {200})
    assert bridge._altium_gone({100}) is True                  # the Altium the script ran in has exited
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {100, 200})
    assert bridge._altium_gone({100}) is False                 # still there
    monkeypatch.setattr(bridge, "_x2_pids", lambda: None)
    assert bridge._altium_gone({100}) is False                 # the process list cannot be read: never taken for a crash
    assert bridge._altium_gone(set()) is False                 # none seen: nothing known


def test_1_the_crash_is_logged_and_said_with_retry(monkeypatch, tmp_path):
    from altium import bridge
    import activity
    seen = []
    monkeypatch.setattr(activity, "add", lambda project, source, kind, data=None, ts=None: seen.append((source, kind, data)))
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    monkeypatch.setattr(bridge, "flag_path", lambda name: tmp_path / f"{name}.flag")
    (tmp_path / "start.flag").write_text("x")
    err = bridge._crashed([("FPBATCH", "a")], {100}, "run")
    assert getattr(err, "crashed", False) and "Altium closed unexpectedly" in str(err) and "Retry" in str(err)
    assert seen and seen[0][0] == "altium" and seen[0][1] == "crash" and seen[0][2]["commands"] == ["FPBATCH"]
    assert not (tmp_path / "start.flag").exists()             # nothing is "in progress" any more
    shell = _js("shell.js")
    assert "/Altium closed unexpectedly/.test(raw)) return {kind: 'crash', plain: raw, raw, retry: true}" in shell


def test_1_run_commands_ends_at_once_when_its_altium_exits_mid_run(tmp_path, monkeypatch):
    """The real wait loop of _run_commands, on the small Altium model of test_bridge_resume: the script starts, logs once, and its X2.EXE
    exits. The batch ends with the crash words well before the stall limit, never "Still running" for minutes."""
    import threading
    import time
    from altium import bridge
    from test_bridge_resume import Altium
    monkeypatch.setattr(bridge, "_ALTIUM", {"pids": set(), "copies_only": False, "names": set()})
    a = Altium(tmp_path, monkeypatch, hang=True)
    monkeypatch.setattr(bridge, "CRASH_PROBE_EVERY", 0.2)
    threading.Timer(0.6, lambda: a.pids.clear()).start()     # the crash: no X2.EXE is left
    t0 = time.time()
    try:
        with pytest.raises(bridge.BridgeError, match="Altium closed unexpectedly") as exc:
            bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=30, total_timeout=60)
    finally:
        a.done()
    assert getattr(exc.value, "crashed", False) and time.time() - t0 < 15


def test_1_no_progress_is_logged_once_per_quiet_stretch(monkeypatch):
    import serve
    logged = []
    monkeypatch.setattr(serve, "_log_no_progress", lambda key, idle, cur: logged.append((key, cur)))
    key = ("proj", "s1")
    turn = serve._new_turn()
    turn["last"] -= serve.NO_PROGRESS_SAY + 5
    turn["current"] = "Building the project library in Altium"
    with serve.TURNS_LOCK:
        serve.TURNS[key] = turn
    try:
        serve.turn_progress(key)
        serve.turn_progress(key)
    finally:
        with serve.TURNS_LOCK:
            serve.TURNS.pop(key, None)
    assert logged == [(key, "Building the project library in Altium")]


# ---------------------------------------------------------------- 2. Place refused for room: the size is the refusal's button, the words do not read as "it fits"

def test_2_the_area_words_do_not_read_as_if_the_parts_fit():
    src = (ROOT / "scripts" / "altium" / "layout.py").read_text(encoding="utf-8")
    assert "parts need about {area:.0f} mm2 of the {board:.0f} mm2 board" not in src
    assert "alone cover about" in src and "with the space between them and for the tracks they do not fit" in src
    assert 'out["size_offer"] = list(no_room_offer)' in src


def test_2_the_size_offer_is_the_primary_button_beside_the_refusal():
    prev = _js("views/previews.js")
    assert "n.kind === 'bad' && n.sizeOffer ? pvSizeBtn(n.sizeOffer, true) : ''" in prev
    assert "sizePrimary: !!(r && Array.isArray(r.size_offer)" in prev


def test_2_a_second_identical_refused_place_answers_without_altium(monkeypatch, tmp_path):
    import lineage
    import serve
    import store
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"board")
    (tmp_path / "bom.json").write_text("[]")
    monkeypatch.setattr(lineage, "linked_pcb", lambda project: pcb)
    monkeypatch.setattr(store, "pdir", lambda project: tmp_path)
    serve.PLACE_REFUSED.clear()
    refused = {"error": "The parts cannot be placed: SW1: no free place inside the board", "size_offer": [40, 30]}
    serve.place_remember("p", {}, 409, refused)
    again = serve.place_same_refusal("p", {})
    assert again and again["same_as_last"] and again["size_offer"] == [40, 30] and "nothing changed" in again["error"]
    pcb.write_bytes(b"board resized")                         # the board changed: Place runs again
    assert serve.place_same_refusal("p", {}) is None
    serve.place_remember("p", {}, 200, {"places": []})        # a Place that worked forgets the refusal
    assert "p" not in serve.PLACE_REFUSED


# ---------------------------------------------------------------- 3. the header's Next words act like the Next button

def test_3_the_header_now_does_what_the_next_button_does():
    shell = _js("shell.js")
    fn = shell[shell.index("function nowOpenOrNext"):]
    fn = fn[:fn.index("\n}\n")]
    assert "naOpenNow('', d.nowid)" in fn and ".vh-next .btn" in fn and "next.click()" in fn


# ---------------------------------------------------------------- 4. "BOM approved ... Next: X" leads to X, never "Go to BOM" beside it

def test_4_bom_approved_item_leads_to_the_step_it_names():
    bom = stages._stage("bom", "clean", "BOM approved: 2 lines, 3 parts", next_={"label": "Next: Schematic", "act": "go:sch"})
    sch = stages._stage("sch", "not_started", "No schematic yet", next_={"label": "Ask the agent to write the schematic", "act": "go:sch", "run": "write_sch"})
    bom["state"] = "issues"
    now = stages.derive_now({}, [stages._stage("idea", "clean"), bom, sch])
    assert now[0]["what"].endswith("Next: Ask the agent to write the schematic")
    assert now[0]["page"] == "sch" and now[0]["run"] == "write_sch" and now[0]["button"] == "Ask the agent to write the schematic"


# ---------------------------------------------------------------- 5. Rules before Route is said, with why

def test_5_rules_ahead_of_route_says_why():
    pcb = stages._stage("pcb", "in_progress", "Placed, not routed yet", next_={"label": "Route the board", "act": "go:pcb", "run": "route"})
    rules = stages._stage("rules", "issues", "6 rules below the JLC minimum", "bad", 6, next_={"label": "Apply the rules", "act": "go:rules"})
    now = stages.derive_now({}, [stages._stage("idea", "clean"), stages._stage("bom", "clean"), stages._stage("sch", "clean"), pcb, rules])
    first = now[0]
    assert first["id"] == "stage:rules" and first["what"] == "Apply the rules before you route" and "router reads the track widths and clearances" in first["why"]


# ---------------------------------------------------------------- 6. one place and one count for questions, cards and the idea's confirm

def test_6_one_count_one_place():
    chat, idea = _js("chat.js"), _js("views/idea.js")
    assert "wait in all: the full list is on the BOM page" in chat
    assert "act: 'chat-confirm-idea'" in chat and "/api/idea/confirm" not in chat.split("onAct('chat-confirm-idea'")[1].split("\n")[0]
    assert "guesses > 0 && !(S.idea && S.idea.confirmed)" in idea
    assert "typeof ideaOpenAsks === 'function' && !!ideaOpenAsks()" in chat


# ---------------------------------------------------------------- 7. the page says what the agent is doing

def test_7_the_page_shows_the_agents_current_step():
    chat = _js("chat.js")
    fn = chat[chat.index("function pageAgentSync"):]
    fn = fn[:fn.index("\n}\n")]
    assert "#view .vh .vh-t" in fn and "chatProg.current" in fn and "The agent is working" in fn
    assert "function chatTick() {\n  pageAgentSync();" in chat
    assert chat.count("setTimeout(pageAgentSync, 0)") >= 3          # gone when the turn ends


# ---------------------------------------------------------------- 8. plain words

def test_8_words(monkeypatch, tmp_path):
    rules, kit, outputs, chat = _js("views/rules.js"), _js("kit.js"), _js("views/outputs.js"), _js("chat.js")
    assert "Apply rules in Altium writes the values of the manufacturer (JLC) into your board file" in rules
    assert "MPN: 'Manufacturer part number" in kit and "LCSC: 'LCSC part code" in kit
    assert "from the OutJob, or export" not in outputs and "(linked ? outAltiumBtn(true) : outOutjobBtn(true))" in outputs
    assert "never say it was wrong" in (ROOT / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert "' notes' + (refs.length" in chat
    # a button's long request shows as a short marker, never the whole prompt as if the student wrote it
    assert "if (t.length <= 80) return t;" in chat


def test_8_findings_list_is_named_by_its_words(monkeypatch):
    import ledger
    monkeypatch.setattr(ledger, "load", lambda project: {"items": [{"id": "F-001", "title": "Check the USB-C shield pins"}]})
    monkeypatch.setattr(ledger, "tracked_ids", lambda applied: ["F-001"])
    import limits
    monkeypatch.setattr(limits, "track_text", lambda project, text: [])
    monkeypatch.setattr(ledger, "track_unfinished", lambda project, text: [])
    monkeypatch.setattr(limits, "false_claims", lambda text: [])
    monkeypatch.setattr(ledger, "advice_conflict", lambda t: None)
    monkeypatch.setattr(ledger, "rule_conflict", lambda p, t: None)
    text, ids = ledger.annotate_reply("p", "Do this.", applied=[])
    assert ids == ["F-001"] and '"Check the USB-C shield pins" (F-001)' in text and "to-do list of checks" in text
    assert ledger._ANNOTATION.search(text)                     # the note is still stripped where the reply is shown without it


# ---------------------------------------------------------------- 9. one next step on the BOM page

def test_9_create_project_waits_while_part_numbers_or_cards_wait():
    bom = _js("views/bom.js")
    assert "const earlier = (typeof bomNoPnLines === 'function' && bomNoPnLines().length) || (typeof bomPending === 'function' && bomPending().length);" in bom
    assert "lines().length && !earlier)" in bom


# ---------------------------------------------------------------- 10. Next makes the JLC zip before DFM

def test_10_next_after_outputs_is_the_zip_until_it_exists(monkeypatch):
    import inspect
    src = inspect.getsource(stages.outputs_stage)
    assert 'after = {"label": RUNS["jlc_zip"], "act": "go:outputs", "run": "jlc_zip"}' in src and src.count("next_=after") == 2
    assert stages.RUNS["jlc_zip"] == "Download for JLC (zip)"
    monkeypatch.setattr(stages.jlc_upload if hasattr(stages, "jlc_upload") else __import__("jlc_upload"), "order_zip_path", lambda project: ROOT / "no-such.zip")
    assert stages._order_zip_made("p") is False
    m = re.search(r"const NEXT_RUN_BUTTON = \{(.*?)\};", _js("shell.js"), re.S)
    assert "jlc_zip: '[data-act=\"jlc-order-zip\"]'" in m.group(1)
