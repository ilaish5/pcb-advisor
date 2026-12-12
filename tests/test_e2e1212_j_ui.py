"""Lane J3/J4: the Export menu has ONE renderer for its BOM items and ONE gate on every page; a gated menu item is greyed.
The static checks always run; the browser check runs only when node and its playwright module exist."""
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = ROOT / "tests" / "e2e_js"
UI = ROOT / "ui"


def test_both_pages_build_the_bom_export_items_with_the_one_function():
    bom = (UI / "js" / "views" / "bom.js").read_text(encoding="utf-8")
    out = (UI / "js" / "views" / "outputs.js").read_text(encoding="utf-8")
    assert "function exportBomItems()" in bom and "...exportBomItems()" in bom and "...exportBomItems()" in out
    assert "BOM_EXPORTS.jlc" not in out and "BOM_EXPORTS.generic" not in out       # no second copy of the two items
    body = bom.split("function exportBomItems()")[1].split("\n}")[0]
    assert "outBlockWhy" not in body and "exportBomWhy()" in body       # a BOM never waits for the board
    assert "outBlockWhy" not in bom.split("const exportCplWhy")[1].split("\n")[0]
    assert "exportBomWhy()" in (UI / "js" / "palette.js").read_text(encoding="utf-8")


def test_a_gated_menu_item_is_greyed():
    css = (UI / "styles" / "base.css").read_text(encoding="utf-8")
    assert re.search(r'\.menu button\[aria-disabled="true"\]\{[^}]*opacity:\.5', css)


def _node_ok():
    return bool(shutil.which("node")) and subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode == 0


def test_export_menu_gate_find_a_part_and_missing_refs_in_the_page():
    if not _node_ok():
        pytest.skip("node or its playwright module is not available")
    srv = subprocess.Popen([sys.executable, str(JS / "chat_stream_server.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                           env={**os.environ, "U02_LIFETIME": "120"})
    try:
        url = srv.stdout.readline().strip()
        assert url.startswith("http://127.0.0.1:"), srv.stderr.read() if srv.poll() is not None else url
        r = subprocess.run(["node", str(JS / "j_export_find_missing.js"), url], capture_output=True, text=True, timeout=110)
        assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]
    finally:
        srv.kill()


def test_one_rule_for_the_cpl_menu_item_its_handler_and_the_make_again_rows():
    out = (UI / "js" / "views" / "outputs.js").read_text(encoding="utf-8")
    bom = (UI / "js" / "views" / "bom.js").read_text(encoding="utf-8")
    handler = out.split("onAct('gen-cpl'")[1].split("onAct('gen-gerber-zip'")[0]
    assert "exportCplWhy()" in handler and "outBlockWhy" not in handler        # the board's routing never blocks a CPL
    blk = out.split("function outRemakeBlock")[1].split("function outRemakeBtn")[0]
    assert "exportBomWhy()" in blk and "exportCplWhy()" in blk and blk.count("outBlockWhy()") == 1      # only the Gerber row keeps the header's gate
    assert "last_place" not in bom.split("const exportCplWhy")[1].split("\n")[0]       # a board placed by hand counts: the file is what is read
    assert "linked.pcb_file" in bom.split("const exportCplWhy")[1].split("\n")[0]
