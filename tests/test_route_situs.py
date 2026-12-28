"""Altium's autorouter (Situs) as the fallback after our router (altium/situs.py). Offline: Altium, its dialog and the clock are stubs."""
import time

import pytest

from altium import bridge, situs


# ---- the board: pads, tracks, vias as read_pcbdoc gives them ----

def pad(ref, name, x, y, net, layer=1):
    return {"ref": ref, "name": name, "net": net, "layer": layer, "x_mm": x, "y_mm": y, "sx_mm": 0.6, "sy_mm": 0.6, "rot": 0.0, "shape": 2,
            "hole_mm": 0.0, "plated": True}


def trk(net, x1, y1, x2, y2, layer=1, w=0.2):
    return {"net": net, "layer": layer, "x1_mm": x1, "y1_mm": y1, "x2_mm": x2, "y2_mm": y2, "width_mm": w}


def board(tracks=(), vias=()):
    return {"pads": [pad("R1", "1", 0, 0, "A"), pad("R2", "1", 10, 0, "A"), pad("R3", "1", 0, 5, "G"), pad("R4", "1", 10, 5, "G")],
            "tracks": list(tracks), "vias": list(vias), "nets": ["A", "G"]}


def test_a_stub_is_found_and_a_chain_of_stubs_goes_with_it():
    ok = trk("A", 0, 0, 10, 0)
    assert situs.dangling(board([ok])) == []
    stub = trk("A", 5, 0, 5, 2)                         # leaves the track and ends in the air
    assert situs.dangling(board([ok, stub])) == [stub]
    stub2 = trk("A", 5, 2, 7, 2)                        # hangs on the stub: dead once the stub is gone
    got = situs.dangling(board([ok, stub, stub2]))
    assert {id(t) for t in got} == {id(stub), id(stub2)}
    assert situs.dangling(board([trk("A", 0, 0, 5, 0)])) != []          # one end on pad R1, the other in the air


def test_a_via_or_a_pad_end_is_not_a_stub_and_a_poured_net_keeps_the_track_that_reaches_its_pad():
    via = {"net": "A", "x_mm": 5, "y_mm": 3, "dia_mm": 0.6}
    chain = [trk("A", 0, 0, 0, 3), trk("A", 0, 3, 5, 3)]
    assert situs.dangling(board(chain, [via])) == []                             # pad -> track -> track -> via: every end is joined
    g = trk("G", 0, 5, 3, 5)                                                      # a ground track from its pad that ends on the pour
    assert situs.dangling(board([g])) == [g]
    assert situs.dangling(board([g]), pour_nets={"G"}) == []                       # poured net: it reaches a pad, so it may feed the pour
    lone = trk("G", 4, 4, 6, 4)
    assert situs.dangling(board([lone]), pour_nets={"G"}) == [lone]                # one that reaches no pad is a stub in any net


def test_trackdel_lines_carry_the_layer_and_both_ends():
    assert situs.trackdel_commands("b.PcbDoc", [trk("A", 5, 0, 5, 2, layer=32)]) == [
        ("TRACKDEL", "b.PcbDoc", "32", "5.0000", "0.0000", "5.0000", "2.0000")]


# ---- the dialog press ----

class FakeBox:
    def __init__(self, text, state=False, reads=True):
        self.text, self.state, self.reads, self.clicks = text, state, reads, 0


class FakeWin:
    """A Situs dialog with its boxes. `shown`: the dialog exists; clicking Route All closes it."""

    def __init__(self, shown=True, boxes=None, live=True):
        self.shown, self.closed, self.pressed, self.live = shown, False, False, live       # live: Altium has been sent the run, so the dialog can open
        self.boxes = {b.text: b for b in (boxes if boxes is not None else [FakeBox(situs.RIP_UP), FakeBox(situs.LOCK_PRE), FakeBox(situs.ROUTE_ALL)])}

    def find_dialog(self, pids):
        return 7 if self.shown and self.live and not self.closed and not self.pressed else None

    def child(self, h, text):
        return self.boxes.get(text)

    def checked(self, b):
        return b.state if b.reads else False

    def click(self, b):
        b.clicks += 1
        if b.text == situs.ROUTE_ALL:
            self.pressed = True
        else:
            b.state = not b.state

    def visible(self, h):
        return self.shown and self.live and not self.closed and not self.pressed

    def close(self, h):
        self.closed = True


def press(win, **kw):
    return situs.press_dialog(win, {1}, wait=0.05, settle=0, sleep=lambda s: None, **kw)


def test_the_rip_up_box_is_ticked_on_purpose_and_the_lock_box_is_left_off():
    win = FakeWin()
    win.boxes[situs.LOCK_PRE].state = True                     # a user's old choice
    got = press(win)
    assert got["state"] == "pressed" and win.pressed
    assert win.boxes[situs.RIP_UP].state is True and win.boxes[situs.RIP_UP].clicks == 1
    assert win.boxes[situs.LOCK_PRE].state is False


