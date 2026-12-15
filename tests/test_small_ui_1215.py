"""Small UI items of 15/12: C8 (a BOM row opens the part panel only from its Ref button), C9 (a pin tag says its short reason in the row),
C25 display (the Place result is a closed chip), boot with no project, one question for "Close Altium and retry", Next before the outline,
and the `run` field of a stage's next step (tests/test_stage_next_run.py walks every stage state)."""
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

import test_s4b1_bom_page as _h

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = ROOT / "ui" / "js"
E2E = pathlib.Path(__file__).resolve().parent / "e2e_js"


def _node_ok():
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


def _browser(script, *extra, server="chat_stream_server.py"):
    """Run one tests/e2e_js script in Chromium against the real UI server (skipped only when node or its playwright module is absent)."""
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(E2E / server)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "150"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(E2E / script), url, *extra], capture_output=True, text=True, timeout=140)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()


# ---------------------------------------------------------------- C8: the row click

def _ui(body, extra=("js/views/pins.js",)):
    """The whole UI files in node (test_s4b1_bom_page's harness) plus `extra`, restored afterwards."""
    keep = _h.FILES
    _h.FILES = keep + tuple(f for f in extra if f not in keep)
    try:
        return _h.node(body)
    finally:
        _h.FILES = keep



def test_c8_a_bom_row_opens_only_from_its_ref_button_in_the_browser():
    _browser("bom_row_open.js")


def test_c8_the_click_delegate_no_longer_takes_a_whole_row():
    core = (JS / "core.js").read_text(encoding="utf-8")
    i = core.index("document.addEventListener('click', async e => {")
    body = core[i:core.index("\n});", i)]
    assert "tr[data-key]" not in body          # no row-wide select: the Ref button is a data-act button like any other
    bom = (JS / "views" / "bom.js").read_text(encoding="utf-8")
    assert "e.key === 'Enter' || e.key === ' '" in bom and "select(tr.dataset.key)" in bom      # the keyboard keeps opening a focused row
    for f in JS.rglob("*.js"):
        if f.name != "bom.js":
            assert "<tr data-key" not in f.read_text(encoding="utf-8"), f        # no other table relied on the row click


def test_c8_the_ref_cell_is_a_button_and_the_tooltips_say_what_works():
    out = json.loads(_ui("""
      const l = {key: 'X1', refs: ['U1'], library: 'ok', mpn: 'ABC123', pins_status: 'mismatch'};
      S = {library: [{line: 'X1', status: 'ok', build_status: 'warn', built: true, issue_what: ['3D model offset'], issue_list: ['x']}], bom: [l]};
      console.log(JSON.stringify(bomRow(l)));"""))
    ref = out.split('<td class="bom-ref">')[1].split("</td>")[0]
    assert 'data-act="bom-show-row"' in ref and 'data-line="X1"' in ref and "<svg" in ref and ">U1<" in ref
    assert "Click the row" not in out
    assert "Click the Ref to open the details." in out            # the status tag in warning colour
    assert "Press Details for the notes." in out and ">Details<" in out          # the build note: its own Details button


# ---------------------------------------------------------------- C9: "Pins not checked" says why in the row

def _st(line, waiting="null"):
    return _ui("""
      const l = Object.assign({key: 'X1', refs: ['U1'], library: 'ok', mpn: 'ABC123'}, %s);
      S = {library: [{line: 'X1', status: 'ok', build_status: 'ok', built: true}], bom: [l], pin_decisions: {waiting: %s}};
      console.log(bomRow(l).split('<td class="c-st">')[1].split('</td>')[0]);""" % (line, waiting))


@pytest.mark.parametrize("issues,short", [
    ("no datasheet pin check exists for this kind of part: confirm its pins yourself or accept them", "no automatic check for this part"),
    ("a polarised part: its orientation was not checked against a datasheet", "polarity not checked"),
    ("this line has no designator, so no pins can be checked", "no designator"),
    ("", "not compared with a datasheet"),
])
def test_c9_pins_not_checked_says_its_reason_in_the_row(issues, short):
    cell = _st("{pins_status: 'not_checked', pins_issues: %s}" % json.dumps(issues),
               "{groups: [{id: 'g', lines: ['X1'], refs: ['U1'], count: 1}], later: []}")
    assert "Pins not checked" in cell and 'class="st-why"' in cell and ">%s<" % short in cell and "confirm-pins" in cell


def test_c9_a_part_asked_only_once_wired_stays_quiet():
    cell = _st("{pins_status: 'not_checked', pins_issues: 'no pin of this part is wired on a sheet yet: its pins were not checked'}",
               "{groups: [], later: [{line: 'X1'}]}")
    assert "Pins not checked" in cell and "st-why" not in cell and "warn" not in cell and "confirm-pins" not in cell


def test_c9_the_library_model_match_and_unverified_pins_say_why():
    w = "{groups: [{id: 'g', lines: ['X1'], refs: ['U1'], count: 1}], later: []}"
    cell = _st("{pins_status: 'verified', pins_basis: 'library_model'}", w)
    assert ">match the model, not a datasheet<" in cell
    cell = _st("{pins_status: 'unverified', pins_issues: 'the pins on the sheet changed since they were checked against the datasheet: press Re-check datasheets'}", w)
    assert "Verify pins" in cell and ">pins changed since the check<" in cell


