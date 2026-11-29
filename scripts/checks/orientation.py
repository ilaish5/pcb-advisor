"""Offline 2-pad passive orientation advisor (0/90/180/270 ratsnest untangling).

Ported from altium-mcp (MIT), server/main.py (`_mst_length`, `_rotate_offset`,
`check_orientation`, lines 3320-3565, commit c0f86da), adapted to read_pcbdoc
dictionaries (millimetre coordinates) and pcb-advisor's non-blocking notice
schema.

For each 2-pad passive component, every orthogonal rotation (0/90/180/270 deg)
is scored in place around the component origin by summing one term per pad:
- Routable nets (<= 40 other pads): Prim's MST airline length of the net with
  the pad at its candidate position.
- Plane nets (> 40 other pads, e.g. GND): distance to the nearest same-net pad.

Delivered strictly as non-blocking placement notices (severity "info"):
pcb-advisor's placement bridge does not support in-place single-component
rotation, so no one-click apply action is offered.
"""
import math
import re
from typing import Any

# Ported from altium-mcp (MIT), server/main.py:3320-3565 (commit c0f86da).

MM_PER_MIL = 0.0254
PLANE_NET_PAD_COUNT = 40                 # nets above this pad count are scored by nearest-pad return
MIN_IMPROVEMENT_MM = 25.0 * MM_PER_MIL   # 0.635 mm (25 mil), matching altium-mcp default

_CONNECTOR_PATTERNS = re.compile(r"HDR|CONN|TERM|PHOENIX|MOLEX|USB|SMA|BARREL|JACK|HEADER|JST|WURTH", re.I)
_PASSIVE_REF = re.compile(r"^(?:R|C|L|D|FB|TP|LED|F|RN|RV)\d", re.I)


def _is_connector(comp: dict[str, Any]) -> bool:
    ref = str(comp.get("ref") or "")
    pattern = str(comp.get("pattern") or "")
    lib_ref = str(comp.get("lib_ref") or "")
    if re.match(r"^D\d", ref, re.I):
        return False
    if re.match(r"^(?:J|P|CON|TERM)\d*", ref, re.I):
        return True
    return bool(_CONNECTOR_PATTERNS.search(pattern) or _CONNECTOR_PATTERNS.search(lib_ref))


def _is_passive_two_pad(comp: dict[str, Any]) -> bool:
    ref = str(comp.get("ref") or "")
    if not ref or _is_connector(comp):
        return False
    return bool(_PASSIVE_REF.match(ref)) or ref[:1].upper() in "RCLDFT"


def mst_length(points: list[tuple[float, float]]) -> float:
    """Minimum-spanning-tree length over (x, y) points (Prim's algorithm)."""
    n = len(points)
    if n < 2:
        return 0.0
    in_tree = [False] * n
    best = [float("inf")] * n
    best[0] = 0.0
    total = 0.0
    for _ in range(n):
        u = min((i for i in range(n) if not in_tree[i]), key=lambda i: best[i])
        in_tree[u] = True
        total += best[u]
        ux, uy = points[u]
        for v in range(n):
            if not in_tree[v]:
                d = math.dist((ux, uy), points[v])
                if d < best[v]:
                    best[v] = d
    return total


def rotate_offset(dx: float, dy: float, degrees: float) -> tuple[float, float]:
    """Rotate an offset (dx, dy) counter-clockwise by degrees."""
    rad = math.radians(degrees)
    c, s = math.cos(rad), math.sin(rad)
    return (dx * c - dy * s, dx * s + dy * c)