def test_a_box_already_in_the_wanted_state_is_not_clicked():
    win = FakeWin(boxes=[FakeBox(situs.RIP_UP, True), FakeBox(situs.LOCK_PRE, False), FakeBox(situs.ROUTE_ALL)])
    assert press(win)["state"] == "pressed"
    assert win.boxes[situs.RIP_UP].clicks == 0 and win.boxes[situs.LOCK_PRE].clicks == 0


def test_a_state_that_cannot_be_read_is_said_and_left_to_the_gate():
    win = FakeWin(boxes=[FakeBox(situs.RIP_UP, False, reads=False), FakeBox(situs.LOCK_PRE), FakeBox(situs.ROUTE_ALL)])
    got = press(win)
    assert got["state"] == "pressed" and any("could not confirm" in n for n in got["notes"])


def test_a_dialog_without_the_rip_up_box_is_cancelled_not_run():
    win = FakeWin(boxes=[FakeBox(situs.LOCK_PRE), FakeBox(situs.ROUTE_ALL)])
    got = press(win)
    assert got["state"] == "cancelled" and win.closed and not win.pressed


def test_no_dialog_in_time_is_reported():
    got = press(FakeWin(shown=False))
    assert got["state"] == "no_dialog" and "did not appear" in got["notes"][0]


# ---- the run ----

class World:
    """Altium and the bridge as stubs; `calls` is the order of everything that happened."""

    def __init__(self, open_nets=("N1", "N2"), left=(), final_open=(), stubs=(), drc=None, planes=(), situs_log=None, win=None,
                 busy_runs=0, unsaved=False, bad=(), slow_start=0.0, docs=None, student=False, drc_busy=0, hold=1.0):
        self.calls, self.events, self.restored = [], [], False
        self.open_nets, self.left, self.final_open, self.stubs = list(open_nets), list(left), list(final_open), list(stubs)
        self.drc_counts = drc or {}
        self.planes = list(planes)
        self.situs_log = ["situs ok 12 locked=9", "situs rule restored"] if situs_log is None else situs_log
        self.win, self.busy_runs, self.unsaved = win or FakeWin(), busy_runs, unsaved
        self.win.live = False
        self.reads = 0
        self.bad = list(bad)
        self.rest_nets = None
        self.slow_start, self.docs, self.student, self.drc_busy, self.ran, self.hold = slow_start, docs, student, drc_busy, False, hold

    def run(self, commands, **kw):
        names = [c[0] for c in commands]
        self.calls.append(tuple(n for n in names if n != "PROJECT"))
        self.last_kw = kw
        if "DOCSTATE" in names:
            return ["docstate open modified=1" if self.unsaved else "docstate open modified=0"]
        if "SITUS" in names:
            self.situs_cmd = [c for c in commands if c[0] == "SITUS"][0]
            if self.busy_runs:
                self.busy_runs -= 1
                raise bridge.BridgeError(bridge.BUSY)
            time.sleep(self.slow_start)           # Altium is slow: the bridge's own waits before the script is sent
            if kw.get("on_sent"):
                kw["on_sent"]()                   # the script is running in Altium
            self.win.live = True                  # the run is in Altium: its dialog opens and blocks until it is answered
            end = time.time() + self.hold
            while time.time() < end:
                if self.win.pressed or self.win.closed or self.student:
                    break
                time.sleep(0.002)
            self.ran = True
            return self.situs_log
        return []

    def read(self):
        self.reads += 1
        if self.student and self.ran:             # the student pressed Route All themselves: there is new copper
            return {"tracks": [trk("N1", 0, 0, 5, 0)], "vias": []}
        if self.docs:
            return self.docs[min(self.reads - 1, len(self.docs) - 1)]
        return {"read": self.reads}

    def env(self):
        w = self
        stages = iter([list(self.left), list(self.final_open)])      # open nets after Situs, then after our router
        return situs.Env(
            run=self.run, report=self.events.append, backup=lambda: "bk", restore=self._restore, read=self.read,
            drawn_nets=lambda doc: ["P1", "P2", "N1", "N2"], open_nets=lambda doc: next(stages), lock_nets=lambda doc, o: ["P1", "P2", "GND"],
            drc=self._drc, plane_problems=lambda doc: w.planes, rest=self._rest,
            bad_nets=lambda doc: (w.calls.append(("BADCHECK",)) or list(w.bad)), pids=lambda: {1}, busy=bridge._situs_busy, win=self.win, pour_nets={"GND"}, off_layers=["mid1", "mid2"],
            sleep=lambda s: time.sleep(0.001), dialog_wait=0.4, settle=0)

    def _drc(self):
        self.calls.append(("DRC",))
        if self.drc_busy:
            self.drc_busy -= 1
            raise bridge.BridgeError(bridge.BUSY)
        return self.drc_counts

    def _restore(self, b):
        self.calls.append(("RESTORE", b))
        self.restored = True
        return True

    def _rest(self, nets):
        self.calls.append(("REST",))
        self.rest_nets = list(nets)


