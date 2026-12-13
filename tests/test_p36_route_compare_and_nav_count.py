"""P36 (A51, A52).

A51: the route's "not in the route's pass criteria, got worse" warning compares a rule only when the check before the route counted it,
and never blames the route for a violation inside one part's own footprint (two pads of the same part).
A52: the Layout count in the side nav is the same "to fix" number the Board DRC chip says, not every DRC line.
"""
import pathlib

import board_results
import lineage
import pytest
import stages
from altium import bridge
from checks import drc_origin

REPO = pathlib.Path(__file__).resolve().parent.parent
WATCHED = bridge.DRC_WATCHED
SLIVER = "Minimum Solder Mask Sliver (Gap=6mil) (All),(All)"
FP_LINE = (SLIVER + ": Minimum Solder Mask Sliver Constraint: (3.868mil < 6mil) Between Pad J1-B4A9(1887.801mil,2651.295mil) on Top Layer "
           "And Pad J1-B5(1913.386mil,2651.299mil) on Top Layer [Top Solder] Mask Sliver [3.868mil]")
OK_LINE = (SLIVER + ": Minimum Solder Mask Sliver Constraint: (5.059mil < 6mil) Between Pad J1-1(1811.812mil,2681.22mil) on Multi-Layer "
           "And Pad J1-B1A12(1856.304mil,2651.29mil) on Top Layer [Top Solder] Mask Sliver [5.059mil]")
VIA_LINE = (SLIVER + ": Minimum Solder Mask Sliver Constraint: (1.546mil < 6mil) Between Pad C20-2(1633.858mil,1729.133mil) on Top Layer "
            "And Via (1610.236mil,1751.968mil) from Top Layer to Bottom Layer [Top Solder] Mask Sliver [1.546mil]")


def test_a_rule_the_check_before_did_not_count_is_not_compared():
    after = {SLIVER: 115, "Clearance Constraint (Gap=6mil) (All),(All)": 0}
    before = {"Clearance Constraint (Gap=6mil) (All),(All)": 0, "Un-Routed Net Constraint ( (All) )": 158}
    assert drc_origin.new_unwatched(before, after, WATCHED) == []


def test_footprint_slivers_are_not_blamed_on_the_route_but_a_router_sliver_still_is():
    after_lines = [FP_LINE] * 115 + [VIA_LINE] * 2
    got = drc_origin.new_unwatched({SLIVER: 0}, {SLIVER: 117}, WATCHED, [], after_lines)
    assert got == ["Minimum Solder Mask Sliver 0 -> 2 (+2)"]
    # only footprint lines: nothing the route did
    assert drc_origin.new_unwatched({SLIVER: 0}, {SLIVER: 115}, WATCHED, [], [FP_LINE] * 115) == []
    # a footprint sliver the board had before the route is not counted on either side
    assert drc_origin.new_unwatched({SLIVER: 5}, {SLIVER: 120}, WATCHED, [FP_LINE] * 5, [FP_LINE] * 115 + [VIA_LINE] * 5) == [
        "Minimum Solder Mask Sliver 0 -> 5 (+5)"]


def test_the_bridge_passes_the_lines_so_the_route_warning_says_nothing_for_footprint_slivers():
    before = {"rules": {"Un-Routed Net Constraint ( (All) )": 158, SLIVER: 0}, "violations": []}
    after = {"rules": {"Un-Routed Net Constraint ( (All) )": 0, SLIVER: 115}, "violations": [FP_LINE] * 115, "complete": True}
    assert bridge._drc_explained(before, after)["new_unwatched"] == []
    before_not_counted = {"rules": {"Un-Routed Net Constraint ( (All) )": 158}, "violations": []}
    assert bridge._drc_explained(before_not_counted, after)["new_unwatched"] == []


@pytest.fixture
def pcb(tmp_path, monkeypatch):
    f = tmp_path / "B.PcbDoc"
    f.write_bytes(b"v1")
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: f)
    monkeypatch.setattr(stages, "rules_state", lambda p: {"linked": True, "below": 0, "differ": 0, "missing_in_pcb": []})
    return f


def _stage(project):
    import model
    return {s["id"]: s for s in model.build(project)["stages"]}["pcb"]


