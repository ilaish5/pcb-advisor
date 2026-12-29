"""A valid routing never fails on a clock: the 120 s segment is renewed while nets are still closing, it stops only on a stall (a whole segment
with no progress) or at the longest time, and says which; and what it is doing reaches the step's line in the UI (first state at once, never a
gap longer than 10 s). The router is the real one; time is a virtual clock that advances with every look at it, so the tests are deterministic."""
import time

import pytest

import serve
from altium import bridge, route
from test_altium_route import dense_board, rules
from test_chat_turns import call, server  # noqa: F401
from test_step_buttons import ROUTED, spy, world  # noqa: F401


class Virtual:
    """Stands for the `time` module inside route.py: every look at the clock is one second later."""

    def __init__(self, start=1000.0, step=1.0):
        self.t, self.step = start, step

    def time(self):
        self.t += self.step
        return self.t


@pytest.fixture
def clock(monkeypatch):
    v = Virtual()
    monkeypatch.setattr(route, "time", v)
    return v


# ------------------------------------------------------------------ the clock itself

def test_a_segment_end_with_progress_goes_on_and_says_so(clock):
    seen = []
    c = route.Clock(10, 100, seen.append, t0=clock.t)
    c.note(0, total=5, work=0)
    clock.t += 5
    c.note(2, work=100)                                 # a net closed in this segment
    clock.t += 6                                        # past the end of segment 1
    assert c.expired() is False and c.segment == 2
    assert c.snapshot()["text"].startswith("Still routing, segment 2: 2 of 5 nets routed at best")
    assert seen[-1]["segment"] == 2 and seen[-1]["done"] == 2


def test_seconds_never_make_a_stall_only_work_without_progress_does(clock, monkeypatch):
    monkeypatch.setattr(route, "STALL_WORK", 1000)
    c = route.Clock(10, 1000, None, t0=clock.t)
    c.note(0, total=5, work=0)
    clock.t += 300                                      # thirty segments, nothing closed, but almost no work done
    c.note(0, work=900)
    assert c.expired() is False and c.stop == ""
    c.note(0, work=1000)                                # now 1000 steps without a net closed
    assert c.expired() is True and c.stop == "stall"
    clock.t += 1
    assert c.expired() is True                          # it stays ended
    assert "no net was closed in the last 1,000 steps" in c.reason() and "ran out of time" in c.reason()
    assert "Routing stopped" in c.text() and "no progress" in c.text()


def test_a_fast_and_a_slow_machine_stop_at_the_same_work(monkeypatch):
    """The same sequence of work, on a clock that runs 1 s or 90 s per step: the same stop, at the same count of expansions."""
    monkeypatch.setattr(route, "STALL_WORK", 500)
    stops = []
    for step in (1.0, 90.0):
        v = Virtual(step=0.0)
        monkeypatch.setattr(route, "time", v)
        c = route.Clock(10, 10 ** 9, None, t0=v.t)
        c.note(0, total=9, work=0)
        for k, w in enumerate(range(100, 5000, 100)):
            v.t += step
            c.note(1 if k >= 2 else 0, work=w)
            if c.expired():
                break
        stops.append((c.stop, c.work))
    assert stops[0] == stops[1] and stops[0][0] == "stall", stops


def test_the_longest_time_is_a_hard_end_even_with_progress_and_says_so(clock):
    c = route.Clock(10, 25, None, t0=clock.t)
    c.note(0, total=50, work=0)
    done = 0
    for _ in range(40):
        clock.t += 3
        done += 1
        c.note(done, work=done * 10)
        if c.expired():
            break
    assert c.stop == "ceiling" and c.segment == 3       # 10 + 10 + 5 s
    assert "longest routing time, 25 s" in c.reason() and "still making progress" in c.reason()


