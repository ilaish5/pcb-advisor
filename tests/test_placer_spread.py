"""Placer spread: on a roomy board the parts use the whole outline (channels for the router), not a tight cluster round the first
placed part. Generic synthetic board (6 ICs, caps, passives, one connector), pure Python, offline."""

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
