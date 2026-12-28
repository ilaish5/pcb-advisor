"""The review fix round of the MCP port: what a refused or failed step may and may not still do in Altium."""
import pathlib
import time

import pytest

from altium import bridge, foreground

PAS = (pathlib.Path(bridge.__file__).parent / "bridge" / "AdvisorBridge.pas").read_text(encoding="ascii")


@pytest.fixture
def altium(monkeypatch, tmp_path):
    """A running Altium as far as the bridge can tell; nothing is really started. Returns what happened."""
    seen = {"popen": [], "preflight": [], "locked": []}
    held = []

    class Lock:
        def __enter__(self):
            held.append(1)
            return self

        def __exit__(self, *exc):
            held.pop()
            return False

    def preflight(strict=False, pause_context=True):
        seen["preflight"].append(strict)
        seen["locked"].append(bool(held))
        seen.setdefault("request_at_preflight", (tmp_path / "request.txt").exists())

    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    monkeypatch.setattr(bridge, "_ExchangeLock", Lock)
    monkeypatch.setattr(bridge, "_exe", lambda: "X2.EXE")
    monkeypatch.setattr(bridge, "stage_script", lambda: "s.PrjScr")
    monkeypatch.setattr(bridge, "_check_writes_allowed", lambda c: None)
    monkeypatch.setattr(bridge, "_running", lambda: True)
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {7})
    monkeypatch.setattr(bridge, "_hung_pids", lambda pids: set())
    monkeypatch.setattr(bridge, "_warn_near_limits", lambda pids: None)
    monkeypatch.setattr(bridge, "_note_altium", lambda *a: None)
    monkeypatch.setattr(bridge, "_dialog_boxes", lambda: [])
    monkeypatch.setattr(bridge, "preflight", preflight)
    monkeypatch.setattr(bridge.subprocess, "Popen", lambda *a, **k: seen["popen"].append(a))
    monkeypatch.setattr(bridge.runlog, "event", lambda *a, **k: None)
    seen["dir"] = tmp_path
    return seen


def test_a_busy_refusal_sends_nothing_leaves_no_request_and_cleans_nothing_up(altium, monkeypatch):
    def busy(commands, pids, limit):
        assert not (altium["dir"] / "request.txt").exists()       # nothing a queued RunScript could run
        raise bridge.BridgeError(bridge.BUSY)

    (altium["dir"] / "request.txt").write_text("left by a process that died")
    monkeypatch.setattr(bridge, "_wait_until_answering", busy)
    with pytest.raises(bridge.BridgeError, match="nothing was sent"):
        bridge.run_commands([("PING",)])
    assert not altium["popen"] and not altium["preflight"] and not (altium["dir"] / "request.txt").exists()


def test_the_request_is_written_after_the_check_and_cleanup_after_a_launch_is_locked(altium, monkeypatch):
    monkeypatch.setattr(bridge, "release_executor", lambda **kw: [])
    with pytest.raises(bridge.BridgeError):
        bridge.run_commands([("PING",)], start_timeout=0)
    assert altium["popen"] and altium["preflight"] == [True, False]       # strict before, the cleanup after
    assert altium["request_at_preflight"] is False and altium["locked"] == [True, True]
    assert not (altium["dir"] / "request.txt").exists()


def test_a_write_refused_before_the_lock_touches_nothing(altium, monkeypatch):
    def refuse(commands):
        raise bridge.BridgeError("writes are not allowed")

    monkeypatch.setattr(bridge, "_check_writes_allowed", refuse)
    with pytest.raises(bridge.BridgeError):
        bridge.run_commands([("PCBSAVE", "x")])
    assert not altium["preflight"] and not altium["popen"]


def test_altium_closed_while_waited_for_is_a_cold_start(altium, monkeypatch):
    open_ = [True]
    monkeypatch.setattr(bridge, "_running", lambda: open_[0])
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {7} if open_[0] else set())
    monkeypatch.setattr(bridge, "_wait_until_answering", lambda *a: open_.__setitem__(0, False))      # closed during the wait
    cold = []
    monkeypatch.setattr(bridge, "release_executor", lambda pause_context=True, final=True: cold.append(not pause_context) or [])
    with pytest.raises(bridge.BridgeError):
        bridge.run_commands([("PING",)], start_timeout=0)
    # a cold start is launched once and nothing is released into it (Stop / RunMacro are X2.EXE launches: live 16/12, a second Altium)
    assert not cold and bridge._RUN["cold"] and len(altium["popen"]) == 1


def _guard(front, given, **kw):
    return foreground.Guard(lambda: front[0], lambda hwnd: hwnd, lambda: {2}, given.append, poll=0.005, **kw).start()


def test_a_stopped_guard_leaves_the_students_click_into_altium_alone():
    front, given = [1], []
    g = _guard(front, given)
    g.stop()
    g.join(1)
    front[0] = 2
    time.sleep(0.05)
    assert not g.thread.is_alive() and not given


def test_a_grace_stop_still_gives_the_window_back_then_ends():
    front, given = [1], []
    g = _guard(front, given)
    g.stop(grace=0.5)
    front[0] = 2
    g.join(2)
    assert given and not g.thread.is_alive()


def test_a_new_launch_ends_the_guard_before_it(monkeypatch):
    monkeypatch.setattr(foreground.sys, "platform", "win32")
    monkeypatch.setattr(foreground, "_win32", lambda: (lambda: 1, lambda hwnd: hwnd, lambda hwnd: None))
    first = foreground.watch(lambda: {2})
    second = foreground.watch(lambda: {2})
    first.join(1)
    assert not first.thread.is_alive() and second.thread.is_alive()
    foreground.stop()
    second.join(1)
    assert not second.thread.is_alive()


def test_a_script_stop_arms_no_guard(monkeypatch):
    armed = []
    monkeypatch.setattr(bridge.foreground, "watch", armed.append)
    monkeypatch.setattr(bridge.subprocess, "Popen", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "_exe", lambda: "X2.EXE")
    bridge._editscript("Stop")
    assert not armed
    bridge._editscript("RunMacro")
    assert armed


def test_no_path_names_no_open_document():
    body = PAS[PAS.index("function OpenDocOf("):PAS.index("procedure SaveByPath(")]
    assert body.index("if (Want = '') then Exit;") < body.index("Client.GetDocumentByPath(")
    assert "if (Module.Documents[j] <> nil) then" in body


def test_the_stack_read_checks_for_nil():
    body = PAS[PAS.index("procedure PcbStackDiel("):PAS.index("procedure PcbStack(")]
    for check in ("if (It = nil) then", "if (L <> nil) then", "if (D <> nil) then"):
        assert check in body


def test_a_value_that_is_not_a_number_is_not_read(monkeypatch):
    lines = ["stackdiel Top|copper_mil=nan|type=2|height_mil=inf|er=nan", "stackdiel A|copper_mil=0.6|type=1|height_mil=41.929|er=4.6",
             "stackdiel B|copper_mil=0.6|type=2|height_mil=8.284|er=4.4", "stackdiel Bottom|copper_mil=1.6"]
    monkeypatch.setattr(bridge, "run_commands", lambda c, **kw: lines)
    found = bridge.stack_altium_check("p", "b")
    assert len(found) == 2 and all("not read" in f for f in found)
