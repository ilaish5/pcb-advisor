"""Altium's own modal windows (Sign In, anything that disables the main window): refused before any step starts, in plain words,
never dismissed; the "another instance ... busy" box means the same; a half-changed board gets a one-click reload, never "close
without saving". The Windows layer is faked (a list of window records)."""
import pytest

from altium import bridge

SIGN_IN = "Altium is showing its Sign In window: sign in or close it, then click again."


def win(hwnd, title, cls="HwndWrapper[DefaultDomain;;x]", visible=True, enabled=True, owner=0):
    return {"hwnd": hwnd, "title": title, "cls": cls, "visible": visible, "enabled": enabled, "owner": owner}


MAIN_OFF = win(1, "Altium Designer", cls="TMainForm", enabled=False)


def test_sign_in_window_is_named():
    assert bridge.modal_blocker([MAIN_OFF, win(2, "Sign In", owner=1)]) == SIGN_IN


def test_sign_in_found_even_when_main_looks_enabled():
    assert bridge.modal_blocker([win(1, "Altium Designer", cls="TMainForm"), win(2, "Sign In")]) == SIGN_IN


def test_unknown_modal_names_its_title():
    got = bridge.modal_blocker([MAIN_OFF, win(2, "License Manager", owner=1)])
    assert got == "Altium has a window open that blocks it (License Manager): close it, then click again."


def test_no_modal_when_main_enabled_or_nothing_open():
    assert bridge.modal_blocker([win(1, "Altium Designer", cls="TMainForm"), win(3, "Panel", owner=1)]) == ""
    assert bridge.modal_blocker([]) == ""


def test_message_boxes_and_hidden_windows_are_not_reported_here():
    # message boxes are handled by the foreign-box path (and the script error box by the release)
    assert bridge.modal_blocker([MAIN_OFF, win(2, "Error", cls="TMessageForm", owner=1), win(3, "x", cls="#32770", owner=1)]) == ""
    assert bridge.modal_blocker([MAIN_OFF, win(2, "Sign In", visible=False)]) == ""


def test_modal_refused_before_script_is_launched(monkeypatch, tmp_path):
    launched = []
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    monkeypatch.setattr(bridge, "_server", True)
    monkeypatch.setattr(bridge, "_exe", lambda: "x2.exe")
    monkeypatch.setattr(bridge, "stage_script", lambda: "x.PrjScr")
    monkeypatch.setattr(bridge, "_running", lambda: True)
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {100})
    monkeypatch.setattr(bridge, "_dialog_boxes", lambda: [])
    monkeypatch.setattr(bridge, "_script_state", lambda: {"boxes": [], "foreign": [], "windows": []})
    monkeypatch.setattr(bridge, "_x2_windows", lambda: [MAIN_OFF, win(2, "Sign In", owner=1)])
    monkeypatch.setattr(bridge.subprocess, "Popen", lambda *a, **k: launched.append(a))
    with pytest.raises(bridge.BridgeError) as e:
        bridge.run_commands([("PROJECT", "p.PrjPcb")])
    assert str(e.value) == SIGN_IN
    assert not launched and not (tmp_path / "request.txt").exists()


def test_busy_instance_box_gets_the_plain_text():
    raw = ("Dialog: [TMessageForm] Information: OK | says: Information x There is another instance of running, but it is busy at the "
           "moment. Cannot proceed with the request. Please try again later. OK")
    assert bridge.busy_instance_box(raw)
    assert not bridge.busy_instance_box("[TMessageForm] Error: OK")
    msg = bridge.plain_blocker([], [raw])
    assert "another instance" not in msg and "TMessageForm" not in msg and msg.endswith("then click again.")


def test_plain_blocker_prefers_the_modal_window():
    assert bridge.plain_blocker([MAIN_OFF, win(2, "Sign In", owner=1)], ["x busy"]) == SIGN_IN


def test_dismissers_never_touch_a_modal_window(monkeypatch):
    # _close_dialogs only walks _dialog_boxes() (#32770 / TMessageForm): a WPF Sign In window is not among them
    monkeypatch.setattr(bridge, "_x2_windows", lambda: [MAIN_OFF, win(2, "Sign In", owner=1)])
    pressed = []
    monkeypatch.setattr(bridge, "_post_close", lambda h: pressed.append(h))
    monkeypatch.setattr(bridge, "_post_enter", lambda h: pressed.append(h))
    monkeypatch.setattr(bridge, "_dialog_boxes", lambda: [])
    bridge._close_dialogs()
    assert pressed == []


def test_half_changed_board_offers_reload_not_manual_close(monkeypatch):
    def refuse(cmds, **kw):
        raise bridge.BridgeError("closed")
    monkeypatch.setattr(bridge, "run_commands", refuse)
    err = bridge._half_changed(bridge.BridgeError("placing stopped."), "p.PrjPcb", "b.PcbDoc", "placed")
    assert isinstance(err, bridge.BoardHalfChanged) and err.reload_offer
    assert "WITHOUT" not in str(err) and "Reload the board from disk" in str(err)


def test_half_changed_board_that_was_closed_says_so(monkeypatch):
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: [])
    err = bridge._half_changed(bridge.BridgeError("placing stopped."), "p.PrjPcb", "b.PcbDoc", "placed")
    assert not getattr(err, "reload_offer", False) and "closed in Altium without saving" in str(err)


def test_reload_board_uses_the_existing_revert(monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: calls.append(cmds) or [])
    monkeypatch.setattr(bridge, "_linked", lambda p: "PRJ")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: "BOARD")
    bridge.reload_board("proj")
    assert calls == [[("PROJECT", "PRJ"), ("REVERT", "BOARD")]]


def test_no_hand_close_text_left_in_the_bridge():
    import pathlib
    assert "WITHOUT saving" not in pathlib.Path(bridge.__file__).read_text(encoding="utf-8")


def test_serve_and_page_carry_the_reload_offer():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    serve = (root / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert 'body["reload_offer"] = True' in serve and "/api/altium/reload-board" in serve
    assert "altium-reload-board" in (root / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
