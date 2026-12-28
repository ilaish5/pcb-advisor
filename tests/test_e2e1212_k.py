"""Batch K (live run 12/12, batch J): Sign In seen by a multi-script step (Place) is waited for like by Check board (K1); the run line shows Stop
while it waits (K2); the silent wait looks for the window every tick (K3); Reload the board reopens the same document (K4)."""
import json
import pathlib
import re
import shutil
import subprocess
import time

import pytest

import serve
from altium import bridge
from test_bridge_resume import Altium, world  # noqa: F401
from test_chat_turns import call, server  # noqa: F401
from test_e2e1212_j_midrun import Gate, at, finish, go, modal  # noqa: F401

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def two_scripts():
    """A step of several scripts, like Place: a check, then the write. Returns (fn, calls)."""
    calls = []

    def fn():
        calls.append(bridge.run_commands([("PCBCHECK",)], start_timeout=0.5, stall_timeout=2, total_timeout=60))
        calls.append(bridge.run_commands([("PLACE",)], start_timeout=0.5, stall_timeout=2, total_timeout=60))
        return calls
    return fn, calls


# ---- K1: the window opens BETWEEN two scripts of one step
def test_k1_a_window_between_two_scripts_of_a_step_is_waited_for_not_given_up(world, modal, monkeypatch):
    a = world()
    gate = Gate()
    fn, calls = two_scripts()
    first = bridge.run_commands

    def after_first(*args, **kw):
        out = first(*args, **kw)
        if len(calls) == 0:
            modal["open"] = True                      # Sign In opens by itself after the first script, before the second is launched
            at(0.6, lambda: modal.update(open=False))
        return out
    monkeypatch.setattr(bridge, "run_commands", after_first)
    res = serve._gated("p", bridge, "altium.place_pcb", fn, gate)
    assert len(res) == 2 and len(a.runs) == 2             # both scripts ran: the run went on by itself when the window closed
    assert any("I'll continue by myself when it closes" in t for t in gate.said)      # the line said what it waits for
    assert gate.stops >= 1 and gate.cleared >= 1           # Stop is read while it waits; the line is cleared afterwards


def _place_world(tmp_path, monkeypatch, modal):
    """The real place_on with Altium's transport mocked: every run_commands goes through the same hold + refusal a real launch goes through."""
    import altium.pcbdoc as pcbdoc
    from altium import layout
    lib = tmp_path / "L.PcbLib"
    lib.write_bytes(b"x")
    pcb = tmp_path / "B.PcbDoc"
    pcb.write_bytes(b"pcb")
    fp = {"name": "FP", "pads": [{"x": 0, "y": 0, "xsize": 40, "ysize": 40, "rotation": 0, "name": "1"}], "extent": {}}
    monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": [fp]})
    monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: None)
    state = {"box": (1000, 1000, 7000, 5000), "parts": 0, "cmds": [], "drawn": [], "calls": 0}
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: {"pads": [1], "tracks": state["drawn"]})
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])

    def transport(cmds, **kw):
        bridge.hold_for_modal()           # what _run_commands does before it launches
        bridge.check_no_modal()
        state["calls"] += 1
        log = []
        for c in cmds:
            state["cmds"].append(c[0])
            if c[0] == "OUTLINE":
                state["box"] = tuple(round(float(v) / 0.0254) for v in c[2:6])
            if c[0] == "OUTLINEDRAW" and not state["drawn"]:
                x0, y0, x1, y1 = (float(v) for v in c[2:6])
                state["drawn"] = [dict(layer=57, x1_mm=a, y1_mm=b, x2_mm=cc, y2_mm=d, in_component=False)
                                  for a, b, cc, d in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0))]
            if c[0] == "PLACEFP":
                state["parts"] += 1
            if c[0] == "PCBCHECK":
                log.append("pcbcheck rect=1 objects=%d parts=%d tracks=0 outline_pts=4 box_mil=%d,%d,%d,%d" % ((state["parts"], state["parts"]) + state["box"]))
        if state["calls"] == 1:           # Sign In opens right after the first script (the check) and is closed a moment later
            modal["open"] = True
            at(0.4, lambda: modal.update(open=False))
        return log
    monkeypatch.setattr(bridge, "run_commands", transport)
    parts = [{"ref": "R1", "footprint": "FP", "lib_ref": "R", "pins": []}]
    return state, lambda: bridge.place_on(tmp_path / "P.PrjPcb", pcb, lib, parts, size=(30, 25))


