"""The rest run on a drawn board: the gate (cut-outs are no copper), Mid-Layer 2 copper as an obstacle, the board's copper as a kept plan,
a targeted first ring of rip-up, the plane cut-off check, and the drawing like a full route. Offline: no Altium."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_altium_route_negotiate import pad, rules, saved  # noqa: E402
from test_route_rest import BOX, boxed_in, kept_plan  # noqa: E402

from altium import bridge, negotiate, route  # noqa: E402

CUT = {"layer": 2, "polygon": False, "kind": 1, "in_component": False, "points_mm": [(1, 1), (2, 1), (2, 2), (1, 2)]}


def _board(doc, plan):
    """The doc as read from the saved board: the plan's copper as tracks and vias (what the router drew)."""
    return dict(saved(doc, plan), regions=[])


def _far_net(doc):
    """A third net C routed far from everything: its copper is on the board, nothing near it is open."""
    doc["pads"] += [pad("R5", "1", 2.0, 10.0, "C"), pad("R6", "1", 4.0, 10.0, "C")]
    doc["nets"] = doc["nets"] + ["C"]
    return [{"kind": "track", "layer": 1, "x1": 2.0, "y1": 10.0, "x2": 4.0, "y2": 10.0, "width": 0.2, "net": "C"}]


# ---- 1: the gate
def test_cut_outs_and_our_mid2_tracks_are_no_inner_copper_but_hand_copper_still_is():
    pours = [{"layer": 2, "polygon": True, "kind": 0}, {"layer": 3, "polygon": True, "kind": 0}, CUT, dict(CUT, layer=3)]
    assert route.inner_copper({"regions": pours}, 4) == []
    assert route.inner_copper({"regions": pours, "tracks": [{"layer": 3, "net": "A"}]}, 4) == []
    assert route.inner_copper({"regions": pours + [{"layer": 2, "polygon": False, "kind": 0}]}, 4) == [2]       # copper that is not a pour
    assert route.inner_copper({"tracks": [{"layer": 5, "net": "A"}]}, 4) == [5]
    assert route.inner_copper({"tracks": [{"layer": 3, "net": None}]}, 4) == [3]
    assert route.inner_copper({"regions": [CUT]}, 2) == []           # a cut-out is no copper on 2 layers either
    assert route.inner_copper({"tracks": [{"layer": 3, "net": "A"}]}, 2) == [3]


# ---- 2: Mid-Layer 2 copper is an obstacle
def test_a_mid2_track_is_a_shape_on_mid_and_blocks_cells_only_when_the_round_has_that_layer():
    doc, r = boxed_in(), rules()
    doc["tracks"] = [{"layer": 3, "net": "Z", "x1_mm": 2.0, "y1_mm": 12.0, "x2_mm": 5.0, "y2_mm": 12.0, "width_mm": 0.2}]
    mid = [s for s in route.fixed_shapes(doc, r) if s["tag"] == "track"]
    assert mid and mid[0]["layers"] == (route.MID2,)
    route.Router(doc, BOX, r)          # the greedy router has top and bottom only: the shape is skipped, not an error
    for layers in (2, 3):
        ng = negotiate.Negotiator(doc, BOX, r, 0.1, layers, {round(r["width"], 4)}, route.Clock(60))
        i = ng.cell_of(3.0, 12.0)
        if layers == 3:
            assert ng.blocked(round(r["width"], 4), negotiate.MID, ng.nid["A"])[i] == 1
            assert ng.blocked(round(r["width"], 4), 0, ng.nid["A"])[i] == 0
        else:
            assert len(ng.fix["via"]) == 1 and ng.fix["via"][0][0][i] == 1      # no layer for it, but no via of another net lands on it


# ---- 3: the board's copper as a kept plan
def test_plan_from_board_round_trips_the_copper_and_refuses_hand_copper():
    doc, r = boxed_in(), rules()
    plan = kept_plan(doc, r)
    board = _board(doc, plan)
    got, why = route.plan_from_board(board, ["B"], {})
    assert why == "" and len(got["items"]) == len(plan["items"]) and {i["net"] for i in got["items"]} == {"A"}
    assert got["routed"] == ["A"] and got["failed"] == [("B", route.BOARD_OPEN)]
    assert sum(1 for i in got["items"] if i["kind"] == "track") == got["stats"]["tracks"]
    for bad in ({"arcs": [{"layer": 1, "net": "A"}]}, {"fills": [{"layer": 32}]}, {"regions": [{"layer": 1, "polygon": False, "kind": 0}]},
                {"regions": [{"layer": 32, "polygon": True, "kind": 0, "polygon_net": "GND"}]}):      # a pour that is not the one this tool draws
        res, why = route.plan_from_board(dict(board, **bad), ["B"], {})
        assert res is None and "hand copper" in why, bad
    ours = {"layer": 32, "polygon": True, "kind": 0, "polygon_net": "GND"}
    assert route.plan_from_board(dict(board, regions=[ours, CUT]), ["B"], {}, "GND")[0] is not None
    assert route.plan_from_board(dict(board, tracks=[]), ["B"], {})[0] is None            # no routed copper: nothing to keep


