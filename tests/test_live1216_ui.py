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


# ---- 2. one line high at any width; what does not fit goes behind "N more", the lead stays readable
def test_c8_c20_c29_the_line_never_wraps_and_moves_what_does_not_fit_to_more():
    sync_api = pytest.importorskip("playwright.sync_api")
    chrome = "/opt/pw-browsers/chromium"
    with sync_api.sync_playwright() as p:
        try:
            b = p.chromium.launch(**({"executable_path": chrome} if pathlib.Path(chrome).exists() else {}))
        except Exception as e:      # no browser installed here
            pytest.skip(str(e))
        pg = b.new_page(viewport={"width": 1034, "height": 580})
        pg.set_content("<body><div id='view' style='width:1000px'></div></body>")
        pg.add_script_tag(path=str(JS / "kit.js"))
        pg.add_style_tag(path=str(UI / "styles" / "notices.css"))
        pg.evaluate("() => { window.nowList = () => [{id: 'lib'}]; }")       # the header's Now: what the lead answers
        items = """[{k: 'a', fact: 'now:lib', tone: 'warn', label: 'Create the Altium project first, then build the library', panel: '<p>a</p>'},
          {k: 's', result: true, label: 'Stock checked: 27 in stock, 0 short, 0 unknown. Looked up 27 of 27 lines.', panel: '<p>s</p>'},
          {k: 'findings', type: 'problem', label: '16 open findings', panel: '<p>f</p>'}, {k: 'x', label: 'Saved', panel: '<p>x</p>'}]"""
        for width in (1000, 520, 300):
            pg.evaluate("([w, js]) => { const v = document.getElementById('view'); v.style.width = w + 'px'; v.innerHTML = noticeArea('bom', eval(js)); naFitAll(); }", [width, items])
            row = pg.evaluate("""() => { const r = document.querySelector('.pv-status'), vis = [...r.children].filter(c => !c.hidden && c.offsetParent !== null);
              const lead = r.querySelector('.na-lead > span:not(.pv-dot)');
              return {h: r.offsetHeight, over: r.scrollWidth > r.clientWidth + 1, tops: [...new Set(vis.map(c => Math.round(c.getBoundingClientRect().top)))].length,
                      lead: lead.getBoundingClientRect().width, more: (r.querySelector('.na-more-btn:not([hidden])') || {}).innerText || '',
                      twins: [...document.querySelectorAll('.na-more [data-na-twin]:not([hidden])')].map(t => t.innerText.trim())}; }""")
            assert row["tops"] == 1 and not row["over"] and row["h"] <= 40, (width, row)              # one line high, nothing pushed out
            assert row["lead"] >= 120, (width, row)                                                   # "S." or "Cre..." is not readable
            if width == 300:
                assert row["more"].startswith("3 more") and len(row["twins"]) == 2, row             # what left the line is a row of "more"
        b.close()


# ---- 3. the answer of the last run in the line; a refused or failed run opens with its buttons
PREV = (JS / "views" / "previews.js").read_text(encoding="utf-8")


def test_c39_the_place_answer_reads_first_in_the_line():
    chip = PREV[PREV.index("function pvResultChip"):PREV.index("function pcbStatusHTML")]
    assert "label = String(c.head).replace(/^Altium:\\s*/, '')" in chip and "pvWarnLabel(groups, pvPlaceFindings()).replace(/^Place: /, '')" in chip
    head = chip.index("panel: `<p>${esc(c.head)}</p>${rest}")                      # 20/12: the whole sentence first (head, then its rest) ...
    acts = chip.index("<div class=\"acts\">${acts}</div>", head)                   # ... then the buttons, never between the two
    assert acts < chip.index("pvHistListHTML(n.history)", head)                    # C41: the buttons above the step log, not under it


def test_c36_c40_a_refused_or_failed_run_opens_its_panel():
    assert "if (nn && (nn.kind === 'bad' || nn.unsyncedOffer || nn.saveOffer || nn.outcome)) pvChipOpen[c.page] = c.page + ':step';" in PREV