def test_the_layout_nav_count_is_the_to_fix_number_the_chip_says(empty, pcb, monkeypatch):
    import readiness
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    board_results.record(empty, "place", {"placed": ["R1"]})
    rules = {"Short-Circuit Constraint (Allowed=No) (All),(All)": 2, SLIVER: 5, "Silk to Silk (Clearance=10mil) (All),(All)": 8}
    board_results.record(empty, "route", {"routed": ["A"], "failed": [], "tracks": 3, "vias": 0, "drc_rules": rules, "drc_total": 15,
                                          "drc_clean": False, "drc_complete": True, "drc_violations": [OK_LINE] * 5})
    s = _stage(empty)
    by = readiness.drc_open(empty)["by_class"]
    assert (by["JLC-reject"], by["JLC-accept"], by["cosmetic"]) == (2, 5, 8)
    assert s["state"] == "issues" and s["open"] == 2 != 15
    assert s["reason"].startswith("Board check: 2 to fix · 5 OK at JLC · 8 cosmetic") and "; 15 violations (" in s["reason"] and s["reason"].endswith(" in all")


def test_cosmetic_only_is_done_green_but_never_called_clean(empty, pcb, monkeypatch):
    """Only cosmetic items left: the nav dot is green (done) like the neutral Board DRC chip, the items stay named, never "clean"."""
    import readiness
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    monkeypatch.setattr(readiness, "unchecked_state", lambda p: None)
    board_results.record(empty, "place", {"placed": ["R1"]})
    board_results.record(empty, "route", {"routed": ["A"], "failed": [], "drc_rules": {"Silk to Silk (Clearance=10mil) (All),(All)": 8},
                                          "drc_total": 8, "drc_clean": False, "drc_complete": True})
    s = _stage(empty)
    assert s["state"] == "done" and s["open"] == 0 and "0 to fix" in s["reason"] and "8 cosmetic" in s["reason"] and "clean" not in s["reason"]


def test_cosmetic_only_with_routing_unchecked_stays_amber(empty, pcb, monkeypatch):
    import readiness
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    monkeypatch.setattr(readiness, "unchecked_state", lambda p: {"code": "x", "why": "y", "made_anyway": False})
    board_results.record(empty, "place", {"placed": ["R1"]})
    board_results.record(empty, "route", {"routed": ["A"], "failed": [], "drc_rules": {"Silk to Silk (Clearance=10mil) (All),(All)": 8},
                                          "drc_total": 8, "drc_clean": False, "drc_complete": True})
    s = _stage(empty)
    assert s["state"] == "issues" and s["severity"] == "warn" and s["open"] == 0


def test_ok_at_jlc_items_stay_amber_like_the_chip(empty, pcb, monkeypatch):
    import readiness
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    monkeypatch.setattr(readiness, "unchecked_state", lambda p: None)
    board_results.record(empty, "place", {"placed": ["R1"]})
    board_results.record(empty, "route", {"routed": ["A"], "failed": [], "drc_rules": {SLIVER: 5}, "drc_total": 5, "drc_clean": False,
                                          "drc_complete": True, "drc_violations": [OK_LINE] * 5})
    s = _stage(empty)
    assert s["state"] == "issues" and s["severity"] == "warn" and s["open"] == 0 and "5 OK at JLC" in s["reason"]


def test_a_stale_check_is_amber_check_again_not_a_count(empty, pcb, monkeypatch):
    import readiness
    monkeypatch.setattr(readiness, "usual_board", lambda p: True)
    board_results.record(empty, "place", {"placed": ["R1"]})
    board_results.record(empty, "route", {"routed": ["A"], "failed": [], "drc_rules": {"Silk to Silk (Clearance=10mil) (All),(All)": 8, "Short-Circuit Constraint (Allowed=No) (All),(All)": 1},
                                          "drc_total": 9, "drc_clean": False, "drc_complete": True})
    pcb.write_bytes(b"edited in altium")
    s = _stage(empty)
    # AJ (intended): a stale check says "check again" in amber, never a red count of old violations
    assert s["open"] == 1 and s["severity"] == "warn" and "changed since the last check" in s["reason"]
