"""R3 / W31: crystal layout rules in the router (owner 27/11, OD-2; AN2867 for nearness and keep-out, general knowledge for the number).

  - no track or via of another net (ground excepted) inside a crystal's courtyard on its outer layer and the adjacent inner layer;
  - no via on a crystal net (the path from the MCU pin to the crystal pad stays on one layer);
  - the track from the MCU pin to the crystal pad is at most MAX_TRACK_MM long (general knowledge; AN2867 gives no number).

`zones(doc, rules)` is what the two engines (route.Router, negotiate.Negotiator) keep foreign copper out of; `violations(doc, items, rules)`
is the exact check of a finished route, which names the numbers. A crystal is a part whose ref is Y<n> or X<n> (or named in rules["crystal_refs"], which the bridge fills from the BOM roles).
Nothing here guesses: a path that cannot be followed is "not determined", not a pass."""
import math
import re

MAX_TRACK_MM = 10.0          # general knowledge (OD-2); AN2867 gives no number
COURTYARD_MM = 0.6           # pads' box grown by this (IPC-7351B excess 0.25 mm plus the body that overhangs the pads)
_YREF = re.compile(r"^[YX]\d+$", re.I)          # the same refs schematic_review and the layout weights take for a crystal (Y and X)
JOIN_MARGIN_MM = 0.15         # a track end counts as on a pad when it lies inside the pad shape grown by this (routers end tracks at the pad edge)


def is_crystal_ref(ref):
    """The one test every stage uses for "this reference is a crystal or oscillator": Y<n> or X<n>. (The BOM role "crystal" / "oscillator"
    adds refs through rules["crystal_refs"], see refs_from_bom.)"""
    return bool(_YREF.match(str(ref or "")))


def refs_from_bom(lines):
    """Refs of the BOM lines whose role names a crystal or an oscillator ("crystal", "xtal", "oscillator", "resonator"), whatever their designator."""
    out = []
    for ln in lines or ():
        if not isinstance(ln, dict):
            continue
        txt = " ".join(str(ln.get(k) or "") for k in ("role", "value", "mpn", "description"))
        if re.search(r"crystal|xtal|oscillator|resonator", txt, re.I) and not re.search(r"load cap|loading cap", str(ln.get("role") or ""), re.I):
            out += [str(r) for r in ln.get("refs") or [] if re.match(r"^(?![CRLDQUJP]\d)[A-Za-z]+\d+$", str(r), re.I)]
    return out


_LAYER_NAME = {1: "top layer", 32: "bottom layer", 3: "Mid-Layer 2"}
_GND = re.compile(r"^(?:[ADPSEC]?GND\w*|VSS\w*|GROUND)$", re.I)


def _rect(p):
    sx, sy = p.get("sx_mm", 0) or 0, p.get("sy_mm", 0) or 0
    rot = float(p.get("rot") or 0) % 180
    if abs(rot - 90) < 0.5:
        sx, sy = sy, sx
    elif min(rot, 180 - rot) > 0.5:
        sx = sy = math.hypot(sx, sy)
    return p["x_mm"] - sx / 2, p["y_mm"] - sy / 2, p["x_mm"] + sx / 2, p["y_mm"] + sy / 2


def zones(doc, rules=None):
    """[{"ref", "rect", "layer" (1 top, 32 bottom, None = both), "layers" (item layers closed to foreign copper: top {1}, bottom {32, 3}, both {1, 32, 3}; the one
    source of the routers and of violations), "own": {nets}, "allow": {own nets and grounds}, "pads": [...]}] of every crystal."""
    refs = {str(r).upper() for r in (rules or {}).get("crystal_refs") or ()}
    by = {}
    for p in (doc or {}).get("pads", []):
        ref = str(p.get("ref") or "")
        if ref and "x_mm" in p and (is_crystal_ref(ref) or ref.upper() in refs):
            by.setdefault(ref, []).append(p)
    out = []
    for ref, pads in sorted(by.items()):
        if len(pads) < 2 or (len(pads) > 4 and ref.upper() not in refs):
            continue
        boxes = [_rect(p) for p in pads]
        rect = (min(b[0] for b in boxes) - COURTYARD_MM, min(b[1] for b in boxes) - COURTYARD_MM,
                max(b[2] for b in boxes) + COURTYARD_MM, max(b[3] for b in boxes) + COURTYARD_MM)
        layers = {p.get("layer") for p in pads}
        layer = layers.pop() if len(layers) == 1 and next(iter(layers)) in (1, 32) else None
        nets = {p["net"] for p in pads if p.get("net") and str(p["net"]).upper() not in ("NC", "N/C")}
        own = {n for n in nets if not _GND.match(str(n))}
        grounds = {p["net"] for p in (doc or {}).get("pads", []) if p.get("net") and _GND.match(str(p["net"]))}
        closed = {1, 32, 3} if layer is None else {1} if layer == 1 else {32, 3}          # item layers: Mid-Layer 2 (3) only under a bottom crystal
        out.append({"ref": ref, "rect": rect, "layer": layer, "layers": closed, "own": own, "allow": own | grounds, "pads": pads})
    return out


