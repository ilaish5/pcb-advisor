"""F-probe: the Altium gate appears and lifts on its own while Altium is starting; no timer when ready, unknown or not Windows."""
import json
import pathlib
import shutil
import subprocess

import pytest

SHELL = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "shell.js").read_text(encoding="utf-8")
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _run(tmp_path, steps):
    reach = SHELL[SHELL.index("let altiumReach"):SHELL.index("const altiumDown")] + SHELL[SHELL.index("const altiumDown"):SHELL.index("const altiumDown") + 60].split("\n")[0] + "\n"
    probe = SHELL[SHELL.index("async function altiumProbe"):SHELL.index("/* ALTIUM-POLL END */")]
    stubs = ("const log={fetch:0,render:0,timers:0,cleared:0};let queue=[];let tick=null;let hidden=false;let focusCb=null;"
             "const document={get hidden(){return hidden}};const window={addEventListener:(e,f)=>{if(e==='focus')focusCb=f}};"
             "const api=async()=>{log.fetch++;return queue.length>1?queue.shift():queue[0]};"
             "const render=()=>{log.render++};const setInterval=f=>{log.timers++;tick=f;return 1};const clearInterval=()=>{log.cleared++;tick=null};")
    down = [ln for ln in SHELL.splitlines() if ln.startswith("const ALTIUM_FAIL_DOWN")][0] + "\n"
    script = stubs + reach + down + probe + ";(async()=>{const out=[];" + steps + ";process.stdout.write(JSON.stringify(out))})()"
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


STARTING = "{state:'starting',reachable:false,reason:'Altium is still starting.',action:'Wait.'}"
OK = "{state:'ok',reachable:true,reason:'',action:''}"


@needs_node
def test_starting_polls_then_stops_when_ready(tmp_path):
    o = _run(tmp_path, f"queue=[{STARTING},{STARTING},{OK}];await altiumProbe();out.push([log.timers,!!tick]);await tick();out.push([log.timers,!!tick,log.render]);"
                       "await tick();out.push([log.timers,!!tick,log.render,log.cleared])")
    assert o[0] == [1, True]                    # a timer while the gate is up
    assert o[1] == [1, True, 0]                 # same state: no redraw, still one timer
    assert o[2] == [1, False, 1, 1]             # ready: the page is redrawn once and the timer is gone


@needs_node
@pytest.mark.parametrize("state", ["{state:'ok',reachable:true}", "{state:'closed',reachable:true}", "{state:'unsupported',reachable:false}"])
def test_no_timer_when_ready_closed_or_not_applicable(tmp_path, state):
    o = _run(tmp_path, f"queue=[{state}];await altiumProbe();out.push(log.timers)")
    assert o == [0]


@needs_node
def test_not_known_starts_no_timer_and_hidden_tab_does_not_probe(tmp_path):
    o = _run(tmp_path, f"queue=[{{state:'unknown',reachable:null}}];await altiumProbe();out.push(log.timers);"
                       f"queue=[{STARTING}];await altiumProbe();hidden=true;const n=log.fetch;await tick();out.push(log.fetch-n)")
    assert o == [0, 0]


@needs_node
def test_window_focus_asks_again_and_redraws_on_change(tmp_path):
    o = _run(tmp_path, f"queue=[{STARTING},{OK}];await altiumProbe();await focusCb();out.push([log.render,log.fetch,!!tick])")
    assert o == [[1, 2, False]]


MODAL = "{state:'modal',reachable:false,reason:'Altium is showing its Sign In window.',action:'Sign in.'}"
CLOSED = "{state:'closed',reachable:true,reason:'',action:''}"


@needs_node
def test_h_probe_action_click_from_closed_probes_and_starts_poll(tmp_path):
    # Altium is still closed when the click probes (it is launched by the click's own request): the poll must run anyway
    o = _run(tmp_path, f"queue=[{CLOSED},{CLOSED},{CLOSED},{CLOSED},{MODAL},{MODAL},{OK}];await altiumProbe();out.push([log.timers,altiumDown()]);"
                       "await altiumActionTouched();out.push([altiumDown(),log.timers,!!tick,log.render]);"
                       "await tick();out.push([altiumDown(),!!tick]);await tick();out.push([altiumDown(),!!tick]);"
                       "await tick();out.push([altiumDown(),!!tick,log.render]);"
                       "await tick();out.push([altiumDown(),!!tick]);await tick();out.push([altiumDown(),!!tick])")
    assert o[0] == [0, False]
    assert o[1] == [False, 1, True, 0]          # first answer closed: no gate, but the watch window runs the timer
    assert o[2] == [False, True] and o[3] == [False, True]
    assert o[4] == [True, True, 1]              # Sign In appears later: the gate shows and the page redraws, no focus event
    assert o[5] == [True, True]
    assert o[6] == [False, False]               # ready: the poll stops


@needs_node
def test_h_probe_refusal_of_reach_kind_probes_others_do_not(tmp_path):
    s = (f"queue=[{MODAL}];await altiumRefusalTouched('Altium is showing its Sign In window: sign in');out.push(log.fetch);"
         "await altiumRefusalTouched('Net not found');out.push(log.fetch)")
    assert _run(tmp_path, s) == [1, 1]


def test_h_probe_wired_in_click_and_api():
    core = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "core.js").read_text(encoding="utf-8")
    assert "altiumActionTouched();" in core and "altiumRefusalTouched(data.error)" in core