def _finite_float(val: Any) -> float | None:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def advise_passive_orientations(
    doc: dict[str, Any],
    designators: list[str] | None = None,
    min_improvement_mm: float = MIN_IMPROVEMENT_MM,
) -> dict[str, Any]:
    """Score 0/90/180/270 deg in-place rotations for 2-pad passives in a read_pcbdoc dict.

    Returns a structured dict:
      checked_count, min_improvement_mm, suggestion_count, can_auto_apply (False),
      not_read (list of reasons), not_determined (list of {ref, reason}), suggestions.
    """
    not_read: list[str] = []
    comps_raw = doc.get("components") if isinstance(doc, dict) else None
    pads_raw = doc.get("pads") if isinstance(doc, dict) else None
    if (not isinstance(doc, dict) or "components" not in doc
            or not isinstance(comps_raw, list) or any(not isinstance(c, dict) for c in comps_raw)):
        not_read.append("components not read")
    if (not isinstance(doc, dict) or "pads" not in doc
            or not isinstance(pads_raw, list) or any(not isinstance(p, dict) for p in pads_raw)):
        not_read.append("pads not read")
    if not_read:
        return {
            "checked_count": 0,
            "min_improvement_mm": min_improvement_mm,
            "suggestion_count": 0,
            "can_auto_apply": False,
            "not_read": not_read,
            "not_determined": [],
            "suggestions": [],
        }

    comps = comps_raw
    pads = pads_raw
    target_set = set(designators) if designators is not None else None

    pads_by_ref: dict[str, list[dict[str, Any]]] = {}
    net_pads: dict[str, list[tuple[str, float, float]]] = {}
    for p in pads:
        ref = p.get("ref")
        px = _finite_float(p.get("x_mm"))
        py = _finite_float(p.get("y_mm"))
        if ref:
            pads_by_ref.setdefault(ref, []).append(p)
        net = p.get("net")
        if net and px is not None and py is not None:
            net_pads.setdefault(net, []).append((ref or "", px, py))

    suggestions: list[dict[str, Any]] = []
    not_determined: list[dict[str, str]] = []
    checked = 0

    for comp in comps:
        ref = comp.get("ref")
        if not ref:
            continue
        if target_set is not None:
            if ref not in target_set:
                continue
        elif not _is_passive_two_pad(comp):
            continue

        comp_pads = pads_by_ref.get(ref, [])
        if len(comp_pads) != 2:
            continue

        # Only consider components where at least one pad belongs to a net with another pad
        has_external_net = any(
            p.get("net") and any(d != ref for d, _, _ in net_pads.get(p["net"], []))
            for p in comp_pads
        )
        if not has_external_net:
            continue

        cx = _finite_float(comp.get("x_mm"))
        cy = _finite_float(comp.get("y_mm"))
        cur_rot_raw = _finite_float(comp.get("rotation"))
        if cx is None or cy is None or cur_rot_raw is None:
            not_determined.append({"ref": ref, "reason": "component position or rotation not determined"})
            continue

        pad_offsets: list[tuple[dict[str, Any], float, float]] = []
        bad_pad = False
        for p in comp_pads:
            px = _finite_float(p.get("x_mm"))
            py = _finite_float(p.get("y_mm"))
            if px is None or py is None:
                bad_pad = True
                break
            pad_offsets.append((p, px - cx, py - cy))
        if bad_pad:
            not_determined.append({"ref": ref, "reason": "pad coordinates not determined"})
            continue

        current = cur_rot_raw % 360.0

        def score(candidate_rot: float):
            """Hybrid per-pad score at candidate_rot (CCW); None if no pad scores."""
            delta = (candidate_rot - current) % 360.0
            total = 0.0
            detail: list[dict[str, Any]] = []
            for p, dx, dy in pad_offsets:
                net = p.get("net") or ""
                cands = [(x, y) for (d, x, y) in net_pads.get(net, []) if d != ref] if net else []
                if not cands:
                    continue
                ox, oy = rotate_offset(dx, dy, delta)
                px, py = cx + ox, cy + oy
                if len(cands) > PLANE_NET_PAD_COUNT:
                    value = min(math.dist((px, py), c) for c in cands)
                    metric = "nearest_return_mm"
                else:
                    value = mst_length(cands + [(px, py)])
                    metric = "net_airline_mm"
                total += value
                detail.append({"pin": str(p.get("name") or ""), "net": net, metric: round(value, 3)})
            return (total, detail) if detail else None

        cur = score(current)
        if cur is None:
            continue
        checked += 1

        best_rot = current
        best = cur
        for r in (0.0, 90.0, 180.0, 270.0):
            s = score(r)
            if s is not None and s[0] < best[0] - 1e-9:
                best_rot, best = r, s

        improvement = cur[0] - best[0]
        if abs((best_rot - current + 180.0) % 360.0 - 180.0) > 1e-6 and improvement >= min_improvement_mm:
            bbox_changes = abs(((best_rot - current) % 180.0)) > 1e-6 and abs(((best_rot - current) % 180.0) - 180.0) > 1e-6
            suggestions.append({
                "designator": ref,
                "current_rotation": round(current, 2),
                "suggested_rotation": round(best_rot, 2),
                "improvement_mm": round(improvement, 3),
                "improvement_mils": round(improvement / MM_PER_MIL, 1),
                "bbox_changes": bbox_changes,
                "current_pads": cur[1],
                "suggested_pads": best[1],
            })

    suggestions.sort(key=lambda s: -s["improvement_mm"])
    return {
        "checked_count": checked,
        "min_improvement_mm": min_improvement_mm,
        "suggestion_count": len(suggestions),
        "can_auto_apply": False,
        "not_read": [],
        "not_determined": not_determined,
        "suggestions": suggestions,
    }


