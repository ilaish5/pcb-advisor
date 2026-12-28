"""P38 (A54): two crystals on adjacent pins of the same side of a fine-pitch MCU (HSE on pins 5/6, LSE on pins 3/4 of an STM32 in a UFQFPN-48)
both get a place within 5 mm of their pins. With the 0.6 mm clearance between the MCU's courtyard (silkscreen and mechanical layer included, 0.25 mm
margin on top) and the crystals, the second one had no place within 5 mm beside the first and went to the ring search, 8.8 mm from its pin
(live check 4: 8.2 mm). The courtyards already hold the parts 0.5 mm apart, so a crystal that did not get a place beside the MCU is looked
for again with IC_GAP_MM between the MCU and the parts beside its pins. Pure Python, offline (plan_placement); the parts are frozen in
tests/live_a54_fixture.py (nothing under projects/ is read). The distances are measured from the placed pads, not taken from the tool's findings."""
import math

import live_a54_fixture as fx
from altium import layout
from test_altium_layout_decap_xtal import FPS, fp, mcu, part

MIL = 0.0254
OUT = [0, 0, 50, 50]


def _plan(**kw):
    return layout.plan_placement(fx.PARTS, fx.FPS, OUT, clearance_mm=0.2, **kw)


def _pad(plan, ref, num):
    part = next(p for p in fx.PARTS if p["ref"] == ref)
    pl = next(p for p in plan["places"] if p["ref"] == ref)
    q = next(q for q in fx.FPS[part["footprint"]]["pads"] if q["name"] == num)
    rx, ry = layout.rot_point(q["x"] * MIL, q["y"] * MIL, pl["rot"])
    return pl["x"] + rx, pl["y"] + ry


def _crystal_mm(plan, yref):
    """The largest distance from a pad of the crystal to the MCU pin its net goes to (the way the 5 mm limit is measured)."""
    y = next(p for p in fx.PARTS if p["ref"] == yref)
    u1 = next(p for p in fx.PARTS if p["ref"] == "U1")
    worst = 0.0
    for q in y["pins"]:
        pins = [p["num"] for p in u1["pins"] if p["net"] == q["net"]]
        if len(pins) == 1:                                  # the oscillator nets (GND is on many pins)
            worst = max(worst, math.dist(_pad(plan, yref, q["num"]), _pad(plan, "U1", pins[0])))
    return worst


def test_the_fixture_is_the_mcu_corner_of_the_live_board():
    names = {p["num"]: (p["name"], p["net"]) for p in next(p for p in fx.PARTS if p["ref"] == "U1")["pins"]}
    assert names["3"][1] == "LSE_IN" and names["4"][1] == "LSE_OUT" and names["5"][1] == "HSE_IN" and names["6"][1] == "HSE_OUT"
    assert names["9"][0].startswith("VDDA") and len([p for p in fx.PARTS if p["ref"][0] == "C"]) == 7


def test_both_crystals_of_the_adjacent_oscillator_pins_are_within_5_mm():
    plan = _plan()
    assert not plan["errors"], plan["errors"]
    far = {y: round(_crystal_mm(plan, y), 2) for y in ("Y1", "Y2")}
    assert all(mm <= layout.XTAL_NEAR_MM + 1e-6 for mm in far.values()), far          # Y2 8.8 mm before
    reported = {c["ref"]: c["max_mm"] for c in plan["crystals"]}
    assert all(abs(reported[y] - far[y]) < 0.02 for y in far), (reported, far)         # the tool's own figure is the measured one
    assert not [f for f in plan["findings"] if f["ref"] in ("Y1", "Y2")], plan["findings"]


def test_the_smaller_gap_to_the_mcu_is_what_places_the_second_crystal():
    """Same board, IC_GAP_MM as wide as GAP_MM: the old behaviour (a crystal beyond 5 mm)."""
    old = layout.IC_GAP_MM
    layout.IC_GAP_MM = layout.GAP_MM
    try:
        plan = _plan()
    finally:
        layout.IC_GAP_MM = old
    assert max(_crystal_mm(plan, y) for y in ("Y1", "Y2")) > layout.XTAL_NEAR_MM


def test_a_board_whose_crystals_are_all_within_5_mm_without_it_is_placed_the_same_with_either_gap():
    """The smaller gap is only a second try for a crystal that found no place: the boards that did not need it are not touched."""
    parts, fps = _two_crystals_that_fit()
    old = layout.IC_GAP_MM
    try:
        layout.IC_GAP_MM = layout.GAP_MM
        wide = layout.plan_placement(parts, fps, [0, 0, 60, 40])
        layout.IC_GAP_MM = 0.0
        small = layout.plan_placement(parts, fps, [0, 0, 60, 40])
    finally:
        layout.IC_GAP_MM = old
    assert all(c["max_mm"] <= layout.XTAL_NEAR_MM for c in wide["crystals"]), wide["crystals"]
    assert wide["places"] == small["places"]


def _two_crystals_that_fit():
    osc = {"13": ("OSC_IN", "XA1"), "14": ("OSC_OUT", "XA2"), "15": ("OSC32_IN", "XB1"), "16": ("OSC32_OUT", "XB2")}
    u1 = mcu()
    for q in u1["pins"]:
        if q["num"] in osc:
            q["name"], q["net"] = osc[q["num"]]
    parts = [u1, part("Y1", "XTAL", ["XA1", "XA2"]), part("Y2", "XTAL", ["XB1", "XB2"])]
    parts += [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(1, 4)]
    fps = dict(FPS)
    fps["XTAL"] = fp("XTAL", [("1", -1.1, 0, 1.4, 5.0), ("2", 1.1, 0, 1.4, 5.0)])
    return parts, fps


def _doc(plan):
    """The saved-board dict of a plan (what read_pcbdoc gives): pads at absolute places."""
    byref = {p["ref"]: p for p in fx.PARTS}
    doc = {"components": [], "pads": [], "tracks": [], "vias": []}
    for pl in plan["places"]:
        part, fpd = byref[pl["ref"]], fx.FPS[byref[pl["ref"]]["footprint"]]
        nets = {str(p["num"]): p["net"] for p in part["pins"]}
        doc["components"].append({"ref": pl["ref"], "pattern": pl["footprint"], "x_mm": pl["x"], "y_mm": pl["y"], "rotation": pl["rot"],
                                  "body_bbox_mm": None, "outline_bbox_mm": None})
        for q in fpd["pads"]:
            rx, ry = layout.rot_point(q["x"] * MIL, q["y"] * MIL, pl["rot"])
            w, h = q["xsize"] * MIL, q["ysize"] * MIL
            if int(pl["rot"]) % 180 == 90:
                w, h = h, w
            doc["pads"].append({"ref": pl["ref"], "name": q["name"], "x_mm": round(pl["x"] + rx, 4), "y_mm": round(pl["y"] + ry, 4),
                                "sx_mm": w, "sy_mm": h, "rot": 0, "net": nets.get(q["name"], ""), "layer": 1})
    return doc


def test_the_plan_with_the_crystals_against_the_mcu_courtyard_still_passes_the_overlap_check_of_the_saved_board():
    """verify_layout measures the REAL extents (pads, silk, mechanical layer, body; no courtyard margin) against the clearance rule (0.2 mm)."""
    plan = _plan()
    problems = layout.verify_layout(_doc(plan), fx.PARTS, OUT, clearance_mm=0.2, places=plan["places"], footprints=fx.FPS)
    assert not [p for p in problems if "overlap" in p or "sticks out" in p], problems
