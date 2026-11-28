"""The last step every built footprint goes through, whatever it came from (EasyEDA, vendor zip, KiCad, generated):

  * a real courtyard on Mechanical Layer 15: one closed rectangle around all pad copper and the part's body (3D model and
    drawn outline) plus the IPC-7351B Level B excess (shared/reference/standards/ipc-7351b-courtyard.en.md);
  * a reduced paste opening on every exposed / thermal pad (a PASTE spec line right after its PAD line);
  * the offsets of the pad-box centre from the library origin and of the body centre from the pad-box centre.

Imported geometry is not trusted: what cannot be read is said to be not read, never assumed. Spec lines are in mil
(see partlib_convert), results in mm. Applying finish() twice changes nothing (MARK).
"""
import math
import re

from partlib_convert import MM

EXCESS_MM = 0.25                    # IPC-7351B Level B (nominal) courtyard excess
GRID_MM = 0.05                      # the courtyard is rounded outward to this grid
OFFSET_MM = 0.25                    # an offset beyond this moves the pick-and-place point (our choice, as the CPL flag)
PASTE_COVERAGE = 0.65               # of the pad area: inside IPC-7525's 50-80 % for a thermal pad (general knowledge)
EP_AREA_RATIO = 3.0                 # an exposed pad between the other pads is this many times their median area ...
EP_AREA_ALONE = 4.0                 # ... or this many times when only inside their copper box ...
EP_MIN_OTHERS = 4                   # ... of a part with at least this many other pads
PASTE_NOTE = ("exposed pad paste about 65 % of the pad (IPC-7525 range 50-80 %, general knowledge); "
              "the datasheet's stencil recommendation was not read")
MARK = "COURTYARD|1"                # a finished footprint (the bridge ignores a line kind it does not know)
COURT, FAB = "Mechanical Layer 15", "Mechanical Layer 13"
COURT_WIDTH = 2                     # mil
MAX_STEP = 40_000_000


# ------------------------------------------------------------------ pads and drawn outlines

def _pad_box(f):
    """(x0, y0, x1, y1) mm of a PAD line's copper (rotation applied); a hole or slot larger than the copper counts."""
    x, y, rot = float(f[2]) / MM, float(f[3]) / MM, math.radians(float(f[4] or 0))
    w, h = float(f[11]) / MM, float(f[12]) / MM
    hole, slot = float(f[7] or 0) / MM, float(f[9] or 0) / MM
    if hole:
        along = slot if f[8] == "2" else hole
        turned = float(f[10] or 0) % 180 != 0
        w, h = max(w, hole if turned else along), max(h, along if turned else hole)
    hx = (abs(w * math.cos(rot)) + abs(h * math.sin(rot))) / 2
    hy = (abs(w * math.sin(rot)) + abs(h * math.cos(rot))) / 2
    return x - hx, y - hy, x + hx, y + hy


def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _grow(box, by):
    return None if box is None else (box[0] - by, box[1] - by, box[2] + by, box[3] + by)


