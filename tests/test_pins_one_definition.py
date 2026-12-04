"""N2 (S7 O6b, S10 round 2): the BOM tag, the Unverified list, its count, Confirm all and the gate's pin item are ONE set of lines: the
oracle's W14 rule (no decision, no datasheet evidence record, not an unpolarised passive), with no exception."""
import json

import pin_decisions
import readiness
import store


def _build(empty):
    for ref, mpn in (("Y1", "ABM8-8.000MHZ"), ("F1", "0ZCJ0010"), ("U8", "EFGH5678"), ("U9", "IJKL9012")):
        store.propose_bom(empty, ref, {"mpn": mpn, "refs": [ref]}, new=True)
        store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    pins = lambda *nets: [{"num": str(i + 1), "name": f"P{i + 1}", "net": n} for i, n in enumerate(nets)]
    sheet = {"id": "01", "sections": [{"id": "A", "title": "T"}], "parts": [
        {"ref": "Y1", "section": "A", "pins": pins("XI", "XO")},
        {"ref": "F1", "section": "A", "pins": pins("VBUS", "VF")},
        {"ref": "U8", "section": "A", "pins": pins("", "")}]}          # U8: placed, nothing wired; U9: on no sheet at all
    path = store.netlist_dir(empty) / "01.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sheet), encoding="utf-8")
    store.refresh_pins_source(empty)


def test_every_line_with_no_decision_and_no_evidence_is_in_the_gate_and_the_list(empty):
    _build(empty)
    lines = {l["key"]: l for l in store.bom(empty)}
    assert not lines["U9"]["on_sheet"]
    rows = {r["line"]: r for r in store.pins_to_resolve(empty)}
    assert sorted(rows) == ["F1", "U8", "U9", "Y1"]
    assert sorted(readiness.unchecked_pin_lines(empty)) == sorted(rows)                 # the gate: the same set, no looser
    assert "not on a sheet yet" in rows["U9"]["issues"] and "no pin of this part is wired" in rows["U8"]["issues"]
    assert store.pin_counts(list(rows.values()))["parts"] == 4
    w = pin_decisions.waiting(empty)
    assert w["parts"] == 4 and w["to_confirm"] == 2 and w["not_yet"] == 2 and sorted(w["bulk"]) == ["F1", "Y1"]      # listed 4, asked 2
    warn = store.pins_warning(empty)
    assert "F1" in warn and "Y1" in warn and "U8" not in warn and "U9" not in warn


def test_the_student_decides_a_crystal_with_a_reason_and_it_leaves_list_and_gate(empty):
    _build(empty)
    assert pin_decisions.accept(empty, "Y1", reason="crystal: pins 1 and 3 are the oscillator, checked on the drawing")["ok"]
    assert "Y1" not in {r["line"] for r in store.pins_to_resolve(empty)}
    assert "Y1" not in readiness.unchecked_pin_lines(empty)
    assert [r["line"] for r in pin_decisions.risks(empty)] == ["Y1"]


def test_confirm_all_settles_what_can_be_decided_and_leaves_the_rest_listed(empty):
    _build(empty)
    done = pin_decisions.accept_all(empty, reason="checked by hand in the test")["accepted"]
    assert sorted(done) == ["F1", "Y1"]                      # U8 has nothing wired, U9 is on no sheet: refused, still listed
    assert sorted(r["line"] for r in store.pins_to_resolve(empty)) == ["U8", "U9"]
    assert sorted(readiness.unchecked_pin_lines(empty)) == ["U8", "U9"]
