"""One open net routed against all copper already on the board (the rest run without rip-up), on a copy of the board read in memory.
argv: board path, mode (nl2 | nl3), vip (0 | 1: via allowed in the open net's own SMD pads)."""
import sys, time, json
sys.path.insert(0, "scripts")
from altium.pcbdoc import read_pcbdoc
from altium import route, negotiate, bridge
path, mode, vip = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
d = read_pcbdoc(path)
o = [t for t in d["tracks"] if t["layer"] == 57]
box = [min(min(t["x1_mm"], t["x2_mm"]) for t in o), min(min(t["y1_mm"], t["y2_mm"]) for t in o),
       max(max(t["x1_mm"], t["x2_mm"]) for t in o), max(max(t["y1_mm"], t["y2_mm"]) for t in o)]
rules = route.rules_from_doc(d)
rules.update(pour_fixed=True, keepout_rects=bridge.npth_keepouts(d), crystal_as_finding=True, crystal_refs=[])
routed = {t["net"] for t in d["tracks"] if t["layer"] in (1, 32, 3) and t["net"]}
planes = route.plane_nets_for(d)
openn = sorted({p["net"] for p in d["pads"] if p.get("net")} - routed - set(planes))
multi = [n for n in openn if sum(1 for p in d["pads"] if p.get("net") == n) >= 2]
OPEN = set(multi)
if vip:
    orig = negotiate.Negotiator._build_fixed
    def patched(self):
        saved = [s for s in self.shapes if s["kind"] == "pad" and s["net"] in OPEN and s["smd"]]
        for s in saved: s["kind"] = "copper"
        try: orig(self)
        finally:
            for s in saved: s["kind"] = "pad"
    negotiate.Negotiator._build_fixed = patched
t0 = time.time()
res = negotiate._plan(d, box, rules, 0.1, 600.0, OPEN, None, planes, 4, None, None, None, (), mid_for_signals=(mode == "nl3"))
it = [i for i in res["items"] if i["net"] in OPEN]
print(json.dumps({"board": path.split("/")[-2], "box": box, "open": sorted(OPEN), "planes": planes, "mode": mode, "vip": vip,
                  "routed": res["routed"], "failed": res["failed"], "tracks": sum(1 for i in it if i["kind"] == "track"),
                  "vias": sum(1 for i in it if i["kind"] == "via"), "layers": sorted({i.get("layer") for i in it if i["kind"] == "track"}),
                  "seconds": round(time.time() - t0, 1), "expansions": res["stats"]["expansions"]}))
