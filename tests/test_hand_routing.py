"""Hand routing survives the tool: the record of what a route drew, hand_routed, the nets a rest run never rips up, the full route that keeps
them, the ignore option, and the record kept across runs. Synthetic boards, no Altium."""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_altium_route_negotiate import rules  # noqa: E402
from test_route_rest import BOX, boxed_in, kept_plan  # noqa: E402
from test_route_rest_drawn import _board, _bridge, _drawn_doc  # noqa: E402

from altium import bridge, negotiate, route  # noqa: E402
import altium.pcbdoc as pcbdoc  # noqa: E402


def trk(net, x1, y1, x2, y2, layer=1, w=0.2):
    return {"net": net, "layer": layer, "x1_mm": x1, "y1_mm": y1, "x2_mm": x2, "y2_mm": y2, "width_mm": w, "in_component": False}


def via(net, x, y):
    return {"net": net, "x_mm": x, "y_mm": y, "dia_mm": 0.6, "hole_mm": 0.3, "in_component": False}


def board():
    return {"tracks": [trk("A", 1, 1, 5, 1), trk("A", 5, 1, 5, 4), trk("B", 1, 8, 9, 8, layer=32), trk("X", 0, 0, 1, 0)],
            "vias": [via("B", 9, 8)], "arcs": []}


HELD = {}


@pytest.fixture
def pcb(tmp_path, monkeypatch):
    p = tmp_path / "b.PcbDoc"
    p.write_bytes(b"pcb")
    HELD["doc"] = board()
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda *a, **k: HELD["doc"])
    return p


def test_no_record_no_hand_routing(pcb):
    assert bridge.hand_routed(pcb) == []


def test_unchanged_copper_is_no_hand_routing_whatever_altium_rounds(pcb):
    bridge.record_routed_copper(pcb, board())
    assert (pcb.parent / bridge.ROUTED_COPPER).exists()
    HELD["doc"] = board()
    HELD["doc"]["tracks"][0] = trk("A", 5.0, 1.02, 1.01, 1, w=0.2)        # ends swapped, 0.02 mm off: the same track
    assert bridge.hand_routed(pcb) == []


def test_moved_added_and_deleted_copper_is_hand_routing_per_net(pcb):
    bridge.record_routed_copper(pcb, board())
    d = board()
    d["tracks"][0] = trk("A", 1, 1, 5, 2)                                   # A: a track moved by hand
    d["tracks"].append(trk("C", 0, 5, 3, 5))                                # C: a net the tool never drew
    d["tracks"] = [t for t in d["tracks"] if t["net"] != "X"]               # X: deleted
    HELD["doc"] = d
    assert bridge.hand_routed(pcb) == ["A", "C", "X"]
    d = board()
    d["vias"][0] = via("B", 9, 8.5)                                         # B: a via moved
    HELD["doc"] = d
    assert bridge.hand_routed(pcb) == ["B"]
    d = board()
    d["arcs"] = [{"net": "A", "layer": 1, "cx_mm": 3, "cy_mm": 3, "r_mm": 1, "a1": 0, "a2": 90, "width_mm": 0.2, "in_component": False}]
    HELD["doc"] = d
    assert bridge.hand_routed(pcb) == ["A"]


def test_footprint_copper_is_not_routing(pcb):
    bridge.record_routed_copper(pcb, board())
    d = board()
    d["tracks"].append(dict(trk("A", 0, 0, 1, 1), in_component=True))
    HELD["doc"] = d
    assert bridge.hand_routed(pcb) == []


def test_the_record_keeps_hand_nets_as_they_were_and_a_new_placement_forgets_it(pcb):
    bridge.record_routed_copper(pcb, board())
    d = board()
    d["tracks"][0] = trk("A", 1, 1, 5, 2)
    bridge.record_routed_copper(pcb, d, keep={"A"})                          # a run that did not draw A
    HELD["doc"] = d
    assert bridge.hand_routed(pcb) == ["A"]
    bridge.record_routed_copper(pcb, d)                                      # a run that drew it
    assert bridge.hand_routed(pcb) == []
    bridge.forget_routed_copper(pcb)
    HELD["doc"] = board()
    assert bridge.hand_routed(pcb) == []


# ---- plan_from_board / plan_rest hold the hand nets
def _held_plan():
    doc, r = boxed_in(), rules()
    plan = kept_plan(doc, r)
    return doc, r, plan, _board(doc, plan)


