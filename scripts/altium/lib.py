"""Read-only readers for Altium library files (text is Windows ANSI, cp1252: an en-dash or a curly quote reads back as written): SchLib (symbols) and PcbLib (footprints with their 3D bodies).

What the library builder (bridge.build_library) checks after Altium has written the files: the files are read back
here, not trusted from Altium's log. Units: schematic coordinates are returned in mils, PCB coordinates in mils.

Locked .PcbLib temp-copy fallback and 31-char storage lookup ported in part from
altium-mcp (MIT): server/pcblib_file.py (commit c0f86da).
"""
import contextlib
import os
import pathlib
import re
import shutil
import struct
import tempfile

from .ole import AltiumReadError, kv, open_doc, stream
from .schdoc import _num, _points

PIN_TYPES = {0: "Input", 1: "IO", 2: "Output", 3: "OpenCollector", 4: "Passive", 5: "HiZ", 6: "OpenEmitter", 7: "Power"}
MIL = 10000.0            # PCB internal unit per mil


def _pascal(blob, i):
    n = blob[i]
    return blob[i + 1:i + 1 + n].decode("cp1252", "replace"), i + 1 + n


def _records(blob):
    """[(flag, bytes)] of a SchLib component's Data stream (flag 1 = a binary record, a pin)."""
    out, i = [], 0
    while i + 4 <= len(blob):
        n = struct.unpack("<I", blob[i:i + 4])[0]
        flag, n = n >> 24, n & 0xFFFFFF
        out.append((flag, blob[i + 4:i + 4 + n]))
        i += 4 + n
    return out


def _binary_pin(body):
    """A binary pin record (RECORD 2): see the Altium file format notes; None if it is not one."""
    if len(body) < 24 or struct.unpack("<i", body[:4])[0] != 2:
        return None
    owner = struct.unpack("<h", body[5:7])[0]
    i = 12                                  # past: type(4) unknown(1) owner(2) display mode(1) 4 symbol bytes
    _, i = _pascal(body, i)                 # description
    formal, electrical, conglomerate = body[i], body[i + 1], body[i + 2]
    length, x, y = struct.unpack("<hhh", body[i + 3:i + 9])
    i += 13                                 # + colour (4)
    name, i = _pascal(body, i)
    number, i = _pascal(body, i)
    return {"number": number, "name": name, "electrical": PIN_TYPES.get(electrical, str(electrical)),
            "x": x * 10, "y": y * 10, "length": length * 10, "orientation": conglomerate & 3,
            "conglomerate": conglomerate, "show_name": bool(conglomerate & 0x08), "show_number": bool(conglomerate & 0x10),
            "part_id": owner, "formal": formal}


def symbol_graphics(text, pins):
    """(body, joined) of a symbol from its text records (a list of kv dicts). body: (x0, y0, x1, y1) in mils, the box of its
    drawing (rectangles, polylines, polygons; the pins are not in it), or None when it has none. joined: [[pin number, ...]] groups
    of pins whose bases a drawn straight line connects (a 4-pad tactile switch: A-B on one rail, C-D on the other), the symbol
    saying those pads are one terminal. Only a line from one pin base to another counts, and only for symbols of 4 to 8 passive
    pins (a diode or fuse drawn as a line between its two pins is not one terminal) (the box outline of an IC may touch pin bases and means nothing)."""
    xs, ys, segs = [], [], []
    for r in text:
        rec = r.get("RECORD")
        if rec == "14":
            for kx, ky in (("LOCATION.X", "LOCATION.Y"), ("CORNER.X", "CORNER.Y")):
                xs.append(_num(r, kx) * 10)
                ys.append(_num(r, ky) * 10)
        elif rec in ("6", "7"):
            pts = [(x * 10, y * 10) for x, y in _points(r)]
            xs += [q[0] for q in pts]
            ys += [q[1] for q in pts]
            if rec == "6" and len(pts) == 2:
                segs.append(pts)
    body = (min(xs), min(ys), max(xs), max(ys)) if xs else None
    if body is None and not segs:
        return body, None                  # no drawing could be read: nothing is known about joined pads (None, not [])
    joined = []
    if 4 <= len(pins) <= 8 and all(str(p.get("electrical")) == "Passive" for p in pins):
        at = {}
        for p in pins:
            at.setdefault((p["x"], p["y"]), []).append(str(p["number"]))
        for a, b in segs:
            ka = next((k for k in at if abs(k[0] - a[0]) <= 10 and abs(k[1] - a[1]) <= 10), None)
            kb = next((k for k in at if abs(k[0] - b[0]) <= 10 and abs(k[1] - b[1]) <= 10), None)
            if ka and kb and ka != kb and len(at[ka]) == 1 and len(at[kb]) == 1:
                g = sorted(at[ka] + at[kb])
                if g not in joined:
                    joined.append(g)
        count = {}
        for g in joined:
            for n in g:
                count[n] = count.get(n, 0) + 1
        joined = [g for g in joined if all(count[n] == 1 for n in g)]      # disjoint pairs only: a 2-pin part is never "joined"
    return body, joined


