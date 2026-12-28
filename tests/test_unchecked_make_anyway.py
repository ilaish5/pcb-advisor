"""Dead end 3: Outputs blocked by "the design rule check did not run the Un-Routed Net rule" or "was not read in full". The student gets one
labelled click, Make anyway; the files are made and every record (order note, manifest, readiness card) says "not checked: <reason>",
never that the board passed. (The rules import writes only the kinds in bridge.RULE_PROPS, so it cannot re-enable the Un-Routed Net rule:
there is no Restore default rules button.)"""
import json
import pathlib

import pytest

import board_results
import serve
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


def test_the_endpoint_records_only_the_decision_the_student_clicked_for(server, empty):
    record(empty, {"Un-Routed Net Constraint (All)": 0, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0})
    for kind in ("reject", "unchecked", None):
        code, body = call(server, "POST", "/api/outputs/make-anyway", empty, {"kind": kind} if kind else {})
        assert code == 409 and "nothing" in body["error"]
    assert call(server, "POST", "/api/outputs/make-anyway", empty, {"kind": "bogus"})[0] == 400
    record(empty, NOT_RUN)
    code, body = call(server, "POST", "/api/outputs/make-anyway", empty, {"kind": "unchecked"})
    assert code == 200 and body["unchecked"]["status"] == "not checked" and store.manufacturing_block(empty) == ""


def test_one_click_never_covers_both_a_reject_and_an_unchecked_rule(server, empty):
    record(empty, {"Short-Circuit Constraint (Allowed=No) (All),(All)": 1, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0})
    code, body = call(server, "POST", "/api/outputs/make-anyway", empty, {"kind": "unchecked"})
    assert code == 200 and body["decision"]["code"] == "rule_not_run"
    block = store.manufacturing_block(empty)
    assert block and "JLC would reject" in block, "the reject was not passed by the unchecked click"
    code, body = call(server, "POST", "/api/outputs/make-anyway", empty, {"kind": "reject"})
    assert code == 200 and body["decision"]["reject"] == 1 and body["unchecked"] is None
    assert store.manufacturing_block(empty) == ""


def test_a_reject_click_alone_does_not_pass_an_unchecked_rule(server, empty):
    record(empty, {"Short-Circuit Constraint (Allowed=No) (All),(All)": 1, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0})
    assert call(server, "POST", "/api/outputs/make-anyway", empty, {"kind": "reject"})[0] == 200
    assert "did not run the Un-Routed Net rule" in store.manufacturing_block(empty)


def test_rejects_already_listed_in_a_report_not_read_in_full_are_named_and_have_a_button(empty):
    record(empty, {"Short-Circuit Constraint (Allowed=No) (All),(All)": 2, "Un-Routed Net Constraint (All)": 0}, complete=False)
    block = store.manufacturing_block(empty)
    assert "not read in full" in block and "2 violation(s) JLC would reject" in block
    gate = stages.outputs_stage(empty, {"bom": []})["gate"]
    assert gate["unchecked"]["code"] == "not_read_in_full" and gate["reject"] == 2
    js = ui_js()
    assert "g.reject ? btn(outAnywayLabel('reject', g.reject)" in js      # P2: the label says what "anyway" means, with the reject count


def test_the_board_stage_never_says_clean_when_the_rule_did_not_run(empty):
    record(empty, NOT_RUN)
    st = stages.pcb_stage(empty, {"altium_ok": {"place-pcb": 1, "route-pcb": 1}}, board_results.latest(empty))
    assert st["reason"] == "Board check: routing completeness not checked" and st["severity"] == "warn" and st["state"] != "clean"


def test_the_manifest_state_is_partly_checked_next_to_a_not_checked_list(empty):
    record(empty, NOT_RUN)
    m = readiness.manifest_block(empty)
    assert m["state"] == "partly checked" and m["not_checked"]
    record(empty, {"Un-Routed Net Constraint (All)": 0, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0})
    assert readiness.manifest_block(empty)["state"] == "checked"


def test_the_outputs_result_carries_the_not_checked_warning(empty):
    record(empty, NOT_RUN)
    res = serve._with_pins_warning(empty, {"warnings": []})
    assert "Not checked: routing completeness" in res["not_checked"] and res["not_checked"] in res["warnings"]


def _append_check(project, rules, ts, sha=""):
    drc = {"rules": rules, "total": sum(rules.values()), "unrouted": 0, "clean": False, "complete": True, "violations": []}
    rec = {"ts": ts, "op": "drc", "ok": True, "pcb": "x.PcbDoc", "pcb_sha256": sha, "drc": drc}
    with (store.pdir(project) / "board-log.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


@pytest.mark.parametrize("kind", ["unchecked", "reject"])
def test_a_decision_on_a_check_without_a_hash_does_not_carry_to_another_check(empty, kind):
    """The reviewer's probe: two checks that both recorded no PcbDoc hash used to share one decision."""
    bad = {"Short-Circuit Constraint (Allowed=No) (All),(All)": 1, "Clearance Constraint (Gap=0.1mm) (All),(All)": 0}
    rules = NOT_RUN if kind == "unchecked" else {**bad, "Un-Routed Net Constraint (All)": 0}
    (store.pdir(empty) / "board-log.jsonl").write_text("", encoding="utf-8")
    _append_check(empty, rules, ts=10)
    (readiness.make_anyway_unchecked if kind == "unchecked" else readiness.make_anyway)(empty)
    assert store.manufacturing_block(empty) == ""
    _append_check(empty, rules, ts=20)                                              # a new check, again without a hash
    assert store.manufacturing_block(empty) != "", "asked again for the new check"


def test_the_page_offers_a_labelled_make_anyway_on_the_block_and_on_the_card_and_says_not_checked():
    js = ui_js()
    assert "g.unchecked ? btn(outAnywayLabel('unchecked')" in js and "item('route_unchecked')" in js      # P2: labelled in plain words
    assert "Not checked: ${esc(unch.why)}" in js and "stays \"not checked\"" in js
    assert "what: 'unchecked'" in js and "what: 'reject'" in js and "kind: (d && d.what) || 'reject'" in js
