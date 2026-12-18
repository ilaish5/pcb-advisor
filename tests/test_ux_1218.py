"""UX findings of the live check on 18/12 (a new project), fixed generically:

1. A message sent while the agent still answers is queued and sent by itself when the answer ends (no "Couldn't send" + Retry), and a
   turn cancelled by that message is never worded as "stopped by the student": only a real Stop is.
2. The agent never sends the student to a page button that is greyed out: it is told the button's state and the page's own reason, and
   a reply that names a greyed-out button gets one line with that reason (read after the turn's own actions ran).
3. The BOM's Next is to finish the BOM while lines have no part number: the count, the existing way to fill them, and drawing as the
   secondary choice that says which parts would be placeholders.
"""
import json
import re
import shutil
import subprocess
import threading

import pytest

import session as session_mod
from test_chat_turns import call, server  # noqa: F401  (server is a fixture)
from ui_source import UI

CHAT_JS = (UI / "js" / "chat.js").read_text(encoding="utf-8")
PREVIEWS_JS = (UI / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def _body(src, start, end):
    return src[src.index(start):src.index(end)]


# ---------------------------------------------------------------- 1. a message while the agent answers

def test_a_busy_conversation_answers_409_with_a_busy_flag_and_stores_nothing(server, empty):  # noqa: F811
    import serve
    sess = session_mod.current(empty, None)
    key = (empty, sess)
    with serve.TURNS_LOCK:
        serve.TURNS[key] = serve._new_turn()          # a turn the page does not know about (another tab, a reload)
    try:
        code, body = call(server, "POST", "/api/chat", empty, {"text": "hello"})
    finally:
        serve._turn_end(key)
    assert code == 409 and body.get("busy") == "answering"
    assert not [r for r in session_mod.load_chat(empty, sess) if r.get("role") == "user"]      # the page's queue sends it once, later


def test_the_page_queues_a_busy_refusal_and_sends_it_when_the_answer_ends():
    send = _body(CHAT_JS, "async function send(", "/* the draft in the box")
    assert "res.busy === 'answering'" in send
    busy = _body(send, "if (busy) {", "const msg =")
    assert "chatEnqueue(text" in busy and "await chatResume()" in busy and "chatFlush(turnSession)" in busy
    assert "chatError" not in busy                    # no "Couldn't send your message" and no Retry for a busy server
    # chatResume polls the server's turn and chatResumeEnd flushes the queue when it ends
    assert "await chatFlush(S.session)" in _body(CHAT_JS, "async function chatResumeEnd(", "async function chatStop(")
    # a queued button message is still a button's message
    assert "generated: !!(opts && opts.generated)" in _body(CHAT_JS, "function chatEnqueue(", "/* how a turn ended")
    assert "generated: mine.every(q => q.generated)" in _body(CHAT_JS, "async function chatFlush(", "/* ---------- messages")


def test_node_accepts_the_changed_scripts():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    for f in (UI / "js" / "chat.js", UI / "js" / "views" / "previews.js"):
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_a_cancel_keeps_its_reason_and_only_a_stop_is_the_students_stop():
    import serve
    t = serve._new_turn()
    serve.cancel_turn(t, "message")
    serve.cancel_turn(t, "stop")                     # the first reason wins
    assert t["cancel"].is_set() and serve.cancel_why(t["cancel"]) == "message"
    assert "stopped by the student" not in serve.cancelled_refusal("altium.draw_schematic", "message")
    assert "new message" in serve.cancelled_refusal("altium.draw_schematic", "message", finished=True)
    assert "step button" in serve.cancelled_refusal("library.build", "step")
    assert serve.cancelled_refusal("netlist.write", "stop") == "netlist.write: stopped by the student before it ran"
    assert serve.cancel_why(serve._new_turn()["cancel"]) == "stop"         # an event without a reason: as before


def test_actions_cancelled_by_a_new_message_are_not_worded_as_a_stop(empty):
    import serve
    t = serve._new_turn()
    serve.cancel_turn(t, "message")
    _, _, refused = serve.apply_actions(empty, [{"type": "netlist.write"}, {"type": "ledger.track"}], session_mod.current(empty, None),
                                        cancel=t["cancel"], turn_start=t["started"])
    assert refused and all("new message came first" in r for r in refused)
    assert not any("stopped by the student" in r for r in refused)
    assert not [r for r in refused if not any(s in r for s in serve._FU_SKIP)]       # never worth a follow-up turn


def test_a_real_stop_is_still_the_students_stop(empty):
    import serve
    sess = session_mod.current(empty, None)
    t = serve._new_turn()
    with serve.TURNS_LOCK:
        serve.STOP_MARKS[(empty, sess)] = t["started"] + 0.001      # the student pressed Stop
    serve.cancel_turn(t, "message")
    _, _, refused = serve.apply_actions(empty, [{"type": "netlist.write"}], sess, cancel=t["cancel"], turn_start=t["started"])
    assert refused == ["netlist.write: stopped by the student before it ran"]


def test_a_followup_cancelled_by_a_message_is_cancelled_for_that_reason():
    import serve
    key = ("p-ux1218", "s")
    t = {**serve._new_turn(), "followup": True}
    with serve.TURNS_LOCK:
        serve.TURNS[key] = t
    threading.Timer(0.05, lambda: serve._turn_end(key, t)).start()
    assert serve.cancel_followups(lambda k: k == key)
    assert serve.cancel_why(t["cancel"]) == "message"


# ---------------------------------------------------------------- 2. a greyed-out button

def _link(monkeypatch, linked):
    import serve
    monkeypatch.setattr(serve.project_mod, "altium_link", lambda p: {"project_file": "C:\\Users\\<user>\\p\\p.PrjPcb"} if linked else {})


def test_step_buttons_carry_the_pages_own_reason(empty, monkeypatch):
    import serve
    import store
    _link(monkeypatch, False)
    hidden = serve.step_buttons(empty)
    assert all(b["disabled"] and not b["shown"] and "Settings > Altium" in b["why"] for b in hidden)
    assert serve.chat_buttons_ask("hi", hidden) == "hi"            # not shown is not greyed out: AGENTS.md words the unlinked case
    _link(monkeypatch, True)
    draw = next(b for b in serve.step_buttons(empty) if b["step"] == "draw")
    assert draw["disabled"] and draw["label"] == "Draw in Altium" and draw["why"] == serve.STEP_BUTTON_WHY["draw"]
    monkeypatch.setattr(store, "sheet_ids", lambda p: ["01"])
    assert not next(b for b in serve.step_buttons(empty) if b["step"] == "draw")["disabled"]


def test_the_server_and_the_page_say_the_same_reasons():
    import serve
    for const, key in (("PV_DRAW_NO_NETLIST", "draw"), ("PV_PLACE_TARGETS", "place")):
        m = re.search(r"const %s = '([^']*)'" % const, PREVIEWS_JS)
        assert m and m.group(1) == serve.STEP_BUTTON_WHY[key], const
    assert "title: PV_DRAW_NO_NETLIST" in PREVIEWS_JS and "title: PV_PLACE_TARGETS" in PREVIEWS_JS
    labels = {step: label for step, label, _ in serve.STEP_BUTTON_LABELS}
    for step in ("draw", "place", "route"):
        assert re.search(r"%s: \{url: [^}]*?label: '%s'" % (step, re.escape(labels[step])), PREVIEWS_JS, re.S), step


def test_the_agent_is_told_which_buttons_are_greyed_out_and_why():
    import serve
    btns = [{"step": "draw", "label": "Draw in Altium", "page": "Schematic", "disabled": True, "why": serve.STEP_BUTTON_WHY["draw"]},
            {"step": "route", "label": "Route board", "page": "Layout", "disabled": False, "why": ""}]
    ask = serve.chat_buttons_ask("hi", btns)
    head = ask.split("\n")[0]
    assert ask.endswith("\nhi") and "Draw in Altium" in head and serve.STEP_BUTTON_WHY["draw"] in head and "Route board" not in head
    assert "unlocks" in head and "with replace" in head
    assert serve.chat_buttons_ask("hi", btns[1:]) == "hi"


def test_a_reply_naming_a_greyed_out_button_gets_the_reason():
    import turn_truth
    off = {"buttons": [{"label": "Draw in Altium", "disabled": True, "why": "There is no netlist sheet yet: ask the agent to write the schematic first."}]}
    on = {"buttons": [{"label": "Draw in Altium", "disabled": False, "why": ""}]}
    reply = "Press Draw in Altium again with replace."
    line = turn_truth.disabled_button_correction(reply, off)
    assert "greyed out" in line and "no netlist sheet yet" in line
    assert turn_truth.disabled_button_correction(reply, on) == ""
    assert turn_truth.disabled_button_correction("The parts are chosen.", off) == ""
    hidden = {"buttons": [{**off["buttons"][0], "shown": False}]}
    assert turn_truth.disabled_button_correction("Link the project, then press Draw in Altium.", hidden) == ""
    assert line in turn_truth.fact_lines(reply, off)


def test_the_check_reads_the_buttons_after_the_turns_actions(empty, monkeypatch):
    """A netlist written in the turn unlocks Draw: "press Draw in Altium" is then right and gets no note."""
    import serve
    import store
    _link(monkeypatch, True)
    assert next(b for b in serve._turn_facts(empty)["buttons"] if b["step"] == "draw")["disabled"]
    monkeypatch.setattr(store, "sheet_ids", lambda p: ["01"])
    assert not next(b for b in serve._turn_facts(empty)["buttons"] if b["step"] == "draw")["disabled"]


def test_the_rules_say_never_point_to_a_greyed_out_button():
    root = UI.parent / "runtime"
    agents = (root / "AGENTS.md").read_text(encoding="utf-8")
    skill = (root / "skills" / "schematic-preview" / "SKILL.md").read_text(encoding="utf-8")
    assert "greyed out cannot be pressed: never send the student to it" in agents and "name the step that unlocks it" in agents
    assert "Never send the student to a page button the turn lists as greyed out" in skill


# ---------------------------------------------------------------- 3. the BOM's Next with missing part numbers

def _bom(project, rows):
    import store
    (store.pdir(project) / "bom-log.jsonl").write_text("".join(json.dumps({"line": k, "changes": ch}) + "\n" for k, ch in rows), encoding="utf-8")


def _row(ref, **kw):
    return ref, {"refs": [ref], "qty": 1, "role": "part", **kw}


def test_lines_with_no_part_number_make_finishing_the_bom_the_next_step(empty):
    import model
    _bom(empty, [_row("U1", mpn="MCU-1", lcsc="C1", package="LQFP-32")] + [_row(f"X{i}", value="thing") for i in range(1, 12)])
    m = model.build(project=empty)
    bom = next(s for s in m["stages"] if s["id"] == "bom")
    assert bom["state"] == "issues" and bom["no_pn"] == 11 and bom["reason"] == "11 of 12 BOM lines have no part number"
    item = next(n for n in m["now"] if n["id"] == "stage:bom")
    assert item["what"] == "Find the missing part numbers (11)" and "JLC" in item["why"]
    assert "Next:" not in item["what"] and "BOM approved" not in item["what"]
    sch = next(n for n in m["now"] if n["id"] == "stage:sch")      # drawing stays a choice, and says what it means
    assert "placeholders" in sch["why"] and "11 parts" in sch["why"]
    assert [n["id"] for n in m["now"]].index("stage:bom") < [n["id"] for n in m["now"]].index("stage:sch")


def test_a_line_with_a_part_number_supplier_code_or_library_part_counts_as_filled():
    import stages
    lines = [{"key": "A", "refs": ["A"], "qty": 1, "mpn": "X"}, {"key": "B", "refs": ["B"], "qty": 1, "lcsc": "C2"},
             {"key": "C", "refs": ["C"], "qty": 1, "mpn": "-"}, {"key": "D", "refs": ["D"], "qty": 1, "dnp": True},
             {"key": "E", "refs": ["E"], "qty": 1, "package": "0603"},
             {"key": "F", "refs": ["F"], "qty": 1, "library": "review"}, {"key": "G", "refs": ["G"], "qty": 1, "library": "std"}]
    got = {l["key"]: ph for l, ph in stages.no_part_number(lines)}
    assert set(got) == {"C", "E"} and got["C"] is True and got["E"] is False     # a generated package is a real part, not a placeholder
    # F, G: no part number, but the library already holds a part for them: drawn as real parts


def test_a_full_bom_keeps_its_end_state(empty):
    import model
    _bom(empty, [_row("U1", mpn="MCU-1", lcsc="C1"), _row("R1", mpn="R-10K", lcsc="C2")])
    bom = next(s for s in model.build(project=empty)["stages"] if s["id"] == "bom")
    assert not bom.get("no_pn") and "no part number" not in bom["reason"]
