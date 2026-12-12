"""Lane J1/J2: a window of Altium's own (Sign In) that opens DURING a running script. The wait for the script's result looks for it, says so
with the between-step gate's words, offers Stop, does not count that time as a stall, and keeps waiting. A result that is lost is asked for
again once for a read-only step; any other step gives the one-step message as before."""
import threading
import time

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
    monkeypatch.setattr(bridge, "MODAL_PROBE_QUIET", 0.05)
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
    assert gate.said and set(gate.said) == {"Altium opened its Sign In window: sign in (or choose to work offline). I'll continue by myself when it closes."}
    assert gate.stops >= 2 and gate.cleared >= 1            # Stop is read while it waits; the line is taken away when the window closes
    assert bridge.sign_in_episodes() == 1                   # J2: one episode for a window that stays open, not one per look


def test_stop_ends_the_wait_for_the_window(world, modal):
    a = world(hang=True)
    gate = Gate()
    gate.stop_after = 3
    ts = [at(0.2, lambda: modal.update(open=True))]
    with pytest.raises(serve.StepStopped):
        go("altium.run_drc", gate)
    [t.join() for t in ts]
    assert gate.said and gate.cleared >= 1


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
