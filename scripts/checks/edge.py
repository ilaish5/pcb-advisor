"""F-H(c): parts and copper near the routed board edge, measured on the PcbDoc.

findings(pcb) -> list of sentences, one per part or net. A part (its plated pads and 3D body box) 0.3 mm or less from the outline is a
finding (assembly-capabilities.en.md, "> 0.3 mm from the edge"); copper (tracks, vias, arcs, fills, regions, free pads) less than
0.2 mm from it is one too (pcb-capabilities.en.md, copper to a routed edge). A board whose outline cannot be read says "not determined".
The outline is Board6's vertex list (straight segments between the vertices; an arc corner is taken as its chord)."""
import math
import pathlib
import re

import gerber_geometry
from altium import pcbdoc

COPPER_EDGE_MM = 0.2
PART_EDGE_MM = 0.3
TOL_MM = 0.001
_COPPER = set(range(1, 33)) | {74}


def outline(path):
    """[(x, y)] mm of Board6's outline vertices, or []."""
    pairs = dict((k, v) for k, v in pcbdoc._pairs(pcbdoc._board6_text(path)))
    pts = []
    i = 0
    while f"VX{i}" in pairs and f"VY{i}" in pairs:
        pts.append((pcbdoc.mil_to_mm(pairs[f"VX{i}"]), pcbdoc.mil_to_mm(pairs[f"VY{i}"])))
        i += 1
    out = [p for k, p in enumerate(pts) if k == 0 or p != pts[k - 1]]
    return out[:-1] if len(out) > 1 and out[0] == out[-1] else out


def _pt_seg(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / n))
    return math.hypot(px - a[0] - t * dx, py - a[1] - t * dy)


