"""Lane room: the placer keeps room for the caps that follow an IC (role caps within DECAP_NEAR_MM of their pin, crystal load caps beside
their crystal) when the room exists. Gate (step 0): a hand-made arrangement of the A54 MCU corner is legal by the placer's own geometry
and by the functions that write the warnings; today's placer misses it."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import e2e1208_room_fixture as rf
import e2e1208_room_helpers as h
import live_a54_fixture as fx
from altium import layout

CLEARANCE = 0.2
NEAR_GAP = min(layout.GAP_MM, max(layout.IC_GAP_MM, CLEARANCE - 2 * layout.COURT_MM))   # the placer's ic_gap


def _plan():
    return layout.plan_placement(fx.PARTS, fx.FPS, rf.HAND_OUTLINE, clearance_mm=CLEARANCE)


def test_gate_the_hand_arrangement_is_legal_and_meets_every_distance():
    places = rf.HAND_PLACES
    assert {p["ref"] for p in places} == {p["ref"] for p in fx.PARTS}
    assert h.problems(places, fx.PARTS, fx.FPS, rf.HAND_OUTLINE, near="U1", near_gap=NEAR_GAP) == []
    assert h.decap_texts(places, fx.PARTS, fx.FPS) == []                    # the function that writes the warnings: none for any cap
    assert h.load_findings(places, fx.PARTS, fx.FPS) == []


@pytest.mark.xfail(strict=True, reason="today's placer leaves C22/C1 beyond DECAP_NEAR_MM although the room exists (gate, W16)")
def test_gate_the_placer_finds_the_room_the_hand_arrangement_proves():
    plan = _plan()
    assert not plan["errors"], plan["errors"]
    assert h.decap_texts(plan["places"], fx.PARTS, fx.FPS) == []