def _centre(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def pad_box(lines):
    """The box around all pad copper (mm). A copperless peg hole (unplated, no ring) is not copper: it counts only when there
    is nothing else."""
    copper, holes = [], []
    for ln in lines:
        f = ln.split("|")
        if f[0] != "PAD" or len(f) < 14:
            continue
        bare = f[6] == "0" and float(f[7] or 0) > 0 and max(float(f[11]), float(f[12])) <= float(f[7]) + 0.05
        (holes if bare else copper).append(_pad_box(f))
    return _union(copper) or _union(holes)


def _all_pads_box(lines):
    return _union([_pad_box(f) for f in (ln.split("|") for ln in lines) if f[0] == "PAD" and len(f) >= 14])


def _layer_of(f):
    if f[0] == "TRACK" and len(f) >= 7:
        return f[6]
    if f[0] == "ARC" and len(f) >= 8:
        return f[7]
    if f[0] == "REGION" and len(f) >= 2:
        return f[1]
    return None


def _drawn_box(lines, layer):
    pts = []
    for ln in lines:
        f = ln.split("|")
        if _layer_of(f) != layer:
            continue
        try:
            if f[0] == "TRACK":
                pts += [(float(f[1]), float(f[2])), (float(f[3]), float(f[4]))]
            elif f[0] == "ARC":
                cx, cy, r = float(f[1]), float(f[2]), float(f[3])
                pts += [(cx - r, cy - r), (cx + r, cy + r)]
            else:
                c = [float(v) for v in f[3:] if v]
                pts += list(zip(c[0::2], c[1::2]))
        except ValueError:
            continue
    if not pts:
        return None
    return (min(p[0] for p in pts) / MM, min(p[1] for p in pts) / MM, max(p[0] for p in pts) / MM, max(p[1] for p in pts) / MM)


# ------------------------------------------------------------------ the 3D body

_ENTITY = re.compile(r"#(\d+)\s*=\s*(.*?)\s*;\s*(?=#\d+\s*=|ENDSEC)", re.S)
_ROOTS = re.compile(r"\(?\s*(MANIFOLD_SOLID_BREP|BREP_WITH_VOIDS|FACETED_BREP|SHELL_BASED_SURFACE_MODEL|FACE_BASED_SURFACE_MODEL)\b")
_REF = re.compile(r"#(\d+)")


def _triple(ent, ref):
    """The numbers of a CARTESIAN_POINT or DIRECTION."""
    args = ent[ref]
    inner = args[args.index("(") + 1:args.rindex(")")]
    v = [float(n) for n in inner[inner.index("(") + 1:inner.index(")")].split(",")]
    return (v + [0.0, 0.0, 0.0])[:3]


def _unit(v):
    n = math.hypot(*v) or 1.0
    return [c / n for c in v]


def _arc_points(ent, edge_args):
    """Where a circular edge reaches furthest along each axis (a half-round end sticks out past its two vertices)."""
    v1, v2, curve = _REF.findall(edge_args)[:3]
    circle = ent[curve]
    if not circle.startswith("CIRCLE"):
        return []
    place = _REF.findall(circle)[0]
    radius = float(circle[:circle.rindex(")")].rsplit(",", 1)[1])
    refs = _REF.findall(ent[place])
    c = _triple(ent, refs[0])
    n = _unit(_triple(ent, refs[1]))
    x = _triple(ent, refs[2])
    dot = sum(a * b for a, b in zip(x, n))
    x = _unit([a - dot * b for a, b in zip(x, n)])
    y = [n[1] * x[2] - n[2] * x[1], n[2] * x[0] - n[0] * x[2], n[0] * x[1] - n[1] * x[0]]

    def angle(vertex):
        p = _triple(ent, _REF.findall(ent[vertex])[-1])
        d = [a - b for a, b in zip(p, c)]
        return math.atan2(sum(a * b for a, b in zip(d, y)), sum(a * b for a, b in zip(d, x)))

    t1, t2 = angle(v1), angle(v2)
    if not edge_args.rstrip(" )").endswith(".T."):
        t1, t2 = t2, t1
    span = (t2 - t1) % (2 * math.pi)
    if v1 == v2 or span < 1e-9:
        span = 2 * math.pi
    out = []
    for i in range(3):
        peak = math.atan2(y[i], x[i])
        for t in (peak, peak + math.pi):
            if (t - t1) % (2 * math.pi) <= span:
                out.append(tuple(c[k] + radius * (math.cos(t) * x[k] + math.sin(t) * y[k]) for k in range(3)))
    return out


def step_points(text):
    """(points [(x, y, z) mm], "") of a STEP body: the vertices and circular-edge extremes that belong to its solids and shells
    (loose construction geometry is not the part); ([], why) when the size cannot be told from the file (an assembly whose parts
    are placed by transforms, unknown units, no geometry)."""
    if not _ENTITY.search(text):
        return [], "the file holds no STEP model"
    if "NEXT_ASSEMBLY_USAGE_OCCURRENCE" in text or "MAPPED_ITEM" in text:
        return [], "the STEP file is an assembly"
    scale = 1.0
    if re.search(r"CONVERSION_BASED_UNIT\s*\(\s*'INCH", text, re.I):
        scale = 25.4
    elif not re.search(r"SI_UNIT\s*\(\s*\.MILLI\.\s*,\s*\.METRE\.", text):
        return [], "the STEP file's length unit is not millimetres or inches"
    ent = {m.group(1): m.group(2) for m in _ENTITY.finditer(text)}
    roots = [i for i, args in ent.items() if _ROOTS.match(args)]
    if not roots:
        return [], "the STEP file has no solid or surface model"
    seen, todo = set(), roots
    while todo:
        i = todo.pop()
        if i not in seen and i in ent:
            seen.add(i)
            todo += _REF.findall(ent[i])
    pts = []
    for i in seen:
        args = ent[i]
        try:
            if args.startswith("VERTEX_POINT"):
                pts.append(tuple(_triple(ent, _REF.findall(args)[-1])))
            elif args.startswith("EDGE_CURVE"):
                pts += _arc_points(ent, args)
        except (KeyError, IndexError, ValueError):
            continue
    if not pts:
        return [], "the STEP file has no vertex the tool can read"
    return [(p[0] * scale, p[1] * scale, p[2] * scale) for p in pts], ""


def body_box(points, model):
    """The body's box (mm) in footprint coordinates: turned by the model's rx, ry, rz, then moved by its dx, dy (mil)."""
    m = model or {}
    for axis, key in ((0, "rx"), (1, "ry"), (2, "rz")):
        a = math.radians(float(m.get(key) or 0))
        if not a:
            continue
        c, s = math.cos(a), math.sin(a)
        u, v = (axis + 1) % 3, (axis + 2) % 3
        turned = []
        for p in points:
            q = list(p)
            q[u], q[v] = p[u] * c - p[v] * s, p[u] * s + p[v] * c
            turned.append(q)
        points = turned
    dx, dy = float(m.get("dx") or 0) / MM, float(m.get("dy") or 0) / MM
    return (min(p[0] for p in points) + dx, min(p[1] for p in points) + dy,
            max(p[0] for p in points) + dx, max(p[1] for p in points) + dy)


def read_body(step_path, model):
    """(box mm or None, why not)."""
    try:
        with open(step_path, "r", encoding="latin-1") as fh:
            text = fh.read(MAX_STEP + 1)
    except OSError as exc:
        return None, f"the STEP file could not be opened ({type(exc).__name__})"
    if len(text) > MAX_STEP:
        return None, "the STEP file is too large to read"
    points, why = step_points(text)
    return (body_box(points, model), "") if points else (None, why)


# ------------------------------------------------------------------ exposed pads and paste

def exposed_pads(lines):
    """Indexes (in `lines`) of the PAD lines that are exposed / thermal pads: a surface pad of a part with at least
    EP_MIN_OTHERS other pads that is much larger than they are (median area) and enclosed by them: EP_AREA_RATIO times with its
    centre between their centres, or EP_AREA_ALONE times with its centre inside their copper box (a pad at the end of a part
    is not enclosed). Found by geometry, so any package and any size."""
    pads = []
    for i, ln in enumerate(lines):
        f = ln.split("|")
        if f[0] == "PAD" and len(f) >= 14 and not (f[6] == "0" and float(f[7] or 0)):          # a bare peg hole is no pad
            pads.append((i, _pad_box(f), float(f[11]) * float(f[12]) / MM / MM, f[5] == "Top Layer" and not float(f[7] or 0)))
    out = []
    for i, box, area, surface in pads:
        if not surface:
            continue
        cx, cy = _centre(box)
        # small pads lying wholly inside this one (split paste or via lands) are part of it, not its neighbours
        others = [(b, a) for j, b, a, _ in pads
                  if j != i and not (b[0] >= box[0] and b[1] >= box[1] and b[2] <= box[2] and b[3] <= box[3])]
        if len(others) < EP_MIN_OTHERS:
            continue
        median = sorted(a for _, a in others)[len(others) // 2]
        centres = [_centre(b) for b, _ in others]
        between = _union([(x, y, x, y) for x, y in centres])
        around = _union([b for b, _ in others])
        if (area >= EP_AREA_RATIO * median and between[0] < cx < between[2] and between[1] < cy < between[3]) or            (area >= EP_AREA_ALONE * median and around[0] < cx < around[2] and around[1] < cy < around[3]):
            out.append(i)
    return out


def paste_expansion(w, h, coverage=PASTE_COVERAGE):
    """The (negative) paste mask expansion that leaves an opening of `coverage` of a w x h pad: (w + 2e)(h + 2e) = c w h."""
    return -((w + h) - math.sqrt((w + h) ** 2 - 4 * (1 - coverage) * w * h)) / 4


def add_paste(lines):
    """The lines with a PASTE|expansion_mil line after every exposed pad (older ones removed), and how many there are."""
    lines = [ln for ln in lines if not ln.startswith("PASTE|")]
    marked = set(exposed_pads(lines))
    out = []
    for i, ln in enumerate(lines):
        out.append(ln)
        if i in marked:
            f = ln.split("|")
            out.append(f"PASTE|{round(paste_expansion(float(f[11]), float(f[12])), 3)}")
    return out, len(marked)


# ------------------------------------------------------------------ courtyard, offsets, the whole step

def courtyard_box(lines, body, source):
    """The courtyard rectangle (mm), outward on the 0.05 mm grid, or None for a footprint without pads. `body`: the 3D body
    box or None. An EasyEDA / vendor "courtyard" is only its body outline, so it gets the excess like the fab drawing;
    a KiCad or generated one already includes it and is never shrunk."""
    pads = _all_pads_box(lines)
    if pads is None:
        return None
    own = _drawn_box(lines, COURT)
    if source in ("easyeda", "vendor"):
        own = _grow(own, EXCESS_MM)
    box = _union([_grow(pads, EXCESS_MM), _grow(body, EXCESS_MM), _grow(_drawn_box(lines, FAB), EXCESS_MM), own])
    return (math.floor(box[0] / GRID_MM + 1e-6) * GRID_MM, math.floor(box[1] / GRID_MM + 1e-6) * GRID_MM,
            math.ceil(box[2] / GRID_MM - 1e-6) * GRID_MM, math.ceil(box[3] / GRID_MM - 1e-6) * GRID_MM)


def _court_lines(box):
    x0, y0, x1, y1 = (round(v * MM, 3) + 0.0 for v in box)
    return [f"TRACK|{a}|{b}|{c}|{d}|{COURT_WIDTH}|{COURT}"
            for a, b, c, d in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0))]


