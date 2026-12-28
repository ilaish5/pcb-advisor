"""
Export Pick and Place / CPL file for JLCPCB from linked Altium PcbDoc or BOM.

    python scripts/skills/export_cpl.py <project>

Writes projects/<project>/exports/<project>_cpl.csv with columns:
    Designator, Mid X, Mid Y, Layer, Rotation

Positions are relative to the board origin (Board6 ORIGINX/ORIGINY), as Altium writes them; Mid is the centre
of the bounding box of the part's pad copper (rotation applied), never pin 1 or the footprint origin (CPL_RULE).
Parts whose pad centre, footprint origin and 3D body centre differ by more than CPL_FLAG_MM are listed as
production findings in exports/<project>_placement.json and the order manifest. Rotation is the PcbDoc rotation plus the BOM line's CPL rotation offset (`cpl_rotation`, set by the student's
approval after JLC's preview shows the part turned; never set from the package name). Top parts only: a Bottom
part keeps its PcbDoc rotation and is named in the result's warnings (JLC does not document the bottom side).
"""
import collections
import csv
import hashlib
import json
import math
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import oscompat  # noqa: E402
import partlib_land  # noqa: E402
import project as project_mod  # noqa: E402
import workspace  # noqa: E402
from altium.ole import AltiumReadError, open_doc, stream, text_records  # noqa: E402
from altium.pcbdoc import mil_to_mm, read_pcbdoc  # noqa: E402


def board_origin_mm(pcb_path) -> tuple[float, float]:
    """The user origin set in Altium; component and pad coordinates in the file are absolute."""
    try:
        with open_doc(pathlib.Path(pcb_path)) as ole:
            rec = text_records(stream(ole, "Board6/Data"), prefix=0)
    except (AltiumReadError, KeyError, OSError):
        return 0.0, 0.0
    b = rec[0] if rec else {}
    return mil_to_mm(b.get("ORIGINX", "0")), mil_to_mm(b.get("ORIGINY", "0"))


CPL_RULE = ("CPL Mid X / Mid Y is the pad bounding-box centre of each part (the box around all its pad copper), measured from the "
            "board origin; not pin 1 and not the footprint origin. JLC asks for the part's geometric centre and states no "
            "tolerance; reading it as the pad box is our choice.")
CPL_FLAG_MM = 0.25                  # our choice (JLC states none): pad centre, origin and body centre farther apart than this are flagged


def pad_extent(p: dict) -> tuple[float, float, float, float] | None:
    """Axis-aligned box (mm) of a pad's copper, its rotation applied; None for an unplated hole with no copper around it."""
    sx, sy, hole = p.get("sx_mm", 0.0), p.get("sy_mm", 0.0), p.get("hole_mm", 0.0)
    if hole > 0 and not p.get("plated", True) and min(sx, sy) <= hole + 1e-3:          # a bare peg, round or slotted
        return None
    # Altium writes a rounded rectangle as top shape 1 with 9 in the extended block: only a true round pad turns as a circle
    round_pad = p.get("shape") == 1 and p.get("shape_ext") in (None, 0, 1)
    hx, hy = partlib_land.half_extent(sx, sy, math.radians(p.get("rot", 0.0)), round_pad)
    return p["x_mm"] - hx, p["y_mm"] - hy, p["x_mm"] + hx, p["y_mm"] + hy


def pad_centres(doc: dict, pegs: bool = False) -> dict[str, tuple[float, float]]:
    """ref -> centre of the bounding box of its pads (absolute mm). With `pegs`, copperless holes count too (only to flag: the
    CPL point is the copper box)."""
    boxes = collections.defaultdict(list)
    for p in doc.get("pads", []):
        if p.get("ref"):
            e = pad_extent({**p, "plated": True} if pegs else p)
            if e:
                boxes[p["ref"]].append(e)
    return {ref: ((min(e[0] for e in b) + max(e[2] for e in b)) / 2, (min(e[1] for e in b) + max(e[3] for e in b)) / 2)
            for ref, b in boxes.items()}


def _placed(doc: dict):
    """The components the CPL lists: holes and keep-outs (MECH_) are board objects, not parts to place."""
    for c in doc.get("components", []):
        if c.get("ref") and not str(c.get("pattern", "")).startswith("MECH_"):
            yield c


