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


def _browser(script, *extra):
    """Run one tests/e2e_js script in Chromium against the real UI server (skipped only when node or its playwright module is absent)."""
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(E2E / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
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
