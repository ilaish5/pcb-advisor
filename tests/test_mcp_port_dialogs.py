"""Dialog handling ported from altium-mcp (item 6): IDCANCEL on a #32770 box, boxes open before the step left alone, the message said."""
import random

import pytest

from altium import bridge


def box(hwnd, cls="#32770", ok_only=False, title="Question"):
    return {"hwnd": hwnd, "cls": cls, "ok_only": ok_only, "title": title, "buttons": {}, "line": f"[{cls}] {title}: OK"}


@pytest.fixture
def world(monkeypatch):
    state = {"boxes": [], "cancel": [], "enter": []}
    monkeypatch.setattr(bridge, "_dialog_boxes", lambda: list(state["boxes"]))
    monkeypatch.setattr(bridge, "_box_open", lambda hwnd: True)
    monkeypatch.setattr(bridge, "_box_text", lambda hwnd: f"message of {hwnd}")
    monkeypatch.setattr(bridge, "_post_close", state["cancel"].append)
    monkeypatch.setattr(bridge, "_post_enter", state["enter"].append)
    monkeypatch.setattr(bridge, "DIALOG_LOG", [])
    monkeypatch.setitem(bridge._RUN, "before", frozenset())
    return state


def test_a_common_dialog_gets_cancel_and_its_message_is_said(world):
    h = random.SystemRandom().randrange(1000, 10 ** 6)
    world["boxes"] = [box(h)]
    got = bridge._close_dialogs()
    assert world["cancel"] == [h] and world["enter"] == [] and f"says: message of {h}" in got[0]


def test_a_box_open_before_the_step_is_not_pressed_but_our_script_error_box_is(world, monkeypatch):
    theirs, info, error = box(5), box(6, "TMessageForm", True, "Information"), box(7, "TMessageForm", True, "Error")
    error["line"] = "[TMessageForm] Error: OK"
    monkeypatch.setitem(bridge._RUN, "before", frozenset({5, 6, 7}))
    world["boxes"] = [theirs, info, error, box(8)]
    got = bridge._close_dialogs()
    assert world["cancel"] == [8] and world["enter"] == [7]
    assert sum(line.startswith("(open before this step, not pressed)") for line in got) == 2


def test_looking_only_presses_and_reads_nothing(world, monkeypatch):
    monkeypatch.setattr(bridge, "_box_text", lambda hwnd: pytest.fail("polled while a script runs: no OCR"))
    world["boxes"] = [box(9)]
    assert bridge._close_dialogs(only_look=True) == [world["boxes"][0]["line"]] and not world["cancel"]


def test_the_reader_tries_ui_automation_before_the_ocr():
    text = (bridge.BRIDGE_DIR / "read_box.ps1").read_text(encoding="utf-8")
    assert 0 < text.index("UIAutomationClient") < text.index("Windows.Media.Ocr.OcrEngine")
    assert "ControlType]::Text" in text
