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


M5_PROPS = [{"id": "p1", "status": "pending", "line": "L1", "changes": {"refs": ["R1", "R2", "R3"]}},
            {"id": "p2", "status": "pending", "line": "L2", "changes": {"mpn": "X"}},          # no refs: the BOM line's refs
            {"id": "p3", "status": "pending", "line": "L3", "changes": {"refs": ["U1"]}},
            {"id": "p4", "status": "pending", "line": "L4", "changes": {"deleted": True}},      # a delete is not a proposed part
            {"id": "p5", "status": "approved", "line": "L5", "changes": {"refs": ["C1"]}}]
M5_BOM = [{"key": "L2", "refs": ["C5", "C6"]}]


def test_m5_server_counts_lines_and_parts_in_one_function():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import stages
    assert stages.proposed_counts({"proposals": M5_PROPS, "bom": M5_BOM}) == {"lines": 3, "parts": 6}
    assert stages.count_words(1, 1) == "1 line, 1 part" and stages.count_words(3, 6) == "3 lines, 6 parts"
    st = stages.derive_stages if hasattr(stages, "derive_stages") else None
    src = (ROOT / "scripts" / "stages.py").read_text(encoding="utf-8")
    assert "proposed part')} waiting" not in src                       # the old "22 proposed parts" (it counted lines)


def test_m5_ui_one_words_function_and_one_counter():
    kit = (UI / "kit.js").read_text(encoding="utf-8")
    chat = (UI / "chat.js").read_text(encoding="utf-8")
    bom = (UI / "views" / "bom.js").read_text(encoding="utf-8")
    assert "function lineCountText" in kit and "lineCountText(rows.length" in kit          # the table's own total says it
    assert "function propCounts" in chat and "lineCountText(" in chat[chat.index("function propGroupTitle"):][:600]
    assert "propCounts(" in bom and "proposed part')} waiting" not in bom                  # the BOM headline uses the same counter
    assert "BOM line'" not in chat[chat.index("function propGroupTitle"):][:600]


def _bom_model(**kw):
    lines = [{"key": "a", "refs": ["R1", "R2"], "supply": None, "library": "review"},
             {"key": "b", "refs": ["U1"], "supply": {"LCSC": {"stock": 9, "unit_price": 0.1}}, "library": "ok"}]
    return {"idea": {"confirmed": True}, "bom": lines, "proposals": kw.get("proposals", [])}


def test_m7_bom_stage_says_approved_with_counts_and_no_next_stage_counts():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import stages
    st = stages.bom_stage(_bom_model())
    assert st["reason"] == "BOM approved: 2 lines, 3 parts"
    assert "library" not in st["reason"] and "not checked" not in st["reason"]       # next-stage counts live in the next stage
    waiting = stages.bom_stage(_bom_model(proposals=[{"id": "p", "status": "pending", "line": "z", "changes": {"refs": ["C1"]}}]))
    assert "approved" not in waiting["reason"].lower().replace("waiting for your approval", "")      # not every line is approved yet


def test_m7_header_item_names_one_next_step():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import stages
    from test_e2e1208_s1 import _all, _s
    model = _bom_model()
    sts = _all(bom=_s("bom", "in_progress", "BOM approved: 2 lines, 3 parts", "warn", 1, nxt={"label": "Review the BOM", "act": "go:bom"}),
               sch=_s("sch", "not_started", "Not drawn", "", 0, nxt={"label": "Draw the schematic", "act": "go:sch"}))
    now = stages.derive_now(model, sts, 0)
    assert now[0]["what"].startswith("BOM approved: 2 lines, 3 parts. Next: "), now[0]["what"]
    assert now[0]["what"].count("Next:") == 1


def test_m7_header_comes_back_after_an_agent_run():
    _node("m_header_reveal.js")
    chat = (UI / "chat.js").read_text(encoding="utf-8")
    run = chat[chat.index("  chatProg = null;\n  render(true);"):][:200]
    assert "pageHeaderReveal" in run


