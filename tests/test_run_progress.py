"""ONE progress record for every heavy Altium run (scripts/progress.py) and ONE run row in the page: counted work shows done of total, a run told as
stages shows its stage, and the bar and the words come only from reported events. The long hint of a step is said once, in Details."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

import progress
import serve
from altium import bridge, route

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
CSS = (REPO / "ui" / "styles" / "previews.css").read_text(encoding="utf-8")


def _fn(text, name):
    i = text.index(f"function {name}(")
    return text[i:text.index("\n}\n", i) + 3]


def _const(text, name):
    i = text.index(f"const {name} =")
    if text[i:text.index("\n", i)].rstrip().endswith("{"):       # an arrow function with a block body (pvProgressFormat) ends at its own closing "};"
        return text[i:text.index("\n};\n", i) + 4]
    return text[i:text.index(";\n", i) + 2]


@pytest.fixture
def run():
    with serve.RUNS_LOCK:
        serve.STEP_RUNS["p"] = {"running": True, "steps": [], "started": 1}
    yield
    serve.STEP_RUNS.pop("p", None)


def test_the_record_carries_counts_only_when_counted_and_the_bar_follows_it():
    counted = progress.make("Placed 10 of 14 parts", done=10, total=14, unit="parts")
    assert counted["what_now"] == counted["text"] == "Placed 10 of 14 parts" and (counted["done"], counted["total"], counted["unit"]) == (10, 14, "parts")
    assert progress.fraction(counted) == pytest.approx(10 / 14)
    staged = progress.make("Placing 14 parts in Altium", phase=3, phases=5)
    assert "done" not in staged and staged["phases"] == {"index": 3, "count": 5}
    assert progress.fraction(staged) == pytest.approx(2 / 5)             # the running stage is not yet done
    assert progress.fraction(progress.make("Starting")) is None            # nothing known: a thin moving bar, never a guessed figure
    assert progress.fraction(progress.make("x", done=99, total=14, unit="n")) == 1.0      # never past the end


def test_route_reports_the_nets_left_per_segment_as_the_record():
    got = []
    clock = route.Clock(120, 600, progress=got.append, total=32)
    clock.note(15)
    clock.segment = 3
    snap = clock.snapshot()
    assert snap["what_now"] == "Routed 15 of 32 nets at best (segment 3)" and snap["unit"] == "nets" and (snap["done"], snap["total"]) == (15, 32)
    assert progress.fraction(snap) == pytest.approx(15 / 32)
    clock.segment = 1
    assert clock.snapshot()["what_now"] == "Routed 15 of 32 nets at best"


def test_a_step_told_as_stages_reaches_the_runs_status_with_its_stage(run):
    with bridge.progress_to(lambda info: serve._run_progress("p", info)):
        ph = bridge.phases(5)
        ph.go("Checking the board and the library before placing")
        ph.go("Planning where the 14 parts go")
        ph.go("Placing 14 parts in Altium, then saving the board")
    prog = serve.step_status("p")["progress"]
    assert prog["what_now"] == "Placing 14 parts in Altium, then saving the board" and prog["phases"] == {"index": 3, "count": 5}
    assert "done" not in prog and progress.fraction(prog) == pytest.approx(2 / 5)


def test_a_draw_counts_the_sheets_it_read_back(run):
    with bridge.progress_to(lambda info: serve._run_progress("p", info)):
        ph = bridge.phases(3)
        ph.go("Reading the saved sheets back", done=0, total=4, unit="sheets")
        ph.count_in_stage("Checked 2 of 4 sheets against the netlist", 2, 4, "sheets")
    prog = serve.step_status("p")["progress"]
    assert prog["what_now"] == "Checked 2 of 4 sheets against the netlist" and (prog["done"], prog["total"], prog["unit"]) == (2, 4, "sheets")
    assert prog["phases"] == {"index": 1, "count": 3} and progress.fraction(prog) == 0.5      # the count wins over the stage


def test_the_heartbeat_keeps_the_stage_and_only_the_clock_moves():
    rec = progress.make("Placing 14 parts in Altium", phase=3, phases=5)
    quiet = bridge.heartbeat_info(rec, None, 3.0, 41.0)
    assert quiet["what_now"] == "Placing 14 parts in Altium" and quiet["phases"] == rec["phases"] and quiet["elapsed"] == 41.0 and quiet["text"] == "Placing 14 parts in Altium"
    assert "no news from Altium for 12 s" in bridge.heartbeat_info(rec, None, 12.4, 50.0)["text"]
    assert bridge.heartbeat_info(None, (3, 9), 0, 5.0)["text"].startswith("Altium is working, router: 3 of 9 nets")      # no stage reported: the old line


def test_the_heartbeat_remembers_the_last_stage_of_the_step():
    seen = []
    with bridge.progress_to(seen.append):
        bridge.report_progress(progress.make("Planning", phase=2, phases=4))
        assert bridge._PROGRESS.box["rec"]["what_now"] == "Planning"
        bridge.report_progress({"text": "Altium is working", "quiet_s": 2.0, "elapsed": 9})      # a heartbeat is not a stage
        assert bridge._PROGRESS.box["rec"]["what_now"] == "Planning"


def test_check_board_and_check_schematic_tell_their_stages(run, monkeypatch):
    import erc_results

    class Fake:
        phases = staticmethod(bridge.phases)
        run_erc = staticmethod(lambda project: {"line": "ok"})
        erc_line = staticmethod(lambda res: "ok")
    seen = []
    with bridge.progress_to(lambda info: (seen.append(info), serve._run_progress("p", info))):
        erc_results.run_erc("p", Fake)
    assert [i["phases"] for i in seen if "phases" in i] == [{"index": 1, "count": 2}, {"index": 2, "count": 2}]
    assert "electrical rules check" in seen[0]["what_now"]


def test_the_library_build_tells_its_steps_in_the_same_record():
    src = (REPO / "scripts" / "altium" / "bridge.py").read_text(encoding="utf-8")
    build = src[src.index("def build_library("):]
    assert build.count("progress.make(") == 4 and "report_progress({" not in build[:build.index("\ndef ", 10)]


# ---- the page: one row, no duplicated sentence ----

def test_the_run_row_is_one_flex_row_that_never_wraps_into_columns():
    line = re.search(r"\.pv-run-line\s*\{([^}]*)\}", CSS).group(1).replace(" ", "")
    assert "display:flex" in line and "white-space:nowrap" in line and "min-width:0" in line
    txt = re.search(r"\.pv-run-txt\s*\{([^}]*)\}", CSS).group(1).replace(" ", "")
    assert "min-width:0" in txt and "text-overflow:ellipsis" in txt and "overflow:hidden" in txt and "flex:11" in txt.replace("flex:1 1 0", "flex:11")
    assert ".run-bar" in CSS and "run-bar-indet" in CSS
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", CSS)


def test_the_long_sentence_of_a_step_is_said_once_in_details_and_the_note_is_a_tooltip():
    run_line = _fn(PREV, "pvRunLine")
    assert run_line.count("PV_STEPS[pvBusy].busy") == 1 and "const list" in run_line.split("PV_STEPS[pvBusy].busy")[0].splitlines()[-1]      # only in the Details list
    assert "pvRunOpen ? " in run_line                                                                                                          # shown only when opened
    assert "title=\"${esc(full" not in PREV                                                                                                    # no second copy as a tooltip
    stop = _fn(PREV, "pvStopBtn")
    assert "pv-nostop" in stop and "title=\"${PV_NOSTOP}\"" in stop and "icon('info')" in stop and "<span class=\"muted pv-nostop\">This step" not in stop
    assert "pvStepNote" in PREV and "pvRunLine()" in _fn(PREV, "pvStepNote")
    bom = (REPO / "ui" / "js" / "views" / "bom.js").read_text(encoding="utf-8")
    assert "runRowHTML(" in bom and "Altium may flash while it works.')}</div></div>` : ''" not in bom       # the library build uses the same row


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_row_shows_done_of_total_a_bar_width_and_the_sentence_only_in_details(tmp_path):
    script = (
        "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/\"/g, '&quot;');\n"
        "const plural = (n, one, many) => `${n} ${n === 1 ? one : (many || one + 's')}`;\n"
        "globalThis.addEventListener = () => {}; globalThis.document = {addEventListener() {}};\n"
        + (REPO / "ui" / "js" / "kit.js").read_text(encoding="utf-8") + "\n"
        "const BUSY = 'Altium is routing the board. Altium will flash while it works.';\n"
        "const PV_STEPS = {route: {busy: BUSY, doing: 'Routing', label: 'Route board'}};\n"
        "let S = {ops: {route: {say: 'usually 12 min to 17 min (last 4 runs)'}}}; let pvBusy = 'route', pvStartedAt = 1, libStartedAt = 0, pvStopping = false, pvRun = null, pvRunOpen = false;\n"
        "const pvClock = () => '4:10', pvDetailHTML = () => '';\n"
        + _const(PREV, "opsSay") + _const(PREV, "PV_MARK") + _const(PREV, "pvHistSecs") + _const(PREV, "pvHistLine") + _const(PREV, "pvHistLatestHTML") + _const(PREV, "pvHistListHTML") + _const(PREV, "pvElapsedHTML") + _fn(PREV, "pvStepText") + _fn(PREV, "pvStepLine") + _const(PREV, "PV_NOSTOP") + _fn(PREV, "pvStopBtn")
        + _fn(PREV, "pvBarFrac") + _const(PREV, "pvBarHTML2") + _const(PREV, "pvStartingWords") + _const(PREV, "pvStartOf") + "let pvStall = {key: '', since: 0};\n" + _const(PREV, "pvProgressFormat") + _fn(PREV, "pvStallWords") + _const(PREV, "pvRunWords") + _const(PREV, "pvUsualShort") + _const(PREV, "pvTimeHTML")
        + _const(PREV, "runRowHTML") + _fn(PREV, "pvRunLine") + "\n"
        "const out = {};\n"
        "pvRun = {running: true, steps: [{label: 'Routing', state: 'running'}], progress: {what_now: 'Routed 15 of 32 nets (segment 3)', done: 15, total: 32, unit: 'nets'}};\n"
        "out.counted = pvRunLine();\n"
        "pvRunOpen = true; out.open = pvRunLine(); pvRunOpen = false;\n"
        "pvRun = {running: true, steps: [{label: 'Routing', state: 'running'}], progress: {what_now: 'Placing 14 parts', phases: {index: 3, count: 5}}};\n"
        "out.staged = pvRunLine();\n"
        "pvRun = {running: true, steps: [{label: 'Routing', state: 'running'}], progress: {what_now: 'Starting'}};\n"
        "out.none = pvRunLine();\n"
        "pvRun = {running: true, steps: [{label: 'Routing', state: 'running'}], progress: {what_now: 'Routed 0 of 0 nets', done: 0, total: 0, unit: 'nets'}};\n"
        "out.zero = pvRunLine();\n"
        "console.log(JSON.stringify(out));")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    c = out["counted"]
    assert c.count("pv-run-line") == 1 and "Routed 15 of 32 nets (segment 3)" in c and 'aria-valuenow="47"' in c and "width:46.9%" in c
    assert "4:10" in c and "usually 12-17 min" in c and "(last 4" not in c                                       # one short muted string
    assert "Altium will flash" not in c and ">Stop<" in c and "cannot be cut short" not in c        # the sentence is not on the row; a route is stoppable now (its planning ends, nothing is drawn): Stop, not the muted note
    assert out["open"].count("Altium will flash") == 1                                                          # said once, in Details
    assert "width:40.0%" in out["staged"] and 'aria-valuenow="40"' in out["staged"]                              # stage 3 of 5
    assert "run-bar-indet" in out["none"] and "aria-valuenow" not in out["none"]                                 # nothing counted: a thin moving bar
    assert "0 of 0" not in out["zero"] and "Starting" in out["zero"] and "run-bar-indet" in out["zero"]          # item 5: total 0 is "Starting", never "0 of 0"


# ---- review fixes: no stale record, a true clock, Stop for Place ----

def test_a_new_step_forgets_the_stage_and_count_of_the_step_before(run):
    with bridge.progress_to(lambda info: serve._run_progress("p", info)):
        serve._run_begin("p", "place", [])
        bridge.report_progress(progress.make("Placed 8 of 14 parts", done=8, total=14, unit="parts"))
        assert bridge._PROGRESS.box["rec"]["what_now"] == "Placed 8 of 14 parts" and serve.step_status("p")["progress"]
        serve._run_mark("p", "altium.add_pcb", "running")
        assert "rec" not in bridge._PROGRESS.box and "count" not in bridge._PROGRESS.box
        assert not serve.step_status("p").get("progress")           # the row says "Starting" with an indeterminate bar until the new step reports
        assert bridge.heartbeat_info(bridge._PROGRESS.box.get("rec"), bridge._PROGRESS.box.get("count"), 0, 3.0)["text"].startswith("Altium is working")


def test_the_clock_reads_the_servers_start_and_never_sticks_at_zero():
    tm = _fn(PREV, "pvTimeHTML") if "function pvTimeHTML(" in PREV else _const(PREV, "pvTimeHTML")
    assert 'data-t0' not in tm and "pvStartOf(kind, 0)" in tm and "data-seen" in tm        # no start frozen at paint time
    own = _const(PREV, "pvStartOf")
    assert "libStartedAt" in own and "pvStartedAt" in own and "|| seen || Date.now()" in own
    tick = PREV[PREV.index("setInterval(() => {       // only the clock text"):][:600]
    assert "pvStartOf(el.dataset.kind" in tick and "dataset.t0" not in tick
    pages = (REPO / "ui" / "js" / "views" / "pages.js").read_text(encoding="utf-8")
    assert "libStartedAt = p.started * 1000" in pages
    with serve.RUNS_LOCK:
        pass
    src = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert '"running": True, "text": "Starting", "at": time.time(), "started": time.time()' in src


def test_place_offers_stop_for_the_next_chunk_and_other_last_steps_keep_the_icon():
    stop = _fn(PREV, "pvStopBtn")
    assert "&& pvBusy !== 'place'" in stop and "PV_NOSTOP" in stop and "next group of parts" in stop


def test_the_latest_history_line_wraps_to_two_lines_with_the_full_text_in_the_title():
    rule = re.search(r"\.pv-run-hist\{([^}]*)\}", CSS).group(1)
    assert "line-clamp:2" in rule and "text-overflow" not in rule and "white-space:nowrap" not in rule
    assert 'title="${esc(hist[hist.length - 1].text)}"' in PREV


def test_a_resize_reads_the_state_again_so_the_chip_and_the_header_are_right_at_once():
    after = _fn(PREV, "pcbAfterResize")
    assert "refresh(true)" in after and "delete pvNote.pcb" in after and "loadPcb()" in after
    for act in ("pcb-size-set", "pcb-outline-resize"):
        body = PREV[PREV.index(f"onAct('{act}'"):]
        body = body[:body.index("\n});")]
        assert "pcbResize(el" in body, act
    assert "pcbAfterResize()" in _fn(PREV, "pcbResize")
