"""Placer spread: on a roomy board the parts use the whole outline (channels for the router), not a tight cluster round the first
placed part. Generic synthetic board (6 ICs, caps, passives, one connector), pure Python, offline."""

import math

from altium import layout
from test_altium_layout_decap_xtal import FPS as BASE_FPS, fp, part

FPS = {**BASE_FPS, "CONN": fp("CONN", [("1", -1.5, 0, 1, 1), ("2", 1.5, 0, 1, 1)]),
       "R": fp("R", [("1", -0.9, 0, 0.9, 1), ("2", 0.9, 0, 0.9, 1)])}
SIDE = 70.0


def board(nic=6, caps=2, res=2):
    parts = [part("J1", "CONN", ["IO1", "GND"])]
    for k in range(nic):
        nets = [f"N{k}_{i}" for i in range(16)]
        nets[0] = nets[5] = nets[10] = "+3V3"
        nets[3] = nets[7] = "GND"
        nets[2] = f"S{k - 1}" if k else "IO1"
        nets[1] = f"S{k}"
        names = ["VDD" if n == "+3V3" else "VSS" if n == "GND" else f"P{i}" for i, n in enumerate(nets)]
        parts.append(part(f"U{k + 1}", "MCU", nets, names))
    n = 0
    for _ in range(nic * caps):
        n += 1
        parts.append(part(f"C{n}", "C0402", ["+3V3", "GND"], value="100nF"))
    for k in range(nic):
        for j in range(res):
            n += 1
            parts.append(part(f"R{n}", "R", [f"N{k}_{8 + j}", f"N{(k + 1) % nic}_{8 + j}"]))
    return parts


def boxes(plan, parts):
    out = {}
    for p in plan["places"]:
        f = FPS[next(q for q in parts if q["ref"] == p["ref"])["footprint"]]
        out[p["ref"]] = layout._moved(layout.rot_box(layout.footprint_box(f), p["rot"]), p["x"], p["y"])
    return out


def test_parts_spread_over_the_whole_board():
    parts = board()
    assert len(parts) >= 30
    plan = layout.plan_placement(parts, FPS, [0, 0, SIDE, SIDE])
    assert not plan["errors"]
    bx = boxes(plan, parts)
    usable = SIDE - 2 * layout.EDGE_MM
    assert (max(b[2] for b in bx.values()) - min(b[0] for b in bx.values())) >= 0.75 * usable
    assert (max(b[3] for b in bx.values()) - min(b[1] for b in bx.values())) >= 0.75 * usable
    refs = list(bx)
    for i, a in enumerate(refs):                                   # no overlap
        for b in refs[i + 1:]:
            assert not layout._hit(bx[a], bx[b], 0.0), (a, b)
    for p in plan["places"]:                                       # every pad inside the board
        f = FPS[next(q for q in parts if q["ref"] == p["ref"])["footprint"]]
        for q in f["pads"]:
            x, y = layout.rot_point(q["x"] * layout.MIL, q["y"] * layout.MIL, p["rot"])
            assert 0 <= p["x"] + x <= SIDE and 0 <= p["y"] + y <= SIDE


def test_decaps_stay_near_their_ic_and_the_connector_at_an_edge():
    parts = board()
    plan = layout.plan_placement(parts, FPS, [0, 0, SIDE, SIDE])
    assert not [f for f in plan["findings"] if f["level"] == "error"]      # an error finding = a cap farther than DECAP_NEAR_MM
    j = boxes(plan, parts)["J1"]
    assert min(j[0], j[1], SIDE - j[2], SIDE - j[3]) <= layout.EDGE_MM + 1.0


def mcu_board(nic=6):
    """The spread board plus an MCU with 4 supply pins, 4 decaps, a crystal and its two load caps (all its own)."""
    parts = board(nic=nic, caps=1, res=1)
    nets = [f"M{i}" for i in range(16)]
    names = [f"PA{i}" for i in range(16)]
    for i in (0, 5, 10, 15):
        nets[i], names[i] = "VDDM", "VDD"
    for i in (3, 7, 11, 12):
        nets[i], names[i] = "GND", "VSS"
    nets[13], names[13] = "OSC_IN", "PH0-OSC_IN"
    nets[14], names[14] = "OSC_OUT", "PH1-OSC_OUT"
    parts.append(part("U9", "MCU", nets, names))
    parts += [part(f"C9{i}", "C0402", ["VDDM", "GND"], value="100nF") for i in range(4)]
    parts += [part("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz"),
              part("C95", "C0402", ["OSC_IN", "GND"], value="12pF"), part("C96", "C0402", ["OSC_OUT", "GND"], value="12pF")]
    return parts