def _cross(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _seg_edge(a, b, edges):
    return min(0.0 if _cross(a, b, c, d) else min(_pt_seg(*a, c, d), _pt_seg(*b, c, d), _pt_seg(*c, a, b), _pt_seg(*d, a, b))
               for c, d in edges)


def _rect_edge(r, edges):
    x0, y0, x1, y1 = r
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    if any(x0 < c[0] < x1 and y0 < c[1] < y1 for c, _ in edges):
        return 0.0
    return min(_seg_edge(corners[i], corners[(i + 1) % 4], edges) for i in range(4))


def _pad_rect(p):
    sx, sy = p.get("sx_mm") or 0.0, p.get("sy_mm") or 0.0
    a = math.radians(p.get("rot") or 0.0)
    w = abs(sx * math.cos(a)) + abs(sy * math.sin(a))
    h = abs(sx * math.sin(a)) + abs(sy * math.cos(a))
    return (p["x_mm"] - w / 2, p["y_mm"] - h / 2, p["x_mm"] + w / 2, p["y_mm"] + h / 2)


def _arc_ring(a):
    start, sweep = a["a1"], (a["a2"] - a["a1"]) % 360 or 360.0
    return [(a["cx_mm"] + a["r_mm"] * math.cos(math.radians(start + sweep * k / 72)),
             a["cy_mm"] + a["r_mm"] * math.sin(math.radians(start + sweep * k / 72))) for k in range(73)]


def gaps(doc, pts):
    """({part ref: gap mm}, {net or "": copper gap mm}): the smallest gap to the outline of each."""
    edges = [(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    parts, copper = {}, {}

    def keep(d, key, gap):
        gap = max(0.0, gap)
        if gap < d.get(key, math.inf):
            d[key] = gap

    for p in doc.get("pads", []):
        if p.get("ref") and p.get("plated", True):
            keep(parts, p["ref"], _rect_edge(_pad_rect(p), edges))
        elif not p.get("ref") and p.get("plated", True):
            keep(copper, p.get("net") or "", _rect_edge(_pad_rect(p), edges))
    for c in doc.get("components", []):
        if c.get("body_bbox_mm") and c.get("ref"):
            keep(parts, c["ref"], _rect_edge(c["body_bbox_mm"], edges))
    for t in doc.get("tracks", []):
        if t.get("layer") in _COPPER:
            keep(copper, t.get("net") or "", _seg_edge((t["x1_mm"], t["y1_mm"]), (t["x2_mm"], t["y2_mm"]), edges) - t["width_mm"] / 2)
    for v in doc.get("vias", []):
        keep(copper, v.get("net") or "", min(_pt_seg(v["x_mm"], v["y_mm"], a, b) for a, b in edges) - v["dia_mm"] / 2)
    for a in doc.get("arcs", []):
        if a.get("layer") in _COPPER:
            ring = _arc_ring(a)
            for p, q in zip(ring, ring[1:]):
                keep(copper, a.get("net") or "", _seg_edge(p, q, edges) - a.get("width_mm", 0.0) / 2)
    for g in doc.get("regions", []):
        ring = g.get("points_mm") or []
        if g.get("layer") in _COPPER and not g.get("keepout") and not g.get("kind") and len(ring) > 2:
            for i in range(len(ring)):
                keep(copper, g.get("net") or "", _seg_edge(tuple(ring[i][:2]), tuple(ring[(i + 1) % len(ring)][:2]), edges))
    for f in doc.get("fills", []):
        if f.get("layer") in _COPPER and "x1_mm" in f:
            box = _pad_rect({"x_mm": (f["x1_mm"] + f["x2_mm"]) / 2, "y_mm": (f["y1_mm"] + f["y2_mm"]) / 2,
                             "sx_mm": abs(f["x2_mm"] - f["x1_mm"]), "sy_mm": abs(f["y2_mm"] - f["y1_mm"]), "rot": f.get("rot")})
            keep(copper, f.get("net") or "", _rect_edge(box, edges))
    return parts, copper


def npth_gaps(doc):
    """[(gap_mm, pad)] per unplated hole of the board (any footprint's): how near any copper comes to the hole's wall."""
    out = []
    for h in doc.get("pads", []):
        if h.get("plated", True) or not (h.get("hole_mm") or 0) > 0 or "x_mm" not in h:
            continue
        x, y, r = h["x_mm"], h["y_mm"], h["hole_mm"] / 2
        best = math.inf
        for t in doc.get("tracks", []):
            if t.get("layer") in _COPPER:
                best = min(best, _pt_seg(x, y, (t["x1_mm"], t["y1_mm"]), (t["x2_mm"], t["y2_mm"])) - t["width_mm"] / 2 - r)
        for v in doc.get("vias", []):
            best = min(best, math.hypot(x - v["x_mm"], y - v["y_mm"]) - v["dia_mm"] / 2 - r)
        for a in doc.get("arcs", []):
            if a.get("layer") in _COPPER:
                ring = _arc_ring(a)
                best = min(best, min(_pt_seg(x, y, p, q) for p, q in zip(ring, ring[1:])) - a.get("width_mm", 0.0) / 2 - r)
        for p in doc.get("pads", []):
            if p is not h and "x_mm" in p and p.get("layer") in _COPPER and not gerber_geometry.hole_only(p):
                best = min(best, gerber_geometry.pad_distance(p, x, y) - r)
        for f in doc.get("fills", []):
            if f.get("layer") in _COPPER and "x1_mm" in f:
                best = min(best, gerber_geometry.pad_distance(
                    {"x_mm": (f["x1_mm"] + f["x2_mm"]) / 2, "y_mm": (f["y1_mm"] + f["y2_mm"]) / 2,
                     "sx_mm": abs(f["x2_mm"] - f["x1_mm"]), "sy_mm": abs(f["y2_mm"] - f["y1_mm"]), "rot": f.get("rot")}, x, y) - r)
        for g in doc.get("regions", []):
            ring = [tuple(p[:2]) for p in g.get("points_mm") or []]
            if g.get("layer") not in _COPPER or g.get("keepout") or g.get("kind") or len(ring) < 3:
                continue
            holes = [[tuple(p[:2]) for p in c] for c in g.get("holes") or () if len(c) > 2]
            cut = [c for c in holes if gerber_geometry._inside(c, x, y)]
            if not cut and gerber_geometry._inside(ring, x, y):
                best = min(best, -r)
                continue
            for c in cut or [ring]:
                best = min(best, min(_pt_seg(x, y, c[i], c[(i + 1) % len(c)]) for i in range(len(c))) - r)
        out.append((best, h))
    return out


def _npth_text(gap, p):
    return (f"Copper is {max(0.0, gap):.2f} mm from the unplated hole at X {p['x_mm']:.2f} mm, Y {p['y_mm']:.2f} mm"
            f"{' (' + p['ref'] + ')' if p.get('ref') else ''}; JLC asks at least {COPPER_EDGE_MM:g} mm.")


def npth_findings(doc):
    return [_npth_text(gap, p) for gap, p in npth_gaps(doc) if gap < COPPER_EDGE_MM - TOL_MM]


def footprint_fixes(doc):
    """{finding text: [ref]} for the unplated-hole findings whose copper is a pad of the hole's OWN footprint (a library footprint primitive):
    the footprint is what to fix, not the routing. The result and Check board popups offer the agent for these."""
    out = {}
    for gap, h in npth_gaps(doc):
        ref = h.get("ref")
        if not ref or gap >= COPPER_EDGE_MM - TOL_MM:
            continue
        r = h["hole_mm"] / 2
        own = min((gerber_geometry.pad_distance(p, h["x_mm"], h["y_mm"]) - r for p in doc.get("pads", [])
                   if p is not h and p.get("ref") == ref and "x_mm" in p and p.get("layer") in _COPPER and not gerber_geometry.hole_only(p)),
                  default=math.inf)
        if own < COPPER_EDGE_MM - TOL_MM:
            out[_npth_text(gap, h)] = [ref]
    return out


def fixes(pcb):
    """footprint_fixes of a board file; {} when it cannot be read (the findings say so)."""
    try:
        return footprint_fixes(pcbdoc.read_pcbdoc(pcb, geometry=True))
    except Exception:       # noqa: BLE001
        return {}


def findings(pcb):
    try:
        pts = outline(pathlib.Path(pcb))
        doc = pcbdoc.read_pcbdoc(pcb, geometry=True)
        holes = npth_findings(doc)
        if len(pts) < 3:
            return holes + ["Distances to the board edge: not determined (the board outline could not be read)."]
        parts, copper = gaps(doc, pts)
    except Exception:       # noqa: BLE001 - said, never guessed
        return ["Distances to the board edge and copper at unplated holes: not determined (the board file could not be read)."]

    def natural(s):
        return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)]

    out = [f"{ref}: the part is {gap:.2f} mm from the board edge; JLC assembly asks more than {PART_EDGE_MM:g} mm."
           for ref, gap in sorted(parts.items(), key=lambda kv: natural(kv[0])) if gap <= PART_EDGE_MM + TOL_MM]
    out += [f"{net or 'Copper with no net'}: copper is {gap:.2f} mm from the board edge; JLC asks at least {COPPER_EDGE_MM:g} mm."
            for net, gap in sorted(copper.items()) if gap < COPPER_EDGE_MM - TOL_MM]
    return out + holes
