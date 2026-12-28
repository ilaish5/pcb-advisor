"""The last step every built footprint goes through, whatever it came from (EasyEDA, vendor zip, KiCad, generated):

  * a real courtyard on Mechanical Layer 15: one closed rectangle around all pad copper and the part's body (3D model and
    drawn outline) plus the IPC-7351B Level B excess (shared/reference/standards/ipc-7351b-courtyard.en.md);
  * a reduced paste opening on every exposed / thermal pad (a PASTE spec line right after its PAD line);
  * the offsets of the pad-box centre from the library origin and of the body centre from the pad-box centre;
  * before all of these, a 3D model with legs or pegs is checked against the footprint's holes and moved only when exactly one
    position puts every leg in a hole (a STEP file's own origin need not be the footprint origin).

Imported geometry is not trusted: what cannot be read is said to be not read, never assumed. Spec lines are in mil
(see partlib_convert), results in mm. Applying finish() twice changes nothing (MARK).
"""
import math
import pathlib
import re

from partlib_convert import MM

EXCESS_MM = 0.25                    # IPC-7351B Level B (nominal) courtyard excess
GRID_MM = 0.05                      # the courtyard is rounded outward to this grid
OFFSET_MM = 0.25                    # an offset beyond this moves the pick-and-place point (our choice, as the CPL flag)
PASTE_COVERAGE = 0.65               # of the pad area: inside IPC-7525's 50-80 % for a thermal pad (general knowledge)
EP_AREA_RATIO = 3.0                 # an exposed pad between the other pads is this many times their median area ...
EP_AREA_ALONE = 4.0                 # ... or this many times when only inside their copper box ...
EP_MIN_OTHERS = 4                   # ... of a part with at least this many other pads
EP_SMALL_RATIO = 1.5                # a centred pad this much bigger than every other pad is a thermal pad on a small package too
EP_CENTRE = 0.1                     # "centred": within this share of the pads' box from its centre
PASTE_NOTE = ("exposed pad paste asked for: about 65 % of the pad (IPC-7525 range 50-80 %, general knowledge); "
              "the datasheet's stencil recommendation was not read")
MARK = "COURTYARD|1"                # a finished footprint (the bridge ignores a line kind it does not know)
COURT, FAB = "Mechanical Layer 15", "Mechanical Layer 13"
COURT_WIDTH = 2                     # mil
MAX_STEP = 40_000_000
LEG_DEPTH = 0.2                     # mm: model geometry this far below the board is a leg or a peg
HOLE_SLOP = 0.15                    # mm a leg may stick out of its hole's outline (drawing tolerance, our choice)
SAME_PLACE = 0.2                    # mm: two positions this close are one answer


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
    hx, hy = half_extent(w, h, rot, len(f) > 13 and f[13] == "1")
    return x - hx, y - hy, x + hx, y + hy


def half_extent(w, h, rot, round_pad):
    """Half the width and height of a w x h pad turned by rot (radians). A round pad is a circle (or, w != h, a stadium): it does
    not grow when turned."""
    if round_pad:
        r, straight = min(w, h) / 2, abs(w - h) / 2
        c, s = (abs(math.cos(rot)), abs(math.sin(rot))) if w >= h else (abs(math.sin(rot)), abs(math.cos(rot)))
        return r + straight * c, r + straight * s
    return (abs(w * math.cos(rot)) + abs(h * math.sin(rot))) / 2, (abs(w * math.sin(rot)) + abs(h * math.cos(rot))) / 2


def _is_peg(f):
    """An unplated hole with no copper ring (a round or slotted peg)."""
    hole = float(f[7] or 0)
    return f[6] == "0" and hole > 0 and min(float(f[11]), float(f[12])) <= hole + 0.05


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
        (holes if _is_peg(f) else copper).append(_pad_box(f))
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
_STRING = re.compile(r"'(?:[^']|'')*'")
_COMMENT = re.compile(r"('(?:[^']|'')*')|/\*.*?\*/", re.S)
_SENSE = re.compile(r"\.\s*([TF])\s*\.\s*\)\s*$")


def _refs(args):
    return _REF.findall(_STRING.sub("''", args))


