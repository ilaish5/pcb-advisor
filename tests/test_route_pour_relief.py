"""E2E 20/12: Altium rejected a route that the router counted as complete ("1 connection left open (GND: via at (610.236, 535.433) to
pad U2-2)", DRC also "Net Antennae" on that via), and "Route again" on the board put back drew the same plan and failed the same way.

Cause: a ground pad was dropped to the bottom pour by a via that sat in the middle of a 45 degree channel between two bottom tracks of
other nets (0.707 mm from each centre line). The pour joins a via by a thermal relief (the board's PolygonConnect rule: a 0.254 mm air
gap ring and four 0.254 mm spokes at 0/90/180/270 degrees). In that channel every spoke would come within the clearance of one of the two
tracks, so Altium drew none and the via was joined to nothing below, while the router's check only asked whether the via's cell lay in
the biggest piece of the pour. Read back from the 32 x 27 mm board that passed: a via with one spoke blocked had its ring open on that
side and three spokes, as this model says.

Fix: the router reads the PolygonConnect rule and counts a pour joint only when at least one spoke keeps the clearance and ends in the
main piece of the pour (with the net's own air gap rings cut out of it); a pad whose joint has none is tied by a track to the rest of the
net (its dead drop is taken off), or the net is routed by tracks, or it is named before anything is written. A route that Altium's check
rejected is remembered for that board: the next run plans without the vias Altium named and never draws a rejected plan again.
Synthetic boards only, no project file. Offline: no Altium."""
import math
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_altium_route_negotiate import pad  # noqa: E402

from altium import bridge, route, route_cache  # noqa: E402

CLEAR, W, VIA, HOLE = 0.1524, 0.2032, 0.6096, 0.3048            # 6 mil, 8 mil, 24 / 12 mil: the JLC numbers of the E2E board
RELIEF = {"style": "relief", "gap": 0.254, "width": 0.254, "angle": 90}
BOX = (0.0, 0.0, 30.0, 25.0)
VX, VY = 15.5, 13.6                                               # the via Altium found joined to nothing
CHANNEL = [((11.1, 19.0), (17.1, 13.0), "LED"), ((12.7, 15.4), (22.0, 6.1), "CLK")]      # its two neighbours on the bottom layer


def _rules(**kw):
    return dict(route.DEFAULTS, clearance=CLEAR, width=W, width_min=0.127, via_dia=VIA, via_hole=HOLE, net_width={}, net_current={},
                net_estimate={}, allow_narrow=False, edge=0.3048, **kw)


def _rule_rec(**kw):
    rec = {"RULEKIND": "PolygonConnect", "ENABLED": "TRUE", "SCOPE1EXPRESSION": "All", "PRIORITY": "1", "CONNECTSTYLE": "Relief",
           "RELIEFCONDUCTORWIDTH": "10mil", "AIRGAPWIDTH": "10mil", "RELIEFENTRIES": "4", "POLYGONRELIEFANGLE": "90 Angle"}
    rec.update(kw)
    return rec


def _others(tracks):
    return [("seg", a, b, W / 2) for a, b, _ in tracks]


# ---------------------------------------------------------------- the rule

def test_the_polygon_connect_rule_is_read_as_altium_applies_it():
    assert route.pour_relief_of({"rules": [_rule_rec()]}) == RELIEF
    assert route.rules_from_doc({"rules": [_rule_rec()]})["pour_relief"] == RELIEF
    assert route.pour_relief_of({"rules": [_rule_rec(CONNECTSTYLE="Direct")]}) == {"style": "direct"}
    assert route.pour_relief_of({"rules": [_rule_rec(CONNECTSTYLE="NoConnect")]}) == {"style": "none"}
    assert route.pour_relief_of({"rules": [_rule_rec(POLYGONRELIEFANGLE="45 Angle")]})["angle"] == 45
    assert route.pour_relief_of({"rules": [_rule_rec(ENABLED="FALSE")]}) is None
    assert route.pour_relief_of({"rules": []}) is None and "pour_relief" not in route.rules_from_doc({"rules": []})     # nothing assumed
    two = [_rule_rec(PRIORITY="2", AIRGAPWIDTH="20mil"), _rule_rec(PRIORITY="1", SCOPE1EXPRESSION="IsVia", AIRGAPWIDTH="12mil")]
    assert math.isclose(route.pour_relief_of({"rules": two})["gap"], 12 * 0.0254)                # the first by priority wins
    assert route.pour_relief_of({"rules": [_rule_rec(SCOPE1EXPRESSION="InNet('X')")]}) is None    # a rule for one net is not the vias' rule


