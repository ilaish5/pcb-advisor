"""G-#9: ONE server count of the stock check: looked up N of M lines (K have no part number yet); each looked-up row shows its stock;
a row with no part number gets a one-click 'propose a part number' that goes to the agent as a normal proposal."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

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
    supply = {"a": {"LCSC": {"stock": 5}}, "e": {"LCSC": {"stock": 0}}, "f": {"LCSC": {"stock": 9}}}
    c = ca.stock_count(_lines(), supply)
    assert c == {"lines": 5, "in_stock": 1, "short": 1, "looked_up": 2, "no_part_number": 2, "no_answer": 1}


def test_a_keyed_run_and_a_full_run_say_the_same_count():
    # the keyed run (after an approval) only looks up some lines; the count is over the whole BOM either way
    supply = {"a": {"LCSC": {"stock": 5}}}
    assert ca.stock_count(_lines(), supply) == ca.stock_count(_lines(), dict(supply))
    assert ca.stock_count(_lines(), supply)["lines"] == 5


def test_a_line_with_no_stock_value_is_not_looked_up():
    c = ca.stock_count(_lines(), {"a": {"LCSC": {"stock": None}}})
    assert c["looked_up"] == 0 and c["no_answer"] == 3


def test_another_parts_stock_is_not_a_look_up():
    for rec in ({"stock": 900, "exact": False}, {"stock": 900, "code_mismatch": True}):
        c = ca.stock_count(_lines(), {"a": {"LCSC": rec}})
        assert c["looked_up"] == 0, rec                      # the row shows no stock for it either (bomStockNum)
    assert ca.stock_count(_lines(), {"a": {"LCSC": {"stock": 0, "exact": True}}})["looked_up"] == 1


def test_the_end_text_never_says_unasked_lines_got_no_answer():
    i = BOM.index("function bomStockEndText")
    fn = BOM[i:BOM.index("\n}\n", i)]
    assert "got no answer" not in fn                         # an auto check after an approval asks only the new lines
    assert "no stock answer yet" in fn


def test_run_skill_check_returns_the_count():
    s = (ROOT / "scripts" / "serve.py").read_text(encoding="utf-8")
    seg = s[s.index('if name == "check":'):s.index('if name == "verify":')]
    assert "stock_count" in seg and "supply_for" in seg


def test_ui_text_comes_from_the_server_count():
    seg = BOM[BOM.index("function bomStockEndText"):BOM.index("function bomFoot")]
    assert "Looked up" in seg and "no part number yet" in seg
    assert "got an answer" not in seg
    assert "bomStockEndText(asked" not in BOM


def test_rows_show_the_stock_number_and_part_less_rows_have_one_click():
    row = BOM[BOM.index("function bomRow"):BOM.index("function bomRow") + 3500]
    assert "bom-stock-n" in row and "bom-find-mpn" in row
    assert "onAct('bom-find-mpn'" in BOM


def test_the_row_stock_number_skips_another_parts_stock(tmp_path):
    from test_wave4_verify_fixes import _run
    fn = BOM[BOM.index("function bomStockNum"):BOM.index("function bomRow")]
    js = ("const SUPS = ['LCSC','Mouser','DigiKey'];\n" + fn + "\n"
          "const both = {supply: {LCSC: {stock: 100, exact: true}, Mouser: {stock: 9000, exact: false}}};\n"
          "const mism = {supply: {LCSC: {stock: 7, code_mismatch: 'other part'}}};\n"
          "console.log(JSON.stringify([bomStockNum(both), bomStockNum(mism), bomStockNum({supply: null})]));")
    assert _run(js, tmp_path) == [100, None, None]
