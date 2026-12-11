"""E2E 11/12 E-#10: disabled step buttons say why, the Now menu has no duplicates, no machine path in UI text, DFM steps 2-4 locked until the zip exists."""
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


def test_dfm_page_never_shows_a_machine_path():
    checks = (JS / "views" / "checks.js").read_text(encoding="utf-8")
    guide = checks[checks.index("function dfmGuideHTML("):]
    guide = guide[:guide.index("\n}\n")]
    assert "dfmFolder" not in guide and "your Downloads folder" in guide


def test_dfm_steps_2_to_4_locked_until_the_zip_exists():
    checks = (JS / "views" / "checks.js").read_text(encoding="utf-8")
    guide = checks[checks.index("function dfmGuideHTML("):]
    guide = guide[:guide.index("\n}\n")]
    assert "const lock = !(dfmZip && dfmZip.exists)" in guide
    for step in ("Open jlcdfm.com and sign in", "Find my report"):
        seg = guide[guide.index(step):]
        assert "lock" in seg[:420], step
    assert "disabled: dfmLooking || lock" in guide


def test_next_schematic_reason_names_the_pending_proposals():
    shell = (JS / "shell.js").read_text(encoding="utf-8")
    assert "Approve the proposed parts first." in shell