@needs_node
def test_c40_a_failed_run_always_has_a_way_on(tmp_path):
    i, j = PREV.index("function pvNoteActs"), PREV.index("function pvStepNote")
    f = tmp_path / "a.js"
    f.write_text("const btn=(l,o)=>'['+l+']';let pvBusy='',S={};const PV_STEPS={place:{again:'Replace the existing placement'}};const pvAgainOf=s=>PV_STEPS[s].again;"
                 "const pvSaveOffer=()=>null,pvUnsyncedBtns=()=>'',pvSizeBtn=()=>'',pvIgnoreBtn=()=>'';\n" + PREV[i:j]
                 + "\nconsole.log(JSON.stringify(pvNoteActs({kind:'bad', step:'place', text:'designator R1 is over pad J1-3'}, 'pcb', true)));", encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert "[Try again]" in json.loads(r.stdout) and "Replace" not in json.loads(r.stdout) and "[Dismiss]" in json.loads(r.stdout)


# ---- 4. one next step: the Now, the lead and the filled button name the same action
SHELL = (JS / "shell.js").read_text(encoding="utf-8")


@needs_node
def test_c37_c43_c50_checking_pins_is_never_first_while_a_stage_step_is_open(tmp_path):
    line = SHELL[SHELL.index("const nowList = "):SHELL.index("\n", SHELL.index("const nowList = "))]
    f = tmp_path / "n.js"
    f.write_text("let S = {now: [{id: 'bom:pins', what: '14 parts pins to check'}, {id: 'stage:pcb', what: 'Route the board'}]};\n" + line
                 + "\nconst a = nowList().map(n => n.id); S = {now: [{id: 'bom:pins', what: 'x'}]};\nconsole.log(JSON.stringify([a, nowList().map(n => n.id)]));", encoding="utf-8")
    r = subprocess.run([NODE, str(f)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == [["stage:pcb", "bom:pins"], ["bom:pins"]]          # behind the nearer step; alone it is still the Now


@needs_node
def test_c9_c34_a_warning_or_a_fact_never_leads_beside_the_now_and_the_now_chip_does(tmp_path):
    out = _run("""
const nowList = () => [{id: 'stage:outputs'}];
const a = noticeArea('sch', [{k: 'saved', type: 'info', label: 'Saved · version 2', panel: '<p>s</p>'}, {k: 'w', tone: 'warn', label: 'Something to look at', panel: '<p>w</p>'}]);
const b = noticeArea('sch', [{k: 'w', tone: 'warn', label: 'Something to look at', panel: '<p>w</p>'}, {k: 'sch:gate', now: 'stage:outputs', tone: 'warn', label: 'Outputs wait: 18 pins to decide', panel: '<p>p</p>'}]);
console.log(JSON.stringify({a, b}));""", tmp_path)
    assert "na-lead" not in out["a"]                                                          # C9: "Saved" is not what to do next
    lead = re.search(r'<button[^>]*na-lead[^>]*>', out["b"]).group(0)
    assert 'data-k="sch:gate"' in lead and 'data-now="stage:outputs"' in lead                 # C48: the Now opens this chip (naOpenNow)
    assert 'data-now-lead="stage:outputs"' in out["b"]                                        # the header then does not repeat the words


def test_c47_c48_c42_outputs_names_the_pins_and_rules_makes_apply_the_call_to_action():
    out = _src("js/views/outputs.js")
    gate = _fn(out, "outBlockNote")
    assert gate.count("now: 'stage:outputs'") == 2 and "`${plural(items.length, 'open pin')} to decide`" in gate
    assert "onAct('now-open'" in SHELL and 'data-act="now-open"' in SHELL                   # on its own page the header's Now opens its notice
    rules = _fn(_src("js/views/rules.js"), "rulesHeader")
    assert "(nowHere ? pvStepBtn('rules', {kind: 'pri'}) : pvStepBtn('rules'))" in rules and "${linked && nowHere ? 'line' : 'pri'}" in rules


def test_c1_loading_sign_in_empty_sheet():
    """C1: the sheet holds a loading sign until the first render replaces it."""
    html = (UI / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<div class="view" id="view">(.*?)</div></div>', html, re.S)
    assert m and 'class="boot-wait" role="status"' in m.group(1)
    assert ".boot-wait{" in (UI / "styles" / "base.css").read_text(encoding="utf-8")


def test_c46_back_to_previous_placement_after_route():
    """C46: the route result offers Back too (only when the server knows an earlier placement) and says it removes the routing."""
    src = (UI / "js" / "views" / "previews.js").read_text(encoding="utf-8")
    assert "(n.step === 'place' || n.step === 'route') && n.kind !== 'bad'" in src
    assert "S.previous_placement && S.previous_placement.made" in src
    assert "this also removes the routing just made" in src