def _pt_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _seg_cross(a, b, c, d):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def _seg_hits_rect(x1, y1, x2, y2, half, rect):
    """Does the track (a segment with half width) touch the rectangle? Exact: the distance of the segment to the box is below the half width
    (a track passing a corner at 45 degrees is judged by the round distance to the corner, as the routers keep it, not by a square grown box)."""
    x0, y0, X1, Y1 = rect
    if max(x1, x2) + half < x0 or min(x1, x2) - half > X1 or max(y1, y2) + half < y0 or min(y1, y2) - half > Y1:
        return False
    for x, y in ((x1, y1), (x2, y2)):
        if x0 <= x <= X1 and y0 <= y <= Y1:
            return True
    corners = [(x0, y0), (X1, y0), (X1, Y1), (x0, Y1)]
    for k in range(4):
        if _seg_cross((x1, y1), (x2, y2), corners[k], corners[(k + 1) % 4]):
            return True
    d = min(_pt_seg(cx, cy, x1, y1, x2, y2) for cx, cy in corners)
    d = min(d, math.hypot(max(x0 - x1, 0, x1 - X1), max(y0 - y1, 0, y1 - Y1)), math.hypot(max(x0 - x2, 0, x2 - X1), max(y0 - y2, 0, y2 - Y1)))
    return d < half


def _on_pad(pt, pad, margin):
    x0, y0, x1, y1 = _rect(pad)
    return x0 - margin <= pt[0] <= x1 + margin and y0 - margin <= pt[1] <= y1 + margin


def _path_mm(tracks, a, b, pad_a=None, pad_b=None, tol=0.05):
    """Length of the shortest chain of `tracks` from pad a to pad b (points; pad_a, pad_b are the pad dicts), or None when they are not joined.
    A track is joined to a pad when its end lies inside the pad shape plus JOIN_MARGIN_MM and the track half width (a router ends a track at the pad
    edge, not at its centre); the stretch from that end to the pad centre counts in the length (centre to centre is what is judged)."""
    import heapq
    pts = []

    def node(p):
        for k, q in enumerate(pts):
            if math.hypot(p[0] - q[0], p[1] - q[1]) <= tol:
                return k
        pts.append(p)
        return len(pts) - 1

    adj = {}

    def link(u, v, w):
        adj.setdefault(u, []).append((v, w))
        adj.setdefault(v, []).append((u, w))

    ends = []
    for t in tracks:
        u, v = node((t["x1"], t["y1"])), node((t["x2"], t["y2"]))
        link(u, v, math.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]))
        ends += [(u, (t["x1"], t["y1"]), t["width"] / 2), (v, (t["x2"], t["y2"]), t["width"] / 2)]
    s, e = len(pts), len(pts) + 1
    pts += [a, b]
    for k, pt, half in ends:
        for centre, pad, idx in ((a, pad_a, s), (b, pad_b, e)):
            if (pad is not None and _on_pad(pt, pad, JOIN_MARGIN_MM + half)) or (pad is None and math.hypot(pt[0] - centre[0], pt[1] - centre[1]) <= tol):
                link(idx, k, math.hypot(pt[0] - centre[0], pt[1] - centre[1]))
    dist, heap = {s: 0.0}, [(0.0, s)]
    while heap:
        d, u = heapq.heappop(heap)
        if u == e:
            return d
        if d > dist.get(u, 1e18):
            continue
        for v, w in adj.get(u, ()):
            if d + w < dist.get(v, 1e18):
                dist[v] = d + w
                heapq.heappush(heap, (d + w, v))
    return None


def violations(doc, items, rules=None, max_track_mm=MAX_TRACK_MM):
    """Strings naming each broken crystal rule of a finished route (`items` as the router returns them: kind track|via with x1..y2 / x, y, net, layer).
    A path that is not joined is not judged (the route reports unrouted nets itself)."""
    out = []
    tracks = [i for i in items if i["kind"] == "track"]
    vias = [i for i in items if i["kind"] == "via"]
    for z in zones(doc, rules):
        rect, own, allow = z["rect"], z["own"], z["allow"]
        bad = {}
        for t in tracks:
            if t["net"] not in allow and _seg_hits_rect(t["x1"], t["y1"], t["x2"], t["y2"], t["width"] / 2, rect) and \
                    t["layer"] in z["layers"]:
                bad.setdefault(t["net"] or "(no net)", ("track", set()))[1].add(_LAYER_NAME.get(t["layer"], "a layer"))
        for v in vias:
            r = v["dia"] / 2
            if v["net"] not in allow and math.hypot(max(rect[0] - v["x"], 0, v["x"] - rect[2]), max(rect[1] - v["y"], 0, v["y"] - rect[3])) < r:
                bad.setdefault(v["net"] or "(no net)", ("via", set()))
        for n in sorted(bad):
            kind, lays = bad[n]
            lay = " and ".join(sorted(lays, key=lambda x: (x != "top layer", x)))
            out.append(f"{z['ref']}: a {kind} of {n} runs through the crystal courtyard (" + (f"on the {lay}; " if lay else "") +
                       "no other net's copper may be under a crystal" + (" there)" if lay else ")"))
        for net in sorted(own):
            nv = sum(1 for v in vias if v["net"] == net)
            if nv:
                out.append(f"{z['ref']}: {nv} via(s) on {net} (a crystal net stays on one layer, no vias)")
            mine = [p for p in z["pads"] if p.get("net") == net]
            others = [p for p in (doc or {}).get("pads", []) if p.get("net") == net and p.get("ref") != z["ref"]]
            if not mine or not others:
                continue
            ic = max(others, key=lambda p: sum(1 for q in doc["pads"] if q.get("ref") == p.get("ref")))
            nt = [t for t in tracks if t["net"] == net]
            got = [L for L in (_path_mm(nt, (ic["x_mm"], ic["y_mm"]), (q["x_mm"], q["y_mm"]), ic, q) for q in mine) if L is not None]
            if got and min(got) > max_track_mm:
                out.append(f"{z['ref']}: {net} track is {min(got):.1f} mm from {ic.get('ref')} pin {ic.get('name')}, over the {max_track_mm:g} mm limit "
                           f"(general knowledge, AN2867 gives no number): place the crystal nearer the MCU pins and route again")
    return out