# ---------------------------------------------------------------- the spokes

def test_a_via_in_the_45_degree_channel_of_the_e2e_board_has_no_spoke_and_one_in_the_open_has_four():
    spokes = lambda tracks, rel=RELIEF: route.relief_spokes("GND", VX, VY, (VIA / 2, VIA / 2), rel, CLEAR, _others(tracks), BOX, 0.3048)
    assert spokes(CHANNEL) == []                                  # every spoke comes within 6 mil of one of the two tracks
    assert len(spokes(CHANNEL[:1])) == 2                          # one neighbour closes the two spokes on its side
    assert len(spokes([])) == 4
    assert spokes(CHANNEL, {"style": "direct"}) is None           # a direct connect has no spokes: nothing to check
    assert spokes([], {"style": "none"}) == []                    # never joined by the pour


def test_a_spoke_into_the_board_edge_is_not_counted():
    assert len(route.relief_spokes("GND", 0.75, 12.0, (VIA / 2, VIA / 2), RELIEF, CLEAR, [], BOX, 0.3048)) == 3


# ---------------------------------------------------------------- the router's pour check

def _channel_router(rules):
    doc = {"nets": ["GND", "LED", "CLK"], "rules": [],
           "pads": [pad("U1", "5", VX - 0.8, VY - 1.3, "GND", 0.36, 1.2), pad("J1", "1", 3.0, 3.0, "GND", 1.6, 1.6, layer=74, hole=0.9),
                    pad("D1", "1", 11.1, 19.0, "LED"), pad("D2", "1", 17.1, 13.0, "LED"), pad("T1", "1", 12.7, 15.4, "CLK"), pad("T2", "1", 22.0, 6.1, "CLK")],
           "tracks": [{"net": n, "layer": 32, "x1_mm": a[0], "y1_mm": a[1], "x2_mm": b[0], "y2_mm": b[1], "width_mm": W} for a, b, n in CHANNEL]}
    rt = route.Router(doc, BOX, rules, 0.1)
    return rt


def _drop_at(rt, x, y):
    c = rt.idx(*rt.cell_of(x, y))
    rt.commit("GND", [[(route.TOP, c), (route.BOT, c)]], [], W)
    return {"U1-5": ("pour", c), "J1-1": ("pour", None)}


def test_the_pour_check_finds_the_drop_via_that_altium_leaves_unjoined():
    rt = _channel_router(_rules(pour_relief=RELIEF))
    assert route._pour_cut_off(rt, "GND", _drop_at(rt, VX, VY)) == ["U1-5"]
    rt = _channel_router(_rules())                                # no PolygonConnect rule (the old check): the via counts as in the pour
    assert route._pour_cut_off(rt, "GND", _drop_at(rt, VX, VY)) == []
    rt = _channel_router(_rules(pour_relief={"style": "direct"}))
    assert route._pour_cut_off(rt, "GND", _drop_at(rt, VX, VY)) == []


def test_a_drop_via_with_room_for_its_spokes_is_in_the_pour():
    rt = _channel_router(_rules(pour_relief=RELIEF))
    assert route._pour_cut_off(rt, "GND", _drop_at(rt, 20.0, 20.0)) == []


def test_with_no_connect_the_pour_joins_nothing():
    rt = _channel_router(_rules(pour_relief={"style": "none"}))
    assert route._pour_cut_off(rt, "GND", _drop_at(rt, 20.0, 20.0)) == ["J1-1", "U1-5"]


def test_a_dead_drop_is_taken_off_with_its_stub_only():
    rt = _channel_router(_rules(pour_relief=RELIEF))
    c = rt.idx(*rt.cell_of(VX, VY))
    a = rt.idx(*rt.cell_of(VX - 0.8, VY - 0.8))
    keep = rt.idx(*rt.cell_of(3.0, 3.0))
    rt.commit("GND", [[(route.TOP, a), (route.TOP, c), (route.BOT, c)], [(route.TOP, keep), (route.TOP, keep + 3)]], [], W, tags=["U1-5", "J1-1"])
    route._take_off_drops(rt, "GND", ["U1-5"])
    left = rt.routed["GND"]["items"]
    assert not [i for i in left if i["kind"] == "via"] and c not in rt.routed["GND"]["vias"]
    assert [i.get("drop") for i in left] == ["J1-1"]               # the other pad's copper stays


