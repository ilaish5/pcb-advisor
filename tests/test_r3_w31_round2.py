"""R3 / W31 round 2: the 10 mm check on REAL router output (tracks end at the pad edge), X-designated and BOM-role crystals, a drawn route with the crystal
finding kept open (not refused), the no-via reason."""
import math

import pytest

from altium import crystal, negotiate, route
from test_altium_route_negotiate import pad, rules

BOX = [0.0, 0.0, 26.0, 20.0]


def far_board(mcu_x=2.0, xtal_x=17.0, ref="Y1"):
    return {"pads": [pad("U1", "1", mcu_x, 9.4, "OSC_IN"), pad("U1", "2", mcu_x, 10.6, "OSC_OUT"), pad("U1", "3", mcu_x - 1, 9.4, "X"),
                     pad(ref, "1", xtal_x, 9.4, "OSC_IN", 0.8, 0.8), pad(ref, "2", xtal_x, 10.6, "OSC_OUT", 0.8, 0.8)]}


def plan(engine, doc, r):
    return route.plan_routes(doc, BOX, r, seconds=30, layers=2) if engine == "router" else negotiate.plan(doc, BOX, r, seconds=30)


@pytest.mark.parametrize("engine", ["router", "negotiate"])
@pytest.mark.parametrize("mcu_x,xtal_x,over", [(2.0, 17.0, True), (2.0, 15.0, True), (3.0, 20.0, True), (6.0, 12.0, False), (8.0, 14.0, False)])
def test_the_length_check_fires_on_real_router_output(engine, mcu_x, xtal_x, over):
    doc, r = far_board(mcu_x, xtal_x), rules()
    res = plan(engine, doc, r)
    assert res["failed"] == []
    long_ = [m for m in crystal.violations(doc, res["items"], r) if "over the 10 mm limit" in m]
    assert bool(long_) is over, (long_, [(i["kind"], i.get("x1"), i.get("x2")) for i in res["items"]])
    if over:
        assert "OSC_IN" in long_[0] or "OSC_OUT" in long_[0]


@pytest.mark.parametrize("ref", ["X1", "X3", "Y2"])
def test_x_and_y_designated_crystals_are_found(ref):
    z = crystal.zones(far_board(ref=ref))
    assert [q["ref"] for q in z] == [ref]
    assert crystal.is_crystal_ref(ref) and not crystal.is_crystal_ref("U1") and not crystal.is_crystal_ref("XA1")


def test_a_crystal_with_another_designator_is_found_by_its_bom_role():
    lines = [{"key": "Z1", "refs": ["Z1"], "role": "HSE crystal"}, {"key": "C1", "refs": ["C1", "C2"], "role": "crystal load capacitors"},
             {"key": "R1", "refs": ["R1"], "role": "crystal series resistor"}, {"key": "U1", "refs": ["U1"], "role": "MCU"}]
    refs = crystal.refs_from_bom(lines)
    assert refs == ["Z1"]
    assert len(crystal.zones(far_board(ref="Z1"), {"crystal_refs": refs})) == 1
    assert crystal.zones(far_board(ref="Z1")) == []


def test_a_track_ending_at_the_pad_edge_is_joined():
    doc = far_board(6.0, 17.0)
    edge = [{"kind": "track", "net": "OSC_IN", "layer": 1, "x1": 6.2, "y1": 9.4, "x2": 16.6, "y2": 9.4, "width": 0.2}]      # pads are 0.8 wide: x 16.6 is the edge
    msgs = crystal.violations(doc, edge, rules())
    assert any("OSC_IN track is" in m and "over the 10 mm limit" in m for m in msgs), msgs
    away = [dict(edge[0], x2=15.5)]
    assert crystal.violations(doc, away, rules()) == []                 # not joined: not judged


