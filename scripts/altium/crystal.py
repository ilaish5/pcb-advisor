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
    """[{"ref", "rect", "layer" (1 top, 32 bottom, None = both), "own": {nets}, "allow": {own nets and grounds}, "pads": [...]}] of every crystal."""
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
        out.append({"ref": ref, "rect": rect, "layer": layer, "own": own, "allow": own | grounds, "pads": pads})
    return out


def _seg_hits_rect(x1, y1, x2, y2, half, rect):
    """Does the track (a segment with half width) touch the rectangle? Exact: distance of the segment to the box."""
    x0, y0, X1, Y1 = rect
    if max(x1, x2) + half < x0 or min(x1, x2) - half > X1 or max(y1, y2) + half < y0 or min(y1, y2) - half > Y1:
        return False
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) / 0.05))
    for k in range(n + 1):
        t = k / n
        x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        if x0 - half <= x <= X1 + half and y0 - half <= y <= Y1 + half:
            return True
    return False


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
                    (z["layer"] is None or t["layer"] in (z["layer"], 3)):
                bad[t["net"] or "(no net)"] = "track"
        for v in vias:
            r = v["dia"] / 2
            if v["net"] not in allow and rect[0] - r <= v["x"] <= rect[2] + r and rect[1] - r <= v["y"] <= rect[3] + r:
                bad[v["net"] or "(no net)"] = "via"
        for n in sorted(bad):
            out.append(f"{z['ref']}: a {bad[n]} of {n} runs through the crystal courtyard (no other net's copper may be under a crystal)")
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
