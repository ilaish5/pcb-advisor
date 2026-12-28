"""V1: parts left outside the board after a resize: the Layout stage, Route and the resize result all say so, from one helper."""
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import stages  # noqa: E402
from altium import bridge  # noqa: E402
from test_altium_place import _resize_fakes  # noqa: E402

PLACED = {"altium_ok": {"place-pcb": True}}


def test_helper_names_the_parts_outside_and_is_cached(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path, old=(0.0, 0.0, 60.0, 60.0), parts=(("U1", 20.0, 20.0), ("J1", 70.0, 30.0), ("J2", 20.0, 65.0)))
    got = bridge.parts_off_board("p")
    assert got == (["J1", "J2"], 60.0, 60.0)
    assert bridge.off_board_line(got) == "2 parts lie outside the 60 x 60 mm board: place the parts again"
    calls = []
    monkeypatch.setattr(bridge, "_parts_outside", lambda *a: calls.append(a) or [])
    assert bridge.parts_off_board("p") == got and not calls          # same file mtime/size: not read again


def test_helper_is_quiet_when_all_parts_fit_or_nothing_is_readable(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path)
    assert bridge.parts_off_board("p") == ([], 100.0, 80.0) and bridge.off_board_line(bridge.parts_off_board("p")) == ""
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: None)
    assert bridge.parts_off_board("p") is None and bridge.off_board_line(None) == ""


def test_a_layout_stage_says_place_again_when_parts_lie_outside(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path, old=(0.0, 0.0, 55.0, 55.0), parts=(("U1", 20.0, 20.0), ("J1", 70.0, 30.0)))
    st = stages.pcb_stage("p", PLACED, {})
    assert st["state"] == "issues" and st["severity"] == "bad"
    assert st["reason"] == "1 part lies outside the 55 x 55 mm board: place the parts again"
    assert {k: st["next"][k] for k in ("label", "act")} == {"label": "Place the parts again", "act": "go:pcb"}       # plus the button words (E2E 20/12 #1)
    now = stages.derive_now({"idea": {"confirmed": True}}, [st], 0)
    assert "Route the board" not in str(now)


def test_a_layout_stage_still_says_route_when_all_parts_are_inside(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path)
    st = stages.pcb_stage("p", PLACED, {})
    assert st["next"]["label"] == "Route the board"


def test_route_refuses_at_once_before_any_altium_run(tmp_path, monkeypatch):
    sent, _ = _resize_fakes(monkeypatch, tmp_path, old=(0.0, 0.0, 55.0, 55.0), parts=(("U1", 20.0, 20.0), ("J1", 70.0, 30.0)))
    with pytest.raises(bridge.BridgeError, match="1 part lies outside the 55 x 55 mm board: place the parts again"):
        bridge.route_pcb("p")
    assert sent == []


def test_resize_result_says_first_that_the_parts_were_not_moved(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path)
    res = bridge.resize_outline("p", 60, 50)
    assert res["warnings"][0].startswith("The parts were not moved: place the parts again.") and "J1" in res["warnings"][0]


def test_v1_the_shape_of_a_new_board_is_not_taken_as_the_board(monkeypatch, tmp_path):
    """A board whose shape was never set (Altium's new-board placeholder) does not say parts lie outside: no red Layout, no Route block."""
    import altium.pcbdoc as pcbdoc
    from altium import bridge
    f = tmp_path / "B.PcbDoc"
    f.write_bytes(b"x")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: f)
    monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: list(bridge.NEW_BOARD_SHAPE_MM))
    monkeypatch.setattr(bridge, "_parts_outside", lambda pcb, box: ["R1"])
    bridge._OFF_BOARD.clear()
    assert bridge.parts_off_board("p") is None
