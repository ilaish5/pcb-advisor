import sys, glob
sys.path.insert(0, "scripts")
from altium.pcbdoc import read_pcbdoc
root = "C:/Users/Public/Documents/Altium/Final-E2E-1212"
files = sorted(glob.glob(root + "/.advisor-backup/*/Final-E2E-1212.PcbDoc")) + [root + "/Final-E2E-1212.PcbDoc"]
for f in files:
    d = read_pcbdoc(f)
    o = [t for t in d["tracks"] if t["layer"] == 57]
    xs = [v for t in o for v in (t["x1_mm"], t["x2_mm"])]; ys = [v for t in o for v in (t["y1_mm"], t["y2_mm"])]
    nets = {t["net"] for t in d["tracks"] if t["layer"] in (1, 32)}
    print(f.replace("\\","/").split("/")[-2], round(max(xs)-min(xs),1) if xs else None, round(max(ys)-min(ys),1) if ys else None, "trk", sum(1 for t in d["tracks"] if t["layer"] in (1,32)), "vias", len(d["vias"]), "nets w/ tracks", len(nets), "BOOT0" in nets)
