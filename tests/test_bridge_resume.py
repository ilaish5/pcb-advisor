"""A script Altium left paused, resumed with RunMacro, and the files it leaves behind. A small model of Altium (real clock, short waits):
one executor that runs one script at a time, a RunScript that is queued while a run is paused (and raises an error box), RunMacro (F9)
that resumes the paused run, Stop, and the request.txt a run consumes. The bridge is the real one.

What must hold: a request runs at most ONCE; the answer read is this request's own (never the old run's response.txt / end flag);
RunMacro is sent only with evidence of a pause and at most twice per call; a sign-in box on a cold start is not a pause."""
import os
import threading
import time

import pytest

from altium import bridge

_REAL_SLEEP = time.sleep          # the fixture caps time.sleep (the same module object as bridge.time): the fake executor keeps real time


class Altium:
    def __init__(self, tmp_path, monkeypatch, paused=False, late=0.0, resume_ends=True, stuck=False, ok_lets_go=False, cold=False, box=None,
                 extra_x2=0, launcher_s=None, slow=0.0, hang=False, box_title="Error", box_once=False, boot=0.0,
                 windowless=False, linger=False):
        self.dir, self.cmds, self.runs, self.queue = tmp_path, [], [], []
        # the processes of X2.EXE: the one that runs (none on a cold start); a RunScript launch adds `extra_x2` that stay alive, or that exit
        # after launcher_s seconds (the launcher that hands its request to the running Altium); slow: the script logs for that long before
        # its end; hang: it starts, logs once and never ends
        self.pids, self.extra_x2, self.launcher_s, self.slow, self.hang = (set() if cold else {100}), extra_x2, launcher_s, slow, hang
        self.killed, self.stopped = [], False
        # windowless: the extra processes show no window (a launcher that waits to hand over, not an Altium); linger: every launch into the
        # running Altium stays alive, windowless, until it is ended (live 21/12: the first launch of a run waited for a busy Altium)
        self.windowless, self.linger, self.ended, self.lingering = windowless, linger, [], set()
        # boot: a cold start takes that long before it runs scripts; any X2.EXE launched meanwhile finds no instance to hand over to and
        # stays alive as a second Altium (the hypothesis of the live 16/12 failure)
        self.boot, self.booting_until = boot, 0.0
        self.box_title, self.box_once = box_title, box_once
        self.paused, self.box, self.late, self.resume_ends, self.stuck, self.ok_lets_go = paused, (paused if box is None else box), late, resume_ends, stuck, ok_lets_go
        self.timers = []
        if paused:
            (tmp_path / "start-old.flag").write_text("x")
        monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
        monkeypatch.setattr(bridge, "_server", True)
        monkeypatch.setattr(bridge, "_exe", lambda: "x2.exe")
        monkeypatch.setattr(bridge, "stage_script", lambda: "x.PrjScr")
        monkeypatch.setattr(bridge, "_running", lambda: not cold)
        monkeypatch.setattr(bridge, "_x2_pids", lambda: set(self.pids))
        self.other_windows = bridge._x2_windows      # a test's own windows (a Sign In) stay: this fake only adds its processes' main windows
        monkeypatch.setattr(bridge, "_x2_windows", self.windows)
        monkeypatch.setattr(bridge, "_dialog_boxes", self.boxes)
        monkeypatch.setattr(bridge, "_script_state", self.state)
        monkeypatch.setattr(bridge, "_post_enter", self.enter)
        monkeypatch.setattr(bridge.subprocess, "Popen", self.popen)
        real_sleep = time.sleep
        monkeypatch.setattr(bridge.time, "sleep", lambda s: real_sleep(min(s, 0.1)))
        monkeypatch.setattr(bridge, "RESUME_WAIT", 1.2)
        monkeypatch.setattr(bridge, "ALIVE_WAIT", 0.8)
        monkeypatch.setattr(bridge, "DIALOG_LOG", [])
        monkeypatch.setattr(bridge, "PREFLIGHT_NOTES", [])
        monkeypatch.setattr(bridge.macro_budget, "depth", 0)

    # ---- what Altium shows
    def windows(self):
        """A visible main window for every extra process, unless they are windowless (or lingering launchers); the Altium that runs adds
        nothing, so a test's own windows decide what it shows."""
        own = [{"hwnd": pid, "pid": pid, "title": "Altium Designer", "cls": "TDocumentForm", "visible": True, "enabled": True, "owner": 0}
                for pid in self.pids if pid != 100 and not (self.windowless or pid in self.lingering)]
        return [w for w in self.other_windows() if w.get("pid") is None or w.get("pid") not in self.pids] + own

    def boxes(self):
        return [{"hwnd": 1, "cls": "TMessageForm", "line": f"[TMessageForm] {self.box_title}: OK", "ok_only": True}] if self.box else []

    def state(self):
        return {"boxes": [b["line"] for b in self.boxes()], "foreign": [], "windows": []}

    def enter(self, hwnd):
        self.box = self.stuck                          # a stuck executor raises its box again
        if self.paused and self.ok_lets_go:
            self.later(0.15, lambda: (self.dir / "log.txt").write_text("old step\n"))
            self.later(0.45, self.end_old)

    # ---- the executor
    def later(self, secs, fn):
        t = threading.Timer(secs, fn)
        t.start()
        self.timers.append(t)

    def end_old(self):
        (self.dir / "response.txt").write_text("START\nOK 0\nDONE\n")        # the OLD run's answer
        (self.dir / "log.txt").write_text("old log\n")
        (self.dir / "end-old.flag").write_text("x")
        self.paused = False

    def execute(self):
        if self.slow or (self.hang and len(self.runs) < int(self.hang)):       # hang=N: the first N runs start, log once and never end
            self.slow_run()
            return
        while self.queue:
            self.queue.pop(0)
            req = self.dir / "request.txt"
            if not req.is_file():
                continue                                # a RunScript that finds no request does nothing
            lines = req.read_bytes().decode("ascii").splitlines()
            req.unlink()
            tok = lines[0].split("\t")[1]
            self.runs.append(tok)
            (self.dir / f"start-{tok}.flag").write_text("x")
            (self.dir / "response.txt").write_text("START\nOK 0\nDONE\n")
            (self.dir / "log.txt").write_text(f"ours {tok}\n")
            (self.dir / f"end-{tok}.flag").write_text("x")

    def slow_run(self):
        self.queue.clear()
        req = self.dir / "request.txt"
        tok = req.read_bytes().decode("ascii").splitlines()[0].split("\t")[1]
        req.unlink()
        self.runs.append(tok)
        (self.dir / f"start-{tok}.flag").write_text("x")
        (self.dir / "log.txt").write_text("step 0\n")
        if not self.slow:
            return
        if self.slow < 0:                      # logs for ever, until Stop
            def tick(i=1):
                if not self.stopped:
                    (self.dir / "log.txt").write_text(f"step {i}\n")
                    self.later(0.15, lambda: tick(i + 1))
            tick()
            return
        steps = int(self.slow / 0.15)

        def put(path, text):               # atomic: a reader never sees the file between the truncate and the write
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(text)
            os.replace(tmp, path)

        def sequence():                    # ONE thread, so a late timer on a loaded machine cannot put the end before a step
            for i in range(1, steps + 1):
                _REAL_SLEEP(0.15)
                put(self.dir / "log.txt", f"step {i}\n")
            _REAL_SLEEP(0.1)
            put(self.dir / "response.txt", "START\nOK 0\nDONE\n")
            put(self.dir / f"end-{tok}.flag", "x")
        self.later(0.0, sequence)

    def popen(self, cmd, *a, **k):
        self.cmds.append(cmd)
        proc = None
        if self.pids and time.time() < self.booting_until:
            pid = 300 + len(self.pids)
            self.pids.add(pid)                          # a launch into an Altium that is still starting: a second Altium
            return type("Proc", (), {"pid": pid, "poll": lambda s: None})()
        if "RunScript" in cmd and self.boot and not self.pids:
            self.pids.add(100)
            self.booting_until = time.time() + self.boot
            self.queue.append("run")
            self.later(self.boot, self.execute)         # the first launch's RunScript runs once Altium is up
            return type("Proc", (), {"pid": 100, "poll": lambda s: None})()
        if "RunScript" in cmd:
            self.queue.append("run")
            cold = not self.pids
            if cold:
                self.pids.add(100)                      # a cold start: the Altium that starts is the launcher
            lpid = 100 if cold else 999                 # a launch into a running Altium: its process hands over and exits at once
            for i in range(self.extra_x2):
                pid = 200 + len(self.pids)
                self.pids.add(pid)
                lpid = pid if (i == 0 and not cold) else lpid         # the first extra process IS the launcher that stays
                if self.launcher_s is not None:
                    self.later(self.launcher_s, lambda pid=pid: self.pids.discard(pid))
            if self.linger and not cold:
                lpid = 500 + self.sent("RunScript")
                self.pids.add(lpid)
                self.lingering.add(lpid)
            proc = type("Proc", (), {"pid": lpid, "poll": lambda s, a=self, p=lpid: None if p in a.pids else 0,
                                     "terminate": lambda s, a=self, p=lpid: (a.pids.discard(p), a.ended.append(p))})()
            if self.paused or self.stuck:
                self.box = not (self.box_once and self.sent("RunScript") > 1)       # the executor is busy: an error box, nothing starts
            else:
                self.execute()
        elif "RunMacro" in cmd:
            if self.paused and self.resume_ends and not self.stuck:
                self.end_old()
                self.later(self.late, self.execute) if self.late else self.execute()
        elif "Stop" in cmd:
            self.paused = False
            self.stopped = True
            self.queue.clear()
        return proc

    def sent(self, word):
        return sum(1 for c in self.cmds if word in c)

    def done(self):
        for t in self.timers:
            t.join()


