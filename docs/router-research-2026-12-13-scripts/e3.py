import sys, math
sys.path.insert(0, "scripts")
from altium.pcbdoc import read_pcbdoc
from altium import route
B = "C:/Users/Public/Documents/Altium/Final-E2E-1212/"
for name in (".advisor-backup/20261213-013342", ".advisor-backup/20261213-013515", "."):
    d = read_pcbdoc(B + name + "/Final-E2E-1212.PcbDoc")
    o = [t for t in d["tracks"] if t["layer"] == 57]
    x0 = min(min(t["x1_mm"], t["x2_mm"]) for t in o); x1 = max(max(t["x1_mm"], t["x2_mm"]) for t in o)
    y0 = min(min(t["y1_mm"], t["y2_mm"]) for t in o); y1 = max(max(t["y1_mm"], t["y2_mm"]) for t in o)
    pads = [p for p in d["pads"] if p.get("ref")]
    px = [p["x_mm"] for p in pads]; py = [p["y_mm"] for p in pads]
    thirds = [0, 0, 0]
    for p in pads:
        k = min(2, int(3 * (p["y_mm"] - y0) / (y1 - y0))); thirds[k] += 1
    bb = (max(px) - min(px)) * (max(py) - min(py))
    hp = sum(route._hpwl([{"x": p["x_mm"], "y": p["y_mm"]} for p in d["pads"] if p.get("net") == n]) if False else 0 for n in [])
    nets = {}
    for p in d["pads"]:
        if p.get("net"): nets.setdefault(p["net"], []).append((p["x_mm"], p["y_mm"]))
    hpwl = sum((max(a for a, _ in v) - min(a for a, _ in v)) + (max(b for _, b in v) - min(b for _, b in v)) for n, v in nets.items() if len(v) > 1 and n not in ("GND", "+3V3"))
    boot = nets.get("BOOT0")
    print(name, "board", round(x1 - x0), "x", round(y1 - y0), "pads", len(pads), "pad bbox %.0f x %.0f = %.0f%% of board" % (max(px) - min(px), max(py) - min(py), 100 * bb / ((x1 - x0) * (y1 - y0))),
          "pads per third (bottom,mid,top)", thirds, "signal HPWL mm %.0f" % hpwl, "BOOT0 pin distance %.1f" % math.dist(*boot) if boot else "")
