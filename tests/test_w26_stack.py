"""W26 / W27: the Board6 stack reader and the comparison with the JLC04161H-7628 values (tolerance 0.001 mm), on a synthetic record."""
import random

import stack_check
from altium import pcbdoc


def _rec(cop, diel, er):
    """A Board6 text record the way Altium writes the stack: thicknesses in mil."""
    r = {}
    for i, c in enumerate(cop, 1):
        r[f"V9_STACK_LAYER{i}_NAME"] = f"L{i}"
        r[f"V9_STACK_LAYER{i}_COPTHICK"] = f"{c / 0.0254:.4f}mil"
        if i <= len(diel):
            r[f"V9_STACK_LAYER{i}_DIELHEIGHT"] = f"{diel[i - 1] / 0.0254:.4f}mil"
            r[f"V9_STACK_LAYER{i}_DIELCONST"] = str(er[i - 1])
    return r


GOOD = dict(cop=[0.035, 0.0152, 0.0152, 0.035], diel=[0.2104, 1.065, 0.2104], er=[4.4, 4.6, 4.4])


def test_the_jlc_stack_matches():
    layers = pcbdoc.parse_stack(_rec(**GOOD))
    assert len(layers) == 4 and layers[0]["dielectric_mm"] == 0.2104
    assert stack_check.compare(layers, 4) == {"code": "JLC04161H-7628", "ok": True, "diffs": [], "read": True}


def test_altium_defaults_fail_with_the_values_named():
    layers = pcbdoc.parse_stack(_rec([0.0356] * 4, [0.32, 0.32, 0.32], [4.8, 4.8, 4.8]))      # the 27/11 file
    c = stack_check.compare(layers, 4)
    assert c["ok"] is False and any("0.32" in d for d in c["diffs"]) and any("Er 4.8" in d for d in c["diffs"])


def test_canary_one_random_dielectric_changed_always_fails():
    rnd = random.Random(2711)
    for _ in range(20):
        diel, er = list(GOOD["diel"]), list(GOOD["er"])
        k = rnd.randrange(3)
        diel[k] += rnd.choice([-1, 1]) * rnd.uniform(0.002, 0.2)
        assert stack_check.compare(pcbdoc.parse_stack(_rec(GOOD["cop"], diel, er)), 4)["ok"] is False


def test_within_a_mil_rounding_passes_and_two_layers_claim_nothing():
    diel = [d + 0.0008 for d in GOOD["diel"]]
    assert stack_check.compare(pcbdoc.parse_stack(_rec(GOOD["cop"], diel, GOOD["er"])), 4)["ok"] is True
    assert stack_check.compare(pcbdoc.parse_stack(_rec([0.035, 0.035], [1.5], [4.6])), 2)["ok"] is None


def test_no_stack_values_is_a_failure_not_a_pass():
    c = stack_check.compare([], 4)
    assert c["ok"] is False and c["read"] is False
