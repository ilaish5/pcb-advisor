"""The run's history: what went well, what failed and what is retried stays on the run row and, after the run, in the result's Details."""
import json
import pathlib
import shutil
import subprocess

import pytest

import progress
import serve
from altium import bridge, route

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def _const(text, name):
    i = text.index(f"const {name} =")
    return text[i:text.index(";\n", i) + 2]


@pytest.fixture
def run():
    with serve.RUNS_LOCK:
        serve.STEP_RUNS["p"] = {"running": True, "steps": [], "started": 100.0}
    yield
    serve.STEP_RUNS.pop("p", None)


def test_route_segments_and_rounds_make_the_history(run):
    got = []
    clock = route.Clock(120, 600, progress=got.append, total=32, t0=1.0)
    clock.note(22, names=["NET_A", "NET_B"], phase="rip-up round 11")
    clock._segment_ended()                                   # segment 1 ends with 22 of 32
    clock.segment = 2
    clock.note(26, names=["A", "B", "C", "D", "E", "F"], phase="negotiated routing, round 11")
    clock._segment_ended()
    clock.segment = 3
    clock._segment_ended()                                   # nothing more closed
    ev = [g["event"] for g in got if "event" in g]
    assert ev[0]["text"].startswith("Segment 1: routed 22 of 32 nets") and "NET_A, NET_B" in ev[0]["text"] and ev[0]["ok"] is True
    assert ev[1]["text"].startswith("Segment 2: 4 more nets routed") and "after round 11" in ev[1]["text"] and "A, B, C, D, ..." in ev[1]["text"] and ev[1]["ok"] is True
    assert ev[2]["ok"] is None and "Segment 3: no more nets closed" in ev[2]["text"]


def test_a_new_attempt_measures_its_gain_from_its_own_start(run):
    got = []
    clock = route.Clock(120, 600, progress=got.append, total=32, t0=1.0)
    clock.note(22, names=["OLD_A"], phase="rip-up round 3")
    clock._segment_ended()
    clock.segment = 2
    clock.attempt_begin("negotiated routing")                # the next engine starts from zero
    assert clock.open_names == []
    clock.note(5, phase="negotiated routing")
    clock._segment_ended()
    ev = [g["event"] for g in got if "event" in g][-1]
    assert ev["ok"] is True and "no more nets" not in ev["text"] and "OLD_A" not in ev["text"]


def test_the_poll_redraws_when_the_history_grows():
    assert "(r.history || []).length" in PREV.split("const sig =", 1)[1].split("\n", 1)[0]


def test_events_reach_the_run_history_without_replacing_the_stage_words(run):
    with bridge.progress_to(lambda info: serve._run_progress("p", info)):
        ph = bridge.phases(3)
        ph.go("Placing 14 parts in Altium")
        ph.count_in_stage("Placed 4 of 14 parts", 4, 14, "parts", event_text="Placed parts 1-4")
        ph.end("Checked the board: 2 to fix", ok=False)
    st = serve.step_status("p")
    assert st["progress"]["what_now"] == "Placed 4 of 14 parts"              # an event is not a stage
    assert [(h["text"], h["ok"]) for h in st["history"]] == [("Placed parts 1-4", True), ("Checked the board: 2 to fix", False)]
    assert all(isinstance(h["secs"], int) for h in st["history"])


def test_the_history_is_capped_keeping_the_first_and_the_latest():
    hist = []
    for i in range(30):
        progress.add_history(hist, {"text": f"part {i}", "ok": True}, 1)
    assert len(hist) == progress.HISTORY_MAX == 12 and hist[0]["text"] == "part 0" and hist[-1]["text"] == "part 29"
    assert progress.add_history([], {"text": "x", "ok": "maybe"}, 2.4)[0] == {"text": "x", "ok": None, "secs": 2}


def test_the_result_keeps_the_history_after_the_run_ends(run):
    serve._run_progress("p", progress.event("Segment 1: routed 22 of 32 nets", True))
    serve._run_end("p", summary="done")
    st = serve.step_status("p")
    assert not st["running"] and st["history"][0]["text"].startswith("Segment 1")      # a reloaded page reads it from the record
    assert "pvHistListHTML(n.history)" in PREV and "pvNote[c.page].history = r.history" in PREV      # and the notice's Details lists it


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_row_shows_the_latest_entry_and_details_the_marks(tmp_path):
    script = ("const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');\n" + _const(PREV, "PV_MARK") + _const(PREV, "pvHistSecs")
              + _const(PREV, "pvHistLine") + _const(PREV, "pvHistLatestHTML") + _const(PREV, "pvHistListHTML") + "\n"
              "const h = [{text: 'Segment 1: routed 22 of 32 nets', ok: true, secs: 20}, {text: 'Checked: 2 to fix (NET_A)', ok: false, secs: 5},"
              " {text: 'Segment 3: 6 nets still open (NET_B): ripping up and retrying', ok: null, secs: 70}];\n"
              "console.log(JSON.stringify({latest: pvHistLatestHTML(h), list: pvHistListHTML(h), none: pvHistLatestHTML([])}));")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["latest"].count("pv-run-hist") == 1 and "ripping up and retrying" in out["latest"] and "Segment 1" not in out["latest"] and out["none"] == ""
    for mark in ("✓", "✗", "↻", "20 s", "1 min 10 s", "NET_A"):
        assert mark in out["list"]
    assert out["list"].count("<li>") == 3
    assert "pvHistLatestHTML(o.hist)" in PREV             # the row draws it under the bar