def test_overlaps_dropping_count_as_progress_when_no_net_closed(clock, monkeypatch):
    monkeypatch.setattr(route, "STALL_WORK", 1000)
    c = route.Clock(10, 100, None, t0=clock.t)
    c.note(3, total=5, fine=-40, work=0)
    c.note(3, fine=-12, work=900)                       # the negotiated engine: fewer overlaps, no net closed yet
    c.note(3, fine=-12, work=1800)                      # 900 steps since that: not a stall (1000 needed)
    assert c.expired() is False
    c.note(3, fine=-12, work=1950)
    assert c.expired() is True and c.stop == "stall"


def test_while_the_work_is_not_known_the_routing_goes_on_to_the_ceiling(clock):
    c = route.Clock(10, 100, None, t0=clock.t)          # an engine that reports no work, e.g. the pair pre-route before it was tracked
    c.note(0, total=5)
    clock.t += 60
    assert c.expired() is False and c.stop == "" and c.segment == 7
    clock.t += 50
    assert c.expired() is True and c.stop == "ceiling"


def test_a_tracked_router_reports_its_work_to_every_search_that_asks_the_clock(clock, monkeypatch):
    monkeypatch.setattr(route, "STALL_WORK", 1000)
    rt = type("R", (), {"spent": 0})()
    c = route.Clock(10, 100, None, t0=clock.t)
    c.track(rt)
    c.note(0, total=5)
    rt.spent = 999
    assert c.expired() is False
    rt.spent = 1000                                     # no note(): the search only asked
    assert c.expired() is True and c.stop == "stall"


def test_without_a_longest_time_the_second_is_the_cap_and_the_old_words_stay(clock):
    c = route.Clock(10, None, None, t0=clock.t)
    c.note(0, total=5)
    clock.t += 5
    c.note(4)
    clock.t += 6
    assert c.expired() is True and c.stop == "ceiling"
    assert c.reason() == "not routed (ran out of time)"
    assert c.more(5) is False


def test_more_is_not_a_question_of_seconds_once_the_ceiling_is_longer_than_the_segment(clock, monkeypatch):
    """A slow first attempt that crosses 120 s after its last closed net must still give the next plans their turn."""
    monkeypatch.setattr(route, "STALL_WORK", 1000)
    c = route.Clock(10, 100, None, t0=clock.t)
    c.note(0, total=5, work=0)
    clock.t += 60                                       # six segments, no net closed, little work
    c.note(0, work=300)
    assert c.more(5) is True and c.stop == ""
    c.note(0, work=1300)
    assert c.more(5) is False and c.stop == "stall"
    c2 = route.Clock(10, 100, None, t0=clock.t)
    clock.t += 200
    assert c2.more(5) is False and c2.stop == "ceiling"


def test_a_new_attempt_measures_its_progress_from_its_own_start(clock, monkeypatch):
    monkeypatch.setattr(route, "STALL_WORK", 1000)
    c = route.Clock(10, 100, None, t0=clock.t)
    c.note(3, total=5, work=0)
    c.note(3, work=900)
    c.attempt_begin("attempt 2 of 4")                   # the earlier plan's work is spent: this one has its own 1000 steps
    c.note(0, total=5, work=950)
    assert c.expired() is False
    c.note(2, work=1900)                                # fewer nets than the best of the first plan, but progress of this plan
    assert c.expired() is False
    c.note(2, work=2800)
    assert c.expired() is False


# ------------------------------------------------------------------ the router with that clock

def _run(clock, seconds, max_seconds):
    doc, box = dense_board(), [0, 0, 40, 30]
    r = rules(clearance=0.254, width=0.254, width_min=0.254, via_dia=1.27, via_hole=0.71)
    events = []
    clock.t = 1000.0
    res = route.plan_routes(doc, box, r, seconds=seconds, max_seconds=max_seconds, progress=events.append)
    return res, events, clock.t - 1000.0, (doc, box, r)


