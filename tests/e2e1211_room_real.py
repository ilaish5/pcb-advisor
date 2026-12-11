"""Real-board room search (fixture winchk1211-place.PcbDoc): every part but the role caps fixed where the fixture has it, a cap of the
footprint the role caps use tried on a fine lattice, four turns, the four designator sides, judged by the placer's own geometry
(e2e1208_room_helpers.problems) plus the pad-to-pad copper gap. Nothing board-specific: the anchor is the supply pin the nearest cap serves
(read from the fixture JSON), the role caps are the two decoupling caps (2 pads, supply rail + ground) nearest to that pin."""
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/scripts")
sys.path.insert(0, ROOT + "/tests")

from altium import layout  # noqa: E402
import e2e1208_room_helpers as h  # noqa: E402
from w20_helpers import inputs_of  # noqa: E402

FIX = ROOT + "/tests/fixtures/altium/winchk1211-place"
STEP = 0.125
COPPER_GAP_MM = 6 * 0.0254            # the 6 mil clearance rule of the board (fixture app_drc text)


def load():
    parts, fps, doc = inputs_of(FIX + ".PcbDoc")
    info = json.load(open(FIX + ".json"))
    key = next(k for k in info if k.startswith("U") and "_pin" in k)               # "U1_pin9_VDDA": IC, pin number, pin name
    ic, rest = key.split("_pin")
    num, pname = rest.split("_", 1)
    xs = [p["x_mm"] for p in doc["pads"]]
    ys = [p["y_mm"] for p in doc["pads"]]
    outline = [min(xs) - 3, min(ys) - 3, max(xs) + 3, max(ys) + 3]
    for part in parts:                                  # the fixture keeps no pin names: the supply pins carry the name the fixture gives
        for pin in part["pins"]:
            pin["name"] = pname if (part["ref"], pin["num"]) == (ic, num) else ""
    places = [{"ref": c["ref"], "x": c["x_mm"], "y": c["y_mm"], "rot": int(round(c.get("rotation") or 0)) % 360} for c in doc["components"]]
    return parts, fps, doc, outline, places, (ic, num, pname)


def role_caps(parts, doc, anchor, count=2):
    """The decoupling caps (2 pads, a rail and ground) nearest the anchor pin, by pad distance."""
    pin = next(p for p in doc["pads"] if (p["ref"], p["name"]) == anchor[:2])
    best = []
    for part in parts:
        rail, num = layout._cap_pad(part)
        if rail is None or rail != pin["net"]:
            continue
        pad = next(p for p in doc["pads"] if p["ref"] == part["ref"] and p["name"] == num)
        best.append((math.hypot(pad["x_mm"] - pin["x_mm"], pad["y_mm"] - pin["y_mm"]), part["ref"]))
    return [r for _, r in sorted(best)[:count]]


def _copper_gap(a, b):
    """Edge-to-edge gap of two pad rectangles (x, y, w, h), 0 when they touch or overlap."""
    dx = max(abs(a[0] - b[0]) - (a[2] + b[2]) / 2, 0.0)
    dy = max(abs(a[1] - b[1]) - (a[3] + b[3]) / 2, 0.0)
    return math.hypot(dx, dy)


def search(ref, places, parts, fps, outline, anchor_xy, radius, rail_net, near, near_gap, step=STEP):
    """Every legal spot of cap `ref` (its places entry moved) within `radius` mm of anchor_xy (rail pad to anchor), with the other parts
    fixed. Returns [(distance mm, x, y, rot, copper_ok)]: legal by the placer's problems(); copper_ok = pad gap >= the rule too."""
    part = next(p for p in parts if p["ref"] == ref)
    fp = fps[part["footprint"]]
    others = [p for p in places if p["ref"] != ref]
    boxes = h.boxes_of(others, parts, fps)
    other_doc = h.doc_of(others, parts, fps)
    others_pads = [(p["x_mm"], p["y_mm"], p["sx_mm"], p["sy_mm"], p["net"]) for p in other_doc["pads"]]
    out = []
    n = int((radius + 1.5) / step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, y = round(anchor_xy[0] + i * step, 4), round(anchor_xy[1] + j * step, 4)
            for rot in (0, 90, 180, 270):
                mine = h.doc_of([{"ref": ref, "x": x, "y": y, "rot": rot}], parts, fps)["pads"]
                rail = next(p for p in mine if p["net"] == rail_net)
                d = math.hypot(rail["x_mm"] - anchor_xy[0], rail["y_mm"] - anchor_xy[1])
                if d > radius:
                    continue
                box = layout._moved(layout.rot_box(layout.footprint_box(fp), rot), x, y)
                for side in ("top", "bottom", "left", "right"):
                    lab = layout._label_rect(box, ref, side)
                    if _bad(box, lab, boxes, outline, near, near_gap):
                        continue
                    ok = all(_copper_gap((a["x_mm"], a["y_mm"], a["sx_mm"], a["sy_mm"]), o[:4]) >= COPPER_GAP_MM
                             for a in mine for o in others_pads if o[4] != a["net"] or not o[4])
                    out.append((d, x, y, rot, ok))
                    break
    return out


def _bad(mine, lab, boxes, outline, near, near_gap):
    """problems() for the moved cap only, as the placer counts it: inside the outline (EDGE_MM), no courtyard or designator touching a
    fixed part's courtyard (GAP_MM; the anchor IC's side near_gap). The fixed parts keep no designator box here (more room than the
    placer counts: the answer 'no spot' is then the stronger one)."""
    if not layout._inside(mine, outline, layout.EDGE_MM) or not layout._inside(lab, outline, layout.EDGE_MM):
        return True
    for r, b in boxes.items():
        g = near_gap if r == near else layout.GAP_MM
        if layout._hit(mine, b, g) or layout._hit(lab, b, g):
            return True
    return False