def stacked_pins(pins):
    """[[pin number, ...]] groups of 2 or more pins of one symbol part that sit at one location: Altium connects those by itself, so
    they are one terminal on evidence (the only 'one terminal' a draw may claim)."""
    at = {}
    for p in pins:
        at.setdefault((p.get("part_id"), p["x"], p["y"]), []).append(str(p["number"]))
    return [sorted(v) for v in at.values() if len(v) > 1]


def read_schlib(path):
    """{"file", "symbols": [{name, description, designator, comment, params, pins, footprints, pinned_paths}]}"""
    p = pathlib.Path(path)
    symbols = []
    with open_doc(p) as ole:
        for entry in ole.listdir(streams=True, storages=False):
            if len(entry) != 2 or entry[1] != "Data":
                continue
            recs = _records(stream(ole, "/".join(entry)))
            text = [(i, kv(b.rstrip(b"\0").decode("cp1252", "replace"))) for i, (f, b) in enumerate(recs) if not f]
            comp = next((r for _, r in text if r.get("RECORD") == "1"), None)
            if comp is None:
                continue
            pins = [pn for f, b in recs if f and (pn := _binary_pin(b))]
            pins += [{"number": r.get("DESIGNATOR", ""), "name": r.get("NAME", ""), "electrical": PIN_TYPES.get(int(r.get("ELECTRICAL", "0")), "?"),
                      "x": int(r.get("LOCATION.X", "0")) * 10, "y": int(r.get("LOCATION.Y", "0")) * 10,
                      "length": int(r.get("PINLENGTH", "0")) * 10, "orientation": int(r.get("PINCONGLOMERATE", "0")) & 3,
                      "conglomerate": int(r.get("PINCONGLOMERATE", "0")), "show_name": bool(int(r.get("PINCONGLOMERATE", "0")) & 8),
                      "show_number": bool(int(r.get("PINCONGLOMERATE", "0")) & 16), "part_id": int(r.get("OWNERPARTID", "1"))}
                     for _, r in text if r.get("RECORD") == "2"]
            params = {r["NAME"]: r.get("TEXT", "") for _, r in text if r.get("RECORD") == "41" and r.get("NAME")}
            des = next((r.get("TEXT", "") for _, r in text if r.get("RECORD") == "34"), "")
            impls = [r for _, r in text if r.get("RECORD") == "45" and r.get("MODELTYPE", "").upper() == "PCBLIB"]
            body, joined = symbol_graphics([r for _, r in text], pins)
            symbols.append({
                "name": comp.get("LIBREFERENCE", entry[0]),
                "body": body, "joined": joined, "stacked": stacked_pins(pins),
                "description": comp.get("COMPONENTDESCRIPTION", ""),
                "designator": des,
                "comment": params.get("Comment", ""),
                "params": params,
                "pins": pins,
                "footprints": [r.get("MODELNAME", "") for r in impls],
                "pinned_paths": [r["MODELDATAFILE0"] for r in impls if r.get("MODELDATAFILE0")],
                "graphics": sum(1 for _, r in text if r.get("RECORD") in ("3", "4", "5", "6", "7", "8", "10", "11", "12", "13", "14")),
            })
    return {"file": str(p), "symbols": sorted(symbols, key=lambda s: s["name"])}


def _blocks(d, i, n):
    out = []
    for _ in range(n):
        size = struct.unpack("<I", d[i:i + 4])[0] & 0xFFFFFF
        out.append(d[i + 4:i + 4 + size])
        i += 4 + size
    return out, i


