"""N3: an old accepted decision with no reason stays accepted (the oracle counts it so), and every place that lists it says the truth:
"accepted on <date>, no reason recorded". The reason itself stays empty: nothing is made up."""
import pin_decisions
import store
from test_unverified_pins import _sheet


def _old(empty, key, reason=""):
    line = store._line_of(empty, key)
    dec = {"id": "pd-old", "status": "accepted", "basis": "blind", "reason": reason, "evidence": [],
           "fingerprint": pin_decisions.fingerprint(empty, line), "fpv": pin_decisions.FP_VERSION, "ts": "2026-11-27T03:37:58"}
    store.add_library(empty, key, {"pin_decision": dec, "pins_accepted": False}, by="student")


def test_a_decision_without_reason_is_listed_with_the_truth_and_no_invented_reason(empty):
    _sheet(empty)
    _old(empty, "U1")
    (r,) = pin_decisions.risks(empty)
    assert r["reason"] == "" and r["note"] == "accepted on 2026-11-27, no reason recorded"
    assert store.pins_to_resolve(empty) == []                       # it stands: the part is not asked again


def test_a_decision_with_a_reason_has_no_note(empty):
    _sheet(empty)
    _old(empty, "U1", reason="drawn pin by pin from the vendor application note")
    (r,) = pin_decisions.risks(empty)
    assert r["reason"] == "drawn pin by pin from the vendor application note" and r["note"] == ""