def placement_findings(doc: dict) -> tuple[list[dict], list[str]]:
    """(findings, refs whose 3D body could not be read). A finding is a production (DFM) item: the point in the CPL (pad box
    centre) is more than CPL_FLAG_MM from the footprint origin or the 3D body centre, or the origin from the body centre."""
    if not doc.get("pads"):
        return [], []
    centres, holes_too, out, unread = pad_centres(doc), pad_centres(doc, pegs=True), [], []
    for c in _placed(doc):
        ref = c["ref"]
        pc = centres.get(ref)
        if pc is None:
            out.append({"ref": ref, "class": "production", "stage": "DFM",
                        "text": f"{ref}: no pads, so the CPL holds the footprint origin; check this part in JLC's placement preview"})
            continue
        box = c.get("body_bbox_mm")
        bc = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2) if box else None
        if bc is None:
            unread.append(ref)
        origin = (c.get("x_mm", 0.0), c.get("y_mm", 0.0))
        both = (pc, holes_too.get(ref, pc))                  # a peg outside the copper box moves "the pad centre" for some readers
        from_origin = max(both, key=lambda c: math.dist(c, origin))     # the same point gives the number in the text and in the data
        gaps = {"pad centre to origin": math.dist(from_origin, origin)}
        from_body = pc
        if bc:
            from_body = max(both, key=lambda c: math.dist(c, bc))
            gaps["pad centre to 3D body centre"] = math.dist(from_body, bc)
            gaps["3D body centre to origin"] = math.dist(bc, origin)
        gaps = {k: round(v, 3) for k, v in gaps.items()}        # the text and the data say the same numbers
        if max(gaps.values()) <= CPL_FLAG_MM + 1e-6:
            continue
        words = ", ".join(f"{k} {v:.2f} mm" for k, v in gaps.items() if v > CPL_FLAG_MM)
        if from_origin != pc or from_body != pc:
            words += " (pad centre counted with the peg holes)"
        out.append({"ref": ref, "class": "production", "stage": "DFM",
                    "pad_to_origin_mm": [round(origin[0] - from_origin[0], 3), round(origin[1] - from_origin[1], 3)],
                    "pad_to_body_mm": [round(bc[0] - from_body[0], 3), round(bc[1] - from_body[1], 3)] if bc else None,
                    "gaps_mm": gaps,
                    "worst_mm": max(gaps.values()),
                    "text": f"{ref}: CPL placement point (pad bounding-box centre): {words} (over {CPL_FLAG_MM:g} mm)"
                            + ("" if bc else "; 3D body not read") + "; check this part in JLC's placement preview"})
    return out, unread


def _read_with_bodies(path) -> dict:
    try:
        return read_pcbdoc(path, geometry=True)
    except TypeError:                   # a stand-in reader that takes the path only
        return read_pcbdoc(path)


def placement_file(project: str) -> pathlib.Path:
    return workspace.project_dir(project) / "exports" / f"{project}_placement.json"


def manifest_block(project: str) -> dict | None:
    """What the order manifest says about the CPL: the rule, the file and its sha256 and the flagged parts; None before a CPL
    was exported from a board. `current` is False when the CPL on disk is no longer the one these findings belong to."""
    try:
        rec = json.loads(placement_file(project).read_text(encoding="utf-8"))
        data = (placement_file(project).parent / rec["file"]).read_bytes()
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return {**rec, "current": hashlib.sha256(data).hexdigest() == rec.get("sha256")}


BOTTOM_WARNING = ("{refs}: CPL rotation offset not applied on the bottom side (JLC does not document its direction); "
                  "check these parts in JLC's placement preview and rotate them there")


def rotation_offsets(project: str) -> dict[str, int]:
    """ref -> CPL rotation offset (degrees) of the BOM line that holds it. Only what the student approved."""
    import store
    out = {}
    for l in store.bom_lines(project):
        if l.get("cpl_rotation") not in (None, ""):
            for r in l.get("refs", []):
                out[r] = store.cpl_rotation_value(l["cpl_rotation"])
    return out


def _apply_offsets(rows: list[dict], offsets: dict[str, int], applied: list | None) -> None:
    for row in rows:
        off = offsets.get(row["Designator"])
        if off:
            top = row["Layer"] == "Top"      # bottom: the direction is not documented by JLC, the rotation stays as in the PcbDoc
            if top:
                row["Rotation"] = f"{(float(row['Rotation']) + off) % 360:.1f}"
            if applied is not None:
                applied.append({"ref": row["Designator"], "offset": off, "layer": row["Layer"], "applied": top})


def cpl_rows(project: str, pcb_path: str | pathlib.Path | None = None, applied: list | None = None) -> list[dict]:
    """The rows the CPL file holds: from the PcbDoc when there is one, else a stub per BOM reference.
    The BOM line's CPL rotation offset is added to the PcbDoc rotation; `applied` collects the refs that got one."""
    rows = _raw_rows(project, pcb_path)
    _apply_offsets(rows, rotation_offsets(project), applied)
    return rows