def _footprint_objects(d):
    """Walk a footprint's Data stream: {"pads", "tracks", "arcs", "regions", "texts", "fills", "vias", "bodies"}."""
    res = {"pads": [], "tracks": 0, "arcs": 0, "regions": 0, "texts": 0, "fills": 0, "vias": 0, "bodies": [], "layers": {},
           "extent": {}, "mech_layers": {}}
    ext = res["extent"]            # {"silk" | "mech" | "body": [x0, y0, x1, y1] in mils, relative to the footprint origin}
    per_layer = res["mech_layers"]   # {mechanical layer code: [x0, y0, x1, y1] mil}: the same boxes one layer at a time (a stray outline is told apart)

    def grow(kind, x, y, layer=None):
        for box in ((ext.setdefault(kind, [x, y, x, y]),) if layer is None or kind != "mech"
                    else (ext.setdefault(kind, [x, y, x, y]), per_layer.setdefault(layer, [x, y, x, y]))):
            box[0], box[1], box[2], box[3] = min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)

    def layer_kind(layer):
        return "silk" if layer in (33, 34) else "mech" if 57 <= layer <= 72 else None

    n = struct.unpack("<I", d[:4])[0]
    i = 4 + n
    while i < len(d):
        kind = d[i]
        i += 1
        if kind == 2:                                   # pad: name, 0, "|&|0", 0, geometry, size and shape
            (name, _, _, _, geo, _), i = _blocks(d, i, 6)
            pad = {"name": name[1:1 + name[0]].decode("cp1252", "replace") if name else "", "layer": geo[0]}
            if len(geo) >= 60:
                x, y, xs, ys = struct.unpack("<iiii", geo[13:29])
                pad.update({"x": x / MIL, "y": y / MIL, "xsize": xs / MIL, "ysize": ys / MIL,
                            "hole": struct.unpack("<i", geo[45:49])[0] / MIL,
                            "rotation": round(struct.unpack("<d", geo[52:60])[0], 3)})
                if len(geo) > 60:
                    pad["plated"] = bool(geo[60])
                if len(geo) > 101:                      # paste mask expansion (mil) and its mode: 2 = set on the pad
                    pad["paste_expansion"] = struct.unpack("<i", geo[86:90])[0] / MIL
                    pad["paste_mode"] = geo[101]
            res["pads"].append(pad)
        elif kind in (1, 3, 4, 6, 11, 12):
            (blk,), i = _blocks(d, i, 1)
            if kind in (1, 4, 6, 11) and blk:
                res["layers"][blk[0]] = res["layers"].get(blk[0], 0) + 1
            if kind == 4:
                res["tracks"] += 1
                if len(blk) >= 33 and layer_kind(blk[0]):
                    x1, y1, x2, y2 = struct.unpack("<4i", blk[13:29])
                    for x, y in ((x1, y1), (x2, y2)):
                        grow(layer_kind(blk[0]), x / MIL, y / MIL, blk[0])
            elif kind == 1:
                res["arcs"] += 1
                if len(blk) >= 41 and layer_kind(blk[0]):
                    cx, cy, r = struct.unpack("<3i", blk[13:25])
                    for x, y in ((cx - r, cy - r), (cx + r, cy + r)):          # the full circle: never smaller than the arc
                        grow(layer_kind(blk[0]), x / MIL, y / MIL, blk[0])
            elif kind == 11:
                res["regions"] += 1
            elif kind == 6:
                res["fills"] += 1
            elif kind == 3:
                res["vias"] += 1
            else:
                text = blk.decode("cp1252", "replace")
                props = kv(text[text.find("|"):].split("\0")[0] if "|" in text else "")
                end = blk.find(b"\0", max(blk.find(b"|"), 0))
                if blk.find(b"|") >= 0 and end > 0 and end + 5 <= len(blk):       # the body outline: count, then (x, y) doubles, 1/10000 mil
                    cnt = struct.unpack("<I", blk[end + 1:end + 5])[0]
                    if 0 < cnt < 1000 and end + 5 + 16 * cnt <= len(blk):
                        for k in range(cnt):
                            bx, by = struct.unpack("<2d", blk[end + 5 + 16 * k:end + 21 + 16 * k])
                            grow("body", bx / MIL, by / MIL)
                res["bodies"].append({"model": props.get("MODEL.NAME", ""), "id": props.get("MODELID", ""),
                                      "standoff": props.get("STANDOFFHEIGHT", ""), "height": props.get("OVERALLHEIGHT", ""),
                                      "rot": [props.get("MODEL.3D.ROTX", ""), props.get("MODEL.3D.ROTY", ""), props.get("MODEL.3D.ROTZ", "")],
                                      "dz": props.get("MODEL.3D.DZ", "")})
        elif kind == 5:                                  # text: properties block + the string block
            _, i = _blocks(d, i, 2)
            res["texts"] += 1
        else:
            raise AltiumReadError("<pcblib>", f"unknown object type {kind} in a footprint")
    return res


