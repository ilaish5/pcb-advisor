"""Batch B4 (E2E 13/12): a clear yes with the target restated gets the redraw (C22), the chat never shows a tool id (C22), the save is tried twice
before the student is asked to press Ctrl+S (C18), and the agent rules carry the fix / split / complete-BOM rules (C17, C20, C5, C6, C19)."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import serve  # noqa: E402
from altium import bridge  # noqa: E402

Q = "Replace the drawing on sheet 02? This wipes what is drawn there (a backup is kept). Answer yes/no."


def test_yes_replace_with_target_restated_is_a_grant():
    a = {"sheet": "02", "replace": True, "student_said": "Yes, replace the drawing on sheet 02"}
    for text in ("Yes, replace the drawing on sheet 02", "yes replace the schematic of sheet 02", "Yes, replace the drawing in sheet 02 please"):
        assert serve._replace_band("draw", a, text, Q) == "grant", text
        assert not serve._replace_consent("draw", a, text, Q), text


def test_an_exception_or_condition_still_only_confirms():
    a = {"sheet": "02", "replace": True}
    for text in ("yes replace the drawing on sheet 02 except C1", "yes replace the drawing on sheet 02 but keep U1", "yes replace on"):
        assert serve._replace_band("draw", a, text, Q) == "confirm", text


def test_save_is_retried_once_before_the_student_is_asked(monkeypatch, tmp_path):
    doc = tmp_path / "02.SchDoc"
    doc.write_text("x")
    calls = {"save": 0}
    state = {"modified": 1}

    def run(cmds):
        out = []
        for c, arg in cmds:
            if c == "DOCSTATE":
                out.append(f"docstate modified={state['modified']}")
            if c == "SAVE":
                calls["save"] += 1
                if calls["save"] >= 2:          # the first save is lost, the second takes
                    state["modified"] = 0
                    doc.write_text("saved")
        return out

    monkeypatch.setattr(bridge, "run_commands", run)
    assert bridge.save_open_sheets(tmp_path / "p.PrjPcb", [doc]) == ["02.SchDoc"]
    assert calls["save"] == 2


def test_save_that_never_happens_still_asks_by_hand(monkeypatch, tmp_path):
    import pytest
    doc = tmp_path / "02.SchDoc"
    doc.write_text("x")
    monkeypatch.setattr(bridge, "run_commands", lambda cmds: [f"docstate modified=1" for c, _ in cmds if c == "DOCSTATE"])
    with pytest.raises(bridge.BridgeError, match="Ctrl\\+S"):
        bridge.save_open_sheets(tmp_path / "p.PrjPcb", [doc])


def test_chat_never_shows_a_raw_tool_id_in_english():
    js = (ROOT / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    assert "CHAT_NOT_RUN_EN" in js and "'altium.draw_schematic': 'Drawing the schematic'" in js
    assert "heldForYes" in js


def test_agent_rules_carry_the_b4_rules():
    rules = (ROOT / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    assert "Fixing: when the student asks you to fix" in rules and "Never answer with Altium chores" in rules
    assert "load caps for each crystal" in rules and "check it against the idea" in rules
    assert "fixes the card's quantity and refs to exactly that count" in rules
    assert "never stop to ask whether to split" in rules
    assert "never ask \"split?\"" in (ROOT / "runtime" / "skills" / "schematic-preview" / "SKILL.md").read_text(encoding="utf-8")


QHE = "להחליף את הציור של הגיליון? זה מוחק את מה שיש (נשמר גיבוי)."
QP = "Replace the whole placement, all 33 parts and their copper? This wipes what is there (a backup is kept)."


def test_defect1_a_hebrew_or_quoted_answer_to_the_replace_question_is_a_grant():
    d = {"sheet": "02", "replace": True}
    for text in ("כן, תחליף את הציור של הגיליון", "כן, תחליף את הציור בגיליון 02", "כן, תחליף את הציור של גיליון 02"):
        assert serve._replace_band("draw", d, text, QHE) == "grant", text
    p = {"replace": True}
    assert serve._replace_band("place", p, "Yes, replace all 33 parts and their copper", QP) == "grant"
    assert serve._replace_band("place", p, "כן, תחליף את כל 33 הרכיבים", "להחליף את כל המיקום, כל 33 הרכיבים?") == "grant"
    assert serve._replace_band("route", p, "כן, תחליף את כל המסלולים בלוח", "להחליף את כל המסלולים בלוח?") == "grant"
    # an exception / condition is still not a grant
    for text in ("כן, תחליף את הציור של הגיליון אבל תשאיר את C1", "yes replace all 33 parts and keep U1", "yes replace all parts and their copper except J1"):
        assert serve._replace_band("draw" if "הציור" in text else "place", d, text, QHE) == "confirm", text


def test_defect2_only_the_refusal_the_server_answered_is_held():
    js = (ROOT / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    assert "(m.held || []).includes(a)" in js and "m.ask && m.ask.question &&" not in js
    src = (ROOT / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert src.count('meta.setdefault("held", []).append(refused[-1])') == 2 and 'rec["held"] = list(chat_meta["held"])' in src


def test_defect3_no_tool_id_reaches_the_student_even_for_an_unknown_id():
    js = (ROOT / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    for k in ("netlist.remove", "netlist.rename", "thread.open", "library.add", "bom.delete", "board.plane_nets", "part.attach_datasheet"):
        assert f"'{k}':" in js.split("const CHAT_NOT_RUN_EN", 1)[1].split("};", 1)[0], k
    assert "chatRetryWords(a, he)" in js and "String(a).slice(0, 300)})" not in js        # Retry sends words, not the id
    assert "return he ? '\\u05e6\\u05e2\\u05d3' : 'A step';" in js                       # an id the table lacks reads "A step"


def test_defect4_the_parts_button_note_carries_the_crystal_and_boot_passives():
    from turn_effects import PARTS_TURN_NOTE
    assert "load caps" in PARTS_TURN_NOTE and "BOOT0" in PARTS_TURN_NOTE and "check the BOM against the idea" in PARTS_TURN_NOTE
    skill = (ROOT / "runtime" / "skills" / "parts-and-stock" / "SKILL.md").read_text(encoding="utf-8")
    assert "load caps of every crystal" in skill and "BOOT0 pull-down" in skill and "Only what the idea needs" not in skill


def test_defect5_the_fix_rule_does_not_promise_one_change_with_an_unapproved_netlist_write():
    rules = (ROOT / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    assert "ONE approvable change" not in rules and "never write the new part's pins in the same turn as its card" in rules
    assert "A `ledger.track` step is only for what no tool of yours can do" not in rules


def test_rereview_a_number_only_grants_for_its_own_target():
    q3 = "Replace the drawing on sheet 02? Answer yes/no."
    d = {"sheet": "02"}
    assert serve._replace_band("draw", d, "כן, תחליף את הציור בגיליון 03", q3) == "confirm"
    assert serve._replace_band("draw", d, "yes, replace the drawing on sheet 33", q3) == "confirm"
    assert serve._replace_band("draw", d, "yes, replace the drawing on sheet 02", q3) == "grant"
    qp = "Replace the whole placement, all 33 parts and their copper?"
    assert serve._replace_band("place", {}, "Yes, replace all 33 parts", qp) == "grant"
    assert serve._replace_band("place", {}, "Yes, replace all 34 parts", qp) == "confirm"


def test_rereview_one_question_per_turn_and_a_plain_file_name_is_not_a_step():
    src = (ROOT / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert src.count('"confirm" not in meta and') == 2
    meta = {}
    a = {"replace": True, "sheet": "02"}
    assert serve.replace_confirm("draw", a, "yes, replace it but keep the LEDs", meta, None, Q)
    first = dict(meta["confirm"])
    assert "confirm" in meta and first["question"]
    js = (ROOT / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
    assert ".some(k => k.split('.')[0] === m[1].split('.')[0])" in js