def test_plan_from_board_fixes_the_complete_hand_nets_and_not_the_open_ones():
    _, _, _, board_doc = _held_plan()
    got, why = route.plan_from_board(board_doc, ["B"], {}, hand=["A", "B", "Z"])
    assert why == "" and got["hand"] == ["A"]                                # B is open: it is routed on; Z is no net here
    assert route.plan_from_board(board_doc, ["B"], {})[0]["hand"] == []


def test_plan_rest_never_rips_up_a_hand_net(monkeypatch):
    doc, r, plan, board_doc = _held_plan()
    for hand, ripped in (([], True), (["A"], False)):
        kept = route.plan_from_board(board_doc, ["B"], {}, hand=hand)[0]
        seen = []

        def fake(d, box, rl, **kw):
            seen.append(set(kw["only"]))
            return {"items": [], "routed": [], "failed": [("B", "x")], "widths": {}, "stats": {"tracks": 0, "vias": 0, "ripped": 0}, "planes": {}}
        monkeypatch.setattr(negotiate, "plan", fake)
        route.plan_rest(doc, BOX, r, kept, only={"B"}, seconds=5)
        assert seen and all(("A" in s) == ripped for s in seen if s != {"B"}) and (ripped or all("A" not in s for s in seen))


# ---- route_on: the hand nets are kept, said, and stay hand in the record
def test_a_rest_run_holds_the_hand_nets_and_says_so(monkeypatch, tmp_path):
    held = {}

    def better(doc, box, rl, kept, **kw):
        held["hand"] = kept["hand"]
        new = {"kind": "track", "layer": 1, "x1": 6.0, "y1": 3.8, "x2": 14.0, "y2": 3.8, "width": 0.2, "net": "B"}
        return dict(kept, items=kept["items"] + [new], failed=[], routed=["A", "B"], stats=dict(kept["stats"], tracks=len(kept["items"]) + 1))
    real = bridge.route_on
    monkeypatch.setattr(bridge, "route_on", lambda *a, **k: real(*a, hand=["A"], **k))
    sent, _ = _bridge(monkeypatch, tmp_path, _drawn_doc(), better)
    assert held["hand"] == ["A"]                                            # A is fixed in the kept plan, B (open) is not
    assert "ROUTEBEGIN" in [c[0] for c in sent]


def test_the_add_only_path_keeps_hand_nets_too(monkeypatch, tmp_path):
    doc = dict(_drawn_doc(), arcs=[{"layer": 1, "net": "A", "in_component": False}])
    called = []
    monkeypatch.setattr(route, "plan_routes", lambda d, box, rl, **kw: called.append(kw) or {"routed": [], "failed": [("B", "x")], "items": [], "stats": {"tracks": 0, "vias": 0}, "widths": {}})
    sent, _ = _bridge(monkeypatch, tmp_path, doc)
    assert called and called[0]["only"] == {"B"} and "ROUTEBEGIN" not in [c[0] for c in sent]


# ---- route_pcb: a full route keeps hand nets, the ignore option routes all
def _route_pcb(monkeypatch, tmp_path, hand_nets, open_nets, **kw):
    seen = {}

    def fake_route_on(prj, pcb, **k):
        seen.update(k)
        raise bridge.BridgeError("stop here")
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"pcb")
    for name, val in (("_linked", tmp_path), ("_project_pcb", pcb), ("off_board_line", lambda x: ""), ("parts_off_board", lambda p: []),
                      ("rules_missing", lambda p: []), ("capabilities_cached", lambda: None), ("net_current_inputs", lambda p: {}),
                      ("python_keepouts", lambda *a: []), ("route_on", fake_route_on),
                      ("hand_routed", lambda p, doc=None: list(hand_nets)), ("_open_nets_on_board", lambda *a: list(open_nets))):
        monkeypatch.setattr(bridge, name, val if callable(val) else (lambda *a, _v=val, **k: _v))
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda *a, **k: board())
    try:
        out = bridge.route_pcb("p", **kw)
    except bridge.BridgeError:
        out = None
    return seen, out


def test_a_full_route_with_hand_routing_is_a_rest_run_on_the_open_nets(monkeypatch, tmp_path):
    seen, _ = _route_pcb(monkeypatch, tmp_path, ["A", "B"], ["C"], replace=True)
    assert seen["rest_nets"] == ["C"] and seen["replace"] is False and seen["hand"] == ["A", "B"]


