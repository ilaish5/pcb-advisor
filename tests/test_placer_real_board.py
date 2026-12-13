"""The placer on the REAL inputs of a 4-layer sensor board (tests/fixtures/placer/sensor_board_4l.json: 31 parts, an STM32 in a 48-pin QFN,
two crystals with load caps, a USB-C with its ESD part, a SIM socket), planned offline the way bridge.place_on plans it (no Altium).

Live (13/12) the placed parts sat in one corner of the 60 x 60 and 70 x 70 boards although the placer was meant to centre them. Cause: the
SIM socket's library footprint holds a 3D body that stands 21 mm beside its own pads, and a generated courtyard that wraps it; both were
counted as the part, so the socket was a 47 x 26 mm wall (a quarter of the board) and nothing could be moved past it. The same board,
planned from the library as it is, must now give a socket of its own size and a cluster centred on the board."""
import copy
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/scripts")

from altium import layout  # noqa: E402

FIX = json.load(open(ROOT + "/tests/fixtures/placer/sensor_board_4l.json", encoding="utf-8"))
PARTS, FPS = FIX["parts"], FIX["footprints"]
RULES = {"fixed": {}, "keepouts": [], "edge": {}, "apart": [], "antenna": {}}
_CACHE = {}


def _plan(size):
    if size not in _CACHE:
        dirs = {p["ref"]: layout.opening_dir(FPS[p["footprint"]]) for p in PARTS if layout.is_connector(p["ref"])}       # as bridge.place_on derives them
        plan = layout.plan_placement(copy.deepcopy(PARTS), FPS, [0.0, 0.0, float(size), float(size)], clearance_mm=FIX["clearance_mm"],
                                     connector_dirs={r: d for r, d in dirs.items() if d is not None}, edge_copper_mm=FIX["edge_copper_mm"],
                                     rules=copy.deepcopy(RULES))
        places = {p["ref"]: p for p in plan["places"]}
        fp = {p["ref"]: FPS[p["footprint"]] for p in PARTS}
        boxes = {r: layout._moved(layout.rot_box(layout.footprint_box(fp[r]), pl["rot"]), pl["x"], pl["y"]) for r, pl in places.items()}
        block = layout._union([b for r, b in boxes.items() if not layout.is_connector(r)])
        _CACHE[size] = (plan, places, boxes, block)
    return _CACHE[size]


def test_a_library_body_beside_its_part_is_not_the_part():
    box = layout.footprint_box(FPS["SIM-SMD_LX_XDFP-0090-012"])
    w, h = box[2] - box[0], box[3] - box[1]
    print(f"\nSIM socket courtyard {w:.1f} x {h:.1f} mm (47 x 26 with the stray body counted)")
    assert w < 20 and h < 20


@pytest.mark.parametrize("size", [60, 70])
def test_cluster_is_centred_and_uses_the_board(size):
    plan, places, boxes, block = _plan(size)
    cx, cy = (block[0] + block[2]) / 2, (block[1] + block[3]) / 2
    print(f"\n{size}x{size}: {len(places)} parts, cluster box {[round(v, 1) for v in block]}, centre ({cx:.1f}, {cy:.1f}), warnings {len(plan['warnings'])}")
    assert plan["errors"] == [] and len(places) == len(PARTS)
    assert abs(cx - size / 2) <= 12.5 and abs(cy - size / 2) <= 12.5     # centred, to a fifth of the board (the cluster is held by the connectors on two edges)
    assert (block[2] - block[0]) >= 0.55 * size and (block[3] - block[1]) >= 0.55 * size      # and spread over the board, not packed in a corner
    assert len(plan["warnings"]) <= 6


@pytest.mark.parametrize("size", [60, 70])
def test_esd_part_is_beside_its_connector_and_crystal_caps_stay_near_their_crystal(size):
    plan, places, boxes, block = _plan(size)
    esd = [f for f in plan["findings"] if f["ref"] == "U6"]
    assert esd == []                                                         # the USB ESD part is within its connector rule
    gap = layout._box_gap(boxes["U6"], boxes["J1"])
    print(f"\n{size}x{size}: ESD U6 to USB-C J1 {gap:.1f} mm (box to box)")
    assert gap <= 5.0
    for cap, xtal in (("C9", "Y1"), ("C10", "Y1"), ("C11", "Y2"), ("C12", "Y2")):          # beside the crystal, not across the board
        d = layout._box_gap(boxes[cap], boxes[xtal])
        print(f"  {cap} to {xtal}: {d:.1f} mm")
        assert d <= 4.0


