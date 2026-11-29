"""Tests for offline 2-pad passive orientation advisor (0/90/180/270 ratsnest untangling).

Ported from altium-mcp (MIT), server/main.py:3320-3565 (commit c0f86da).
"""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from checks import board  # noqa: E402
from checks.orientation import (  # noqa: E402
    MIN_IMPROVEMENT_MM,
    PLANE_NET_PAD_COUNT,
    advise_passive_orientations,
    check_passive_orientation,
    mst_length,
)

FIXTURES = REPO / "tests" / "fixtures" / "altium"


def _doc_with_crossed_resistor(rot=0.0, layer="TOP"):
    """R1 centred at (10, 10) with pad 1 at (8.5, 10) -> NET_R (at x=20)
    and pad 2 at (11.5, 10) -> NET_L (at x=0): ratsnest crosses over the body."""
    return {
        "components": [
            {"ref": "R1", "x_mm": 10.0, "y_mm": 10.0, "rotation": rot, "layer": layer, "pattern": "R0805"},
            {"ref": "U1", "x_mm": 0.0, "y_mm": 10.0, "rotation": 0.0, "layer": "TOP", "pattern": "SOIC8"},
            {"ref": "U2", "x_mm": 20.0, "y_mm": 10.0, "rotation": 0.0, "layer": "TOP", "pattern": "SOIC8"},
        ],
        "pads": [
            {"ref": "R1", "name": "1", "net": "NET_R", "x_mm": 8.5, "y_mm": 10.0},
            {"ref": "R1", "name": "2", "net": "NET_L", "x_mm": 11.5, "y_mm": 10.0},
            {"ref": "U1", "name": "1", "net": "NET_L", "x_mm": 0.0, "y_mm": 10.0},
            {"ref": "U2", "name": "1", "net": "NET_R", "x_mm": 20.0, "y_mm": 10.0},
        ],
    }


def test_mst_length_basic():
    assert mst_length([]) == 0.0
    assert mst_length([(0.0, 0.0)]) == 0.0
    # L-shape (0,0)-(3,0)-(3,4): MST is 3 + 4 = 7
    assert abs(mst_length([(0.0, 0.0), (3.0, 0.0), (3.0, 4.0)]) - 7.0) < 1e-9


def test_suggests_180_flip_for_crossed_ratsnest():
    doc = _doc_with_crossed_resistor(rot=0.0)
    res = advise_passive_orientations(doc)
    assert res["checked_count"] == 1
    assert res["can_auto_apply"] is False
    assert res["suggestion_count"] == 1
    s = res["suggestions"][0]
    assert s["designator"] == "R1"
    assert s["current_rotation"] == 0.0
    assert s["suggested_rotation"] == 180.0
    # Each pad moves 3.0 mm closer to its target -> 6.0 mm total improvement
    assert abs(s["improvement_mm"] - 6.0) < 1e-3
    assert s["bbox_changes"] is False

    notices = check_passive_orientation(doc)
    assert len(notices) == 1
    n = notices[0]
    assert n["id"] == "passive_orientation_hint"
    assert n["severity"] == "info"
    assert n["refs"] == ["R1"]
    assert "0° to 180°" in n["message"]
    assert "180° flip keeps the same footprint outline" in n["message"]


def test_suggests_90_or_270_turn_and_flags_bbox_change():
    # R1 horizontal at (10, 10), rot=0: pad 1 at (8.5, 10) -> NET_TOP at (10, 20),
    # pad 2 at (11.5, 10) -> NET_BOT at (10, 0). Rotating 270 deg puts pad 1 at (10, 11.5)
    # and pad 2 at (10, 8.5)!
    doc = {
        "components": [
            {"ref": "R1", "x_mm": 10.0, "y_mm": 10.0, "rotation": 0.0, "layer": "TOP", "pattern": "R0805"},
            {"ref": "U1", "x_mm": 10.0, "y_mm": 20.0, "rotation": 0.0, "layer": "TOP"},
            {"ref": "U2", "x_mm": 10.0, "y_mm": 0.0, "rotation": 0.0, "layer": "TOP"},
        ],
        "pads": [
            {"ref": "R1", "name": "1", "net": "NET_TOP", "x_mm": 8.5, "y_mm": 10.0},
            {"ref": "R1", "name": "2", "net": "NET_BOT", "x_mm": 11.5, "y_mm": 10.0},
            {"ref": "U1", "name": "1", "net": "NET_TOP", "x_mm": 10.0, "y_mm": 20.0},
            {"ref": "U2", "name": "1", "net": "NET_BOT", "x_mm": 10.0, "y_mm": 0.0},
        ],
    }
    res = advise_passive_orientations(doc)
    assert res["suggestion_count"] == 1
    s = res["suggestions"][0]
    assert s["suggested_rotation"] == 270.0
    assert s["bbox_changes"] is True
    notices = check_passive_orientation(doc)
    assert len(notices) == 1 and "changes footprint outline" in notices[0]["message"]


