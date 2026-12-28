"""W26 / W27: the Board6 stack reader and the comparison with the JLC04161H-7628 values (tolerance 0.001 mm), on records laid out the way Altium writes
them: one V9_STACK_LAYER<n>_* row per layer (n from 0), the dielectrics their own rows, solder/paste/overlay rows around the copper."""
import pathlib
import random

import stack_check
from altium import pcbdoc

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "altium" / "finished-board.PcbDoc"


def mil(mm):
    return f"{mm / 0.0254:.4f}mil"


def _rec(cop, diel, er, outer=True):
    """cop: copper mm top to bottom; diel/er: the dielectrics between them. outer adds Top Paste/Overlay/Solder and the bottom ones."""
    rows = []
    if outer:
        rows += [{"NAME": "Top Paste"}, {"NAME": "Top Overlay"}, {"NAME": "Top Solder", "DIELHEIGHT": "0.4mil", "DIELCONST": "3.500"}]
    for i, c in enumerate(cop):
        rows.append({"NAME": f"Cu{i + 1}", "COPTHICK": mil(c)})
        if i < len(diel):
            rows.append({"NAME": f"Dielectric {i + 1}", "DIELHEIGHT": mil(diel[i]), "DIELCONST": str(er[i]), "DIELMATERIAL": "FR-4"})
    if outer:
        rows += [{"NAME": "Bottom Solder", "DIELHEIGHT": "0.4mil", "DIELCONST": "3.500"}, {"NAME": "Bottom Overlay"}]
    rec = {}
    for n, row in enumerate(rows):
        for k, v in row.items():
            rec[f"V9_STACK_LAYER{n}_{k}"] = v
        rec[f"V9_STACK_LAYER{n}_ID"] = "{x}"
    return rec


GOOD = dict(cop=[0.0406, 0.0152, 0.0152, 0.0406], diel=[0.2104, 1.065, 0.2104], er=[4.4, 4.6, 4.4])


def test_the_real_layout_a_correct_jlc_stack_passes():
    layers = pcbdoc.parse_stack(_rec(**GOOD))
    assert [r["kind"] for r in layers] == ["copper", "dielectric", "copper", "dielectric", "copper", "dielectric", "copper"]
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


def test_unreadable_keys_empty_stack_and_unknown_count_are_not_read_never_a_pass_or_a_fail():
    for layers, n in ((pcbdoc.parse_stack({"STACK_L1_THICK": "1mil"}), 4), ([], 4), (pcbdoc.parse_stack(_rec(**GOOD)), None)):
        c = stack_check.compare(layers, n)
        assert c["ok"] is None and c["read"] is False and c["why"], (layers, n)
        assert "not read" in stack_check.line({"copper_layers": n, "check": c})


def test_a_row_with_an_unreadable_value_or_the_wrong_row_count_is_not_compared():
    rec = _rec(**GOOD)
    rec["V9_STACK_LAYER5_COPTHICK"] = "thick"            # an unreadable copper value: that row is "other"
    c = stack_check.compare(pcbdoc.parse_stack(rec), 4)
    assert c["ok"] is None and c["read"] is False
    assert stack_check.compare(pcbdoc.parse_stack(_rec([0.035, 0.0152, 0.035], [0.2104, 0.2104], [4.4, 4.4])), 4)["ok"] is None   # 3 copper rows


def test_the_real_fixture_board_reads_as_a_two_layer_stack_with_no_jlc_code():
    layers = pcbdoc.stack_layers(FIXTURE)
    assert [r["kind"] for r in layers] == ["copper", "dielectric", "copper"] and layers[1]["dielectric_mm"] == 0.254
    assert stack_check.compare(layers, 2)["ok"] is None
