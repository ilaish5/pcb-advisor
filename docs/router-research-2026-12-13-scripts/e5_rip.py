"""Targeted rip-up: the open net and the nets named on argv (the ones whose copper seals the open pin) are taken up and negotiated
again, with every other drawn track and via fixed. The doc is stripped of routing copper as route_on(replace=True) does.
argv: board path, expansions (millions), comma separated nets to rip besides the open one, planes_too (0|1)."""
import sys, time, json
sys.path.insert(0, "scripts")
from altium.pcbdoc import read_pcbdoc
from altium import route, negotiate, bridge

path, exp, extra, planes_too = sys.argv[1], int(sys.argv[2]), [n for n in sys.argv[3].split(",") if n], sys.argv[4] == "1"
d = read_pcbdoc(path)
o = [t for t in d["tracks"] if t["layer"] == 57]
box = [min(min(t["x1_mm"], t["x2_mm"]) for t in o), min(min(t["y1_mm"], t["y2_mm"]) for t in o),
       max(max(t["x1_mm"], t["x2_mm"]) for t in o), max(max(t["y1_mm"], t["y2_mm"]) for t in o)]
rules = route.rules_from_doc(d)
rules.update(keepout_rects=bridge.npth_keepouts(d))
planes = route.plane_nets_for(d)
items = [{"kind": "track", "layer": t["layer"], "x1": t["x1_mm"], "y1": t["y1_mm"], "x2": t["x2_mm"], "y2": t["y2_mm"],
          "width": t["width_mm"], "net": t["net"]} for t in d["tracks"] if t["layer"] in (1, 32, 3) and t["net"] and not t["in_component"]]
items += [{"kind": "via", "x": v["x_mm"], "y": v["y_mm"], "dia": v["dia_mm"], "hole": v["hole_mm"], "net": v["net"]} for v in d["vias"] if v["net"]]
routed = {i["net"] for i in items}
pad_nets = {p["net"] for p in d["pads"] if p.get("net")}
open_ = {n for n in pad_nets - routed - set(planes) if sum(1 for p in d["pads"] if p.get("net") == n) >= 2}
rip = open_ | set(extra) | (set(planes) if planes_too else set())
fixed = [i for i in items if i["net"] not in rip]
bare = dict(d, tracks=[t for t in d["tracks"] if t.get("in_component") or t["layer"] == 57], arcs=[a for a in d["arcs"] if a.get("in_component")],
            vias=[], fills=[f for f in d["fills"] if f.get("in_component")], regions=[g for g in d["regions"] if g.get("in_component")])
t0 = time.time()
res = negotiate.plan(bare, box, rules, pitch=0.1, seconds=1800, only=rip, planes=planes if planes_too else None, layers=4,
                     expansions=exp * 1_000_000, fixed=fixed)
lost = (rip & routed) - set(res["routed"])
print(json.dumps({"rip": sorted(rip), "routed": res["routed"], "failed": [(n, w[:160]) for n, w in res["failed"]], "lost": sorted(lost),
                  "seconds": round(time.time() - t0, 1), "expansions": res["stats"]["expansions"],
                  "mid2_tracks": sum(1 for i in res["items"] if i["kind"] == "track" and i["layer"] == 3)}), flush=True)
