"""Flood fill of the open net's reachable cells on each layer (narrowest width, vias where allowed) against the copper on the board.
argv: board path, vip (0 | 1: via allowed in the open net's own SMD pads)."""
import sys, collections
sys.path.insert(0, "scripts")
from altium.pcbdoc import read_pcbdoc
from altium import route, negotiate, bridge

path, vip = sys.argv[1], sys.argv[2] == "1"
d = read_pcbdoc(path)
o = [t for t in d["tracks"] if t["layer"] == 57]
box = [min(min(t["x1_mm"], t["x2_mm"]) for t in o), min(min(t["y1_mm"], t["y2_mm"]) for t in o),
       max(max(t["x1_mm"], t["x2_mm"]) for t in o), max(max(t["y1_mm"], t["y2_mm"]) for t in o)]
rules = route.rules_from_doc(d)
rules.update(pour_fixed=True, keepout_rects=bridge.npth_keepouts(d))
routed = {t["net"] for t in d["tracks"] if t["layer"] in (1, 32) and t["net"]}
planes = route.plane_nets_for(d)
NET = sorted({p["net"] for p in d["pads"] if p.get("net")} - routed - set(planes)
             - {n for n in {p.get("net") for p in d["pads"]} if sum(1 for q in d["pads"] if q.get("net") == n) < 2})[0]
if vip:
    orig = negotiate.Negotiator._build_fixed

    def patched(self):
        saved = [s for s in self.shapes if s["kind"] == "pad" and s["net"] == NET and s["smd"]]
        for s in saved:
            s["kind"] = "copper"
        try:
            orig(self)
        finally:
            for s in saved:
                s["kind"] = "pad"
    negotiate.Negotiator._build_fixed = patched
ng = negotiate.Negotiator(d, box, rules, 0.1, 3, {0.127, 0.2032}, None)
nid = ng.nid[NET]
blk = [ng.blocked(0.127, l, nid) for l in range(3)]
via = ng.blocked("via", 0, nid)
H = ng.H
steps = [dx * H + dy for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy]


def flood(pad):
    seen = set()
    q = collections.deque()
    for l in pad["layers"]:
        for c in pad["cells"]:
            seen.add((l, c))
            q.append((l, c))
    vias = 0
    while q:
        l, c = q.popleft()
        for s in steps:
            n = c + s
            if not blk[l][n] and (l, n) not in seen:
                seen.add((l, n))
                q.append((l, n))
        if not via[c]:
            vias += 1
            for m in range(3):
                if m != l and not blk[m][c] and (m, c) not in seen:
                    seen.add((m, c))
                    q.append((m, c))
    return seen, vias


res = []
for p in ng.pads[NET]:
    s, v = flood(p)
    per = collections.Counter(l for l, _ in s)
    res.append(s)
    near = collections.Counter()
    for sh in ng.shapes:
        if sh["net"] and sh["net"] != NET and sh["kind"] == "copper":
            if route._dist(sh["geo"], (p["x"], p["y"]), (p["x"], p["y"])) < 1.5:
                near[sh["net"]] += 1
    print(NET, p["tag"], "vip" if vip else "no-vip", "reachable cells per layer", dict(per), "via sites reached", v,
          "other nets' copper within 1.5 mm:", dict(near), flush=True)
print("the two pads meet:", bool(res[0] & res[1]), flush=True)