def _triple(ent, ref):
    """The numbers of a CARTESIAN_POINT or DIRECTION."""
    args = ent[ref]
    inner = _STRING.sub("''", args)
    inner = inner[inner.index("(") + 1:inner.rindex(")")]
    v = [float(n) for n in inner[inner.index("(") + 1:inner.index(")")].split(",")]
    return (v + [0.0, 0.0, 0.0])[:3]


def _unit(v):
    n = math.hypot(*v) or 1.0
    return [c / n for c in v]


def _placement(ent, ref):
    """(origin, unit axis, unit reference direction) of an AXIS2_PLACEMENT_3D; an omitted ($) axis or reference direction has the
    STEP default."""
    args = _STRING.sub("''", ent[ref])
    if not args.startswith("AXIS2_PLACEMENT_3D"):
        raise ValueError("placement")
    fields = [a.strip() for a in args[args.index("(") + 1:args.rindex(")")].split(",")]
    _, origin, axis, direction = fields
    n = _unit(_triple(ent, axis[1:]) if axis != "$" else [0.0, 0.0, 1.0])
    x = _triple(ent, direction[1:]) if direction != "$" else ([1.0, 0.0, 0.0] if abs(n[0]) < 0.999 else [0.0, 1.0, 0.0])
    dot = sum(a * b for a, b in zip(x, n))
    return _triple(ent, origin[1:]), n, _unit([a - dot * b for a, b in zip(x, n)])


def _arc_points(ent, edge_args):
    """Where a circular edge reaches furthest along each axis (a half-round end sticks out past its two vertices)."""
    v1, v2, curve = _refs(edge_args)[:3]
    circle = ent[curve]
    if not circle.startswith("CIRCLE"):
        return []
    place = _refs(circle)[0]
    radius = float(circle[:circle.rindex(")")].rsplit(",", 1)[1])
    c, n, x = _placement(ent, place)
    y = [n[1] * x[2] - n[2] * x[1], n[2] * x[0] - n[0] * x[2], n[0] * x[1] - n[1] * x[0]]

    def angle(vertex):
        p = _triple(ent, _refs(ent[vertex])[-1])
        d = [a - b for a, b in zip(p, c)]
        return math.atan2(sum(a * b for a, b in zip(d, y)), sum(a * b for a, b in zip(d, x)))

    t1, t2 = angle(v1), angle(v2)
    sense = _SENSE.search(edge_args)
    if not sense:
        raise ValueError("edge sense")
    if sense.group(1) == "F":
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
    if "/*" in text:
        text = _COMMENT.sub(lambda m: m.group(1) or " ", text)
    if not _ENTITY.search(text):
        return [], "the file holds no STEP model"
    if "NEXT_ASSEMBLY_USAGE_OCCURRENCE" in text or "MAPPED_ITEM" in text:
        return [], "the STEP file is an assembly: its parts' positions are not composed, so it is not read"
    scale = 1.0
    if re.search(r"CONVERSION_BASED_UNIT\s*\(\s*'INCH", text, re.I):
        scale = 25.4
    elif not re.search(r"SI_UNIT\s*\(\s*\.MILLI\.\s*,\s*\.METRE\.", text):
        return [], "the STEP file's length unit is not millimetres or inches"
    ent = {m.group(1): m.group(2) for m in _ENTITY.finditer(text)}
    roots = [i for i, args in ent.items() if _ROOTS.match(args)]
    if not roots:
        return [], "the STEP file has no solid or surface model"
    seen, todo = set(), list(roots)
    while todo:
        i = todo.pop()
        if i in seen:
            continue
        if i not in ent:
            return [], f"the STEP file refers to an entity that could not be read (#{i})"
        seen.add(i)
        todo += _refs(ent[i])
    pts = []
    for i in seen:
        args = ent[i]
        try:
            if args.startswith("VERTEX_POINT"):
                pts.append(tuple(_triple(ent, _refs(args)[-1])))
            elif args.startswith("EDGE_CURVE"):
                pts += _arc_points(ent, args)
        except (KeyError, IndexError, ValueError):        # a part of the body left out would give a smaller box
            return [], f"the STEP file has an entity the tool cannot read (#{i})"
    if not pts:
        return [], "the STEP file has no vertex the tool can read"
    return [(p[0] * scale, p[1] * scale, p[2] * scale) for p in pts], ""


def _turned(points, m):
    """The points turned by the model's rx, ry, rz."""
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
    return points