def test_m6_a_checkable_finding_closes_itself_when_its_condition_is_met(empty, monkeypatch):
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import ledger
    import store
    lines = [{"key": "a", "refs": ["U1"], "mpn": "", "lcsc": ""}, {"key": "b", "refs": ["R1"], "mpn": "-", "lcsc": "C1"}]
    monkeypatch.setattr(store, "bom_lines", lambda project: lines)
    it = ledger.add(empty, "k-pn", "hand_step", "JLC parts not searched", check={"type": "bom_part_numbers"})
    man = ledger.add(empty, "k-man", "hand_step", "Look at the antenna by hand")
    open_ids = [i["id"] for i in ledger.open_items(ledger.view(empty))]
    assert it["id"] in open_ids and man["id"] in open_ids                   # a line still has no part number
    lines[0]["mpn"] = "ABC123"                                              # a BOM change: every line has a supplier part number
    doc = ledger.view(empty)
    by = {i["id"]: i for i in doc["items"]}
    assert by[it["id"]]["state"] == "closed" and "automatically" in by[it["id"]]["history"][-1]["note"]
    assert by[man["id"]]["state"] == "open"                                 # no checkable condition: only the student closes it
    lines[0]["mpn"] = ""
    assert ledger.check_item(empty, by[it["id"]])["status"] == "fail"        # the check itself is not a one-way door


def _real_ic_project(empty):
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import store
    store.append(empty, "bom-log.jsonl", {"ts": store.now(), "by": "student", "line": "U1", "changes": {"refs": ["U1"], "value": "MCU", "mpn": "ABC123", "package": "QFN-32"}})
    store.write_sheet(empty, "01", {"id": "01", "title": "T", "sections": [], "parts": [
        {"ref": "U1", "pins": [{"num": "1", "name": "VDD", "net": "+3V3"}, {"num": "2", "name": "GND", "net": "GND"}]}]})
    return store


def test_m6_pins_read_fails_on_a_real_project_where_no_pins_were_read(empty):
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import ledger
    store = _real_ic_project(empty)
    assert store.pins_to_resolve(empty)                                      # the gate's own count: this part waits for its pins
    it = ledger.add(empty, "k-pins", "hand_step", "Pins not read", check={"type": "pins_read"})
    assert ledger.check_item(empty, it)["status"] == "fail"
    ledger.view(empty)
    assert ledger.open_items(ledger.load(empty))                            # reading the ledger never closes it


def test_m6_an_empty_bom_closes_nothing(empty):
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import ledger
    for typ in ("bom_part_numbers", "pins_read"):
        it = ledger.add(empty, "k-" + typ, "hand_step", "x " + typ, check={"type": typ})
        assert ledger.check_item(empty, it)["status"] == "not_checked"
    ledger.view(empty)
    assert len(ledger.open_items(ledger.load(empty))) == 2


def test_m7_while_proposals_wait_the_bom_item_keeps_its_reason():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import stages
    model = _bom_model(proposals=[{"id": "p", "status": "pending", "line": "z", "changes": {"refs": ["C1", "C2"]}}])
    st = stages.bom_stage(model)
    assert "waiting for your approval" in st["reason"] and "1 line, 2 parts" in st["reason"]


def test_m6_the_agent_may_name_the_check():
    assert "bom_part_numbers" in (ROOT / "runtime" / "AGENTS.md").read_text(encoding="utf-8")       # the agent is told it can name the check


def test_m8_the_unsourced_badge_says_what_is_missing():
    kit = (UI / "views" / ".." / "kit.js").read_text(encoding="utf-8")
    assert "tag('No source'" not in kit and "'Value not backed by a datasheet'" in kit
    tip = kit[kit.index("const NO_SOURCE_TIP = '"):].split("\n")[0]
    assert "\n" not in tip and tip.count(". ") == 0            # a one-line tooltip: one sentence
    assert "No source" not in (ROOT / "runtime" / "AGENTS.md").read_text(encoding="utf-8").split("tag on a card")[0][-60:]


def test_m9_the_idea_page_describes_the_board_in_the_chat_only():
    _node("m_idea_desc.js")


def test_m10_the_requirements_list_is_not_a_three_line_box():
    css = (ROOT / "ui" / "styles" / "idea.css").read_text(encoding="utf-8")
    rule = next(r for r in css.split("}") if ".idea-reqs{flex" in r)
    import re
    mn = int(re.search(r"min-height:(\d+)px", rule).group(1))
    mx = int(re.search(r"max-height:(\d+)%", rule).group(1))
    assert mn >= 240 and mx >= 50                      # room for the description, the size row and several requirements at once
    assert "ideaExpandBtn" in (UI / "views" / "idea.js").read_text(encoding="utf-8")      # a very long list keeps its 'Show all'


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