@pytest.fixture
def world(tmp_path, monkeypatch):
    made = []

    def make(**kw):
        a = Altium(tmp_path, monkeypatch, **kw)
        made.append(a)
        return a
    yield make
    for a in made:
        a.done()


def run(**kw):
    return bridge.run_commands([("PING",)], start_timeout=0.5, **kw)


def test_a_paused_run_resumed_by_runmacro_does_not_leave_a_false_done_and_the_request_runs_once(world):
    """Attempt 1 raises the error box and queues; RunMacro resumes the old run, which writes ITS OWN response.txt (DONE) and end flag. The
    answer taken is this request's, and the queued RunScript plus the second attempt run the request once, not twice."""
    a = world(paused=True, box=False)      # nothing is open before the request is sent: the box comes with the first RunScript
    log = run()
    assert len(a.runs) == 1, "the request ran exactly once"
    assert log == [f"ours {a.runs[0]}"], "the log read is this run's, not the old run's"
    assert a.sent("RunMacro") == 1 and a.sent("Stop") == 0


def test_a_start_that_comes_late_after_the_resume_is_not_started_twice(world):
    a = world(paused=True, box=False, late=0.6)
    log = run()
    assert len(a.runs) == 1 and log == [f"ours {a.runs[0]}"]
    a.done()
    a.queue.append("run")
    a.execute()
    assert len(a.runs) == 1, "a RunScript that arrives after the request was consumed does nothing"


