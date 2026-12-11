"""Plan inputs (parts, footprints, outline) built from a saved PcbDoc, the way bridge.place_on gets them from the netlist and the
library: parts with pin nets, footprints with pad geometry relative to the part origin (mils). Generic: any PcbDoc."""
import math
import pathlib

from altium.pcbdoc import read_pcbdoc

MIL = 0.0254


def inputs_of(pcbdoc):
    doc = read_pcbdoc(pathlib.Path(pcbdoc), geometry=True)
    comps = {c["ref"]: c for c in doc["components"]}
    by_ref = {}
    for p in doc["pads"]:
        by_ref.setdefault(p["ref"], []).append(p)
    parts, fps = [], {}
    for ref in sorted(comps):
        c = comps[ref]
        rot = float(c.get("rotation") or 0.0)
        pins, fpads = [], []
        for p in by_ref.get(ref, []):
            dx, dy = p["x_mm"] - c["x_mm"], p["y_mm"] - c["y_mm"]
            a = math.radians(-rot)
            ux, uy = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
            w, h = p["sx_mm"], p["sy_mm"]
            if int(round(rot)) % 180 == 90:
                w, h = h, w
            fpads.append({"name": p["name"], "x": ux / MIL, "y": uy / MIL, "xsize": w / MIL, "ysize": h / MIL, "layer": 1})
            pins.append({"num": p["name"], "net": p.get("net") or ""})
        fps.setdefault(c["pattern"], {"name": c["pattern"], "pads": fpads})
        parts.append({"ref": ref, "footprint": c["pattern"], "value": "", "pins": pins})
    return parts, fps, doc


def outline_of(doc, margin=3.0):
    xs = [p["x_mm"] for p in doc["pads"]]
    ys = [p["y_mm"] for p in doc["pads"]]
    return [min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin]


def doc_of_plan(parts, fps, plan):
    """The saved-board dict of a plan (components + pads at absolute positions), generic for any fps."""
    from altium import layout
    byref = {p["ref"]: p for p in parts}
    doc = {"components": [], "pads": [], "tracks": [], "vias": []}
    for pl in plan["places"]:
        part = byref.get(pl["ref"])
        if part is None or pl["footprint"] not in fps:
            continue
        nets = {str(p["num"]): p["net"] for p in part["pins"]}
        doc["components"].append({"ref": pl["ref"], "pattern": pl["footprint"], "x_mm": pl["x"], "y_mm": pl["y"], "rotation": pl["rot"],
                                  "body_bbox_mm": None, "outline_bbox_mm": None})
        for q in fps[pl["footprint"]]["pads"]:
            rx, ry = layout.rot_point(q["x"] * MIL, q["y"] * MIL, pl["rot"])
            w, h = q["xsize"] * MIL, q["ysize"] * MIL
            if int(pl["rot"]) % 180 == 90:
                w, h = h, w
            doc["pads"].append({"ref": pl["ref"], "name": q["name"], "pin_name": "", "x_mm": round(pl["x"] + rx, 4),
                                "y_mm": round(pl["y"] + ry, 4), "sx_mm": w, "sy_mm": h, "rot": 0, "net": nets.get(q["name"], ""), "layer": 1})
    return doc


def previous_of(doc, parts):
    """(records, poses) exactly as bridge._previous_board derives them from a saved board."""
    from altium import layout
    want = {p["ref"] for p in parts if layout.is_ic_ref(p["ref"])}
    poses = {c["ref"]: (c["x_mm"], c["y_mm"], int(round(c.get("rotation") or 0)) % 360) for c in doc["components"] if c["ref"] in want}
    return layout.constraint_records(doc, parts), poses