def test_the_route_is_drawn_and_the_finding_kept_open_not_refused():
    """route.violations leaves the crystal rules out when the bridge asks for findings; the same items still carry them."""
    doc = far_board()
    r = rules(crystal_as_finding=True)
    res = plan("router", doc, r)
    assert not [m for m in route.violations(doc, res["items"], r, BOX) if "crystal" in m or "10 mm" in m]
    assert [m for m in crystal.violations(doc, res["items"], r) if "10 mm" in m]
    assert [m for m in route.violations(doc, res["items"], rules(), BOX) if "10 mm" in m]        # the plain check still names it


def test_bridge_records_the_finding_in_open_nets_warnings_and_ledger(empty):
    from altium import bridge
    res = {"open_nets": [], "warnings": ["w"], "summary": "routed"}
    res["crystal_open"] = ["Y1: OSC_IN track is 14.2 mm from U1 pin 1, over the 10 mm limit (general knowledge, AN2867 gives no number): place the crystal nearer the MCU pins and route again",
                           "Y1: 1 via(s) on OSC_OUT (a crystal net stays on one layer, no vias)"]
    bridge._crystal_findings(empty, res)
    assert res["open_nets"] == ["OSC_IN", "OSC_OUT"]
    assert res["warnings"][0].startswith("crystal rule, open finding: Y1: OSC_IN track is 14.2 mm")
    assert "OPEN FINDING (crystal)" in res["summary"]
    import ledger
    items = [i for i in ledger.load(empty)["items"] if i["key"].startswith("crystal:")]
    assert len(items) == 2 and all(i["state"] == "open" for i in items) and "14.2 mm" in items[0]["detail"]


def test_a_bottom_crystal_failure_names_the_no_via_rule():
    pads = [pad("U1", "1", 6, 9.4, "OSC_IN"), pad("U1", "2", 6, 10.6, "OSC_OUT"), pad("U1", "3", 4, 9.4, "X"),
            pad("Y1", "1", 12, 9.4, "OSC_IN", 0.8, 0.8, layer=32), pad("Y1", "2", 12, 10.6, "OSC_OUT", 0.8, 0.8, layer=32)]
    for engine in ("router", "negotiate"):
        res = plan(engine, {"pads": pads}, rules())
        why = " ".join(w for _, w in res["failed"])
        if res["failed"]:
            assert "no-via" in why and "fixed copper (pads" not in why, why


def _y2_board():
    return {"pads": [pad("Y2", "1", 12, 8.85, "LSE_IN", 0.85, 1.7), pad("Y2", "2", 12, 11.15, "LSE_OUT", 0.85, 1.7)]}


def test_a_diagonal_track_past_a_courtyard_corner_is_not_inside_it():
    """A48: the courtyard check grew the box square, so a 45 degree track passing a corner at 0.12 mm (more than its half width 0.1016) was called
    'running through the courtyard', though the routers keep exactly that round distance."""
    doc = _y2_board()
    rect = crystal.zones(doc)[0]["rect"]               # (10.55, 7.375, 13.45, 12.625)
    half = 0.2032 / 2

    def corner_pass(dist):
        """A 45 degree track whose nearest point C is `dist` mm from the top-left courtyard corner (out along the diagonal)."""
        cx, cy = rect[0] - dist / math.sqrt(2), rect[3] + dist / math.sqrt(2)
        return {"kind": "track", "net": "SWO", "layer": 1, "x1": cx - 0.3, "y1": cy - 0.3, "x2": cx + 0.3, "y2": cy + 0.3, "width": 0.2032}, (cx, cy)

    near, (cx, cy) = corner_pass(0.12)
    assert rect[0] - half <= cx and cy <= rect[3] + half        # C is inside the old square grown by the half width
    d = math.hypot(*(max(rect[0] - cx, 0, cx - rect[2]), max(rect[1] - cy, 0, cy - rect[3])))     # true distance of the nearest point to the box
    assert half < d < half * math.sqrt(2), d
    assert not [m for m in crystal.violations(doc, [near], rules()) if "courtyard" in m]
    inside, _ = corner_pass(0.09)                        # 0.09 mm from the corner: under the half width, the track touches the courtyard
    assert [m for m in crystal.violations(doc, [inside], rules()) if "courtyard" in m]
    over = dict(near, x1=rect[0] + 0.05, y1=rect[3] - 0.05, x2=rect[0] - 0.3, y2=rect[3] + 0.3)       # an end inside the courtyard
    assert [m for m in crystal.violations(doc, [over], rules()) if "courtyard" in m]
    grazing = {"kind": "track", "net": "SWO", "layer": 1, "x1": rect[0] - 1, "y1": rect[3] + 0.05, "x2": rect[2] + 1, "y2": rect[3] + 0.05, "width": 0.2032}
    assert [m for m in crystal.violations(doc, [grazing], rules()) if "courtyard" in m]       # 0.05 mm from the edge, under the half width: touches
    cross = {"kind": "track", "net": "SWO", "layer": 1, "x1": 12, "y1": 5, "x2": 12, "y2": 15, "width": 0.2032}
    assert [m for m in crystal.violations(doc, [cross], rules()) if "courtyard" in m]         # straight through, both ends outside