def test_a_request_that_never_started_is_taken_back_so_a_late_runscript_cannot_run_it(world):
    a = world(stuck=True, paused=True, resume_ends=False)
    with pytest.raises(bridge.BridgeError, match="Altium cannot run scripts right now"):
        run()
    assert not (a.dir / "request.txt").exists()
    a.queue.append("run")
    a.execute()
    assert a.runs == []


def test_runmacro_is_sent_at_most_twice_for_one_call(world):
    a = world(stuck=True, paused=True, resume_ends=False)
    with pytest.raises(bridge.BridgeError):
        run()
    assert a.sent("RunMacro") <= 2
    assert a.sent("Stop") >= 1, "Stop is the last resort"


def test_the_budget_holds_for_a_whole_block_with_its_cleanup_call(world):
    a = world(stuck=True, paused=True, resume_ends=False)
    with bridge.macro_budget():
        for _ in range(2):
            with pytest.raises(bridge.BridgeError):
                run()
    assert a.sent("RunMacro") <= 2, "two failing calls inside one block still send two RunMacro in all"


def test_an_ok_box_that_lets_the_run_go_on_gets_no_runmacro_and_no_stop(world):
    """The OK alone released it: a log line shows the run is alive, so F9 would run the ACTIVE script document."""
    a = world(paused=True, ok_lets_go=True)
    log = run()
    assert a.sent("RunMacro") == 0 and a.sent("Stop") == 0
    assert len(a.runs) == 1 and log == [f"ours {a.runs[0]}"]


def test_a_sign_in_box_on_a_cold_start_is_not_a_paused_script(world):
    a = world(paused=False, cold=True, stuck=True)
    a.box = True
    with pytest.raises(bridge.BridgeError) as err:
        bridge.run_commands([("PING",)], start_timeout=0.1)
    assert a.sent("RunMacro") == 0, "no RunMacro without evidence of a pause"
    msg = str(err.value)
    assert "sign in" in msg and "F9" not in msg and "paused" not in msg


def test_the_f9_text_is_only_for_a_real_pause(world):
    world(stuck=True, paused=True, resume_ends=False)
    with pytest.raises(bridge.BridgeError) as err:
        run()
    assert "F9" in str(err.value)


def test_the_preflight_resumes_with_runmacro_not_stop_first(world):
    a = world(paused=True)
    rec = bridge.preflight(strict=True)
    assert rec and a.sent("RunMacro") == 1 and a.sent("Stop") == 0


def test_flags_of_an_old_run_are_never_taken_for_ours(world, tmp_path):
    a = world()
    (tmp_path / "end-old.flag").write_text("x")
    (tmp_path / "start.flag").write_text("x")           # the old fixed names are ignored too
    (tmp_path / "end.flag").write_text("x")
    log = run()
    assert log == [f"ours {a.runs[0]}"] and len(a.runs) == 1
    assert not (tmp_path / "end.flag").exists() and not (tmp_path / "start.flag").exists()