def go(world, monkeypatch=None):
    env = world.env()
    orig = situs.dangling
    seq = iter([world.stubs, []])           # stubs found after Situs, then none after the clean-up
    situs.dangling = lambda doc, pour=(): next(seq, [])
    try:
        return situs.run(env, "p.PrjPcb", "b.PcbDoc", world.open_nets)
    finally:
        situs.dangling = orig


def stub_stub(n=1):
    return [trk("A", 0, 0, 1, 1) for _ in range(n)]


def test_the_fallbacks_run_in_order_and_the_result_says_which_engine_routed_what():
    w = World(left=["N2"], final_open=[])
    res = go(w)
    names = [c[0] for c in w.calls]
    # our router and its rip-up came first (the nets are open when this starts); then Situs, then our router on what it left, then the check
    assert names == ["DOCSTATE", "REVERT", "SITUS", "PCBSAVE", "BADCHECK", "REST", "DRC"], w.calls
    assert w.rest_nets == ["N2"]
    assert res["status"] == "accepted" and not w.restored
    assert res["engines"] == {"our router": ["P1", "P2"], "Altium's autorouter": ["N1"], "our router, after Altium's": ["N2"]}
    assert "Altium's autorouter routed 1 net (N1)" in res["summary"] and "our router closed 1 more" in res["summary"]


def test_situs_gets_our_locks_and_keeps_the_inner_layers_off_the_routing_layers_rule():
    w = World()
    go(w)
    cmd = w.situs_cmd
    assert cmd[1] == "b.PcbDoc" and cmd[2] == "P1|P2|GND" and cmd[3] == "mid1|mid2"
    assert w.situs_cmd and w.calls[2] == ("SITUS",)


def test_the_run_waits_long_enough_for_situs_and_never_cuts_it_off_for_a_quiet_log():
    w = World()
    seen = {}
    real = w.run

    def spy(commands, **kw):
        if any(c[0] == "SITUS" for c in commands):
            seen.update(kw)
        return real(commands, **kw)
    env = w.env()
    env.run = spy
    situs.dangling, keep = (lambda doc, pour=(): []), situs.dangling
    try:
        situs.run(env, "p", "b", ["N1"])
    finally:
        situs.dangling = keep
    assert seen["stall_timeout"] >= 30 * 60 and seen["total_timeout"] >= 600


def test_dead_stubs_are_removed_before_our_router_runs_and_the_board_is_saved():
    w = World(left=[], final_open=[], stubs=stub_stub(2))
    res = go(w)
    names = [c[0] for c in w.calls]
    assert names == ["DOCSTATE", "REVERT", "SITUS", "PCBSAVE", "TRACKDEL", "BADCHECK", "DRC"], w.calls
    assert w.calls[4] == ("TRACKDEL", "TRACKDEL", "PCBSAVE")          # one batch: both deletes, then the save
    assert res["status"] == "accepted" and res["stubs_removed"] == 2


@pytest.mark.parametrize("kw, word", [
    (dict(final_open=["N2"]), "still open"),
    (dict(drc={"Short-Circuit": 2}), "short circuits"),
    (dict(drc={"Clearance Constraint": 1}), "clearance errors"),
    (dict(drc={"Un-Routed Net": 3}), "un-routed"),
    (dict(planes=["the GND plane on Mid-Layer 1 is not poured"]), "plane"),
])
def test_every_gate_failure_puts_our_own_result_back_with_a_plain_message(kw, word):
    w = World(**kw)
    res = go(w)
    assert res["status"] == "kept_ours" and res["restored"] and w.restored
    assert ("RESTORE", "bk") in w.calls
    assert word in res["summary"] and "our own best result" in res["summary"]


def test_a_dead_stub_that_is_still_there_after_the_clean_up_fails_the_gate():
    w = World()
    env = w.env()
    situs.dangling, keep = (lambda doc, pour=(): stub_stub()), situs.dangling
    try:
        res = situs.run(env, "p", "b", ["N1"])
    finally:
        situs.dangling = keep
    assert res["status"] == "kept_ours" and "dead track stubs" in res["summary"] and w.restored


def test_the_routing_layers_rule_that_was_not_put_back_restores_the_backup():
    w = World(situs_log=["situs ok 12 locked=9"])
    res = go(w)
    assert res["status"] == "failed" and w.restored and "Routing Layers rule" in res["summary"]
    assert "PCBSAVE" not in [c[0] for c in w.calls]