def _pad(plan, parts, ref, pad):
    p = next(q for q in plan["places"] if q["ref"] == ref)
    f = FPS[next(q for q in parts if q["ref"] == ref)["footprint"]]
    q = next(q for q in f["pads"] if q["name"] == pad)
    rx, ry = layout.rot_point(q["x"] * layout.MIL, q["y"] * layout.MIL, p["rot"])
    return p["x"] + rx, p["y"] + ry


def _own_cap_distances(plan, parts):
    out = {}
    for c in ("C90", "C91", "C92", "C93"):
        cx, cy = _pad(plan, parts, c, "1")
        out[c] = min(math.hypot(cx - _pad(plan, parts, "U9", p)[0], cy - _pad(plan, parts, "U9", p)[1]) for p in ("1", "6", "11", "16"))
    return out


def test_halos_never_push_an_ics_own_decaps_and_crystal_away():
    parts = mcu_board()
    plan = layout.plan_placement(parts, FPS, [0, 0, SIDE, SIDE])
    assert not plan["errors"], plan["errors"]
    assert not [f for f in plan["findings"] if f["level"] == "error"], plan["findings"]
    for c, dist in _own_cap_distances(plan, parts).items():
        assert dist <= layout.DECAP_NEAR_MM + layout.DECAP_TOL_MM, (c, dist)
    assert plan["crystals"][0]["max_mm"] <= layout.XTAL_NEAR_MM, plan["crystals"]
    bx = boxes(plan, parts)
    usable = SIDE - 2 * layout.EDGE_MM
    assert (max(b[2] for b in bx.values()) - min(b[0] for b in bx.values())) >= 0.75 * usable
    assert (max(b[3] for b in bx.values()) - min(b[1] for b in bx.values())) >= 0.75 * usable


def test_a_tight_board_still_places_with_no_new_error_finding():
    parts = mcu_board(nic=2)
    plan = layout.plan_placement(parts, FPS, [0, 0, 36, 36])
    assert not plan["errors"], plan["errors"]
    assert not [f for f in plan["findings"] if f["level"] == "error"], plan["findings"]


def test_load_caps_stay_within_their_rule_of_the_crystal_on_a_60_board():
    parts = mcu_board()
    plan = layout.plan_placement(parts, FPS, [0, 0, 60, 60])
    assert not plan["errors"], plan["errors"]
    for c, net in (("C95", "1"), ("C96", "1")):
        cx, cy = _pad(plan, parts, c, net)
        y = min(math.hypot(cx - _pad(plan, parts, "Y1", p)[0], cy - _pad(plan, parts, "Y1", p)[1]) for p in ("1", "2"))
        assert y <= layout.LOAD_NEAR_MM + 2.0, (c, y)
    assert plan["crystals"][0]["max_mm"] <= layout.XTAL_NEAR_MM


def test_connector_side_parts_stay_near_the_connector():
    parts = board() + [part("D1", "R", ["IO1", "GND"], value="TVS ESD")]
    plan = layout.plan_placement(parts, FPS, [0, 0, 60, 60])
    assert not plan["errors"], plan["errors"]
    jx, jy = _pad(plan, parts, "J1", "1")
    dx, dy = _pad(plan, parts, "D1", "1")
    assert layout.esd_paths(parts), "the test part must be read as an ESD part"
    assert math.hypot(jx - dx, jy - dy) <= layout.ESD_NEAR_MM + 3.0
    assert not [f for f in plan["findings"] if f["level"] == "error"]


def test_cluster_is_centred_on_a_60_board():
    parts = mcu_board(nic=4)
    plan = layout.plan_placement(parts, FPS, [0, 0, 60, 60])
    assert not plan["errors"], plan["errors"]
    bx = {r: b for r, b in boxes(plan, parts).items() if r != "J1"}
    assert abs((max(b[2] for b in bx.values()) + min(b[0] for b in bx.values())) / 2 - 30) <= 6.0
    assert abs((max(b[3] for b in bx.values()) + min(b[1] for b in bx.values())) / 2 - 30) <= 6.0


def test_block_centring_never_lengthens_the_wiring_to_an_edge_connector():
    """A cluster tied to a connector at the edge is not moved away to the middle of a big board when that would lengthen the wiring."""
    parts = [part("J1", "CONN", ["IO1", "GND"]), part("U1", "MCU", ["IO1", "+3V3", "GND"] + [f"N{i}" for i in range(13)],
                                                      ["P0", "VDD", "VSS"] + [f"P{i}" for i in range(3, 16)]),
             part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    side = 150.0
    plan = layout.plan_placement(parts, FPS, [0, 0, side, side])
    assert not plan["errors"]
    pos = {p["ref"]: (p["x"], p["y"]) for p in plan["places"]}
    d = math.hypot(pos["U1"][0] - pos["J1"][0], pos["U1"][1] - pos["J1"][1])
    assert d < 0.4 * side, d                       # centred on the board it would be about 60+ mm from the connector