def body_box(points, model):
    """The body's box (mm) in footprint coordinates: turned by the model's rx, ry, rz, then moved by its dx, dy (mil)."""
    m = model or {}
    points = _turned(points, m)
    dx, dy = float(m.get("dx") or 0) / MM, float(m.get("dy") or 0) / MM
    return (min(p[0] for p in points) + dx, min(p[1] for p in points) + dy,
            max(p[0] for p in points) + dx, max(p[1] for p in points) + dy)


def _read_points(step_path):
    """(points, "") of a STEP file, or ([], why)."""
    try:
        with open(step_path, "r", encoding="latin-1") as fh:
            text = fh.read(MAX_STEP + 1)
    except OSError as exc:
        return [], f"the STEP file could not be opened ({type(exc).__name__})"
    if len(text) > MAX_STEP:
        return [], "the STEP file is too large to read"
    return step_points(text)


def read_body(step_path, model):
    """(box mm or None, why not)."""
    points, why = _read_points(step_path)
    return (body_box(points, model), "") if points else (None, why)


# ------------------------------------------------------------------ the model against the holes

def _holes(lines):
    """[(cx, cy, half width, half height)] mm of every drilled hole or slot."""
    out = []
    for ln in lines:
        f = ln.split("|")
        if f[0] != "PAD" or len(f) < 14 or not float(f[7] or 0):
            continue
        hole, slot = float(f[7]) / MM, float(f[9] or 0) / MM
        along = slot if f[8] == "2" and slot else hole
        turned = float(f[10] or 0) % 180 != 0
        out.append((float(f[2]) / MM, float(f[3]) / MM, (hole if turned else along) / 2, (along if turned else hole) / 2))
    return out


def _clusters(points, join):
    """Boxes (x0, y0, x1, y1) of the groups of points no more than `join` apart; the order of the points does not matter."""
    boxes = [(x, y, x, y) for x, y in sorted(set(points))]
    merged = True
    while merged:
        merged, out = False, []
        for b in boxes:
            near = [o for o in out if b[0] <= o[2] + join and o[0] <= b[2] + join and b[1] <= o[3] + join and o[1] <= b[3] + join]
            for o in near:
                out.remove(o)
                merged = True
            out.append(_union([b] + near))
        boxes = out
    return boxes


def _hole_of(box, holes, dx, dy):
    """The index of the hole that holds the box moved by (dx, dy), or None."""
    for i, (cx, cy, hx, hy) in enumerate(holes):
        if (box[0] + dx >= cx - hx - HOLE_SLOP and box[2] + dx <= cx + hx + HOLE_SLOP
                and box[1] + dy >= cy - hy - HOLE_SLOP and box[3] + dy <= cy + hy + HOLE_SLOP):
            return i
    return None


def align_model(lines, points, model):
    """(state, model). The model's legs and pegs (its geometry below the board) against the footprint's holes:
      None        nothing to check (no holes, or the model has nothing below the board); the model is untouched
      "fits"      everything below the board is already inside a hole
      "moved"     it is not, and exactly one x / y move puts every leg in a hole, two or more of them in different holes; the
                  returned model has that dx, dy (mil)
      "unaligned" neither: the model is untouched and its position must be said to be wrong or unknown (never guessed)
    Rotation is never searched."""
    holes = _holes(lines)
    if not holes:
        return None, model
    m = model or {}
    low = [(p[0], p[1]) for p in _turned(points, m) if p[2] < -LEG_DEPTH]
    if not low:
        return None, model
    dx, dy = float(m.get("dx") or 0) / MM, float(m.get("dy") or 0) / MM
    if all(_hole_of((x, y, x, y), holes, dx, dy) is not None for x, y in low):
        return "fits", model
    legs = _clusters(low, 2 * min(max(h[2], h[3]) for h in holes))    # one leg is no wider than the smallest hole is long
    found = []
    for leg in legs:
        for hole in holes:
            tx, ty = hole[0] - _centre(leg)[0], hole[1] - _centre(leg)[1]
            used = [_hole_of(b, holes, tx, ty) for b in legs]
            if None in used or len(set(used)) < 2:
                continue
            # the middle of what every matched pair says
            tx = sum(holes[i][0] - _centre(b)[0] for b, i in zip(legs, used)) / len(legs)
            ty = sum(holes[i][1] - _centre(b)[1] for b, i in zip(legs, used)) / len(legs)
            if all(_hole_of(b, holes, tx, ty) is not None for b in legs):
                found.append((tx, ty))
    if not found or any(math.dist(found[0], other) > SAME_PLACE for other in found):
        return "unaligned", model
    tx, ty = found[0]
    return "moved", {**m, "dx": round(tx * MM, 3) + 0.0, "dy": round(ty * MM, 3) + 0.0}