def test_a_missing_dialog_cancels_and_keeps_our_own_board():
    w = World(win=FakeWin(shown=False))
    res = go(w)
    assert res["status"] == "not_started" and w.restored
    assert "did not appear" in res["summary"] and "TRACKDEL" not in [c[0] for c in w.calls] and "REST" not in [c[0] for c in w.calls]


def test_a_dialog_that_cannot_be_set_up_is_closed_and_nothing_is_kept():
    win = FakeWin(boxes=[FakeBox(situs.ROUTE_ALL)])
    w = World(win=win)
    res = go(w)
    assert res["status"] == "not_started" and win.closed and w.restored


def test_altium_slow_after_a_run_is_waited_for_not_failed():
    w = World()
    clock = {"t": 0.0}
    env = w.env()
    env.clock = lambda: clock["t"]
    env.sleep = lambda s: clock.__setitem__("t", clock["t"] + s)
    real = w.run
    state = {"n": 3}

    def slow(commands, **kw):          # PCBSAVE after the run: Altium says it is not answering three times, then answers
        if any(c[0] == "PCBSAVE" for c in commands) and state["n"]:
            state["n"] -= 1
            raise bridge.BridgeError(bridge.BUSY)
        return real(commands, **kw)
    env.run = slow
    situs.dangling, keep = (lambda doc, pour=(): []), situs.dangling
    try:
        res = situs.run(env, "p", "b", ["N1"])
    finally:
        situs.dangling = keep
    assert res["status"] == "accepted" and not w.restored
    said = [e["text"] for e in w.events if "text" in e and "waiting for Altium" in e["text"]]
    assert said, w.events


def test_busy_forever_ends_with_our_board_back_not_a_hang():
    w = World()
    clock = {"t": 0.0}
    env = w.env()
    env.clock = lambda: clock["t"]
    env.sleep = lambda s: clock.__setitem__("t", clock["t"] + s * 60)
    env.run = lambda commands, **kw: (_ for _ in ()).throw(bridge.BridgeError(bridge.BUSY)) if any(c[0] == "PCBSAVE" for c in commands) else w.run(commands, **kw)
    res = situs.run(env, "p", "b", ["N1"])
    assert res["status"] == "failed" and w.restored


def test_a_busy_altium_before_the_send_starts_a_fresh_dialog_press_on_the_second_try():
    w = World(busy_runs=1)
    res = go(w)
    assert res["status"] == "accepted"            # the first presser was stopped, the second one pressed
    assert w.win.pressed


def test_unsaved_changes_refuse_before_anything_is_touched():
    w = World(unsaved=True)
    res = go(w)
    assert res["status"] == "refused" and [c[0] for c in w.calls] == ["DOCSTATE"] and not w.restored


def test_nothing_open_is_refused():
    res = situs.run(World().env(), "p", "b", [])
    assert res["status"] == "refused"


def test_progress_says_what_happens_and_what_is_next(monkeypatch):
    monkeypatch.setattr(situs, "BEAT_S", 0.01)
    w = World(left=["N2"])
    env = w.env()
    real = w.run

    def slow(commands, **kw):
        if any(c[0] == "SITUS" for c in commands):
            import time
            time.sleep(0.1)                      # long enough for the heartbeat to speak
        return real(commands, **kw)
    env.run = slow
    situs.dangling, keep = (lambda doc, pour=(): []), situs.dangling
    try:
        situs.run(env, "p", "b", ["N1", "N2"])
    finally:
        situs.dangling = keep
    texts = [e.get("text") or e.get("event", {}).get("text") for e in w.events]
    assert any("Altium's autorouter is routing the 2 open nets" in t for t in texts), texts
    assert sum("routing the 2 open nets (" in t for t in texts) >= 2         # the beat repeats it with the elapsed seconds
    assert any("Our router is closing the 1 net Altium's autorouter left open (N2)" in t for t in texts)
    assert any(t.startswith("Checking the board in Altium") for t in texts)
    assert any("Our router routed 2 nets and left 2 open" in t for t in texts)
    stages = [e["phases"]["index"] for e in w.events if "phases" in e]
    assert stages == sorted(stages) and stages[0] == 1 and stages[-1] == 5


def test_the_offer_names_the_number_of_open_nets():
    assert situs.offer(4) == "Try Altium's autorouter on the 4 open nets"
    assert situs.offer(1) == "Try Altium's autorouter on the 1 open net"