def test_k1_stop_while_sign_in_holds_place_between_two_scripts_finishes_the_step_then_stops(modal, tmp_path, monkeypatch):
    """D1: Stop is only a request while the run holds for Sign In inside a step. The step is not cut (no half-placed words, no REVERT); the
    run stops at the next step boundary (the gate's own Stop read)."""
    state, place = _place_world(tmp_path, monkeypatch, modal)
    gate = Gate()
    gate.stop_after = 1                       # Stop was pressed: every read of it raises, as the run's own check does
    res = serve._gated("p", bridge, "altium.place_pcb", place, gate)
    assert res["placed"] == ["R1"] and res["problems"] == []          # the step completed
    assert "REVERT" not in state["cmds"] and state["calls"] == 3      # check, place (+ save), check again: nothing cut, nothing undone
    assert any("Sign In" in t and t.endswith(bridge.STOP_REQUESTED) and "I'll continue by myself when it closes" in t for t in gate.said)
    assert bridge.STOP_REQUESTED == "Stop requested: I will stop right after this step."
    with pytest.raises(serve.StepStopped):      # ... and the run stops before its next step
        gate.stop()


def test_k1_a_window_that_stays_open_is_not_ended_by_stop_inside_a_step(modal, tmp_path, monkeypatch):
    """The hold inside a step never raises Stop: only closing the window (or the request taking effect at the boundary) ends it."""
    gate = Gate()
    gate.stop_after = 1
    modal["open"] = True
    at(0.3, lambda: modal.update(open=False))
    serve._modal_wait("p", bridge, gate, soft=True)       # returns when the window closes; without soft it would raise StepStopped at once
    with pytest.raises(serve.StepStopped):
        modal["open"] = True
        serve._modal_wait("p", bridge, gate)


def test_k1_a_caller_without_a_gate_is_still_refused_at_once(world, modal):
    world()
    modal["open"] = True
    with pytest.raises(bridge.BridgeError, match="Sign In"):
        bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=1, total_timeout=60)


def test_k1_every_button_run_goes_through_the_one_gate():
    src = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert "bridge.mid_run_gate(gate.stop, lambda said: gate.say(_modal_text(said, True)), gate.clear, hold)" in src
    run = src[src.index("def _run_step("):src.index("def _uses_altium(")]
    assert "_gated(project, bridge, _STEP_KEY[step], the_step)" in run     # draw, place, route, rules, outputs, drc, erc: the same call
    assert "bridge.place_pcb(project" in run and run.count("_modal_wait(") == 0     # no second copy of the wait in the step runner


# ---- K2: Stop is on the run line while it waits for a window
def _fn(text, name):
    i = text.index(f"function {name}(")
    return text[i:text.index("\n}\n", i) + 3]


def test_k2_stop_is_drawn_on_a_one_step_run_while_it_waits_for_a_window():
    stop = _fn(PREV, "pvStopBtn")
    assert "pvRun.waiting" in stop and "PV_NOSTOP" in stop and "This step cannot be cut short" in PREV       # the dead-button rule keeps its line, except while waiting
    poll = PREV[PREV.index("function pvPollStart("):PREV.index("function pvPollStop(") if "function pvPollStop(" in PREV else None]
    assert "r.waiting" in poll                                                        # the poll redraws when the wait starts or ends


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_k2_rendered_stop_button_while_waiting(tmp_path):
    script = (
        "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\n"
        "globalThis.addEventListener = () => {}; globalThis.document = {addEventListener() {}};\n"
        + (REPO / "ui" / "js" / "kit.js").read_text(encoding="utf-8") + "\n"
        "let pvStopping = false, pvRun = null, pvBusy = '';\n" + PREV[PREV.index("const PV_NOSTOP"):PREV.index(";\n", PREV.index("const PV_NOSTOP")) + 2] + _fn(PREV, "pvStopBtn") + "\n"
        "const out = {};\n"
        "pvRun = {running: true, steps: [{label: 'Checking the board', state: 'running'}]};\n"
        "out.quiet = pvStopBtn();\n"
        "pvRun.waiting = 'Altium is showing its Sign In window';\n"
        "out.waiting = pvStopBtn();\n"
        "console.log(JSON.stringify(out));")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert ">Stop<" not in out["quiet"] and "cannot be cut short" in out["quiet"]
    assert ">Stop<" in out["waiting"] and "altium-step-stop" in out["waiting"]


# ---- K3: the silent wait looks for the window every tick (mock clock)
class FakeTime:
    def __init__(self, hook):
        self.now, self.hook = 1000.0, hook

    def time(self):
        return self.now

    def sleep(self, s):
        self.now += s
        self.hook(self.now - 1000.0)

    def __getattr__(self, name):
        return getattr(time, name)


