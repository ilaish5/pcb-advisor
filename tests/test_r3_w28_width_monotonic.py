"""R3 / W28: entering a current never narrows a net (27/11: +3V3 planned 0.254 mm, drawn 0.127 mm after 0.3 A was entered)."""
import random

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
