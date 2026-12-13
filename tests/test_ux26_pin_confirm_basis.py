"""UX 26 (C109, alti-S4): a confirm after comparing with the datasheet page is recorded as that, never as a blind accept; when the file
cannot be cited the student is told why before being asked; sheet notes tell the two apart; a stale note says "redraw needed"."""
import json
import subprocess

import model
import pin_decisions
import serve
import stages
import store
import workspace
from altium import draw
from test_altium_draw import SHEET, SYMS
from test_pin_decisions import _real_pdf
from test_unverified_pins import _sheet
from test_wave4_verify_fixes import _node_bin

PINS = (workspace.REPO / "ui" / "js" / "views" / "pins.js").read_text(encoding="utf-8")


def _pdf(project):
    src = store.pdir(project) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    _real_pdf(src / "ABCD1234.pdf")
    return [{"doc": "ABCD1234.pdf", "page": 3, "sha256": pin_decisions._sha256(src / "ABCD1234.pdf")}]


def _mark(project):
    return store.load_sheet(project, "01")["parts"][0].get("pins_source")


def test_a_page_check_is_marked_apart_from_an_accept_on_the_students_word(empty):
    _sheet(empty)
    pin_decisions.accept(empty, "U1", reason="Accept the risk: not critical")
    assert _mark(empty) == "student"
    r = pin_decisions.accept(empty, "U1", evidence=_pdf(empty))          # compared with the page afterwards: the record follows
    assert r["changed"] and r["decision"]["basis"] == "datasheet_page" and "page 3" in r["decision"]["reason"]
    assert _mark(empty) == "student_page"
    assert pin_decisions.accept(empty, "U1")["decision"]["basis"] == "datasheet_page"      # never downgraded


def test_the_drawn_heading_tells_a_page_check_from_an_accept():
    import copy
    sheet = copy.deepcopy(SHEET)
    sheet["parts"][0]["pins_source"] = "student_page"
    p = draw.plan_sheet(sheet, SYMS, "lib.SchLib", "sheet.SchDoc")
    head = [c[6] for c in p["commands"] if c[0] == "FRAME"][0]
    assert p["checked_pins"] == ["U1"] and p["accepted_pins"] == []
    assert "pins checked by student against datasheet: U1" in head and "not verified" not in head


def test_a_file_that_cannot_be_cited_says_why(empty):
    _sheet(empty)
    src = store.pdir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    (src / "ABCD1234.pdf").write_bytes(b"%PDF-1.4 x")
    (src / "ABCD1234.pdf.txt").write_text("Pin Functions\n1 VCC\n", encoding="utf-8")
    d = pin_decisions.confirm_data(empty, "U1")["docs"][0]
    assert d["citable"] is False and "cannot open this PDF" in d["cite_why"]
    _real_pdf(src / "ABCD1234.pdf")
    d = pin_decisions.confirm_data(empty, "U1")["docs"][0]
    assert d["citable"] is True and d["cite_why"] == ""


def test_the_on_your_word_question_says_why_and_offers_no_datasheet_match(tmp_path):
    why = PINS[PINS.index("const PINS_WHY"):]
    assert "datasheet" not in why[:why.index("];")].lower()
    fns = "".join(PINS[i:PINS.index("\n}\n", i) + 3] for i in [PINS.index("function pinsWordText(")])
    one = PINS[PINS.index("function pinsNoCite("):]
    script = one[:one.index("\n")] + "\n" + fns + (
        "process.stdout.write(JSON.stringify([pinsWordText({name: 'B.pdf', citable: false, cite_why: 'it is encrypted'}), pinsWordText(null)]));")
    if not _node_bin():
        assert "text: pinsWordText(doc)" in PINS          # no node: the source checks above and here still hold
        return
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([_node_bin(), str(tmp_path / "t.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    blocked, none = json.loads(r.stdout)
    assert blocked.startswith("B.pdf cannot be recorded as evidence: it is encrypted.") and "accepted risk" in blocked
    assert none.startswith("There is no datasheet page to record.")
    assert "text: pinsWordText(doc)" in PINS


class _Bridge:
    class BridgeError(Exception):
        code = None

    @staticmethod
    def draw_schematic(project, sheet=None, replace=False):
        store.append(project, "altium-log.jsonl", {"ts": store.now(), "op": "sheet-docs", "sheet_docs": {"01": "Main.SchDoc"}})
        return {"sheets": ["C:\\x\\Main.SchDoc"], "parts": 1, "nets": []}


def test_a_part_verified_after_the_draw_also_asks_for_a_redraw(empty):
    _sheet(empty)
    serve._drawn(_Bridge, empty, None, False)                          # drawn with "pins not checked against a datasheet: U1"
    assert _mark(empty) == "agent"
    sheet = store.load_sheet(empty, "01")
    sheet["parts"][0]["pins_source"] = "datasheet"                     # what refresh_pins_source writes after a verify
    store._write_text(store.netlist_dir(empty) / "01.json", json.dumps(sheet))
    assert store.redraw_needed(empty) == ["01"]


def test_a_sheet_note_that_no_longer_matches_asks_for_a_redraw(empty):
    _sheet(empty)
    serve._drawn(_Bridge, empty, None, False)
    assert store.redraw_needed(empty) == []
    pin_decisions.accept(empty, "U1", evidence=_pdf(empty))
    assert store.redraw_needed(empty) == ["01"]
    assert model.sheets(empty)[0]["redraw_needed"] is True
    store.append(empty, "altium-log.jsonl", {"ts": store.now(), "op": "draw-schematic", "sheet_docs": {"01": "Main.SchDoc"}})
    st = stages.sch_stage(empty, {"sheets": model.sheets(empty)})
    assert "redraw" not in st["reason"].lower() and st["next"]["label"] != "Draw again" and st["severity"] != "warn"
    serve._drawn(_Bridge, empty, None, True)
    assert store.redraw_needed(empty) == [] and "redraw_needed" not in model.sheets(empty)[0]