def test_the_run_in_progress_reads_the_token_flags(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    assert bridge.run_in_progress() is False
    (tmp_path / "request.txt").write_text("x")
    assert bridge.run_in_progress() is True
    (tmp_path / "request.txt").unlink()
    (tmp_path / "start-a.flag").write_text("x")
    assert bridge.run_in_progress() is True
    (tmp_path / "end-a.flag").write_text("x")
    assert bridge.run_in_progress() is False


def test_the_script_consumes_the_request_and_names_its_flags_with_the_token():
    import pathlib
    pas = (pathlib.Path(bridge.__file__).parent / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8", errors="replace")
    assert "DeleteFile(Dir + 'request.txt')" in pas and "FlagName('start')" in pas and "FlagName('end')" in pas
    assert "if (not FileExists(Dir + 'request.txt')) then Exit;" in pas, "a late RunScript finds no request: nothing runs, no error"
    assert pas.index("FileExists(Dir + 'request.txt')") < pas.index("Req.LoadFromFile(Dir + 'request.txt')")


def test_the_layer_stack_makes_every_check_before_its_first_change():
    """Every refusal that can be known comes before InsertInStackBelow: the layer count (exactly 2, which leaves room for the two inner
    layers of at most 32), the first inner layer. The second layer exists only once the first is in, so its nil check stays after."""
    import pathlib
    pas = (pathlib.Path(bridge.__file__).parent / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8", errors="replace")
    body = pas[pas.index("procedure PcbStack"):pas.index("procedure DispatchStep")]
    first = body.index("InsertInStackBelow(Top, M1)")
    for check in ("only a 2 layer board gets its inner layers added", "ERR the board has no top or bottom layer in its stack",
                  "ERR the stack has no free signal layer for the first inner layer", "if (M1 = nil) then"):
        assert body.index(check) < first, check
    assert "no room for two more" not in body, "a check that can never fire is not kept"
    assert body.count("InsertInStackBelow(") == 2 and body.index("if (M2 = nil) then") > first
    assert "already inserted in the open board" in body


def test_after_a_failed_cold_start_the_cleanup_preflight_has_no_evidence_of_a_pause(world, monkeypatch):
    """A sign-in box on a cold start: the start failed, Altium is running by then, and the cleanup must not RunMacro on it."""
    a = world(cold=True, stuck=True)
    a.box = True
    seen = {"n": 0}

    def running():
        seen["n"] += 1
        return seen["n"] > 1                  # not running at the start (cold), running by the time the failure is cleaned up
    monkeypatch.setattr(bridge, "_running", running)
    with pytest.raises(bridge.BridgeError):
        bridge.run_commands([("PING",)], start_timeout=0.1)
    assert a.sent("RunMacro") == 0


def test_only_the_newest_start_flag_counts_for_a_run_in_progress(tmp_path, monkeypatch):
    import os
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    old, new = tmp_path / "start-old.flag", tmp_path / "start-new.flag"
    old.write_text("x")
    os.utime(old, (time.time() - 60, time.time() - 60))
    assert bridge.run_in_progress() is True                 # the only run, no end
    new.write_text("x")
    (tmp_path / "end-new.flag").write_text("x")
    assert bridge.run_in_progress() is False, "an older run that never ended is dead"


# ------------------------------------------------------------------ a second Altium, a long run, the last resort

def test_a_launch_that_leaves_a_second_altium_alive_is_a_failure_even_when_the_run_ended_well(world):
    """The model's run starts and answers DONE, as it would in the Altium that took the request. The extra process is what fails it:
    nothing it answered is taken for a pass."""
    a = world(extra_x2=1)
    with pytest.raises(bridge.BridgeError, match="second Altium"):
        run(stall_timeout=1)
    assert a.runs, "the model did answer: the failure is the process, not the answer"
    assert bridge.run_in_progress() is False


def test_a_launcher_that_hands_over_and_exits_is_not_a_second_altium(world):
    a = world(extra_x2=1, launcher_s=0.2)
    assert run() == [f"ours {a.runs[0]}"]


def test_a_new_x2_that_is_not_the_launcher_fails_at_once_and_never_removes_the_flag_of_a_script_that_runs(world):
    a = world(extra_x2=2, launcher_s=0.2)          # the launcher exits, but a second new process stays
    with pytest.raises(bridge.BridgeError, match="second Altium"):
        run(stall_timeout=1)
    assert a.runs


def test_when_the_process_list_cannot_be_read_the_second_altium_check_is_skipped_not_failed(world, monkeypatch):
    a = world(extra_x2=1)
    monkeypatch.setattr(bridge, "_x2_pids", lambda: None)
    assert run(stall_timeout=1) == [f"ours {a.runs[0]}"]


def test_a_cold_start_may_start_one_altium_and_not_two(world):
    a = world(cold=True)
    assert run(), "one new X2.EXE is the Altium that was started"
    b = world(cold=True, extra_x2=1)
    with pytest.raises(bridge.BridgeError, match="second Altium"):
        run()
    assert len(b.pids) == 2
    assert a.runs


def test_a_script_that_keeps_logging_is_never_cut_off_by_the_total_timeout_and_the_log_is_never_opened_while_it_runs(world, monkeypatch):
    """No race with a clock: the runaway cap is made unreachable (LONG_RUN_FACTOR), the script logs for 1.5 s against a total_timeout of
    0.2 s (7x), and it must end by itself. The progress line comes from the log's stat only: log.txt is opened only after the end."""
    a = world(slow=1.5)
    monkeypatch.setattr(bridge, "LONG_RUN_FACTOR", 10_000)
    monkeypatch.setattr(bridge, "PROGRESS_EVERY", 0.3)
    opened = []
    real_read = bridge._read
    monkeypatch.setattr(bridge, "_read", lambda p: (opened.append(a.dir.joinpath('end-' + a.runs[0] + '.flag').exists())
                                                     if str(p).endswith('log.txt') and a.runs else None) or real_read(p))
    seen = []
    with bridge.progress_to(seen.append):
        log = bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=0.2)
    assert log and log[-1].startswith("step ") and a.runs
    assert len(seen) >= 2 and all(s["text"].startswith("Altium is working") for s in seen), seen
    assert opened and all(opened), "log.txt was opened while the script was still running"


def test_a_runaway_that_logs_for_ever_is_stopped_at_the_cap_and_not_left_running(world, monkeypatch):
    a = world(slow=-1)
    monkeypatch.setattr(bridge, "LONG_RUN_FACTOR", 3)
    with pytest.raises(bridge.BridgeError, match="Altium stopped in the middle of the script"):
        bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=30, total_timeout=0.3)      # the cap: 0.9 s of a log that never stops
    assert a.stopped, "the run was stopped, not left going"


def test_a_script_that_stops_logging_is_stopped_at_the_stall_and_the_error_says_where(world):
    world(hang=True)
    with pytest.raises(bridge.BridgeError, match="Altium stopped in the middle of the script, after: step 0"):
        bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)


