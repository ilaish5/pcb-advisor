"""Lane room: the placer keeps room for the caps that follow an IC (role caps within DECAP_NEAR_MM of their pin, crystal load caps beside
their crystal) when the room exists. Gate (step 0): a hand-made arrangement of the A54 MCU corner is legal by the placer's own geometry
and by the functions that write the warnings; today's placer misses it."""
import os
import sys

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


def test_the_placer_finds_the_room_the_hand_arrangement_proves():
    """Before the fix C22 / C1 stood 3.3 / 3.5 mm from their pin: a cap that found no place within the limit beside the pin never tried
    the smaller gap to the IC's courtyard that the crystal's second try already uses (ic_gap)."""
    plan = _plan()
    assert not plan["errors"], plan["errors"]
    assert h.decap_texts(plan["places"], fx.PARTS, fx.FPS) == []


def test_a_cap_with_room_only_at_ic_gap_stands_within_the_limit_and_clear_of_every_part():
    plan = _plan()
    assert h.problems(plan["places"], fx.PARTS, fx.FPS, rf.HAND_OUTLINE, near="U1", near_gap=NEAR_GAP) == []
    assert not [w for w in plan["warnings"] if w.startswith(("C22 ", "C1 "))]
    assert all(c["max_mm"] <= layout.XTAL_NEAR_MM for c in plan["crystals"])


def _fan_band(places):
    """The fan-out band of the fine-pitch MCU as the placer draws it: its pad box grown by FANOUT_PITCHES pitches."""
    u = next(p for p in places if p["ref"] == "U1")
    fpd = fx.FPS[next(p for p in fx.PARTS if p["ref"] == "U1")["footprint"]]
    pb = layout._moved(layout.rot_box(layout.pads_box(fpd), u["rot"]), u["x"], u["y"])
    d = layout.FANOUT_PITCHES * 0.5                       # the pitch of this footprint, mm
    return [pb[0] - d, pb[1] - d, pb[2] + d, pb[3] + d]


def test_the_retried_cap_stays_out_of_the_fan_out_band_when_a_spot_outside_it_exists():
    """On the frozen corner C22 has legal spots within the limit outside the band (found by hand: 5 of 66); C1 has none (9, all inside),
    so only C22 is held to it."""
    plan = _plan()
    boxes = h.boxes_of(plan["places"], fx.PARTS, fx.FPS)
    assert not layout._hit(boxes["C22"], _fan_band(plan["places"]), 0)


def test_the_plan_passes_the_real_extents_check_the_bridge_runs_after_placement():
    plan = _plan()
    doc = h.doc_of(plan["places"], fx.PARTS, fx.FPS)
    bad = layout.verify_layout(doc, fx.PARTS, rf.HAND_OUTLINE, CLEARANCE, places=plan["places"], footprints=fx.FPS)
    assert not [p for p in bad if "overlap" in p or "sticks out" in p or "clearance" in p], bad
