"""G-#9: ONE server count of the stock check: looked up N of M lines (K have no part number yet); each looked-up row shows its stock;
a row with no part number gets a one-click 'propose a part number' that goes to the agent as a normal proposal."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "skills"))
import check_availability as ca  # noqa: E402

BOM = (ROOT / "ui" / "js" / "views" / "bom.js").read_text(encoding="utf-8")


def _lines():
    return [{"key": "a", "refs": ["U1"], "mpn": "X1"},
            {"key": "b", "refs": ["R1", "R2"], "mpn": "—"},
            {"key": "c", "refs": ["C1"], "mpn": "-"},
            {"key": "d", "refs": ["D1"], "mpn": "Y2"},            # has an MPN, no supplier answered
            {"key": "e", "refs": ["J1"], "mpn": "", "lcsc": "C123"},     # a declared code is enough
            {"key": "f", "refs": ["X1"], "mpn": "Z", "dnp": True}]      # not fitted: not a line to look up


def test_count_is_one_number_set():
    res = [{"line": "a", "supplier": "LCSC", "stock": 5}, {"line": "a", "supplier": "Mouser", "error": "down"},
           {"line": "e", "supplier": "LCSC", "stock": 0}]
    c = ca.stock_count(_lines(), res)
    assert c == {"lines": 5, "looked_up": 2, "no_part_number": 2, "no_answer": 1}


def test_count_scoped_to_keys():
    c = ca.stock_count(_lines(), [{"line": "a", "supplier": "LCSC", "stock": 5}], {"a", "b"})
    assert c == {"lines": 2, "looked_up": 1, "no_part_number": 1, "no_answer": 0}


def test_a_line_whose_every_supplier_failed_is_not_looked_up():
    c = ca.stock_count(_lines(), [{"line": "a", "supplier": "LCSC", "error": "down"}], {"a"})
    assert c["looked_up"] == 0 and c["no_answer"] == 1


def test_run_skill_check_returns_the_count():
    s = (ROOT / "scripts" / "serve.py").read_text(encoding="utf-8")
    seg = s[s.index('if name == "check":'):s.index('if name == "verify":')]
    assert "stock_count" in seg


def test_ui_text_comes_from_the_server_count():
    seg = BOM[BOM.index("function bomStockEndText"):BOM.index("function bomFoot")]
    assert "Looked up" in seg and "no part number yet" in seg
    assert "got an answer" not in seg
    assert "bomStockEndText(asked" not in BOM


def test_rows_show_the_stock_number_and_part_less_rows_have_one_click():
    row = BOM[BOM.index("function bomRow"):BOM.index("function bomRow") + 3500]
    assert "bom-stock-n" in row and "bom-find-mpn" in row
    assert "onAct('bom-find-mpn'" in BOM