@pytest.fixture(autouse=True)
def _fresh_ownership(monkeypatch):
    monkeypatch.setattr(bridge, "_ALTIUM", {"pids": set(), "copies_only": False, "names": set()})


@pytest.fixture
def on_windows(monkeypatch, tmp_path):
    """The last resort is a Windows step (taskkill, window titles): the tests say what Windows would answer, so they run anywhere."""
    monkeypatch.setattr(bridge, "_windows", lambda: True)
    monkeypatch.setattr(bridge, "altium_base", lambda: tmp_path / "OwnerAltium")      # the owner's projects folder: not the machine's real one
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: [])
    monkeypatch.setattr(bridge, "_script_state", lambda: {"boxes": [], "foreign": [], "windows": []})


def test_the_last_resort_closes_a_stuck_altium_that_the_advisor_started_for_copies_and_says_so_in_one_line(world, monkeypatch, tmp_path, on_windows):
    a = world(hang=True, cold=True)          # the advisor started this Altium (no X2.EXE before the launch) and gave it only copies
    ran = []
    monkeypatch.setattr(bridge.subprocess, "run", lambda cmd, *x, **k: ran.append(cmd) or type("R", (), {"stdout": "", "returncode": 0})())
    events = []
    monkeypatch.setattr(bridge.runlog, "event", lambda kind, **kw: events.append((kind, kw)))
    with pytest.raises(bridge.BridgeError) as e:
        bridge.run_commands([("PROJECT", str(tmp_path / "copy.PrjPcb")), ("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    kills = [c for c in ran if c[0] == "taskkill"]
    assert kills and all("/IM" not in c and "/PID" in c for c in kills), "by the process id the advisor recorded, never by image name"
    assert "I closed it (only copies were open)" in str(e.value) and str(e.value).count("\n") == 0
    assert any(k == "altium-restart" and kw["done"] for k, kw in events), "logged"
    assert a.runs


def test_the_last_resort_leaves_altium_alone_when_the_student_s_own_project_may_be_open(world, monkeypatch, on_windows):
    world(hang=True, cold=True)
    ran = []
    monkeypatch.setattr(bridge.subprocess, "run", lambda cmd, *x, **k: ran.append(cmd) or type("R", (), {"stdout": "", "returncode": 0})())
    events = []
    monkeypatch.setattr(bridge.runlog, "event", lambda kind, **kw: events.append((kind, kw)))
    with pytest.raises(bridge.BridgeError) as e:
        bridge.run_commands([("PROJECT", r"D:\Students\Dana\Board.PrjPcb"), ("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    assert not [c for c in ran if c[0] == "taskkill"] and "closed it" not in str(e.value)
    assert "did not close it" in str(e.value) and "unsaved work" in str(e.value) and str(e.value).count("\n") == 0
    assert any(k == "altium-restart" and not kw["done"] for k, kw in events), "the refusal is logged as well"


def test_the_last_resort_never_closes_an_altium_the_student_started_even_when_the_batch_names_only_copies(world, monkeypatch, tmp_path, on_windows):
    """capabilities() sends FPBATCH/SAVELIB on a %TEMP% library inside the student's live Altium: the paths are copies, the Altium is not ours."""
    world(hang=True)                                   # Altium was running before the launch: the student's
    ran = []
    monkeypatch.setattr(bridge.subprocess, "run", lambda cmd, *x, **k: ran.append(cmd) or type("R", (), {"stdout": "", "returncode": 0})())
    with pytest.raises(bridge.BridgeError) as e:
        bridge.run_commands([("FPBATCH", str(tmp_path / "scratch.PcbLib"))], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    assert not [c for c in ran if c[0] == "taskkill"] and "may hold your own unsaved work" in str(e.value)


def test_an_advisor_started_altium_that_was_ever_given_a_project_of_the_student_is_never_closed(monkeypatch, tmp_path, on_windows):
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {100})
    copy, mine = [("PROJECT", str(tmp_path / "c.PrjPcb"))], [("PROJECT", r"D:\Students\Dana\Board.PrjPcb")]
    bridge._note_altium(copy, True, set(), {100})
    assert bridge._restart_allowed(copy) is True
    bridge._note_altium(mine, False, {100})
    assert bridge._restart_allowed(copy) is False, "one batch with the student's project and the Altium is the student's from then on"
    bridge._note_altium(copy, True, set(), {100})
    bridge._note_altium(copy, False, {100, 300})          # another Altium is running as well
    assert bridge._restart_allowed(copy) is False
    bridge._note_altium(copy, True, {55}, {100})          # an Altium was running before this start: not known to be ours
    assert bridge._restart_allowed(copy) is False


def test_the_last_resort_needs_a_start_flag_older_than_the_stall_limit_and_a_silent_log(tmp_path, monkeypatch, on_windows):
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    monkeypatch.setattr(bridge, "_RUN", {"token": "t", "cold": False, "evidence": False})
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {100})
    monkeypatch.setattr(bridge, "_ALTIUM", {"pids": {100}, "copies_only": True, "names": {"copy.prjpcb"}})
    ran = []
    monkeypatch.setattr(bridge.subprocess, "run", lambda cmd, *x, **k: ran.append(cmd) or type("R", (), {"stdout": "", "returncode": 0})())
    cmds = [("PROJECT", str(tmp_path / "copy.PrjPcb"))]
    assert bridge._restart_stuck(cmds, 60, time.time() - 100) == "", "no start flag: nothing is stuck"
    (tmp_path / "start-t.flag").write_text("x")
    assert bridge._restart_stuck(cmds, 60, time.time() - 100) == "", "a fresh start flag"
    import os
    os.utime(tmp_path / "start-t.flag", (time.time() - 100, time.time() - 100))
    assert bridge._restart_stuck(cmds, 60, time.time() - 5) == "", "the log moved a moment ago: it is alive"
    assert not ran
    assert "closed it" in bridge._restart_stuck(cmds, 60, time.time() - 100) and ran
    assert ["taskkill", "/F", "/PID", "100"] in ran


def test_an_advisor_started_altium_the_student_has_opened_their_own_work_in_is_the_students_and_is_never_closed(monkeypatch, tmp_path, on_windows):
    """The advisor started it for the capabilities probe on a %TEMP% copy; then the student opened their own project in it."""
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {100})
    copy = [("FPBATCH", str(tmp_path / "scratch.PcbLib"))]
    bridge._note_altium(copy, True, set(), {100})
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: ["Altium Designer - scratch.PcbLib"])
    assert bridge._restart_allowed(copy) is True, "only its own copy is open"
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: ["Altium Designer - scratch.PcbLib", "Altium Designer - Dana Board.PrjPcb"])
    assert bridge._restart_allowed(copy) is False, "a document that is none of the copies"
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: ["Altium Designer - scratch.PcbLib"])
    monkeypatch.setattr(bridge, "_script_state", lambda: {"boxes": [], "foreign": ["[TMessageForm] Save changes?"], "windows": []})
    assert bridge._restart_allowed(copy) is False, "a question box is open: there is unsaved work"
    monkeypatch.setattr(bridge, "_script_state", lambda: {"boxes": [], "foreign": [], "windows": []})
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: None)
    assert bridge._restart_allowed(copy) is False, "what it holds cannot be read: unknown is a no"


