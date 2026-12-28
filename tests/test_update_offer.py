"""Altium's update offer is answered No (never Yes, never Enter), and only when its painted text was read and says so."""
import pytest

from altium import bridge

OFFER = "Confirm There is an update 26.12.2.9 available for Altium Designer. Would like to review and install it? x Settings Yes No"


def box(**more):
    return dict({"hwnd": 11, "cls": "TMessageForm", "title": "Confirm", "ok_only": False, "buttons": {"&Yes": 21, "&No": 22},
                 "line": "[TMessageForm] Confirm: &Yes / &No"}, **more)


@pytest.fixture
def altium(monkeypatch):
    state = {"boxes": [box()], "text": OFFER, "clicked": []}

    def click(hwnd):
        state["clicked"].append(hwnd)
        state["boxes"] = state["boxes"][1:]

    monkeypatch.setattr(bridge, "_dialog_boxes", lambda: list(state["boxes"]))
    monkeypatch.setattr(bridge, "_box_text", lambda hwnd: state["text"])
    monkeypatch.setattr(bridge, "_click", click)
    monkeypatch.setattr(bridge, "_box_open", lambda hwnd: any(b["hwnd"] == hwnd for b in state["boxes"]))
    monkeypatch.setattr(bridge.time, "sleep", lambda s: None)
    monkeypatch.setattr(bridge, "_post_enter", lambda hwnd: pytest.fail("Enter would answer Yes"))
    monkeypatch.setattr(bridge.runlog, "event", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "PREFLIGHT_NOTES", [])
    monkeypatch.setattr(bridge, "DIALOG_LOG", [])
    return state


def test_the_update_offer_is_declined_before_a_command_and_the_student_is_told(altium):
    bridge.preflight(strict=True)          # raised "A message box is open in Altium" before
    assert altium["clicked"] == [22] and bridge.PREFLIGHT_NOTES[-1][1] == bridge.UPDATE_DECLINED


@pytest.mark.parametrize("text", ["", "Confirm Save changes to board.PcbDoc? Yes No",
                                  "Confirm There is an update available for the library. Install it? Yes No",
                                  "Confirm Delete the project and install Altium Designer? Yes No"])
def test_any_other_question_or_an_unread_one_is_never_pressed(altium, text):
    altium["text"] = text
    with pytest.raises(bridge.BridgeError, match="message box is open"):
        bridge.preflight(strict=True)
    assert altium["clicked"] == []


@pytest.mark.parametrize("other", [{"title": "Warning"}, {"cls": "#32770"}, {"buttons": {"&Yes": 21, "&No": 22, "&Cancel": 24}}])
def test_only_a_yes_no_confirm_box_is_read(altium, other):
    altium["boxes"] = [box(**other)]
    assert not bridge.decline_update_offer() and altium["clicked"] == []


def test_the_extensions_offer_that_follows_is_declined_too(altium):
    second = "Confirm There are new versions of extensions available. x Settings Would like to review and install them? Yes No"
    altium["boxes"] = [box(), box(hwnd=12, buttons={"&Yes": 31, "&No": 32})]
    texts = {11: OFFER, 12: second.replace("x Settings ", "")}
    bridge._box_text = lambda hwnd: texts[hwnd]          # monkeypatched already: restored by the fixture
    bridge.preflight(strict=True)
    assert altium["clicked"] == [22, 32] and len(bridge.PREFLIGHT_NOTES) == 1


def test_the_reader_script_is_shipped():
    assert (bridge.BRIDGE_DIR / "read_box.ps1").is_file()
