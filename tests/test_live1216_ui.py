"""Live round 16/12 (docs/e2e-2026-12-16): the UI faults found at a 1034x580 window. Read from the UI source and run in node (kit.js notice area)."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

UI = pathlib.Path(__file__).resolve().parent.parent / "ui"
JS = UI / "js"
KIT = (JS / "kit.js").read_text(encoding="utf-8")
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(not NODE, reason="node is not installed")


def _src(rel):
    return (UI / rel).read_text(encoding="utf-8")


def _fn(text, name):
    i = text.index(f"function {name}(")
    return text[i:text.index("\n}\n", i) + 3]


def _area():
    i = KIT.index("const NA_OPEN")
    return KIT[i:KIT.index("/* The open state of a page's area", i)]


STUBS = ("const kesc=s=>String(s).replace(/&/g,'&amp;').replace(/\"/g,'&quot;').replace(/</g,'&lt;');const esc=kesc;"
         "const kattrs=o=>Object.entries(o).filter(([k,v])=>v!=null&&v!==false).map(([k,v])=>` data-${k}=\"${kesc(v)}\"`).join('');"
         "const btn=(l,o)=>`<button class=\"btn ${(o||{}).kind||''}\"${kattrs({act:(o||{}).act,path:(o||{}).path})}>${l}</button>`;"
         "let mainItem={kind:'stage',stage:'bom'};let drawn=0;const renderCenter=()=>{drawn++;};const $=()=>null;")


def _run(body, tmp_path):
    f = tmp_path / "t.js"
    f.write_text(STUBS + _area() + "\n" + body, encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# ---- 1. a failed action always shows its error, with the way on
@needs_node
def test_c25_a_failed_altium_action_stays_in_the_line_with_its_panel_open(tmp_path):
    out = _run("""
const ok = naFail('A second Altium was started (X2.EXE process 3796, 6728). Close the extra Altium window and run the step again.');
const html = noticeArea('bom', [{k: 'bom:lib', tone: 'warn', label: 'Create the Altium project first', panel: '<p>x</p>'}]);
console.log(JSON.stringify({ok, drawn, html}));""", tmp_path)
    assert out["ok"] and out["drawn"] == 1
    row = out["html"][:out["html"].index("</div>")]
    assert "A second Altium was started" in row and "na-fail" in row                        # the server's words in the line itself
    panel = re.search(r'<div class="pv-status-panel" id="pvsp-bom-fail"[^>]*>', out["html"]).group(0)
    assert "hidden" not in panel                                                              # open at once
    assert 'data-act="na-fail-dismiss"' in out["html"]


@needs_node
def test_c26_c27_a_folder_that_holds_a_project_is_linked_in_place(tmp_path):
    out = _run("""
naFail('C:\\\\Users\\\\Public\\\\Documents\\\\Altium\\\\Final-E2E already holds an Altium project; I never overwrite one. Link it instead.');
console.log(JSON.stringify({html: noticeArea('bom', [])}));""", tmp_path)
    assert 'data-act="altium-link"' in out["html"] and 'data-path="C:\\Users\\Public\\Documents\\Altium\\Final-E2E"' in out["html"]
    assert "Link this project" in out["html"]


def test_every_altium_action_failure_reaches_the_line():
    core = _src("js/core.js")
    inner = _fn(core, "apiInner")
    assert "naFail(data.error" in inner and "ALTIUM_STEP_PATHS" in inner                       # a POST to /api/altium/* that is not a run of its own
    prev = _src("js/views/previews.js")
    for name in ("altium-save-board", "altium-reload-board"):
        i = prev.index(f"onAct('{name}'")
        assert "naFail(t)" in prev[i:i + 600], name
    pages = _src("js/views/pages.js")
    run = _fn(pages, "altiumCreateRun")
    assert "btn('Try again'" in run and "naFailActs(NA_FAIL.text)" in run
    assert "onAct('na-fail-dismiss'" in pages
