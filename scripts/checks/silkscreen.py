"""Offline silkscreen readability, ambiguity, body-overlap and open-via checks.

Ported from altium-mcp (MIT), server/silkscreen.py (commit c0f86da), adapted to
read_pcbdoc dictionaries (millimetre coordinates) and pcb-advisor's board check
finding schema. All findings are non-blocking notices (severity "info").

Checks:
- Stroke ink box: Altium's reported bounding box for stroke text runs half a
  stroke beyond its ink on every side; TrueType boxes are kept conservative.
- Readable rotations: 0° / 90° on Top Overlay; 0° / 270° on Bottom Overlay
  (bottom text is mirrored before rotating CCW), checked on designator text only.
- Designator ambiguity: distance from label centre to each component's long-axis
  skeleton and outer extent, with elimination (nearer same-type part's own label
  is closer) and in-line alignment rules.
- Body overlap (>25% of text ink box): flags text hidden under its own part or
  over another part's body, with the SOM/module exemption (a part whose extent
  is >50% covered by a larger module body is not flagged for that module).
- Untented vias under silk: flags silkscreen text overlapping via mask openings
  on sides known to have untented vias (via tenting flag False or SolderMaskExpansion
  rule confirming untented).
"""
import math
import re
from typing import Any

# Ported from altium-mcp (MIT), server/silkscreen.py (commit c0f86da).

MM_PER_MIL = 0.0254

READABLE_ROTATIONS: dict[str, tuple[int, ...]] = {"T": (0, 90), "B": (0, 270)}
SIDE_LABELS: dict[str, str] = {"T": "Top", "B": "Bottom"}

# Ambiguity and overlap thresholds (from altium-mcp server/silkscreen.py, converted from mils to mm)
AMBIGUITY_MARGIN_MM = 5.0 * MM_PER_MIL    # 0.127 mm (5 mil)
AMBIGUITY_RATIO = 0.25
FAR_GAP_MM = 15.0 * MM_PER_MIL            # 0.381 mm (15 mil)
SIMILAR_LABEL = 1.4
MISLEADING_TOL_MM = 1.0 * MM_PER_MIL      # 0.0254 mm (1 mil)
BODY_OVERLAP_FRAC = 0.25                  # >25% of ink box over a component body
SOM_COVER_FRAC = 0.5                      # >50% of part extent under a module body -> SOM exemption

_RULE_NUM_RE = re.compile(r"\s*(-?[\d.]+)\s*(mil|mm|um)?\s*")


