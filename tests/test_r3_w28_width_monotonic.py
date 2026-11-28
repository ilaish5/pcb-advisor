"""R3 / W28: entering a current never narrows a net (27/11: +3V3 planned 0.254 mm, drawn 0.127 mm after 0.3 A was entered)."""
import random

import pytest

from altium import netcurrent
from test_altium_route import rules


def _w(nets, currents=None, **kw):
    return netcurrent.net_widths(nets, rules(**kw), currents, None, 1.0, 10.0, is_rail=lambda n: n.startswith("+") or n == "VBUS")


def test_a_current_never_gives_less_than_the_no_current_width_and_is_monotonic():
    rng = random.Random(28)
    for _ in range(40):
        net = rng.choice(["+3V3", "+5V", "VBUS", "SIG", "+12V"])
        wd = rng.choice([0.2032, 0.254, 0.3, 0.4])
        base = _w([net], width=wd, width_min=0.127)[net]["width_mm"]
        prev = 0.0
        for amps in sorted(round(rng.uniform(0.05, 1.0), 2) for _ in range(5)):
            w = _w([net], {net: amps}, width=wd, width_min=0.127)[net]["width_mm"]
            assert w >= base - 1e-9, (net, amps, w, base)
            assert w >= prev - 1e-9, (net, amps, w, prev)
            prev = w


def test_the_27_11_case_small_currents_on_rails_keep_the_planned_width():
    w = _w(["+3V3", "+5V", "VBUS"], {"+3V3": 0.3, "+5V": 0.5, "VBUS": 0.5}, width=0.254, width_min=0.127)
    assert all(v["width_mm"] >= 0.3 - 1e-9 for v in w.values())            # was 0.127


def test_a_plain_signal_with_a_tiny_current_keeps_the_board_width():
    w = _w(["SIG"], {"SIG": 0.05}, width=0.2032, width_min=0.127)["SIG"]
    assert w["width_mm"] == 0.2032 and "kept" in w["note"]


def _fine_pitch_doc(net):
    from test_altium_route_negotiate import pad
    ps = []
    for k in range(9):
        ps.append(pad("U1", str(k + 1), 5, 6 + k * 0.5, net if k == 4 else "S%d" % k, 0.8, 0.25))
    ps.append(pad("C1", "1", 15, 8, net, 1.0, 1.0))
    for k in range(9):
        if k != 4:
            ps.append(pad("R%d" % k, "1", 2, 2 + k * 2, "S%d" % k, 0.8, 0.8))
    return {"pads": ps}


@pytest.mark.parametrize("net,amps", [("+3V3", 0.1), ("+5V", 0.4), ("VBUS", 0.2), ("+3V3", 0.6), ("+1V8", 0.15)])
@pytest.mark.parametrize("engine", ["router", "negotiate"])
def test_both_engines_draw_a_current_net_no_narrower_than_its_planned_width(engine, net, amps):
    """The router's neck-down stub used to draw a net with a current narrower than its width (the two engines disagreed)."""
    from altium import negotiate, route
    from test_altium_route_negotiate import rules as nrules
    d = _fine_pitch_doc(net)
    r = nrules()
    r["net_current"] = {net: amps}
    res = route.plan_routes(d, [0, 0, 20, 20], r, seconds=30, layers=2) if engine == "router" else negotiate.plan(d, [0, 0, 20, 20], r, seconds=30)
    planned = res["widths"][net]["width_mm"]
    ws = [i["width"] for i in res["items"] if i["kind"] == "track" and i["net"] == net]
    assert all(w >= planned - 1e-9 for w in ws), (ws, planned)
