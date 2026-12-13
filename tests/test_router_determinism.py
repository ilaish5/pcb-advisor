"""The same board gives the same plan: the stop depends on counted work, never on seconds; nets walled in are laid first."""
import json
import os
import subprocess
import sys
from pathlib import Path


from altium import negotiate, route
from test_altium_route import dense_board, pad, rules


class Virtual:
    """Stands for `time` inside route.py: every look at the clock is `step` seconds later (a fast or a slow machine)."""

    def __init__(self, step):
        self.t, self.step = 1000.0, step

    def time(self):
        self.t += self.step
        return self.t


def small_board():
    """The two SOIC-8 of the dense board and five of its passives: a few seconds to route, still more than one net competing for room."""
    doc = dense_board()
    return {"pads": [p for p in doc["pads"] if p["ref"] in ("U1", "U2", "R0", "R1", "R2", "R3", "R4")]}


def _plan(step, monkeypatch, per_s):
    monkeypatch.setattr(route, "time", Virtual(step))
    monkeypatch.setattr(route, "WORK_PER_S", per_s)
    monkeypatch.setattr(route, "WALL_SAFETY", 10 ** 6)           # the wall clock is the safety cap: out of the way
    doc, box = small_board(), [0, 0, 40, 30]
    r = rules(clearance=0.254, width=0.254, width_min=0.254, via_dia=1.27, via_hole=0.71)
    return route.plan_routes(doc, box, r, seconds=10, max_seconds=20)


def test_a_fast_and_a_slow_clock_give_the_same_plan_when_the_work_ceiling_ends_it(monkeypatch):
    whole = _plan(0.0001, monkeypatch, 10 ** 9)
    assert not whole["failed"] and whole["stats"]["stopped"] == ""
    per_s = whole["stats"]["expansions"] / 3 / 20                  # the longest time is a third of the work the whole route needs
    a, b = _plan(0.0001, monkeypatch, per_s), _plan(0.05, monkeypatch, per_s)
    assert a["stats"]["stopped"] == b["stats"]["stopped"] == "ceiling" and a["failed"]
    assert a["items"] == b["items"] and a["routed"] == b["routed"] and a["failed"] == b["failed"]
    assert a["stats"]["expansions"] == b["stats"]["expansions"]


def test_a_new_process_with_another_hash_seed_gives_the_same_plan():
    code = ("import sys, json; sys.path[:0] = [r'%s', r'%s']\n"
            "from altium import route\nfrom test_router_determinism import small_board\nfrom test_altium_route import rules\n"
            "r = rules(clearance=0.254, width=0.254, width_min=0.254, via_dia=1.27, via_hole=0.71)\n"
            "res = route.plan_routes(small_board(), [0, 0, 40, 30], r, seconds=120, max_seconds=1200)\n"
            "print(json.dumps([res['items'], res['failed']]))\n") % (Path(__file__).parent, Path(__file__).parents[1] / "scripts")
    outs = [subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=dict(os.environ, PYTHONHASHSEED=seed),
                           check=True).stdout for seed in ("1", "2")]
    assert json.loads(outs[0])[0] and outs[0] == outs[1]


def _walled_board():
    """Net A's pin sits at the bottom of a slot too narrow for a via, walled on three sides; net B is shorter and its straight line crosses the
    slot's mouth. Laid first, A leaves the slot; laid after B it is sealed in."""
    pads = [pad("W", "1", 9.38, 10.0, "WL", 0.4, 3.0), pad("W", "2", 10.62, 10.0, "WR", 0.4, 3.0), pad("W", "3", 10.0, 9.0, "WB", 0.8, 0.4),
            pad("A", "1", 10.0, 10.0, "A", 0.4, 0.4), pad("A", "2", 10.0, 30.0, "A", 0.8, 0.8),
            pad("B", "1", 4.0, 11.8, "B", 0.8, 0.8), pad("B", "2", 16.0, 11.8, "B", 0.8, 0.8)]
    return {"pads": pads}, [0, 0, 20, 34]


def test_a_pin_walled_in_on_three_sides_is_laid_first_and_routes(monkeypatch):
    doc, box = _walled_board()
    res = route._plan_routes_once(doc, box, rules(), 0.1, seconds=60, rounds=0)          # no rip-up: only the order decides
    assert res["failed"] == [] and sorted(res["routed"]) == ["A", "B"]
    monkeypatch.setattr(route, "escapes", lambda rt, nets: {n: route.ESC_TIGHT for n in nets})        # the old order (shortest first)
    old = route._plan_routes_once(doc, box, rules(), 0.1, seconds=60, rounds=0)
    assert [n for n, _ in old["failed"]] == ["A"]


def test_the_negotiated_engine_counts_the_escapes_too(monkeypatch):
    doc, box = _walled_board()
    seen = []
    real = negotiate._escapes
    monkeypatch.setattr(negotiate, "_escapes", lambda ng, objs, opts: seen.append(real(ng, objs, opts)) or seen[-1])
    res = negotiate.plan(doc, box, rules(), pitch=0.1, seconds=120)
    assert res["failed"] == []
    assert seen[0]["A"] < seen[0]["B"] == route.ESC_TIGHT