@pytest.mark.parametrize("seed", [2, 6, 8, 10, 11])
def test_the_negotiated_route_around_a_crystal_has_no_courtyard_finding(seed):
    import random
    rnd = random.Random(seed)
    doc = _y2_board()
    doc["pads"].append(pad("B", "1", 12, 10, None, 30, 30, layer=32))          # the bottom is closed: the nets go round the crystal on top
    for k in range(rnd.randint(3, 6)):
        doc["pads"] += [pad(f"R{k}a", "1", 3, rnd.uniform(3, 17), f"N{k}"), pad(f"R{k}b", "1", 21, rnd.uniform(3, 17), f"N{k}")]
    r = rules(crystal_refs=["Y2"], crystal_as_finding=True)
    res = negotiate.plan(doc, [0.0, 0.0, 24.0, 20.0], r, seconds=120, expansions=4_000_000)
    assert not [m for m in crystal.violations(doc, res["items"], r) if "courtyard" in m]


def test_mid_layer_2_is_closed_only_under_a_bottom_crystal():
    """The check and the routers share one list of closed layers (zones()["layers"]): top {1}, bottom {32, 3}, both sides {1, 32, 3}."""
    top = _y2_board()
    bottom = {"pads": [dict(p, layer=32) for p in top["pads"]]}
    assert crystal.zones(top)[0]["layers"] == {1} and crystal.zones(bottom)[0]["layers"] == {32, 3}
    both = {"pads": [top["pads"][0], dict(top["pads"][1], layer=32)]}
    assert crystal.zones(both)[0]["layers"] == {1, 32, 3}
    inner = {"kind": "track", "net": "SWO", "layer": 3, "x1": 12, "y1": 5, "x2": 12, "y2": 15, "width": 0.2032}
    assert not [m for m in crystal.violations(top, [inner], rules()) if "courtyard" in m]        # legal under a top crystal
    assert [m for m in crystal.violations(bottom, [inner], rules()) if "courtyard" in m]
    assert [m for m in crystal.violations(top, [dict(inner, layer=1)], rules()) if "courtyard" in m]


def test_a_via_past_a_courtyard_corner_is_judged_by_round_distance():
    doc = _y2_board()
    x0, y0, x1, y1 = crystal.zones(doc)[0]["rect"]
    r = 0.3048
    out = {"kind": "via", "net": "SWO", "x": x0 - 0.9 * r / 2 ** .5, "y": y1 + 0.9 * r / 2 ** .5, "dia": 2 * r}      # 0.9 r from the corner... inside
    assert [m for m in crystal.violations(doc, [out], rules()) if "courtyard" in m]
    far = dict(out, x=x0 - 1.1 * r / 2 ** .5, y=y1 + 1.1 * r / 2 ** .5)       # 1.1 r from the corner: outside the round distance, inside the square
    assert not [m for m in crystal.violations(doc, [far], rules()) if "courtyard" in m]


