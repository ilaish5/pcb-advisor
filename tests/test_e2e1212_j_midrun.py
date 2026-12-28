"""Lane J1/J2: a window of Altium's own (Sign In) that opens DURING a running script. The wait for the script's result looks for it, says so
with the between-step gate's words, offers Stop, does not count that time as a stall, and keeps waiting. A result that is lost is asked for
again once for a read-only step; any other step gives the one-step message as before."""
import threading

import pytest

import serve
from altium import bridge
from test_bridge_resume import Altium, world  # noqa: F401  (the model of Altium and its fixture)


class Gate:
    def __init__(self):
        self.said, self.cleared, self.stops = [], 0, 0
        self.stop_after = None

    def stop(self):
        self.stops += 1
        if self.stop_after is not None and self.stops >= self.stop_after:
            raise serve.StepStopped()

    def say(self, text):
        self.said.append(text)

    def clear(self):
        self.cleared += 1


@pytest.fixture
def modal(monkeypatch, tmp_path):
    m = {"open": False}
    monkeypatch.setattr(bridge, "MODAL_PROBE_EVERY", 0.05)
    monkeypatch.setattr(bridge, "MODAL_PROBE_QUIET", 0.3)      # longer than the chatty tests' 0.1 s log interval
    monkeypatch.setattr(serve, "MODAL_WAIT_S", 0.01)
    monkeypatch.setattr(bridge, "SIGN_IN_SEEN", {"episodes": 0, "open": False, "loaded": True})
    monkeypatch.setattr(bridge, "_episodes_file", lambda: tmp_path / "episodes")
    monkeypatch.setattr(bridge, "_x2_windows", lambda: ([
        {"hwnd": 1, "title": "Altium", "cls": "X", "visible": True, "enabled": False, "owner": 0},
        {"hwnd": 2, "title": "Sign In", "cls": "H", "visible": True, "enabled": True, "owner": 0}] if m["open"] else []))
    return m


def at(secs, fn):
    t = threading.Timer(secs, fn)
    t.start()
    return t


def finish(a):
    (a.dir / "response.txt").write_text("START\nOK 0\nDONE\n")
    (a.dir / f"end-{a.runs[0]}.flag").write_text("x")


def go(key, gate, **kw):
    return serve._gated("p", bridge, key, lambda: bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60), gate)


def test_a_window_in_the_middle_of_a_script_is_waited_for_and_the_result_is_read(world, modal):
    a = world(hang=True)
    gate = Gate()
    ts = [at(0.3, lambda: modal.update(open=True)), at(2.0, lambda: modal.update(open=False)), at(2.3, lambda: finish(a))]
    log = go("altium.run_drc", gate)        # the window stays 1.7 s: longer than the 1 s stall limit, which must not count it
    [t.join() for t in ts]
    assert log and len(a.runs) == 1 and not a.stopped
    assert gate.said and set(gate.said) == {"Altium's Sign In window is open: sign in (or work offline) so Altium can finish this step."}
    assert gate.stops >= 2 and gate.cleared >= 1            # Stop is read while it waits; the line is taken away when the window closes
    assert bridge.sign_in_episodes() == 1                   # J2: one episode for a window that stays open, not one per look


def test_stop_during_a_running_script_is_a_request_not_a_raise(world, modal):
    a = world(hang=True)
    gate = Gate()
    gate.stop_after = 1                 # Stop was pressed before the window opened
    ts = [at(0.3, lambda: modal.update(open=True)), at(1.6, lambda: modal.update(open=False)), at(1.9, lambda: finish(a))]
    log = go("altium.run_drc", gate)    # the script goes on inside Altium: nothing is raised and nothing released
    [t.join() for t in ts]
    assert log and len(a.runs) == 1 and not a.stopped
    said = set(gate.said)           # the Sign In instruction stays, the stop note rides after it
    assert said == {"Altium's Sign In window is open: sign in (or work offline) so Altium can finish this step. Stop requested: I will stop right after this step."}
    with pytest.raises(serve.StepStopped):      # the run stops right after the script, before the next step
        gate.stop()     # what the run reads between two steps: the request is still there