def test_the_bridge_only_takes_a_board_our_router_has_already_routed(monkeypatch):
    import readiness
    monkeypatch.setattr(bridge, "_linked", lambda p: "p.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: "b.PcbDoc")
    monkeypatch.setattr(bridge, "_route_refusals", lambda p: None)
    monkeypatch.setattr(bridge, "_no_rest_refusal", lambda p: {})
    monkeypatch.setattr(bridge.project_mod, "layers", lambda p: 2)
    monkeypatch.setattr(bridge.project_mod, "plane_nets", lambda p: {})
    monkeypatch.setattr(readiness, "board_has_copper", lambda p: False)
    with pytest.raises(bridge.BridgeError, match="only offered after our router"):
        bridge.route_situs("x")
    monkeypatch.setattr(readiness, "board_has_copper", lambda p: True)
    monkeypatch.setattr(bridge, "_open_nets_on_board", lambda *a: [])
    with pytest.raises(bridge.BridgeError, match="nothing for Altium's autorouter"):
        bridge.route_situs("x")


def test_only_altiums_own_not_answering_errors_are_waited_out():
    assert bridge._situs_busy(bridge.BridgeError(bridge.BUSY))
    assert bridge._situs_busy(bridge.BridgeError(bridge.NOT_STARTED + " Dialog: x"))
    assert not bridge._situs_busy(bridge.BridgeError("Altium refused a step: nope"))
    assert not bridge._situs_busy(ValueError(bridge.BUSY))


# ---- the safety nets, the stubs of this run only, the beat ----

def test_a_short_that_is_left_is_taken_up_like_an_open_net_and_a_dialog_box_that_cannot_be_read_does_not_hide_it():
    win = FakeWin(boxes=[FakeBox(situs.RIP_UP, True, reads=False), FakeBox(situs.LOCK_PRE), FakeBox(situs.ROUTE_ALL)])     # remembered tick, state unreadable
    w = World(win=win, bad=["N1"], left=[])
    res = go(w)
    assert win.boxes[situs.RIP_UP].state is False                  # the click we could not check turned it off: the press said so
    assert w.rest_nets == ["N1"] and [c[0] for c in w.calls] == ["DOCSTATE", "REVERT", "SITUS", "PCBSAVE", "BADCHECK", "REST", "DRC"]
    assert res["status"] == "accepted" and res["engines"]["our router, after Altium's"] == ["N1"]
    assert any("could not confirm" in n for n in res["notes"])


def test_a_short_that_survives_our_router_fails_the_gate():
    w = World(bad=["N1"], drc={"Short-Circuit": 1})
    res = go(w)
    assert res["status"] == "kept_ours" and w.restored


LINES = ["Short-Circuit Constraint: Between Pad R1-1(0mm,0mm) on Top Layer And Track (4mm,0mm)(6mm,0mm) on Top Layer",
         "Clearance Constraint (Gap=0.15mm): Between Via (5mm,3mm) from Top Layer to Bottom Layer And Track (0mil,196.85mil)(100mil,196.85mil) on Top Layer",
         "Un-Routed Net Constraint: Net N9 Between Pad R1-1(0mm,0mm) And Pad R2-1(10mm,0mm)"]


def test_violation_nets_are_found_by_pad_name_and_by_coordinates_in_mm_or_mil_and_locked_nets_are_skipped():
    doc = board([trk("A", 0, 0, 10, 0), trk("G", 0, 5, 3, 5)], [{"net": "A", "x_mm": 5, "y_mm": 3, "dia_mm": 0.6}])
    assert situs.violation_nets(LINES[:1], doc) == ["A"]
    doc = board([trk("A", 4, 0, 8, 0), trk("G", 0, 5, 10, 5)], [{"net": "A", "x_mm": 5, "y_mm": 3, "dia_mm": 0.6}])
    assert situs.violation_nets(LINES[1:2], doc) == ["A", "G"]                      # the via, then the track given in mil (196.85 mil = 5 mm)
    assert situs.violation_nets(LINES[1:2], doc, skip={"G"}) == ["A"]
    assert situs.violation_nets(LINES[2:], doc) == []                                # an un-routed line is not a short


def test_only_stubs_that_this_run_left_are_removed_and_counted():
    mine, old = trk("A", 5, 0, 5, 2), trk("A", 7, 0, 7, 2)
    ok = trk("A", 0, 0, 10, 0)
    before, after = board([ok, old]), board([ok, old, mine])
    assert [situs.track_key(t) for t in situs.new_stubs(after, before)] == [situs.track_key(mine)]
    assert situs.new_stubs(before, before) == []                                     # a stub of the student's or of our router is not Altium's to answer for


def test_a_presser_still_waiting_when_the_run_ends_does_not_hold_the_step_up():
    w = World(win=FakeWin(shown=False))
    env = w.env()
    env.dialog_wait = 30
    t0 = time.time()
    res = go_env(w, env)
    assert res["status"] == "not_started" and time.time() - t0 < 10        # the stop flag ended the wait: no 30 s (or 60 s) delay


def test_the_beat_says_when_the_dialog_was_not_pressed(monkeypatch):
    monkeypatch.setattr(situs, "BEAT_S", 0.01)
    w = World(win=FakeWin(shown=False))
    env = w.env()
    env.dialog_wait = 0.05
    real = w.run

    def slow(commands, **kw):
        if any(c[0] == "SITUS" for c in commands):
            time.sleep(0.15)
        return real(commands, **kw)
    env.run = slow
    go_env(w, env)
    texts = [e.get("text") for e in w.events if e.get("text")]
    assert any("dialog was not pressed" in t for t in texts), texts


def go_env(world, env):
    keep = situs.dangling
    situs.dangling = lambda doc, pour=(): []
    try:
        return situs.run(env, "p", "b", world.open_nets)
    finally:
        situs.dangling = keep


def test_waiting_for_altium_says_why_and_a_window_that_blocks_it_is_waited_for_too():
    assert bridge._situs_busy(bridge.BridgeError("Altium has a window open that blocks it (Sign In): close it, then click again."))
    assert bridge._situs_busy(bridge.BridgeError(bridge.BLOCKED))
    windows = [{"hwnd": 1, "visible": True, "enabled": False, "owner": 0, "title": "Altium Designer", "cls": "TMainForm"},
               {"hwnd": 2, "visible": True, "enabled": True, "owner": 1, "title": "Situs Routing Strategies", "cls": "TSitusSetup"}]
    assert bridge.modal_blocker(windows) == ""                     # our own press answers that window: it is no blocker
    windows[1]["cls"] = "TOtherForm"
    assert "blocks it" in bridge.modal_blocker(windows)


def test_the_order_our_router_first_is_enforced(monkeypatch):
    import readiness
    calls = []
    monkeypatch.setattr(bridge, "_linked", lambda p: "p.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: "b.PcbDoc")
    monkeypatch.setattr(bridge, "_route_refusals", lambda p: None)
    monkeypatch.setattr(bridge, "_no_rest_refusal", lambda p: {})
    monkeypatch.setattr(bridge.project_mod, "layers", lambda p: 2)
    monkeypatch.setattr(bridge.project_mod, "plane_nets", lambda p: {})
    monkeypatch.setattr(readiness, "board_has_copper", lambda p: True)
    states = iter([["N1"], []])
    monkeypatch.setattr(bridge, "_open_nets_on_board", lambda *a: next(states))
    monkeypatch.setattr(bridge, "_rest_tried", lambda p, o: False)
    monkeypatch.setattr(bridge, "route_pcb", lambda p, keep_partial=False: calls.append(("route_pcb", keep_partial)) or {"summary": "ours closed it"})
    monkeypatch.setattr(situs, "run", lambda *a, **k: calls.append(("situs",)) or {"status": "accepted"})
    assert bridge.route_situs("x") == {"summary": "ours closed it"}
    assert calls == [("route_pcb", True)]                          # our router and its rip-up closed it: Altium's autorouter never ran


def test_our_router_counts_as_tried_only_when_it_ran_last_and_left_these_nets_open(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge.store, "pdir", lambda p: tmp_path)
    log = [{"op": "route-pcb", "failed": ["N1", "N2"], "open_nets": ["N1", "N2"], "rest": True, "restored": False}]
    monkeypatch.setattr(bridge.store, "read_jsonl", lambda path: log)
    assert bridge._rest_tried("x", ["N1"]) and bridge._rest_tried("x", ["N1", "N2"])
    assert not bridge._rest_tried("x", ["N3"])                    # a net our router did not leave open: it has not tried that one
    log.append({"op": "route-situs", "status": "kept_ours"})
    assert not bridge._rest_tried("x", ["N1"])                    # Altium's autorouter came after: our router goes first again
    log[:] = []
    assert not bridge._rest_tried("x", ["N1"])


# ---- review fixes: dialog clock, busy waits, honest restore, via in SMD pad, refusals, order check ----

def test_the_dialogs_clock_starts_when_the_script_is_sent_not_before():
    w = World(slow_start=0.6)                   # Altium (or the bridge's waits) takes longer than the dialog wait (0.4 s) before the send
    res = go(w)
    assert res["status"] == "accepted" and w.win.pressed


def test_press_dialog_does_not_count_time_before_it_is_armed():
    import threading
    ev, t = threading.Event(), {"now": 0.0}
    win = FakeWin()
    win.live = False

    def sleep(s):
        t["now"] += 100                         # a long wait before the send
        if t["now"] >= 300:
            ev.set()
            win.live = True
    got = situs.press_dialog(win, {1}, wait=60, settle=0, sleep=sleep, clock=lambda: t["now"], armed=ev)
    assert got["state"] == "pressed"


def test_a_dialog_that_opens_after_the_press_gave_up_is_cancelled_not_left_for_40_minutes(monkeypatch):
    monkeypatch.setattr(situs, "BEAT_S", 0.01)

    class Late(FakeWin):
        def __init__(self):
            super().__init__(shown=False)
            self.t0 = time.time()

        def find_dialog(self, pids):
            if time.time() - self.t0 > 1.2 and not self.closed and not self.pressed:
                return 7
            return None
    win = Late()
    w = World(win=win, hold=6.0)
    env = w.env()
    env.dialog_wait = 0.05
    res = go_env(w, env)
    assert win.closed and res["status"] == "not_started"


def test_an_own_dialog_left_open_at_the_end_is_cancelled():
    class Stuck(FakeWin):
        def find_dialog(self, pids):
            return None if self.closed else 7
    win = Stuck()
    env = situs.Env(win=win, pids=lambda: {1})
    situs._cancel_dialog(env)
    assert win.closed


def test_a_student_press_result_is_taken_when_the_board_checks_out():
    w = World(win=FakeWin(shown=False), student=True)
    res = go(w)
    assert res["status"] == "accepted" and any("by you" in n for n in res["notes"])


def test_a_busy_altium_during_the_check_is_waited_for_not_failed():
    w = World(drc_busy=2)
    clock = {"t": 0.0}
    env = w.env()
    env.clock = lambda: clock["t"]
    env.sleep = lambda s: clock.__setitem__("t", clock["t"] + s)
    res = go_env(w, env)
    assert res["status"] == "accepted" and not w.restored
    assert any("waiting for Altium" in str(e.get("text")) for e in w.events)


def test_a_busy_altium_during_the_bad_net_check_is_waited_for_not_failed():
    w = World()
    clock = {"t": 0.0}
    env = w.env()
    env.clock = lambda: clock["t"]
    env.sleep = lambda s: clock.__setitem__("t", clock["t"] + s)
    state = {"n": 2}
    inner = env.bad_nets

    def bad(doc):
        if state["n"]:
            state["n"] -= 1
            raise bridge.BridgeError(bridge.BUSY)
        return inner(doc)
    env.bad_nets = bad
    res = go_env(w, env)
    assert res["status"] == "accepted"


def test_a_restore_that_fails_says_so_and_tells_the_student_to_close_without_saving():
    w = World(final_open=["N2"])                 # gate fails: the backup is to be put back
    clock = {"t": 0.0}
    env = w.env()
    env.clock = lambda: clock["t"]
    env.sleep = lambda s: clock.__setitem__("t", clock["t"] + s * 100)

    def boom(b):
        raise bridge.BridgeError(bridge.BUSY)
    env.restore = boom
    res = go_env(w, env)
    assert res["status"] == "kept_ours" and res["restored"] is False and res["needs_close"] is True
    assert "back as our router left it" not in res["summary"]
    assert "close the PcbDoc WITHOUT saving" in res["summary"] and "bk" in res["summary"]


def test_a_restore_that_waited_for_altium_and_worked_says_it_is_back():
    w = World(final_open=["N2"])
    clock = {"t": 0.0}
    env = w.env()
    env.clock = lambda: clock["t"]
    env.sleep = lambda s: clock.__setitem__("t", clock["t"] + s)
    real, state = env.restore, {"n": 2}

    def slow(b):
        if state["n"]:
            state["n"] -= 1
            raise bridge.BridgeError(bridge.BUSY)
        return real(b)
    env.restore = slow
    res = go_env(w, env)
    assert res["restored"] is True and "back as our router left it" in res["summary"]


def test_the_bridge_restore_raises_a_failed_revert_when_strict_and_still_puts_the_file_back(monkeypatch, tmp_path):
    bk = tmp_path / "bk"
    bk.mkdir()
    (bk / "b.PcbDoc").write_text("ours")
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_text("situs")

    def run(cmds, **kw):
        raise bridge.BridgeError(bridge.BUSY)
    monkeypatch.setattr(bridge, "run_commands", run)
    with pytest.raises(bridge.BridgeError):
        bridge._restore("p", pcb, bk, strict=True)
    assert pcb.read_text() == "ours"
    pcb.write_text("situs")
    assert bridge._restore("p", pcb, bk) is True             # the placement callers keep their old behaviour


def test_a_via_on_an_smd_pad_fails_the_gate_but_a_via_beside_it_or_one_that_was_there_before_does_not():
    base = board()
    on_pad = dict(base, vias=[{"net": "A", "x_mm": 0.1, "y_mm": 0.0, "dia_mm": 0.6}])
    beside = dict(base, vias=[{"net": "A", "x_mm": 3, "y_mm": 3, "dia_mm": 0.6}])
    assert len(situs.new_vias_in_smd_pads(on_pad, base)) == 1
    assert situs.new_vias_in_smd_pads(beside, base) == []
    assert situs.new_vias_in_smd_pads(on_pad, on_pad) == []
    why = situs.gate([], [], {}, [], situs.new_vias_in_smd_pads(on_pad, base))
    assert why and "on an SMD pad" in why[0] and "R1-1" in why[0]
    th = dict(base, pads=[dict(p, hole_mm=0.8) for p in base["pads"]], vias=on_pad["vias"])        # a through-hole pad is not an SMD pad
    assert situs.new_vias_in_smd_pads(th, base) == []


def test_the_run_restores_when_situs_left_a_via_on_an_smd_pad():
    base = board()
    after = dict(base, vias=[{"net": "A", "x_mm": 0.0, "y_mm": 0.0, "dia_mm": 0.6}])
    w = World(docs=[base, base, after, after, after])
    res = go(w)
    assert res["status"] == "kept_ours" and "on an SMD pad" in res["summary"] and w.restored


def _bridge_ready(monkeypatch, refusals=None):
    import readiness
    monkeypatch.setattr(bridge, "_linked", lambda p: "p.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: "b.PcbDoc")
    monkeypatch.setattr(bridge.project_mod, "layers", lambda p: 2)
    monkeypatch.setattr(bridge.project_mod, "plane_nets", lambda p: {})
    monkeypatch.setattr(readiness, "board_has_copper", lambda p: True)
    monkeypatch.setattr(bridge, "_open_nets_on_board", lambda *a: ["N1"])
    monkeypatch.setattr(bridge, "_no_rest_refusal", lambda p: {})
    monkeypatch.setattr(bridge, "_route_refusals", refusals or (lambda p: None))
    ran = []
    monkeypatch.setattr(situs, "run", lambda *a, **k: ran.append(1) or {"status": "accepted"})
    return ran


@pytest.mark.parametrize("exc", [bridge.Refusal("2 parts lie off the board. Nothing was changed."),
                                 bridge.Fixable("prereq.rules_not_imported", "Import the JLC rules first. Nothing was changed.")])
def test_our_routers_refusals_stop_the_situs_step_with_the_same_message(monkeypatch, exc):
    ran = _bridge_ready(monkeypatch)
    monkeypatch.setattr(bridge, "_rest_tried", lambda p, o: False)
    monkeypatch.setattr(bridge, "route_pcb", lambda p, keep_partial=False: (_ for _ in ()).throw(exc))
    with pytest.raises(type(exc)) as got:
        bridge.route_situs("x")
    assert str(got.value) == str(exc) and not ran


def test_the_refusals_are_checked_up_front_even_when_the_rip_up_already_ran(monkeypatch):
    def refuse(p):
        raise bridge.Refusal("2 parts lie off the board. Nothing was changed.")
    ran = _bridge_ready(monkeypatch, refuse)
    monkeypatch.setattr(bridge, "_rest_tried", lambda p, o: True)
    with pytest.raises(bridge.Refusal):
        bridge.route_situs("x")
    assert not ran


def test_a_route_that_failed_is_not_a_refusal_and_situs_goes_on(monkeypatch):
    _bridge_ready(monkeypatch)
    monkeypatch.setattr(bridge, "_rest_tried", lambda p, o: False)
    monkeypatch.setattr(bridge, "route_pcb", lambda p, keep_partial=False: (_ for _ in ()).throw(bridge.BridgeError("The route does not check out")))
    import altium.pcbdoc as pcbdoc

    def past(*a, **k):
        raise RuntimeError("past the refusal gate")
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", past)
    with pytest.raises(RuntimeError, match="past the refusal gate"):      # went on to Situs's own set-up: a failed route is not a refusal
        bridge.route_situs("x")


def test_a_restored_full_run_or_a_run_without_rest_has_not_tried_the_rip_up(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge.store, "pdir", lambda p: tmp_path)
    log = [{"op": "route-pcb", "failed": ["N1"], "open_nets": ["N1"], "rest": False, "restored": True, "keep_partial": False}]
    monkeypatch.setattr(bridge.store, "read_jsonl", lambda path: log)
    assert not bridge._rest_tried("x", ["N1"])                        # a full route that failed and was put back
    log[:] = [{"op": "route-pcb", "failed": ["N1"], "rest": False, "restored": False, "keep_partial": True}]
    assert not bridge._rest_tried("x", ["N1"])                        # no rest run at all
    log[:] = [{"op": "route-pcb", "failed": ["N1"], "open_nets": ["N1"], "rest": True, "restored": True}]
    assert not bridge._rest_tried("x", ["N1"])                        # the rest run itself was put back
    log[:] = [{"op": "route-pcb", "failed": ["N1"], "open_nets": ["N1"], "rest": True, "restored": False}]
    assert bridge._rest_tried("x", ["N1"])
