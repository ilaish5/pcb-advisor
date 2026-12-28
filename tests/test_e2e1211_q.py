"""Lane Q (simplify): the counts come from the server; no browser-made fallback number."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from ui_whole import ui_source

UI = Path(__file__).resolve().parent.parent / "ui"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _js(path):
    return (UI / path).read_text(encoding="utf-8")


def _run(files, body):
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(ui_source(*files) + body)
    r = subprocess.run([shutil.which("node"), fh.name], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


# ---- Q-#4 ----
@needs_node
def test_q4_state_without_the_server_count_shows_no_browser_made_number():
    out = _run(["js/kit.js", "js/core.js", "js/shell.js", "js/views/idea.js", "js/views/pins.js", "js/views/checks.js"], """
S = {sheets: [{}, {}, {altium: true}], idea: {agreed: [{topic: 'A', text: 'a', status: 'proposed'}]},
  bom: [{key: 'U9', refs: ['U9'], pins_status: 'not_checked'}],
  checks: [{stem: 'r1', triage_count: 4}]};
triageMap['r1'] = [{verdict: 'real'}, {verdict: 'unknown'}];
const a = sheetCounts().total, b = ideaOpenCount(), c = dfmUnverifiedCount(), t = dfmTotals();
S.stage_sheets = {plan: 3, altium: 1, total: 3};
console.log(JSON.stringify({a, b, c, known: t.known, n: t.n, sheets: sheetCounts().total}));
""")
    assert out == {"a": 0, "b": 0, "c": 0, "known": False, "n": 0, "sheets": 3}


@needs_node
def test_q4_dfm_totals_are_the_servers_per_report_numbers():
    out = _run(["js/kit.js", "js/core.js", "js/shell.js", "js/views/checks.js"], """
S = {checks: [{stem: 'a', triage_count: 5, triage_open: 2, triage_real: 1}, {stem: 'b', triage_count: 1, triage_open: 0, triage_real: 0}]};
triageMap['a'] = [{verdict: 'real'}];
console.log(JSON.stringify(dfmTotals()));
""")
    assert out == {"n": 6, "open": 2, "real": 1, "known": True}


def test_q4_the_browser_counters_are_gone():
    shell, idea, checks = _js("js/shell.js"), _js("js/views/idea.js"), _js("js/views/checks.js")
    assert "rows.filter(s => !s.altium)" not in shell
    assert "ideaBulkCounts().accept" not in idea
    assert "dfmUnverified().length" not in checks
    assert "triageMap[c.stem]" not in checks.split("function dfmTotals")[1].split("function dfmRemakeAll")[0]


def test_q4_a_triage_summary_carries_every_count():
    import dfm
    rows = [{"section": "s", "check": "c", "verdict": "real"}, {"section": "s", "check": "d", "verdict": "unknown"}]
    s = dfm.triage_summary(rows)
    assert s["triage_count"] == 2 and s["triage_open"] == 1 and s["triage_real"] == 1


# ---- Q-#5 ----
@needs_node
def test_q5_the_now_item_is_said_once_on_its_own_page():
    out = _run(["js/kit.js", "js/core.js", "js/shell.js"], """
S = {now: [{id: 'pcb:place', what: 'Place the parts', why: 'x', page: 'pcb'}, {id: 'idea:waiting', what: '3 proposals', page: 'idea', n: 3}]};
const header = nowHeaderHTML('pcb');
console.log(JSON.stringify({
  headerHas: header.includes('Place the parts'),
  ownChip: nowChip('pcb:place', 'pcb'),
  withPanel: !!nowChip('pcb:place', 'pcb', {panel: '<p>own</p>'}),
  other: !!nowChip('idea:waiting', 'pcb'),
  second: !!nowChip('idea:waiting', 'idea')}));
""")
    assert out == {"headerHas": True, "ownChip": None, "withPanel": True, "other": True, "second": True}


def test_q5_the_top_chip_helper_is_gone():
    assert "nowTopChip" not in _js("js/shell.js") + _js("js/views/previews.js")


# ---- Q-#6 ----
def test_q6_only_outputs_posts_the_gerber_zip():
    import re
    checks, outputs = _js("js/views/checks.js"), _js("js/views/outputs.js")
    assert not re.search(r"api\('/api/jlc/gerber-zip', \{", checks)          # DFM never makes it (its GET only reads what is on disk)
    assert "dfmMakeZip" not in checks + outputs and "act: 'dfm-zip'" not in checks and "onAct('dfm-zip'" not in checks
    assert len(re.findall(r"api\('/api/jlc/gerber-zip', \{\}", outputs)) == 1       # one maker, used by the Export menu and the remake


@needs_node
def test_q6_dfm_step_one_shows_done_or_links_to_outputs():
    out = _run(["js/kit.js", "js/core.js", "js/shell.js", "js/views/checks.js"], """
