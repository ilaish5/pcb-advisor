"""Route the rest beside kept copper: an open net whose only exit another net's routed copper blocks. The rest run may take up copper this
program drew (never the student's hand routing, never copper it does not know), route those nets again with the open one, and delete
exactly that copper in the write. A net still open names its blocker: net, via or track, position, whose it is. Offline: no Altium."""
import json
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_altium_route_negotiate import pad, rules  # noqa: E402

from altium import bridge, route  # noqa: E402

BOX = (0.0, 0.0, 14.0, 10.0)
W = 0.2032
POUR = {"layer": 32, "polygon": True, "kind": 0, "net": None, "polygon_net": "GND", "in_component": False,
        "points_mm": [(0.3, 0.3), (13.7, 0.3), (13.7, 9.7), (0.3, 9.7)]}


def _board(via=True, far=True):
    """U1 is a 0.5 mm pitch part (pads 0.28 x 0.9 mm) with a body pad above its pins: pin U1-11 (net A) can only leave straight down,
    to R1-1. Net P (J1-1 to J2-1) was routed by this program through a via right on that exit. Net Q has routed copper far away. A kept
    GND pour covers the bottom layer: the board is not redrawn (plan_from_board refuses it), so the rest run adds to the copper as it is."""
    pads = [pad("U1", str(9 + i), 6.0 + 0.5 * i, 5.0, {2: "A"}.get(i, f"S{i}"), 0.28, 0.9) for i in range(5)]
    pads += [pad("U1", "EP", 7.0, 6.6, "EP", 3.0, 1.6), pad("R1", "1", 7.0, 2.0, "A"),
             pad("J1", "1", 2.0, 4.0, "P", hole=0.4), pad("J2", "1", 12.0, 4.0, "P", hole=0.4),
             pad("J3", "1", 1.0, 8.5, "Q", hole=0.4), pad("J4", "1", 4.0, 8.5, "Q", hole=0.4)]
    tracks, vias = [], []
    if via:
        tracks += [{"layer": 1, "net": "P", "x1_mm": 2.0, "y1_mm": 4.0, "x2_mm": 7.0, "y2_mm": 4.0, "width_mm": W},
                   {"layer": 32, "net": "P", "x1_mm": 7.0, "y1_mm": 4.0, "x2_mm": 12.0, "y2_mm": 4.0, "width_mm": W}]
        vias.append({"net": "P", "x_mm": 7.0, "y_mm": 4.0, "dia_mm": 0.6, "hole_mm": 0.3})
    if far:
        tracks.append({"layer": 1, "net": "Q", "x1_mm": 1.0, "y1_mm": 8.5, "x2_mm": 4.0, "y2_mm": 8.5, "width_mm": W})
    return {"pads": pads, "tracks": tracks, "vias": vias, "arcs": [], "fills": [], "regions": [POUR],
            "nets": sorted({p["net"] for p in pads} | {"GND"})}


def _movable(doc, nets=("P", "Q")):
    return {n: [o for o in doc["tracks"] + doc["vias"] if o["net"] == n] for n in nets}


def _saved(doc, plan, sent):
    """The board as the write leaves it: the copper the commands deleted is gone, the planned copper is added."""
    dels = {("t", c[3], c[4], c[5], c[6]) for c in sent if c[0] == "TRACKDEL"} | {("v", c[2], c[3]) for c in sent if c[0] == "VIADEL"}
    tracks = [t for t in doc["tracks"] if ("t", f"{t['x1_mm']:.4f}", f"{t['y1_mm']:.4f}", f"{t['x2_mm']:.4f}", f"{t['y2_mm']:.4f}") not in dels]
    vias = [v for v in doc["vias"] if ("v", f"{v['x_mm']:.4f}", f"{v['y_mm']:.4f}") not in dels]
    tracks += [{"net": i["net"], "layer": i["layer"], "x1_mm": i["x1"], "y1_mm": i["y1"], "x2_mm": i["x2"], "y2_mm": i["y2"], "width_mm": i["width"]}
               for i in plan["items"] if i["kind"] == "track"]
    vias += [{"net": i["net"], "x_mm": i["x"], "y_mm": i["y"], "dia_mm": i["dia"], "hole_mm": i["hole"]} for i in plan["items"] if i["kind"] == "via"]
    return dict(doc, tracks=tracks, vias=vias)