# ---------------------------------------------------------------- boot.js with no project

def test_no_project_opens_the_create_a_project_start_in_the_browser():
    _browser("no_project_start.js", server="no_project_server.py")


def test_boot_has_no_demo_fallback():
    boot = (JS / "boot.js").read_text(encoding="utf-8")
    assert "'demo'" not in boot and "bootNoProject()" in boot


# ---------------------------------------------------------------- "Close Altium and retry" asks once

CLOSE_RETRY = """
  const asked = [], sent = [];
  askChoice = async o => { asked.push({kind: 'choice', title: o.title, text: o.text, yes: o.yes}); return true; };
  askConfirm = async o => { asked.push({kind: 'confirm', title: o.title}); return true; };
  api = async (url, body) => { sent.push({url, body}); return {summary: 'done'}; };
  refresh = async () => {}; loadAltium = () => {}; renderCenter = () => {}; pvPollStart = () => {}; pvPollStop = () => {};
  pvAltiumLinked = () => true;
  (async () => {
    %s
    await ACTIONS['altium-close-retry']({}, {step: %s, pid: '42', docs: 'Board.PcbDoc', known: '1'});
    console.log(JSON.stringify({asked, sent})); process.exit(0);
  })();
"""


def _close_retry(setup, step="'place'"):
    return json.loads(_ui(CLOSE_RETRY % (setup, step), extra=("js/views/pins.js", "js/views/previews.js")))


def test_close_and_retry_on_a_placed_board_is_one_question_with_both_facts():
    out = _close_retry("pcbOutline = {parts: 7};")
    assert len(out["asked"]) == 1 and out["asked"][0]["kind"] == "choice"         # before: this question, then "Place the parts again?"
    q = out["asked"][0]
    assert "not saved" in q["text"] and "7 placed parts" in q["text"] and "replaces it" in q["text"] and "Replacing removes the copper" in q["text"]
    assert q["title"] == "Close Altium and place the parts again?" and q["yes"] == "Close Altium, replace the placement"
    assert [x["url"] for x in out["sent"]] == ["/api/altium/place-check", "/api/altium/place"]     # 4.4: the read-only check, then the one Place
    assert out["sent"][-1]["body"]["replace"] is True and out["sent"][-1]["body"]["close_altium"] is True


def test_close_and_retry_repeats_the_hung_click_and_says_hand_moves_go_too():
    out = _close_retry("pcbOutline = {parts: 3}; pvLastRun.place = {ignoreHand: true, replace: true};")
    q = out["asked"][0]
    assert len(out["asked"]) == 1 and "the parts you moved by hand too" in q["text"]
    assert out["sent"][-1]["url"] == "/api/altium/place" and out["sent"][-1]["body"].get("ignore_hand") is True and out["sent"][-1]["body"]["replace"] is True


def test_close_and_retry_on_an_empty_board_asks_only_about_closing():
    out = _close_retry("pcbOutline = {parts: 0};")
    q = out["asked"][0]
    assert len(out["asked"]) == 1 and q["title"] == "Close Altium and retry?" and "not saved" in q["text"] and "Replacing" not in q["text"]
    assert [x["url"] for x in out["sent"]] == ["/api/altium/place-check", "/api/altium/place"]
    assert out["sent"][-1]["body"]["replace"] is False and out["sent"][-1]["body"]["close_altium"] is True


# ---------------------------------------------------------------- Next (Place) before the Layout page has read its outline

NEXT_PLACE = """
  const asked = [], sent = [];
  askConfirm = async o => { asked.push(o.text); return true; };
  api = async (url, body) => { sent.push({url, body}); return url === '/api/altium/outline' ? {parts: 4} : {summary: 'done'}; };
  refresh = async () => {}; loadAltium = () => {}; renderCenter = () => {}; pvPollStart = () => {}; pvPollStop = () => {}; pcbStatusHTML = () => '';
  go = () => {}; pvAltiumLinked = () => true; constraintTargetsOpen = () => [];
  S = {stages: [{id: 'pcb', state: 'not_started'}], now: []};
  (async () => {
    pcbOutline = %s;
    await ACTIONS['stage-next']({closest: () => null}, {stage: 'rules', to: 'pcb', run: 'place'});
    console.log(JSON.stringify({asked, sent})); process.exit(0);
  })();
"""


@pytest.mark.parametrize("outline", ["null", "{parts: 0}"])         # never read on this page load / read before the parts were placed
def test_next_place_reads_the_outline_before_it_runs(outline):
    out = json.loads(_ui(NEXT_PLACE % outline, extra=("js/views/pins.js", "js/views/previews.js")))
    urls = [s["url"] for s in out["sent"]]
    assert urls[0] == "/api/altium/outline" and urls[-1] == "/api/altium/place"
    assert len(out["asked"]) == 1 and "4 placed parts" in out["asked"][0]        # the question first, with the board as it is now
    assert out["sent"][-1]["body"]["replace"] is True
