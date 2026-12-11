"""Measuring helper (not a test): places the W16-shaped board and prints the distances the warning functions report."""
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import e2e1208_room_helpers as h
import e2e1208_room_w16_fixture as w
from altium import layout


def run(clearance=0.2):
    parts = w.build_parts()
    t = time.time()
    plan = layout.plan_placement(parts, w.FPS, w.OUTLINE, clearance_mm=clearance)
    return parts, plan, time.time() - t


if __name__ == "__main__":
    parts, plan, dt = run()
    print("time", round(dt, 1), "errors", plan["errors"])
    pl = {p["ref"]: p for p in plan["places"]}
    print({r: (pl[r]["x"], pl[r]["y"], pl[r]["rot"]) for r in ("U1", "J1", "Y1", "Y2", "U3", "C5") if r in pl})
    for t in h.decap_texts(plan["places"], parts, w.FPS):
        print("DECAP", t[:150])
    for t in h.load_findings(plan["places"], parts, w.FPS):
        print("ROLE", t[:200])
    print([c["ref"] + ":" + str(c["max_mm"]) for c in plan["crystals"]])
    print([x[:120] for x in plan["warnings"]][:10])