# ---- 5: rip-up closes a net that the add-only route cannot
def test_rip_up_closes_the_walled_in_net_where_the_add_only_route_fails():
    doc, r = boxed_in(), rules()
    plan = kept_plan(doc, r)
    alone = negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, fixed=plan["items"])
    assert [n for n, _ in alone["failed"]] == ["B"]
    got, _ = route.plan_from_board(_board(doc, plan), ["B"], {})
    res = route.plan_rest(doc, BOX, r, got, seconds=60, only={"B"})
    assert res["failed"] == [] and sorted(res["routed"]) == ["A", "B"]
    assert route.violations(doc, res["items"], r, BOX) == []


# ---- 6: the targeted first ring
def test_the_first_retry_rips_up_only_the_nets_that_wall_the_open_net_and_stops_when_it_closes():
    doc, r = boxed_in(), rules()
    plan = kept_plan(doc, r)
    extra = _far_net(doc)
    got, _ = route.plan_from_board(_board(doc, dict(plan, items=plan["items"] + extra)), ["B"], {})
    assert {i["net"] for i in got["items"]} == {"A", "C"}
    events = []
    res = route.plan_rest(doc, BOX, r, got, seconds=60, only={"B"}, progress=events.append)
    assert res["failed"] == [] and "C" in res["routed"]
    assert [t["ripped"] for t in res["stats"]["rest"]] == [1]            # A only (C is 6 mm away): one retry, no wider ring
    texts = [e["event"]["text"] for e in events if "event" in e]
    assert texts[0] == "B: retry 1 with rip-up of 1 neighbour" and not any("retry 2" in t for t in texts)
    assert [i for i in res["items"] if i["net"] == "C"] == extra          # C stayed exactly as drawn


def test_a_net_named_by_the_failure_is_in_the_first_ring_and_the_planes_are_not(monkeypatch):
    doc, r = boxed_in(), rules()
    plan = kept_plan(doc, r)
    extra = _far_net(doc)
    got, _ = route.plan_from_board(_board(doc, dict(plan, items=plan["items"] + extra)), ["B"], {})
    got["blockers"] = {"B": ["C"]}
    real, seen = negotiate.plan, []
    monkeypatch.setattr(negotiate, "plan", lambda *a, **k: seen.append(k["only"]) or real(*a, **k))
    route.plan_rest(doc, BOX, r, got, seconds=60, only={"B"})
    assert seen[0] == {"A", "B", "C"}                    # C is 6 mm from B's pads: the failure named it
    seen.clear()
    route.plan_rest(doc, BOX, r, dict(got), seconds=60, only={"B"}, planes={"C": "mid1"}, layers=4)
    assert seen[0] == {"A", "B"}                         # a plane net is not ripped up in the first ring
    assert negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, fixed=plan["items"])["blockers"] == {}


# ---- the plane cut-off check
def test_a_retry_that_cuts_a_plane_pad_off_is_reported_as_a_net_newly_open(monkeypatch):
    doc, r = boxed_in(), rules()
    doc["pads"] += [pad("G1", "1", 2.0, 10.0, "G"), pad("G2", "1", 4.0, 10.0, "G")]
    doc["nets"] = doc["nets"] + ["G"]
    drop = [i for x in (2.0, 4.0) for i in ({"kind": "via", "x": x, "y": 11.0, "dia": 0.6, "hole": 0.3, "net": "G"},
                                              {"kind": "track", "layer": 1, "x1": x, "y1": 10.0, "x2": x, "y2": 11.0, "width": 0.2, "net": "G"})]
    ok = negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, planes={"G": "mid1"}, layers=4, fixed=drop)
    assert "G" not in dict(ok["failed"])
    monkeypatch.setattr(negotiate.Negotiator, "solid_cut", lambda self, net, holes: (["G1-1"], []))
    res = negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, planes={"G": "mid1"}, layers=4, fixed=drop)
    assert "cut off from the G plane" in dict(res["failed"])["G"]


# ---- 4: the rest run on a drawn board is drawn like a full route
def _bridge(monkeypatch, tmp_path, doc, plan_rest=None):
    sent = []
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"x")
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: sent.extend(cmds) or [])
    monkeypatch.setattr(bridge, "_pcbcheck_info", lambda log: {"parts": 1, "rect": True, "box_mil": [0, 0, 787.4, 551.2]})
    monkeypatch.setattr("altium.pcbdoc.read_pcbdoc", lambda *a, **k: doc)
    monkeypatch.setattr(bridge, "stack_mismatch", lambda *a: "")
    monkeypatch.setattr(bridge, "run_drc", lambda *a, **k: {"violations": []})
    monkeypatch.setattr(bridge, "_backup", lambda *a: "bk")
    monkeypatch.setattr(bridge, "_shape_differs", lambda *a: None)
    monkeypatch.setattr(route, "capability_check", lambda *a, **k: [])
    monkeypatch.setattr(route, "rules_from_doc", lambda d: rules())
    monkeypatch.setattr(route, "pour_net_for", lambda d, r=None: "GND")
    monkeypatch.setattr(route, "violations", lambda *a: [])
    if plan_rest:
        monkeypatch.setattr(route, "plan_rest", plan_rest)
    try:
        res = bridge.route_on(tmp_path, pcb, keep_partial=True, rest_nets=["B"])
    except (bridge.BridgeError, KeyError, OSError):      # what the stubs leave out after the drawing is not what is tested
        res = None
    return sent, res


