"""Dead end 1: a stuck Altium that may hold the student's own work. The automatic guard still never closes it; the step note offers one
click, "Close Altium and retry" (after a plain warning that unsaved work is lost), which closes only the X2.EXE processes seen when the
guard refused, waits for them to exit and runs the step again. The Windows steps are modelled as in test_bridge_resume.py."""
import pytest

import serve
from altium import bridge
from test_bridge_resume import on_windows, world  # noqa: F401  (the fixtures: a modelled Altium, and Windows' answers)
from ui_source import ui_js

STUDENT = r"D:\Students\Dana\Board.PrjPcb"


@pytest.fixture
def events(monkeypatch):
    out = []
    monkeypatch.setattr(bridge.runlog, "event", lambda kind, **kw: out.append((kind, kw)))
    return out


@pytest.fixture
def kills(monkeypatch, world):
    """taskkill as Windows answers: the named processes are gone from the process list."""
    ran = []

    def run(cmd, *x, **k):
        ran.append(cmd)
        return type("R", (), {"stdout": "", "returncode": 0})()
    monkeypatch.setattr(bridge.subprocess, "run", run)
    return ran


@pytest.fixture
def procs(monkeypatch):
    """What Windows says about the processes: creation times (a pid reused later gets another one) and which main windows are hung."""
    st = {"created": {}, "hung": None}
    monkeypatch.setattr(bridge, "_proc_created", lambda pid: st["created"].get(pid, 1000 + pid))
    monkeypatch.setattr(bridge, "_hung_pids", lambda pids: None if st["hung"] is None else set(st["hung"]) & set(pids))
    return st


