"""The rest run adds copper to a board whose pour stays as it is. The pour is not fixed copper: every route write ends with REPOUR (or a
new POLY) before PCBSAVE, so Altium pours it again around the new tracks with its own clearance. It is no obstacle, it joins no net,
nothing is deleted. Kept tracks, vias and pads stay fixed obstacles. Offline: no Altium."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_altium_route_negotiate import pad, rules  # noqa: E402

from altium import bridge, route  # noqa: E402

BOX = (0.0, 0.0, 14.0, 14.0)
POUR = {"layer": 32, "polygon": True, "kind": 0, "net": None, "polygon_net": "GND", "in_component": False,
        "points_mm": [(0.3, 0.3), (13.7, 0.3), (13.7, 13.7), (0.3, 13.7)], "holes": [[(4, 4), (6, 4), (6, 6), (4, 6)]]}


def _board(**kw):
    """Net A has a pad each side of a wall of no-net copper on the top layer that runs from edge to edge: its only way is through the
    bottom layer, which the GND pour covers whole. GND has two pads of its own, joined by the pour."""
    pads = [pad("U1", "11", 3.0, 7.0, "A"), pad("R1", "1", 11.0, 7.0, "A"), pad("W", "1", 7.0, 7.0, None, 0.6, 14.0),
            pad("U1", "4", 3.0, 2.0, "GND", hole=0.4), pad("R2", "2", 11.0, 2.0, "GND", hole=0.4)]
    return dict({"pads": pads, "regions": [POUR], "nets": ["A", "GND"]}, **kw)


def test_a_kept_pour_is_no_fixed_copper():
    assert not [s for s in route.fixed_shapes(_board(), rules()) if s["tag"] == "pour"]
    assert not [s for s in route.fixed_shapes(_board(), rules(pour_fixed=True)) if s["tag"] == "pour"]      # an old flag changes nothing


def test_route_the_rest_goes_through_the_pour_and_ends_with_repour_then_save():
    doc, r = _board(), rules()
    plan = route.plan_routes(doc, BOX, r, only={"A"}, seconds=30)
    assert plan["routed"] == ["A"] and not plan["failed"], plan["failed"]
    assert any(i["kind"] == "via" for i in plan["items"])             # it crossed the wall on the bottom layer, where the pour is
    assert not route.violations(doc, plan["items"], r, BOX)
    assert not any("fixed copper" in w for _, w in plan["failed"])
    cmds = route.route_commands("b.PcbDoc", plan["items"], box=BOX)  # no new pour: the kept one is poured again, then saved
    assert [c[0] for c in cmds[-2:]] == ["REPOUR", "PCBSAVE"]
    assert not {"POLY", "POLYDEL", "DELETE"} & {c[0] for c in cmds}


def test_a_kept_track_still_blocks():
    wall = {"layer": 32, "net": "Z", "x1_mm": 7.0, "y1_mm": 0.0, "x2_mm": 7.0, "y2_mm": 14.0, "width_mm": 0.6}
    doc = _board(tracks=[wall], nets=["A", "GND", "Z"])
    assert any(s["tag"] == "track" for s in route.fixed_shapes(doc, rules()))
    plan = route.plan_routes(doc, BOX, rules(), only={"A"}, seconds=10)
    assert "A" in [n for n, _ in plan["failed"]] and "A" not in plan["routed"]


def test_a_full_route_is_unchanged_by_the_pour():
    r = rules()
    with_pour = route.plan_routes(_board(), BOX, r, only={"A"}, seconds=30)
    without = route.plan_routes(_board(regions=[]), BOX, r, only={"A"}, seconds=30)
    assert with_pour["items"] == without["items"] and with_pour["routed"] == without["routed"]


def test_a_rest_run_sends_no_delete_plans_the_rest_nets_only_and_ends_with_repour(monkeypatch, tmp_path):
    sent, planned = [], {}
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"x")
    doc = _board()
    real = route.plan_routes

    def plan(d, box, rules_, **kw):
        planned.update(kw, rules=rules_, shapes=route.fixed_shapes(d, rules_))
        return real(d, BOX, rules(), **dict(kw, seconds=30, max_seconds=None, progress=None))
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: sent.extend(cmds) or [])
    monkeypatch.setattr(bridge, "_pcbcheck_info", lambda log: {"parts": 1, "rect": True, "box_mil": [0, 0, 551.18, 551.18]})
    monkeypatch.setattr("altium.pcbdoc.read_pcbdoc", lambda *a, **k: doc)
    monkeypatch.setattr(bridge, "stack_mismatch", lambda *a: "")
    monkeypatch.setattr(bridge, "run_drc", lambda *a, **k: {"violations": []})
    monkeypatch.setattr(bridge, "_backup", lambda *a: "bk")
    monkeypatch.setattr(route, "capability_check", lambda *a, **k: [])
    monkeypatch.setattr(route, "plan_routes", plan)
    monkeypatch.setattr(route, "pour_net_for", lambda d, r=None: "GND")
    try:
        bridge.route_on(tmp_path, pcb, keep_partial=True, rest_nets=["A"])
    except (bridge.BridgeError, KeyError, OSError):      # whatever the stubs leave out after the drawing is not what is tested
        pass
    names = [c[0] for c in sent]
    assert planned["only"] == {"A"} and planned["pour_net"] is None
    assert not any(s["tag"] == "pour" for s in planned["shapes"])
    assert not {"POLYDEL", "POLY", "DELETE"} & set(names)
    assert "TRACK" in names and names.index("REPOUR") == names.index("PCBSAVE") - 1
