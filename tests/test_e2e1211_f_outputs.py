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
         "let pvBusy='';let ALTIUM_DATA=null;")


def _run(tmp_path, code):
    (tmp_path / "t.js").write_text(code, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def _src(tmp_path, gate):
    gate_js = ("let S={exports:[]};const stageOf=()=>({gate:" + json.dumps(gate) + "});")
    head = OUT[OUT.index("function outGate"):OUT.index("function outBoardOpen")]
    why = OUT[OUT.index("const OUT_GATED_FILE"):OUT.index("const OUT_RISKY")] + OUT[OUT.index("function outWhyWords"):OUT.index("/* The gate as a chip")]
    plan = OUT[OUT.index("const OUT_REMAKE_NO"):OUT.index("// An in-page confirm dialog")]
    lin = OUT[OUT.index("const outOld"):OUT.index("function outLineage")]
    bom = BOM[BOM.index("const BOM_EXPORTS"):BOM.index("const BOM_STALE_MS")]       # the Export menu's one rule for BOM / CPL (exportBomWhy, exportCplWhy)
    return STUBS + gate_js + head + why + bom + lin + plan


LINKED = "ALTIUM_DATA={linked:{pcb_file:'b.PcbDoc',project_file:'p.PrjPcb'}};S.bom=[{}];"      # a BOM with lines and a board file linked
ROWS = [{"name": "p_cpl.csv", "lineage": {"status": "stale", "tool": "export_cpl"}},
        {"name": "p_BOM_jlc.csv", "lineage": {"status": "stale", "tool": "export_bom"}},
        {"name": "p_gerbers.zip", "lineage": {"status": "stale", "tool": "gerber_zip"}}]


@needs_node
def test_a_blocked_board_disables_only_the_gerber_row_make_again_with_the_headers_reason(tmp_path):
    why = "Not made yet: the board has unrouted nets."
    o = _run(tmp_path, _src(tmp_path, {"blocked": True, "why": why, "page": "pcb"}) + LINKED +
             f";process.stdout.write(JSON.stringify({json.dumps(ROWS)}.map(outRemakeBtn)))")
    assert " disabled" not in o[0] and " disabled" not in o[1]      # the CPL and the BOM never wait for the board's routing
    assert " disabled" in o[2] and why in o[2], o[2]
    o = _run(tmp_path, _src(tmp_path, None) + f";process.stdout.write(JSON.stringify({json.dumps(ROWS)}.map(outRemakeBtn)))")
    assert "No board linked" in o[0] and " disabled" in o[0] and "No BOM lines" in o[1] and " disabled" in o[1]      # the Export menu's own reasons


@needs_node
def test_an_open_board_leaves_the_row_buttons_enabled(tmp_path):
    o = _run(tmp_path, _src(tmp_path, None) + LINKED + f";process.stdout.write(JSON.stringify({json.dumps(ROWS)}.map(outRemakeBtn)))")      # BOM lines + linked board: nothing is gated
    assert not any(" disabled" in h for h in o)
    o = _run(tmp_path, _src(tmp_path, None) + LINKED + "S.bom=[];" + f"process.stdout.write(JSON.stringify({json.dumps(ROWS)}.map(outRemakeBtn)))")
    assert " disabled" not in o[0] and " disabled" not in o[2]      # no BOM lines greys only the BOM row, with its reason
    assert " disabled" in o[1] and "No BOM lines" in o[1], o[1]


def test_make_all_again_is_held_by_the_same_gate():
    seg = CHK[CHK.index("remake-all") - 400:CHK.index("remake-all") + 300]
    assert "outBlockWhy()" in seg


def test_the_outputs_header_never_shows_the_exports_path():
    head = OUT[OUT.index("function outHeader"):OUT.index("const outExportItems")]
    assert "exports_dir" not in head and "in exports/" in head


@needs_node
def test_g_export_menu_bom_and_cpl_items_use_the_same_gate(tmp_path):
    """BOM items wait only for BOM lines, the CPL only for a linked board file; the Gerber zip keeps the header's gate. A blocked board never greys a BOM or CPL."""
    why = "Not made yet: the board has unrouted nets."
    seg = OUT[OUT.index("const outExportItems"):OUT.index("function outRow")]
    tail = ";process.stdout.write(JSON.stringify(outExportItems()))"
    blocked = {"blocked": True, "why": why, "page": "pcb"}

    def items(gate, state):
        return {i["label"]: i for i in _run(tmp_path, _src(tmp_path, gate) + f"S.bom={state[0]};ALTIUM_DATA={state[1]};" + seg + tail)}
    it = items(blocked, ("[{}]", "{linked:{pcb_file:'b.PcbDoc'}}"))     # lines and a board file, but the board is unfinished: only the Gerber zip is held
    assert not it["BOM (JLC)"]["disabled"] and not it["BOM (generic)"]["disabled"] and not it["Pick and place (CPL)"]["disabled"]
    assert it["Gerber zip for JLC"]["disabled"] and it["Gerber zip for JLC"]["why"] == why
    it = items(None, ("[]", "null"))                    # a new project: no lines, no board
    assert it["BOM (JLC)"]["disabled"] and "No BOM lines" in it["BOM (JLC)"]["why"]
    assert it["Pick and place (CPL)"]["disabled"] and "No board linked" in it["Pick and place (CPL)"]["why"]
    assert not it["Gerber zip for JLC"]["disabled"]
