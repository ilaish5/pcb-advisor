import sys, math
sys.path.insert(0, "scripts")
from altium.pcbdoc import read_pcbdoc
from altium import route
B = "C:/Users/Public/Documents/Altium/Final-E2E-1212/.advisor-backup/"
d = read_pcbdoc(B + "20261213-013342/Final-E2E-1212.PcbDoc")
print("capability layers=4:", route.capability_check(d, layers=4)[:1])
for k in ("pads", "tracks", "arcs", "vias", "fills", "regions"):
    for o in d.get(k, []):
        if isinstance(o, dict) and o.get("layer") in route._INNER_COPPER and not o.get("in_component"):
            print(k, o.get("layer"), "polygon", o.get("polygon"), "kind", o.get("kind"), "net", o.get("net"), "pnet", o.get("polygon_net"),
                  "bbox", route._pts_rect(o["points_mm"]) if o.get("points_mm") else None)
# patched rule: regions of kind != 0 are cutouts, not copper
def inner_fixed(doc, layers=2):
    plane_codes = set(route.PLANE_CODES.values()) if layers == 4 else set()
    return sorted({o.get("layer") for k in ("pads", "tracks", "arcs", "vias", "fills", "regions") for o in (doc or {}).get(k, [])
                   if isinstance(o, dict) and o.get("layer") in route._INNER_COPPER and not o.get("in_component")
                   and not (k == "regions" and o.get("kind", 0) != 0)
                   and not (o.get("layer") in plane_codes and k == "regions" and o.get("polygon"))})
print("patched inner_copper layers=4:", inner_fixed(d, 4))
r = route.rules_from_doc(d)
print("rules width", r["width"], "width_min", r.get("width_min"), "clearance", r["clearance"], "via", r["via_dia"], r["via_hole"], "net_min BOOT0", (r.get("net_min") or {}).get("BOOT0"))
# placement diff
a = read_pcbdoc(B + "20261212-202208/Final-E2E-1212.PcbDoc")
b = read_pcbdoc(B + "20261212-225136/Final-E2E-1212.PcbDoc")
pa = {c["ref"]: (c["x_mm"], c["y_mm"], c["rotation"], c["layer"]) for c in a["components"]}
pb = {c["ref"]: (c["x_mm"], c["y_mm"], c["rotation"], c["layer"]) for c in b["components"]}
diff = [(k, pa[k], pb.get(k)) for k in pa if pa[k] != pb.get(k)]
print("parts", len(pa), "moved between 202208 (32/32) and 225136 (31/32):", len(diff), diff[:5])
c = read_pcbdoc(B + "20261213-013342/Final-E2E-1212.PcbDoc")
pc = {x["ref"]: (x["x_mm"], x["y_mm"], x["rotation"], x["layer"]) for x in c["components"]}
print("moved 225136 -> 013342:", sum(1 for k in pb if pb[k] != pc.get(k)))
# BOOT0 pads and the 32/32 route of BOOT0
for p in d["pads"]:
    if p.get("net") == "BOOT0":
        print("BOOT0 pad", p["ref"], p["name"], p["x_mm"], p["y_mm"], p["sx_mm"], p["sy_mm"], "layer", p["layer"], "hole", p.get("hole_mm"))
bt = [t for t in a["tracks"] if t["net"] == "BOOT0"]
L = sum(math.hypot(t["x2_mm"]-t["x1_mm"], t["y2_mm"]-t["y1_mm"]) for t in bt)
print("32/32 board BOOT0:", len(bt), "tracks, layers", sorted({t["layer"] for t in bt}), "len mm", round(L,1), "vias", sum(1 for v in a["vias"] if v["net"]=="BOOT0"), "widths", sorted({t["width_mm"] for t in bt}))
