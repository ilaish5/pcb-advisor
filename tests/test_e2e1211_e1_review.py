"""Review fixes of lane E1: closed does not gate, unreadable is unknown, Sign In (HwndWrapper, not owned) is refused at once, E-#1 on the real path."""
import pytest

import stages
from altium import bridge
from test_e2e1208_s1 import _all, _s


def win(hwnd, title, cls="HwndWrapper[DefaultDomain;;x]", visible=True, enabled=True, owner=0):
    return {"hwnd": hwnd, "title": title, "cls": cls, "visible": visible, "enabled": enabled, "owner": owner}


def test_closed_on_windows_does_not_gate():
    r = bridge.classify_reach(True, [], [], "")
    assert r["reachable"] is True and r["state"] == "closed"


def test_unreadable_is_unknown_not_down():
    assert bridge.classify_reach(True, None, None, "")["reachable"] is None
    assert bridge.classify_reach(True, {1}, None, "")["reachable"] is None
    assert bridge.classify_reach(True, {1}, [], "")["state"] == "starting"


def test_modal_names_the_window_and_unsupported_is_dev_detail():
    r = bridge.classify_reach(True, {1}, ["x"], bridge.SIGN_IN_OPEN)
    assert r["reachable"] is False and r["reason"] == bridge.SIGN_IN_OPEN
    u = bridge.classify_reach(False, None, [], "")
    assert u["reachable"] is False and "Windows" not in u["reason"] + u["action"]


def test_live_sign_in_window_is_a_blocker_even_when_not_owned_by_main():
    wins = [win(1, "Altium Designer", cls="TMainForm", enabled=False), win(2, "Sign In")]
    assert bridge.modal_blocker(wins) == bridge.SIGN_IN_OPEN
    assert "offline" in bridge.SIGN_IN_OPEN
    assert bridge.classify_reach(True, {1}, ["Altium Designer"], bridge.modal_blocker(wins))["state"] == "modal"


def test_sign_in_is_refused_before_any_wait_or_launch(monkeypatch, tmp_path):
    def boom(*a, **k):
        raise AssertionError("waited or launched")
    monkeypatch.setattr(bridge, "_x2_windows", lambda: [win(1, "Altium Designer", cls="TMainForm", enabled=False), win(2, "Sign In")])
    monkeypatch.setattr(bridge, "_exe", lambda: "x")
    monkeypatch.setattr(bridge, "stage_script", lambda: tmp_path / "s")
    monkeypatch.setattr(bridge, "_running", lambda: True)
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path / "ex")
    monkeypatch.setattr(bridge, "_wait_until_answering", boom)
    monkeypatch.setattr(bridge, "preflight", boom)
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {1})
    with pytest.raises(bridge.BridgeError) as e:
        bridge._run_commands([("PING",)], 45, 60, 300)
    assert str(e.value) == bridge.SIGN_IN_OPEN
    assert not (tmp_path / "ex" / "request.txt").exists()


def _outputs(monkeypatch, linked):
    monkeypatch.setattr(stages.store, "manufacturing_warning", lambda p: "Not made yet: placeholder parts")
    monkeypatch.setattr(stages.store, "manufacturing_block", lambda p: "Not made yet: placeholder parts")
    monkeypatch.setattr(stages.store, "draft_parts", lambda p: [{"ref": "U1"}])
    monkeypatch.setattr(stages, "_altium_linked", lambda p: linked)
    monkeypatch.setattr(stages, "_board_started", lambda p, m: True)
    monkeypatch.setattr(stages, "_gate_gaps", lambda p: {"open": [], "unlisted": [], "pads": [], "nopad": []})
    monkeypatch.setattr(stages.store, "nc_proposal", lambda p: None)
    st = stages.outputs_stage("p", {})
    now = stages.derive_now({"idea": {"confirmed": True}}, _all(outputs=st), 0)
    assert all(n["what"] != "Resolve the blocker" for n in now)
    return now[0]


def test_e1_real_path_no_project_goes_to_layout(monkeypatch):
    n = _outputs(monkeypatch, False)
    assert n["what"] == "No Altium project linked" and n["act"] == "go:pcb" and n["page"] == "pcb"


def test_e1_real_path_linked_draft_goes_to_schematic(monkeypatch):
    n = _outputs(monkeypatch, True)
    assert n["what"] == "Draw the schematic with real parts" and n["act"] == "go:sch"


def test_e8_item_leaves_when_the_bom_stage_is_done():
    model = {"idea": {"confirmed": True}, "proposals": []}
    sts = _all(bom=_s("bom", "issues", "2 not checked yet", "warn", 2, nxt={"label": "Review the BOM", "act": "go:bom"}))
    assert any(n["id"] == "stage:bom" for n in stages.derive_now(model, sts, 0))
    sts = _all(bom=_s("bom", "done", "all good"))
    assert not any(n["id"] == "stage:bom" for n in stages.derive_now(model, sts, 0))


def test_harmless_sign_in_next_to_an_enabled_main_window_blocks_nothing():
    assert bridge.modal_blocker([win(1, "Altium Designer", cls="TMainForm"), win(2, "Sign In")]) == ""