def test_optimal_orientation_and_min_improvement_threshold():
    # Already uncrossed: pad 1 on left -> NET_L (left), pad 2 on right -> NET_R (right)
    doc_ok = {
        "components": [{"ref": "R1", "x_mm": 10.0, "y_mm": 10.0, "rotation": 0.0, "layer": "TOP"}],
        "pads": [
            {"ref": "R1", "name": "1", "net": "NET_L", "x_mm": 8.5, "y_mm": 10.0},
            {"ref": "R1", "name": "2", "net": "NET_R", "x_mm": 11.5, "y_mm": 10.0},
            {"ref": "U1", "name": "1", "net": "NET_L", "x_mm": 0.0, "y_mm": 10.0},
            {"ref": "U2", "name": "1", "net": "NET_R", "x_mm": 20.0, "y_mm": 10.0},
        ],
    }
    assert check_passive_orientation(doc_ok) == []

    # Tiny crossed passive (pad span 0.2 mm -> 0.4 mm improvement < default 0.635 mm threshold)
    doc_tiny = {
        "components": [{"ref": "R1", "x_mm": 10.0, "y_mm": 10.0, "rotation": 0.0, "layer": "TOP"}],
        "pads": [
            {"ref": "R1", "name": "1", "net": "NET_R", "x_mm": 9.9, "y_mm": 10.0},
            {"ref": "R1", "name": "2", "net": "NET_L", "x_mm": 10.1, "y_mm": 10.0},
            {"ref": "U1", "name": "1", "net": "NET_L", "x_mm": 0.0, "y_mm": 10.0},
            {"ref": "U2", "name": "1", "net": "NET_R", "x_mm": 20.0, "y_mm": 10.0},
        ],
    }
    assert check_passive_orientation(doc_tiny) == []
    assert len(check_passive_orientation(doc_tiny, min_improvement_mm=0.2)) == 1


def test_plane_net_over_40_pads_uses_nearest_return_and_bottom_side_works():
    # GND has >40 pads (plane net) with the nearest GND pad at (8, 10) and 44 distant pads at x=90.
    # C1 on Bottom Layer at (10, 10), rot=90: pad 1 (GND) at (10, 11.5) and pad 2 (VCC) at (10, 8.5),
    # while VCC is at (12, 10). Rotating 90->180 moves pad 1 toward (8.5, 10) and pad 2 toward (11.5, 10)!
    gnd_pads = [{"ref": "U1", "name": "G0", "net": "GND", "x_mm": 7.0, "y_mm": 10.0}]
    for i in range(1, PLANE_NET_PAD_COUNT + 5):
        gnd_pads.append({"ref": f"X{i}", "name": "1", "net": "GND", "x_mm": 90.0 + i * 0.5, "y_mm": 50.0})
    doc = {
        "components": [
            {"ref": "C1", "x_mm": 10.0, "y_mm": 10.0, "rotation": 90.0, "layer": "BOTTOM", "pattern": "C0805"},
        ],
        "pads": [
            {"ref": "C1", "name": "1", "net": "GND", "x_mm": 10.0, "y_mm": 11.5},
            {"ref": "C1", "name": "2", "net": "VCC", "x_mm": 10.0, "y_mm": 8.5},
            {"ref": "U1", "name": "V1", "net": "VCC", "x_mm": 13.0, "y_mm": 10.0},
        ] + gnd_pads,
    }
    res = advise_passive_orientations(doc)
    assert res["suggestion_count"] == 1
    s = res["suggestions"][0]
    assert s["designator"] == "C1"
    assert s["suggested_rotation"] == 180.0
    # Verify GND pad was scored with nearest_return_mm (plane net) and VCC with net_airline_mm (routable)
    metrics = {p["net"]: set(p.keys()) for p in s["suggested_pads"]}
    assert "nearest_return_mm" in metrics["GND"]
    assert "net_airline_mm" in metrics["VCC"]