def _fp(pads, silk=None, mech=None, body=None):
    """A read_pcblib-shaped footprint; boxes in mm (the reader gives mil)."""
    m = 1 / layout.MIL
    ext = {}
    if silk:
        ext["silk"] = [v * m for v in silk]
    if body:
        ext["body"] = [v * m for v in body]
    out = {"pads": [{"name": str(i), "x": x * m, "y": y * m, "xsize": 1.0 * m, "ysize": 1.0 * m} for i, (x, y) in enumerate(pads, 1)], "extent": ext}
    if mech:
        out["mech_layers"] = {k: [v * m for v in b] for k, b in mech.items()}
    return out


def test_stray_body_is_one_rule_for_plan_read_back_and_opening_direction():
    """Defect 2: the planner, real_boxes (verify_layout's read-back) and checks/board.py take the same body: the stray one is left out."""
    from checks import board as board_checks
    fp = FPS["SIM-SMD_LX_XDFP-0090-012"]
    assert layout.stray_body_mm(fp) is not None and "J2" not in layout.stray_body_text("SIM", 13.0)
    pads = [{"ref": "J2", "name": "1", "x_mm": 30.0, "y_mm": 30.0, "sx_mm": 1.0, "sy_mm": 1.0}]
    comp = {"ref": "J2", "pattern": "SIM-SMD_LX_XDFP-0090-012", "x_mm": 30.0, "y_mm": 30.0, "rotation": 0.0,
            "body_bbox_mm": [51.0, 30.0, 67.0, 45.0], "outline_bbox_mm": [22.0, 20.0, 38.0, 36.0]}
    doc = {"components": [comp], "pads": pads}
    boxes = layout.real_boxes(doc, {comp["pattern"]: fp})["J2"]
    assert boxes[2] < 45, boxes                                  # the body 21 mm beside the pads is not in the part's box (it would reach x=67)
    assert layout.real_boxes(doc)["J2"][2] < 45                  # the same without the library
    d = board_checks.derive_opening_direction(comp, pads)
    assert d["source"] == "outline"                              # the direction comes from the outline, not from the stray body


def test_lying_part_keeps_its_far_body_and_a_part_with_its_own_courtyard_keeps_it():
    pads = [(0, 0), (2.54, 0), (5.08, 0)]
    lying = _fp(pads, body=[0, 6, 10, 16])                                    # TO-220 lying: body 6 mm from the pads, no silk, no courtyard
    assert layout.stray_body_mm(lying) is None
    assert layout.footprint_extent(lying)[3] >= 16
    with_court = _fp(pads, mech={"69": [-1, -1, 11, 17]}, body=[0, 6, 10, 16])   # its courtyard holds pads and body: not "elsewhere"
    assert layout.stray_body_mm(with_court) is None
    stray = _fp(pads, silk=[-1, -1, 6, 1], mech={"69": [-1.5, -1.5, 6.5, 1.5], "71": [-1, -1, 30, 15]}, body=[20, 2, 30, 12])
    assert layout.stray_body_mm(stray) is not None
    ext = layout.footprint_extent(stray)
    assert ext[2] < 8                                                         # body and its wrapper left out, the part's own courtyard stays
    assert layout.footprint_extent(_fp(pads, silk=[-1, -1, 6, 1], mech={"69": [-1.5, -1.5, 6.5, 1.5]}))[2] == pytest.approx(6.5)


@pytest.mark.parametrize("size", [60, 70])
def test_stray_body_gives_one_library_finding(size):
    plan = _plan(size)[0]
    lib = [f for f in plan["findings"] if f.get("library")]
    assert len(lib) == 1 and lib[0]["ref"] == "J2" and "3D model sits" in lib[0]["text"] and "move it onto the pads" in lib[0]["text"]