def _pad_summary(pads: list[dict[str, Any]]) -> str:
    parts = []
    for p in pads:
        metric = "nearest_return_mm" if "nearest_return_mm" in p else "net_airline_mm"
        kind = "nearest" if metric == "nearest_return_mm" else "MST"
        parts.append(f"pin {p['pin']} ({p['net']}): {p[metric]:.2f} mm {kind}")
    return ", ".join(parts)


def check_passive_orientation(
    doc: dict[str, Any],
    designators: list[str] | None = None,
    min_improvement_mm: float = MIN_IMPROVEMENT_MM,
) -> list[dict[str, Any]]:
    """Return non-blocking placement notices (severity 'info') for 2-pad passives
    whose 0/90/180/270 deg rotation untangles ratsnest crossings.

    Fails closed with explicit 'not read' / 'not determined' notices when inputs
    cannot be read or evaluated.
    """
    res = advise_passive_orientations(doc, designators=designators, min_improvement_mm=min_improvement_mm)
    findings: list[dict[str, Any]] = []

    if res["not_read"]:
        findings.append({
            "id": "passive_orientation_not_read",
            "severity": "info",
            "refs": [],
            "message": f"Passive orientation check: not read ({', '.join(res['not_read'])}).",
            "evidence": ", ".join(res["not_read"]),
        })
        return findings

    for nd in res["not_determined"]:
        findings.append({
            "id": "passive_orientation_not_determined",
            "severity": "info",
            "refs": [nd["ref"]],
            "message": f"Passive orientation for {nd['ref']}: not determined ({nd['reason']}).",
            "evidence": nd["reason"],
        })

    for s in res["suggestions"]:
        ref = s["designator"]
        cur = s["current_rotation"]
        sug = s["suggested_rotation"]
        imp_mm = s["improvement_mm"]
        imp_mil = s["improvement_mils"]
        outline_note = (
            "90° turn changes footprint outline — re-check placement clearances if applied"
            if s["bbox_changes"]
            else "180° flip keeps the same footprint outline"
        )
        findings.append({
            "id": "passive_orientation_hint",
            "severity": "info",
            "refs": [ref],
            "message": (
                f"Placement notice for {ref}: rotating from {cur:g}° to {sug:g}° shortens ratsnest "
                f"airlines by {imp_mm:.2f} mm ({imp_mil:.0f} mil; {outline_note}). "
                f"Advisory only — apply manually in Altium if layout allows."
            ),
            "evidence": (
                f"current ({cur:g} deg): {_pad_summary(s['current_pads'])}; "
                f"suggested ({sug:g} deg): {_pad_summary(s['suggested_pads'])}"
            ),
        })

    return findings
