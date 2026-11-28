"""W30: advice to change a rule that has 0 violations, in order to clear violations, is refused with the real counts."""
import ledger

NAMES = ["SilkToSolderMaskClearance", "JLC_Silk_To_Pad_6mil"]
COUNTS = {"Silk To Solder Mask Clearance (Gap=0.254mm) (All),(All)": 0, "JLC_Silk_To_Pad_6mil (Gap=0.1524mm)": 157}


def test_the_27_11_advice_is_refused_and_names_the_rule_that_has_the_157():
    c = ledger.zero_rule_conflict("Disable the extra 10 mil SilkToSolderMaskClearance rule to clear the 157 violations.", NAMES, COUNTS)
    assert c and c["id"] == "drc_zero_rule" and "SilkToSolderMaskClearance: 0 violations" in c["rule"] and "(157)" in c["why"]


def test_advice_on_the_rule_that_has_the_violations_or_a_warning_is_not_refused():
    assert ledger.zero_rule_conflict("Reduce the JLC_Silk_To_Pad_6mil clearance to clear the violations.", NAMES, COUNTS) is None
    assert ledger.zero_rule_conflict("Do not change SilkToSolderMaskClearance to fix the DRC errors.", NAMES, COUNTS) is None
    assert ledger.zero_rule_conflict("Disable SilkToSolderMaskClearance to fix the errors.", NAMES, {}) is None      # no check: nothing claimed
    assert ledger.zero_rule_conflict("Move the silk text away from U1.", NAMES, COUNTS) is None


def test_random_counts_the_zero_rule_is_always_the_one_refused():
    import random
    rnd = random.Random(2711)
    for _ in range(20):
        n = rnd.randint(1, 400)
        counts = {"SilkToSolderMaskClearance (x)": 0, "JLC_Silk_To_Pad_6mil (y)": n}
        c = ledger.zero_rule_conflict("Change SilkToSolderMaskClearance to fix the violations.", NAMES, counts)
        assert c and f"({n})" in c["why"]