def _drawn_doc():
    doc, r = boxed_in(), rules()
    doc["pads"] += [pad("G1", "1", 2.0, 2.0, "GND"), pad("G2", "1", 4.0, 2.0, "GND"), pad("G3", "1", 6.0, 2.0, "GND")]
    doc["nets"] = doc["nets"] + ["GND"]
    return dict(_board(doc, kept_plan(doc, r)), regions=[{"layer": 32, "polygon": True, "kind": 0, "polygon_net": "GND", "points_mm": []}])


def test_a_rest_run_that_closes_a_net_redraws_everything_with_routebegin_1_and_the_pour(monkeypatch, tmp_path):
    def better(doc, box, rl, kept, **kw):
        new = {"kind": "track", "layer": 1, "x1": 6.0, "y1": 3.8, "x2": 14.0, "y2": 3.8, "width": 0.2, "net": "B"}
        return dict(kept, items=kept["items"] + [new], failed=[], routed=["A", "B"], stats=dict(kept["stats"], tracks=len(kept["items"]) + 1))
    sent, _ = _bridge(monkeypatch, tmp_path, _drawn_doc(), better)
    names = [c[0] for c in sent]
    i = names.index("ROUTEBEGIN")
    assert sent[i][2] == "1" and names.count("TRACK") == len(_drawn_doc()["tracks"]) + 1
    assert "POLY" in names and names.index("POLY") > max(k for k, n in enumerate(names) if n == "TRACK")


def test_a_rest_run_that_closes_nothing_or_loses_a_routed_net_draws_nothing(monkeypatch, tmp_path):
    sent, _ = _bridge(monkeypatch, tmp_path, _drawn_doc(), lambda doc, box, rl, kept, **kw: kept)
    assert "ROUTEBEGIN" not in [c[0] for c in sent]
    real = negotiate.plan

    def worse(*a, **kw):
        res = real(*a, **kw)
        return dict(res, routed=[n for n in res["routed"] if n != "A"], failed=[("A", "dropped")])
    monkeypatch.setattr(negotiate, "plan", worse)
    sent, res = _bridge(monkeypatch, tmp_path, _drawn_doc())
    assert "ROUTEBEGIN" not in [c[0] for c in sent] and res and [n for n, _ in res["failed"]] == ["B"]


def test_a_board_with_hand_copper_takes_the_add_only_path(monkeypatch, tmp_path):
    doc = dict(_drawn_doc(), arcs=[{"layer": 1, "net": "A", "in_component": False}])
    called = []
    monkeypatch.setattr(route, "plan_routes", lambda d, box, rl, **kw: called.append(kw) or {"routed": [], "failed": [("B", "x")], "items": [], "stats": {"tracks": 0, "vias": 0}, "widths": {}})
    monkeypatch.setattr(route, "plan_rest", lambda *a, **k: called.append("rest"))
    sent, _ = _bridge(monkeypatch, tmp_path, doc)
    assert called and called[0] != "rest" and called[0]["only"] == {"B"} and "ROUTEBEGIN" not in [c[0] for c in sent]


# ---- the pour cut-off check of a retry (the pour net is not planned again)
def test_a_retry_that_cuts_a_pour_pad_off_is_reported_as_the_pour_net_newly_open(monkeypatch):
    doc, r = boxed_in(), rules()
    doc["pads"] += [pad("G1", "1", 2.0, 10.0, "G"), pad("G2", "1", 4.0, 10.0, "G")]
    doc["nets"] = doc["nets"] + ["G"]
    drop = [i for x in (2.0, 4.0) for i in ({"kind": "via", "x": x, "y": 11.0, "dia": 0.6, "hole": 0.3, "net": "G"},
                                              {"kind": "track", "layer": 1, "x1": x, "y1": 10.0, "x2": x, "y2": 11.0, "width": 0.2, "net": "G"})]
    monkeypatch.setattr(negotiate.Negotiator, "pour_cut", lambda self, net, layer: ([], ["G1-1", "G2-1"]))
    ok = negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, pour_net="G", pour_kept=True, fixed=drop)
    assert "G" not in dict(ok["failed"])
    monkeypatch.setattr(negotiate.Negotiator, "pour_cut", lambda self, net, layer: (["G1-1"], []))
    res = negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, pour_net="G", pour_kept=True, fixed=drop)
    assert "cut off from the G pour" in dict(res["failed"])["G"]
    res = negotiate.plan(doc, BOX, r, seconds=60, only={"B"}, pour_net="G", fixed=drop)           # not a pour that joins pads: no such check
    assert "G" not in dict(res["failed"])
