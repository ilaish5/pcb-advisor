"""Open placer finding (13/12 live): on the real 4-layer fixture the load caps of a crystal land more than 4 mm from it
(offline: 4 load-cap warnings: C9, C10, C11 and C12).

Diagnosis (measured): group_domain() drops every candidate place of the crystal because of its "room between the IC and the crystal"
filter, so the crystal and its load caps are never chosen as one group; and when that filter is lifted, the two crystals' groups
compete for the same room beside the MCU: solve() keeps Y1 with its caps and leaves Y2 with no place, so Y2 is placed alone and its caps
late (place_loads). Fix to try: choose group or alone per crystal, and place the crystal group before the decaps of the other ICs.
Strict xfail: it turns into a failure (remove the mark) the moment the placer fixes it."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_placer_real_board as rb  # noqa: E402


@pytest.mark.xfail(strict=True, reason="open: crystal load caps land beyond LOAD_NEAR_MM (4 warnings on the sensor board fixture)")
def test_crystal_load_caps_have_no_warning_on_the_fixture():
    plan = rb._plan(60)[0]
    load = [w for w in plan["warnings"] if "load capacitor" in w]
    print(f"\nload-cap warnings: {len(load)}")
    assert load == []
