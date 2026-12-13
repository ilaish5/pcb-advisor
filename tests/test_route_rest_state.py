"""Route the rest comes from the board state, the next steps have buttons, Stop works in a route, a long attempt keeps its history line moving."""
import pathlib
import pickle

import pytest

import board_results
import progress
import serve
from altium import route, route_cache

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def _plan(tmp_path, failed, routed=("A", "B"), board=""):
    (tmp_path / route_cache.NAME).write_bytes(pickle.dumps({"key": "old", "plan": {"failed": failed, "routed": list(routed)}, "board": board}))
    return tmp_path


def test_peek_reads_the_saved_plan_whatever_its_key(tmp_path):
    assert route_cache.peek(tmp_path) is None
    assert route_cache.peek(_plan(tmp_path, [("N1", "no way")]))["failed"] == [("N1", "no way")]


def _model(monkeypatch, tmp_path, failed, copper=True, check=None, stale=False):
    import readiness
    import stages
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"board")
    monkeypatch.setattr(board_results.store, "pdir", lambda p: _plan(tmp_path, failed, board=route_cache.fingerprint(pcb) if not stale else "other"))
    monkeypatch.setattr(stages, "_linked_pcb", lambda p: pcb)
    monkeypatch.setattr(readiness, "board_has_copper", lambda p: copper)
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": check})
    return board_results._route_rest("p", {})


def test_a_partly_routed_board_offers_the_rest_from_its_state(monkeypatch, tmp_path):
    got = _model(monkeypatch, tmp_path, [("N1", "x")])
    assert got == {"route_rest": {"open": ["N1"], "routed": 2, "situs": "Try Altium's autorouter on the 1 open net"}}


def test_no_offer_without_copper_without_open_nets_or_after_a_clean_check(monkeypatch, tmp_path):
    assert _model(monkeypatch, tmp_path, [("N1", "x")], copper=False) == {}
    assert _model(monkeypatch, tmp_path, []) == {}
    assert _model(monkeypatch, tmp_path, [("N1", "x")], check={"stale": False, "drc": {"unrouted": 0}}) == {}


def test_the_page_offers_the_rest_first_and_asks_before_routing_all_again():
    assert "const pvRest = () => (S && S.route_rest" in PREV
    assert "if (rest) return pvRestBtn(rest.open, 'pri')" in PREV
    assert "This takes up the ${rest.routed} routed nets and routes all again (about 20 min). Route the rest instead?" in PREV
    assert "againLabel: 'Route all again'" in PREV


def test_stop_is_offered_during_a_route_and_ends_the_planning():
    assert "pvBusy !== 'place' && pvBusy !== 'route'" in PREV
    with serve.RUNS_LOCK:
        serve.STEP_RUNS["p"] = {"running": True, "steps": [], "started": 1.0, "step": "route", "stopping": True}
    try:
        with pytest.raises(serve.StepStopped):
            serve._run_progress("p", {"text": "Routing", "segment": 1, "ceiling_s": 600})
        serve._run_progress("p", {"text": "Altium is drawing"})            # a report of the drawing is never cut
        assert "board is as it was" in serve._stopped_body("p", [])["message"]
    finally:
        serve.STEP_RUNS.pop("p", None)


def test_the_clock_raises_after_stop_so_the_planning_ends():
    def cb(info):
        raise progress.Cancelled()
    clock = route.Clock(120, 600, progress=None, total=5)
    clock.cb = cb
    with pytest.raises(progress.Cancelled):
        clock._emit(True)
    clock.cancelled = True
    with pytest.raises(progress.Cancelled):
        clock.expired()


def test_a_long_attempt_adds_a_moving_history_line_every_30_s_that_replaces_the_last():
    got = []
    clock = route.Clock(120, 600, progress=got.append, total=32, t0=1000.0)
    clock._ev_sent = 1000.0
    clock.note(24, phase="negotiated routing, round 7")
    clock._emit(True, now=1010.0)
    assert not [g for g in got if "event" in g]                       # not yet 30 s
    clock._emit(True, now=1031.0)
    ev = [g["event"] for g in got if "event" in g]
    assert len(ev) == 1 and ev[0]["live"] and "round 7" in ev[0]["text"] and "8 nets open now" in ev[0]["text"]
    hist = []
    progress.add_history(hist, {"text": "Segment 1 done", "ok": None}, 5)
    progress.add_history(hist, ev[0], 30)
    progress.add_history(hist, {**ev[0], "text": "round 8"}, 30)
    assert [h["text"] for h in hist] == ["Segment 1 done", "round 8"]


def test_a_route_that_left_a_net_for_want_of_room_offers_the_size_button():
    assert "sizeOffer: Array.isArray(r.size_offer) && r.size_offer.length === 2" in PREV
    src = (REPO / "scripts" / "altium" / "bridge.py").read_text(encoding="utf-8")
    assert 'res["size_offer"] = offer' in src


def test_the_offer_goes_when_the_board_changed_after_the_plan(monkeypatch, tmp_path):
    assert _model(monkeypatch, tmp_path, [("N1", "x")], stale=True) == {}


def test_an_unreadable_board_is_not_known_to_have_copper(monkeypatch):
    import readiness
    import stages
    monkeypatch.setattr(stages, "_pcb_read", lambda p: None)
    assert readiness.board_routed("p") is True and readiness.board_has_copper("p") is False
    monkeypatch.setattr(stages, "_pcb_read", lambda p: (True, True))
    assert readiness.board_has_copper("p") is True


def test_route_leaves_nets_open_then_restart_then_the_rest_click_finds_the_plan(tmp_path):
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"before the draw")
    rules, kin = {"edge": 1, "allow_narrow": False}, {"layers": 2, "pitch": 0.1}
    plan = {"failed": [("N1", "x")], "routed": ["A"]}
    route_cache.save(tmp_path, route_cache.key(pcb, rules, **kin), plan, route_cache.fingerprint(pcb))
    pcb.write_bytes(b"after the draw: other bytes")             # the drawing changed the file
    assert route_cache.offer(tmp_path, pcb) is None             # not yet kept for the drawn board
    route_cache.keep_after_draw(tmp_path, pcb, rules, plan, **kin)
    assert route_cache.offer(tmp_path, pcb) == plan             # the page offers it
    assert route_cache.load(tmp_path, route_cache.key(pcb.read_bytes(), {**rules, "allow_narrow": True}, **kin)) == plan      # the click finds it
    pcb.write_bytes(b"parts moved")
    assert route_cache.offer(tmp_path, pcb) is None


def test_place_clears_the_kept_plan(monkeypatch, tmp_path):
    from altium import bridge
    _plan(tmp_path, [("N1", "x")])
    monkeypatch.setattr(bridge.store, "pdir", lambda p: tmp_path)
    monkeypatch.setattr(bridge, "_linked", lambda p: tmp_path / "p.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: tmp_path / "b.PcbDoc")

    def stop(*a, **k):
        raise RuntimeError("stop here")
    monkeypatch.setattr(bridge, "library_paths", stop)
    with pytest.raises(RuntimeError):
        bridge.place_pcb("p")
    assert route_cache.peek(tmp_path) is None


def test_stop_after_the_library_build_still_says_the_board_was_left_as_it_was():
    with serve.RUNS_LOCK:
        serve.STEP_RUNS["p"] = {"running": True, "started": 1.0, "step": "route", "steps": [{"key": "library.build", "label": "Building the library", "state": "done"}]}
    try:
        assert "board is as it was" in serve._stopped_body("p", [])["message"]
    finally:
        serve.STEP_RUNS.pop("p", None)
