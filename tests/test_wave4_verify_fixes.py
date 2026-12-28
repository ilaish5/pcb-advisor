"""Fixes from the 23/11 browser verification: Next on every page, no phantom idea draft, Revert restores the canvas, the elapsed clock on
every Altium step, Restore of an archived project while the group is collapsed."""
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess

import pytest

import constraints
import store

REPO = pathlib.Path(__file__).resolve().parent.parent


def _saved_idea_with_constraints_and_board_text(project):
    idea = store.load_idea(project)
    idea["goal"] = "ESP32-C3 sensor board, 40 x 30 mm, USB-C power"
    idea["agreed"] = [{"topic": "Size", "text": "Board 40x30 mm", "status": "agreed", "by": "student"}]
    idea["constraints"] = constraints.validate({"items": [
        {"kind": "mounting_hole", "status": "confirmed", "by": "agent"},
        {"kind": "keepout", "edge": "top", "depth_mm": 5, "status": "confirmed", "by": "agent"}]})
    idea["confirmed"] = True
    store.save_idea(project, idea)
    return idea


def test_a_freshly_loaded_idea_has_no_changes(empty):
    _saved_idea_with_constraints_and_board_text(empty)
    import model
    st = model.build(empty)
    assert st["idea_draft"]["changes"] == 0 and not st["idea_draft"]["active"]
    assert not store.has_idea_draft(empty)
    working = store.board_from_text(dict(store.load_idea_working(empty)))      # the board size read from the text is no change either
    assert store.idea_changes(store.load_idea(empty), working) == 0


def test_a_draft_that_only_differs_by_derived_fields_is_dropped(empty):
    _saved_idea_with_constraints_and_board_text(empty)
    again = store.board_from_text(json.loads(json.dumps(store.load_idea(empty))))
    again["constraints"] = constraints.validate(again["constraints"])
    store.save_idea_draft(empty, again)
    assert not store.has_idea_draft(empty)
    assert store.idea_draft_info(empty)["changes"] == 0


def test_the_editor_posting_the_diagram_back_unchanged_is_no_change(empty):
    store.apply_diagram_edit(empty, [{"op": "add_shape", "id": "mcu", "text": "MCU"}])
    store.save_idea_from_draft(empty)
    d = json.loads(json.dumps(store.load_idea(empty)["diagram"]))
    for s in d["shapes"]:
        s["x"] = float(s["x"]) + 0.00001            # float noise
        s["w"] = int(s["w"])
    store.save_idea_draft(empty, dict(store.load_idea_working(empty), diagram=d))
    assert not store.has_idea_draft(empty)


def test_a_real_move_still_counts(empty):
    store.apply_diagram_edit(empty, [{"op": "add_shape", "id": "mcu", "text": "MCU"}])
    store.save_idea_from_draft(empty)
    d = json.loads(json.dumps(store.load_idea(empty)["diagram"]))
    d["shapes"][0]["x"] = float(d["shapes"][0]["x"]) + 120
    store.save_idea_draft(empty, dict(store.load_idea_working(empty), diagram=d))
    assert store.idea_draft_info(empty)["changes"] == 1


# ---------------------------------------------------------------- helpers for the node-run tests

def _src(rel):
    return (REPO / "ui" / rel).read_text(encoding="utf-8")


def _fn(text, name):
    i = text.index(f"function {name}(")
    return text[i:text.index("\n}\n", i) + 3]


def _const(text, name):
    i = text.index(f"const {name} =")
    return text[i:text.index(";\n", i) + 2]


def _node_bin():
    node = shutil.which("node")
    if node:
        return node
    spec = importlib.util.find_spec("playwright")
    if spec and spec.origin:
        cand = pathlib.Path(spec.origin).parent / "driver" / ("node.exe" if os.name == "nt" else "node")
        if cand.is_file():
            return str(cand)
    return None