def test_four_layer_negotiated_route_with_a_crowded_top_has_no_courtyard_finding():
    import random
    rnd = random.Random(2)
    doc = _y2_board()
    for k in range(5):
        doc["pads"] += [pad(f"R{k}a", "1", 3, rnd.uniform(3, 17), f"N{k}"), pad(f"R{k}b", "1", 21, rnd.uniform(3, 17), f"N{k}")]
    doc["pads"].append(pad("T", "1", 12, 10, None, 30, 30, layer=1))        # a foreign top-layer slab: the top is crowded, the nets use Mid-Layer 2
    r = rules(crystal_refs=["Y2"], crystal_as_finding=True)
    res = negotiate.plan(doc, [0.0, 0.0, 24.0, 20.0], r, seconds=120, layers=4, expansions=4_000_000)
    assert not [m for m in crystal.violations(doc, res["items"], r) if "courtyard" in m]


@pytest.mark.parametrize("pitch", [0.1, 0.127])
def test_a_negotiated_45_degree_step_between_free_points_never_touches_a_courtyard(pitch):
    """A48: the search steps 45 degrees between grid points and never looks at the run between them. Two free points just outside the blocked cells,
    placed symmetrically about a convex corner, are joined by a run that passes closer to the corner than either end. For every sub-pitch shift of the
    crystal, no free diagonal step of any track class may touch the courtyard (judged by the exact check the finished route gets)."""
    for k in range(8):
        off = 0.013 * k
        doc = {"pads": [pad("Y2", "1", 12 + off, 8.85 + off, "LSE_IN", 0.85, 1.7), pad("Y2", "2", 12 + off, 11.15 + off, "LSE_OUT", 0.85, 1.7)]}
        r = rules(crystal_refs=["Y2"], crystal_as_finding=True)
        neg = negotiate.Negotiator(doc, [0.0, 0.0, 24.0, 20.0], r, pitch, 2, [0.2032], None)
        rect = crystal.zones(doc, r)[0]["rect"]
        ix0, ix1 = int((rect[0] - 1) / pitch), int((rect[2] + 1) / pitch) + 1
        iy0, iy1 = int((rect[1] - 1) / pitch), int((rect[3] + 1) / pitch) + 1
        checked = 0
        for c, h in neg.halves.items():
            if c == "via":
                continue
            cells = set().union(*(cs for cs, _ in neg.zone_cells[(c, negotiate.R.TOP)]))
            for ix in range(ix0, ix1):
                for iy in range(iy0, iy1):
                    for dy in (-1, 1):
                        a, b = neg.idx(ix, iy), neg.idx(ix + 1, iy + dy)
                        if a in cells or b in cells:
                            continue
                        (x1, y1), (x2, y2) = neg.xy(a), neg.xy(b)
                        checked += 1
                        assert not crystal._seg_hits_rect(x1, y1, x2, y2, h, rect), (pitch, off, c, (x1, y1), (x2, y2))
        assert checked > 1000


def test_a_net_through_a_two_sided_crystal_on_two_layers_names_both_layers():
    doc = {"pads": [pad("Y2", "1", 12, 8.85, "LSE_IN", 0.85, 1.7), pad("Y2", "2", 12, 11.15, "LSE_OUT", 0.85, 1.7, layer=32)]}
    items = [{"kind": "track", "net": "SWO", "layer": lay, "x1": 12, "y1": 5, "x2": 12, "y2": 15, "width": 0.2032} for lay in (1, 32)]
    msgs = [m for m in crystal.violations(doc, items, rules()) if "courtyard" in m]
    assert len(msgs) == 1 and "top layer" in msgs[0] and "bottom layer" in msgs[0], msgs
