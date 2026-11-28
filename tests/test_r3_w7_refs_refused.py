"""R3 / W7: a card whose role or reason implies N parts but carries another number of refs is refused when it is proposed (nothing to approve)."""
import pytest

import role_refs
import serve
import store


def card(line, refs, role, reason="", value="10k"):
    return {"type": "bom.propose", "line": line, "new": True, "reason": reason, "changes": {"refs": refs, "value": value, "role": role}}


# (role, reason, N): the first four are real 27/11 first-BOM cards (each went in with 1 ref); the rest are fresh wordings of the same failure
CASES = [
    ("CC1/CC2 pull-downs", "Confirmed USB-C sink requirement.", 2),
    ("HSE load caps", "2 x (12 pF CL - ~5 pF stray, assumed) = 14 pF -> 15 pF.", 2),
    ("LSE load caps", "2 x (12.5 pF CL - ~5 pF stray, assumed) = 15 pF.", 2),
    ("I2C SCL/SDA pull-ups", "I2C bus to BME280.", 2),
    ("Status LEDs (x3)", "one per channel", 3),
    ("Decoupling caps C10-C15", "", 6),
    ("Series resistor per LED", "4 LEDs on the front edge", 4),
    ("Input/output caps", "", 2),
    ("Button pull-ups R20/R21/R22", "", 3),
    ("Termination", "3 x (120R) one at each end", 3),
]


@pytest.mark.parametrize("role,reason,n", CASES, ids=[c[0] for c in CASES])
def test_a_card_with_one_ref_is_refused_and_the_right_count_is_accepted(empty, role, reason, n):
    assert role_refs.implied_count(role, reason) == n
    with pytest.raises(ValueError, match=rf"says {n} parts.*1 ref"):
        store.propose_bom(empty, "R1", {"refs": ["R1"], "value": "10k", "role": role}, reason=reason, new=True)
    assert store.proposals(empty) == []                                  # no card exists, so "Approve all" has nothing to apply
    refs = [f"R{i}" for i in range(1, n + 1)]
    rec = store.propose_bom(empty, "R1", {"refs": refs, "value": "10k", "role": role}, reason=reason, new=True)
    assert rec["changes"]["refs"] == refs
    with pytest.raises(ValueError, match="No new card|carries"):          # too many is a different number too
        store.propose_bom(empty, "R30", {"refs": [f"R{i}" for i in range(30, 30 + n + 1)], "value": "10k", "role": role}, reason=reason, new=True)


def test_qty_counts_as_refs_and_a_turn_of_twin_lines_is_one_role(empty):
    a = card("C1", ["C1"], "LDO input/output caps", value="1uF")
    a["changes"]["qty"] = 2
    applied, _, refused = serve.apply_actions(empty, [a])
    assert applied == ["bom.propose:C1"] and not refused
    twin = [card("C5", ["C5"], "Output caps", value="10uF"), card("C6", ["C6"], "Output caps", value="10uF")]
    applied, _, refused = serve.apply_actions(empty, twin)
    assert not refused and applied == ["bom.propose:C5", "bom.propose:C6"]


@pytest.mark.parametrize("role,reason", [
    ("MCU", "Confirmed MCU; JLC Extended, stock 2705."),                       # real: no count
    ("LED series resistors", "calc.py led 3.3 V, Vf 2.0 V (assumed), 2 mA -> 650 ohm, E24 680."),      # real: plural without a stated count
    ("Decoupling (MCU VDD/VDDA/VBAT, IMU, BME280, flash, SD) and NRST cap", "One per supply pin."),      # real: no number
    ("Gain stage", "sets 2x gain"),                                                 # a ratio is not a part count
    ("Resistor", "x2 over-spec on power"),                                          # not a form that counts parts
    ("Pull-ups (x2)", "3 x (10k) in the old draft"),                                # two numbers disagree: nothing is guessed
])
def test_an_unclear_or_absent_count_never_refuses(empty, role, reason):
    assert role_refs.implied_count(role, reason) is None
    store.propose_bom(empty, "R1", {"refs": ["R1"], "value": "10k", "role": role}, reason=reason, new=True)


def test_a_line_that_does_not_touch_role_or_refs_is_not_judged_again(empty):
    store.propose_bom(empty, "R1", {"refs": ["R1", "R2"], "value": "10k", "role": "CC1/CC2 pull-downs"}, new=True)
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    rec = store.propose_bom(empty, "R1", {"value": "5.1k"})
    assert rec["changes"] == {"value": "5.1k"}
    with pytest.raises(ValueError, match="2 parts"):
        store.propose_bom(empty, "R1", {"refs": ["R1"]})                           # cutting its refs below the role is judged