@contextlib.contextmanager
def _open_pcblib(path):
    """Open a .PcbLib OLE container for reading. Altium may hold it open with a lock;
    if direct open fails, read a temporary copy and always delete the temp copy in
    finally.

    Ported in part from altium-mcp (MIT): server/pcblib_file.py (commit c0f86da).
    """
    p = pathlib.Path(path)
    if not p.is_file():
        raise AltiumReadError(str(p), "not read: file not found")
    temp = None
    stack = contextlib.ExitStack()
    try:
        try:
            ole = stack.enter_context(open_doc(p))
        except (OSError, AltiumReadError) as direct_exc:
            if isinstance(direct_exc, AltiumReadError) and direct_exc.reason == "not an OLE compound document":
                raise
            fd, temp = tempfile.mkstemp(suffix=".PcbLib")
            os.close(fd)
            try:
                shutil.copyfile(str(p), temp)
            except OSError as copy_exc:
                raise AltiumReadError(
                    str(p), f"not read (locked or unreadable): {copy_exc}"
                ) from copy_exc
            try:
                ole = stack.enter_context(open_doc(temp))
            except (OSError, AltiumReadError) as temp_exc:
                raise AltiumReadError(
                    str(p), f"not read via temp copy: {temp_exc}"
                ) from temp_exc
            ole._altium_path = str(p)
        yield ole
    finally:
        stack.close()
        if temp:
            try:
                os.remove(temp)
            except OSError:
                pass


def _parse_params(blob: bytes) -> dict[str, str]:
    """Parse a footprint Parameters stream (4-byte length-prefixed or raw |KEY=VAL| text)."""
    if len(blob) >= 4:
        n = struct.unpack("<I", blob[:4])[0] & 0xFFFFFF
        if 0 < n <= len(blob) - 4 and b"=" in blob[4:4 + n]:
            blob = blob[4:4 + n]
    return kv(blob.rstrip(b"\x00").decode("cp1252", "replace"))


def _storage_order(storages: list[str], wanted_upper: set[str]) -> list[str]:
    """Order top-level PcbLib storage names so 31-char truncated matches for
    wanted_upper are checked first, followed by the remaining storages (the
    PATTERN parameter inside Parameters decides the true match).

    Ported from altium-mcp (MIT): server/pcblib_file.py (commit c0f86da).
    """
    likely = [
        name for name in storages
        if any(w.startswith(name.upper()) or w[:31] == name.upper() for w in wanted_upper)
    ]
    likely_set = set(likely)
    return likely + [name for name in storages if name not in likely_set]


def read_pcblib(path, footprints=None):
    """{"file", "footprints": [{name, description, pads, tracks, ..., bodies}], "models": [name]}

    When `footprints` is given (an iterable of footprint names), looks them up via
    31-char storage name matching first and verifies the full PATTERN parameter
    (stopping once all requested footprints are found).
    """
    p = pathlib.Path(path)
    wanted = {str(name).upper() for name in footprints} if footprints is not None else None
    fps, models = [], []
    seen_patterns: set[str] = set()
    with _open_pcblib(p) as ole:
        param_storages = [
            entry[0]
            for entry in ole.listdir(streams=True, storages=False)
            if len(entry) == 2 and entry[1] == "Parameters"
        ]
        ordered = _storage_order(param_storages, wanted) if wanted is not None else param_storages
        for storage_name in ordered:
            if wanted is not None and len(seen_patterns) == len(wanted):
                break
            par = _parse_params(stream(ole, f"{storage_name}/Parameters"))
            if "PATTERN" not in par:
                continue
            pat_upper = par["PATTERN"].upper()
            if wanted is not None:
                if pat_upper not in wanted or pat_upper in seen_patterns:
                    continue
                seen_patterns.add(pat_upper)
            data = stream(ole, f"{storage_name}/Data") if ole.exists(f"{storage_name}/Data") else b""
            try:
                objs = _footprint_objects(data) if data else {}
            except (struct.error, IndexError, AltiumReadError) as exc:
                raise AltiumReadError(str(p), f"footprint {par['PATTERN']} could not be read: {exc}") from exc
            fps.append({"name": par["PATTERN"], "description": par.get("DESCRIPTION", ""), **objs})
        if ole.exists("Library/Models/Data"):
            blob = stream(ole, "Library/Models/Data")
            i = 0
            while i + 4 <= len(blob):
                n = struct.unpack("<I", blob[i:i + 4])[0] & 0xFFFFFF
                m = re.search(r"\|NAME=([^|\0]*)", blob[i + 4:i + 4 + n].decode("cp1252", "replace"))
                models.append(m.group(1) if m else "")
                i += 4 + n
    return {"file": str(p), "footprints": sorted(fps, key=lambda f: f["name"]), "models": models}


def find_footprint(path, name: str):
    """Look up a single footprint by full name (case-insensitive) in a .PcbLib,
    using the locked-file temp-copy fallback and 31-char storage name lookup.
    Returns the footprint dict or None when absent."""
    res = read_pcblib(path, footprints=[name])
    return res["footprints"][0] if res["footprints"] else None