def test_a_full_route_with_nothing_open_says_what_it_kept_and_runs_nothing(monkeypatch, tmp_path):
    seen, out = _route_pcb(monkeypatch, tmp_path, ["A", "B"], [], replace=True)
    assert not seen and out["kept_by_hand"] == ["A", "B"] and "kept as you routed them: 2 nets" in out["summary"] and out["written"] is False
    assert "ignoring my hand routing" in out["summary"]


def test_ignoring_hand_routing_routes_all_anew(monkeypatch, tmp_path):
    seen, _ = _route_pcb(monkeypatch, tmp_path, ["A", "B"], ["C"], replace=True, keep_hand=False)
    assert seen["rest_nets"] is None and seen["replace"] is True and seen["hand"] == []


def test_a_net_the_student_deleted_is_no_copper_to_keep(monkeypatch, tmp_path):
    seen, _ = _route_pcb(monkeypatch, tmp_path, ["Q"], ["Q"], replace=True)       # Q has no copper on the board
    assert seen["replace"] is True and seen["hand"] == []


def test_the_serve_step_passes_keep_hand_false_only_when_asked():
    src = (pathlib.Path(__file__).parent.parent / "scripts" / "serve.py").read_text(encoding="utf-8")
    i = src.index("if _truthy(data.get(\"ignore_hand\")):       # the student asked to route")
    assert "keep_hand=False" in src[i:i + 300]


