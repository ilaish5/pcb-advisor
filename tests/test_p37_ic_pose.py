"""P37 (A53): where the planner puts an IC. Pure Python, offline (plan_placement).
(1) a re-placement where another part now stands next to the IC's old place: the retries of the IC find a pose with room beside its pins
    (room_ok looks at the parts already placed, not only at the board edge; among poses that place as many parts the one that leaves
    fewer supply pins without a cap wins);
(2) two crystals that cannot both be within 5 mm of their pins: the second one is placed together with the first (so it is as near as the
    first one allows), not after all the caps, and a pair that fits within 5 mm still does."""
import pytest

from altium import layout
from test_altium_layout_decap_xtal import FPS, at_of, fp, mcu, part
from test_p30_decap_rerun import _saved

OUT = [0, 0, 60, 40]


@pytest.mark.parametrize("ux, wx, wy", [(23.5, 36, 26), (20, 35, 14), (20, 35, 26), (20, 36, 26)])
def test_a_part_beside_the_old_place_of_an_ic_does_not_leave_a_supply_pin_without_a_cap(ux, wx, wy):
    caps = [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(1, 5)]
    base = [mcu()] + caps
    first = layout.plan_placement(base, FPS, OUT, rules={"fixed": {"U1": (ux, 20, 0)}})
    rec = layout.constraint_records(_saved(first, base), base)
    plan = layout.plan_placement(base + [part("R9", "WALL", ["W1", "W2"])], FPS, OUT, rules={"fixed": {"R9": (wx, wy, 0)}},
                                 previous=rec, poses={"U1": (ux, 20, 0)})
    assert not plan["errors"] and not plan["findings"], (at_of(plan)["U1"], plan["findings"])


def _two_crystals(length):
    osc = {"13": ("OSC_IN", "XA1"), "14": ("OSC_OUT", "XA2"), "15": ("OSC32_IN", "XB1"), "16": ("OSC32_OUT", "XB2")}
    u1 = mcu()
    for q in u1["pins"]:
        if q["num"] in osc:
            q["name"], q["net"] = osc[q["num"]]
    parts = [u1, part("Y1", "XTAL", ["XA1", "XA2"]), part("Y2", "XTAL", ["XB1", "XB2"])]
    parts += [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(1, 4)]
    fps = dict(FPS)
    fps["XTAL"] = fp("XTAL", [("1", -1.1, 0, 1.4, length), ("2", 1.1, 0, 1.4, length)])        # a crystal this long (mm) across its pads
    return layout.plan_placement(parts, fps, OUT)


def test_a_crystal_that_cannot_be_within_5_mm_beside_the_other_one_is_still_placed_as_near_as_it_can():
    plan = _two_crystals(7.0)
    far = {c["ref"]: c["max_mm"] for c in plan["crystals"]}
    assert not plan["errors"] and not plan.get("bare_pins"), plan["findings"]
    assert far["Y1"] <= layout.XTAL_NEAR_MM and far["Y2"] <= layout.XTAL_NEAR_MM + 1.0, far      # 6.7 mm before


@pytest.mark.parametrize("length", [5.0, 5.6, 6.2])
def test_two_crystals_that_fit_within_5_mm_are_both_within_5_mm(length):
    plan = _two_crystals(length)
    assert all(c["max_mm"] <= layout.XTAL_NEAR_MM for c in plan["crystals"]), plan["crystals"]


def test_a_crystal_within_5_mm_stays_there_when_a_cap_for_the_pin_beside_it_wants_the_strip():
    """One crystal on pins 14/15 and the cap of pin 16 (the next pin) want the strip beside the left pins of an MCU that stands near the board
    edge: the crystal keeps its place within 5 mm (a 'crystal too far' finding outranks a bare supply pin), and pin 16 gets its cap."""
    u1 = mcu()
    for q in u1["pins"]:
        if q["num"] in ("14", "15"):
            q["name"], q["net"] = ("PH0-OSC_IN", "XA1") if q["num"] == "14" else ("PH1-OSC_OUT", "XA2")
        elif q["num"] in ("1", "6", "11"):
            q["name"], q["net"] = "PA" + q["num"], "IO" + q["num"]                  # pin 16 is the only supply pin
    parts = [u1, part("Y1", "XTAL", ["XA1", "XA2"]), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    fps = dict(FPS)
    fps["XTAL"] = fp("XTAL", [("1", -1.1, 0, 1.4, 5.0), ("2", 1.1, 0, 1.4, 5.0)])
    plan = layout.plan_placement(parts, fps, [0, 0, 40, 30], rules={"fixed": {"U1": (12, 15, 0)}})
    assert [c["max_mm"] for c in plan["crystals"]] and all(c["max_mm"] <= layout.XTAL_NEAR_MM for c in plan["crystals"]), plan["crystals"]
    assert not plan.get("bare_pins") and not plan["errors"], plan["findings"]