const outBlockWhy = () => '', outBoardOpen = () => '', outBoardKind = () => '', outFull = t => t, outAgo = t => t;
S = {exports: [], now: []};
dfmZipAsked = true; dfmZipTried = '';
const a = dfmGuideHTML(false);
dfmZip = {exists: true, zip: 'p_gerbers.zip', files: [{name: 'a.GTL'}], missing: [], generated: '2026-12-01T10:00:00'};
const b = dfmGuideHTML(false);
console.log(JSON.stringify({a, b}));
""")
    for k in ("a", "b"):
        assert 'data-act="dfm-zip"' not in out[k]
    assert 'data-act="jlc-order-zip"' in out["a"] and "Download for JLC (zip)" in out["a"] and "Make it on Outputs" not in out["a"] and "dfm-step done" not in out["a"].split("</li>")[0]
    assert "dfm-step done" in out["b"].split("</li>")[0]


# ---- Q-#9 ----
def test_q9_the_step_list_is_not_a_toggle():
    checks = _js("js/views/checks.js")
    assert "dfm-guide" not in checks.replace("id: 'dfm-guide'", "") and "dfmGuide " not in checks and "dfmGuide=" not in checks
    assert "How to check at JLC" in checks and "Hide how to check" not in checks
    assert "dfmGuideHTML(false)" in checks and "dfmGuide ?" not in checks


@needs_node
def test_q9_one_step_list_with_a_report_and_without():
    out = _run(["js/kit.js", "js/core.js", "js/shell.js", "js/views/checks.js"], """
const outBlockWhy = () => '', outBoardOpen = () => '', outBoardKind = () => '', outFull = t => t, outAgo = t => t;
S = {exports: [], now: [], checks: []};
dfmZipAsked = true; dfmZipTried = '';
const none = dfmGuideHTML(true), withReport = dfmGuideHTML(false);
console.log(JSON.stringify({none, withReport, hasMenu: false}));
""")
    assert out["none"].count('<li class="dfm-step') == 4 and out["withReport"].count('<li class="dfm-step') == 4
    assert "dfm-guide" not in out["withReport"].replace('id="dfm-guide"', "") and not out["hasMenu"]


def test_q9_an_unknown_origin_file_carries_no_label():
    outputs = _js("js/views/outputs.js")
    assert "Origin unknown" not in outputs and "No record" not in outputs.split("const OUT_LIN")[1].split("\n")[0]


# ---- Q-#4b: the save and the accept bring the server's counts back ----
@needs_node
def test_q4b_dfm_save_and_accept_apply_the_servers_counts():
    out = _run(["js/kit.js", "js/core.js", "js/shell.js", "js/views/checks.js"], """
S = {checks: [{stem: 'a', triage_count: 2, triage_open: 2, triage_real: 0}]};
triageMap['a'] = [{verdict: 'unknown'}, {verdict: 'unknown'}];
const calls = [];
api = async (path, body) => { calls.push(path); return path === '/api/checks/triage'
  ? {sig: 's1', summary: {triage_count: 2, triage_open: 0, triage_real: 1}}
  : {triage: [{verdict: 'real'}, {verdict: 'real'}], sig: 's2', summary: {triage_count: 2, triage_open: 0, triage_real: 2}}; };
renderCenter = () => {}; renderNav = () => {};
(async () => {
  await dfmSave('a');
  const a = dfmTotals();
  await ACTIONS['dfm-accept']({}, {stem: 'a', idx: '0'});
  console.log(JSON.stringify({a, b: dfmTotals(), calls}));
})();
""")
    assert out["a"] == {"n": 2, "open": 0, "real": 1, "known": True}
    assert out["b"] == {"n": 2, "open": 0, "real": 2, "known": True}


def test_q4b_the_save_and_accept_responses_carry_the_summary():
    serve_src = (Path(__file__).resolve().parent.parent / "scripts" / "serve.py").read_text(encoding="utf-8")
    for route in ("/api/checks/triage", "/api/checks/accept-suggestion"):
        block = serve_src.split('if path == "%s":' % route)[-1].split("\n        if path ==")[0]
        assert '"summary": dfm.triage_summary(saved)' in block, route
