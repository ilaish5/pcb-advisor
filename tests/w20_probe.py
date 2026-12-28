import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/scripts")
sys.path.insert(0, ROOT + "/tests")
from altium import layout  # noqa: E402
from w20_helpers import inputs_of  # noqa: E402

which = sys.argv[1]
if which == "stm":
    import stm32_board_fixture as F
    parts, fps, outline = F.build_parts(), F.FPS, F.OUTLINE
else:
    parts, fps, doc = inputs_of(ROOT + "/tests/fixtures/altium/winchk1211-place.PcbDoc")
    xs = [p["x_mm"] for p in doc["pads"]]
    ys = [p["y_mm"] for p in doc["pads"]]
    outline = [min(xs) - 3, min(ys) - 3, max(xs) + 3, max(ys) + 3]
t = time.time()
plan = layout.plan_placement(parts, fps, outline)
dt = time.time() - t
out = {"places": sorted((p["ref"], p["x"], p["y"], p["rot"]) for p in plan["places"]), "warnings": [str(w) for w in plan["warnings"]],
       "errors": plan["errors"]}
if len(sys.argv) > 2:
    json.dump(out, open(sys.argv[2], "w"), sort_keys=True, default=str)
print(which, os.environ.get("PYTHONHASHSEED"), round(dt, 2), len(out["places"]), len(out["warnings"]), hash(json.dumps(out, sort_keys=True, default=str)) % 10**6 if False else "")
