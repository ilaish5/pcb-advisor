"""R3 / W31 round 2: the 10 mm check on REAL router output (tracks end at the pad edge), X-designated and BOM-role crystals, a drawn route with the crystal
finding kept open (not refused), the no-via reason."""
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