# ---------------------------------------------------------------- a whole plan

def _plan_board():
    """A ground pad whose nearest way into the pour lies in a 45 degree channel between two bottom tracks of other nets, which are
    fixed copper on the board; two through hole ground pads anchor the pour."""
    pads = [pad("U1", "5", VX, VY + 0.2, "GND", 0.36, 0.9), pad("J1", "1", 3.0, 3.0, "GND", 1.6, 1.6, layer=74, hole=0.9),
            pad("J2", "1", 27.0, 22.0, "GND", 1.6, 1.6, layer=74, hole=0.9)]
    tracks = [{"net": n, "layer": 32, "x1_mm": a[0] - 3, "y1_mm": a[1] + 3, "x2_mm": b[0] + 3, "y2_mm": b[1] - 3, "width_mm": W} for a, b, n in CHANNEL]
    return {"nets": ["GND", "LED", "CLK"], "rules": [_rule_rec()], "pads": pads, "tracks": tracks}


def test_a_plan_never_counts_a_drop_via_that_has_no_spoke():
    doc = _plan_board()
    r = dict(route.rules_from_doc(doc), clearance=CLEAR, width=W, via_dia=VIA, via_hole=HOLE, net_current={}, net_estimate={}, allow_narrow=False)
    plan = route.plan_routes(doc, BOX, r, seconds=30, pour_net="GND")
    assert "GND" in plan["routed"] and not plan["failed"], plan["failed"]
    assert not route.violations(doc, plan["items"], r, BOX)
    others = [s["geo"] for s in route.fixed_shapes(doc, r) if route.BOT in s["layers"] and s["net"] != "GND"]
    spokes = lambda p: [len(route.relief_spokes("GND", v["x"], v["y"], (VIA / 2, VIA / 2), RELIEF, CLEAR, others, BOX, r["edge"]))
                        for v in p["items"] if v["kind"] == "via" and v["net"] == "GND"]
    assert 0 not in spokes(plan)
    old = route.plan_routes(doc, BOX, {k: v for k, v in r.items() if k != "pour_relief"}, seconds=30, pour_net="GND")
    assert 0 in spokes(old)                                       # the check before the fix: a via Altium joins to nothing, counted as in the pour


# ---------------------------------------------------------------- Route again

E2E_LINE = ("Un-Routed Net Constraint ( (All) )|||Un-Routed Net Constraint: Net GND Between Via (610.236mil,535.433mil) from Top Layer "
            "to Bottom Layer And Pad U2-2(846.457mil,557.087mil) on Top Layer")


def test_a_rejected_plan_is_kept_for_its_board_only(tmp_path):
    plan = {"items": [{"kind": "via", "x": 15.5, "y": 13.6, "dia": VIA, "net": "GND"}]}
    assert route_cache.open_vias([E2E_LINE]) == [["GND", 15.5, 13.6]]
    assert route_cache.remember_rejected(tmp_path, "fp1", plan, [E2E_LINE], "GND: via to pad U2-2")
    rec = route_cache.rejected(tmp_path, "fp1")
    assert rec["plans"] == [route_cache.plan_hash(plan)] and rec["avoid_vias"] == [["GND", 15.5, 13.6]] and "U2-2" in rec["said"]
    assert route_cache.rejected(tmp_path, "fp2") is None          # another board (resized, placed again): forgotten
    moved = {"items": [dict(plan["items"][0], x=15.6)]}
    assert route_cache.plan_hash(moved) != route_cache.plan_hash(plan)
    route_cache.forget_rejected(tmp_path)
    assert route_cache.rejected(tmp_path, "fp1") is None


def test_the_router_puts_no_via_where_altium_found_one_joined_to_nothing():
    rt = route.Router({"nets": [], "pads": []}, BOX, _rules(avoid_vias=[["GND", VX, VY]]), 0.1)
    assert rt.novia[rt.idx(*rt.cell_of(VX, VY))] and rt.novia[rt.idx(*rt.cell_of(VX + 0.5, VY))]
    assert not rt.novia[rt.idx(*rt.cell_of(VX + 1.0, VY))]