def test_a_router_still_making_progress_at_the_segment_edge_continues_and_finishes(clock):
    whole, _, spent, _ = _run(clock, 10 ** 9, None)
    assert whole["failed"] == []
    seg = spent / 2
    capped, _, _, _ = _run(clock, seg, None)
    assert capped["failed"] and any("ran out of time" in why or "no way" in why for _n, why in capped["failed"])    # the old cap: open nets
    res, events, _, (doc, box, r) = _run(clock, seg, 10 ** 9)
    assert res["failed"] == [] and res["stats"]["segments"] >= 2 and res["stats"]["stopped"] == ""
    assert route.violations(doc, res["items"], r, box) == []
    assert any(e.get("segment", 0) >= 2 and e.get("text", "").startswith("Still routing, segment") for e in events), "the UI is told it carries on"


def test_a_router_that_reaches_the_longest_time_keeps_what_it_routed_and_names_the_open_nets(clock, monkeypatch):
    monkeypatch.setattr(route, "WALL_SAFETY", 1.0)          # this one tests the wall clock as the cap itself (virtual time); production leaves it a safety at 1.5x
    whole, _, spent, _ = _run(clock, 10 ** 9, None)
    res, _events, _, (doc, box, r) = _run(clock, spent / 8, spent / 4)
    assert res["stats"]["stopped"] in ("ceiling", "stall")
    assert res["failed"], "nets are left open"
    out_of_time = [why for _n, why in res["failed"] if "ran out of time" in why]
    assert out_of_time and all(("this computer was slower than expected; the run stopped at the time limit" in w) if res["stats"]["stopped"] == "ceiling" else ("no net was closed" in w) for w in out_of_time)
    assert res["routed"], "what was routed is kept"
    assert route.violations(doc, res["items"], r, box) == []


def test_the_first_state_comes_at_once_and_there_is_never_a_gap_over_ten_seconds(clock):
    res, events, spent, _ = _run(clock, 10 ** 9, None)
    events = [e for e in events if "elapsed" in e]      # the progress records; a result line the router also reports ({"event": ...}) has no clock
    assert events and events[0]["done"] == 0 and events[0]["text"] == events[0]["what_now"] == "Starting"
    stamps = [e["elapsed"] for e in events]
    assert stamps[0] <= 2 and max(b - a for a, b in zip(stamps, stamps[1:])) <= 10, stamps
    assert events[-1]["done"] >= events[0]["done"] and all(e["total"] for e in events[1:])
    assert {"elapsed", "done", "total", "open", "phase", "segment", "stopped", "text"} <= set(events[0])
    assert any("attempt 1 of" in e["phase"] for e in events) or any("rip-up" in e["phase"] for e in events)


def test_the_heartbeat_reports_without_a_search_asking_the_clock(monkeypatch):
    monkeypatch.setattr(route, "HEARTBEAT_S", 0.05)
    seen = []
    c = route.Clock(100, None, seen.append)
    n0 = len(seen)
    stop = route._heartbeat(c)
    end = time.monotonic() + 30
    while len(seen) - n0 < 3 and time.monotonic() < end:       # counts reports, not how fast this machine wakes a thread
        time.sleep(0.02)
    stop()
    after = len(seen)
    assert after - n0 >= 3, "a report every beat, from a thread"
    time.sleep(0.2)
    assert len(seen) == after, "and none after it is ended"


# ------------------------------------------------------------------ from the bridge to the step's line

