"""N3 (S7 O8a): an old accepted decision with no reason and no datasheet page is no decision: it is not an accepted risk with an empty
reason, it goes back to the list to be decided. A reason is never made up for it."""
import pathlib
import shutil

import pin_decisions
import pytest
import store
from test_unverified_pins import _sheet

FROZEN = pathlib.Path(__file__).resolve().parent.parent / "local" / "acceptance-fixtures" / "final-e2e-4l-1127" / "project"


def _old_decision(empty, key, basis="blind", reason="", evidence=None):
    """A decision as the 27/11 build stored it: written straight into the library log, with today's fingerprint."""
    line = store._line_of(empty, key)
    dec = {"id": "pd-old", "status": "accepted", "basis": basis, "reason": reason, "evidence": evidence or [],
           "fingerprint": pin_decisions.fingerprint(empty, line), "fpv": pin_decisions.FP_VERSION, "ts": "2026-11-27T03:37:58"}
    store.add_library(empty, key, {"pin_decision": dec, "pins_accepted": False}, by="student")


def test_an_old_decision_with_no_reason_and_no_evidence_returns_to_the_list(empty):
    _sheet(empty)
    _old_decision(empty, "U1")
    line = {l["key"]: l for l in store.bom(empty)}["U1"]
    assert line["pins_status"] == "unverified" and "no reason" in line["pins_issues"]
    assert [r["line"] for r in store.pins_to_resolve(empty)] == ["U1"]
    assert pin_decisions.risks(empty) == []                       # not an accepted risk with an empty reason
    assert pin_decisions.current(empty, "U1") is None


def test_a_decision_with_a_reason_or_a_datasheet_page_or_the_legacy_flag_still_stands(empty):
    _sheet(empty)
    _old_decision(empty, "U1", reason="the symbol was drawn from the datasheet, pin by pin")
    assert [r["reason"] for r in pin_decisions.risks(empty)] == ["the symbol was drawn from the datasheet, pin by pin"]
    assert store.pins_to_resolve(empty) == []


def test_deciding_it_again_with_a_reason_settles_it(empty):
    _sheet(empty)
    _old_decision(empty, "U1")
    assert pin_decisions.accept(empty, "U1", reason="pins match the drawing, checked today")["changed"]
    assert store.pins_to_resolve(empty) == []
    assert [r["reason"] for r in pin_decisions.risks(empty)] == ["pins match the drawing, checked today"]


@pytest.mark.skipif(not FROZEN.exists(), reason="frozen project absent: run tests/acceptance/fetch_fixture.py")
def test_frozen_project_d1_d2_j3_are_back_to_decide_and_the_others_keep_their_reason(tmp_path, monkeypatch):
    home = tmp_path / "home"
    shutil.copytree(FROZEN, home / "projects" / "Final-E2E-4L")
    monkeypatch.setenv("PCB_ADVISOR_HOME", str(home))
    proj = "Final-E2E-4L"
    waiting = {r["line"] for r in store.pins_to_resolve(proj)}
    assert {"D1", "D2", "J3"} <= waiting
    risks = {r["line"]: r for r in pin_decisions.risks(proj)}
    assert set(risks) == {"U2", "U4", "U5"} and all(r["reason"] for r in risks.values())
