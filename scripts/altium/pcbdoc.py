"""Read Altium PcbDoc printed circuit board files."""
import collections
import json
import math
import os
import pathlib
import re
import shutil
import struct

from .ole import AltiumReadError, grow_stream, open_doc, stream, text_records


def mil_to_mm(val: str | float | int) -> float:
    """Convert mil string or float to mm, rounded to 4 decimal places."""
    if isinstance(val, (int, float)):
        return round(float(val) * 0.0254, 4)
    s = str(val).strip()
    if s.lower().endswith("mil"):
        return round(float(s[:-3].strip()) * 0.0254, 4)
    if s.lower().endswith("mm"):
        return round(float(s[:-2].strip()), 4)
    return round(float(s) * 0.0254, 4)


_MIL4_TO_MM = 0.0254 / 10000   # PcbDoc binary coordinates: 1/10000 mil
_SILK_LAYERS = (33, 34)         # Top Overlay, Bottom Overlay
_MECH_LAYERS = range(57, 73)    # Mechanical 1..16 (3D body outline, courtyard, assembly)


def _primitive_records(blob: bytes):
    """Yield the payload of each record in a primitive stream (Tracks6, Arcs6, ComponentBodies6...):
    1 type byte, uint32 length, payload. A truncated tail ends the iteration."""
    i = 0
    while i + 5 <= len(blob):
        n = struct.unpack("<I", blob[i + 1:i + 5])[0]
        if i + 5 + n > len(blob):
            return
        yield blob[i + 5:i + 5 + n]
        i += 5 + n


def _stream_damaged(blob: bytes | None, min_len: int) -> bool:
    """True when a primitive stream cannot be walked to its end (truncated tail, a record shorter than the fields we read).
    An absent or empty stream is not damaged: the board simply has none of that primitive."""
    if not blob:
        return False
    i = 0
    while i < len(blob):
        if i + 5 > len(blob):
            return True
        n = struct.unpack("<I", blob[i + 1:i + 5])[0]
        if i + 5 + n > len(blob) or n < min_len:
            return True
        i += 5 + n
    return False


def _grow(box: list | None, x: float, y: float) -> list:
    if box is None:
        return [x, y, x, y]
    return [min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)]


