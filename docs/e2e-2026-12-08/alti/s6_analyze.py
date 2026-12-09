import json, sys, math, collections
d = json.load(open(sys.argv[1], encoding="utf-8"))
T = [t for t in d["tracks"] if t.get("net") and not t.get("in_component")]
print("routed tracks", len(T), "vias", len(d["vias"]))
print("tracks per layer", collections.Counter(t["layer"] for t in T))
print("vias tented top/bottom", sum(v["tented_top"] for v in d["vias"]), sum(v["tented_bottom"] for v in d["vias"]))
print("via sizes", collections.Counter((v["dia_mm"], v["hole_mm"]) for v in d["vias"]))
print("vias per net", collections.Counter(v["net"] for v in d["vias"]).most_common(8))
def L(t): return math.hypot(t["x2_mm"]-t["x1_mm"], t["y2_mm"]-t["y1_mm"])
bynet = collections.defaultdict(list)
for t in T: bynet[t["net"]].append(t)
for n in sorted(bynet):
    ws = collections.Counter(round(t["width_mm"], 4) for t in bynet[n])
    ls = collections.Counter(t["layer"] for t in bynet[n])
    print(f"{n:14s} len {sum(map(L, bynet[n])):7.2f} mm  widths {dict(ws)} layers {dict(ls)} vias {sum(v['net']==n for v in d['vias'])}")
# inner-layer tracks
print("signal tracks on plane layers:", collections.Counter((t["layer"], t["net"]) for t in T if t["layer"] in (2, 3)))
# regions per layer/net
print("regions", collections.Counter((r["layer"], r.get("polygon_net"), r.get("polygon_name")) for r in d["regions"] if r.get("polygon")))
print("arcs", len(d["arcs"]))
# USB pair spacing: for each DP segment find min distance of its midpoint to DM segments on same layer
def segdist(p, t):
    ax, ay, bx, by = t["x1_mm"], t["y1_mm"], t["x2_mm"], t["y2_mm"]
    dx, dy = bx-ax, by-ay; l2 = dx*dx+dy*dy or 1e-12
    u = max(0, min(1, ((p[0]-ax)*dx+(p[1]-ay)*dy)/l2))
    return math.hypot(p[0]-ax-u*dx, p[1]-ay-u*dy)
for a, b in (("USB_DP", "USB_DM"), ("USB_D+", "USB_D-")):
    for net_a, net_b in ((a, b), ):
        if net_a in bynet and net_b in bynet:
            print(net_a, [(t["layer"], round(t["x1_mm"],2), round(t["y1_mm"],2), round(t["x2_mm"],2), round(t["y2_mm"],2), t["width_mm"]) for t in bynet[net_a]])
            print(net_b, [(t["layer"], round(t["x1_mm"],2), round(t["y1_mm"],2), round(t["x2_mm"],2), round(t["y2_mm"],2), t["width_mm"]) for t in bynet[net_b]])
            for t in bynet[net_a]:
                m = ((t["x1_mm"]+t["x2_mm"])/2, (t["y1_mm"]+t["y2_mm"])/2)
                ds = [segdist(m, u) for u in bynet[net_b] if u["layer"] == t["layer"]]
                print("  seg", round(L(t),2), "mm, center-gap to pair", round(min(ds),3) if ds else None)
print("nets", [n.get("name", n) if isinstance(n, dict) else n for n in d["nets"]])
for p in d["pads"]:
    if p["ref"] == "J1": print("J1 pad", {k: p[k] for k in p if k not in ("ref",)})