def test_connectors_and_multi_pad_ics_are_skipped_by_default():
    doc = {
        "components": [
            {"ref": "J1", "x_mm": 10.0, "y_mm": 10.0, "rotation": 0.0, "layer": "TOP", "pattern": "HDR_1x2"},
            {"ref": "U1", "x_mm": 10.0, "y_mm": 20.0, "rotation": 0.0, "layer": "TOP", "pattern": "SOT23"},
        ],
        "pads": [
            {"ref": "J1", "name": "1", "net": "NET_R", "x_mm": 8.0, "y_mm": 10.0},
            {"ref": "J1", "name": "2", "net": "NET_L", "x_mm": 12.0, "y_mm": 10.0},
            {"ref": "U1", "name": "1", "net": "NET_R", "x_mm": 8.0, "y_mm": 20.0},
            {"ref": "U1", "name": "2", "net": "NET_L", "x_mm": 12.0, "y_mm": 20.0},
            {"ref": "U1", "name": "3", "net": "GND", "x_mm": 10.0, "y_mm": 22.0},
            {"ref": "U2", "name": "1", "net": "NET_L", "x_mm": 0.0, "y_mm": 10.0},
            {"ref": "U3", "name": "1", "net": "NET_R", "x_mm": 20.0, "y_mm": 10.0},
        ],
    }
    assert check_passive_orientation(doc) == []


def test_fail_closed_on_unreadable_or_missing_coords():
    # Absent keys, explicit None, or unreadable (non-list / non-dict entries) -> "not read" notice
    for bad_doc in (
        {},
        {"components": []},
        {"pads": []},
        {"components": None, "pads": []},
        {"components": [], "pads": None},
        {"components": "unreadable", "pads": []},
        {"components": [], "pads": [123]},
    ):
        got = check_passive_orientation(bad_doc)
        assert len(got) == 1, bad_doc
        assert got[0]["id"] == "passive_orientation_not_read", bad_doc
        assert got[0]["severity"] == "info", bad_doc
        assert "not read" in got[0]["message"], bad_doc

    # 2-pad passive on external nets with missing rotation -> "not determined" notice
    doc_bad = {
        "components": [{"ref": "R1", "x_mm": 10.0, "y_mm": 10.0, "rotation": None, "layer": "TOP"}],
        "pads": [
            {"ref": "R1", "name": "1", "net": "NET_R", "x_mm": 8.5, "y_mm": 10.0},
            {"ref": "R1", "name": "2", "net": "NET_L", "x_mm": 11.5, "y_mm": 10.0},
            {"ref": "U1", "name": "1", "net": "NET_L", "x_mm": 0.0, "y_mm": 10.0},
            {"ref": "U2", "name": "1", "net": "NET_R", "x_mm": 20.0, "y_mm": 10.0},
        ],
    }
    got_bad = check_passive_orientation(doc_bad)
    assert len(got_bad) == 1
    assert got_bad[0]["id"] == "passive_orientation_not_determined"
    assert got_bad[0]["severity"] == "info"
    assert "not determined" in got_bad[0]["message"]


def test_board_check_integration_on_real_fixture():
    res = board.check_board(FIXTURES / "finished-board.PcbDoc")
    orient_findings = [f for f in res["findings"] if f["id"].startswith("passive_orientation_")]
    # Every orientation finding is strictly a non-blocking notice ("info")
    assert all(f["severity"] == "info" for f in orient_findings)
    for f in orient_findings:
        assert f["refs"] and f["message"] and f["evidence"]
    assert MIN_IMPROVEMENT_MM > 0.6