def test_route_on_passes_the_segment_and_the_ceiling_and_the_callback(tmp_path, monkeypatch):
    from test_altium_route_bridge import _route_fakes
    _route_fakes(monkeypatch, tmp_path)
    got = {}
    real = route.plan_routes

    def spy_plan(doc, box, rules_, **kw):
        got.update(kw)
        return real(doc, box, rules_, **kw)
    monkeypatch.setattr(route, "plan_routes", spy_plan)
    events = []
    with bridge.progress_to(events.append):
        bridge.route_on(tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc")
    assert got["seconds"] == route.SEGMENT_S == 120.0 and got["max_seconds"] == route.SECONDS_MAX
    assert callable(got["progress"])
    assert any(e.get("text") == "Starting" and e.get("segment") == 1 and e.get("ceiling_s") for e in events), events      # the router's own progress record (W shape: what_now + text)
    got.clear()
    bridge.route_on(tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc", seconds=20)       # a caller that names seconds names the cap
    assert got["seconds"] == 20 and got["max_seconds"] is None and got["progress"] is None


def test_the_running_steps_status_carries_what_the_routing_says_and_loses_it_at_the_end(server, empty, spy, monkeypatch):
    seen = []

    def routing(p, replace=False, keep_partial=False):
        bridge.report_progress({"text": "Routing: 31 of 45 nets routed, attempt 2 of 4", "done": 31, "total": 45, "segment": 1, "elapsed": 12.0})
        seen.append(serve.step_status(empty))
        bridge.report_progress({"text": "Still routing, segment 2: 9 nets left of 45", "done": 36, "total": 45, "segment": 2})
        seen.append(serve.step_status(empty))
        return dict(ROUTED)
    monkeypatch.setattr(bridge, "route_pcb", routing)
    assert call(server, "POST", "/api/altium/route", empty, {})[0] == 200
    first, second = seen
    assert first["running"] and first["progress"]["text"] == "Routing: 31 of 45 nets routed, attempt 2 of 4"
    assert first["progress"]["done"] == 31 and first["progress"]["total"] == 45
    assert second["progress"]["text"].startswith("Still routing, segment 2") and second["progress"]["segment"] == 2
    after = serve.step_status(empty)
    assert "progress" not in after, "a finished run carries no progress line"


def test_progress_outside_a_step_goes_nowhere_and_a_failing_listener_never_stops_the_work(monkeypatch):
    bridge.report_progress({"text": "nobody listens"})              # no step: nothing happens, nothing raises

    def boom(info):
        raise RuntimeError("the page is gone")
    with bridge.progress_to(boom):
        bridge.report_progress({"text": "x"})
        c = route.Clock(10, None, bridge.progress_fn())
        c.note(1, total=2)                                          # the clock swallows it as well
    assert bridge.progress_fn() is None


def test_the_ui_shows_the_progress_text_in_place():
    import pathlib
    js = (pathlib.Path(serve.__file__).parent.parent / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
    assert "pvRun.progress.text" in js and "pvShowDetail()" in js
    assert "p.what_now || p.text" in js and "'.pv-run-txt'" in js and "'.run-bar'" in js, "the one run row's words and bar move in place"
    assert js.count("pvDetailHTML()") >= 1, "the list of steps (Details) carries it too"


# ------------------------------------------------------------------ the plans and the pairs follow the same rule

def test_the_greedy_plans_and_the_negotiated_engine_are_given_the_routing_clock_not_a_time(monkeypatch):
    """A dense board: the pairs are searched under the clock (work), not under their own 30 s of wall-clock time."""
    from altium import negotiate, pair
    got = {}

    class Stop(Exception):
        pass

    def spy(rt, rules_, nets, deadline, doc):
        got["deadline"] = deadline
        raise Stop
    monkeypatch.setattr(pair, "pre_route", spy)
    c = route.Clock(10, 100, None)
    with pytest.raises(Stop):
        negotiate.plan(dense_board(), [0, 0, 40, 30], rules(), clock=c)
    assert got["deadline"] is c and c._src is not None and c.work_known
    got.clear()
    with pytest.raises(Stop):
        negotiate.plan(dense_board(), [0, 0, 40, 30], rules(), seconds=100)           # a caller without a clock keeps its 30 s cap
    assert isinstance(got["deadline"], float)


# ------------------------------------------------------------------ raw work is not a stall: a search with a budget of its own ends by it

def test_a_stall_ends_one_attempt_not_the_ones_that_follow_but_the_ceiling_ends_them_all(clock, monkeypatch):
    monkeypatch.setattr(route, "STALL_WORK", 1000)
    c = route.Clock(10, 100, None, t0=clock.t)
    c.note(0, total=5, work=0)
    c.note(0, work=1000)
    assert c.expired() is True and c.stop == "stall"
    c.attempt_begin("attempt 2 of 4")                   # the next strategy, and the negotiated fallback, still get their turn
    assert c.stop == "" and c.expired() is False and c.more(5) is True
    clock.t += 200
    assert c.expired() is True and c.stop == "ceiling"
    c.attempt_begin("negotiated routing")
    assert c.stop == "ceiling" and c.expired() is True


def test_a_tracked_search_with_its_own_budget_is_never_stalled_before_that_budget(clock, monkeypatch):
    monkeypatch.setattr(route, "STALL_WORK", 1000)
    rt = type("R", (), {"spent": 0, "cap": 50_000})()
    c = route.Clock(10, 100, None, t0=clock.t)
    c.track(rt)
    c.note(0, total=5)
    rt.spent = 49_999
    assert c.expired() is False
    rt.spent = 50_000
    assert c.expired() is True and c.stop == "stall" and "50,000 steps" in c.reason()


def test_a_dense_two_layer_board_is_routed_by_the_negotiated_engine_through_the_production_clock_not_cut_by_its_work(monkeypatch):
    """The production call (a segment and a ceiling) on a board the negotiated engine takes: millions of expansions in rounds that do
    not yet beat the best are work, not a stall. A tiny stall limit must change nothing, and the board is routed in full."""
    monkeypatch.setattr(route, "DENSE_PADS", 1)
    doc, box = dense_board(), [0, 0, 40, 30]
    r = rules(clearance=0.254, width=0.254, width_min=0.254, via_dia=1.27, via_hole=0.71)
    free = route.plan_routes(doc, box, r, seconds=route.SEGMENT_S, max_seconds=route.SECONDS_MAX, layers=2)
    assert free["stats"]["engine"] == "negotiated" and not free["failed"], (free["stats"], free["failed"])
    monkeypatch.setattr(route, "STALL_WORK", 100)
    res = route.plan_routes(doc, box, r, seconds=route.SEGMENT_S, max_seconds=route.SECONDS_MAX, layers=2)
    assert res["stats"]["expansions"] > 100 * 20, res["stats"]
    assert res["stats"]["stopped"] == "" and not res["failed"], (res["stats"], res["failed"])
    assert sorted(res["routed"]) == sorted(free["routed"]) and res["stats"]["expansions"] == free["stats"]["expansions"]
    assert route.violations(doc, res["items"], r, box) == []


def test_the_safety_cap_says_the_computer_was_slow_and_work_says_the_effort_was_reached(clock):
    c = route.Clock(10, 100, None, t0=clock.t, work_per_s=1000, wall_factor=1.5)       # work ceiling 100000; the clock ends at 150 s
    c.note(0, total=5, work=0)
    clock.t += 151                                          # a slow machine: the time ran out, the work did not
    c.note(0, work=500)
    assert c.expired() and c.stop == "ceiling" and c.stop_by == "time"
    why = c.reason()
    assert "this computer was slower than expected; the run stopped at the time limit (3 min)" in why and "1200" not in why
    w = route.Clock(10, 100, None, t0=clock.t, work_per_s=1000, wall_factor=1.5)
    w.note(0, total=5, work=0)
    w.note(0, work=100_000)
    assert w.expired() and w.stop_by == "work" and "slower than expected" not in w.reason() and "longest routing effort" in w.reason()
    assert w.text().startswith("Routing stopped")
    assert "on a typical computer (it stops at 3 min at the latest)" in route.Clock(10, 100, None, t0=clock.t, total=3, work_per_s=1000, wall_factor=1.5).text()