def _rest_run(monkeypatch, tmp_path, doc, hand=None, record=None):
    """route_on as "Route the rest" on net A, Altium stubbed: (result, the commands sent)."""
    sent, planned, state = [], [], {"saved": None}
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"x")
    bridge.record_routed_copper(pcb, record if record is not None else doc)
    real_plan, real_ripup = route.plan_routes, route.rest_ripup

    def plan(d, box, rules_, **kw):
        return real_plan(d, BOX, rules(), **dict(kw, seconds=20, max_seconds=None, progress=None))

    def ripup(d, box, rules_, p, movable, **kw):
        planned.append(sorted(movable))
        out = real_ripup(d, BOX, rules(), p, movable, **dict(kw, seconds=40, progress=None))
        state["plan"] = out
        return out

    def run(cmds, **k):
        sent.extend(cmds)
        if any(c[0] == "PCBSAVE" for c in cmds):
            state["saved"] = _saved(doc, state.get("plan") or {"items": [i for i in _items(cmds)]}, sent)
        return []
    monkeypatch.setattr(bridge, "run_commands", run)
    monkeypatch.setattr(bridge, "_pcbcheck_info", lambda log: {"parts": 1, "rect": True, "box_mil": [0, 0, 551.18, 393.7]})
    monkeypatch.setattr("altium.pcbdoc.read_pcbdoc", lambda *a, **k: state["saved"] or doc)
    monkeypatch.setattr(bridge, "stack_mismatch", lambda *a: "")
    monkeypatch.setattr(bridge, "run_drc", lambda *a, **k: {"violations": [], "complete": True, "rules": {}, "total": 0})
    monkeypatch.setattr(bridge, "_backup", lambda *a: "bk")
    monkeypatch.setattr(bridge, "_restore", lambda *a: True)
    monkeypatch.setattr(route, "capability_check", lambda *a, **k: [])
    monkeypatch.setattr(route, "plan_routes", plan)
    monkeypatch.setattr(route, "rest_ripup", ripup)
    monkeypatch.setattr(route, "pour_net_for", lambda d, r=None: None)
    res = bridge.route_on(tmp_path, pcb, keep_partial=True, rest_nets=["A"], hand=hand)
    return res, sent, planned


def _items(cmds):
    out = []
    for c in cmds:
        if c[0] == "TRACK":
            out.append({"kind": "track", "layer": {"top": 1, "bottom": 32}[c[2]], "x1": float(c[3]), "y1": float(c[4]), "x2": float(c[5]),
                        "y2": float(c[6]), "width": float(c[7]), "net": c[8]})
        elif c[0] == "VIA":
            out.append({"kind": "via", "x": float(c[2]), "y": float(c[3]), "dia": float(c[4]), "hole": float(c[5]), "net": c[6]})
    return out


def test_the_via_blocks_the_fine_pitch_exit_with_all_copper_fixed():
    assert route.plan_from_board(_board(), ["A"])[0] is None          # the kept pour: the rest run keeps every piece of copper
    plan = route.plan_routes(_board(), BOX, rules(), only={"A"}, seconds=10)
    assert "A" in dict(plan["failed"])
    assert route.plan_routes(_board(via=False), BOX, rules(), only={"A"}, seconds=10)["routed"] == ["A"]


def test_rest_ripup_takes_up_the_nearest_net_only_and_routes_both_again():
    doc = _board()
    plan = route.plan_routes(doc, BOX, rules(), only={"A"}, seconds=10)
    out = route.rest_ripup(doc, BOX, rules(), plan, _movable(doc), only={"A"}, seconds=40)
    assert not out["failed"] and {"A", "P"} <= set(out["routed"])
    assert out["ripped_up"]["nets"] == ["P"]                          # Q is farther from the exit: it stays
    assert {id(o) for o in out["ripped_up"]["copper"]} == {id(o) for o in _movable(doc)["P"]}
    rest = dict(doc, tracks=[t for t in doc["tracks"] if t["net"] != "P"], vias=[])
    assert not route.violations(rest, out["items"], rules(), BOX)


def test_the_rest_run_routes_it_moves_p_and_says_so(monkeypatch, tmp_path):
    res, sent, planned = _rest_run(monkeypatch, tmp_path, _board())
    assert planned == [["P", "Q"]]                                    # both are this program's own copper
    assert "A" in res["routed"] and "P" in res["routed"] and not res["failed"], res.get("problems")
    assert res["moved_nets"] == ["P"] and not res["restored"]
    assert "took up its own earlier routing of P and routed it again" in res["summary"]
    assert "hand routing was not moved" in res["summary"]


