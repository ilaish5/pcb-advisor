"""Lane M (final student E2E, S1-S2 confusions): one test per item, JS run in node where it is behaviour."""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = ROOT / "tests" / "e2e_js"
UI = ROOT / "ui" / "js"


def _node(name):
    if not shutil.which("node"):
        pytest.skip("node is not available")
    r = subprocess.run(["node", str(JS / name)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]


def test_m1_altium_notice_sits_by_the_gated_button():
    _node("m_gate.js")


def _ca():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    sys.path.insert(0, str(ROOT / "scripts" / "skills"))
    import check_availability
    return check_availability


def test_m2_stock_count_splits_in_stock_short_unknown():
    lines = [{"key": "a", "refs": ["U1"], "mpn": "X"}, {"key": "b", "refs": ["R1", "R2", "R3"], "mpn": "Y"},
             {"key": "c", "refs": ["C1"], "mpn": "Z"}, {"key": "d", "refs": ["D1"], "mpn": "-"}]
    supply = {"a": {"LCSC": {"stock": 5}}, "b": {"LCSC": {"stock": 2}, "Mouser": {"stock": 1}}}
    c = _ca().stock_count(lines, supply)
    assert (c["in_stock"], c["short"], c["lines"]) == (1, 1, 4)
    assert c["lines"] - c["in_stock"] - c["short"] == 2                         # unknown = the rest, said from the one count


def test_m2_end_text_says_the_three_numbers():
    js = (UI / "views" / "bom.js").read_text(encoding="utf-8")
    fn = js[js.index("function bomStockEndText"):js.index("function bomFoot")]
    assert "Stock checked:" in fn and "in_stock" in fn and "short" in fn and "unknown" in fn


def test_m4_findings_on_a_non_drawing_page_open_inline_in_the_page():
    led = (UI / "views" / "ledger.js").read_text(encoding="utf-8")
    fn = led[led.index("function ledgerAppendCard"):]
    fn = fn[:fn.index("\n}\n")]
    assert ".bom-view" in fn                      # the dock sits inside the BOM page's flex column, under the table
    css = (ROOT / "ui" / "styles" / "previews.css").read_text(encoding="utf-8")
    rule = [r for r in css.split("}") if ".fd-wrap" in r and "pv-fd-body" in r]
    assert rule and "position:static" in rule[0].replace(" ", "")      # opened, the list takes its own room: it never floats over the table


def test_m3_find_a_part_starts_or_says_why():
    _node("m_find_part.js")
