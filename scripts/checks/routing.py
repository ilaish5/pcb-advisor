"""Offline routing angle and acute-corner (acid-trap) audit over routed copper tracks.

Checks routed copper tracks on a PcbDoc (offline, no Altium needed) for:
  1. Acute corners (<90 deg interior angle, i.e. turn > 90 deg, acid-trap risk)
     where exactly two track segments of the same net meet on the same copper
     layer outside a pad or via.
  2. Off-45 deg track segments (neither orthogonal 0/90 deg nor 45 deg diagonal
     within tolerance).

Findings are strictly informational notices (never a blocking gate). When the
board file or its tracks cannot be read, the audit fails closed with an
explicit "not read" / "not determined" notice rather than passing silently.

Ported in part from altium-mcp (MIT): server/routing.py (lines 49-113,
commit c0f86da).
"""
from collections import defaultdict
import math
import pathlib
from typing import Any

from altium import pcbdoc

COPPER_LAYERS = frozenset(range(1, 33))     # Altium V6 copper layer IDs: 1 Top, 2..31 Mid, 32 Bottom
MULTILAYER = 74
DEFAULT_TOL_DEG = 0.1
_COORD_QUANT_MM = 0.0002                    # 2x pcbdoc's 0.0001 mm rounding resolution
_ZERO_LEN_MM = 1e-6


def layer_name(layer: Any) -> str:
    """Human-readable copper layer name from an Altium layer code or string."""
    if isinstance(layer, str):
        return layer
    if layer == 1:
        return "Top Layer"
    if layer == 32:
        return "Bottom Layer"
    if isinstance(layer, int) and 2 <= layer <= 31:
        return f"Mid-Layer {layer - 1}"
    return f"Layer {layer}"


def _is_copper_layer(layer: Any) -> bool:
    if isinstance(layer, int):
        return layer in COPPER_LAYERS
    if isinstance(layer, str):
        low = layer.strip().lower()
        if any(bad in low for bad in ("overlay", "silk", "paste", "mask", "keepout", "keep-out", "mech", "drill")):
            return False
        return any(good in low for good in ("top", "bottom", "mid", "signal", "layer", "plane", "copper"))
    return False


def angle_class(dx: float, dy: float, tol_deg: float = DEFAULT_TOL_DEG) -> tuple[str, float]:
    """Classify a track vector as ('orthogonal' | '45' | 'off-angle' | 'zero-length', degrees_off_45).

    Ported from altium-mcp (MIT): server/routing.py (lines 49-58, commit c0f86da).
    """
    if math.hypot(dx, dy) < _ZERO_LEN_MM:
        return "zero-length", 0.0
    a = math.degrees(math.atan2(dy, dx)) % 180.0
    rem = a % 45.0
    off = min(rem, 45.0 - rem)
    if off > tol_deg:
        return "off-angle", off
    return ("orthogonal" if round(a / 45.0) % 2 == 0 else "45"), off


def _pad_half_extents(pad: dict[str, Any]) -> tuple[float, float]:
    sx = float(pad.get("sx_mm") or 0.0)
    sy = float(pad.get("sy_mm") or 0.0)
    a = math.radians(float(pad.get("rot") or 0.0))
    hx = (abs(sx * math.cos(a)) + abs(sy * math.sin(a))) / 2.0
    hy = (abs(sx * math.sin(a)) + abs(sy * math.cos(a))) / 2.0
    return hx, hy


def _build_cover_check(vias: list[dict[str, Any]], pads: list[dict[str, Any]]):
    via_boxes = []
    for v in vias:
        if "x_mm" in v and "y_mm" in v:
            r = float(v.get("dia_mm") or 0.0) / 2.0 + 1e-4
            via_boxes.append((float(v["x_mm"]), float(v["y_mm"]), r))

    pad_boxes = []
    for p in pads:
        if "x_mm" in p and "y_mm" in p:
            hx, hy = _pad_half_extents(p)
            pad_boxes.append((p.get("layer"), float(p["x_mm"]), float(p["y_mm"]), hx + 1e-4, hy + 1e-4))

    def covered(layer: Any, x: float, y: float) -> bool:
        for vx, vy, r in via_boxes:
            if abs(x - vx) <= r and abs(y - vy) <= r:
                return True
        for pl, px, py, hx, hy in pad_boxes:
            if pl is not None and pl != MULTILAYER and pl != layer:
                continue
            if abs(x - px) <= hx and abs(y - py) <= hy:
                return True
        return False

    return covered