def _raw_rows(project: str, pcb_path: str | pathlib.Path | None = None) -> list[dict]:
    p_pcb = pcb_path or project_mod.altium_link(project).get("pcb_file")
    rows = []
    if p_pcb and pathlib.Path(p_pcb).is_file():
        doc = read_pcbdoc(p_pcb)
        ox, oy = board_origin_mm(p_pcb)
        centres = pad_centres(doc)
        for c in _placed(doc):
            ref = c["ref"]
            layer = "Top" if "top" in str(c.get("layer", "")).lower() else "Bottom"
            x, y = centres.get(ref, (c.get("x_mm", 0.0), c.get("y_mm", 0.0)))
            rows.append({
                "Designator": ref,
                "Mid X": f"{x - ox:.4f}mm",
                "Mid Y": f"{y - oy:.4f}mm",
                "Layer": layer,
                "Rotation": f"{float(c.get('rotation', 0.0)):.1f}",
            })
    else:
        # Fallback if no PcbDoc linked: generate stub from BOM lines
        import store
        lines = store.bom(project, write=False)
        for l in lines:
            if not store.qty(l):
                continue
            for r in l.get("refs", []):
                rows.append({
                    "Designator": r,
                    "Mid X": "0.0000mm",
                    "Mid Y": "0.0000mm",
                    "Layer": "Top",
                    "Rotation": "0.0",
                })
    return rows


def export_cpl(project: str, pcb_path: str | pathlib.Path | None = None) -> dict:
    p_pcb = pcb_path or project_mod.altium_link(project).get("pcb_file")
    from_pcb = str(p_pcb) if p_pcb and pathlib.Path(p_pcb).is_file() else ""
    applied: list = []
    rows = cpl_rows(project, from_pcb or None, applied)

    out_dir = workspace.project_dir(project) / "exports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{project}_cpl.csv"

    with open(out_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        writer.writeheader()
        writer.writerows(rows)
    import lineage
    lineage.note(project, out_file, lambda: [lineage.state_input(project, "cpl", from_pcb),
                                             lineage.file_input("pcb", from_pcb, compare=False) if from_pcb else None],
                 "export_cpl", note="" if from_pcb else "no PcbDoc linked: positions are a stub from the BOM")

    home = workspace.home()
    shown = out_file.relative_to(home).as_posix() if out_file.is_relative_to(home) else str(out_file)
    res = {
        "file": shown,
        "name": out_file.name,
        "count": len(rows),
        "rotation_offsets": [{k: v for k, v in a.items() if k != "applied"} for a in applied if a["applied"]],
        "warnings": [],
    }
    res["stub"] = not from_pcb
    res["rule"] = CPL_RULE
    res["sha256"] = hashlib.sha256(out_file.read_bytes()).hexdigest()
    flags, unread = [], []
    if from_pcb:
        flags, unread = placement_findings(_read_with_bodies(from_pcb))
        record = {"rule": CPL_RULE, "file": out_file.name, "sha256": res["sha256"], "flag_limit_mm": CPL_FLAG_MM,
                  "findings": flags, "body_not_read": unread}
        placement_file(project).write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        lineage.note(project, placement_file(project), lambda: [lineage.file_input("cpl", out_file, compare=False),
                                                                  lineage.file_input("pcb", from_pcb, compare=False)], "export_cpl")
    else:
        placement_file(project).unlink(missing_ok=True)
    res["flags"] = flags
    if flags:
        res["warnings"].append("Check in JLC's placement preview (pad centre, footprint origin and 3D body centre differ by more "
                               f"than {CPL_FLAG_MM:g} mm): " + ", ".join(f["ref"] for f in flags))
    if not from_pcb:                  # all positions are 0: JLC would place every part at the origin
        res["warnings"].append("No placed PcbDoc is linked, so every position in the CPL is 0.0000mm: it is a stub from the BOM and "
                               "must not be sent to JLC. Place the parts in Altium, then export the CPL again.")
    if from_pcb and not rows:         # a linked board with nothing on it: the file holds only its header
        res["warnings"].append("The board has no parts placed yet, so the CPL file is empty. Place the parts, then export the CPL again.")
    bottom = [a["ref"] for a in applied if not a["applied"]]
    if bottom:
        res["warnings"].append(BOTTOM_WARNING.format(refs=", ".join(bottom)))
    for step, run in (("outputs check", _refresh_check), ("order manifest", _refresh_manifest)):
        try:
            run(project)
        except Exception as exc:        # noqa: BLE001 - the CPL is written; say what was not updated
            res["warnings"].append(f"The {step} was not updated with this CPL ({type(exc).__name__}: {exc})")
    return res


def _refresh_check(project: str) -> None:
    import outputs_check
    outputs_check.refresh_cpl(project)


def _refresh_manifest(project: str) -> None:
    import pin_decisions
    pin_decisions.write_manifest(project)


def main(argv=None):
    oscompat.utf8_stdio()
    args = sys.argv[1:] if argv is None else list(argv)
    proj = args[0] if args else "demo"
    res = export_cpl(proj, args[1] if len(args) > 1 else None)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