def _rect_rect_dist(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    dx = max(b[0] - a[2], a[0] - b[2], 0.0)
    dy = max(b[1] - a[3], a[1] - b[3], 0.0)
    return math.hypot(dx, dy)


def _point_rect_dist(px: float, py: float, r: tuple[float, float, float, float]) -> float:
    dx = max(r[0] - px, 0.0, px - r[2])
    dy = max(r[1] - py, 0.0, py - r[3])
    return math.hypot(dx, dy)


def rect_overlap_area(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0.0 and h > 0.0 else 0.0


def _union(a: tuple[float, float, float, float] | None, b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    if a is None:
        return b
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def _valid_box(value: Any) -> tuple[float, float, float, float] | None:
    try:
        x1, y1, x2, y2 = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
        return None
    return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))


def ink_box(altium_box: tuple[float, float, float, float], stroke_mm: float | None,
            truetype: bool = False) -> tuple[float, float, float, float]:
    """The ink box of silkscreen text from Altium's bounding box: stroke text's
    box runs half a stroke beyond its strokes on every side. TrueType boxes are
    kept as-is (conservative)."""
    k = 0.0 if truetype else max(0.0, float(stroke_mm or 0.0)) / 2.0
    x1, y1, x2, y2 = altium_box
    if x2 - x1 <= 2.0 * k or y2 - y1 <= 2.0 * k:
        return (x1, y1, x2, y2)
    return (x1 + k, y1 + k, x2 - k, y2 - k)


def designator_prefix(designator: str) -> str:
    """'R' for R12, 'FB' for FB3: the part type a reader matches labels by."""
    m = re.match(r"[A-Za-z]+", str(designator or ""))
    return m.group(0).upper() if m else ""


def ambiguity_band(d_own: float) -> float:
    """How much closer another part may come before a label reads as a toss-up."""
    return max(AMBIGUITY_MARGIN_MM, AMBIGUITY_RATIO * d_own)


def _covers(body: tuple[float, float, float, float], extent: tuple[float, float, float, float],
            fraction: float = SOM_COVER_FRAC) -> bool:
    """Does body cover most of a part's extent (e.g. a part sitting under a SOM/module)?"""
    area = (extent[2] - extent[0]) * (extent[3] - extent[1])
    return area > 0.0 and rect_overlap_area(extent, body) > fraction * area


def _in_line(x: float, y: float, extent: tuple[float, float, float, float]) -> bool:
    """Is the point level with the part, across or along it?"""
    return extent[0] <= x <= extent[2] or extent[1] <= y <= extent[3]


def _text_side(t: dict[str, Any]) -> str | None:
    layer = t.get("layer")
    if layer == 33:
        return "T"
    if layer == 34:
        return "B"
    if isinstance(layer, str):
        s = layer.strip().upper()
        if s in ("T", "TOP", "TOPOVERLAY", "TOP OVERLAY"):
            return "T"
        if s in ("B", "BOTTOM", "BOTTOMOVERLAY", "BOTTOM OVERLAY"):
            return "B"
    return None


def _comp_side(c: dict[str, Any]) -> str:
    layer = c.get("layer")
    if layer == 32:
        return "B"
    if isinstance(layer, str) and layer.strip().upper() in ("B", "BOTTOM", "BOTTOMLAYER", "BOTTOM LAYER", "32"):
        return "B"
    return "T"


def text_ink_box(t: dict[str, Any]) -> tuple[tuple[float, float, float, float] | None, str]:
    """Compute the silkscreen ink box (x1, y1, x2, y2) in mm for a text record.

    Returns (ink_rect, source) where source is 'text_box', 'cached', 'estimated',
    or 'not determined' when the box cannot be computed."""
    stroke = float(t.get("stroke_mm") or 0.0)
    truetype = bool(t.get("truetype"))
    explicit = _valid_box(t.get("text_box_mm"))
    if explicit is not None:
        return ink_box(explicit, stroke, truetype), "text_box"

    try:
        x = float(t["x_mm"])
        y = float(t["y_mm"])
        rot = float(t.get("rotation", 0.0))
    except (KeyError, TypeError, ValueError):
        return None, "not determined"
    if not all(math.isfinite(v) for v in (x, y, rot)):
        return None, "not determined"

    bw = t.get("box_w_mm")
    bh = t.get("box_h_mm")
    if bw is not None and bh is not None and float(bw) > 0.0 and float(bh) > 0.0:
        w, h, src = float(bw), float(bh), "cached"
    else:
        try:
            height = float(t.get("height_mm") or 0.0)
        except (TypeError, ValueError):
            height = 0.0
        if height <= 0.0 or not math.isfinite(height):
            return None, "not determined"
        text = str(t.get("text") or "")
        n = max(len(text), 1)
        if truetype:
            w, h = n * height * 0.65, height
        else:
            # Altium stroke box extends one full stroke beyond the centerline on each side
            # (half a stroke beyond the outer ink edge); ink_box then trims half a stroke.
            w, h = n * height * 0.65 + 2.0 * stroke, height + 2.0 * stroke
        src = "estimated"

    side = _text_side(t)
    mirrored = bool(t["mirrored"]) if "mirrored" in t and t["mirrored"] is not None else (side == "B")
    rad = math.radians(rot)
    c, s = math.cos(rad), math.sin(rad)
    xs, ys = [], []
    for lu, lv in ((0.0, 0.0), (w, 0.0), (w, h), (0.0, h)):
        u = -lu if mirrored else lu
        xs.append(x + u * c - lv * s)
        ys.append(y + u * s + lv * c)
    raw_box = (min(xs), min(ys), max(xs), max(ys))
    return ink_box(raw_box, stroke, truetype), src


def _pad_aabb(p: dict[str, Any]) -> tuple[float, float, float, float] | None:
    try:
        x, y = float(p["x_mm"]), float(p["y_mm"])
    except (KeyError, TypeError, ValueError):
        return None
    sx = abs(float(p.get("sx_mm") or 0.0))
    sy = abs(float(p.get("sy_mm") or 0.0))
    rot = math.radians(float(p.get("rot") or 0.0))
    c, s = abs(math.cos(rot)), abs(math.sin(rot))
    hx = (sx * c + sy * s) / 2.0
    hy = (sx * s + sy * c) / 2.0
    return (x - hx, y - hy, x + hx, y + hy)


def _skeleton(extent: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """The part's long axis (a point for square parts)."""
    k = min(extent[2] - extent[0], extent[3] - extent[1]) / 2.0
    return (extent[0] + k, extent[1] + k, extent[2] - k, extent[3] - k)


def _solder_mask_rule_info(doc: dict[str, Any]) -> tuple[float, dict[str, bool | None]]:
    """Return (expansion_mm, {'T': bool|None, 'B': bool|None}) from SolderMaskExpansion rules.

    Rule tenting flags are only trusted to confirm untented (FALSE); a rule saying
    TRUE still does not override a per-via setting unless the via itself says so."""
    exps = []
    tent: dict[str, bool | None] = {"T": None, "B": None}
    for r in doc.get("rules") or []:
        if r.get("RULEKIND") != "SolderMaskExpansion" or str(r.get("ENABLED", "TRUE")).upper() != "TRUE":
            continue
        m = _RULE_NUM_RE.fullmatch(str(r.get("EXPANSION", "")))
        if m:
            exps.append(float(m.group(1)) * {"mil": MM_PER_MIL, "um": 0.001}.get(m.group(2), 1.0))
        for side, key in (("T", "ISTENTINGTOP"), ("B", "ISTENTINGBOTTOM")):
            v = r.get(key)
            if v is not None:
                uv = str(v).strip().upper()
                if uv == "FALSE":
                    tent[side] = False
                elif uv == "TRUE" and tent[side] is None:
                    tent[side] = True
    return (max(exps) if exps else 0.0), tent


def _is_readable_rotation(rot: float, side: str) -> bool:
    allowed = READABLE_ROTATIONS.get(side, ())
    r = rot % 360.0
    return any(min(abs(r - ok), 360.0 - abs(r - ok)) <= 1.0 for ok in allowed)


class _CompInfo:
    __slots__ = ("ref", "side", "prefix", "extent", "skeleton", "bodies", "text_box", "text_height")

    def __init__(self, ref: str, side: str, extent: tuple[float, float, float, float] | None,
                 bodies: list[tuple[float, float, float, float]]):
        self.ref = ref
        self.side = side
        self.prefix = designator_prefix(ref)
        self.extent = extent
        self.skeleton = _skeleton(extent) if extent is not None else None
        self.bodies = bodies
        self.text_box: tuple[float, float, float, float] | None = None
        self.text_height: float = 0.0


def _build_comp_info(doc: dict[str, Any]) -> dict[str, _CompInfo]:
    pads_by_ref: dict[str, list[dict[str, Any]]] = {}
    for p in doc.get("pads") or []:
        if p.get("ref"):
            pads_by_ref.setdefault(p["ref"], []).append(p)

    out: dict[str, _CompInfo] = {}
    for c in doc.get("components") or []:
        ref = c.get("ref")
        if not ref:
            continue
        side = _comp_side(c)
        extent: tuple[float, float, float, float] | None = None
        side_layers = (1, 74, None) if side == "T" else (32, 74, None)
        for p in pads_by_ref.get(ref, []):
            if p.get("layer") not in side_layers:
                continue
            pb = _pad_aabb(p)
            if pb is not None:
                extent = _union(extent, pb)
        ob = _valid_box(c.get("outline_bbox_mm"))
        if ob is not None:
            extent = _union(extent, ob)

        bodies: list[tuple[float, float, float, float]] = []
        raw_bodies = c.get("bodies_mm")
        if isinstance(raw_bodies, list):
            for rb in raw_bodies:
                vb = _valid_box(rb)
                if vb is not None:
                    bodies.append(vb)
        if not bodies:
            bb = _valid_box(c.get("body_bbox_mm"))
            if bb is not None:
                bodies.append(bb)
        if extent is None and bodies:
            for b in bodies:
                extent = _union(extent, b)
        if not bodies and extent is not None:
            bodies = [extent]
        out[ref] = _CompInfo(ref, side, extent, bodies)
    return out


def check_silkscreen(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """Run offline silkscreen readability, ambiguity, body-overlap and open-via checks.

    Returns a list of non-blocking notices (severity 'info') conforming to the
    board check finding schema. Fails closed when text records, ink boxes, or
    via tenting states cannot be read/determined.
    """
    if not isinstance(doc, dict) or "texts" not in doc:
        return [{
            "id": "silk_not_read",
            "severity": "info",
            "refs": [],
            "message": "Silkscreen readability checks: not read (no text records available).",
            "evidence": "doc['texts'] is missing",
        }]
    texts = doc["texts"]
    if not isinstance(texts, list) or any(not isinstance(t, dict) for t in texts):
        return [{
            "id": "silk_not_read",
            "severity": "info",
            "refs": [],
            "message": "Silkscreen readability checks: not read (no text records available).",
            "evidence": "doc['texts'] is None" if texts is None else "doc['texts'] is unreadable",
        }]

    comps = _build_comp_info(doc)
    by_side: dict[str, list[_CompInfo]] = {"T": [], "B": []}
    for ci in comps.values():
        by_side[ci.side].append(ci)

    mask_exp_mm, rule_tent = _solder_mask_rule_info(doc)
    vias = [v for v in (doc.get("vias") or []) if v.get("x_mm") is not None and v.get("y_mm") is not None]

    # First pass: compute ink boxes for all visible overlay texts and attach
    # each component's designator ink box for the ambiguity elimination step.
    parsed: list[tuple[dict[str, Any], str, tuple[float, float, float, float] | None, str, _CompInfo | None]] = []
    for t in texts:
        side = _text_side(t)
        if side is None:
            continue
        rect, src = text_ink_box(t)
        owner: _CompInfo | None = None
        if t.get("ref") and t["ref"] in comps and comps[t["ref"]].side == side:
            owner = comps[t["ref"]]
        elif t.get("kind") == "designator" and t.get("text") in comps and comps[t["text"]].side == side:
            owner = comps[t["text"]]
        if owner is not None and t.get("kind") == "designator" and rect is not None:
            owner.text_box = rect
            owner.text_height = float(t.get("height_mm") or 0.0)
        parsed.append((t, side, rect, src, owner))

    findings: list[dict[str, Any]] = []

    for t, side, rect, src, owner in parsed:
        label_text = str(t.get("text") or "").strip()
        kind = t.get("kind") or "text"
        ref = owner.ref if owner is not None else (t.get("ref") or (label_text if kind == "designator" else None))
        refs = [ref] if ref else []
        who = f"designator {ref}" if kind == "designator" and ref else f"{kind} '{label_text or '?'}'"
        side_name = SIDE_LABELS[side]

        # 1. Readable rotation (designator text only; Top: 0/90, Bottom: 0/270)
        if kind == "designator":
            raw_rot = t.get("rotation")
            if raw_rot is None:
                findings.append({
                    "id": "silk_rotation_not_determined",
                    "severity": "info",
                    "refs": refs,
                    "message": f"Silkscreen {who} on {side_name} Overlay: rotation not determined.",
                    "evidence": f"{side_name} Overlay text missing rotation field",
                })
            else:
                try:
                    rot = float(raw_rot) % 360.0
                except (TypeError, ValueError):
                    rot = float("nan")
                if not math.isfinite(rot):
                    findings.append({
                        "id": "silk_rotation_not_determined",
                        "severity": "info",
                        "refs": refs,
                        "message": f"Silkscreen {who} on {side_name} Overlay: rotation not determined.",
                        "evidence": f"{side_name} Overlay text has non-numeric rotation {raw_rot!r}",
                    })
                elif not _is_readable_rotation(rot, side):
                    readable = " or ".join(f"{r}°" for r in READABLE_ROTATIONS[side])
                    findings.append({
                        "id": "silk_unreadable_rotation",
                        "severity": "info",
                        "refs": refs,
                        "message": (f"Silkscreen {who} on {side_name} Overlay is rotated {rot:g}°, which reads upside down "
                                    f"or off-axis (use {readable} on {side_name})."),
                        "evidence": f"{side_name} Overlay rotation {rot:g} deg (readable: {readable})",
                    })

        if rect is None:
            findings.append({
                "id": "silk_box_not_determined",
                "severity": "info",
                "refs": refs,
                "message": f"Silkscreen {who} on {side_name} Overlay: ink box not determined (missing coordinates or height); overlap and ambiguity checks skipped.",
                "evidence": f"{side_name} Overlay text box source: {src}",
            })
            continue

        area = (rect[2] - rect[0]) * (rect[3] - rect[1])
        cx, cy = (rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0

        # 2. Skeleton ambiguity (designators matched to a component with known extent)
        if kind == "designator" and owner is not None and owner.extent is not None and owner.skeleton is not None:
            gap = _rect_rect_dist(rect, owner.extent)
            e_own = _point_rect_dist(cx, cy, owner.extent)
            d_own = _point_rect_dist(cx, cy, owner.skeleton)
            other: _CompInfo | None = None
            same: _CompInfo | None = None
            d_other = float("inf")
            d_same = float("inf")
            for o in by_side[side]:
                if o is owner or o.skeleton is None or o.extent is None:
                    continue
                d = _point_rect_dist(cx, cy, o.skeleton)
                if d < d_other:
                    other, d_other = o, d
                if o.prefix == owner.prefix and d < d_same:
                    same, d_same = o, d

            band = ambiguity_band(d_own)
            eliminated: set[str] = set()
            # Elimination rule: if the nearer same-type part already has its own
            # visible label even closer to it, readers pair by elimination.
            if same is not None and d_same < d_own + band and same.text_box is not None:
                scx = (same.text_box[0] + same.text_box[2]) / 2.0
                scy = (same.text_box[1] + same.text_box[3]) / 2.0
                if _point_rect_dist(scx, scy, same.skeleton) < d_same:
                    eliminated.add(same.ref)
                    same = None

            # In-line alignment rule: a label level with its own part reads as
            # belonging to it when the competitor is not level with it.
            if same is not None and same.extent is not None and _in_line(cx, cy, owner.extent) and not _in_line(cx, cy, same.extent):
                eliminated.add(same.ref)
                same = None

            # Verify actual outer-extent proximity so large parts (deep skeletons)
            # do not falsely match a smaller, more distant neighbour.
            if same is not None and same.extent is not None:
                e_same = _point_rect_dist(cx, cy, same.extent)
                gap_same = _rect_rect_dist(rect, same.extent)
                if e_same > e_own + ambiguity_band(e_own) or gap_same > gap + ambiguity_band(gap):
                    same = None

            if other is not None and other.ref in eliminated:
                other = None

            inside = area > 0.0 and rect_overlap_area(rect, owner.extent) > 0.99 * area
            other_h = other.text_height if (other is not None and other.text_height > 0.0) else owner.text_height
            if same is not None and d_same < d_own - band:
                findings.append({
                    "id": "silk_ambiguous_designator",
                    "severity": "info",
                    "refs": [owner.ref, same.ref],
                    "message": f"Designator {owner.ref} reads as {same.ref}'s label: {same.ref} is closer ({d_same:.2f} mm vs {d_own:.2f} mm to {owner.ref}).",
                    "evidence": f"skeleton distance to {same.ref} {d_same:.3f} mm < own {d_own:.3f} mm - band {band:.3f} mm ({src} ink box)",
                })
            elif same is not None and d_same < d_own + band:
                findings.append({
                    "id": "silk_ambiguous_designator",
                    "severity": "info",
                    "refs": [owner.ref, same.ref],
                    "message": f"Designator {owner.ref} is ambiguous: {same.ref} is about as close ({d_same:.2f} mm vs {d_own:.2f} mm to {owner.ref}).",
                    "evidence": f"skeleton distance to {same.ref} {d_same:.3f} mm within own {d_own:.3f} mm + band {band:.3f} mm ({src} ink box)",
                })
            elif other is not None and other.extent is not None:
                e_other = _point_rect_dist(cx, cy, other.extent)
                gap_other = _rect_rect_dist(rect, other.extent)
                if (not inside and gap > FAR_GAP_MM
                        and d_other < d_own - MISLEADING_TOL_MM
                        and e_other < e_own - MISLEADING_TOL_MM
                        and gap_other <= gap + AMBIGUITY_MARGIN_MM
                        and (other_h <= 0.0 or owner.text_height <= SIMILAR_LABEL * other_h)
                        and not (_in_line(cx, cy, owner.extent) and not _in_line(cx, cy, other.extent))):
                    findings.append({
                        "id": "silk_ambiguous_designator",
                        "severity": "info",
                        "refs": [owner.ref, other.ref],
                        "message": f"Designator {owner.ref} sits {gap:.2f} mm away from its part and is closer to {other.ref} ({e_other:.2f} mm vs {e_own:.2f} mm).",
                        "evidence": (f"gap {gap:.3f} mm vs {other.ref} {gap_other:.3f} mm; boundary distance {e_other:.3f} mm < own {e_own:.3f} mm; "
                                     f"skeleton {d_other:.3f} mm < own {d_own:.3f} mm ({src} ink box)"),
                    })

        # 3. >25% overlap with a component body (with SOM/module exemption)
        if area > 0.0:
            for c in by_side[side]:
                for body in c.bodies:
                    if owner is not None and c.ref != owner.ref and owner.extent is not None and _covers(body, owner.extent, SOM_COVER_FRAC):
                        continue  # SOM/module exemption: part itself sits under this larger body
                    frac = rect_overlap_area(rect, body) / area
                    if frac > BODY_OVERLAP_FRAC:
                        pct = round(frac * 100.0)
                        if owner is not None and c.ref == owner.ref:
                            msg = f"Silkscreen {who} overlaps {pct}% of its ink box under its own part (hidden after assembly)."
                            hit_refs = [owner.ref]
                        else:
                            msg = f"Silkscreen {who} overlaps {pct}% of its ink box over part {c.ref}."
                            hit_refs = [r for r in dict.fromkeys(refs + [c.ref]) if r]
                        findings.append({
                            "id": "silk_over_body",
                            "severity": "info",
                            "refs": hit_refs,
                            "message": msg,
                            "evidence": f"ink box {[round(v, 3) for v in rect]} ({src}) overlaps {c.ref} body {[round(v, 3) for v in body]} by {pct}%",
                        })
                        break
                else:
                    continue
                break

        # 4. Untented vias under silk (only when via or board rule confirms untented)
        open_vias = 0
        for v in vias:
            if side == "T" and v.get("from_layer") not in (1, None):
                continue
            if side == "B" and v.get("to_layer") not in (32, None):
                continue
            tented = v.get("tented_top" if side == "T" else "tented_bottom")
            if tented is None:
                tented = v.get("tented")
            if tented is True:
                continue
            if tented is not False and rule_tent[side] is not False:
                continue
            radius = float(v.get("dia_mm") or 0.0) / 2.0 + mask_exp_mm
            if _point_rect_dist(float(v["x_mm"]), float(v["y_mm"]), rect) <= radius:
                open_vias += 1

        if open_vias:
            desc = f"{open_vias} open (untented) via{'s' if open_vias != 1 else ''}"
            ev = f"ink box {[round(v, 3) for v in rect]} ({src}) intersects {open_vias} untented via mask opening(s)"
            findings.append({
                "id": "silk_over_open_via",
                "severity": "info",
                "refs": refs,
                "message": f"Silkscreen {who} on {side_name} Overlay sits over {desc} (ink may be clipped by solder mask openings).",
                "evidence": ev,
            })

    return findings
