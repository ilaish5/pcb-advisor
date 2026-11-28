"""Dead end 3: Outputs blocked by "the design rule check did not run the Un-Routed Net rule" or "was not read in full". The student gets one
labelled click, Make anyway; the files are made and every record (order note, manifest, readiness card) says "not checked: <reason>",
never that the board passed. (The rules import writes only the kinds in bridge.RULE_PROPS, so it cannot re-enable the Un-Routed Net rule:
there is no Restore default rules button.)"""
import json
import pathlib

import pytest

import board_results
import order_note
import pin_decisions
import readiness
import stages
import store
from test_chat_turns import call, server  # noqa: F401
from ui_source import ui_js

pytestmark = pytest.mark.route_gate
NOT_RUN = {"Clearance Constraint (Gap=0.1mm) (All),(All)": 0, "Short-Circuit Constraint (Allowed=No) (All),(All)": 0}
FACTS = {"layers": 2, "tenting": None, "vias": 0, "stack": "x"}


def record(project, rules, complete=True, sha="sha1", violations=()):
    drc = {"rules": rules, "total": sum(rules.values()), "unrouted": sum(v for k, v in rules.items() if k.startswith("Un-Routed")), "clean": False,
           "complete": complete, "violations": list(violations)}
    rec = {"ts": 1, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": sha, "drc": drc}
    (store.pdir(project) / "board-log.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")


@pytest.fixture(autouse=True)
def current(monkeypatch):
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)


def test_a_check_that_did_not_run_the_rule_blocks_and_one_click_lets_the_files_be_made(empty):
    record(empty, NOT_RUN)
    assert "did not run the Un-Routed Net rule" in store.manufacturing_block(empty)
    st = readiness.unchecked_state(empty)
    assert st["code"] == "rule_not_run" and st["made_anyway"] is False
    rec = readiness.make_anyway_unchecked(empty)
    assert rec["status"] == "not checked" and rec["code"] == "rule_not_run"
    assert store.manufacturing_block(empty) == "", "the one gate (Generate outputs, the OutJob, the zip) lets it pass"
    assert readiness.consume_override(empty) is None, "this is not the JLC-reject record"


def test_a_report_not_read_in_full_blocks_and_the_same_click_passes_it(empty):
    record(empty, {"Un-Routed Net Constraint (All)": 0}, complete=False)
    assert "not read in full" in store.manufacturing_block(empty)
    assert readiness.make_anyway_unchecked(empty)["code"] == "not_read_in_full"
    assert store.manufacturing_block(empty) == ""


def test_every_record_says_not_checked_with_the_reason_and_never_a_pass(empty):
    record(empty, NOT_RUN)
    readiness.make_anyway_unchecked(empty)
    note = order_note.build(empty, FACTS)
    assert "- not checked: routing completeness (Un-Routed Net rule): the last design rule check did not run the Un-Routed Net rule" in note
    assert "made anyway" in note and "passed" not in note.lower()
    path = pin_decisions.write_manifest(empty)
    man = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    nc = man["drc_open"]["not_checked"]
    assert nc and nc[0]["made_anyway"] is True and "did not run the Un-Routed Net rule" in nc[0]["reason"]
    s = readiness.summary(empty)
    item = next(i for i in s["items"] if i["id"] == "route_unchecked")
    assert s["ready"] is False and item["state"] == "not_checked" and item["made_anyway"] is True and item["label"].startswith("Routing not checked:")
    assert stages.outputs_stage(empty, {"bom": [], "exports": [{"name": "a.zip", "lineage": {"status": "current"}}]})["state"] != "clean"


def test_before_the_click_the_records_already_say_not_checked_and_the_gate_offers_the_button(empty):
    record(empty, NOT_RUN)
    assert "not checked:" in order_note.build(empty, FACTS) and "made anyway" not in order_note.build(empty, FACTS)
    gate = stages.outputs_stage(empty, {"bom": []})["gate"]
    assert gate["blocked"] and gate["unchecked"]["code"] == "rule_not_run" and "Un-Routed" in gate["unchecked"]["why"]


def test_the_decision_covers_one_pcbdoc_and_one_reason_only(empty):
    record(empty, NOT_RUN, sha="sha1")
    readiness.make_anyway_unchecked(empty)
    record(empty, NOT_RUN, sha="sha2")                                              # the board changed: asked again
    assert store.manufacturing_block(empty) and readiness.unchecked_override_current(empty) is None
    record(empty, NOT_RUN, sha="sha1")
    assert store.manufacturing_block(empty) == ""                                   # the same check again: still covered
    record(empty, {"Un-Routed Net Constraint (All)": 0}, complete=False, sha="sha1")    # another reason on the same file: asked again
    assert store.manufacturing_block(empty)


def test_a_check_that_ran_the_rule_and_found_it_clean_is_not_offered_anything(empty):
    record(empty, {"Un-Routed Net Constraint (All)": 0, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0})
    assert readiness.unchecked_state(empty) is None and readiness.make_anyway_unchecked(empty) is None
    assert store.manufacturing_block(empty) == "" and readiness.manifest_block(empty)["not_checked"] == []
    assert not any(i["id"] == "route_unchecked" for i in readiness.summary(empty)["items"])


def test_unrouted_nets_are_still_a_different_block_and_the_unchecked_click_does_not_pass_them(empty):
    record(empty, {"Un-Routed Net Constraint (All)": 2}, violations=["Un-Routed Net Constraint: Net A between X and Y"])
    assert "unrouted nets" in store.manufacturing_block(empty)
    assert readiness.make_anyway_unchecked(empty) is None
    assert "unrouted nets" in store.manufacturing_block(empty)


def test_the_endpoint_records_the_decision_and_refuses_when_there_is_nothing_to_pass(server, empty):
    record(empty, {"Un-Routed Net Constraint (All)": 0, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0})
    code, body = call(server, "POST", "/api/outputs/make-anyway", empty, {})
    assert code == 409 and "nothing to make anyway" in body["error"]
    record(empty, NOT_RUN)
    code, body = call(server, "POST", "/api/outputs/make-anyway", empty, {})
    assert code == 200 and body["unchecked"]["status"] == "not checked" and store.manufacturing_block(empty) == ""


def test_with_shorts_and_an_unchecked_rule_one_click_covers_both(server, empty):
    record(empty, {"Short-Circuit Constraint (Allowed=No) (All),(All)": 1, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0})
    code, body = call(server, "POST", "/api/outputs/make-anyway", empty, {})
    assert code == 200 and body["decision"]["reject"] == 1 and body["unchecked"]["code"] == "rule_not_run"
    assert store.manufacturing_block(empty) == ""


def test_the_page_offers_a_labelled_make_anyway_on_the_block_and_on_the_card_and_says_not_checked():
    js = ui_js()
    assert "g.unchecked ? btn('Make anyway'" in js and "item('route_unchecked')" in js
    assert "Not checked: ${esc(unch.why)}" in js and "stays \"not checked\"" in js
