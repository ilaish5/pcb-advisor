"""H-outputs-reason: while the board gate holds, every Outputs row and menu item the board can block (the Gerber zip) carries the header's reason; BOM and CPL read the Export menu's own rule (outBlockWhy), tooltip included."""
import json
import pathlib
import shutil
import subprocess

import pytest

from tests.test_e2e1211_f_outputs import OUT, _src

KIT = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "kit.js").read_text(encoding="utf-8")
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
WHY = "Not made yet: the board has unrouted nets."
GATE = {"blocked": True, "why": WHY, "page": "pcb"}


def _run(tmp_path, code):
    (tmp_path / "t.js").write_text(code, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _kit():
    return KIT[KIT.index("function kattrs"):KIT.index("function btn")]


@needs_node
def test_gerber_row_that_needs_altium_says_the_header_reason_when_gated(tmp_path):
    row = {"name": "p_gerbers.zip", "lineage": {"status": "stale", "tool": "gerber_zip", "needs_generate": True}}
    o = _run(tmp_path, _src(tmp_path, GATE) + f";process.stdout.write(JSON.stringify([outRemakeBtn({json.dumps(row)})]))")
    assert WHY in o[0] and "Generate the outputs in Altium first" not in o[0]


@needs_node
def test_every_export_menu_item_has_the_reason_as_tooltip(tmp_path):
    pre = "S.bom=[{}];ALTIUM_DATA={linked:{pcb_file:'b.PcbDoc'}};const KIT_ICONS={};"       # BOM lines and a board file: only the Gerber zip is held by the gate
    seg = OUT[OUT.index("const outExportItems"):OUT.index("function outRow")]
    menu_src = KIT[KIT.index("function menu("):KIT.index("function tag(")]
    code = (_src(tmp_path, GATE) + pre + _kit() + menu_src + seg +
            ";process.stdout.write(JSON.stringify(menu({label:'Export'}, outExportItems())))")
    html = _run(tmp_path, code)
    assert html.count(f'title="{WHY}"') == 2, html      # B3: the JLC zip and the Gerber zip; the BOM and CPL items carry their own reasons (or none)