def test_a_window_title_is_read_for_its_exact_document_names_not_matched_by_a_piece_of_a_name(monkeypatch, tmp_path, on_windows):
    assert bridge._title_docs("Altium Designer (26.8) - Dana Board.PrjPcb - [Board.PcbDoc *]") == ["Dana Board.PrjPcb", "Board.PcbDoc"]
    assert bridge._title_docs(r"C:\Temp\x\scratch.PcbLib - Altium") == [r"C:\Temp\x\scratch.PcbLib"]
    assert bridge._title_docs("Altium Designer - Preferences") == []
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {100})
    copy = [("PROJECT", str(tmp_path / "caps.PrjPcb"))]          # a short name: a piece of many other names
    bridge._note_altium(copy, True, set(), {100})
    for title, ok in (("Altium Designer - caps.PrjPcb", True), ("caps.prjpcb - Altium Designer (26.8)", True),
                      ("Altium Designer - Dana capsule.PrjPcb", False), ("Altium Designer - Dana caps.PrjPcb.bak.PcbDoc", False),
                      ("Altium Designer - scaps.PrjPcb", False), ("Altium Designer - caps.PrjPcb: 3 warnings", False)):
        monkeypatch.setattr(bridge, "_x2_titles", lambda pids, t=title: [t])
        assert bridge._restart_allowed(copy) is ok, title


def test_a_copy_with_the_same_name_as_a_project_of_the_owner_cannot_be_told_from_it_by_its_window_and_is_never_closed(monkeypatch, tmp_path, on_windows):
    monkeypatch.setattr(bridge, "_x2_pids", lambda: {100})
    (tmp_path / "copies").mkdir()
    monkeypatch.setattr(bridge, "_safe_roots", lambda: [tmp_path / "copies"])        # the owner's folder lies outside the folder of copies
    copy = [("PROJECT", str(tmp_path / "copies" / "Board.PrjPcb"))]
    bridge._note_altium(copy, True, set(), {100})
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: ["Altium Designer - Board.PrjPcb"])
    assert bridge._restart_allowed(copy) is True, "no other Board.PrjPcb exists: the window is the copy"
    (tmp_path / "OwnerAltium" / "Dana").mkdir(parents=True)
    (tmp_path / "OwnerAltium" / "Dana" / "Board.PrjPcb").write_text("owner")
    assert bridge._restart_allowed(copy) is False, "the owner has a Board.PrjPcb too: the title cannot say which one is open"
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: [str(tmp_path / "copies" / "Board.PrjPcb") + " - Altium Designer"])
    assert bridge._restart_allowed(copy) is True, "a title with the path says it is the copy"
    monkeypatch.setattr(bridge, "_x2_titles", lambda pids: [r"D:\Dana\Board.PrjPcb - Altium Designer"])
    assert bridge._restart_allowed(copy) is False, "a title with the path of a project outside the copies"


