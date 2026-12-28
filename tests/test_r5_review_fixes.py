"""R5 review fixes, tested by what they DO: the ledger as a store (one item per reply, atomic, a damaged file is an error), the DRC record of a
rejected route, the end line of a turn, the reason a risk needs, and the chat text functions run in node. All text here is written for these tests."""
import json
import pathlib
import shutil
import subprocess

import pytest

import board_results
import ledger
import route_outcome
import turn_effects
from test_chat_turns import call, server  # noqa: F401

ROOT = pathlib.Path(__file__).resolve().parent.parent
NODE = shutil.which("node")


# ---------------------------------------------------------------- one item per reply
REPLY = ("Two things need your hands. In Altium, move C3 away from U1 so the pads clear. "
         "Then drag the track on net VBUS by hand so it stays 0.3 mm from J2.")


def test_one_reply_makes_one_item_with_every_part_it_names(empty):
    items = ledger.track_advice(empty, REPLY)
    assert len(items) == 1
    doc = ledger.load(empty)
    assert len(doc["items"]) == 1
    it = doc["items"][0]
    assert it["kind"] == "hand_step" and it["state"] == "open"
    assert {"C3", "U1", "J2"} <= set(it["refs"])


def test_the_annotated_and_the_stored_reply_are_the_same_item(empty):
    ledger.add(empty, "k-r", "hand_step", "Move C3 away from U1", source="agent")
    text, ids = ledger.annotate_reply(empty, REPLY, ["ledger.track:F-001"])
    assert ids == ["F-001"] and "Tracked on your Findings list" in text
    ledger.backfill(empty)                                 # the stored chat adds nothing: a sentence is not a finding
    assert len(ledger.load(empty)["items"]) == 1


def test_backfill_does_not_add_what_is_tracked_nor_reopen_what_was_done(empty):
    import store
    ledger.add(empty, "k-r", "hand_step", "Move C3 away from U1", source="agent")
    text, ids = ledger.annotate_reply(empty, REPLY, ["ledger.track:F-001"])
    chats = store.pdir(empty) / "chats"
    chats.mkdir(parents=True, exist_ok=True)
    (chats / "s1.jsonl").write_text(json.dumps({"role": "agent", "text": text, "ts": "t"}) + "\n", encoding="utf-8")
    ledger.accept(empty, ids[0], "I moved it myself and checked the gap")
    ledger.view(empty)
    doc = ledger.load(empty)
    assert len(doc["items"]) == 1 and doc["items"][0]["state"] == "accepted"


@pytest.mark.parametrize("sentence", [
    "I will run the DRC in Altium now and tell you what it says.",
    "You don't need to do anything by hand, the tool does it for you.",
    "Do you want me to move C3 in Altium myself?",
])
def test_a_sentence_that_asks_nothing_of_the_student_is_not_an_item(empty, sentence):
    assert ledger.track_advice(empty, sentence) == []
    assert ledger.load(empty)["items"] == []


@pytest.mark.parametrize("sentence", [
    "Put thermal vias next to the exposed pad of U3 for the heat.",
    "Place the thermal vias beside the pad, not in it.",
])
def test_advice_next_to_a_pad_is_not_a_via_in_pad(sentence):
    assert not ledger.advice_conflict(sentence)


def test_advice_for_a_via_in_the_pad_is_still_flagged():
    assert ledger.advice_conflict("Add thermal vias inside the exposed pad of U3.")


def test_a_manual_item_can_be_closed_by_the_student_with_a_reason(empty):
    items = ledger.track_advice(empty, REPLY)
    done = ledger.accept(empty, items[0]["id"], "done by hand, checked on the board")
    assert done["state"] == "accepted" and done["reason"]


