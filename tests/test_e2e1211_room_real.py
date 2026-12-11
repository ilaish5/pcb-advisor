"""Room on the REAL board (fixture winchk1211-place.PcbDoc, cloud 11/12): does ANY legal spot exist within the decap limit of the
analog-supply pin the role caps belong to, with every other part fixed where the fixture has it?

Measured (0.125 mm lattice, four turns, the four designator sides, the placer's own geometry: courtyard margin + GAP_MM, the anchor
IC's own ic_gap, EDGE_MM from the outline; the fixed parts' designators NOT counted, which only adds room; all decoupling caps of the
rail taken off the board, which also adds room): the nearest legal spot of a C0402 has its rail pad 3.21 mm from the pin pad, of a
C0603 3.46 mm; the limit is 3 mm (+0.05 tolerance). Outcome A: no legal spot within the limit; the pad-copper gap (6 mil) holds at
every spot found, so the courtyard/extent rules alone are what block the room.

The current deterministic plan reports the honest warning for the role caps (it never claims they are near)."""
import math
import os
import sys

import pytest


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from e2e1211_room_real import load, role_caps, search, layout  # noqa: E402

NEAR_GAP = min(layout.GAP_MM, max(layout.IC_GAP_MM, 0.2 - 2 * layout.COURT_MM))      # the placer's ic_gap at clearance 0.2
LIMIT = layout.DECAP_NEAR_MM + layout.DECAP_TOL_MM
_CACHE = {}


def _board():
    if not _CACHE:
        parts, fps, doc, outline, places, anchor = load()
        pin = next(p for p in doc["pads"] if (p["ref"], p["name"]) == anchor[:2])
        _CACHE.update(parts=parts, fps=fps, doc=doc, outline=outline, places=places, anchor=anchor, pin=pin,
                      caps=role_caps(parts, doc, anchor))
    return _CACHE


def test_no_legal_spot_within_the_decap_limit_of_the_supply_pin_on_the_real_board():
    b = _board()
    pin = b["pin"]
    rail_caps = [q["ref"] for q in b["parts"] if layout._cap_pad(q)[0] == pin["net"]]
    footprints = {q["footprint"]: q["ref"] for q in b["parts"] if q["ref"] in b["caps"]}
    assert footprints, "the role caps must be found on the fixture"
    fixed = [p for p in b["places"] if p["ref"] not in rail_caps]
    for fp, ref in footprints.items():
        found = search(ref, fixed, b["parts"], b["fps"], b["outline"], (pin["x_mm"], pin["y_mm"]), 3.5, pin["net"],
                       b["anchor"][0], NEAR_GAP)
        within = [s for s in found if s[0] <= LIMIT]
        assert within == [], (fp, within[:3])
        assert all(s[0] > LIMIT for s in found)          # the nearest legal spot, if any, is beyond the limit


@pytest.mark.slow
def test_the_plan_reports_the_honest_warning_for_the_role_caps():
    """NOT the live run's inputs, so its distances are not the live numbers (live W20 recheck: C11 8.9 / C19 11.5 mm): the outline here
    is the parts' box + 3 mm (not the board outline), the role text is set by this test on the caps nearest the pin (live: the BOM's
    roles), and no rules or connector directions are passed. It only checks that whatever the plan does, a role cap beyond the limit is
    reported, never silent. The room answer itself comes from the search test above, which keeps every other part where the fixture has it."""
    b = _board()
    for part in b["parts"]:
        if part["ref"] in b["caps"]:
            part["bom_role"] = "%s %s" % (b["anchor"][0], b["anchor"][2])
    plan = layout.plan_placement(b["parts"], b["fps"], b["outline"])
    doc = {"components": [], "pads": []}
    for pl in plan["places"]:
        part = next(p for p in b["parts"] if p["ref"] == pl["ref"])
        for q in b["fps"][part["footprint"]]["pads"]:
            rx, ry = layout.rot_point(q["x"] * layout.MIL, q["y"] * layout.MIL, pl["rot"])
            doc["pads"].append({"ref": pl["ref"], "name": q["name"], "x_mm": pl["x"] + rx, "y_mm": pl["y"] + ry})
    at = {(p["ref"], p["name"]): (p["x_mm"], p["y_mm"]) for p in doc["pads"]}
    pin = at[b["anchor"][:2]]
    hinted = layout.decap_hints(b["parts"])           # the caps the role text ties to the pin (one named pin: one cap per BOM line)
    far = []
    for ref in [r for r in b["caps"] if r in hinted]:
        part = next(p for p in b["parts"] if p["ref"] == ref)
        _, cap_num = layout._cap_pad(part)
        x, y = at[(ref, cap_num)]
        if math.hypot(x - pin[0], y - pin[1]) > LIMIT:
            far.append(ref)
    texts = [i["text"] for i in layout.warning_items(plan["warnings"]) if i["kind"] in ("requirement", "decap_distance")]
    assert far, "the plan keeps no role cap beyond the limit: re-read the room question"
    for ref in far:
        assert any(ref + " " in t and "pin " + b["anchor"][1] in t for t in texts), (ref, texts)