def _body_points(rec: bytes, shape_based: bool) -> list[tuple[float, float]]:
    """Outline vertices (mm) of one 3D component body record: 18 header bytes (layer, flags, net, polygon,
    component index...), uint32 text length, text, uint32 vertex count, then the vertices."""
    tl = struct.unpack("<I", rec[18:22])[0]
    rest = rec[22 + tl:]
    n = struct.unpack("<I", rest[:4])[0]
    data = rest[4:]
    pts = []
    if not shape_based and len(data) >= 16 * n:
        for k in range(n):
            x, y = struct.unpack("<dd", data[16 * k:16 * k + 16])
            pts.append((x * _MIL4_TO_MM, y * _MIL4_TO_MM))
    elif shape_based and n and len(data) % 37 == 0:
        # ShapeBasedComponentBodies6: 37 bytes per vertex (round flag, int32 x, y, centre x, y, radius, 2 angles)
        for k in range(len(data) // 37):
            x, y = struct.unpack("<ii", data[37 * k + 1:37 * k + 9])
            pts.append((x * _MIL4_TO_MM, y * _MIL4_TO_MM))
    return pts


def _arc_extent_points(cx: float, cy: float, r: float, a1: float, a2: float) -> list[tuple[float, float]]:
    """End points of an arc plus the axis extremes it sweeps (angles in degrees, counter-clockwise)."""
    sweep = (a2 - a1) % 360.0 or 360.0
    pts = [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in (a1, a2)]
    for k in (0.0, 90.0, 180.0, 270.0):
        if (k - a1) % 360.0 <= sweep:
            pts.append((cx + r * math.cos(math.radians(k)), cy + r * math.sin(math.radians(k))))
    return pts


def _footprint_geometry(ole, n_comps: int) -> tuple[dict[int, list], dict[int, list]]:
    """Per component index: bbox [x1, y1, x2, y2] in mm of its 3D bodies, and of its outline primitives
    (silkscreen tracks/arcs, else the mechanical-layer ones). Missing or unreadable streams give empty dicts."""
    bodies: dict[int, list] = {}
    silk: dict[int, list] = {}
    mech: dict[int, list] = {}

    def idx(rec: bytes):
        i = struct.unpack("<H", rec[7:9])[0]
        return i if i < n_comps else None

    for name, shape_based in (("ComponentBodies6/Data", False), ("ShapeBasedComponentBodies6/Data", True)):
        if bodies or not ole.exists(name.split("/")):
            continue
        try:
            for rec in _primitive_records(stream(ole, name)):
                i = idx(rec)
                if i is None:
                    continue
                for x, y in _body_points(rec, shape_based):
                    bodies[i] = _grow(bodies.get(i), x, y)
        except (struct.error, AltiumReadError):
            bodies = {}

    def layer_box(layer: int):
        return silk if layer in _SILK_LAYERS else mech if layer in _MECH_LAYERS else None

    try:
        if ole.exists(["Tracks6", "Data"]):
            for rec in _primitive_records(stream(ole, "Tracks6/Data")):
                box, i = layer_box(rec[0]), idx(rec)
                if box is None or i is None:
                    continue
                x1, y1, x2, y2 = (v * _MIL4_TO_MM for v in struct.unpack("<4i", rec[13:29]))
                box[i] = _grow(_grow(box.get(i), x1, y1), x2, y2)
        if ole.exists(["Arcs6", "Data"]):
            for rec in _primitive_records(stream(ole, "Arcs6/Data")):
                box, i = layer_box(rec[0]), idx(rec)
                if box is None or i is None:
                    continue
                cx, cy, r = (v * _MIL4_TO_MM for v in struct.unpack("<3i", rec[13:25]))
                a1, a2 = struct.unpack("<2d", rec[25:41])
                for x, y in _arc_extent_points(cx, cy, r, a1, a2):
                    box[i] = _grow(box.get(i), x, y)
    except (struct.error, AltiumReadError):
        silk, mech = {}, {}

    outline = {i: silk.get(i) or mech.get(i) for i in set(silk) | set(mech)}
    return bodies, outline


def read_pcbdoc(path, geometry: bool = False) -> dict:
    """Read an Altium .PcbDoc file into a structured dictionary.

    geometry=True also reads the footprint outlines and adds two keys to every component:
      body_bbox_mm     [x1, y1, x2, y2] of the union of the component's 3D bodies, or None
      outline_bbox_mm  [x1, y1, x2, y2] of its silkscreen (else mechanical-layer) tracks and arcs, or None
    Everything else is unchanged and identical with geometry=False."""
    p = pathlib.Path(path)
    with open_doc(p) as ole:
        raw_comps = text_records(stream(ole, "Components6/Data"), prefix=0)
        raw_nets = text_records(stream(ole, "Nets6/Data"), prefix=0)
        rules = text_records(stream(ole, "Rules6/Data"), prefix=2)
        classes = text_records(stream(ole, "Classes6/Data"), prefix=0)
        pad_blob = stream(ole, "Pads6/Data")
        bodies, outlines = _footprint_geometry(ole, len(raw_comps)) if geometry else ({}, {})
        via_blob = _optional_stream(ole, "Vias6/Data")
        track_blob = _optional_stream(ole, "Tracks6/Data")
        arc_blob = _optional_stream(ole, "Arcs6/Data")
        # present with a size but unreadable: _optional_stream gave b"" for it, which must not pass as "no tracks"
        unreadable = {n: bool(not b and ole.exists(n.split("/")) and ole.get_size(n.split("/")) > 0)
                      for n, b in (("Tracks6/Data", track_blob), ("Arcs6/Data", arc_blob))}
        try:
            text_blob = stream(ole, "Texts6/Data")
        except AltiumReadError:
            text_blob = None
        region_blob = _optional_stream(ole, "Regions6/Data")
        fill_blob = _optional_stream(ole, "Fills6/Data")
        polygon_blob = _optional_stream(ole, "Polygons6/Data")

    components = []
    for ci, c in enumerate(raw_comps):
        ref = c.get("SOURCEDESIGNATOR") or c.get("DESIGNATOR", "")
        pattern = c.get("PATTERN", "")
        lib_ref = c.get("SOURCELIBREFERENCE") or c.get("LIBREFERENCE", "")
        x_mm = mil_to_mm(c.get("X", "0"))
        y_mm = mil_to_mm(c.get("Y", "0"))
        try:
            rotation = float(c.get("ROTATION", "0").strip())
        except (ValueError, TypeError):
            rotation = 0.0
        layer = c.get("LAYER", "")
        components.append({
            "ref": ref,
            "pattern": pattern,
            "lib_ref": lib_ref,
            "x_mm": x_mm,
            "y_mm": y_mm,
            "rotation": rotation,
            "layer": layer,
        })
        if geometry:
            def rounded(box):
                return [round(v, 4) for v in box] if box else None
            components[-1]["body_bbox_mm"] = rounded(bodies.get(ci))
            components[-1]["outline_bbox_mm"] = rounded(outlines.get(ci))

    nets = [n.get("NAME", "") for n in raw_nets]

    i = 0
    pads = []
    while i < len(pad_blob):
        if pad_blob[i] != 2:
            raise AltiumReadError(str(p), f"invalid pad record type {pad_blob[i]} at offset {i}")
        i += 1
        subs = []
        for _ in range(6):
            if i + 4 > len(pad_blob):
                raise AltiumReadError(str(p), f"unexpected EOF in pad subrecord header at offset {i}")
            n = struct.unpack("<I", pad_blob[i:i + 4])[0]
            subs.append(pad_blob[i + 4:i + 4 + n])
            i += 4 + n

        name_len = subs[0][0] if len(subs[0]) > 0 else 0
        name = subs[0][1:1 + name_len].decode("latin-1", "replace")
        s5 = subs[4]
        layer = s5[0]
        net_idx = struct.unpack("<H", s5[3:5])[0]
        comp_idx = struct.unpack("<H", s5[7:9])[0]
        x, y = struct.unpack("<ii", s5[13:21])
        sx, sy = struct.unpack("<ii", s5[21:29])

        net_name = nets[net_idx] if (net_idx != 0xFFFF and 0 <= net_idx < len(nets)) else None
        comp_ref = components[comp_idx]["ref"] if (comp_idx != 0xFFFF and 0 <= comp_idx < len(components)) else None

        # Units 1/10000 mil: val / 10000 * 0.0254 mm
        x_mm = round(x / 10000 * 0.0254, 4)
        y_mm = round(y / 10000 * 0.0254, 4)
        sx_mm = round(sx / 10000 * 0.0254, 4)
        sy_mm = round(sy / 10000 * 0.0254, 4)

        pads.append({
            "ref": comp_ref,
            "name": name,
            "net": net_name,
            "layer": layer,
            "x_mm": x_mm,
            "y_mm": y_mm,
            "sx_mm": sx_mm,
            "sy_mm": sy_mm,
            "rot": round(struct.unpack("<d", s5[52:60])[0] % 360, 3) if len(s5) >= 60 else 0.0,
            "shape": s5[49] if len(s5) > 49 else 2,          # top shape: 1 round, 2 rectangular, 3 octagonal, 9 rounded rectangle
            "hole_mm": round(struct.unpack("<i", s5[45:49])[0] / 10000 * 0.0254, 4) if len(s5) >= 49 else 0.0,
            "plated": bool(s5[60]) if len(s5) > 60 else True,
            # the shape the extended size block (6th subrecord) holds for the top layer; None when the pad has no such block
            "shape_ext": subs[5][232] if len(subs[5]) > 232 else None,
        })

    try:
        polygons = parse_polygons(polygon_blob, nets)
    except Exception:
        polygons = []
    return {
        "file": p.name,
        "components": components,
        "nets": nets,
        "pads": pads,
        "rules": rules,
        "classes": classes,
        "vias": parse_vias(via_blob, nets),
        "drilled_pads": parse_drilled_pads(pad_blob, components),
        "tracks": parse_tracks(track_blob, nets),
        "arcs": parse_arcs(arc_blob, nets),
        # primitive lists stay lists (other code iterates them); this names the ones whose stream was damaged
        "unread": [k for k, b, m, n in (("tracks", track_blob, 33, "Tracks6/Data"), ("arcs", arc_blob, 45, "Arcs6/Data"))
                   if _stream_damaged(b, m) or unreadable[n]],
        "texts": parse_texts(text_blob, raw_comps, strict=True),
        "polygons": polygons,
        "regions": parse_regions(region_blob, nets, polygons),
        "fills": parse_fills(fill_blob, nets),
    }


def poured_copper(path, layer: int = 32) -> int:
    """How many poured-copper records (Regions6 / ShapeBasedRegions6 records that belong to a polygon, whatever their net field says:
    Altium leaves it empty on poured pieces) the saved file holds on `layer` (32 = bottom). 0 means a polygon may be drawn but
    Altium did not fill it."""
    with open_doc(pathlib.Path(path)) as ole:
        blobs = [_optional_stream(ole, "Regions6/Data"), _optional_stream(ole, "ShapeBasedRegions6/Data")]
    return sum(1 for blob in blobs for rec in _primitive_records(blob)
               if len(rec) >= 9 and rec[0] == layer and struct.unpack("<H", rec[5:7])[0] != 0xFFFF)


def board_shape_box(path):
    """[x0, y0, x1, y1] mm of the board shape Altium holds in BoardRegions6 (what a pour is clipped to; it is not always the outline
    that Board6 and the PCBCHECK report: a board whose shape was left at the placeholder of a new board, 25.4..177.8 mm, got no pour
    at all, seen 2026-11-11), or None when the stream is not the plain four point rectangle record this reads."""
    with open_doc(pathlib.Path(path)) as ole:
        blob = _optional_stream(ole, "BoardRegions/Data")
    i = blob.find(b"LAYERSTACKID=")
    j = blob.find(b"}", i) if i >= 0 else -1
    rest = blob[j + 1:] if j >= 0 else b""
    if len(rest) < 69 or struct.unpack("<I", rest[1:5])[0] != 4:
        return None
    xs = struct.unpack("<8d", rest[5:69])
    px, py = xs[0::2], xs[1::2]
    if any(abs(v) > 1e10 or v != v for v in xs):
        return None
    k = 0.0254 / 10000                      # internal units (1/10000 mil) to mm
    return [round(min(px) * k, 3), round(min(py) * k, 3), round(max(px) * k, 3), round(max(py) * k, 3)]


def copper_layer_count(path) -> int | None:
    """Copper layers of the board's stack (signal and plane layers, top to bottom), read from the LAYERnNEXT chain of Board6,
    or None when the stream does not hold one."""
    with open_doc(pathlib.Path(path)) as ole:
        recs = text_records(_optional_stream(ole, "Board6/Data"), prefix=0)
    if not recs:
        return None
    r, cur, n = recs[0], 1, 0
    while cur and n < 40 and f"LAYER{cur}NAME" in r:
        n += 1
        try:
            cur = int(r.get(f"LAYER{cur}NEXT", "0"))
        except ValueError:
            return None
    return n if 1 < n < 40 else None


_STACK_KEY = re.compile(r"^V9_STACK_LAYER(\d+)_(NAME|LAYERID|DIELTYPE|DIELHEIGHT|DIELCONST|COPTHICK|DIELMATERIAL)$", re.I)


def parse_stack(rec: dict) -> list[dict]:
    """The layer stack of a Board6 text record (its V9_STACK_LAYER<n>_* keys, one row per layer, dielectrics their own rows, as Altium writes
    them), top to bottom and trimmed to the span from the first to the last copper layer (solder, paste and overlay rows lie outside it):
    [{"n", "name", "kind": "copper"|"dielectric"|"other", "copper_mm", "dielectric_mm", "er", "material"}]. A copper row has COPTHICK and no
    DIELHEIGHT, a dielectric row has DIELHEIGHT; a row whose value is there but cannot be read is "other" (never guessed). [] when the record
    holds no stack or no copper row."""
    by: dict[int, dict] = {}
    for k, v in rec.items():
        m = _STACK_KEY.match(k)
        if m:
            by.setdefault(int(m.group(1)), {})[m.group(2).upper()] = v

    def mm(v):
        try:
            return mil_to_mm(v) if v not in (None, "") else None
        except ValueError:
            return None

    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    rows = []
    for n, d in sorted(by.items()):
        cu, di = mm(d.get("COPTHICK")), mm(d.get("DIELHEIGHT"))
        kind = "copper" if cu is not None and di is None else "dielectric" if di is not None else "other"
        rows.append({"n": n, "name": d.get("NAME"), "kind": kind, "copper_mm": cu, "dielectric_mm": di, "er": num(d.get("DIELCONST")),
                     "material": d.get("DIELMATERIAL")})
    c = [i for i, r in enumerate(rows) if r["kind"] == "copper"]
    return rows[c[0]:c[-1] + 1] if c else []


def stack_layers(path) -> list[dict]:
    """parse_stack of the PcbDoc's Board6 stream ([] when it holds none)."""
    with open_doc(pathlib.Path(path)) as ole:
        recs = text_records(_optional_stream(ole, "Board6/Data"), prefix=0)
    return parse_stack(recs[0]) if recs else []


def set_board_shape(path, box):
    """Write the rectangle [x0, y0, x1, y1] mm as the board shape record of BoardRegions, in place (the same four point record
    board_shape_box reads; the stream keeps its size). Altium's scripting cannot do it: moving the outline corners changes Board6 only
    and leaves this record at the shape of a new board, which a pour is clipped to. The board must not be open in Altium. Returns
    True when the record was rewritten, False when the stream is not that plain four point record (nothing is written then)."""
    import olefile
    p = pathlib.Path(path)
    with open_doc(p) as ole:
        blob = _optional_stream(ole, "BoardRegions/Data")
    i = blob.find(b"LAYERSTACKID=")
    j = blob.find(b"}", i) if i >= 0 else -1
    if j < 0 or len(blob) < j + 1 + 69 or struct.unpack("<I", blob[j + 2:j + 6])[0] != 4:
        return False
    k = 0.0254 / 10000
    x0, y0, x1, y1 = (round(v / k) for v in box)
    pts = struct.pack("<8d", x0, y0, x1, y0, x1, y1, x0, y1)
    new = blob[:j + 6] + pts + blob[j + 6 + 64:]
    ole = olefile.OleFileIO(str(p), write_mode=True)
    try:
        ole.write_stream("BoardRegions/Data", new)
    finally:
        ole.close()
    return True


def _optional_stream(ole, name: str) -> bytes:
    """Read an OLE stream, or b'' when it is absent or unreadable."""
    try:
        return stream(ole, name)
    except AltiumReadError:
        return b""


# The flags byte of a via record (d[1], right after the layer byte). Its tent bits, as recalled from the public record layouts (two
# sources disagree on the top bit: 0x10 or 0x20), are not confirmed against a board with a hand-tented via; a record with none of
# them set is read as open. Every via of the boards at hand (made by Altium or by this tool) has 0x0c or 0x08: open.
VIA_TENT_TOP = 0x30
VIA_TENT_BOTTOM = 0x40


def parse_vias(blob: bytes, nets: list[str]) -> list[dict]:
    """Read-only list of vias from the Vias6 stream: position, net, hole and
    diameter in mm. Diameter is the via's primary size field (the size on every
    layer in simple mode); per-layer stack sizes are not read."""
    out = []
    i = 0
    while i + 5 <= len(blob):
        if blob[i] != 3:
            break
        n = struct.unpack("<I", blob[i + 1:i + 5])[0]
        d = blob[i + 5:i + 5 + n]
        i += 5 + n
        if len(d) < 31:
            continue
        net_idx = struct.unpack("<H", d[3:5])[0]
        x, y, dia, hole = struct.unpack("<4i", d[13:29])
        out.append({
            "net": nets[net_idx] if (net_idx != 0xFFFF and 0 <= net_idx < len(nets)) else None,
            "x_mm": round(x / 10000 * 0.0254, 4),
            "y_mm": round(y / 10000 * 0.0254, 4),
            "dia_mm": round(dia / 10000 * 0.0254, 4),
            "hole_mm": round(hole / 10000 * 0.0254, 4),
            "tented_top": bool(d[1] & VIA_TENT_TOP),
            "tented_bottom": bool(d[1] & VIA_TENT_BOTTOM),
            "from_layer": d[29],
            "to_layer": d[30],
        })
    return out


def parse_drilled_pads(blob: bytes, components: list[dict]) -> list[dict]:
    """Read-only list of pads with a drill (through-hole and mounting holes) from
    the Pads6 stream: hole size, smallest copper dimension over the top, middle
    and bottom sizes, and the plated flag. Mounting holes are unplated."""
    out = []
    M = 0.0254 / 10000
    i = 0
    while i < len(blob) and blob[i] == 2:
        i += 1
        subs = []
        for _ in range(6):
            if i + 4 > len(blob):
                return out
            n = struct.unpack("<I", blob[i:i + 4])[0]
            subs.append(blob[i + 4:i + 4 + n])
            i += 4 + n
        s5 = subs[4]
        if len(s5) < 61:
            continue
        sizes = struct.unpack("<6i", s5[21:45])
        hole = struct.unpack("<i", s5[45:49])[0]
        if hole <= 0:
            continue
        comp_idx = struct.unpack("<H", s5[7:9])[0]
        name_len = subs[0][0] if subs[0] else 0
        copper = [s for s in sizes if s > 0]
        out.append({
            "ref": components[comp_idx]["ref"] if (comp_idx != 0xFFFF and 0 <= comp_idx < len(components)) else None,
            "name": subs[0][1:1 + name_len].decode("latin-1", "replace"),
            "x_mm": round(struct.unpack("<i", s5[13:17])[0] * M, 4),
            "y_mm": round(struct.unpack("<i", s5[17:21])[0] * M, 4),
            "hole_mm": round(hole * M, 4),
            "min_size_mm": round(min(copper) * M, 4) if copper else 0.0,
            "plated": bool(s5[60]),
        })
    return out


def pad_net_map(doc: dict) -> dict[str, list[str]]:
    """Map net names to sorted deduplicated lists of pad identifiers ['REF-PAD', ...]."""
    if not isinstance(doc, dict):
        doc = read_pcbdoc(doc)
    mapping: dict[str, set[str]] = collections.defaultdict(set)
    for p in doc.get("pads", []):
        net = p.get("net")
        if not net:
            continue
        ref = p.get("ref")
        name = p.get("name", "")
        tag = f"{ref}-{name}" if ref else name
        mapping[net].add(tag)
    return {net: sorted(tags) for net, tags in sorted(mapping.items())}


def parse_tracks(blob: bytes, nets: list[str]) -> list[dict]:
    """Read-only list of tracks from the Tracks6 stream: layer, net, endpoints and width in mm."""
    out = []
    if not blob:
        return out
    try:
        for rec in _primitive_records(blob):
            if len(rec) < 33:
                continue
            layer = rec[0]
            net_idx = struct.unpack("<H", rec[3:5])[0]
            x1, y1, x2, y2 = struct.unpack("<4i", rec[13:29])
            w = struct.unpack("<i", rec[29:33])[0]
            net_name = nets[net_idx] if (net_idx != 0xFFFF and 0 <= net_idx < len(nets)) else None
            out.append({
                "layer": layer,
                "net": net_name,
                "in_component": struct.unpack("<H", rec[7:9])[0] != 0xFFFF,
                "x1_mm": round(x1 * _MIL4_TO_MM, 4),
                "y1_mm": round(y1 * _MIL4_TO_MM, 4),
                "x2_mm": round(x2 * _MIL4_TO_MM, 4),
                "y2_mm": round(y2 * _MIL4_TO_MM, 4),
                "width_mm": round(w * _MIL4_TO_MM, 4),
            })
    except Exception:
        pass
    return out


def parse_arcs(blob: bytes, nets: list[str]) -> list[dict]:
    """Read-only list of arcs from the Arcs6 stream: layer, net, center, radius, angles and width in mm."""
    out = []
    if not blob:
        return out
    try:
        for rec in _primitive_records(blob):
            if len(rec) < 45:
                continue
            layer = rec[0]
            net_idx = struct.unpack("<H", rec[3:5])[0]
            cx, cy, r = struct.unpack("<3i", rec[13:25])
            a1, a2 = struct.unpack("<2d", rec[25:41])
            w = struct.unpack("<i", rec[41:45])[0]
            net_name = nets[net_idx] if (net_idx != 0xFFFF and 0 <= net_idx < len(nets)) else None
            out.append({
                "layer": layer,
                "net": net_name,
                "in_component": struct.unpack("<H", rec[7:9])[0] != 0xFFFF,
                "cx_mm": round(cx * _MIL4_TO_MM, 4),
                "cy_mm": round(cy * _MIL4_TO_MM, 4),
                "r_mm": round(r * _MIL4_TO_MM, 4),
                "a1": round(a1, 2),
                "a2": round(a2, 2),
                "width_mm": round(w * _MIL4_TO_MM, 4),
            })
    except Exception:
        pass
    return out


def parse_fills(blob: bytes, nets: list[str]) -> list[dict]:
    """Read-only list of rectangular fills (Fills6): layer, net, corners (mm), rotation, and whether it belongs to a component."""
    out = []
    try:
        for rec in _primitive_records(blob or b""):
            if len(rec) < 37:
                continue
            net_idx = struct.unpack("<H", rec[3:5])[0]
            x1, y1, x2, y2 = struct.unpack("<4i", rec[13:29])
            out.append({
                "layer": rec[0],
                "net": nets[net_idx] if (net_idx != 0xFFFF and 0 <= net_idx < len(nets)) else None,
                "in_component": struct.unpack("<H", rec[7:9])[0] != 0xFFFF,
                "x1_mm": round(x1 * _MIL4_TO_MM, 4), "y1_mm": round(y1 * _MIL4_TO_MM, 4),
                "x2_mm": round(x2 * _MIL4_TO_MM, 4), "y2_mm": round(y2 * _MIL4_TO_MM, 4),
                "rot": round(struct.unpack("<d", rec[29:37])[0], 2),
            })
    except Exception:
        pass
    return out


def parse_polygons(blob: bytes, nets: list[str]) -> list[dict]:
    """Polygons (pours) of Polygons6 in file order, the index a Regions6 record carries: net name (None when unknown), layer name
    and remove_dead (the Remove Dead Copper switch; None when the record does not say)."""
    out = []
    i = 0
    while i + 4 <= len(blob):
        n = struct.unpack("<I", blob[i:i + 4])[0] & 0xFFFFFF
        body = blob[i + 4:i + 4 + n]
        i += 4 + n
        props = dict(kv.split("=", 1) for kv in body.rstrip(b"\0").decode("latin-1", "replace").split("|") if "=" in kv)
        try:
            k = int(props.get("NET", ""))
        except ValueError:
            k = -1
        rd = props.get("REMOVEDEAD")
        try:      # the name is stored as comma-separated character codes
            name = "".join(chr(int(c)) for c in props.get("NAME", "").split(",") if c.strip())
        except ValueError:
            name = props.get("NAME", "")
        out.append({"net": nets[k] if 0 <= k < len(nets) else None, "layer_name": props.get("LAYER", ""), "name": name,
                    "remove_dead": None if rd is None else rd.upper() == "TRUE"})
    return out


def parse_regions(blob: bytes, nets: list[str], polygons: list | None = None) -> list[dict]:
    """Read-only list of regions (Regions6): layer, net, kind (0 copper, others cutouts), the outline points (mm), whether it belongs to
    a component or to a poured polygon (poured copper is not fixed copper: it is redone around the tracks), polygon_net (the pour's net)
    and holes (point lists of the cut-outs inside the outline)."""
    out = []
    try:
        for rec in _primitive_records(blob or b""):
            if len(rec) < 26:
                continue
            tl = struct.unpack("<I", rec[18:22])[0]
            text = rec[22:22 + tl].decode("latin-1", "replace")
            props = dict(kv.split("=", 1) for kv in text.strip("\x00").split("|") if "=" in kv)
            n = struct.unpack("<I", rec[22 + tl:26 + tl])[0]
            data = rec[26 + tl:]
            pts = []
            holes = []
            if props.get("ISSHAPEBASED", "FALSE").upper() != "TRUE" and len(data) >= 16 * n:
                for k in range(n):
                    x, y = struct.unpack("<dd", data[16 * k:16 * k + 16])
                    pts.append((round(x * _MIL4_TO_MM, 4), round(y * _MIL4_TO_MM, 4)))
                pos = 16 * n
                for _ in range(struct.unpack("<H", rec[14:16])[0]):       # holes: uint32 count, then double pairs
                    if pos + 4 > len(data):
                        break
                    hn = struct.unpack("<I", data[pos:pos + 4])[0]
                    pos += 4
                    if pos + 16 * hn > len(data):
                        break
                    holes.append([(round(a * _MIL4_TO_MM, 4), round(b * _MIL4_TO_MM, 4))
                                  for a, b in struct.iter_unpack("<dd", data[pos:pos + 16 * hn])])
                    pos += 16 * hn
            net_idx = struct.unpack("<H", rec[3:5])[0]
            poly_idx = struct.unpack("<H", rec[5:7])[0]
            out.append({
                "layer": rec[0],
                "net": nets[net_idx] if (net_idx != 0xFFFF and 0 <= net_idx < len(nets)) else None,
                "polygon_net": polygons[poly_idx]["net"] if polygons and poly_idx < len(polygons) else None,
                "polygon_index": poly_idx if poly_idx != 0xFFFF else None,
                "polygon_name": polygons[poly_idx].get("name") if polygons and poly_idx < len(polygons) else None,
                "polygon_remove_dead": polygons[poly_idx]["remove_dead"] if polygons and poly_idx < len(polygons) else None,
                "polygon": poly_idx != 0xFFFF,
                "in_component": struct.unpack("<H", rec[7:9])[0] != 0xFFFF,
                "kind": int(props.get("KIND", "0") or 0),
                "keepout": rec[0] == 56 or "TRUE" in (props.get("KEEPOUT", "").upper(), props.get("ISKEEPOUT", "").upper()),
                "points_mm": pts,
                "holes": holes,
            })
    except Exception:
        pass
    return out


def parse_texts(blob: bytes | None, raw_comps: list[dict] | None = None, *, strict: bool = False) -> list[dict] | None:
    """Read-only list of visible silkscreen texts from the Texts6 stream: layer, text, position and height in mm.

    A component's designator and comment are ordinary text records flagged by two bytes (40 = comment,
    41 = designator); the component's NAMEON / COMMENTON switch says whether Altium draws them, so hidden
    ones are skipped (the comment of most parts is hidden). Each text also carries its kind
    ('designator', 'comment' or 'text'), its component index and the mirrored flag (bottom-side text).

    When strict=True (used by read_pcbdoc), missing, empty, truncated, or corrupt streams return None
    instead of [] or a partial list so downstream checks fail closed."""
    out = []
    if not blob:
        return None if strict else out
    try:
        i = 0
        while i < len(blob):
            if i + 5 > len(blob):
                return None if strict else out
            rec_type = blob[i]
            if rec_type != 5:
                return None if strict else out
            fl = struct.unpack("<I", blob[i + 1:i + 5])[0]
            if i + 5 + fl > len(blob):
                return None if strict else out
            fd = blob[i + 5:i + 5 + fl]
            pos = i + 5 + fl
            if pos + 4 > len(blob):
                return None if strict else out
            sl = struct.unpack("<I", blob[pos:pos + 4])[0]
            if pos + 4 + sl > len(blob):
                return None if strict else out
            raw_str = blob[pos + 4:pos + 4 + sl]
            i = pos + 4 + sl
            if len(fd) < 25:
                if strict:
                    return None
                continue
            layer = fd[0]
            if layer not in _SILK_LAYERS:
                continue
            if raw_str and raw_str[0] == len(raw_str) - 1:
                text = raw_str[1:].decode("latin-1", "replace")
            else:
                text = raw_str.decode("latin-1", "replace")
            x, y, h = struct.unpack("<3i", fd[13:25])
            rot = struct.unpack("<d", fd[27:35])[0] if len(fd) >= 35 else 0.0
            if not math.isfinite(rot):
                if strict:
                    return None
                rot = 0.0
            mirrored = len(fd) > 35 and fd[35] != 0
            stroke_mm = round(struct.unpack("<i", fd[36:40])[0] * _MIL4_TO_MM, 4) if len(fd) >= 40 else None
            truetype = len(fd) > 43 and fd[43] != 0
            box_w_mm = None
            box_h_mm = None
            if len(fd) >= 132:
                bw, bh = struct.unpack("<2i", fd[124:132])
                if bw > 0 and bh > 0:
                    box_w_mm = round(bw * _MIL4_TO_MM, 4)
                    box_h_mm = round(bh * _MIL4_TO_MM, 4)
            kind = "comment" if len(fd) > 41 and fd[40] else "designator" if len(fd) > 41 and fd[41] else "text"
            comp_idx = struct.unpack("<H", fd[7:9])[0]
            ref = None
            if raw_comps and comp_idx < len(raw_comps):
                ref = raw_comps[comp_idx].get("SOURCEDESIGNATOR") or raw_comps[comp_idx].get("DESIGNATOR") or None
                if kind != "text":
                    switch = raw_comps[comp_idx].get("COMMENTON" if kind == "comment" else "NAMEON", "TRUE")
                    if switch.strip().upper() == "FALSE":
                        continue
            x_mm = round(x * _MIL4_TO_MM, 4)
            y_mm = round(y * _MIL4_TO_MM, 4)
            h_mm = round(h * _MIL4_TO_MM, 4)
            out.append({
                "layer": layer,
                "text": text,
                "ref": ref,
                "x_mm": x_mm,
                "y_mm": y_mm,
                "height_mm": h_mm,
                "stroke_mm": stroke_mm,
                "truetype": truetype,
                "box_w_mm": box_w_mm,
                "box_h_mm": box_h_mm,
                "x": x_mm,
                "y": y_mm,
                "height": h_mm,
                "rotation": round(rot % 360, 2),
                "mirrored": mirrored,
                "kind": kind,
            })
    except Exception:
        return None if strict else out
    return out


# ---- W27: the JLC stack-up, written into Board6/Data of a closed PcbDoc (docs/next-tasks/stack-write-spike.md) -------------------------
STACKUPS = pathlib.Path(__file__).resolve().parents[2] / "shared" / "reference" / "jlc" / "stackups.json"   # the one place the numbers live
STACK_TOL_MM = 0.001            # Altium stores 0.0001 mil; this covers mil rounding
STACK_ER_TOL = 0.005
# every key that holds a stack value belongs to one of these families; a key outside them is a format this writer does not know
_STACK_FAMILIES = (r"V9_STACK_LAYER\d+_", r"LAYER_V8_\d+", r"V9_CACHE_LAYER\d+_", r"LAYER\d+", r"LAYERV7_\d+")


class StackError(AltiumReadError):
    """The stack could not be read or written safely; the file was not changed."""


def stack_data() -> dict:
    return json.loads(STACKUPS.read_text(encoding="utf-8"))


def stack_profile(code: str | None = None, layers: int = 4) -> dict:
    """The profile of a stack code (default: the one of the copper layer count), with its "code"."""
    data = stack_data()
    code = code or data["default"].get(str(layers))
    if code not in data["stacks"]:
        raise ValueError(f"no stack-up profile for {code or f'{layers} layers'}")
    return dict(data["stacks"][code], code=code)


def _board6_text(path) -> str:
    """The one text record of Board6/Data."""
    with open_doc(path) as ole:
        blob = stream(ole, "Board6/Data")
    if len(blob) < 5 or struct.unpack("<I", blob[:4])[0] != len(blob) - 4 or blob[-1:] != b"\0":
        raise StackError(str(path), "Board6/Data is not one plain text record")
    return blob[4:-1].decode("latin-1")


def _pairs(text: str) -> list[list[str]]:
    return [part.split("=", 1) for part in re.split(r"[|\r\n]", text) if "=" in part]


def _stack_layout(path, rec: dict) -> dict:
    """{family: [key prefix per stack row, top to bottom: copper, dielectric, copper ...]} for the layers between the first and the last
    copper layer. "legacy" lists only the copper blocks (it holds each dielectric on the copper layer above it)."""
    rows = parse_stack(rec)
    if len(rows) % 2 != 1 or any(r["kind"] != ("copper" if i % 2 == 0 else "dielectric") for i, r in enumerate(rows)):
        raise StackError(str(path), "the stack is not copper and dielectric layers in turn")
    ids = [rec.get(f"V9_STACK_LAYER{r['n']}_LAYERID") for r in rows]
    if None in ids or len(set(ids)) != len(ids):
        raise StackError(str(path), "the stack layers have no distinct layer ids")
    out = {"v9": [f"V9_STACK_LAYER{r['n']}_" for r in rows]}
    for fam, pattern, prefix in (("v8", r"LAYER_V8_(\d+)LAYERID$", "LAYER_V8_{}"), ("cache", r"V9_CACHE_LAYER(\d+)_LAYERID$", "V9_CACHE_LAYER{}_")):
        by_id: dict[str, list[str]] = {}
        for k, v in rec.items():
            m = re.match(pattern, k)
            if m:
                by_id.setdefault(v, []).append(prefix.format(m.group(1)))
        if any(len(by_id.get(i, [])) != 1 for i in ids):
            raise StackError(str(path), f"the {fam} copy of the stack does not name every layer exactly once")
        out[fam] = [by_id[i][0] for i in ids]
    chain, cur = [], "1"
    while cur != "0" and len(chain) <= 40 and f"LAYER{cur}NAME" in rec:
        chain.append(f"LAYER{cur}")
        cur = rec.get(f"LAYER{cur}NEXT", "0")
    if len(chain) != (len(rows) + 1) // 2:
        raise StackError(str(path), "the legacy layer chain does not match the stack")
    out["legacy"] = chain
    return out


def read_stack(path) -> dict[str, list[dict]]:
    """The stack values every key family of Board6 holds, top to bottom:
    {family: [{"kind", "copper_mm"} | {"kind", "dielectric_mm", "er", "type", "material"}]}; a value that is absent or unreadable is None."""
    rec = dict(_pairs(_board6_text(path)))
    layout = _stack_layout(path, rec)

    def num(v, conv):
        try:
            return conv(v) if v not in (None, "") else None
        except ValueError:
            return None

    def die(p):
        return {"kind": "dielectric", "dielectric_mm": num(rec.get(p + "DIELHEIGHT"), mil_to_mm), "er": num(rec.get(p + "DIELCONST"), float),
                "type": num(rec.get(p + "DIELTYPE"), int), "material": rec.get(p + "DIELMATERIAL")}

    def cu(p):
        return {"kind": "copper", "copper_mm": num(rec.get(p + "COPTHICK"), mil_to_mm)}

    out = {fam: [cu(p) if i % 2 == 0 else die(p) for i, p in enumerate(layout[fam])] for fam in ("v9", "v8", "cache")}
    legacy: list[dict] = []
    for i, p in enumerate(layout["legacy"]):
        legacy.append(cu(p))
        if i < len(layout["legacy"]) - 1:
            legacy.append(die(p))
    out["legacy"] = legacy
    return out


def stack_diffs(got: dict, profile: dict) -> list[str]:
    """Every difference between read_stack() and the profile, in words; [] only when every family holds every value."""
    want_cu = [round(m * 0.0254, 4) for m in profile["copper_mil"]]
    code, out = profile["code"], []
    for fam, rows in got.items():
        if len(rows) != 2 * len(want_cu) - 1:
            out.append(f"{fam}: {(len(rows) + 1) // 2} copper layers, {code} has {len(want_cu)}")
            continue
        for i, r in enumerate(rows):
            k = i // 2
            if r["kind"] == "copper":
                if r["copper_mm"] is None or abs(r["copper_mm"] - want_cu[k]) > STACK_TOL_MM:
                    out.append(f"{fam}: L{k + 1} copper {r['copper_mm']} mm, {code} has {want_cu[k]} mm")
                continue
            w, gap = profile["dielectrics"][k], f"{fam}: dielectric L{k + 1}-L{k + 2}"
            if r["dielectric_mm"] is None or abs(r["dielectric_mm"] - w["height_mm"]) > STACK_TOL_MM:
                out.append(f"{gap} {r['dielectric_mm']} mm, {code} has {w['height_mm']} mm")
            if r["er"] is None or abs(r["er"] - w["er"]) > STACK_ER_TOL:
                out.append(f"{gap} Er {r['er']}, {code} has {w['er']}")
            if r["type"] != w["type"]:
                out.append(f"{gap} type {r['type']}, {code} has {w['type']}")
            if r["material"] != w["material"]:
                out.append(f"{gap} material {r['material']!r}, {code} has {w['material']!r}")
    return out


def stack_is_altium_default(got: dict) -> bool:
    """True when every key family holds only the values Altium gives a new layer: nobody chose them, so they may be replaced."""
    d = stack_data()["altium_default"]
    cu, di = round(d["copper_mil"] * 0.0254, 4), round(d["dielectric_mil"] * 0.0254, 4)
    for fam in ("v9", "v8", "cache", "legacy"):
        if not got.get(fam):
            return False
        for r in got[fam]:
            if r["kind"] == "copper":
                if r["copper_mm"] is None or abs(r["copper_mm"] - cu) > STACK_TOL_MM:
                    return False
            elif (r["dielectric_mm"] is None or abs(r["dielectric_mm"] - di) > STACK_TOL_MM or r["er"] is None
                  or abs(r["er"] - d["er"]) > STACK_ER_TOL or r["type"] != d["type"] or r["material"] != d["material"]):
                return False
    return True


def _stack_values(path, text: str, profile: dict) -> dict[str, str]:
    """{key: new value} of every key to write."""
    rec = dict(_pairs(text))
    for key in rec:
        m = re.match(r"(.*?)(COPTHICK|DIELTYPE|DIELCONST|DIELHEIGHT|DIELMATERIAL)$", key)
        if m and not any(re.fullmatch(f, m.group(1)) for f in _STACK_FAMILIES):
            raise StackError(str(path), f"unknown stack key {key}: this file has a stack format the writer does not know")
    layout = _stack_layout(path, rec)
    n = len(profile["copper_mil"])
    if len(layout["legacy"]) != n:
        raise StackError(str(path), f"the board has {len(layout['legacy'])} copper layers, {profile['code']} is a {n} layer stack")

    def mil(mm):
        return f"{round(mm / 0.0254, 4):g}mil"

    def die(p, w):
        return {p + "DIELTYPE": str(w["type"]), p + "DIELCONST": f"{w['er']:.3f}", p + "DIELHEIGHT": mil(w["height_mm"]),
                p + "DIELMATERIAL": w["material"]}

    out: dict[str, str] = {}
    for fam in ("v9", "v8", "cache"):
        for i, p in enumerate(layout[fam]):
            out.update({p + "COPTHICK": f"{profile['copper_mil'][i // 2]:g}mil"} if i % 2 == 0 else die(p, profile["dielectrics"][i // 2]))
    for i, p in enumerate(layout["legacy"]):
        out[p + "COPTHICK"] = f"{profile['copper_mil'][i]:g}mil"
        if i < n - 1:
            out.update(die(p, profile["dielectrics"][i]))
    return out


def _all_streams(path) -> dict[str, bytes]:
    with open_doc(path) as ole:
        return {"/".join(e): ole.openstream(e).read() for e in ole.listdir()}


def set_stack(path, profile: dict) -> int:
    """Write the profile's values into the PcbDoc at `path`, which must be closed in Altium. The work is done on `<path>.stack-tmp`,
    read back in full (only Board6/Data differs, the same keys in the same order, only the intended values changed, every family equal
    to the profile) and only then moved over the file. Returns the number of values changed. Raises StackError (or AltiumReadError),
    with the file byte-identical, on anything unexpected."""
    p = pathlib.Path(path)
    tmp = p.with_name(p.name + ".stack-tmp")
    text = _board6_text(p)
    values = _stack_values(p, text, profile)
    new, changed = text, 0
    for key, value in values.items():
        if any(c in value for c in "|=\r\n\0"):
            raise StackError(str(p), f"a profile value holds a record separator: {value!r}")
        m = re.search(r"(?<![^|\r\n])" + re.escape(key) + r"=([^|\r\n]*)", new)
        if not m:
            raise StackError(str(p), f"the stack key {key} is not in the file")
        changed += m.group(1) != value
        new = new[:m.start(1)] + value + new[m.end(1):]
    body = new.encode("latin-1") + b"\0"
    try:
        shutil.copy2(p, tmp)
        grow_stream(tmp, "Board6/Data", struct.pack("<I", len(body)) + body)
        before, after = _all_streams(p), _all_streams(tmp)
        if before.keys() != after.keys() or any(before[k] != after[k] for k in before if k != "Board6/Data"):
            raise StackError(str(p), "the rewritten file differs outside the board record")
        old_pairs, new_pairs = _pairs(text), _pairs(_board6_text(tmp))
        if [k for k, _ in old_pairs] != [k for k, _ in new_pairs]:
            raise StackError(str(p), "the rewritten board record does not hold the same keys")
        if any(a != b and values.get(k) != b for (k, a), (_, b) in zip(old_pairs, new_pairs)):
            raise StackError(str(p), "the rewritten board record changed a value it should not")
        diffs = stack_diffs(read_stack(tmp), profile)
        if diffs:
            raise StackError(str(p), "the written stack does not read back as the profile: " + "; ".join(diffs[:4]))
        os.replace(tmp, p)
    except OSError as exc:
        raise StackError(str(p), f"the file could not be written ({exc})") from exc
    finally:
        tmp.unlink(missing_ok=True)
    return changed
