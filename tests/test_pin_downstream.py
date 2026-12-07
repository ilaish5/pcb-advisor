"""Pin decisions downstream (W2-B): the accepted risk stays visible in the sheet, the drawn heading, the order check and the manifest;
rule 11 of AGENTS.md says what the gate does; a guessed pinout warns when it is written."""
import copy
import json
import pathlib

import order_check
import partlib
import pin_decisions
import render_sheet
import store
from altium import draw
from test_altium_draw import SHEET, SYMS
from test_unverified_pins import _sheet

REPO = pathlib.Path(__file__).resolve().parent.parent


def test_rules_match_gate():
    """Rule 11: R/C/L/crystal never ask; connectors, diodes and LEDs are confirmed before ordering (a warning, not a block)."""
    text = (REPO / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    rule = text[text.index("\n11. "):text.index("\n# HOW TO ANSWER")]
    assert "R/C/L/crystal need no datasheet" in rule and "Connectors, diodes and LEDs" in rule
    assert "confirm pin numbers/polarity before ordering" in rule and "never a block" in rule
    gated = set(store.CONNECTOR_PREFIXES) | set(store.POLARISED_PREFIXES)
    assert gated == {"J", "P", "D", "LED"} and gated <= set(store.SIMPLE_PREFIXES)
    for prefix in ("R", "C", "L", "Y", "XTAL"):        # never asked, and never an empty status: not_applicable (passive) or not_checked (R2)
        assert prefix in store.SIMPLE_PREFIXES and prefix not in gated
        want = "not_applicable" if prefix in ("R", "C", "L") else "not_checked"
        assert store.pins_status({"key": prefix + "1", "refs": [prefix + "1"]}, {})[0] == want
    for prefix in gated:
        assert store.pins_status({"key": prefix + "1", "refs": [prefix + "1"]}, {})[0] == "unverified"
    assert "not pin assignments" in text and "never write `pin_decision`" in text


def _warns(res):
    return " | ".join(res["warnings"])


def test_writing_a_guessed_pinout_warns_once(empty):
    res = _sheet(empty)            # no library built: nobody but the agent wrote these numbers
    assert any("U1: the agent wrote the pins from the part's known pinout, not from a datasheet" in w and "datasheet page" in w for w in res["warnings"])
    again = store.write_sheet(empty, "01", {k: v for k, v in store.load_sheet(empty, "01").items() if k != "id"})
    assert not any("U1:" in w for w in again["warnings"])          # unchanged pins: not said again


def _library(empty, source="easyeda", symbol_from=None, pins=(("1", "VCC"), ("2", "GND")), mpn="ABCD1234", lcsc=""):
    """A built library for line U1: manifest entry + symbols_spec.txt."""
    lib = pathlib.Path(partlib.library_dir(empty))
    (lib / "build").mkdir(parents=True, exist_ok=True)
    entry = {"symbol": "ABCD1234_SYM", "footprint": "FP", "source": source, "mpn": mpn, "lcsc": lcsc}
    if symbol_from:
        entry["symbol_from"] = symbol_from
    (lib / "manifest.json").write_text(json.dumps({"U1": entry}), encoding="utf-8")
    rows = ["SYMBOL|ABCD1234_SYM"] + [f"PIN|{n}|{nm}|eElectricPassive|0|0|0|0|10|0" for n, nm in pins]
    (lib / "build" / "symbols_spec.txt").write_text(chr(10).join(rows) + chr(10), encoding="cp1252")


def test_the_reason_says_the_agent_wrote_the_pins_when_no_library_is_built(empty):
    res = _sheet(empty)
    assert store.NO_DATASHEET in {l["pins_issues"] for l in store.bom(empty) if l["key"] == "U1"}
    assert "the agent wrote the pins" in store.NO_DATASHEET and "library symbol" not in _warns(res)


def test_a_symbol_generated_from_the_netlist_is_no_evidence(empty):
    _library(empty, source="generated", symbol_from="netlist")
    res = _sheet(empty)
    assert "the agent wrote the pins" in _warns(res) and "library symbol" not in _warns(res)
    assert {l["key"]: l for l in store.bom(empty)}["U1"]["pins_issues"] == store.NO_DATASHEET


def test_an_easyeda_symbol_that_equals_the_sheet_is_named_and_is_no_datasheet_check(empty):
    _library(empty)
    res = _sheet(empty)
    want = "the pin numbers match the library symbol ABCD1234_SYM (from EasyEDA), which is not a datasheet check"
    assert want in _warns(res) and "agent wrote" not in _warns(res)
    u1 = {l["key"]: l for l in store.bom(empty)}["U1"]
    assert want in u1["pins_issues"] and u1["pins_status"] == "unverified"       # still unverified until a datasheet or the student decides
    assert store.load_sheet(empty, "01")["parts"][0]["pins_source"] == "agent"


def test_an_easyeda_symbol_that_differs_from_the_sheet_is_not_claimed(empty):
    _library(empty, pins=(("1", "VIN"), ("2", "GND")))
    assert "library symbol" not in _warns(_sheet(empty))


def test_a_stale_symbol_is_not_claimed(empty):
    _library(empty, mpn="OTHER-PART")                # the part changed since the build
    assert "library symbol" not in _warns(_sheet(empty))


def test_the_sheet_marks_an_accepted_part_and_the_drawn_heading_says_so(empty):
    _sheet(empty)
    pin_decisions.accept(empty, "U1")
    svg = render_sheet.render_sheet(store.load_sheet(empty, "01"), store.bom_lines(empty))
    assert "accepted, not verified" in svg and "Pins not checked against a datasheet yet" not in svg
    sheet = copy.deepcopy(SHEET)
    sheet["parts"][0]["pins_source"] = "student"
    p = draw.plan_sheet(sheet, SYMS, "lib.SchLib", "sheet.SchDoc")
    assert p["accepted_pins"] == ["U1"] and p["unverified"] == []
    assert [c[6] for c in p["commands"] if c[0] == "FRAME"] == ["[advisor] PWR - Input | pins accepted by student, not verified: U1"]


def test_order_check_carries_the_accepted_risk_and_writes_a_manifest_beside_the_zip(empty):
    _sheet(empty)
    src = store.pdir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    from test_pin_decisions import _real_pdf
    _real_pdf(src / "ABCD1234.pdf")          # a page counts as evidence only when its file is on this machine, is this part's, and its sha is given
    pin_decisions.accept(empty, "U1", evidence=[{"doc": "ABCD1234.pdf", "page": 3, "sha256": pin_decisions._sha256(src / "ABCD1234.pdf")}])
    res = order_check.order_check(empty)
    assert res["counts"]["accepted_risk"] == 1
    assert {l["line"]: l["pin_decision"]["basis"] for l in res["lines"] if l["pin_decision"]} == {"U1": "datasheet_page"}
    assert "accepted_risk" not in order_check.summary(res)
    manifest = json.loads((store.pdir(empty) / "exports" / f"{empty}_order_manifest.json").read_text(encoding="utf-8"))
    # a part checked against a datasheet page is no accepted risk (E2E A38): the manifest lists it apart
    assert manifest["accepted_risks"] == [] and [r["line"] for r in manifest["checked_by_datasheet_page"]] == ["U1"] and manifest["unverified"] == [] and "generated" in manifest


def test_the_code_found_only_by_the_stock_check_does_not_make_the_symbol_stale(empty):
    """A11 real data: the line was approved without `lcsc`; the build took C80488 from the exact stock answer and wrote it to the manifest."""
    _library(empty, lcsc="C80488")
    store.add_supply(empty, "U1", "LCSC", 5, 0.1, "ABCD1234", code="C80488", exact=True)       # (the line is added by _sheet below)
    res = _sheet(empty)
    assert "lcsc" not in {l["key"]: l for l in store.bom_lines(empty)}["U1"]
    want = "the pin numbers match the library symbol ABCD1234_SYM (from EasyEDA), which is not a datasheet check"
    assert want in _warns(res) and "agent wrote" not in _warns(res)
    assert want in {l["key"]: l for l in store.bom(empty)}["U1"]["pins_issues"]


def test_a_different_lcsc_code_on_the_line_is_stale(empty):
    _library(empty, lcsc="C80488")
    _sheet(empty)
    store.propose_bom(empty, "U1", {"lcsc": "C1"})
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    line = {l["key"]: l for l in store.bom_lines(empty)}["U1"]
    assert line["lcsc"] == "C1" and store.pins_origin(empty, line)["kind"] == "agent"


def test_a_detached_datasheet_does_not_freeze_the_reason(empty):
    """A stored no-datasheet sentence (detach, or an older project) is rebuilt from the facts: the DFM and the warning tell one story."""
    _library(empty)
    _sheet(empty)
    store.add_library(empty, "U1", {"verify": "unchecked", "issues": "no datasheet linked yet: the pins are from the agent until the datasheet is fetched and checked, or you confirm them"})
    want = "the pin numbers match the library symbol ABCD1234_SYM (from EasyEDA), which is not a datasheet check"
    assert want in {l["key"]: l for l in store.bom(empty)}["U1"]["pins_issues"]
    store.detach_datasheet(empty, "U1")
    assert want in {l["key"]: l for l in store.bom(empty)}["U1"]["pins_issues"]


def test_an_empty_sheet_being_written_is_not_read_from_disk(empty):
    _library(empty)
    _sheet(empty)
    line = {l["key"]: l for l in store.bom_lines(empty)}["U1"]
    assert store.pins_origin(empty, line)["kind"] == "symbol"
    assert store.pins_origin(empty, line, {"01": []})["kind"] == "agent"          # the new sheet has no U1: not the old copy
