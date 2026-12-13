"""UX 10 (C33, C38): approving proposals runs one stock check for lines with no answer; a superseded proposal reads "Replaced", not
"Rejected"; the "Check stock for the whole BOM" chip is gone once every line is checked."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_wave4_verify_fixes import _run  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _src(name):
    return (ROOT / "ui/js" / name).read_text(encoding="utf-8")


def test_superseded_card_reads_replaced(tmp_path):
    chat = _src("chat.js")
    i = chat.index("function diffHTML"); j = chat.index("\n}\n", i) + 3
    k = chat.index("function propsHTML"); m = chat.index("\n}\n", k) + 3
    js = ("const esc = s => String(s ?? ''), icon = n => '<i ' + n + '>', btn = () => '', tag = () => '', chip = () => '';\n"
          "const propChangedKeys = () => ['mpn'], propDelete = () => null, propLabel = k => k, propLower = s => s, propPlural = () => '', lineByKey = () => null, propDeleteHTML = () => '', propKeyLabel = (p, k) => k;\n"
          + chat[i:j] + "\nlet S = {proposals: []}; const propDelete2 = 0;\n"
          "const one = {id: 'p1', status: 'rejected', decided_by: 'superseded', line: 'SW1', new: true, changes: {}};\n"
          "const human = {id: 'p2', status: 'rejected', decided_by: 'student', line: 'D1', new: true, changes: {}};\n"
          "console.log(JSON.stringify({a: diffHTML(one), b: diffHTML(human)}));")
    out = _run(js, tmp_path)
    assert "Replaced:" in out["a"] and "Rejected" not in out["a"]
    assert "Rejected:" in out["b"]
    src = chat[k:m]
    assert "decided_by === 'superseded'" in src and "Replaced:" in src


def test_check_stock_chip_hidden_when_nothing_left_to_check():
    chat = _src("chat.js")
    i = chat.index("function chatSuggestionItems")
    fn = chat[i:chat.index("/* A chip shows in the language", i)]      # the whole function (S1 added lines before the stock filter, so a fixed 2500-character window no longer reached it)
    assert "stocked" in fn
    assert "S.totals.checking === 0" in fn and "'Check stock for the whole BOM'" in fn


def test_approval_triggers_one_stock_check_for_unchecked_lines(tmp_path):
    bom = _src("views/bom.js")
    i = bom.index("const bomWantsStock"); j = bom.index("onAct('compare'")
    js = ("const qty = l => (l.dnp || l.nobuy) ? 0 : (l.refs || []).length; let bomChecking = false, calls = 0; let S = {bom: []};\n"
          "async function bomCheckStock() { calls++; }\n" + bom[i:j] +
          "\nconst L = (o) => Object.assign({refs: ['R1'], mpn: 'X', supply: null}, o);\n"
          "const res = {};\n"
          "S.bom = [L({supply: {}})]; bomAutoCheckAfterApproval(); res.none = calls;\n"
          "S.bom = [L({mpn: ''}), L({dnp: true})]; bomAutoCheckAfterApproval(); res.nolookup = calls;\n"
          "S.bom = [L({supply: {}}), L({})]; bomAutoCheckAfterApproval(); res.one = calls;\n"
          "bomChecking = true; bomAutoCheckAfterApproval(); res.busy = calls;\n"
          "console.log(JSON.stringify(res));")
    assert _run(js, tmp_path) == {"none": 0, "nolookup": 0, "one": 1, "busy": 1}
    assert "bomAutoCheckAfterApproval" in _src("core.js") and "bomAutoCheckAfterApproval" in _src("chat.js")
