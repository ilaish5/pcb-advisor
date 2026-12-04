"""N2 (S7 O6b): the BOM's amber "Pins not checked", the Unverified list, its count and what Confirm all settles are ONE set of parts.
A wired part with no datasheet check and no decision (crystal, fuse, switch ...) waits for the student like an unverified IC."""
import json
import pathlib
import shutil

import pin_decisions
import pytest
import readiness
import store

ROOT = pathlib.Path(__file__).resolve().parent.parent
FROZEN = ROOT / "local" / "acceptance-fixtures" / "final-e2e-4l-1127" / "project"


def _build(empty):
    for ref, mpn in (("Y1", "ABM8-8.000MHZ"), ("F1", "0ZCJ0010"), ("U8", "EFGH5678")):
        store.propose_bom(empty, ref, {"mpn": mpn, "refs": [ref]}, new=True)
        store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    pins = lambda *nets: [{"num": str(i + 1), "name": f"P{i + 1}", "net": n} for i, n in enumerate(nets)]
    sheet = {"id": "01", "sections": [{"id": "A", "title": "T"}], "parts": [
        {"ref": "Y1", "section": "A", "pins": pins("XI", "XO")},
        {"ref": "F1", "section": "A", "pins": pins("VBUS", "VF")},
        {"ref": "U8", "section": "A", "pins": pins("", "")}]}          # placed, nothing wired: nothing to decide
    path = store.netlist_dir(empty) / "01.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sheet), encoding="utf-8")
    store.refresh_pins_source(empty)


def _marked(empty):
    """The lines the BOM page marks amber or red for their pins, as the page decides it."""
    return sorted(l["key"] for l in store.bom(empty) if l.get("on_sheet") and l.get("pins_status") in ("unverified", "mismatch", "not_checked"))


def test_a_wired_part_with_no_pin_check_is_in_the_list_the_count_and_confirm_all(empty):
    _build(empty)
    lines = {l["key"]: l for l in store.bom(empty)}
    assert lines["Y1"]["pins_status"] == lines["F1"]["pins_status"] == "not_checked"      # what the BOM marks amber
    rows = store.pins_to_resolve(empty)
    assert sorted(r["line"] for r in rows) == ["F1", "Y1"]                                # not U8: nothing wired
    assert store.pin_counts(rows)["parts"] == 2
    w = pin_decisions.waiting(empty)
    assert w["parts"] == 2 and sorted(w["bulk"]) == ["F1", "Y1"]
    assert sorted(r["line"] for r in pin_decisions.remaining(empty)) == ["F1", "Y1"]
    assert "F1" in store.pins_warning(empty) and "Y1" in store.pins_warning(empty)


def test_the_student_decides_such_a_part_with_a_reason_and_it_leaves_the_list(empty):
    _build(empty)
    assert pin_decisions.accept(empty, "Y1", reason="crystal: pins 1 and 3 are the oscillator, checked on the drawing")["ok"]
    assert [r["line"] for r in store.pins_to_resolve(empty)] == ["F1"]
    assert "Y1" not in readiness.unchecked_pin_lines(empty)
    assert [r["line"] for r in pin_decisions.risks(empty)] == ["Y1"]


@pytest.mark.skipif(not FROZEN.exists(), reason="frozen project absent: run tests/acceptance/fetch_fixture.py")
def test_frozen_project_bom_marks_list_and_count_agree(tmp_path, monkeypatch):
    home = tmp_path / "home"
    shutil.copytree(FROZEN, home / "projects" / "Final-E2E-4L")
    monkeypatch.setenv("PCB_ADVISOR_HOME", str(home))
    proj = "Final-E2E-4L"
    marked = _marked(proj)
    assert {"F1", "Y1", "Y2", "SW1"} <= set(marked)                                      # the four amber lines
    rows = store.pins_to_resolve(proj)
    assert sorted(r["line"] for r in rows) == marked
    by_key = {l["key"]: l for l in store.bom(proj)}
    assert store.pin_counts(rows)["parts"] == sum(len(by_key[k]["refs"]) for k in marked)   # SW1 is two parts (SW1, SW2)
    assert {"U1", "U3", "F1", "Y1", "Y2", "SW1"} <= {r["line"] for r in rows}
    assert set(r["line"] for r in rows) <= set(readiness.unchecked_pin_lines(proj))       # the gate counts every one of them
