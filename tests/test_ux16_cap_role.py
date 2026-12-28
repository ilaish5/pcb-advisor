"""UX 16 (engineer-S2 WRONG 1/3/4): a change to what a capacitor serves waits for approval; a claim that the BOM is complete gets a
server note; the agent is told one cap serves one pin."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import store  # noqa: E402
import turn_truth  # noqa: E402


def _p(line, new, old, refs=None):
    return {"kind": "bom", "line": line, "changes": {"role": new, "value": "10nF"}, "new": False,
            "before": {"role": old, "value": "10nF", **({"refs": refs} if refs else {})}}


def test_a_cap_role_change_waits_for_the_student():
    p = _p("C22", "MCU VDDA HF decoupling and IMU VDDIO decoupling", "MCU VDDA decoupling (HF)")
    assert store.classify_proposal(p) == "important" and not store.may_auto_apply(p, "important")
    assert store.classify_proposal(_p("DEC", "IMU VDDIO", "", refs=["C4"])) == "important"


def test_other_role_edits_stay_routine():
    assert store.classify_proposal(_p("C22", "mcu  vdda", "MCU VDDA")) == "routine"
    assert store.classify_proposal(_p("R1", "LED resistor", "resistor")) == "routine"


def test_a_recorded_proposal_knows_the_refs_of_a_line_with_any_key(empty):
    for key, ref, level in (("C4", "C4", "important"), ("DEC", "C5", "important"), ("LED", "R7", "routine")):
        first = store.propose_bom(empty, key, {"value": "10nF", "role": "VDDA", "refs": [ref]}, new=True)
        store.decide(empty, first["id"], "approved")
        assert store.classify_proposal(store.propose_bom(empty, key, {"role": "VDDIO"})) == level, key


def test_a_completeness_claim_gets_a_note():
    facts = {"parts": 49, "lines": 25}
    for said in ("The BOM covers every block in the idea.", "No part is missing, nothing is missing in the BOM.", "The BOM is now complete."):
        assert turn_truth.msg("fix_complete") in turn_truth.fact_lines(said, facts), said
    for said in ("Is anything missing?", "I cannot say the BOM covers every block.", "Approve it once the BOM is complete.",
                 "Nothing is missing from the outputs."):
        assert turn_truth.complete_correction(said, facts) == "", said
    assert turn_truth.complete_correction("The BOM is now complete.", {}) == ""


def test_the_agent_is_told():
    rules = (ROOT / "runtime/AGENTS.md").read_text(encoding="utf-8")
    assert "role change on a capacitor" in rules and "One cap serves one pin" in rules
