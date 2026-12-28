"""20/12 (c): three small points seen live. Every fix is generic: no part, net, designator or project is named in the code.

1. "Set board to W x H mm" says on its own card which stage the resize is in (the step-status run record the step buttons use), and the
   bridge makes fewer Altium round trips for it (the backup and the read-back checks stay).
2. A page reload does not log the notices already shown again: a notice state is logged once per project, and again only when it changes.
3. install.ps1 reuses the Python of an altium-mcp registration from this checkout instead of making and filling another venv."""
import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runlog  # noqa: E402
import serve  # noqa: E402
from altium import bridge  # noqa: E402
from test_altium_place import _resize_fakes  # noqa: E402

REPO = pathlib.Path(__file__).resolve().parent.parent
PREVIEWS = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
USAGE_JS = (REPO / "ui" / "js" / "usage.js").read_text(encoding="utf-8")
PS1 = (REPO / "install.ps1").read_text(encoding="utf-8")
SH = (REPO / "install.sh").read_text(encoding="utf-8")
SERVE = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 1. the resize says its stage; fewer round trips

def test_resize_makes_three_altium_round_trips_and_keeps_the_backup_and_the_checks(tmp_path, monkeypatch):
    sent, _ = _resize_fakes(monkeypatch, tmp_path)
    res = bridge.resize_outline("p", 120, 90)
    assert res["box"] == [0.0, 0.0, 120.0, 90.0] and not res["problems"]
    batches = [b for b in sent if b != ["BACKUP"]]
    assert batches == [["PROJECT", "DOCSTATE", "PCBCHECK"],                 # the unsaved check and the outline read: one batch
                       ["PROJECT", "OUTLINERESIZE", "PCBSAVE", "REVERT"],   # the close rides after the save, in the same batch
                       ["PROJECT", "PCBCHECK"]]                             # the read-back of the saved board stays
    flat = [c for b in sent for c in b]
    assert flat.index("PCBCHECK") < flat.index("BACKUP") < flat.index("OUTLINERESIZE") < flat.index("PCBSAVE") < flat.index("REVERT")


def test_resize_with_unsaved_changes_still_refuses_before_any_backup_or_write(tmp_path, monkeypatch):
    sent, _ = _resize_fakes(monkeypatch, tmp_path, modified=True)
    with pytest.raises(bridge.BoardUnsaved):
        bridge.resize_outline("p", 120, 90)
    assert ["BACKUP"] not in sent and not any("OUTLINERESIZE" in b for b in sent)


def test_resize_reports_its_stages_as_step_n_of_m(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path)
    seen = []
    with bridge.progress_to(seen.append):
        bridge.resize_outline("p", 120, 90)
    stages = [i for i in seen if i.get("phases")]
    assert [s["phases"] for s in stages] == [{"index": n, "count": bridge.RESIZE_STAGES} for n in range(1, bridge.RESIZE_STAGES + 1)]
    assert all(s["text"].startswith("Resizing the board in Altium… (step ") for s in stages)
    assert f"(step 2 of {bridge.RESIZE_STAGES}:" in stages[1]["text"]


def test_the_resize_run_record_carries_the_stage_while_altium_works_and_ends_after(tmp_path, monkeypatch):
    sent, _ = _resize_fakes(monkeypatch, tmp_path)
    inner = bridge.run_commands
    mid = []

    def altium(cmds, **kw):
        mid.append(serve.step_status("p"))       # what the page's poll reads while this batch is in Altium
        return inner(cmds, **kw)
    monkeypatch.setattr(bridge, "run_commands", altium)
    serve.STEP_RUNS.pop("p", None)
    run_id = serve._run_begin("p", "resize", ["altium.resize_outline"])
    serve._run_mark("p", "altium.resize_outline", "running")
    code, body = serve.resize_run("p", bridge, lambda: serve.resize_board("p", bridge, {"width": 120, "height": 90}))
    assert code == 200 and body["box"] == [0.0, 0.0, 120.0, 90.0]
    assert all(m["running"] and m["step"] == "resize" for m in mid)
    texts = [m["progress"]["text"] for m in mid]
    assert texts[0].startswith("Resizing the board in Altium… (step 1 of ") and texts[-1].startswith("Resizing the board in Altium… (step 3 of ")
    done = serve.step_status("p")
    assert done["running"] is False and "progress" not in done and done["steps"][0]["state"] == "done"
    serve.step_ack("p", run_id)
    assert serve.step_status("p") == {"running": False}


def test_a_refused_resize_ends_its_run_record_as_failed(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path, modified=True)
    serve.STEP_RUNS.pop("p", None)
    serve._run_begin("p", "resize", ["altium.resize_outline"])
    serve._run_mark("p", "altium.resize_outline", "running")
    code, body = serve.resize_run("p", bridge, lambda: serve.resize_board("p", bridge, {"width": 120, "height": 90}))
    assert code == 409 and "unsaved changes" in body["error"]
    st = serve.step_status("p")
    assert st["running"] is False and st["steps"][0]["state"] == "failed" and st.get("error")
    serve.STEP_RUNS.pop("p", None)


def test_the_endpoint_begins_a_resize_run_and_acks_it_after_the_answer():
    at = SERVE.index('if path == "/api/altium/outline-resize"')
    blk = SERVE[at:SERVE.index('if path == "/api/altium/sync"', at)]
    assert '_run_begin(proj, "resize", ["altium.resize_outline"])' in blk and "resize_run(proj, bridge, lambda: resize_board(proj, bridge, data))" in blk
    assert blk.index("STEP_LOCK.release()") < blk.index("self._send(code, res)") < blk.index("step_ack(proj, run_id)")
    assert serve.STEP_LABELS["altium.resize_outline"]


