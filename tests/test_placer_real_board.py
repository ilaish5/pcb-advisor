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