def test_the_write_deletes_exactly_the_copper_taken_up_then_draws_and_repours(monkeypatch, tmp_path):
    doc = _board()
    _, sent, _ = _rest_run(monkeypatch, tmp_path, doc)
    names = [c[0] for c in sent]
    begin = next(c for c in sent if c[0] == "ROUTEBEGIN")
    assert begin[2] == "2"                                            # add: nothing is removed wholesale
    dels = [c for c in sent if c[0] in ("TRACKDEL", "VIADEL")]
    assert sorted(dels) == sorted([("TRACKDEL", begin[1], "1", "2.0000", "4.0000", "7.0000", "4.0000", "1"),
                                   ("TRACKDEL", begin[1], "32", "7.0000", "4.0000", "12.0000", "4.0000", "1"),
                                   ("VIADEL", begin[1], "7.0000", "4.0000", "P")])      # P's copper, all of it; Q's track is not touched
    first_draw = min(i for i, n in enumerate(names) if n in ("TRACK", "VIA"))
    assert max(i for i, n in enumerate(names) if n in ("TRACKDEL", "VIADEL")) < first_draw
    assert names.index("ROUTEBEGIN") < min(i for i, n in enumerate(names) if n in ("TRACKDEL", "VIADEL"))
    assert names.index("REPOUR") == names.index("PCBSAVE") - 1
    assert {c[-1] for c in sent if c[0] in ("TRACK", "VIA")} == {"A", "P"}
    assert not {"POLY", "POLYDEL"} & set(names)


def test_hand_routing_is_not_moved_and_the_refusal_names_the_via(monkeypatch, tmp_path):
    doc = _board()
    was = dict(doc, vias=[dict(doc["vias"][0], x_mm=6.0)])            # the record had P's via elsewhere: the student moved it by hand
    res, sent, planned = _rest_run(monkeypatch, tmp_path, doc, record=was)
    assert planned == [["Q"]]                                         # only Q could move, and it is not in the way
    assert "A" in dict(res["failed"]) and not res["written"]
    why = dict(res["failed"])["A"]
    assert "a via of P at (7.00, 4.00) mm" in why and "your hand routing, not moved" in why
    assert "not by other tracks" not in why
    assert not [c for c in sent if c[0] in ("TRACKDEL", "VIADEL", "TRACK", "VIA")]


def test_hand_routing_named_by_the_caller_is_not_moved(monkeypatch, tmp_path):
    res, sent, planned = _rest_run(monkeypatch, tmp_path, _board(), hand=["P"])
    assert planned == [["Q"]] and "A" in dict(res["failed"])
    assert "a via of P at (7.00, 4.00) mm (your hand routing, not moved)" in dict(res["failed"])["A"]
    assert not [c for c in sent if c[0] in ("TRACKDEL", "VIADEL")]


def test_copper_without_a_record_is_kept_like_hand_routing(tmp_path):
    doc = _board()
    pcb = tmp_path / "b.PcbDoc"
    assert bridge.movable_copper(pcb, doc) == {}                      # no record of a route: nothing is known to be ours
    pcb.with_name(bridge.ROUTED_COPPER).write_text(json.dumps({"nets": {}}), encoding="utf-8")
    assert bridge.movable_copper(pcb, doc) == {}
    plan = route.plan_routes(doc, BOX, rules(), only={"A"}, seconds=10)
    why = route.blocker_words(doc, "A", dict(plan["failed"])["A"], {}, set())
    assert "a via of P at (7.00, 4.00) mm (not known to be this program's routing, so it is kept like hand routing)" in why


def test_nothing_blocks_the_rest_run_is_unchanged(monkeypatch, tmp_path):
    res, sent, planned = _rest_run(monkeypatch, tmp_path, _board(via=False))
    assert planned == [] and res["routed"] == ["A"] and not res["failed"]
    assert res["moved_nets"] == [] and "took up" not in res["summary"]
    assert not [c for c in sent if c[0] in ("TRACKDEL", "VIADEL")]
    assert {c[-1] for c in sent if c[0] in ("TRACK", "VIA")} == {"A"}


def test_route_commands_add_mode_and_deletes():
    doc = _board()
    cmds = route.route_commands("b.PcbDoc", [], add=True, remove=_movable(doc)["P"])
    assert cmds[0] == ("ROUTEBEGIN", "b.PcbDoc", "2")
    assert [c[0] for c in cmds] == ["ROUTEBEGIN", "TRACKDEL", "TRACKDEL", "VIADEL", "REPOUR", "PCBSAVE"]
    assert route.route_commands("b.PcbDoc", [])[0][2] == "0" and route.route_commands("b.PcbDoc", [], replace=True)[0][2] == "1"


def test_the_bridge_script_knows_the_commands():
    pas = (pathlib.Path(bridge.__file__).parent / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8", errors="replace")
    assert "(Cmd = 'VIADEL') then PcbViaDelete(" in pas
    assert "PcbTrackDelete(Field(Line, 1), Field(Line, 2), Field(Line, 3), Field(Line, 4), Field(Line, 5), Field(Line, 6), Field(Line, 7))" in pas
    assert "(Replace <> '1') and (Replace <> '2')" in pas