def finish_lines(lines, body, source):
    """The finished spec lines of a footprint; unchanged when already finished."""
    if MARK in lines:
        return lines
    box = courtyard_box(lines, body, source)
    if box is None:
        return lines
    kept = []
    for ln in lines:
        f = ln.split("|")
        if _layer_of(f) != COURT:
            kept.append(ln)
        elif source in ("easyeda", "vendor"):                      # the source's body outline stays, as fab drawing
            kept.append("|".join(FAB if v == COURT else v for v in f))
    kept, _ = add_paste(kept)
    return kept + _court_lines(box) + [MARK]


def offsets(lines, body):
    """{"origin_to_pad_centre_mm": [dx, dy], "body_to_pad_centre_mm": [dx, dy] or None when no 3D body was read}: where the
    pad-box centre is from the library origin, and where the body's centre is from the pad-box centre."""
    pads = pad_box(lines)
    if pads is None:
        return None
    px, py = _centre(pads)
    r = lambda v: round(v, 3) + 0.0
    return {"origin_to_pad_centre_mm": [r(px), r(py)],
            "body_to_pad_centre_mm": [r(_centre(body)[0] - px), r(_centre(body)[1] - py)] if body else None}


def offset_findings(name, off):
    """Production (CPL / DFM) findings of a footprint's offsets: any beyond OFFSET_MM moves the pick-and-place point."""
    out = []
    for key, what in (("origin_to_pad_centre_mm", "the pad centre is off the footprint origin"),
                      ("body_to_pad_centre_mm", "the 3D model's body is off the pad centre")):
        v = (off or {}).get(key)
        if v and math.hypot(*v) > OFFSET_MM + 1e-6:
            out.append({"class": "production", "stage": "DFM", "code": key.removesuffix("_mm"), "offset_mm": v,
                        "text": f"Production (CPL/DFM): footprint {name}: {what} by {math.hypot(*v):.2f} mm "
                                f"(x {v[0]:+.2f}, y {v[1]:+.2f}); the placement point can be wrong, check it in JLC's placement preview"})
    return out


