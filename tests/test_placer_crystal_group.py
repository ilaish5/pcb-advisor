"""Open placer finding (13/12 live): on the real 4-layer fixture the load caps of a crystal land more than 4 mm from it
(offline: 4 load-cap warnings: C9, C10, C11 and C12).

Diagnosis (measured): group_domain() drops every candidate place of the crystal because of its "room between the IC and the crystal"
filter, so the crystal and its load caps are never chosen as one group; and when that filter is lifted, the two crystals' groups
compete for the same room beside the MCU: solve() keeps Y1 with its caps and leaves Y2 with no place, so Y2 is placed alone and its caps
late (place_loads). Fix to try: choose group or alone per crystal, and place the crystal group before the decaps of the other ICs.
Strict xfail: it turns into a failure (remove the mark) the moment the placer fixes it.

14/12, second look (positions measured on the 60 mm plan, the rest worked out by hand from them, not yet tried in code):
the IC courtyard ends about 1.3 mm beyond the pin centres, and a 0603 courtyard is 3.2 x 1.9 mm.
- A cap BETWEEN the IC and the crystal pushes the crystal pads to about 5.1 mm or more from the pins even with IC_GAP_MM = 0: over XTAL_NEAR_MM.
- The 2-pad crystal (Y2) alone has a clean rigid group: the crystal lying along the IC edge with its pads about 4.5 mm from the pins,
  one cap standing on each side of it, signal pad towards the IC (cap pad about 4.5 mm from its pin, crystal pad about 4.6 mm; cap pad
  to crystal pad about 3.2 mm). pick_load() cannot find it: it searches only to LOAD_NEAR_MM - 1.0 = 3.0 mm, on the 0.5 mm grid.
- The 4-pad crystal (Y1) has none: its two signal pads are diagonal, so one is always the near one (about 3.3 mm from its pin) and a cap
  beside the crystal is at least about 4.2 mm from that pin. Its warning can only go if the check itself changes (not this file's to change).
- Both groups do not fit side by side: each is about 9.6 mm wide and the four oscillator pins are within 1.5 mm of each other.
So the rigid group can remove at most the 2 warnings of the 2-pad crystal on this fixture, not all 4."""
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