def test_the_card_shows_the_stage_in_place_of_its_button_while_the_resize_runs():
    fn = PREVIEWS[PREVIEWS.index("async function pcbResize("):PREVIEWS.index("function pvBlockHint()")]
    assert fn.index("pcbResizeBegin(el)") < fn.index("api('/api/altium/outline-resize'") < fn.index("pcbResizeEnd(el)")
    assert "finally { pcbResizeEnd(el); }" in fn                         # the line goes whatever the answer
    begin = PREVIEWS[PREVIEWS.index("function pcbResizeBegin("):PREVIEWS.index("function pcbResizeEnd(")]
    assert "/api/altium/step-status'" in begin and "r.step === 'resize'" in begin and "take=1" not in begin      # the POST's answer acks the run
    assert "el.hidden = true" in begin                                   # the old button does not stay greyed beside the line
    assert PREVIEWS.count("pcbResizeBtnOr(btn(`Set board to") == 3        # every "Set board to" button: a redraw mid-resize keeps the line
    assert 'class="pcb-resize-txt" role="status"' in PREVIEWS and 'pcb-resize-clock muted" aria-hidden="true"' in PREVIEWS


# ---------------------------------------------------------------- 2. a reload does not log the notices again

def _usage_lines(project):
    import workspace
    f = workspace.projects_dir() / project / "usage-log.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.exists() else []


def _shown(project):
    return [r for r in _usage_lines(project) if r["kind"] == "shown"]


def _batch(project, session, *events):
    return runlog.usage_batch({"session": session, "events": [{"kind": "shown", "project": project, "ts": "t", **e} for e in events]})


def test_a_notice_shown_again_after_a_reload_is_not_logged_again(empty):
    runlog._SHOWN.clear()
    note = {"text": "The board has 2 parts outside", "level": "error", "state": 1}
    assert _batch(empty, "first", note, {"text": "Routing note", "level": "ok", "state": 1}) == (200, "")
    assert len(_shown(empty)) == 2
    _batch(empty, "reloaded", note, {"text": "Routing note", "level": "ok", "state": 1})          # a new page session draws them again
    assert len(_shown(empty)) == 2
    runlog._SHOWN.clear()                                                                          # a restarted server reads the log
    _batch(empty, "after-restart", note)
    assert len(_shown(empty)) == 2


def test_a_notice_whose_words_or_level_change_is_logged_again(empty):
    runlog._SHOWN.clear()
    _batch(empty, "a", {"text": "The board has 2 parts outside", "level": "error", "state": 1})
    _batch(empty, "b", {"text": "The board has 3 parts outside", "level": "error", "state": 1})
    _batch(empty, "c", {"text": "The board has 3 parts outside", "level": "ok", "state": 1})
    assert [r["text"] for r in _shown(empty)] == ["The board has 2 parts outside", "The board has 3 parts outside", "The board has 3 parts outside"]


def test_toasts_and_dialogs_are_events_and_always_logged(empty):
    runlog._SHOWN.clear()
    for s in ("a", "b"):
        _batch(empty, s, {"text": "Board resized to 50 × 40 mm", "level": "ok"}, {"text": "Resize the board?", "level": "prompt"})
    assert len(_shown(empty)) == 4


def test_the_page_marks_notes_as_states_and_never_toasts_or_dialogs():
    fn = USAGE_JS[USAGE_JS.index("window.usageShown = function"):USAGE_JS.index("// the screen shown")]
    assert "if (!force && level !== 'prompt') f.state = 1;" in fn
    assert "state" in runlog.shown_before.__doc__ and "toast" in runlog.shown_before.__doc__


# ---------------------------------------------------------------- 3. the altium-mcp registration's own Python is reused

def _mcp_block():
    return PS1[PS1.index("# ---- 4b. Optional: altium-mcp"):PS1.index("# ---- 5. doctor")]


def test_the_registration_is_read_before_any_venv_is_made():
    blk = _mcp_block()
    assert blk.index("mcp get altium") < blk.index("Creating a private Python environment for altium-mcp")
    assert blk.index("if ($gotText.Contains((& $norm $mcpMain))) {") < blk.index("-m venv")


def test_a_registration_from_this_checkout_reuses_its_python_and_makes_no_venv():
    blk = _mcp_block()
    reuse = blk[blk.index("if ($reuseRegPy) {"):]
    reuse, rest = reuse.split("\n                else {\n", 1)
    assert "$mcpVenvPy = $regPy" in reuse and "-m venv" not in reuse and "pip install" not in reuse
    assert "-m venv" in rest.split("                if ($mcpReady) {\n                    if ($claudeCli)")[0]     # only the other case makes one
    assert "Command\\s*:" in blk and "Test-Path -LiteralPath $regPy" in blk and "Get-Command $regPy" in blk
    assert "(& $norm $regPy) -ne (& $norm $mcpVenvPy)" in blk      # this folder's own .venv is still checked and repaired as before


def test_the_registration_is_never_changed_for_this_checkout_nor_on_pcb_yes():
    blk = _mcp_block()
    same = blk[blk.index("if ($sameDir) {\n                                if (-not $reuseRegPy)"):blk.index("$was = ")]
    assert "mcp add" not in same and "mcp remove" not in same
    assert "$env:PCB_YES" not in blk and "$yes" not in blk               # only the person's own yes re-registers (Can-Prompt and Ask)
    assert "if ((Can-Prompt) -and (Ask 'Re-register altium-mcp" in blk
    PS1.encode("ascii")


def test_install_sh_has_no_altium_mcp_step_to_mirror():
    assert "altium-mcp" not in SH and "mcp add" not in SH
