"""Alti S4 read-only check: drawn SchDoc connectivity vs project netlist JSON."""
import json, glob, collections, sys
sys.path[:0] = [".", "scripts"]
try:
    from altium.schdoc import read_schdoc, pin_tip
except ImportError:
    from scripts.altium.schdoc import read_schdoc, pin_tip

A = "C:/Users/Public/Documents/Altium/Final-E2E-4L-R3/"
P = "C:/Users/ilaish/pcb-home-1206/projects/Final-E2E-4L-R3/netlist/"
parent = {}


def f(x):
    parent.setdefault(x, x)
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def u(a, b):
    parent[f(a)] = f(b)


pinnode = {}
comps = {}
for sh in ["Main.SchDoc", "02 Flash, IMU, BME280, microSD.SchDoc"]:
    d = read_schdoc(A + sh)
    s = sh[:4]
    segs = []
    for w in d["wires"]:
        p = w["points"]
        for a, b in zip(p, p[1:]):
            segs.append((tuple(a), tuple(b)))
            u((s,) + tuple(a), (s,) + tuple(b))

    def on(pt):
        for a, b in segs:
            (x1, y1), (x2, y2) = a, b
            if min(x1, x2) <= pt[0] <= max(x1, x2) and min(y1, y2) <= pt[1] <= max(y1, y2) and (x1 == x2 or y1 == y2):
                u((s,) + tuple(pt), (s,) + a)

    for l in d["net_labels"] + d["power_ports"]:
        pt = (l["x"], l["y"])
        on(pt)
        u((s,) + pt, ("NET", l["text"]))
    for c in d["components"]:
        comps[c["ref"]] = c
        for pn in c["pins"]:
            if c["part_count"] > 1 and pn["part_id"] != c["current_part_id"]:
                continue
            t = tuple(pin_tip(pn))
            pt = (s,) + t
            on(t)
            f(pt)
            pinnode[(c["ref"], pn["number"])] = pt

roots = collections.defaultdict(list)
for k in list(parent):
    if k[0] == "NET":
        roots[f(k)].append(k[1])
drawn = {k: sorted(roots.get(f(v), [])) for k, v in pinnode.items()}
# unnamed node: list peer pins
peers = collections.defaultdict(list)
for k, v in pinnode.items():
    peers[f(v)].append(k)

exp = {}
for fn in glob.glob(P + "*.json"):
    for p in json.load(open(fn))["parts"]:
        for pn in p["pins"]:
            exp[(p["ref"], pn["num"])] = pn["net"]
bad = 0
for k, e in sorted(exp.items()):
    dn = drawn.get(k)
    if dn is None:
        print("MISSING PIN", k, e); bad += 1; continue
    if e == "NC":
        if dn or len(peers[f(pinnode[k])]) > 1:
            print("NC but connected", k, dn); bad += 1
        continue
    if dn != [e]:
        print("DIFF", k, "exp", e, "drawn", dn, "peers", peers[f(pinnode[k])]); bad += 1
print("extra pins not in netlist:", [k for k in drawn if k not in exp])
print("pins checked", len(exp), "bad", bad)
for r in ["C2", "D1", "D2", "Y1", "Y2", "R1", "R2", "R5", "U6", "U2"]:
    c = comps.get(r)
    if not c:
        print(r, "NOT DRAWN"); continue
    keep = {k: v for k, v in c["params"].items() if k in ("Value", "Voltage", "LCSC", "LCSC Part", "Manufacturer Part")}
    print(r, "|", c["lib_ref"], "|", c["footprint"], "|", c["comment"], "|", keep, "|",
          [(p["number"], p["name"], p["electrical"]) for p in c["pins"]])
c = comps["C2"]
print("C2 orient", c["orientation"], c["mirrored"], "graphics:", c["graphics"])
print("C2 pins", [(p["number"], p["x"], p["y"], p["orientation"]) for p in c["pins"]])