def test_a_pending_stop_is_honoured_before_a_lost_step_is_run_again(world, modal):
    a = world(hang=1)
    gate = Gate()
    gate.stop_after = 1
    ts = [at(0.2, lambda: modal.update(open=True)), at(0.8, lambda: modal.update(open=False))]
    with pytest.raises(serve.StepStopped):
        go("altium.run_drc", gate)
    [t.join() for t in ts]
    assert len(a.runs) == 1


def test_a_window_that_is_not_sign_in_is_said_but_freezes_nothing(world, modal, monkeypatch):
    world(hang=True)
    gate = Gate()
    shown = {"on": False}
    monkeypatch.setattr(bridge, "_x2_windows", lambda: [
        {"hwnd": 1, "title": "Altium", "cls": "X", "visible": True, "enabled": False, "owner": 0},
        {"hwnd": 2, "title": "Compiling", "cls": "H", "visible": True, "enabled": True, "owner": 1}] if shown["on"] else [])
    ts = [at(0.3, lambda: shown.update(on=True))]       # it opens while the script runs (before a step it would be waited for)
    with pytest.raises(bridge.BridgeError, match="stopped in the middle of the script"):
        go("altium.place_pcb", gate)    # a progress dialog that never goes away does not make the run endless
    [t.join() for t in ts]
    assert gate.said and "Sign In" not in gate.said[0]
    assert gate.said[0] == "Altium has a window open (Compiling). If it is waiting for you, close it."      # no promise to continue by itself


def test_a_stop_pending_on_a_lost_write_step_names_the_half_done_step_not_nothing_ran(world, modal):
    a = world(hang=1)
    gate = Gate()
    gate.stop_after = 1
    ts = [at(0.2, lambda: modal.update(open=True)), at(0.8, lambda: modal.update(open=False))]
    with pytest.raises(bridge.BridgeError, match="stopped in the middle of the script"):     # not StepStopped ("nothing after it ran"): the step was cut
        go("outjob.generate", gate)
    [t.join() for t in ts]
    assert len(a.runs) == 1
    with pytest.raises(serve.StepStopped):      # the request is still there for the next step
        gate.stop()


def test_a_caller_without_a_gate_never_looks_for_a_window(world, modal, monkeypatch):
    world(hang=True)
    modal["open"] = True
    looked = []
    monkeypatch.setattr(bridge, "modal_now", lambda: looked.append(1) or "x")
    with pytest.raises(bridge.BridgeError):
        bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    assert not looked


def test_a_lost_result_of_a_read_only_step_is_asked_for_once_more(world, modal):
    a = world(hang=1)               # the first run starts and never ends; the second one runs through
    gate = Gate()
    ts = [at(0.2, lambda: modal.update(open=True)), at(0.8, lambda: modal.update(open=False))]
    log = go("altium.run_drc", gate)
    [t.join() for t in ts]
    assert log and len(a.runs) == 2


def test_a_lost_result_of_a_write_step_gives_the_one_step_message(world, modal):
    a = world(hang=1)
    gate = Gate()
    ts = [at(0.2, lambda: modal.update(open=True)), at(0.8, lambda: modal.update(open=False))]
    with pytest.raises(bridge.BridgeError, match="stopped in the middle of the script"):
        go("altium.place_pcb", gate)
    [t.join() for t in ts]
    assert len(a.runs) == 1


def test_without_a_window_the_stall_verdict_is_unchanged(world, modal):
    world(hang=True)
    gate = Gate()
    with pytest.raises(bridge.BridgeError, match="stopped in the middle of the script"):
        go("altium.place_pcb", gate)
    assert not gate.said


