"""R3 / W31: the router keeps foreign nets out of a crystal's courtyard, puts no via on a crystal net, and the route is refused with the numbers when a
crystal net is longer than 10 mm. Offline (no Altium): the engines on small synthetic boards; the exact check on hand-made items."""
import pytest

from altium import crystal, negotiate, route
from test_altium_route_negotiate import pad, rules


def board(xtal_x=12.0, xtal_y=10.0, mcu_x=6.0, foreign=((4.0, 10.0), (20.0, 10.0)), layer=1):
    """MCU U1 at the left (OSC_IN, OSC_OUT), crystal Y1 (2 pads) 2 mm to its right, and a foreign net SIG whose straight way crosses Y1."""
    pads = [pad("U1", "1", mcu_x, 9.4, "OSC_IN", layer=layer), pad("U1", "2", mcu_x, 10.6, "OSC_OUT", layer=layer),
            pad("Y1", "1", xtal_x, xtal_y - 0.6, "OSC_IN", 0.8, 0.8, layer=layer), pad("Y1", "2", xtal_x, xtal_y + 0.6, "OSC_OUT", 0.8, 0.8, layer=layer),
            pad("Y1", "3", xtal_x + 1.6, xtal_y - 0.6, "GND", 0.8, 0.8, layer=layer), pad("Y1", "4", xtal_x + 1.6, xtal_y + 0.6, "GND", 0.8, 0.8, layer=layer),
            pad("R1", "1", foreign[0][0], foreign[0][1], "SIG"), pad("R2", "1", foreign[1][0], foreign[1][1], "SIG")]
    return {"pads": pads}


BOX = [0.0, 0.0, 26.0, 20.0]


def foreign_in(doc, items):
    return [m for m in crystal.violations(doc, items, rules()) if "courtyard" in m]


def test_zones_find_the_crystal_its_nets_and_the_courtyard():
    z = crystal.zones(board())
    assert len(z) == 1 and z[0]["ref"] == "Y1" and z[0]["own"] == {"OSC_IN", "OSC_OUT"} and "GND" in z[0]["allow"]
    x0, y0, x1, y1 = z[0]["rect"]
    assert x0 < 11.6 and x1 > 13.6 and y0 < 9.4 and y1 > 10.6
    assert crystal.zones({"pads": [pad("R1", "1", 1, 1, "A"), pad("R1", "2", 2, 1, "A")]}) == []        # no Y ref, no crystal
    assert len(crystal.zones({"pads": [pad("X5", "1", 1, 1, "A"), pad("X5", "2", 2, 1, "A")]}, {"crystal_refs": ["X5"]})) == 1


@pytest.mark.parametrize("engine", ["router", "negotiate"])
@pytest.mark.parametrize("xtal_y,foreign", [(10.0, ((4.0, 10.0), (21.0, 10.0))), (9.0, ((3.0, 9.0), (22.0, 9.0))), (11.0, ((5.0, 11.0), (20.0, 11.0)))])
def test_no_foreign_copper_in_the_courtyard_and_no_via_on_crystal_nets(engine, xtal_y, foreign):
    doc, r = board(xtal_y=xtal_y, foreign=foreign), rules()
    if engine == "router":
        res = route.plan_routes(doc, BOX, r, seconds=60, layers=2)
    else:
        res = negotiate.plan(doc, BOX, r, seconds=60)
    assert res["failed"] == [], res["failed"]
    assert foreign_in(doc, res["items"]) == [], foreign_in(doc, res["items"])
    assert not [i for i in res["items"] if i["kind"] == "via" and i["net"] in ("OSC_IN", "OSC_OUT")]
    assert [m for m in crystal.violations(doc, res["items"], r)] == []


def test_the_control_without_the_rule_does_run_under_the_crystal():
    """The same board with crystal_rules off: SIG takes the straight way through Y1's courtyard (this is the 27/11 failure); with it on it does not."""
    doc = board(foreign=((4.0, 10.0), (21.0, 10.0)))
    off = route.plan_routes(doc, BOX, rules(crystal_rules=False), seconds=60, layers=2)
    assert any("courtyard" in m for m in crystal.violations(doc, off["items"], rules()))
    on = route.plan_routes(doc, BOX, rules(), seconds=60, layers=2)
    assert foreign_in(doc, on["items"]) == []


def _t(net, x1, y1, x2, y2, layer=1, w=0.2):
    return {"kind": "track", "net": net, "layer": layer, "x1": x1, "y1": y1, "x2": x2, "y2": y2, "width": w}


def test_the_exact_check_names_each_rule_with_its_numbers():
    doc = board(mcu_x=0.5)                                    # OSC_IN: U1 pad at x 0.5, crystal pad at x 12: 11.5 mm
    items = [_t("OSC_IN", 0.5, 9.4, 12.0, 9.4), _t("SIG", 10.0, 10.0, 16.0, 10.0),
             {"kind": "via", "net": "OSC_OUT", "x": 3.0, "y": 3.0, "dia": 0.6, "hole": 0.3}]
    msgs = crystal.violations(doc, items, rules())
    assert any("a track of SIG runs through the crystal courtyard" in m for m in msgs)
    assert any("1 via(s) on OSC_OUT" in m for m in msgs)
    assert any("OSC_IN track is 11.5 mm" in m and "10 mm limit" in m for m in msgs)
    assert not [m for m in crystal.violations(doc, [_t("OSC_IN", 0.5, 9.4, 12.0, 9.4)][:0], rules())]      # nothing routed: nothing judged


def test_a_short_clean_path_and_a_ground_pour_pass_and_an_unjoined_path_is_not_judged():
    doc = board(mcu_x=6.0)
    ok = [_t("OSC_IN", 6.0, 9.4, 12.0, 9.4), _t("GND", 9.0, 8.0, 15.0, 8.0), _t("GND", 12.0, 10.0, 16.0, 10.0)]
    assert crystal.violations(doc, ok, rules()) == []
    assert crystal.violations(doc, [_t("OSC_IN", 6.0, 9.4, 8.0, 9.4)], rules()) == []        # not joined to the crystal pad: not judged, not a pass claim


def test_a_via_of_a_foreign_net_in_the_courtyard_is_named():
    doc = board()
    msgs = crystal.violations(doc, [{"kind": "via", "net": "SIG", "x": 12.5, "y": 10.0, "dia": 0.6, "hole": 0.3}], rules())
    assert any("a via of SIG" in m for m in msgs)


def test_a_bottom_crystal_blocks_the_bottom_layer_only_for_a_top_track():
    doc = board(layer=32)
    z = crystal.zones(doc)[0]
    assert z["layer"] == 32
    top_track = [_t("SIG", 10.0, 10.0, 16.0, 10.0, layer=1)]
    assert crystal.violations(doc, top_track, rules()) == []                    # the exact check follows the crystal's outer layer (and Mid-Layer 2)
    bot_track = [_t("SIG", 10.0, 10.0, 16.0, 10.0, layer=32)]
    assert any("SIG" in m for m in crystal.violations(doc, bot_track, rules()))