# ------------------------------------------------------------------ exposed pads and paste

def exposed_pads(lines):
    """Indexes (in `lines`) of the PAD lines that are exposed / thermal pads, found by geometry (any package and any size):
      * a surface pad centred in the box of all pads, bigger (EP_SMALL_RATIO) than every other pad, with pads on both sides of it
        (small DFNs and few-pin packages); or
      * with at least EP_MIN_OTHERS other pads, much larger than their median area and enclosed by them: EP_AREA_RATIO times with
        its centre between their centres, or EP_AREA_ALONE times with its centre inside their copper box (off-centre pads).
    A pad at the end of a part is not enclosed."""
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
        if len(others) < 2:
            continue
        whole = _union([b for _, b, _, _ in pads])
        centres = [_centre(b) for b, _ in others]
        flanked = any(min(c[k] for c in centres) < (cx, cy)[k] < max(c[k] for c in centres) for k in (0, 1))
        centred = all(abs((cx, cy)[k] - _centre(whole)[k]) <= EP_CENTRE * (whole[k + 2] - whole[k]) for k in (0, 1))
        if centred and flanked and area >= EP_SMALL_RATIO * max(a for _, a in others):
            out.append(i)
            continue
        if len(others) < EP_MIN_OTHERS:
            continue
        median = sorted(a for _, a in others)[len(others) // 2]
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


_READ = {}                          # (path, mtime, size) -> {footprint name: [coverage of each manual paste opening]}


def read_paste(pcblib_path, footprint):
    """(coverages [share of the pad area], "") of the pads of `footprint` whose paste mask expansion is manual in the built PcbLib,
    read back from the file; (None, why) when it cannot be read."""
    try:
        st = pathlib.Path(pcblib_path).stat()
        key = (str(pcblib_path), st.st_mtime_ns, st.st_size)
        if key not in _READ:
            from altium.lib import read_pcblib
            found = {}
            for fp in read_pcblib(pcblib_path)["footprints"]:
                cov = []
                for p in fp["pads"]:
                    if p.get("paste_mode") == 2 and p.get("xsize") and p.get("ysize"):
                        w, h, e = p["xsize"], p["ysize"], p["paste_expansion"]
                        cov.append(round(max(w + 2 * e, 0) * max(h + 2 * e, 0) / (w * h), 3))
                found[fp["name"]] = cov
            _READ.clear()
            _READ[key] = found
        cov = _READ[key].get(footprint)
    except Exception as exc:        # noqa: BLE001 - fail closed: say it was not read
        return None, f"the PcbLib could not be read ({type(exc).__name__})"
    if cov is None:
        return None, "the footprint is not in the PcbLib"
    return cov, ""


def paste_text(paste, pcblib_path, footprint):
    """What the Library row says about a footprint's exposed-pad paste: the value read from the built PcbLib, else "not read"."""
    asked = f"asked for about {round(paste.get('coverage', PASTE_COVERAGE) * 100)} % (IPC-7525 range, general knowledge)"
    cov, why = (None, "the library is not built") if not pcblib_path else read_paste(pcblib_path, footprint)
    if cov is None:
        return f"Exposed pad paste: not read ({why}); {asked}."
    n = paste.get("pads", 1)
    if len(cov) < n:
        return (f"Exposed pad paste: the built PcbLib holds a reduced opening on {len(cov)} of {n} exposed pad(s), the rest get full "
                f"paste; {asked}.")
    return "Exposed pad paste read from the built PcbLib: " + ", ".join(f"{round(c * 100)} %" for c in cov) + " of the pad."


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


def offset_findings(name, off, model_state=None):
    """Production (CPL / DFM) findings of a footprint's offsets: any beyond OFFSET_MM moves the pick-and-place point. The body is
    also compared with the origin (two small offsets can add up); said once, when neither of the other two already is. A model checked
    against the holes (align_model) says nothing about its body: a connector is naturally off its pads."""
    out = []
    pad, body = (off or {}).get("origin_to_pad_centre_mm"), (off or {}).get("body_to_pad_centre_mm")
    total = [round(pad[0] + body[0], 3) + 0.0, round(pad[1] + body[1], 3) + 0.0] if pad and body else None
    for key, v, what in (("origin_to_pad_centre_mm", pad, "the pad centre is off the footprint origin"),
                         ("body_to_pad_centre_mm", body, "the 3D model's body is off the pad centre"),
                         ("origin_to_body_centre_mm", total, "the 3D model's body is off the footprint origin")):
        if model_state and "body" in key:
            continue
        if key.startswith("origin_to_body") and out:
            continue
        if v and math.hypot(*v) > OFFSET_MM + 1e-6:
            out.append({"class": "production", "stage": "DFM", "code": key.removesuffix("_mm"), "offset_mm": v,
                        "text": f"Production (CPL/DFM): footprint {name}: {what} by {math.hypot(*v):.2f} mm "
                                f"(x {v[0]:+.2f}, y {v[1]:+.2f}); the placement point can be wrong, check it in JLC's placement preview"})
    return out


def orientation_findings(name, lines, body):
    """L01: the 3D body turned 180 degrees. The source's drawn outline (fab layer, kept from the source) and the 3D body are the same
    part, so their centres coincide; when the body's centre is where the outline's centre MIRRORED through the
    footprint origin (the model's turning point) would be (and not where the outline is), the model is rotated half a turn. Nothing is said when either box is missing."""
    outline = _drawn_box(lines, FAB)
    if not body or not outline:
        return []
    (ox, oy), (bx, by) = _centre(outline), _centre(body)
    plain = math.hypot(bx - ox, by - oy)
    mirror = math.hypot(bx + ox, by + oy)               # a model turned half a turn about the footprint origin
    tol = max(OFFSET_MM, 0.1 * max(body[2] - body[0], body[3] - body[1]))
    if plain <= tol or mirror > tol or math.hypot(ox, oy) <= tol:
        return []
    return [{"class": "production", "stage": "DFM", "code": "body_rotated_180",
             "text": f"Production (CPL/DFM): footprint {name}: the 3D model looks turned 180 degrees: its body lies on the opposite side of the "
                     "origin from the part's drawn outline. Turn the model half a turn in the footprint (3D body rotation Z + 180) and check "
                     "it in the 3D view; not yet verified in Altium"}]


def finish(fpentry):
    """Finish one built footprint (partlib.Build.footprints[name]) in place. Returns {"offsets", "findings", "issues", "paste",
    "model3d"} (paste: None, or what was done to the exposed pads and on what basis; model3d: align_model's state)."""
    fp, source = fpentry["fp"], fpentry.get("source", "")
    name = fp.get("name") or "?"
    body, why, state = None, "no 3D model", None
    if fpentry.get("steps"):
        points, why = _read_points(fpentry["steps"][0])
        if points:
            model = fpentry.get("model") or fp.get("model")
            state, aligned = align_model(fp["lines"], points, model)
            if state == "moved":
                fpentry["model"] = model = aligned          # partlib writes this one into parts.json, so into Altium
            body = body_box(points, model)
    issues = []
    if state == "unaligned":
        issues.append(f"footprint {name}: the 3D model's position is wrong or cannot be trusted: its legs do not line up with the "
                      "holes, and the right position could not be worked out. Do not use the 3D view for board edge or clearance")
    if body is None and fpentry.get("steps"):
        issues.append(f"footprint {name}: the body size was not read from its model ({why}); the courtyard is from the pads and "
                      "the drawn outline only")
    elif body is None and not (_drawn_box(fp["lines"], FAB) or _drawn_box(fp["lines"], COURT)):
        issues.append(f"footprint {name}: the body size was not read (no 3D model, no drawn outline); the courtyard covers the pads only")
    fp["lines"] = finish_lines(fp["lines"], body, source)
    off = offsets(fp["lines"], body)
    findings = offset_findings(name, off, state) + orientation_findings(name, fp["lines"], body)
    pads = sum(ln.startswith("PASTE|") for ln in fp["lines"])
    paste = {"pads": pads, "coverage": PASTE_COVERAGE, "basis": PASTE_NOTE} if pads else None
    return {"offsets": off, "findings": findings, "issues": issues + [f["text"] for f in findings], "paste": paste, "model3d": state}