def test_k3_sign_in_replaces_no_news_within_one_tick(world, monkeypatch, tmp_path):
    a = world(hang=True)
    modal = {"open": False}         # the real probe constants (the `modal` fixture of batch J shortens them)
    monkeypatch.setattr(bridge, "SIGN_IN_SEEN", {"episodes": 0, "open": False, "loaded": True})
    monkeypatch.setattr(bridge, "_episodes_file", lambda: tmp_path / "episodes")
    monkeypatch.setattr(bridge, "_x2_windows", lambda: ([
        {"hwnd": 1, "title": "Altium", "cls": "X", "visible": True, "enabled": False, "owner": 0},
        {"hwnd": 2, "title": "Sign In", "cls": "H", "visible": True, "enabled": True, "owner": 0}] if modal["open"] else []))
    said, lines = [], []
    gate = Gate()
    gate.say = lambda t: said.append((clock.now - 1000.0, t))

    def hook(t):
        modal["open"] = 5.2 <= t < 30.0           # Sign In opens 5.2 s into the silence
        if t >= 31.0 and not (a.dir / f"end-{a.runs[0]}.flag").exists():
            (a.dir / "response.txt").write_text("START\nOK 0\nDONE\n")
            (a.dir / f"end-{a.runs[0]}.flag").write_text("x")
    clock = FakeTime(hook)
    monkeypatch.setattr(bridge, "time", clock)
    with bridge.progress_to(lambda info: lines.append((clock.now - 1000.0, info.get("text", "")))):
        with bridge.mid_run_gate(gate.stop, gate.say, gate.clear):
            bridge.run_commands([("PING",)], start_timeout=0.5, stall_timeout=60, total_timeout=600)
    first = said[0][0]
    assert first - 5.2 <= bridge.PROGRESS_EVERY, f"the Sign In text came {first - 5.2:.1f} s after the window opened"
    assert not [t for (at_, t) in lines if "no news" in t and at_ > first]      # after the window was seen, no "no news" line again


# ---- K4: Reload the board from disk leaves the document open
def _pas():
    return (REPO / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas").read_text(encoding="ascii")


def test_k4_the_reload_script_closes_without_saving_then_opens_the_same_file_and_says_so():
    pas = _pas()
    body = pas[pas.index("procedure ReopenDoc("):]
    body = body[:body.index("\nend;") + 5]
    assert body.index("CloseDocByPath(Path)") < body.index("Client.OpenDocument(Kind, Path)")      # closed (CloseDocByPath: SetModified(False), no save), then opened
    assert "D.Focus" in body and "Log('reopened ' + Path)" in body and "FileExists(Path)" in body    # in front again; the log line says so; a missing file is refused, not "reopened"
    assert re.search(r"Cmd = 'REOPEN'\) then ReopenDoc\(Field\(Line, 1\), Field\(Line, 2\)\)", pas)
    close = pas[pas.index("procedure CloseDocByPath("):pas.index("procedure ReopenDoc(")]
    assert "D.SetModified(False)" in close and "Client.CloseDocument(D)" in close and "DoFileSave" not in close      # the close it uses drops unsaved changes
    assert "REOPEN" not in bridge.READ_ONLY                                                          # it changes Altium: only the server may send it


def test_k4_reload_board_sends_reopen_not_a_bare_close(monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: calls.append(cmds) or [])
    monkeypatch.setattr(bridge, "_linked", lambda p: "PRJ")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: "BOARD.PcbDoc")
    assert bridge.reload_board("proj") is True
    assert calls == [[("PROJECT", "PRJ"), ("REOPEN", "BOARD.PcbDoc", "PCB")]] and not any(c[0] == "REVERT" for c in calls[0])


def test_k4_the_server_answer_says_the_board_is_open_again(empty, server, monkeypatch):
    monkeypatch.setattr(bridge, "reload_board", lambda project, kind="board": True)
    code, body = call(server, "POST", "/api/altium/reload-board", empty, {})[:2]
    assert code == 200 and body["ok"] is True and body["reopened"] is True and "open in Altium again" in body["message"]
    assert "board" in body["message"]


def test_k4_the_words_of_the_offer_say_the_file_is_opened_again():
    assert "opens the same file again" in bridge._discard_words("placed")
    assert "r.message" in PREV[PREV.index("onAct('altium-reload-board'"):PREV.index("onAct('altium-close-retry'")]


