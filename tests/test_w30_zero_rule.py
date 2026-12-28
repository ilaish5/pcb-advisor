"""W30: advice to change a rule that has 0 violations, in order to clear violations, is refused with the real counts; an advice that cannot be mapped to a rule is neither claimed nor refused."""
import ledger

# keys as bridge.parse_drc returns them: Altium's own rule descriptions
COUNTS = {"Silk To Solder Mask (Clearance=0.254mm) (IsPad),(All)": 0, "Silk To Solder Mask (Clearance=0.1524mm) (IsPad),(All)": 157,
          "Clearance Constraint (Gap=0.127mm) (All),(All)": 0, "Width Constraint (Min=0.127mm)": 0}


def test_the_27_11_advice_is_refused_with_the_real_keys():
    c = ledger.zero_rule_conflict("Disable the extra 10 mil SilkToSolderMaskClearance rule to clear the 157 violations.", COUNTS)
    assert c and "(Clearance=0.254mm)" in c["rule"] and "0 violations" in c["rule"] and "(157)" in c["why"]


def test_the_rule_that_has_the_violations_and_unmappable_advice_make_no_claim():
    assert ledger.zero_rule_conflict("Reduce the 6 mil silk to solder mask clearance to clear the violations.", COUNTS) is None       # that rule has 157
    assert ledger.zero_rule_conflict("Disable the SilkToSolderMask rule to clear the 157 violations.", COUNTS) is None                # two rules, no value: ambiguous
    assert ledger.zero_rule_conflict("Relax JLC_Silk_6mil to 4 mil to clear the 157 violations.", COUNTS) is None                    # a name that cannot be mapped
    assert ledger.zero_rule_conflict("Do not change the 10 mil SilkToSolderMask rule to fix the errors.", COUNTS) is None
    assert ledger.zero_rule_conflict("Disable the 10 mil SilkToSolderMask rule to fix the errors.", {}) is None                      # no check
    assert ledger.zero_rule_conflict("Move the silk text away from U1.", COUNTS) is None


def test_a_single_rule_of_its_kind_needs_no_value_and_both_rules_with_0_are_still_a_claim_only_when_picked():
    c = ledger.zero_rule_conflict("Widen the Width rule to fix the violations.", COUNTS)
    assert c and "Width Constraint" in c["rule"]


def test_random_counts_the_zero_rule_is_always_the_one_refused():
    import random
    rnd = random.Random(2711)
    for _ in range(20):
        n = rnd.randint(1, 400)
        counts = {"Silk To Solder Mask (Clearance=0.254mm) (IsPad),(All)": 0, "Silk To Solder Mask (Clearance=0.1524mm) (IsPad),(All)": n}
        c = ledger.zero_rule_conflict("Change the 10 mil silk to solder mask clearance to fix the violations.", counts)
        assert c and f"({n})" in c["why"]