# ---------------------------------------------------------------- the store
def test_a_damaged_ledger_is_an_error_the_student_sees_never_an_empty_list(empty, server):  # noqa: F811
    ledger.add(empty, "k", "hand_step", "Move C3 away from U1 by hand", page="pcb")
    p = ledger._path(empty)
    good = p.read_text(encoding="utf-8")
    p.write_text(good[: len(good) // 2], encoding="utf-8")        # a torn write
    with pytest.raises(ledger.LedgerCorrupt):
        ledger.load(empty)
    with pytest.raises(ledger.LedgerCorrupt):
        ledger.add(empty, "k2", "hand_step", "Another step by hand in Altium", page="pcb")
    assert p.read_text(encoding="utf-8") == good[: len(good) // 2]        # nothing was written over it
    code, body = call(server, "GET", "/api/ledger", empty)
    assert code == 500 and "damaged" in json.dumps(body)
    text, ids = ledger.annotate_reply(empty, REPLY)
    assert ids == [] and "Nothing in this reply was added" in text


def test_the_ledger_is_written_whole_and_swapped_in(empty, monkeypatch):
    seen = []
    real = ledger.os.replace
    monkeypatch.setattr(ledger.os, "replace", lambda a, b: (seen.append((pathlib.Path(a).name, pathlib.Path(b).name)), real(a, b))[1])
    ledger.add(empty, "k", "hand_step", "Move C3 away from U1 by hand", page="pcb")
    assert seen and seen[-1][1] == "ledger.json" and seen[-1][0] != "ledger.json"
    assert not list(ledger._path(empty).parent.glob("*.tmp"))


# ---------------------------------------------------------------- a rejected route
def _pcb(monkeypatch, sha):
    import lineage
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: pathlib.Path("b.PcbDoc"))
    monkeypatch.setattr(lineage, "sha256_file", lambda p: sha)


def test_a_rejected_route_does_not_stamp_its_drc_on_the_restored_file(empty, monkeypatch):
    _pcb(monkeypatch, "r" * 64)
    res = {"restored": True, "drc_total": 7, "drc_rules": {"Clearance": 7}, "drc_clean": False, "drc_complete": True}
    rec = board_results.record(empty, "route", res)
    assert rec["drc"] is None and rec["rejected"] is True
    assert board_results.latest(empty)["board_check"] is None


def test_an_accepted_route_records_its_drc_on_the_file_it_checked(empty, monkeypatch):
    _pcb(monkeypatch, "n" * 64)
    res = {"restored": False, "drc_total": 0, "drc_rules": {}, "drc_clean": True, "drc_complete": True}
    rec = board_results.record(empty, "route", res)
    assert rec["drc"]["clean"] is True and rec["pcb_sha256"] == "n" * 64


def test_a_rejected_route_never_closes_or_opens_findings(empty, monkeypatch):
    _pcb(monkeypatch, "r" * 64)
    it = ledger.add(empty, "d1", "drc", "DRC Clearance: 2 violations", page="pcb", check={"type": "drc_rule", "rule": "Clearance"})
    board_results.record(empty, "route", {"restored": True, "drc_total": 0, "drc_rules": {}, "drc_clean": True, "drc_complete": True})
    ledger.sync_drc(empty)
    assert ledger.load(empty)["items"][0]["id"] == it["id"] and ledger.load(empty)["items"][0]["state"] == "open"


def test_the_end_line_of_a_turn_does_not_say_a_rejected_route_was_done():
    line = turn_effects.text([], ["altium.route_pcb: The route was rejected and the board restored from backup. It stays as it was."])
    assert "Changed in this turn" not in line and "routed the board" not in line
    assert "Did not run" in line and "routing the board" in line and "Nothing was changed" in line


def test_a_restore_that_could_not_be_confirmed_has_its_own_message(empty, tmp_path):
    import route_outcome
    o = route_outcome.build(empty, {"restored": True, "backup": str(tmp_path / "nope"), "drc_violations": ["x"], "drc_violations_before": [],
                                    "drc_after": {}, "drc_before": {}}, pcb=tmp_path / "missing.PcbDoc")
    assert o and o["rejected"] is True and o["restored"] is False
    assert "confirm" in o["message"].lower() and not route_outcome.has_noise(o["message"])


# ---------------------------------------------------------------- a reason is a reason
@pytest.mark.parametrize("reason", [None, "", "  ", "ok"])
@pytest.mark.parametrize("path", ["/api/pins/accept", "/api/pins/confirm"])
def test_accepting_a_risk_needs_a_reason_the_student_wrote(server, empty, path, reason):  # noqa: F811
    from test_pin_decisions import _sheet
    _sheet(empty)
    body = {"line": "U1"} if reason is None else {"line": "U1", "reason": reason}
    assert call(server, "POST", path, empty, body)[0] == 400


def test_accept_all_without_a_reason_is_refused(server, empty):  # noqa: F811
    from test_pin_decisions import _sheet
    _sheet(empty)
    assert call(server, "POST", "/api/pins/accept-all", empty, {"confirm": True})[0] == 400


def test_a_decision_with_no_reason_and_no_evidence_is_never_given_one():
    import pin_decisions
    assert pin_decisions._evidence_words({"basis": "blind"}) == ""
    assert "datasheet.pdf" in pin_decisions._evidence_words({"evidence": [{"doc": "datasheet.pdf", "page": 3}]})


# ---------------------------------------------------------------- the chat text functions, run in node
def _node(js):
    r = subprocess.run([NODE, "-e", js], capture_output=True, text=True, cwd=str(ROOT))
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _extract(path, name):
    src = (ROOT / "ui" / "js" / path).read_text(encoding="utf-8")
    i = src.index(f"function {name}(")
    j = src.index("\n}\n", i) + 2
    return src[i:j]


needs_node = pytest.mark.skipif(not NODE, reason="node is not installed")


@needs_node
def test_a_table_row_keeps_the_pipe_inside_a_source_marker():
    chat = (ROOT / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    i = chat.index("const CHAT_SCRUB")
    j = chat.index("];", i) + 2
    js = chat[i:j] + _extract("chat.js", "chatScrub") + """
    const out = chatScrub('| Part | Where |\\n|---|---|\\n| U1 | {{src:a.pdf|p. 3}} |');
    console.log(JSON.stringify(out));"""
    out = _node(js)
    assert "{{src:a.pdf|p. 3}}" in out and "U1" in out and "---" not in out


@needs_node
def test_a_button_puts_its_ledger_id_in_a_data_attribute_not_the_html_id():
    kit = (ROOT / "ui" / "js" / "kit.js").read_text(encoding="utf-8")
    i = kit.index("function kattrs(")
    js = ("const kesc = s => String(s ?? '').replace(/[&<>\"']/g, c => '&#' + c.charCodeAt(0) + ';');\nconst icon = () => '';\n"
          + _extract("kit.js", "kattrs") + _extract("kit.js", "btn")
          + "\nconsole.log(JSON.stringify(btn('Done', {act: 'ledger-done', lid: 'F-007'})));")
    assert kit and i >= 0
    html = _node(js)
    assert 'data-lid="F-007"' in html and ' id="' not in html


# ---------------------------------------------------------------- U4 through the REAL route_pcb error path (a fake Altium underneath)
LINES = [
    "Clearance Constraint: (0.100mm < 0.127mm) Between Pad J3-1(10mm,5mm) on Top Layer And Pad J3-2(10mm,6mm) on Top Layer",
    "Clearance Constraint: (0.100mm < 0.127mm) Between Pad J3-1(10mm,5mm) on Top Layer And Pad J3-2(10mm,6mm) on Top Layer",
]


def _fake_route(monkeypatch, tmp_path, empty, restored_ok=True):
    from altium import bridge
    import lineage
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"board-v1")
    bk = tmp_path / "bk"
    bk.mkdir()
    (bk / "b.PcbDoc").write_bytes(b"board-v1" if restored_ok else b"other")
    monkeypatch.setattr(bridge, "_linked", lambda p: "x.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: pcb)
    monkeypatch.setattr(bridge, "rules_missing", lambda p: [])
    monkeypatch.setattr(bridge, "capabilities_cached", lambda: None)
    monkeypatch.setattr(bridge, "net_current_inputs", lambda p, strict=True: {"currents": {}, "estimates": {}, "copper": {}})
    monkeypatch.setattr(bridge, "_log", lambda *a, **k: None)
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: pcb)
    res = {"routed": ["N1"], "failed": [], "tracks": 4, "vias": 0, "backup": str(bk), "problems": ["2 new clearance violations"], "restored": True,
           "written": True, "drc_before": {}, "drc_after": {"Clearance": 2}, "drc_line": "Clearance 2", "widths": {}, "summary": "raw altium text",
           "drc_violations": LINES, "drc_violations_before": []}
    monkeypatch.setattr(bridge, "route_on", lambda *a, **k: dict(res))
    return bridge, pcb


def test_a_route_altium_rejects_reaches_the_student_as_pairs_a_checked_restore_and_a_finding(empty, tmp_path, monkeypatch):
    import serve
    bridge, pcb = _fake_route(monkeypatch, tmp_path, empty)
    with pytest.raises(bridge.BridgeError) as ei:
        bridge.route_pcb(empty)
    out = serve._rejected_route(empty, ei.value)
    assert out and out["count"] == 2 and "J3-1" in out["cause_text"]
    assert out["restored"] is True and "Restored from backup" in out["message"] and out["next"]
    assert out["ledger_id"] and ledger.load(empty)["items"][0]["id"] == out["ledger_id"]
    rec = board_results.records(empty)[-1]
    assert rec["op"] == "route" and rec["rejected"] is True and rec["drc"] is None
    code, body = serve._step_failed(empty, "s", "route", [], serve._CONSENT_ACTION["route"], ei.value, False)
    assert code == 400 and body["outcome"]["count"] == 2 and "Restored from backup" in body["error"]


def test_a_restore_that_differs_from_the_backup_is_not_called_restored(empty, tmp_path, monkeypatch):
    import serve
    bridge, pcb = _fake_route(monkeypatch, tmp_path, empty, restored_ok=False)
    with pytest.raises(bridge.BridgeError) as ei:
        bridge.route_pcb(empty)
    out = serve._rejected_route(empty, ei.value)
    assert out["restored"] is False and "could NOT be confirmed" in out["message"]


# ---------------------------------------------------------------- N2-N7
def test_a_cannot_in_one_clause_does_not_hide_the_step_in_the_next():
    steps = ledger.hand_steps("I can't move parts for you, so move C3 away from U1 by hand in Altium.")
    assert len(steps) == 1 and "C3" in steps[0]


@pytest.mark.parametrize("text", ["Could you redo the placement?", "Can you route the board?", "תוכל לנתב את הלוח?", "תנתב את הלוח?", "תמקם את הרכיבים?"])
def test_a_polite_request_to_act_is_not_a_review_question(text):
    assert not turn_effects.is_review(text)


@pytest.mark.parametrize("text", ["What is wrong with the clearance on J3?", "How do I fix the short?", "למה הלוח לא עובר בדיקה?"])
def test_a_real_question_is_still_a_review(text):
    assert turn_effects.is_review(text)


def test_two_hebrew_titles_are_two_items(empty):
    a = ledger.add(empty, ledger.key_of("הזז את הקבל ליד השבב"), "hand_step", "הזז את הקבל ליד השבב", page="pcb")
    b = ledger.add(empty, ledger.key_of("הרחב את המסלול של החשמל"), "hand_step", "הרחב את המסלול של החשמל", page="pcb")
    assert a["id"] != b["id"]


def test_advice_that_breaks_a_rule_reaches_the_student_even_when_it_is_no_hand_step(empty):
    text, ids = ledger.annotate_reply(empty, "Place two vias in the exposed pad of U3 to carry the heat away.")
    assert "Do not follow the advice" in text and "via" in text.lower()


def test_advice_said_again_after_it_was_closed_is_an_open_item_again(empty):
    first = ledger.track_advice(empty, REPLY)[0]
    doc = ledger.load(empty)
    doc["items"][0]["state"] = "closed"
    ledger._save(empty, doc)
    again = ledger.track_advice(empty, REPLY)[0]
    assert again["id"] == first["id"] and again["state"] == "open"
    assert [i["state"] for i in ledger.load(empty)["items"]] == ["open"]


def test_the_end_line_names_what_did_not_run_and_keeps_the_reason():
    line = turn_effects.text([], ["idea.propose: not run. The student asked a question, so nothing was changed."])
    assert "adding a requirement" in line and "added a requirement" not in line
    assert "asked a question" in line


# ---------------------------------------------------------------- the chat answer buttons act (node)
@needs_node
def test_an_answer_button_and_retry_send_without_the_read_only_chip_flag():
    chat = (ROOT / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    i = chat.index("onAct('suggest'")
    suggest = chat[i:chat.index("\n", i)]
    k = chat.index("onAct('retry'")
    retry = chat[k:chat.index("\n});", k) + 4]
    js = ("const calls = []; const ACTIONS = {}; const onAct = (n, f) => { ACTIONS[n] = f; };\n"
          "const send = async (t, o) => { calls.push([t, o]); }; let chatError = null; const $ = () => null; const chatAutosize = () => {};\n"
          "const chatCurrentError = () => ({text: 'ask again', ctx: null}); const chatLastUser = () => null; const chatCtxOf = () => null;\n"
          + suggest + "\n" + retry + "\n"
          "(async () => { await ACTIONS.suggest({}, {answer: '1', text: 'Yes'}); await ACTIONS.retry({}, {}); await ACTIONS.suggest({}, {text: 'What is wrong?'});\n"
          "console.log(JSON.stringify(calls)); })();")
    calls = _node(js)
    assert calls[0] == ["Yes", {"answer": True}]          # an answer acts, and says it is the student's answer to the agent's question (H23)
    assert calls[1][0] == "ask again" and not (calls[1][1] or {}).get("chip")       # Retry acts
    assert calls[2][1] == {"chip": True}                    # a suggestion chip is read-only


# ---------------------------------------------------------------- E2E 2026-12-07 A20-A22: only open connections were wrong
# the lines as bridge.parse_drc builds them: "<rule column>: <message>"
UNROUTED = ["Un-Routed Net Constraint ( (All) ): Un-Routed Net Constraint: Net GND Between Pad J1-1(562.205mil,314.961mil) on Multi-Layer And Pad U1-3(787.4mil,196.85mil) on Top Layer",
            "Un-Routed Net Constraint ( (All) ): Un-Routed Net Constraint: Net VCC Between Pad J1-2(562.205mil,354.331mil) on Multi-Layer And Pad U2-4(787.4mil,236.22mil) on Top Layer"]
SILK6 = ["Silk To Solder Mask (Clearance=6mil) (All),(All): Silk To Solder Mask Clearance Constraint: Between Track (1mm,1mm)(2mm,1mm) on Top Overlay And Pad U1-3(2mm,2mm) on Top Layer"] * 6


def _open_only(monkeypatch, tmp_path, empty, **over):
    bridge, pcb = _fake_route(monkeypatch, tmp_path, empty)
    res = {"routed": [f"N{i}" for i in range(35)], "failed": [], "tracks": 621, "vias": 139, "saved_open": [], "backup": str(tmp_path / "bk"), "widths": {}, "drills": [], "drc_line": "Un-Routed 3", "summary": "35 nets routed", "problems": ["Altium's design rule check reports 3 un-routed connections"],
           "restored": True, "written": True, "drc_before": {}, "drc_after": {"Un-Routed Net": 3, "Silk To Solder Mask Clearance": 6},
           "drc_violations": UNROUTED + SILK6, "drc_violations_before": []}
    res.update(over)
    monkeypatch.setattr(bridge, "route_on", lambda *a, **k: dict(res))
    return bridge, pcb


def test_route_rejected_for_open_connections_names_the_nets_and_what_the_router_did(empty, tmp_path, monkeypatch):
    import serve
    bridge, pcb = _open_only(monkeypatch, tmp_path, empty)
    with pytest.raises(bridge.BridgeError) as ei:
        bridge.route_pcb(empty)
    assert ei.value.open_nets == ["GND", "VCC"]
    out = serve._rejected_route(empty, ei.value)
    assert out["kind"] == "open_nets" and "GND" in out["title"] and "silk" not in out["cause_text"].lower()
    assert "all 35 nets" in out["cause_text"] and "621 tracks" in out["cause_text"] and "routed board" in out["cause_text"]
    assert "J1-1" in out["cause_text"] and "mil" not in out["cause_text"] and "GND: pad J1-1 to pad U1-3" in out["cause_text"]
    assert out["count"] == 3 and "Constraint:" not in out["title"]
    part = [n for n in out["next"] if n["id"] == "partial"][0]
    assert "GND" in part["label"] and "failed" not in part["label"] and part["label"].startswith("Route again")
    assert "copper" not in out["cause_text"].lower()


def test_keep_partial_keeps_the_copper_and_names_the_open_nets(empty, tmp_path, monkeypatch):
    bridge, pcb = _open_only(monkeypatch, tmp_path, empty, restored=False)
    monkeypatch.setattr(bridge, "design_problems", lambda p: [])
    monkeypatch.setattr(bridge, "_record_board_facts", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "board_layers", type("B", (), {"stored_problem": staticmethod(lambda b: "")}))
    import readiness
    monkeypatch.setattr(readiness, "usual_board", lambda p: None)
    from altium import netcurrent
    monkeypatch.setattr(netcurrent, "width_warnings", lambda w: [])
    res = bridge.route_pcb(empty, keep_partial=True)
    assert res["restored"] is False and res["open_nets"] == ["GND", "VCC"] and "GND, VCC" in res["summary"]


def test_narrow_only_keep_partial_does_not_claim_open_nets(empty, tmp_path, monkeypatch):
    bridge, pcb = _open_only(monkeypatch, tmp_path, empty, restored=False, drc_violations=[], drc_after={}, problems=["too narrow: net 5V is drawn 0.2 mm"])
    with pytest.raises(bridge.BridgeError) as ei:
        bridge.route_pcb(empty, keep_partial=True)
    assert "left open" not in str(ei.value) and not getattr(ei.value, "open_nets", None)


def test_a_new_clearance_line_next_to_silk_is_still_a_drc_rejection_and_silk_is_not_counted(empty, tmp_path):
    pcb, res = _res_for(tmp_path)
    res.update(drc_violations=LINES + SILK6, drc_violations_before=[], drc_after={"Clearance": 2, "Silk To Solder Mask Clearance": 6}, drc_before={},
               problems=["2 new clearance violations"])
    o = route_outcome.build(empty, res, pcb=pcb)
    assert o["kind"] == "drc" and o["count"] == 2 and "Silk" not in o["cause_text"]


def test_a_changed_clearance_line_with_the_same_count_is_not_blamed(empty, tmp_path):
    pcb, res = _res_for(tmp_path)
    res.update(drc_violations=LINES, drc_violations_before=["Clearance Constraint: other text"] * 2, drc_after={"Clearance": 2}, drc_before={"Clearance": 2},
               problems=["Altium's design rule check reports 1 un-routed connections"])
    assert route_outcome.new_lines(res) == []


def _res_for(tmp_path):
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"board-v1")
    bk = tmp_path / "bk"
    bk.mkdir()
    (bk / "b.PcbDoc").write_bytes(b"board-v1")
    return pcb, {"restored": True, "backup": str(bk), "summary": "raw"}


def test_the_real_report_gives_the_real_net_names():
    """tests/fixtures/drc/unrouted-20.txt through parse_drc, then the one parser (it once read "Constraint:" as the net)."""
    from altium import bridge
    import violation_pairs as vp
    fx = pathlib.Path(__file__).parent / "fixtures" / "drc" / "unrouted-20.txt"
    drc = bridge.parse_drc(fx)
    assert [n for n, _ in vp.unrouted(drc["violations"])] == ["+5V", "GND", "+3V3", "LED_A"]
    assert vp.unrouted(drc["violations"])[0][1] == "pad C1-1 to pad U1-3"


@pytest.mark.route_gate
def test_store_reads_the_open_nets_with_the_same_parser(monkeypatch):
    import store
    from altium import bridge
    fx = pathlib.Path(__file__).parent / "fixtures" / "drc" / "unrouted-20.txt"
    drc = bridge.parse_drc(fx)
    drc["unrouted"] = 12
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": {"drc": drc}})
    assert store.route_state("x")["open_nets"] == ["+5V", "GND", "+3V3", "LED_A"]


def test_the_working_line_says_the_routers_result_not_a_stale_heartbeat():
    from altium import bridge
    seen = []
    with bridge.progress_to(seen.append):
        bridge.progress_fn()({"text": "Routing: 24 of 35 nets routed", "done": 24, "total": 35})
        assert bridge._PROGRESS.box["count"] == (24, 35)
        bridge.progress_fn()({"text": "Drawing 621 tracks and 139 vias in Altium (35 of 35 nets routed)", "done": 35, "total": 35})   # what route_on reports after plan_routes
        assert bridge._PROGRESS.box["count"] == (35, 35)
        assert bridge.working_text(bridge._PROGRESS.box["count"], 0) == "Altium is working, router: 35 of 35 nets routed"
    assert bridge.working_text(None, 12) == "Altium is working (no news from it for 12 s)"


def test_a_drc_finding_inside_one_part_says_it_is_the_library_footprint(empty, monkeypatch):
    _pcb(monkeypatch, "f" * 64)
    lines = ["Minimum Solder Mask Sliver (Gap=6mil) (All),(All): Between Pad J1-%d(1mm,1mm) on Top Layer And Pad J1-%d(1.4mm,1mm) on Top Layer" % (i, i + 1)
             for i in range(1, 4)]
    board_results.record(empty, "drc", {"total": 3, "rules": {"Minimum Solder Mask Sliver (Gap=6mil) (All),(All)": 3},
                                        "violations": lines, "clean": False, "complete": True})
    ledger.sync_drc(empty)
    item = [i for i in ledger.load(empty)["items"] if i["kind"] == "drc"][0]
    assert item["detail"].startswith("Library footprint, not the routing: 3 of 3 listed are inside the pads of J1 (3)")


_SLIVER = "Minimum Solder Mask Sliver Constraint: (%s < 6mil) Between Pad J1-A5(1mm,1mm) on Top Layer And Pad J1-A6(1.4mm,1mm) on Top Layer [Top Solder] Mask Sliver [%s]"
_RING = "Minimum Annular Ring Constraint: (7.874mil < 8mil) Pad J1-13(2mm,2mm) on Multi-Layer Actual Hole Size = 24mil"
_OPEN = "Un-Routed Net Constraint: Net GND Between Pad J1-A1(1mm,1mm) on Multi-Layer And Pad J1-B12(2mm,1mm) on Multi-Layer"


def _drc_items(empty):
    return {i["check"]["rule"]: i for i in ledger.load(empty)["items"] if i["kind"] == "drc"}


def test_an_open_connection_between_pads_of_one_part_is_never_called_library(empty, monkeypatch):
    _pcb(monkeypatch, "a" * 64)
    sliver = _SLIVER % ("3.858mil", "3.858mil")
    board_results.record(empty, "drc", {"total": 3, "rules": {"Minimum Solder Mask Sliver Constraint (Gap=6mil)": 1, "Un-Routed Net Constraint": 2},
                                        "violations": [sliver, _OPEN, _OPEN.replace("B12", "B9")], "clean": False, "complete": True})
    ledger.sync_drc(empty)
    items = _drc_items(empty)
    assert "Library footprint" not in items["Un-Routed Net"]["detail"]
    assert items["Un-Routed Net"]["severity"] == "block"
    assert items["Minimum Solder Mask Sliver"]["detail"].startswith("Library footprint, not the routing")


def test_library_note_tells_lines_within_the_fab_minimum_from_those_below_it(empty, monkeypatch):
    _pcb(monkeypatch, "b" * 64)
    lines = [_SLIVER % ("3.858mil", "3.858mil"), _SLIVER % ("3.858mil", "3.858mil"), _SLIVER % ("4.646mil", "4.646mil"),
             "Minimum Solder Mask Sliver Constraint: Between Pad J1-A7(1mm,1mm) on Top Layer And Pad J1-A8(1.4mm,1mm) on Top Layer"]
    board_results.record(empty, "drc", {"total": 4, "rules": {"Minimum Solder Mask Sliver Constraint (Gap=6mil)": 4}, "violations": lines,
                                        "clean": False, "complete": True})
    ledger.sync_drc(empty)
    d = _drc_items(empty)["Minimum Solder Mask Sliver"]["detail"]
    assert "4 of 4 listed are inside the pads of J1" in d
    assert "1 within the fab minimum (can be accepted)" in d and "2 below the fab minimum (fix these)" in d
    assert "1 with no measured value to judge" in d


def test_a_ring_at_0_20_mm_is_within_the_fab_minimum(empty, monkeypatch):
    _pcb(monkeypatch, "c" * 64)
    board_results.record(empty, "drc", {"total": 1, "rules": {"Minimum Annular Ring Constraint (Minimum=8mil) (IsPad)": 1}, "violations": [_RING],
                                        "clean": False, "complete": True})
    ledger.sync_drc(empty)
    d = _drc_items(empty)["Minimum Annular Ring"]["detail"]
    assert d.startswith("Library footprint, not the routing: 1 of 1") and "1 within the fab minimum (can be accepted)" in d and "below the fab" not in d
