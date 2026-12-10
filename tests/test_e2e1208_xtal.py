"""Lane J: crystal load caps on the dense offline STM32 board.

Measured on this fixture (LQFP48, 0.5 mm pitch, courtyard plus the decoupling caps in its fan-out band): the crystal pads stand 2.7 and
5.0 mm from the oscillator pins and there is no free place within 3 mm of the crystal pad that is nearer to the pin than the crystal.
A group search (crystal re-placed at 60 to 400 free places and turns, load caps placed again beside it each time, best by measured loop)
only found variants without a cap beyond the crystal by putting the crystal 7 to 8 mm from the pins (and over 100 s of placement time),
which is worse practice than a cap beyond a crystal that sits close. So the placer keeps the crystal close and SAYS the loop is not
ideal. This test holds that outcome: the load caps are next to the crystal, the crystal stays within XTAL_NEAR_MM, and a load cap
beyond the crystal is always reported (never silent, never reported when it is not so)."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import stm32_board_fixture as fx
from altium import layout


def test_load_caps_next_to_the_crystal_and_beyond_is_always_reported():
    parts = fx.build_parts()
    plan = layout.plan_placement(parts, fx.FPS, fx.OUTLINE)
    doc = fx.doc_from_plan(parts, plan)

    def xy(ref, pad):
        p = next((p for p in doc["pads"] if p["ref"] == ref and p["name"] == str(pad)), None)
        return (p["x_mm"], p["y_mm"]) if p else None

    texts = [f["text"] for f in layout.role_near_findings(parts, xy)]
    loads = layout.crystal_loads(parts)
    assert loads
    by_ref = {p["ref"]: p for p in parts}
    for cap, (y, ypad, net, cpad) in loads.items():
        a, yp = xy(cap, cpad), xy(y, ypad)
        assert math.hypot(a[0] - yp[0], a[1] - yp[1]) <= layout.LOAD_NEAR_MM + layout.DECAP_TOL_MM
        osc = [(p["ref"], layout._num(q)) for p in parts if layout._DECAP_IC.match(p["ref"]) for q in p["pins"]
               if layout._net(q) == net and layout.is_osc_pin(q.get("name"))]
        assert osc
        beyond = any(math.hypot(a[0] - xy(r, k)[0], a[1] - xy(r, k)[1]) > math.hypot(yp[0] - xy(r, k)[0], yp[1] - xy(r, k)[1])
                     + layout.DECAP_TOL_MM for r, k in osc)
        said = any(t.startswith(f"{cap} ") and "beyond the crystal" in t for t in texts)
        assert beyond == said, (cap, beyond, said)
        assert any(w.startswith(f"{cap} ") for w in plan["warnings"]) == beyond   # the plan's own warnings say the same
    assert by_ref and all(c["max_mm"] <= layout.XTAL_NEAR_MM + layout.DECAP_TOL_MM for c in plan["crystals"])
