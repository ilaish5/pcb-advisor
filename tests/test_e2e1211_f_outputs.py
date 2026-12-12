"""F-outputs-one-state / F-outputs-path: Outputs reads ONE gate; no absolute path in its header."""
import json
import pathlib
import shutil
import subprocess

import pytest

JS = pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views"
OUT = (JS / "outputs.js").read_text(encoding="utf-8")
BOM = (JS / "bom.js").read_text(encoding="utf-8")
CHK = (JS / "checks.js").read_text(encoding="utf-8")
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

STUBS = ("const esc=s=>String(s==null?'':s).replace(/&/g,'&amp;').replace(/\"/g,'&quot;').replace(/</g,'&lt;');const kesc=esc;"
         "const btn=(l,o)=>`<button data-act=\"${o.act||''}\" title=\"${esc(o.title||'')}\"${o.disabled?' disabled':''}>${esc(l)}</button>`;"
         "let pvBusy='';const ALTIUM_DATA=null;")


def _run(tmp_path, code):
    (tmp_path / "t.js").write_text(code, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _src(tmp_path, gate):
    gate_js = ("let S={exports:[]};const stageOf=()=>({gate:" + json.dumps(gate) + "});")
    head = OUT[OUT.index("function outGate"):OUT.index("function outBoardOpen")]
    why = OUT[OUT.index("function outBlockWhy"):OUT.index("const OUT_RISKY")]
    plan = OUT[OUT.index("const OUT_REMAKE_NO"):OUT.index("// An in-page confirm dialog")]
    lin = OUT[OUT.index("const outOld"):OUT.index("function outLineage")]
    return STUBS + gate_js + head + why + lin + plan


ROWS = [{"name": "p_cpl.csv", "lineage": {"status": "stale", "tool": "export_cpl"}},
        {"name": "p_BOM_jlc.csv", "lineage": {"status": "stale", "tool": "export_bom"}},
        {"name": "p_gerbers.zip", "lineage": {"status": "stale", "tool": "gerber_zip"}}]


@needs_node
def test_a_blocked_board_disables_every_row_make_again_with_the_headers_reason(tmp_path):
    why = "Not made yet: the board has unrouted nets."
    o = _run(tmp_path, _src(tmp_path, {"blocked": True, "why": why, "page": "pcb"}) +
             f";process.stdout.write(JSON.stringify({json.dumps(ROWS)}.map(outRemakeBtn)))")
    for h in o:
        assert " disabled" in h and why in h, h


@needs_node
def test_an_open_board_leaves_the_row_buttons_enabled(tmp_path):
    o = _run(tmp_path, _src(tmp_path, None) + f";process.stdout.write(JSON.stringify({json.dumps(ROWS)}.map(outRemakeBtn)))")
    assert not any(" disabled" in h for h in o)


def test_make_all_again_is_held_by_the_same_gate():
    seg = CHK[CHK.index("remake-all") - 400:CHK.index("remake-all") + 300]
    assert "outBlockWhy()" in seg


def test_the_outputs_header_never_shows_the_exports_path():
    head = OUT[OUT.index("function outHeader"):OUT.index("const outExportItems")]
    assert "exports_dir" not in head and "in exports/" in head


@needs_node
def test_g_export_menu_bom_and_cpl_items_use_the_same_gate(tmp_path):
    """BOM items wait only for BOM lines, CPL only for a placed board; the Gerber zip keeps the header's gate. A blocked board never greys a BOM."""
    why = "Not made yet: the board has unrouted nets."
    bom = BOM[BOM.index("const BOM_EXPORTS"):BOM.index("const BOM_STALE_MS")]
    seg = OUT[OUT.index("const outExportItems"):OUT.index("function outRow")]
    tail = ";process.stdout.write(JSON.stringify(outExportItems()))"
    blocked = {"blocked": True, "why": why, "page": "pcb"}

    def items(gate, state):
        return {i["label"]: i for i in _run(tmp_path, _src(tmp_path, gate) + f"S.bom={state[0]};S.last_place={state[1]};" + bom + seg + tail)}
    it = items(blocked, ("[{}]", "{ts:1}"))             # lines and a placed board, but the board is unfinished: only the Gerber zip is held
    assert not it["BOM (JLC)"]["disabled"] and not it["BOM (generic)"]["disabled"] and not it["Pick and place (CPL)"]["disabled"]
    assert it["Gerber zip for JLC"]["disabled"] and it["Gerber zip for JLC"]["why"] == why
    it = items(None, ("[]", "null"))                    # a new project: no lines, nothing placed
    assert it["BOM (JLC)"]["disabled"] and "No BOM lines" in it["BOM (JLC)"]["why"]
    assert it["Pick and place (CPL)"]["disabled"] and "No parts placed" in it["Pick and place (CPL)"]["why"]
    assert not it["Gerber zip for JLC"]["disabled"]