def format_notices(acute_corners: list[dict[str, Any]], off_angle: list[dict[str, Any]]) -> list[str]:
    """Turn acute-corner and off-45 findings into concise student-facing notice strings."""
    out: list[str] = []
    if acute_corners:
        examples = [
            f"{c['net'] or 'unassigned net'} ({c['layer_name']} at ({c['at_mm'][0]:g}, {c['at_mm'][1]:g}) mm, {c['interior_deg']:g} deg)"
            for c in acute_corners[:4]
        ]
        more = f", +{len(acute_corners) - 4} more" if len(acute_corners) > 4 else ""
        noun = "corner" if len(acute_corners) == 1 else "corners"
        out.append(
            f"routing angles (notice): {len(acute_corners)} acute track {noun} (<90 deg, acid-trap risk) on "
            f"{', '.join(examples)}{more}. Consider replacing acute corners with 45 deg bends."
        )
    if off_angle:
        examples = [
            f"{s['net'] or 'unassigned net'} ({s['layer_name']}, {s['off_by_deg']:g} deg off)"
            for s in off_angle[:4]
        ]
        more = f", +{len(off_angle) - 4} more" if len(off_angle) > 4 else ""
        noun = "segment" if len(off_angle) == 1 else "segments"
        out.append(
            f"routing angles (notice): {len(off_angle)} off-45 deg track {noun} on "
            f"{', '.join(examples)}{more}. Snap diagonal segments to 0/45/90 deg if unintentional."
        )
    return out


_ARC_JOIN_MM = 0.01  # arc ends are rebuilt from centre/radius/angle, so they are only approximate


def _arc_endpoints(arcs: list[Any]) -> list[tuple[Any, float, float]]:
    out: list[tuple[Any, float, float]] = []
    for a in arcs:
        if not isinstance(a, dict) or a.get("in_component") or not _is_copper_layer(a.get("layer")):
            continue
        try:
            cx, cy, r = float(a["cx_mm"]), float(a["cy_mm"]), float(a["r_mm"])
            for ang in (a["a1"], a["a2"]):
                rad = math.radians(float(ang))
                out.append((a["layer"], cx + r * math.cos(rad), cy + r * math.sin(rad)))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _unread(why: str, notice: str) -> dict[str, Any]:
    return {
        "read": False,
        "why": why,
        "segments": 0,
        "segment_angles": {},
        "corner_turns": {},
        "off_angle": [],
        "acute_corners": [],
        "sharp_corners": [],
        "notices": [notice],
    }


def audit_doc(
    doc: dict[str, Any] | None,
    tol_deg: float = DEFAULT_TOL_DEG,
    nets: list[str] | None = None,
) -> dict[str, Any]:
    """Audit routed copper tracks in a read_pcbdoc dict for off-45 segments and acute corners.

    Ported in part from altium-mcp (MIT): server/routing.py (lines 60-113, commit c0f86da).
    """
    if not isinstance(doc, dict) or "tracks" not in doc or not isinstance(doc.get("tracks"), list):
        return _unread("tracks not read", "Routing angle audit: not determined (tracks not read).")

    if "tracks" in (doc.get("unread") or []):
        return _unread("Tracks6 damaged", "Routing angle audit: not determined (the Tracks6 stream is damaged or truncated).")
    want = {n.upper() for n in nets} if nets else None
    tracks = []
    for t in doc["tracks"]:
        if not isinstance(t, dict):
            continue
        if not _is_copper_layer(t.get("layer")) or t.get("in_component"):
            continue
        net = t.get("net") or ""
        if want is not None and net.upper() not in want:
            continue
        try:
            x1, y1 = float(t["x1_mm"]), float(t["y1_mm"])
            x2, y2 = float(t["x2_mm"]), float(t["y2_mm"])
        except (KeyError, TypeError, ValueError):
            return _unread("track coordinates not read", "Routing angle audit: not determined (track coordinates could not be read).")
        tracks.append({"layer": t["layer"], "net": net, "x1": x1, "y1": y1, "x2": x2, "y2": y2})

    classes: dict[str, int] = defaultdict(int)
    off_angle: list[dict[str, Any]] = []
    ends: dict[tuple[Any, str, float, float], list[tuple[float, float]]] = defaultdict(list)

    for t in tracks:
        dx, dy = t["x2"] - t["x1"], t["y2"] - t["y1"]
        length = math.hypot(dx, dy)
        # Account for 0.0001 mm rounding in read_pcbdoc on very short stubs
        eff_tol = max(tol_deg, math.degrees(math.atan2(_COORD_QUANT_MM, length))) if length >= _ZERO_LEN_MM else tol_deg
        kind, off = angle_class(dx, dy, tol_deg=eff_tol)
        classes[kind] += 1
        if kind == "off-angle":
            off_angle.append({
                "net": t["net"],
                "layer": t["layer"],
                "layer_name": layer_name(t["layer"]),
                "start_mm": [round(t["x1"], 3), round(t["y1"], 3)],
                "end_mm": [round(t["x2"], 3), round(t["y2"], 3)],
                "length_mm": round(length, 3),
                "angle_deg": round(math.degrees(math.atan2(dy, dx)) % 360.0, 2),
                "off_by_deg": round(off, 2),
            })
        if length >= _ZERO_LEN_MM:
            ends[(t["layer"], t["net"], round(t["x1"], 4), round(t["y1"], 4))].append((dx, dy))
            ends[(t["layer"], t["net"], round(t["x2"], 4), round(t["y2"], 4))].append((-dx, -dy))

    covered = _build_cover_check(doc.get("vias") or [], doc.get("pads") or [])
    arc_ends = _arc_endpoints(doc.get("arcs") or [])

    def arc_joins(layer: Any, x: float, y: float) -> bool:
        # A track end that meets an arc end is a smooth tangent join, not a corner of two tracks.
        return any(al == layer and abs(ax - x) <= _ARC_JOIN_MM and abs(ay - y) <= _ARC_JOIN_MM
                   for al, ax, ay in arc_ends)

    turns: dict[str, int] = defaultdict(int)
    acute_corners: list[dict[str, Any]] = []
    sharp_corners: list[dict[str, Any]] = []

    for (layer, net, x, y), dirs in ends.items():
        if len(dirs) != 2 or covered(layer, x, y) or arc_joins(layer, x, y):
            continue
        (ax, ay), (bx, by) = dirs
        la, lb = math.hypot(ax, ay), math.hypot(bx, by)
        if la < _ZERO_LEN_MM or lb < _ZERO_LEN_MM:
            continue
        cos_val = max(-1.0, min(1.0, (ax * bx + ay * by) / (la * lb)))
        interior = math.degrees(math.acos(cos_val))
        turn = 180.0 - interior
        if turn < 1.0:
            turns["straight"] += 1
        elif abs(turn - 45.0) < 1.0:
            turns["45"] += 1
        else:
            kind = "90" if abs(turn - 90.0) < 1.0 else ("acute" if turn > 90.0 else "other")
            turns[kind] += 1
            if kind in ("90", "acute"):
                item = {
                    "net": net,
                    "layer": layer,
                    "layer_name": layer_name(layer),
                    "at_mm": [round(x, 3), round(y, 3)],
                    "turn_deg": round(turn, 1),
                    "interior_deg": round(interior, 1),
                    "kind": kind,
                }
                sharp_corners.append(item)
                if kind == "acute":
                    acute_corners.append(item)

    return {
        "read": True,
        "segments": len(tracks),
        "segment_angles": dict(classes),
        "corner_turns": dict(turns),
        "off_angle": off_angle,
        "acute_corners": acute_corners,
        "sharp_corners": sharp_corners,
        "notices": format_notices(acute_corners, off_angle),
    }