def test_chatty_script_still_gets_the_window_said_within_one_tick(world, modal):
    """L-probe: a script that logs every 0.1 s never goes quiet; the window is still looked for on every tick."""
    import time
    a = world(hang=True)
    gate = Gate()
    stop = threading.Event()
    seen = {}

    def chat():
        while not stop.is_set():
            with open(a.dir / "log.txt", "a") as f:
                f.write("step\n")
            stop.wait(0.1)

    def opened():
        seen["t"] = time.time()
        modal.update(open=True)

    def watch():
        while not stop.is_set():
            if gate.said and "t" in seen:
                seen["lag"] = time.time() - seen["t"]
                return
            time.sleep(0.01)
    th, w = threading.Thread(target=chat), threading.Thread(target=watch)
    th.start()
    w.start()
    ts = [at(0.3, opened), at(1.5, lambda: modal.update(open=False)), at(1.8, lambda: finish(a))]
    go("altium.run_drc", gate)
    stop.set()
    [t.join() for t in ts + [th, w]]
    assert gate.said and seen["lag"] < 0.5          # one probe tick is 0.05 s here; before the fix the chatty log hid it


def test_chatty_script_with_a_progress_window_of_its_own_is_not_called_blocked(world, modal, monkeypatch):
    """L review: while the script keeps logging, a window that is not Sign In (an Altium progress dialog during Place) does not hold it:
    nothing is said until the script goes quiet (MODAL_PROBE_QUIET); Sign In is said on every tick (the test above)."""
    monkeypatch.setattr(bridge, "_x2_windows", lambda: ([
        {"hwnd": 1, "title": "Altium", "cls": "X", "visible": True, "enabled": False, "owner": 0},
        {"hwnd": 2, "title": "Pouring polygons", "cls": "TProgressForm", "visible": True, "enabled": True, "owner": 1}] if modal["open"] else []))
    a = world(hang=True)
    gate = Gate()
    stop = threading.Event()

    def chat():
        while not stop.is_set():
            with open(a.dir / "log.txt", "a") as f:
                f.write("step\n")
            stop.wait(0.1)
    th = threading.Thread(target=chat)
    th.start()
    ts = [at(0.2, lambda: modal.update(open=True)), at(1.2, lambda: modal.update(open=False)), at(1.4, lambda: finish(a))]
    go("altium.run_drc", gate)
    stop.set()
    [t.join() for t in ts + [th]]
    assert not gate.said, gate.said                 # the run was fine: never "Altium has a window open that blocks it"


def test_e2e1211_n1_sign_in_line_clears_within_one_tick_when_a_progress_window_follows(world, modal, monkeypatch):
    """N1 (C16): Sign In closes and Altium's own progress dialog follows while the script keeps logging: the Sign In wait text is taken away
    within one probe tick (it used to stay while the progress window was open). It appears within one tick (the test above)."""
    host = {"x": {"hwnd": 1, "title": "Altium", "cls": "X", "visible": True, "enabled": False, "owner": 0}}
    wins = {
        "sign": [host["x"], {"hwnd": 2, "title": "Sign In", "cls": "H", "visible": True, "enabled": True, "owner": 0}],
        "prog": [host["x"], {"hwnd": 3, "title": "Pouring polygons", "cls": "TProgressForm", "visible": True, "enabled": True, "owner": 1}]}
    mode = {"m": ""}
    monkeypatch.setattr(bridge, "_x2_windows", lambda: wins.get(mode["m"], []))
    a = world(hang=True)
    gate = Gate()
    stop = threading.Event()
    snap = {}

    def chat():
        while not stop.is_set():
            with open(a.dir / "log.txt", "a") as f:
                f.write("step\n")
            stop.wait(0.1)

    def swap():
        mode["m"] = "prog"
        snap["said"], snap["cleared"] = len(gate.said), gate.cleared

    def later():
        snap["said2"], snap["cleared2"] = len(gate.said), gate.cleared
    th = threading.Thread(target=chat)
    th.start()
    ts = [at(0.2, lambda: mode.update(m="sign")), at(0.8, swap), at(1.3, later), at(1.6, lambda: mode.update(m="")), at(1.8, lambda: finish(a))]
    go("altium.run_drc", gate)
    stop.set()
    [t.join() for t in ts + [th]]
    assert snap["said"] > 0                                   # Sign In was said
    assert snap["cleared2"] > snap["cleared"]                 # and taken away after it closed
    assert snap["said2"] == snap["said"], gate.said[snap["said"]:]       # nothing of the progress window was said in its place