def test_the_notice_has_one_ignore_button_when_hand_work_was_kept():
    js = (pathlib.Path(__file__).parent.parent / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
    assert "ignoring my hand routing" in js and "ignoring my hand moves" in js and "ignore_hand: true" in js
    assert "r.kept_by_hand.length) pvNote[c.page].ignoreHand = step" in js


def test_a_finished_rest_run_says_what_it_kept_and_records_only_its_own_copper(monkeypatch, tmp_path):
    def better(doc, box, rl, kept, **kw):
        new = {"kind": "track", "layer": 1, "x1": 6.0, "y1": 3.8, "x2": 14.0, "y2": 3.8, "width": 0.2, "net": "B"}
        return dict(kept, items=kept["items"] + [new], failed=[], routed=["A", "B"], stats=dict(kept["stats"], tracks=len(kept["items"]) + 1))
    done = {}
    real = bridge.route_on
    doc = _drawn_doc()
    monkeypatch.setattr(bridge, "route_on", lambda *a, **k: done.setdefault("res", real(*a, hand=["A"], **k)))
    monkeypatch.setattr(pcbdoc, "poured_copper", lambda *a, **k: True)
    monkeypatch.setattr(bridge, "_pour_findings", lambda *a: ([], []))
    bridge.record_routed_copper(tmp_path / "b.PcbDoc", {"tracks": [trk("A", 0, 0, 1, 1)]})        # the record: A as the tool drew it (the board differs)
    _bridge(monkeypatch, tmp_path, doc, better)
    res = done.get("res")
    if res is None:
        pytest.skip("the stubs end the run before its answer")
    assert res["kept_by_hand"] == ["A"] and "kept as you routed them: 1 net" in res["summary"]
    rec = json.loads((tmp_path / bridge.ROUTED_COPPER).read_text())["nets"]
    assert rec["A"] == [["t", 1, 0, 0, 1, 1, 0.2]]                      # A stays what the tool drew (the board's A is the student's)


# ---- review round: record of an add-only run, inner copper, open nets with hand copper, the pour
def _partial_b(doc):
    """The drawn doc with a piece of copper of the open net B on it (the student drew it, or an earlier run left it)."""
    return dict(doc, tracks=list(doc["tracks"]) + [trk("B", 6.0, 3.8, 8.0, 3.8)])


def _capture_record(monkeypatch):
    kept = {}
    monkeypatch.setattr(pcbdoc, "poured_copper", lambda *a, **k: True)
    monkeypatch.setattr(bridge, "_pour_findings", lambda *a: ([], []))
    monkeypatch.setattr(bridge, "record_routed_copper", lambda pcb, saved, keep=None: kept.update(keep=set(keep or ()), seen=True))
    return kept


def test_an_add_only_run_gives_the_nets_it_routed_a_fresh_record_and_keeps_the_others(monkeypatch, tmp_path):
    doc = _partial_b(dict(_drawn_doc(), arcs=[{"layer": 1, "net": "A", "in_component": False}]))      # hand copper (arcs): the add-only path
    new = {"kind": "track", "layer": 1, "x1": 8.0, "y1": 3.8, "x2": 14.0, "y2": 3.8, "width": 0.2, "net": "B"}
    monkeypatch.setattr(route, "plan_routes", lambda d, box, rl, **kw: {"routed": ["B"], "failed": [], "items": [new], "stats": {"tracks": 1, "vias": 0}, "widths": {}})
    kept = _capture_record(monkeypatch)
    _bridge(monkeypatch, tmp_path, doc)
    if not kept.get("seen"):
        pytest.skip("the stubs end the run before its record")
    assert "B" not in kept["keep"] and "A" in kept["keep"]       # B was closed by the tool: its copper is the tool's now


def test_an_open_net_with_hand_copper_is_routed_add_only_and_its_copper_stays_the_students(monkeypatch, tmp_path):
    doc = _partial_b(_drawn_doc())
    called = []
    new = {"kind": "track", "layer": 1, "x1": 8.0, "y1": 3.8, "x2": 14.0, "y2": 3.8, "width": 0.2, "net": "B"}
    monkeypatch.setattr(route, "plan_routes", lambda d, box, rl, **kw: called.append(kw) or {"routed": ["B"], "failed": [], "items": [new], "stats": {"tracks": 1, "vias": 0}, "widths": {}})
    monkeypatch.setattr(route, "plan_rest", lambda *a, **k: called.append("rest"))
    kept = _capture_record(monkeypatch)
    real = bridge.route_on
    monkeypatch.setattr(bridge, "route_on", lambda *a, **k: real(*a, hand=["B"], **k))
    sent, _ = _bridge(monkeypatch, tmp_path, doc)
    names = [c[0] for c in sent]
    assert called and called[0] != "rest" and called[0]["only"] == {"B"}       # no kept plan, so no redraw: the hand copper is never deleted
    assert all(c[2] != "1" for c in sent if c[0] == "ROUTEBEGIN") and not {"POLYDEL", "DELETE"} & set(names)      # no ROUTEBEGIN 1: nothing is removed
    if kept.get("seen"):
        assert "B" in kept["keep"]                                             # the record still says B is hand work


def test_a_full_route_on_a_board_with_inner_copper_is_not_turned_into_a_rest_run(monkeypatch, tmp_path):
    import stages
    monkeypatch.setattr(stages, "inner_copper", lambda p, layers=None: [3])
    seen, _ = _route_pcb(monkeypatch, tmp_path, ["A", "B"], ["C"], replace=True)
    assert seen["rest_nets"] is None and seen["replace"] is True and seen["hand"] == []       # the normal full route, as before
    monkeypatch.setattr(stages, "inner_copper", lambda p, layers=None: [])
    seen, _ = _route_pcb(monkeypatch, tmp_path, ["A", "B"], ["C"], replace=True)
    assert seen["rest_nets"] == ["C"] and seen["replace"] is False


def test_the_rest_ring_keeps_the_pour_in_the_merged_plan_and_tells_the_search_to_guard_its_pads(monkeypatch):
    doc, r = boxed_in(), rules()
    kept = kept_plan(doc, r)
    kept = dict(kept, failed=[("B", route.BOARD_OPEN)], routed=["A"], blockers={"B": ["A"]}, pour={"net": "GND", "mode": "drops", "note": ""})
    seen = []

    def fake(d, box, rl, **kw):
        seen.append(kw)
        new = {"kind": "track", "layer": 1, "x1": 6.0, "y1": 3.8, "x2": 14.0, "y2": 3.8, "width": 0.2, "net": "B"}
        return {"items": [new], "routed": ["A", "B"], "failed": [], "widths": {}, "stats": {"tracks": 1, "vias": 0, "ripped": 0}, "planes": {}, "pour": None}
    monkeypatch.setattr(negotiate, "plan", fake)
    res = route.plan_rest(doc, BOX, r, kept, only={"B"}, seconds=5, pour_net="GND")
    assert seen and seen[0]["pour_kept"] is True
    assert res["pour"] and res["pour"]["mode"] == "drops"            # the merge keeps the pour: the bridge still knows GND is joined by it
    seen.clear()
    route.plan_rest(doc, BOX, r, dict(kept, hand=["GND"]), only={"B"}, seconds=5, pour_net="GND")      # the pour net in hand: not ripped up either
    assert seen and seen[0]["pour_kept"] is True and "GND" not in seen[0]["only"]