def audit_pcb(
    pcb_path: str | pathlib.Path,
    tol_deg: float = DEFAULT_TOL_DEG,
    nets: list[str] | None = None,
) -> dict[str, Any]:
    """Read a PcbDoc offline and run audit_doc, failing closed when the file cannot be read."""
    try:
        doc = pcbdoc.read_pcbdoc(pcb_path)
    except Exception as exc:        # noqa: BLE001 - fail closed, never pass silently
        return _unread(
            f"board file could not be read: {exc}",
            "Routing angle audit: not read (the board file could not be read).",
        )
    return audit_doc(doc, tol_deg=tol_deg, nets=nets)


def notices(
    pcb_or_doc: dict[str, Any] | str | pathlib.Path,
    tol_deg: float = DEFAULT_TOL_DEG,
    nets: list[str] | None = None,
) -> list[str]:
    """Return student-facing notice strings for a PcbDoc path or read_pcbdoc dict."""
    res = audit_doc(pcb_or_doc, tol_deg=tol_deg, nets=nets) if isinstance(pcb_or_doc, dict) else audit_pcb(pcb_or_doc, tol_deg=tol_deg, nets=nets)
    return list(res["notices"])


def board_findings(doc: dict[str, Any], tol_deg: float = DEFAULT_TOL_DEG) -> list[dict[str, Any]]:
    """Return checks/board.py-format informational findings (severity='info', never blocking)."""
    res = audit_doc(doc, tol_deg=tol_deg)
    if not res["read"]:
        return [{
            "id": "routing_angle_audit_not_determined",
            "severity": "info",
            "refs": [],
            "message": res["notices"][0],
            "evidence": res.get("why", "not read"),
        }]
    out: list[dict[str, Any]] = []
    if res["acute_corners"]:
        msg = format_notices(res["acute_corners"], [])[0]
        out.append({
            "id": "routing_acute_corners",
            "severity": "info",
            "refs": [],
            "message": msg,
            "evidence": f"{len(res['acute_corners'])} acute corner(s) across {res['segments']} routed segment(s)",
        })
    if res["off_angle"]:
        msg = format_notices([], res["off_angle"])[0]
        out.append({
            "id": "routing_off_angle_tracks",
            "severity": "info",
            "refs": [],
            "message": msg,
            "evidence": f"{len(res['off_angle'])} off-45 segment(s) across {res['segments']} routed segment(s)",
        })
    return out