# ---- round 2
def test_d6_every_button_route_goes_through_gated():
    src = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    for route, call in (("/api/library/build", "bridge.build_library("), ("/api/altium/outline-resize", "bridge.resize_outline(")):
        i = src.index(f'if path == "{route}"')
        seg = src[i:src.index("\n        if path ==", i + 10)]
        if "resize_board(" in seg:      # the endpoint calls the shared function that holds the gate
            seg = src[src.index("def resize_board("):src.index("def run_step_button(")]
        assert call in seg and "_gated(" in seg and seg.index("_gated(") < seg.index(call), route     # the call is inside the gate's lambda
    run = src[src.index("def _run_step("):src.index("def _uses_altium(")]
    assert "_gated(project, bridge, _STEP_KEY[step], the_step)" in run


def test_d2_the_waiting_line_is_cleared_when_the_end_flag_comes_before_the_window_closes(world, modal):
    a = world(hang=True)
    gate = Gate()
    ts = [at(0.2, lambda: modal.update(open=True)), at(0.7, lambda: finish(a))]       # the window is still open when the script ends
    log = go("altium.run_drc", gate)
    [t.join() for t in ts]
    assert log and gate.said and gate.cleared >= 1


def test_d2_run_end_drops_a_stale_waiting_line():
    with serve.RUNS_LOCK:
        serve.STEP_RUNS["p"] = {"running": True, "steps": [], "waiting": "Altium opened its Sign In window", "progress": {}}
    serve._run_end("p")
    assert "waiting" not in serve.STEP_RUNS["p"] and serve.STEP_RUNS["p"]["running"] is False
    serve.STEP_RUNS.pop("p", None)


def test_d3_a_window_right_after_the_launch_is_waited_for_not_a_start_timeout(world, modal, monkeypatch):
    a = world()
    real = a.execute
    a.execute = lambda: a.later(1.0, real)            # Altium starts the script only a second after the launch ...
    orig = bridge.subprocess.Popen

    def launch(cmd, *x, **k):
        if "RunScript" in cmd and not modal["open"]:
            modal["open"] = True                      # ... because Sign In opened with it
            at(0.8, lambda: modal.update(open=False))
        return orig(cmd, *x, **k)
    monkeypatch.setattr(bridge.subprocess, "Popen", launch)
    gate = Gate()
    log = go("altium.run_drc", gate)                  # start_timeout is 0.5 s: only a wait that does not count the window gets there
    assert log and len(a.runs) == 1
    assert any("I'll continue by myself when it closes" in t for t in gate.said)


def test_d4_d5_the_reopen_script_checks_the_close_and_takes_a_file_that_is_not_on_disk_as_nothing_to_reopen():
    pas = _pas()
    body = pas[pas.index("procedure ReopenDoc("):]
    body = body[:body.index("\nend;") + 5]
    assert body.index("CloseDocByPath(Path)") < body.index("ERR could not close") < body.index("FileExists(Path)") < body.index("Client.OpenDocument")
    assert "OpenDocOf(Path) <> nil" in body                       # still open after the close: refused, never "reopened"
    missing = body[body.index("FileExists(Path)"):body.index("Client.OpenDocument")]
    assert "Log('nothing to reopen" in missing and "ERR" not in missing     # no file, nothing open: success


def test_d5_the_server_says_plainly_what_to_do_when_altium_would_not_close_the_document(empty, server, monkeypatch):
    def refuse(cmds, **kw):
        raise bridge.BridgeError("Altium refused a step: could not close C:\\Work\\My Board.PcbDoc (last step: closed x)")
    monkeypatch.setattr(bridge, "run_commands", refuse)
    monkeypatch.setattr(bridge, "_linked", lambda p: "PRJ")
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: "C:\\Work\\My Board.PcbDoc")
    code, body = call(server, "POST", "/api/altium/reload-board", empty, {})[:2]
    assert code == 409 and body["error"] == ("Altium did not let me close My Board.PcbDoc; close it in Altium without saving, then click Reload again.")
    assert "reopened" not in body


def test_d4_a_sheet_that_was_never_created_leaves_the_reload_list_on_success(monkeypatch):
    bridge._RELOAD_SHEETS["proj"] = ["C:/x/New.SchDoc"]
    monkeypatch.setattr(bridge, "_linked", lambda p: "PRJ")
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: ["nothing to reopen C:/x/New.SchDoc"])
    assert bridge.reload_board("proj", "sheet") is True
    assert "proj" not in bridge._RELOAD_SHEETS
