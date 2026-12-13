import sys, collections, glob, os
sys.path.insert(0, "scripts")
from altium.pcbdoc import read_pcbdoc
from altium import route
root = "C:/Users/Public/Documents/Altium/Final-E2E-1212"
files = sorted(glob.glob(root + "/.advisor-backup/*/Final-E2E-1212.PcbDoc")) + [root + "/Final-E2E-1212.PcbDoc"]
for f in files[-14:]:
    d = read_pcbdoc(f)
    xs = [p["x_mm"] for p in d["pads"]]; ys = [p["y_mm"] for p in d["pads"]]
    tl = collections.Counter(t["layer"] for t in d["tracks"] if not t["in_component"])
    rl = collections.Counter((g["layer"], g["polygon"], g["kind"]) for g in d["regions"] if not g["in_component"])
    al = collections.Counter(a["layer"] for a in d["arcs"] if not a["in_component"])
    fl = collections.Counter(a["layer"] for a in d["fills"] if not a["in_component"])
    boot = sum(1 for t in d["tracks"] if t["net"] == "BOOT0")
    print(f.split("/")[-2], "tracks", dict(tl), "vias", len(d["vias"]), "regions", dict(rl), "arcs", dict(al), "fills", dict(fl),
          "polys", [(p.get("net"), p.get("layer")) for p in d["polygons"]], "BOOT0 trk", boot,
          "inner4", route.inner_copper(d, 4), "inner2", route.inner_copper(d, 2))
