"""Before a script is sent (item 7): the process list without tasklist, a hung Altium waited for and then refused with the one-click
close, and a warning (never a block) near the handle or memory limit."""
import os
import random
import sys

import pytest

from altium import bridge, winproc


@pytest.mark.skipif(sys.platform != "win32", reason="Toolhelp is Windows")
def test_the_snapshot_finds_this_python_and_nothing_made_up():
    assert os.getpid() in winproc.pids_by_name(os.path.basename(sys.executable).upper())
    assert winproc.pids_by_name(f"no-such-{random.SystemRandom().randrange(10 ** 9)}.exe") == set()
    r = winproc.resources(os.getpid())
    assert r and r["private_mb"] > 1 and r["ram_mb"] > r["private_mb"] and r["quota"] > 0


def test_the_bridge_asks_no_tasklist(monkeypatch):
    monkeypatch.setattr(bridge.subprocess, "run", lambda *a, **k: pytest.fail("a process was started to list processes"))
    monkeypatch.setattr(winproc, "pids_by_name", lambda name: {41, 42})
    assert bridge._x2_pids() == {41, 42} and bridge._running()
    monkeypatch.setattr(winproc, "pids_by_name", lambda name: (_ for _ in ()).throw(OSError("denied")))
    assert bridge._x2_pids() is None and not bridge._running()


def test_a_hung_altium_is_waited_for_and_then_goes_on(monkeypatch):
    answers = iter([{7}, {7}, set()])
    monkeypatch.setattr(bridge, "_hung_pids", lambda pids: next(answers))
    monkeypatch.setattr(bridge.time, "sleep", lambda s: None)
    bridge._wait_until_answering([("PING",)], {7}, limit=60)


def test_one_that_stays_hung_is_refused_with_nothing_sent_and_the_close_offered(monkeypatch):
    clock = iter(range(0, 10 ** 6, 25))
    offered = []
    monkeypatch.setattr(bridge.time, "time", lambda: next(clock))
    monkeypatch.setattr(bridge.time, "sleep", lambda s: None)
    monkeypatch.setattr(bridge, "_hung_pids", lambda pids: set(pids))
    monkeypatch.setattr(bridge, "_offer_close", offered.append)
    monkeypatch.setattr(bridge, "stuck_offer", lambda: {"pid": 7})
    with pytest.raises(bridge.BridgeError, match="nothing was sent") as err:
        bridge._wait_until_answering([("PING",)], {7}, limit=60)
    assert offered and err.value.close_offer == {"pid": 7}


@pytest.mark.parametrize("seen", [None, set()])
def test_hung_state_not_known_never_blocks(monkeypatch, seen):
    monkeypatch.setattr(bridge, "_hung_pids", lambda pids: seen)
    bridge._wait_until_answering([("PING",)], {7}, limit=0)


def test_limits_warn_and_say_it_once(monkeypatch):
    quota = 10000
    near = {"user_objects": quota - random.SystemRandom().randrange(1, winproc.USER_OBJECT_RESERVE), "quota": quota,
            "private_mb": 100, "ram_mb": 16000}
    big = dict(near, user_objects=500, private_mb=9000)
    assert "window-handle" in winproc.limit_warning(near) and "GB of memory" in winproc.limit_warning(big)
    assert winproc.limit_warning(dict(near, user_objects=500)) == "" and winproc.limit_warning(None) == ""
    monkeypatch.setattr(bridge, "PREFLIGHT_NOTES", [])
    monkeypatch.setattr(bridge.runlog, "event", lambda *a, **k: None)
    monkeypatch.setattr(winproc, "resources", lambda pid: near)
    bridge._warn_near_limits({7})
    near["user_objects"] += 1
    bridge._warn_near_limits({7})
    assert len(bridge.PREFLIGHT_NOTES) == 1
