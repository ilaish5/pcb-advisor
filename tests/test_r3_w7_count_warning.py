"""R3 / W7 round 2: a count mismatch is a warning on the card, never a refusal; sub-counts in a role are not totals (the real 27/11 lines get none)."""
import pytest

import role_refs
import store


# the three real 27/11 lines (their roles name a part of the refs: 4 refs for "pull-downs ... pull-ups", 5 for "CMD/D0-D3", 12 for the decoupling list)
REAL = [("R5", ["R5", "R13", "R14", "R15"], "BOOT0 / BOOT1 (PB2) pull-downs, FLASH_CS / PA10 pull-ups"),
        ("R6", ["R6", "R7", "R8", "R9", "R10"], "SDIO CMD/D0-D3 pull-ups"),
        ("C1", ["C1", "C2", "C3", "C4", "C5", "C6", "C7", "C8", "C9", "C14", "C20", "C21"],
         "Decoupling (MCU VBAT, 3x VDD, VDDA; IMU VDD/VDDIO; BME280 VDD/VDDIO; flash; SD) and NRST cap")]


@pytest.mark.parametrize("key,refs,role", REAL, ids=[r[0] for r in REAL])
def test_the_real_lines_get_no_warning_and_no_refusal(empty, key, refs, role):
    assert role_refs.count_warning(key, role, "", refs, []) == ""
    rec = store.propose_bom(empty, key, {"refs": refs, "value": "x", "role": role}, new=True)
    assert "count_warning" not in rec


@pytest.mark.parametrize("role,reason,refs,n", [
    ("RGB LED resistors", "three resistors (R, G, B)", ["R1"], 3),
    ("Button debounce caps", "two buttons, one cap each", ["C1"], 2),
    ("Decoupling", "four 100 nF caps, one per VDD pin", ["C1"], 4),
    ("USB CC pull-downs", "CC1/CC2 pull-downs", ["R1"], 2),
    ("Pull-ups", "2x (SDA, SCL)", ["R1"], 2),
])
def test_a_shortfall_is_a_warning_on_the_card_and_the_card_is_made(empty, role, reason, refs, n):
    rec = store.propose_bom(empty, refs[0], {"refs": refs, "value": "x", "role": role}, reason=reason, new=True)
    assert f"role suggests {n} parts" in rec["count_warning"] and rec["status"] == "pending"


@pytest.mark.parametrize("role,reason,refs", [("HSE load caps", "", ["C1", "C2"]), ("Decoupling", "four 100 nF caps, one per VDD pin", ["C1", "C2", "C3", "C4"]),
                                              ("RGB LED resistors", "three resistors (R, G, B)", ["R1", "R2", "R3", "R4"]), ("Status LED resistor", "", ["R1"])])
def test_a_complete_or_unclear_card_has_no_warning(role, reason, refs):
    assert role_refs.count_warning("X", role, reason, refs, []) == ""