def finish(fpentry):
    """Finish one built footprint (partlib.Build.footprints[name]) in place. Returns {"offsets", "findings", "issues", "paste"}
    (paste: None, or what was done to the exposed pads and on what basis)."""
    fp, source = fpentry["fp"], fpentry.get("source", "")
    name = fp.get("name") or "?"
    body, why = None, "no 3D model"
    if fpentry.get("steps"):
        body, why = read_body(fpentry["steps"][0], fpentry.get("model") or fp.get("model"))
    issues = []
    if body is None and fpentry.get("steps"):
        issues.append(f"footprint {name}: the body size was not read from its model ({why}); the courtyard is from the pads and "
                      "the drawn outline only")
    elif body is None and not (_drawn_box(fp["lines"], FAB) or _drawn_box(fp["lines"], COURT)):
        issues.append(f"footprint {name}: the body size was not read (no 3D model, no drawn outline); the courtyard covers the pads only")
    fp["lines"] = finish_lines(fp["lines"], body, source)
    off = offsets(fp["lines"], body)
    findings = offset_findings(name, off)
    pads = sum(ln.startswith("PASTE|") for ln in fp["lines"])
    paste = {"pads": pads, "coverage": PASTE_COVERAGE, "basis": PASTE_NOTE} if pads else None
    return {"offsets": off, "findings": findings, "issues": issues + [f["text"] for f in findings], "paste": paste}