def _stuck_on_students_project(world, monkeypatch, titles=("Altium Designer - Board.PcbDoc *",)):
    a = world(hang=True, cold=True)
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: list(titles))
    with pytest.raises(bridge.BridgeError) as e:
        bridge.run_commands([("PROJECT", STUDENT), ("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    return a, e.value


def _taskkill(monkeypatch, a=None, alive=None):
    ran = []

    def run(cmd, *x, **k):
        ran.append(cmd)
        gone = {int(p) for p in cmd if str(p).isdigit()}
        if a is not None:
            a.pids.difference_update(gone)
        if alive is not None:
            alive.difference_update(gone)
        return type("R", (), {"stdout": "", "returncode": 0})()
    monkeypatch.setattr(bridge.subprocess, "run", run)
    return ran


def _offer(monkeypatch, pids):
    """The state of the world at the refusal of a run with these Altium instances: _offer_close reads it."""
    alive = set(pids)
    monkeypatch.setattr(bridge, "_x2_pids", lambda: set(alive))
    monkeypatch.setattr(bridge, "_x2_titles", lambda p: ["Altium Designer - X.PcbDoc *"])
    bridge._offer_close([])
    return alive


def test_the_refusal_offers_the_close_of_the_one_instance_and_closes_nothing_by_itself(world, monkeypatch, on_windows, procs, events):
    ran = _taskkill(monkeypatch)
    a, err = _stuck_on_students_project(world, monkeypatch)
    assert not ran, "the automatic path never closes the student's Altium"
    assert err.close_offer == {"pid": 100, "docs": ["Board.PcbDoc"], "docs_known": True}
    assert "did not close it" in str(err) and "unsaved" in str(err) and "Close Altium and retry" in str(err)
    assert "save and close it yourself" not in str(err), "never a hand fix without a button"
    assert bridge.stuck_offer() == err.close_offer


def test_the_click_kills_only_the_recorded_process_waits_for_it_and_logs_it(world, monkeypatch, on_windows, procs, events):
    a, err = _stuck_on_students_project(world, monkeypatch)
    ran = _taskkill(monkeypatch, a)
    other = 4242
    a.pids.add(other)                                   # an Altium that appeared after the refusal is not the stuck one: left alone
    res = bridge.close_stuck_altium(timeout=3)
    assert res["closed"] == [100] and res["docs"] == ["Board.PcbDoc"]
    assert len(ran) == 1 and ran[0][:2] == ["taskkill", "/F"] and "/IM" not in ran[0] and ran[0][-1] == "100"
    assert other in a.pids
    assert bridge._ALTIUM["pids"] == set() and bridge.stuck_offer() is None
    assert any(k == "altium-restart" and kw["done"] and kw["by"] == "student-click" and kw["docs"] == ["Board.PcbDoc"] for k, kw in events)


def test_two_instances_and_none_known_hung_offer_no_kill_and_name_the_windows(monkeypatch, procs, events):
    """The reviewer's probe: pids {111,222} used to be killed together. Now nothing is offered and nothing can be killed."""
    ran = _taskkill(monkeypatch)
    _offer(monkeypatch, {111, 222})
    assert bridge.stuck_offer() is None
    assert any("X2.EXE 111" in w for w in bridge._STUCK_OFFER["windows"]) and any("X2.EXE 222" in w for w in bridge._STUCK_OFFER["windows"])
    res = bridge.close_stuck_altium(timeout=1)
    assert res["closed"] == [] and not ran


def test_two_instances_with_one_hung_window_offer_only_that_one(monkeypatch, procs, events):
    procs["hung"] = {222}
    alive = _offer(monkeypatch, {111, 222})
    ran = _taskkill(monkeypatch, alive=alive)
    assert bridge.stuck_offer()["pid"] == 222
    assert bridge.close_stuck_altium(timeout=3)["closed"] == [222]
    assert [c[-1] for c in ran] == ["222"] and alive == {111}


def test_two_hung_windows_or_an_unreadable_creation_time_offer_nothing(monkeypatch, procs):
    procs["hung"] = {111, 222}
    _offer(monkeypatch, {111, 222})
    assert bridge.stuck_offer() is None
    procs["hung"] = None
    monkeypatch.setattr(bridge, "_proc_created", lambda pid: None)
    _offer(monkeypatch, {111})
    assert bridge.stuck_offer() is None, "a process that cannot be told apart again is never offered"


def test_the_refusal_text_for_several_instances_names_the_windows_and_has_no_button(world, monkeypatch, on_windows, procs):
    a = world(hang=True, cold=True)
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: ["Altium Designer - Board.PcbDoc *"])
    monkeypatch.setattr(bridge, "_x2_pids", lambda: set(a.pids) | {555})
    with pytest.raises(bridge.BridgeError) as e:
        bridge.run_commands([("PROJECT", STUDENT), ("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    assert e.value.close_offer is None
    assert "X2.EXE 555" in str(e.value) and "which of the open Altium windows" in str(e.value)


def test_a_stale_button_kills_nothing(monkeypatch, procs, events):
    """The reviewer's probe: the offer was cleared (a later run began) or never made, and the button is pressed anyway."""
    alive = _offer(monkeypatch, {111})
    ran = _taskkill(monkeypatch, alive=alive)
    bridge._STUCK_OFFER["pending"] = False
    assert bridge.stuck_offer() is None
    res = bridge.close_stuck_altium(timeout=1)
    assert res["closed"] == [] and not ran and alive == {111}


def test_an_expired_offer_kills_nothing(monkeypatch, procs, events):
    alive = _offer(monkeypatch, {111})
    ran = _taskkill(monkeypatch, alive=alive)
    bridge._STUCK_OFFER["ts"] -= bridge.OFFER_TTL + 1
    assert bridge.stuck_offer() is None
    res = bridge.close_stuck_altium(timeout=1)
    assert res["closed"] == [] and "expired" in res["note"] and not ran


def test_a_pid_reused_by_another_program_is_not_killed(monkeypatch, procs, events):
    alive = _offer(monkeypatch, {111})
    ran = _taskkill(monkeypatch, alive=alive)
    procs["created"][111] = 999999                      # same number, another process (another creation time)
    res = bridge.close_stuck_altium(timeout=1)
    assert res["closed"] == [] and not ran and "belongs to another program" in res["note"]


def test_an_altium_that_recovered_is_not_closed_and_the_student_is_told(monkeypatch, procs, events):
    procs["hung"] = {111}
    alive = _offer(monkeypatch, {111, 222})
    ran = _taskkill(monkeypatch, alive=alive)
    procs["hung"] = set()                               # it answers again at click time
    res = bridge.close_stuck_altium(timeout=1)
    assert res["closed"] == [] and "responding again" in res["note"] and not ran


def test_unreadable_titles_say_so_and_name_no_documents(monkeypatch, procs):
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {111})
    monkeypatch.setattr(bridge, "_x2_titles", lambda p: None)
    bridge._offer_close([STUDENT])
    o = bridge.stuck_offer()
    assert o["docs"] == [] and o["docs_known"] is False, "the commands' file names are not what is open now"


def test_a_process_that_will_not_exit_is_an_error_with_a_way_on_never_a_silent_retry(world, monkeypatch, on_windows, procs, events):
    _stuck_on_students_project(world, monkeypatch)
    monkeypatch.setattr(bridge.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "", "returncode": 0})())     # the process stays
    with pytest.raises(bridge.BridgeError, match="did not close within"):
        bridge.close_stuck_altium(timeout=1)
    assert bridge.stuck_offer() is not None, "the offer stays so the student can press it again"
    assert any(k == "altium-restart" and not kw["done"] and kw.get("by") == "student-click" for k, kw in events)


def test_nothing_recorded_or_already_gone_closes_nothing_and_the_step_goes_on(monkeypatch, procs, events):
    monkeypatch.setattr(bridge, "_STUCK_OFFER", {"pid": None, "created": None, "docs": [], "docs_known": False, "windows": [], "pending": False, "ts": 0.0})
    ran = []
    monkeypatch.setattr(bridge.subprocess, "run", lambda *a, **k: ran.append(a))
    assert bridge.close_stuck_altium()["closed"] == [] and not ran
    monkeypatch.setattr(bridge, "_STUCK_OFFER", {"pid": 77, "created": 1077, "docs": ["A.PcbDoc"], "docs_known": True, "windows": [], "pending": True, "ts": bridge.time.time()})
    monkeypatch.setattr(bridge, "_x2_pids", lambda: set())          # the stuck one is gone by itself: nothing to kill
    assert bridge.close_stuck_altium()["closed"] == [] and not ran


def test_an_unreadable_process_list_kills_nothing(monkeypatch, procs):
    monkeypatch.setattr(bridge, "_STUCK_OFFER", {"pid": 77, "created": 1077, "docs": [], "docs_known": True, "windows": [], "pending": True, "ts": bridge.time.time()})
    monkeypatch.setattr(bridge, "_x2_pids", lambda: None)
    ran = []
    monkeypatch.setattr(bridge.subprocess, "run", lambda *a, **k: ran.append(a))
    with pytest.raises(bridge.BridgeError, match="cannot tell which process is Altium"):
        bridge.close_stuck_altium()
    assert not ran


def test_an_altium_the_advisor_closed_for_copies_has_no_offer(world, monkeypatch, tmp_path, on_windows, kills):
    world(hang=True, cold=True)
    with pytest.raises(bridge.BridgeError) as e:
        bridge.run_commands([("PROJECT", str(tmp_path / "copy.PrjPcb")), ("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    assert e.value.close_offer is None and "I closed it" in str(e.value)


# ---- the server and the page

@pytest.fixture
def fake(monkeypatch):
    calls = []

    def place(p, replace=False):
        calls.append("place")
        if calls.count("place") == 1:
            err = bridge.BridgeError("Altium stopped in the middle of the script, after: x. Altium has stopped responding. I did not close it.")
            err.close_offer = {"pid": 100, "docs": ["Board.PcbDoc"], "docs_known": True}
            raise err
        return {"placed": ["R1"], "outline": [0, 0, 1, 1], "outline_created": False, "warnings": [], "backup": "", "problems": []}
    monkeypatch.setattr(bridge, "place_pcb", place)
    monkeypatch.setattr(bridge, "close_stuck_altium", lambda: calls.append("close") or {"closed": [100], "docs": ["Board.PcbDoc"], "note": ""})
    return calls


def test_the_step_answer_carries_the_offer_and_the_click_closes_then_runs_the_step_again(empty, fake):
    code, body, _ = serve.run_step_button(empty, None, "place", {})
    assert code == 400 and body["close_offer"] == {"pid": 100, "docs": ["Board.PcbDoc"], "docs_known": True} and "close" not in fake
    code, body, _ = serve.run_step_button(empty, None, "place", {"close_altium": True})
    assert code == 200 and fake == ["place", "close", "place"], "closed first, then the same step again"
    assert any("closed it at your request" in w and "unsaved" in w for w in body["warnings"])


def test_a_close_that_fails_says_why_keeps_the_offer_and_does_not_run_the_step(empty, fake, monkeypatch):
    def boom():
        raise bridge.BridgeError("Altium did not close within 20 seconds. Press Close Altium and retry again.")
    monkeypatch.setattr(bridge, "close_stuck_altium", boom)
    code, body, _ = serve.run_step_button(empty, None, "place", {"close_altium": True})
    assert code == 400 and "did not close" in body["error"] and "close_offer" in body and fake == []


def test_without_the_flag_nothing_is_ever_closed(empty, fake):
    serve.run_step_button(empty, None, "place", {"close_altium": False})
    serve.run_step_button(empty, None, "place", {"close_altium": "no"})
    assert "close" not in fake


def test_the_page_confirms_in_plain_words_then_calls_the_step_with_the_flag():
    js = ui_js()
    assert "altium-close-retry" in js and "Close Altium and retry" in js
    assert "Closing it loses any work in it that you have not saved" in js
    assert "close_altium: true" in js and "n.closeOffer" in js and "r.close_offer" in js
