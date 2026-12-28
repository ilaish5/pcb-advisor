"""Helpers of the room tests (lane `room`): a hand-made arrangement is judged with the placer's OWN geometry (the same footprint_box,
rot_box, label rectangle, _hit gap and inside-outline test the placer uses) and its distances with the functions that write the warnings
(layout.decap_distance_warnings, layout.crystal_loads/role_near_findings). No second geometry lives here."""

from altium import layout

MIL = layout.MIL


def doc_of(places, parts, fps):
    """The saved-board dict (what read_pcbdoc gives) of a list of places [{ref, x, y, rot}]."""
    byref = {p["ref"]: p for p in parts}
    doc = {"components": [], "pads": [], "tracks": [], "vias": []}
    for pl in places:
        part = byref[pl["ref"]]
        fpd = fps[part["footprint"]]
        nets = {str(p["num"]): p["net"] for p in part["pins"]}
        names = {str(p["num"]): p.get("name", "") for p in part["pins"]}
        doc["components"].append({"ref": pl["ref"], "pattern": part["footprint"], "x_mm": pl["x"], "y_mm": pl["y"], "rotation": pl["rot"],
                                  "body_bbox_mm": None, "outline_bbox_mm": None})
        for q in fpd["pads"]:
            rx, ry = layout.rot_point(q["x"] * MIL, q["y"] * MIL, pl["rot"])
            w, h = q["xsize"] * MIL, q["ysize"] * MIL
            if int(pl["rot"]) % 180 == 90:
                w, h = h, w
            net = nets.get(q["name"], "")
            doc["pads"].append({"ref": pl["ref"], "name": q["name"], "pin_name": names.get(q["name"], ""),
                                "x_mm": round(pl["x"] + rx, 4), "y_mm": round(pl["y"] + ry, 4), "sx_mm": w, "sy_mm": h, "rot": 0,
                                "net": "" if net.upper() in ("NC", "N/C") else net, "layer": 1})
    return doc


def boxes_of(places, parts, fps):
    """{ref: part box} as the placer counts it (footprint box with the courtyard margin, turned and moved)."""
    byref = {p["ref"]: p for p in parts}
    out = {}
    for pl in places:
        fpd = fps[byref[pl["ref"]]["footprint"]]
        out[pl["ref"]] = layout._moved(layout.rot_box(layout.footprint_box(fpd), pl["rot"]), pl["x"], pl["y"])
    return out


def label_rect_of(pl, box):
    """The designator box of a place as the plan states it (its centre)."""
    w, h = layout.label_size(pl["ref"])
    lx, ly = pl["label"]
    return [lx - w / 2, ly - h / 2, lx + w / 2, ly + h / 2]


def problems(places, parts, fps, outline, gap=None, only=None, near=None, near_gap=0.0):
    """Overlaps (designator boxes included, `gap` apart as in the placer) and parts or designators outside the outline (EDGE_MM; a
    connector may touch the edge). Every place needs a "label" [x, y]. `only` limits the report to pairs/parts naming one of these refs. `near` = ref of the IC whose courtyard parts beside its
    pins may stand `near_gap` from, designators included (the placer's ic_gap: min(GAP_MM, max(IC_GAP_MM, clearance - 2 * COURT_MM)))."""
    gap = layout.GAP_MM if gap is None else gap
    boxes = boxes_of(places, parts, fps)
    items = []
    for pl in places:
        items.append((pl["ref"], "part", boxes[pl["ref"]]))
        items.append((pl["ref"], "label", label_rect_of(pl, boxes[pl["ref"]])))
    out = []
    for i, (ra, ka, a) in enumerate(items):
        if not layout.is_connector(ra) and not layout._inside(a, outline, layout.EDGE_MM):
            if only is None or ra in only:
                out.append(f"{ra} {ka} outside the outline")
        for rb, kb, b in items[i + 1:]:
            if ra == rb:
                continue
            if only is not None and ra not in only and rb not in only:
                continue
            g = near_gap if (near and ((ra == near and ka == "part") or (rb == near and kb == "part"))) else gap
            if layout._hit(a, b, g):
                out.append(f"{ra} {ka} touches {rb} {kb}")
    return out


def decap_texts(places, parts, fps):
    """The decoupling distance warnings of the arrangement (the function that writes them)."""
    return layout.decap_distance_warnings(doc_of(places, parts, fps), parts)


def load_findings(places, parts, fps):
    """The role-near findings (load caps beyond the crystal, role caps) of the arrangement, by the function that writes them."""
    doc = doc_of(places, parts, fps)
    at = {(p["ref"], str(p["name"])): (p["x_mm"], p["y_mm"]) for p in doc["pads"]}
    return [f["text"] for f in layout.role_near_findings(parts, lambda r, n: at.get((r, str(n))))]


def free_spots(ref, anchor, places, parts, fps, outline, test, near=None, near_gap=0.0, half=3.0, step=0.5):
    """Hand lattice search with every other part fixed: the places of `ref` within `half` mm of `anchor` (x, y) on a `step` mm lattice,
    four turns and the four designator sides, that are legal by problems() (the placer's geometry) and for which test(places) is true
    (the function that writes the warning, see decap_texts / load_findings). Returns [(x, y, rot, side)]."""
    part = next(p for p in parts if p["ref"] == ref)
    out = []
    n = int(half / step)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            x, y = round(anchor[0] + i * step, 4), round(anchor[1] + j * step, 4)
            for rot in (0, 90, 180, 270):
                box = layout._moved(layout.rot_box(layout.footprint_box(fps[part["footprint"]]), rot), x, y)
                for side in ("top", "bottom", "left", "right"):
                    lab = layout._label_rect(box, ref, side)
                    moved = [dict(p, x=x, y=y, rot=rot, label=[(lab[0] + lab[2]) / 2, (lab[1] + lab[3]) / 2]) if p["ref"] == ref else p
                             for p in places]
                    if problems(moved, parts, fps, outline, only={ref}, near=near, near_gap=near_gap):
                        continue
                    if test(moved):
                        out.append((x, y, rot, side))
                    break                       # the first designator side that fits, as the placer takes it
    return out


def pad_xy_of(places, parts, fps, ref, name):
    d = doc_of(places, parts, fps)
    p = next(p for p in d["pads"] if p["ref"] == ref and p["name"] == str(name))
    return p["x_mm"], p["y_mm"]