def test_an_altium_the_student_opens_between_the_check_and_the_kill_is_never_killed(monkeypatch, tmp_path, on_windows):
    """The process list is read again right before taskkill: only the recorded pids are closed, whatever is running by then."""
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    monkeypatch.setattr(bridge, "_RUN", {"token": "t", "cold": False, "evidence": False})
    monkeypatch.setattr(bridge, "_ALTIUM", {"pids": {100}, "copies_only": True, "names": {"copy.prjpcb"}})
    (tmp_path / "start-t.flag").write_text("x")
    import os
    os.utime(tmp_path / "start-t.flag", (time.time() - 100, time.time() - 100))
    ran = []
    monkeypatch.setattr(bridge.subprocess, "run", lambda cmd, *x, **k: ran.append(cmd) or type("R", (), {"stdout": "", "returncode": 0})())
    cmds = [("PROJECT", str(tmp_path / "copy.PrjPcb"))]
    lists = iter([{100}, {100, 300}])             # the check sees ours only; by the kill the student has started an Altium of their own
    monkeypatch.setattr(bridge, "_x2_pids", lambda: next(lists))
    assert "closed it" in bridge._restart_stuck(cmds, 60, time.time() - 100)
    assert ran == [["taskkill", "/F", "/PID", "100"]], ran
    ran.clear()
    monkeypatch.setattr(bridge, "_ALTIUM", {"pids": {100}, "copies_only": True, "names": {"copy.prjpcb"}})
    lists = iter([{100}, {300}])                  # ours is gone by the kill, theirs is running: nothing is closed
    monkeypatch.setattr(bridge, "_x2_pids", lambda: next(lists))
    assert bridge._restart_stuck(cmds, 60, time.time() - 100) == "" and not ran


def test_an_unreadable_process_list_is_said_in_the_run_log_and_to_the_student_not_skipped_silently(world, monkeypatch):
    world()
    monkeypatch.setattr(bridge, "_x2_pids", lambda: None)
    events = []
    monkeypatch.setattr(bridge.runlog, "event", lambda kind, **kw: events.append((kind, kw)))
    bridge.PREFLIGHT_NOTES.clear()
    bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)
    assert any(k == "x2-process-list" and kw["readable"] is False for k, kw in events)
    assert any("could not read the list of running programs" in n for _p, n in bridge.PREFLIGHT_NOTES)


