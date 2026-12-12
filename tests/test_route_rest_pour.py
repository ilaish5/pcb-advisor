"""The rest run adds copper to a board whose pour stays as it is: the pour is an obstacle, no net is joined by it, nothing is deleted."""
from altium import bridge, route

POUR = {"layer": 32, "polygon": True, "kind": 0, "net": None, "polygon_net": "GND", "in_component": False,
        "points_mm": [(0, 0), (10, 0), (10, 10), (0, 10)], "holes": [[(4, 4), (6, 4), (6, 6), (4, 6)]]}


def _doc(**kw):
    return dict({"pads": [], "regions": [POUR], "nets": ["GND", "A", "B"]}, **kw)


def test_pour_copper_is_fixed_only_when_nothing_is_poured_again():
    r = {"clearance": 0.2}
    assert not [s for s in route.fixed_shapes(_doc(), r) if s["tag"] == "pour"]
    pour = [s for s in route.fixed_shapes(_doc(), dict(r, pour_fixed=True)) if s["tag"] == "pour"]
    assert pour and all(s["net"] == "GND" and s["layers"] == (route.BOT,) for s in pour)
    inside = lambda x, y: any(s["geo"][1][0] <= x <= s["geo"][1][2] and s["geo"][1][1] <= y <= s["geo"][1][3] for s in pour)
    assert inside(2, 2) and not inside(5, 5)         # the hole of the piece stays free


def test_a_rest_run_sends_no_delete_plans_the_rest_nets_only_and_sees_the_pour(monkeypatch, tmp_path):
    sent, planned = [], {}
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"x")
    doc = _doc(pads=[{"net": n, "x_mm": 1 + i, "y_mm": 1, "name": "1", "ref": "U1"} for i, n in enumerate(["GND", "A", "B"])])
    plan = {"routed": ["A"], "failed": [], "items": [], "stats": {"tracks": 0, "vias": 0}, "widths": {}}

    def fake_plan(d, box, rules, **kw):
        planned.update(kw, rules=rules, shapes=route.fixed_shapes(d, rules))
        return plan
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: sent.extend(cmds) or [])
    monkeypatch.setattr(bridge, "_pcbcheck_info", lambda log: {"parts": 1, "rect": True, "box_mil": [0, 0, 400, 400]})
    monkeypatch.setattr("altium.pcbdoc.read_pcbdoc", lambda *a, **k: doc)
    monkeypatch.setattr(bridge, "stack_mismatch", lambda *a: "")
    monkeypatch.setattr(bridge, "run_drc", lambda *a, **k: {"violations": []})
    monkeypatch.setattr(bridge, "_backup", lambda *a: "bk")
    monkeypatch.setattr(route, "capability_check", lambda *a, **k: [])
    monkeypatch.setattr(route, "width_infeasible", lambda *a: [("B", "too narrow")])         # B is stuck: it stays open
    monkeypatch.setattr(route, "plan_routes", fake_plan)
    monkeypatch.setattr(route, "violations", lambda *a: [])
    monkeypatch.setattr(route, "pour_net_for", lambda d, r=None: "GND")
    try:
        bridge.route_on(tmp_path, pcb, keep_partial=True, rest_nets=["A", "B"])
    except (bridge.BridgeError, KeyError, OSError):      # whatever the stubs leave out after the planning is not what is tested
        pass
    names = [c[0] for c in sent]
    assert planned["only"] == {"A"} and planned["pour_net"] is None
    assert any(s["tag"] == "pour" for s in planned["shapes"])
    assert not {"POLYDEL", "POLY", "DELETE"} & set(names)