def _bridge_fakes(monkeypatch, tmp_path, drc_lines):
    import altium.pcbdoc as pcbdoc
    doc = {"nets": ["A"], "pads": [pad("R1", "1", 5, 5, "A"), pad("R2", "1", 15, 5, "A")], "rules": []}
    calls = {"drawn": 0, "restore": 0}

    def run(cmds, **kw):
        if any(c[0] == "ROUTEBEGIN" for c in cmds):
            calls["drawn"] += 1
        return ["pcbcheck rect=1 objects=0 parts=2 tracks=0 outline_pts=4 box_mil=0,0,787,787"]
    state = {"n": 0}

    def drc(prj, pcb, report):
        state["n"] += 1
        if state["n"] % 2 == 1:         # the check before routing
            return {"rules": {}, "violations": [], "unrouted": 0, "total": 0, "complete": True, "clean": True}
        return {"rules": {"Un-Routed Net Constraint ( (All) )": len(drc_lines)}, "violations": list(drc_lines), "unrouted": len(drc_lines),
                "total": len(drc_lines), "complete": True, "clean": not drc_lines}
    monkeypatch.setattr(bridge, "run_commands", run)
    monkeypatch.setattr(bridge, "run_drc", drc)
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: str(tmp_path / "bk"))
    monkeypatch.setattr(bridge, "_restore", lambda prj, pcb, bk: calls.__setitem__("restore", calls["restore"] + 1) or True)
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda path, geometry=False: dict(doc, tracks=[], vias=[]))
    (tmp_path / "B.PcbDoc").write_bytes(b"the board as placed")
    (tmp_path / "proj").mkdir()
    return calls


def test_route_again_on_the_board_put_back_never_draws_the_rejected_plan_again(tmp_path, monkeypatch):
    line = E2E_LINE.replace("GND", "A")
    calls = _bridge_fakes(monkeypatch, tmp_path, [line])
    go = lambda: bridge.route_on(tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc", seconds=20, pour=False, plan_cache=tmp_path / "proj")
    first = go()
    assert first["restored"] and calls["drawn"] == 1
    assert route_cache.rejected(tmp_path / "proj", route_cache.fingerprint(tmp_path / "B.PcbDoc"))
    again = go()                       # the same board, the same rules: the planner makes the same plan
    assert calls["drawn"] == 1 and not again["written"] and not again["restored"]
    assert "rejected on this board before" in again["summary"] and "A: via at" in again["summary"] and "larger" in again["summary"]
    (tmp_path / "B.PcbDoc").write_bytes(b"the board placed again")       # another board: planned and drawn as usual
    go()
    assert calls["drawn"] == 2


def test_a_route_that_checks_out_forgets_the_rejection(tmp_path, monkeypatch):
    calls = _bridge_fakes(monkeypatch, tmp_path, [])
    route_cache.remember_rejected(tmp_path / "proj", route_cache.fingerprint(tmp_path / "B.PcbDoc"), {"items": []}, [], "x")
    from altium import layout
    monkeypatch.setattr(layout, "unrouted", lambda doc: [])             # the read-back fake has no tracks: the board is joined
    res = bridge.route_on(tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc", seconds=20, pour=False, plan_cache=tmp_path / "proj")
    assert res["written"] and not res["restored"] and calls["drawn"] == 1, res["problems"]
    assert not (tmp_path / "proj" / route_cache.REJECTED).exists()


def test_a_check_that_could_not_be_read_is_no_rejection_to_remember(tmp_path, monkeypatch):
    calls = _bridge_fakes(monkeypatch, tmp_path, [])
    state = {"n": 0}

    def drc(prj, pcb, report):
        state["n"] += 1
        return {"rules": {}, "violations": [], "unrouted": 0, "total": 0, "complete": state["n"] == 1, "clean": state["n"] == 1}
    monkeypatch.setattr(bridge, "run_drc", drc)
    res = bridge.route_on(tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc", seconds=20, pour=False, plan_cache=tmp_path / "proj")
    assert res["restored"] and calls["drawn"] == 1
    assert route_cache.rejected(tmp_path / "proj", route_cache.fingerprint(tmp_path / "B.PcbDoc")) is None     # Route again draws it again