def test_a_log_that_still_moves_is_not_read_and_the_error_never_passes_it_off_as_the_last_step(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    log = tmp_path / "log.txt"
    log.write_text("step 1\nstep 2\n")
    assert bridge._log_when_still() == ["step 1", "step 2"]
    monkeypatch.setattr(bridge.time, "sleep", lambda s: log.write_text("step 1\nstep 2\nstep 3 half wri"))      # it moved while we looked
    assert bridge._log_when_still() is None


# ------------------------------------------------------------------ the ERC cleanup after a stall: the request DID reach Altium

from test_erc_report import proj  # noqa: E402,F401  (the fixture: a project folder with a sheet and a board)


def test_after_a_stall_the_erc_cleanup_still_runs_because_the_request_reached_altium(world, proj, monkeypatch, tmp_path):
    """The real stall path: the OutJob batch starts, stops logging, and the bridge gives up on it (its start flag is taken away: a run we
    gave up on is not 'in progress'). That is NOT 'nothing reached Altium': the OutJob may be in the open project, so the cleanup call
    (LIBRELEASE and the marks) is sent, and only then the folder goes."""
    a = world(hang=1)
    monkeypatch.setattr(bridge, "_restart_stuck", lambda *x: "")      # no real taskkill from a test
    monkeypatch.setattr(bridge, "unsaved_documents", lambda prj: [])
    real = bridge.run_commands
    sent = []

    def quick(cmds, *x, **k):
        sent.append([c[0] for c in cmds])
        return real(cmds, start_timeout=0.5, stall_timeout=1, total_timeout=60)
    monkeypatch.setattr(bridge, "run_commands", quick)
    monkeypatch.setattr(bridge, "SETTLE_QUIET", 0.3)
    with pytest.raises(bridge.BridgeError, match="stopped in the middle"):
        bridge._erc_check(proj, tmp_path / "k.html")
    assert len(a.runs) == 2 and sent[1][:2] == ["PROJECT", "LIBRELEASE"], sent
    assert "UNMARK" in sent[1] and bridge.request_reached() is True
    assert not (proj.parent / bridge.ERC_DIR).exists(), "the cleanup ran, then the folder went"


def test_a_request_that_never_reached_altium_is_not_reached(world):
    world(stuck=True)
    with pytest.raises(bridge.BridgeError):
        run()
    assert bridge.request_reached() is False


def test_a_run_that_an_ok_let_go_on_is_waited_for_before_the_work_folder_goes(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    monkeypatch.setattr(bridge, "_RUN", {"token": "t", "cold": False, "evidence": False, "reached": True})
    monkeypatch.setattr(bridge, "SETTLE_QUIET", 1.0)
    sent = []
    monkeypatch.setattr(bridge, "_editscript", lambda c: sent.append(c))
    monkeypatch.setattr(bridge, "_close_dialogs", lambda *a, **k: [])
    real_sleep = time.sleep
    monkeypatch.setattr(bridge.time, "sleep", lambda s: real_sleep(min(s, 0.1)))
    log = tmp_path / "log.txt"
    log.write_text("0\n")
    timers = [threading.Timer(0.2 * i, lambda i=i: log.write_text(f"{i}\n")) for i in range(1, 6)]
    timers.append(threading.Timer(1.3, lambda: (tmp_path / "end-t.flag").write_text("x")))
    for t in timers:
        t.start()
    assert bridge.settle_failed_run() is True, "it moved and ended by itself"
    assert sent == [], "neither stopped nor resumed: it was working"
    for t in timers:
        t.join()
    (tmp_path / "end-t.flag").unlink()
    # one that was moving and then stops moving is stopped, not waited for ever
    log.write_text("x\n")
    assert bridge.settle_failed_run() is False and sent == ["Stop"]
    # one that was quiet already (the release stopped it) is not stopped a second time
    sent.clear()
    os_time = time.time() - 30
    import os
    os.utime(log, (os_time, os_time))
    assert bridge.settle_failed_run() is False and sent == []


# ------------------------------------------------------------------ what counts as evidence of a pause

def test_a_licence_warning_on_a_warm_altium_is_not_a_paused_script_and_gets_no_runmacro(world):
    """An OK-only box that is not the script's Error box (a licence warning) is closed, but it is no evidence of a pause: RunMacro would
    run the active script document and raise a new error box."""
    a = world(box=True, box_title="Warning")
    assert run() == [f"ours {a.runs[0]}"]
    assert a.sent("RunMacro") == 0
    assert bridge._RUN["evidence"] is False


def test_a_script_error_box_is_evidence_of_a_pause(world):
    a = world(paused=True, box=True)
    run()
    assert a.sent("RunMacro") == 1 and bridge._RUN["evidence"] is True


def test_the_evidence_is_the_whole_calls_history_not_the_last_release(world):
    """The first release sees the Error box (evidence), the second sees nothing; the run still does not start. The error must say that a
    script error blocked it (BLOCKED), as the first release proved, not 'Altium did not start' (what the last release alone would say)."""
    world(paused=True, box=False, resume_ends=False, box_once=True)
    with pytest.raises(bridge.BridgeError, match="a script error or a dialog box was blocking it"):
        run()
    assert bridge._RUN["evidence"] is True


def test_a_slow_cold_start_is_launched_once_and_is_never_a_second_altium(world):
    """Live 16/12: Altium closed, a start slower than the first wait. Nothing more is launched into it (no Stop, no second RunScript), so
    one X2.EXE stays one, and the first launch's RunScript runs the request once Altium is up."""
    a = world(cold=True, boot=1.0)
    log = bridge.run_commands([("PING",)], start_timeout=0.1)          # each wait is 0.8 s: the start comes in the second one
    assert log == [f"ours {a.runs[0]}"] and len(a.runs) == 1
    assert a.sent("RunScript") == 1 and a.sent("EditScript") == 0 and a.pids == {100}


def test_a_cold_start_slower_than_both_waits_says_so_and_launches_nothing_more(world):
    a = world(cold=True, boot=5.0)
    with pytest.raises(bridge.BridgeError, match="Altium is still starting") as err:
        bridge.run_commands([("PING",)], start_timeout=0.1)
    assert "second Altium" not in str(err.value) and a.sent("RunScript") == 1 and a.sent("EditScript") == 0 and a.pids == {100}
    assert not (a.dir / "request.txt").exists()       # taken back: the late RunScript finds nothing to run


# ------------------------------------------------------------------ live 21/12: a launch that waits is not a second Altium

def test_a_launcher_that_stays_alive_with_no_window_is_ended_and_the_run_passes(world):
    """The run answered in the open Altium; its launch did not exit and has no window. Nothing to close for the student: ours is ended."""
    a = world(extra_x2=1, windowless=True)
    assert run(stall_timeout=1) == [f"ours {a.runs[0]}"]
    assert a.ended, "the launch of ours that stayed alive is ended"


def test_the_first_launch_that_waited_for_a_busy_altium_is_not_a_second_altium(world):
    """Live 21/12: the first RunScript of a run waits for a paused executor and stays alive; the release frees Altium and the second
    launch runs the request. The waiting first launch is ended, the run passes, and no 'close the extra Altium window' is said."""
    a = world(paused=True, box=False, linger=True)
    log = run()
    assert len(a.runs) == 1 and log == [f"ours {a.runs[0]}"]
    assert a.ended, "the launches that waited are ended, not left to hand a request over later"


def test_a_new_process_with_its_own_window_is_still_a_second_altium(world):
    world(extra_x2=1)
    with pytest.raises(bridge.BridgeError, match="second Altium.*close the extra Altium window"):
        run(stall_timeout=1)
