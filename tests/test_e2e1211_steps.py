"""E2E 11/12 E-#10: disabled step buttons say why, the Now menu has no duplicates, no machine path in UI text, DFM steps 2-4 say they need a zip and are never locked."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

UI = pathlib.Path(__file__).resolve().parent.parent / "ui"
JS = UI / "js"


def _node(prog):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    r = subprocess.run([node, "-e", prog], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _fn(path, name):
    src = path.read_text(encoding="utf-8")
    return re.search(r"function " + name + r"\(.*?\n\}\n", src, re.S).group(0)


def test_disabled_step_button_shows_its_reason_visibly():
    kit = (JS / "kit.js").read_text(encoding="utf-8")
    fn = re.search(r"function kitWhyNote\(.*?\n\}\n", kit, re.S).group(0)
    disabled = '<button type="button" class="btn line" aria-disabled="true" data-why="Approve the proposed parts first." data-act="stage-next"><span>Next: Schematic</span></button>'
    enabled = '<button type="button" class="btn pri" data-act="stage-next"><span>Next: BOM</span></button>'
    out = _node(fn + "\nconsole.log(JSON.stringify([kitWhyNote(%s), kitWhyNote(%s), kitWhyNote('')]));" % (json.dumps(disabled), json.dumps(enabled)))
    assert "Approve the proposed parts first." in out[0] and out[1] == "" and out[2] == ""
    assert "kitWhyNote(next) || kitWhyNote(primary)" in kit


def test_now_menu_has_no_duplicates_and_not_the_current_page():
    fn = _fn(JS / "shell.js", "nowRest")
    now = [{"id": "stage:pcb", "what": "Place parts", "page": "pcb"},
           {"id": "stage:bom", "what": "Review the BOM", "page": "bom"},
           {"id": "stage:sch", "what": "Place parts", "page": "sch"},
           {"id": "stage:rules", "what": "Rules", "page": "rules"},
           {"id": "bom:proposals", "what": "2 proposed parts waiting", "page": "bom"}]
    out = _node(fn + "\nconsole.log(JSON.stringify(nowRest(%s, 'bom').map(n => n.id)));" % json.dumps(now))
    assert out == ["stage:rules", "bom:proposals"]      # the 2nd "Place parts" and the BOM stage (we are on it) are gone; the first item is the header's


def test_dfm_module_never_shows_a_machine_path():
    checks = (JS / "views" / "checks.js").read_text(encoding="utf-8")
    assert not re.search(r"(toast|esc)\([^)\n]*\$\{[^}]*(folder|dfmFolder)", checks), "no folder path in a toast or in markup"
    assert "Your Downloads folder was not found." in checks
    guide = checks[checks.index("function dfmGuideHTML("):]
    assert "dfmFolder" not in guide[:guide.index("\n}\n")]


def test_dfm_steps_2_to_4_say_what_they_need_and_stay_open():
    checks = (JS / "views" / "checks.js").read_text(encoding="utf-8")
    fn = re.search(r"function dfmGuideHTML\(.*?\n\}\n", checks, re.S).group(0)
    prog = ("const esc = s => String(s), icon = () => '', btn = (l, o) => `<button data-l=\"${l}\"${o && o.disabled ? ' aria-disabled=\"true\"' : ''}></button>`;"
            "const section = (t, b) => b, dfmZipSync = () => {}, outBlockWhy = () => '', dfmZipBody = () => '', dfmStep = (t, a, b) => `<li>${t}|${a}|${b}</li>`;"
            "const DFM_JLC = 'https://jlcdfm.com'; let dfmZipBusy = false, dfmLooking = false, dfmZip = null;" + fn
            + "const a = dfmGuideHTML(true); dfmZip = {exists: true}; const b = dfmGuideHTML(true); console.log(JSON.stringify([a, b]));")
    a, b = _node(prog)

    def locked(html, label):
        return f'data-l="{label}" aria-disabled="true"' in html
    for page in (a, b):        # the student may have exported the Gerbers by hand: no zip of ours is no reason to lock the site or the report
        assert not locked(page, "Open jlcdfm.com") and not locked(page, "Find my report") and 'href="https://jlcdfm.com"' in page
    assert "or your own from Altium" in a and "or your own from Altium" not in b


def test_outputs_header_never_shows_a_machine_path():
    fn = _fn(JS / "views" / "outputs.js", "outHeader")
    prog = ("const S = {exports_dir: 'C:\\\\Users\\\\x\\\\projects\\\\p\\\\exports'}; const outLinked = () => false, outOld = () => [], outOutjobBtn = () => '', outAltiumBtn = () => '', outExportItems = () => [], menu = () => '',"
            " vhNext = () => '', metaLine = a => a.map(i => i.label + '|' + (i.title || '')).join(';'), viewHeader = o => o.meta || '';"
            + fn + "\nconsole.log(JSON.stringify(outHeader([{name: 'a.csv'}], false)));")
    out = _node(prog)
    assert "in exports/" in out and "C:" not in out and "Users" not in out


