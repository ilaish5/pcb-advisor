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
    assert "Fixing: when the student asks you to fix" in rules and "never answer with Altium chores" in rules
    assert "load caps for each crystal" in rules and "check it against the idea" in rules
    assert "fixes the card's quantity and refs to exactly that count" in rules
    assert "never stop to ask whether to split" in rules
    assert "never ask \"split?\"" in (ROOT / "runtime" / "skills" / "schematic-preview" / "SKILL.md").read_text(encoding="utf-8")