def _run(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _header_harness():
    from ui_whole import ui_source
    return ui_source("js/kit.js", "js/core.js", "js/shell.js", "js/views/bom.js")


# ---------------------------------------------------------------- 1. Next on every stage page

def test_every_stage_page_header_has_a_next_button(tmp_path):
    """R-#1: the Next button is the server's now[0] on every stage page (and Sources); on the page that item is on, the header's Now says it and there is no button."""
    script = _header_harness() + r"""
const out = {};
const slot = h => h.slice(h.indexOf('<div class="vh-next">'));       // the Next slot only: the header's Now chip is a link too
const to = h => (slot(h).match(/data-act="stage-next"[^>]*data-to="(\w+)"/) || slot(h).match(/data-to="(\w+)"[^>]*data-act="stage-next"/) || [])[1] || '';
S = {stages: STAGES.map(([sid]) => ({id: sid, state: 'in_progress', next: {label: 'ignored', act: 'go:bom'}})), now: [{id: 'stage:pcb', what: 'Route the board', page: 'pcb'}]};
for (const [id, title] of STAGES) out[id] = to(viewHeader({title}));
out.sources = to(viewHeader({title: 'Sources'}));
out.settings = to(viewHeader({title: 'Settings'}));
S = {stages: STAGES.map(([sid]) => ({id: sid, state: 'clean'})), now: []};
out.none = [...STAGES.map(([id, title]) => to(viewHeader({title}))), to(viewHeader({title: 'Sources'}))].join('');
console.log(JSON.stringify(out));
"""
    out = _run(script, tmp_path)
    for sid in ["bom", "sch", "rules", "outputs", "checks", "sources"]:
        assert out[sid] == "pcb", (sid, out)       # the server's own target, whatever each stage's own next says
    assert out["pcb"] == "" and out["settings"] == "" and out["none"] == ""     # on its own page: no second button; nothing left to do: none


def test_all_view_headers_pass_titles_the_next_button_knows():
    stage_titles = {"Idea", "BOM", "Schematic", "Layout", "Rules", "Outputs", "DFM"}
    seen = set()
    for f in (REPO / "ui" / "js" / "views").glob("*.js"):
        seen |= set(re.findall(r"viewHeader\(\{title: '([^']+)'", f.read_text(encoding="utf-8")))
    assert stage_titles <= seen
    assert seen - stage_titles <= {"Library", "Sources", "Settings"}, seen


def test_the_next_button_follows_the_servers_now_while_a_planned_sheet_is_not_drawn(tmp_path):
    """UX 23 (port, intended): the old Next: Layout gate is not ported. Next is the server's now[0]; an undrawn planned sheet makes the Schematic stage a
    bad issue (stages.py, tests/test_altium_draw.py), so the Next of another page names the schematic fix and the Schematic page itself has no second button."""
    script = _header_harness() + r"""
const out = {};
S = {stages: [{id: 'sch', state: 'issues', reason: 'Sheet 02 could not be drawn'}], now: [{id: 'stage:sch', what: 'Fix the schematic', page: 'sch', blocks: true}]};
out.other = stageNextBtn('bom'); out.own = stageNextBtn('sch');
console.log(JSON.stringify(out));
"""
    out = _run(script, tmp_path)
    assert "Fix the schematic" in out["other"] and 'data-to="sch"' in out["other"] and "Next: Layout" not in out["other"]
    assert out["own"] == ""


# ---------------------------------------------------------------- 3. Revert restores the canvas

def test_revert_resets_the_editor_and_never_saves():
    idea = _src("js/views/idea.js")
    rev = idea[idea.index("onAct('draft-revert'"):idea.index("onAct('idea-restore'")]
    assert "/api/idea/draft/revert" in rev and "ideaResetCanvas()" in rev and "draft-save" not in rev
    reset = _fn(idea, "ideaResetCanvas")
    assert "resetData" in reset and "onSave" not in reset
    ed = _src("diagram.js")
    body = ed[ed.index("resetData(newData)"):ed.index("updateData(newData, touchedIds")]
    assert "clearTimeout(this.saveDebounceTimer)" in body and "saveNow" not in body and "isDirty = false" in body
    assert "this.serverSnapshot" in body       # updateData's "same as the server had" early return is what kept the drag


def test_revert_discards_a_dragged_diagram_and_saves_no_version(empty):
    store.apply_diagram_edit(empty, [{"op": "add_shape", "id": "mcu", "text": "MCU"}])
    store.save_idea_from_draft(empty)
    versions = len(store.idea_versions(empty))
    d = json.loads(json.dumps(store.load_idea(empty)["diagram"]))
    d["shapes"][0]["x"] = float(d["shapes"][0]["x"]) + 120
    store.save_idea_draft(empty, dict(store.load_idea_working(empty), diagram=d))
    assert store.idea_draft_info(empty)["changes"] == 1
    assert store.revert_idea_draft(empty) is True
    assert store.load_idea_working(empty)["diagram"]["shapes"][0]["x"] == store.load_idea(empty)["diagram"]["shapes"][0]["x"]
    assert len(store.idea_versions(empty)) == versions         # Revert never saves a version


# ---------------------------------------------------------------- 4. the m:ss clock on every Altium step

def test_drc_started_from_rules_shows_the_elapsed_clock():
    rules = _src("js/views/rules.js")
    row = _fn(rules, "rulesNotices")
    assert "pvBusy === 'drc'" in row and "pvStepNote('pcb', true)" in row
    prev = _src("js/views/previews.js")
    note = _fn(prev, "pvStepNote")
    assert "busyOnly" in note and "pvRunLine()" in note      # the live line is the one run row (W): its clock is the row's own pvTimeHTML, m:ss, ticking
    row = prev[prev.index("const pvTimeHTML"):prev.index("const pvTimeHTML") + 400]
    assert "pv-elapsed" in row and "pvClock(" in row
    # every step's page draws its live line (spinner + m:ss) through pvStepNote, or the Rules row does it for the Layout step
    block = prev[prev.index("const PV_STEPS = {"):]
    pages = set(re.findall(r"\bpage: '(\w+)'", block[:block.index("\n};")]))
    everything = prev + _src("js/views/outputs.js") + rules
    for page in pages:
        # the schematic and layout pages ask for it through the canvas bar (pvBarHTML), the others call it under their header
        assert f"pvStepNote('{page}')" in everything or f"pvPageNotices('{page}'" in everything or f"pvBarHTML('{page}'" in everything, page


# ---------------------------------------------------------------- 5. Restore of an archived project

def test_archived_group_is_open_when_short_and_restore_is_wired(tmp_path):
    shell = _src("js/shell.js")
    script = ("const esc = s => String(s);\nvar PROJECTS_ARCHIVED = [];\n" + _fn(shell, "projArchivedHTML")
              + "\nconst out = {};\nPROJECTS_ARCHIVED = [{name: 'a', title: 'A'}];\nout.few = projArchivedHTML();\n"
              "PROJECTS_ARCHIVED = [1, 2, 3, 4].map(n => ({name: 'p' + n, title: 'P' + n}));\nout.many = projArchivedHTML();\n"
              "console.log(JSON.stringify(out));")
    out = _run(script, tmp_path)
    assert '<details class="arch" open>' in out["few"] and 'data-act="unarchive-project"' in out["few"]
    assert '<details class="arch">' in out["many"]
    assert "onAct('unarchive-project'" in shell
