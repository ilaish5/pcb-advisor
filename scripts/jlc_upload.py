"""
The JLC check done together with the student, at the end of the design.

The student's JLCPCB account stays theirs: this module never logs in, never sees a password and never uploads. It does
the two things around the upload that need no account.

1. gerber_zip(project)   the zip JLCDFM and the JLC quote page take: the newest Gerber + NC drill set of the linked
                         Altium project, flat, written to projects/<p>/exports/<p>_gerbers.zip. The Altium folder is
                         only read. The result says which files went in, when they were written, and what is missing.
2. pickup(project)       the report the student exported from jlcdfm.com lands in their Downloads folder. This lists
                         that folder by name, opens only the JLCDFM report PDFs that arrived since the last report (or
                         since the zip was made), checks `%PDF-`, and ingests them with scripts/dfm.py.

CLI (through dfm.py, which the agent may run):
    python scripts/dfm.py gerber-zip <project>
    python scripts/dfm.py pickup <project> [--kind pcb|smt|both] [--name FILE]
"""
import datetime as dt
import os
import pathlib
import re
import sys
import time
import zipfile
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dfm  # noqa: E402
import gerber_check  # noqa: E402
from names_text import names_list  # noqa: E402
from outputs_check import is_side_file  # noqa: E402
import project as project_mod  # noqa: E402
import workspace  # noqa: E402

SKIP_DIRS = {"history", "__history", "__previews", ".git", ".venv", "node_modules", "__pycache__"}
MAX_WALK = 20000                      # files looked at in an outputs folder, so a huge tree cannot stall the server
ZIP_LIMIT_MB = 50                     # JLCDFM: "zip/rar format, max 50MB" (shared/reference/jlc/jlcdfm.en.md [D1])
FIRST_WINDOW_H = 24                   # no report and no zip yet: only files that arrived in the last day are new
MAX_PICKUP = 10                       # reports added by one pickup
MAX_REPORT_MB = 100
DRILL_EXT = {".txt", ".drl", ".xln", ".exc"}

# Altium's (Protel) extensions, as shared/reference/jlc/files-and-formats.en.md lists them
_FIXED = {
    ".gtl": ("copper", "Top copper"), ".gbl": ("copper", "Bottom copper"),
    ".gto": ("silk", "Top silkscreen"), ".gbo": ("silk", "Bottom silkscreen"),
    ".gts": ("mask", "Top solder mask"), ".gbs": ("mask", "Bottom solder mask"),
    ".gtp": ("paste", "Top paste"), ".gbp": ("paste", "Bottom paste"),
    ".gko": ("outline", "Board outline"),
}
# what is missing, and how much it matters: (group or exact label, shown name, extension to look for, level, why)
DFM_NAME = re.compile(r"^(?:dfm[ _-]*analysis[ _-]*report.*|.*jlcdfm.*)\.pdf$", re.I)


class UploadError(ValueError):
    """Nothing to build or read; the message says what to do."""


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def classify(name: str) -> tuple[str, str] | None:
    """(group, label) of an Altium output file by its extension, or None: copper, silk, mask, paste, outline, plane, drill."""
    ext = pathlib.PurePath(name).suffix.lower()
    if ext in _FIXED:
        return _FIXED[ext]
    if re.fullmatch(r"\.gm\d+", ext):
        return ("outline", "Board outline")
    if m := re.fullmatch(r"\.g(\d+)", ext):
        return ("copper", f"Inner copper {m.group(1)}")
    if m := re.fullmatch(r"\.gp(\d+)", ext):
        return ("plane", f"Inner plane {m.group(1)}")
    if ext in DRILL_EXT:
        return ("drill", "NC drill")
    return None


def _iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts).isoformat(timespec="seconds")


def _zip_path(project: str) -> pathlib.Path:
    return workspace.project_dir(project) / "exports" / f"{workspace.safe_name(project)}_gerbers.zip"


# ---------------------------------------------------------------- 1. the Gerber zip

def _roots(project: str) -> list[pathlib.Path]:
    """Where the Altium project's fabrication outputs can be: the linked outputs folder, 'Project Outputs for ...' next to
    the project file. Read only, never created."""
    link = project_mod.altium_link(project)
    roots: list[pathlib.Path] = []
    if link.get("outputs_dir"):
        roots.append(pathlib.Path(link["outputs_dir"]))
    if link.get("project_file"):
        prj = pathlib.Path(link["project_file"]).parent
        try:
            roots += sorted(p for p in prj.iterdir() if p.is_dir() and p.name.lower().startswith("project outputs for"))
        except OSError:
            pass
        roots.append(prj / "Outputs")
    out, seen = [], set()
    for r in roots:
        key = os.path.normcase(str(r))
        if key not in seen and r.is_dir():
            seen.add(key)
            out.append(r)
    return out


def _scan_outputs(project: str) -> list[tuple[pathlib.Path, dict[str, dict[str, Any]]]]:
    """[(root, {sub folder ("" = the top level): {files, mtime}})] of every outputs folder that holds files. Read only."""
    per_root: list[tuple[pathlib.Path, dict[str, dict[str, Any]]]] = []
    for root in _roots(project):        # every folder Altium may have written to (a linked one and "Project Outputs for ..."), not just the first
        found: dict[str, dict[str, Any]] = {}
        for dirpath, dirs, names in os.walk(root):
            rel = os.path.relpath(dirpath, root)
            # an outputs folder is shallow: a link to a whole drive must not be walked
            dirs[:] = [] if rel != "." else [d for d in dirs if d.lower() != ".advisor-backup"][:50]
            for n in names[:2000]:
                if is_side_file(n):
                    continue
                try:
                    mt = pathlib.Path(dirpath, n).stat().st_mtime
                except OSError:
                    continue
                f = found.setdefault("" if rel == "." else rel.replace("\\", "/"), {"files": 0, "mtime": 0.0})
                f["files"] += 1
                f["mtime"] = max(f["mtime"], mt)
        if found:
            per_root.append((root, found))
    return per_root


def _folder_key(root: pathlib.Path, sub: str, several: bool) -> str:
    return (f"{root.name}/{sub}" if sub else root.name) if several else sub


def outputs_summary(project: str) -> dict[str, Any]:
    """What the linked Altium project's outputs folder holds now: per sub folder (Gerber, NC Drill, BOM, ...) the file count and the
    newest write time. Read only. {"root": "", "folders": [], "files": 0, "newest": ""} when there is no folder."""
    out: dict[str, Any] = {"root": "", "roots": [], "folders": [], "files": 0, "newest": ""}
    per_root = _scan_outputs(project)
    if not per_root:
        return out
    out["root"], out["roots"] = str(per_root[0][0]), [str(r) for r, _ in per_root]
    folders: dict[str, dict[str, Any]] = {}
    for root, found in per_root:         # with two folders the rows say which one they are in
        for k, v in found.items():
            f = folders.setdefault(_folder_key(root, k, len(per_root) > 1), {"files": 0, "mtime": 0.0})
            f["files"] += v["files"]           # two roots with the same name (D:/fab/Outputs and <project>/Outputs) add up, never overwrite
            f["mtime"] = max(f["mtime"], v["mtime"])
    out["folders"] = [{"folder": k or ".", "files": v["files"], "newest": _iso(v["mtime"])} for k, v in sorted(folders.items())]
    out["files"] = sum(v["files"] for v in folders.values())
    out["newest"] = _iso(max((v["mtime"] for v in folders.values()), default=0)) if folders else ""
    return out


def _folder_dirs(project: str, folder: str) -> list[pathlib.Path]:
    """The directories behind one folder row of outputs_summary, by the row's own name. Only folders the summary lists exist here: the
    client never names a path, only one of those names."""
    per_root = _scan_outputs(project)
    dirs = []
    for root, found in per_root:
        for sub in found:
            if (_folder_key(root, sub, len(per_root) > 1) or ".") == folder:
                dirs.append(root / sub if sub else root)
    return dirs


def outputs_files(project: str, folder: str) -> dict[str, Any]:
    """{folder, files: [{name, size, modified}]} of one folder row of outputs_summary (files only, newest first)."""
    files = []
    for d in _folder_dirs(project, folder):
        try:
            names = sorted(os.listdir(d))[:2000]
        except OSError:
            continue
        for n in names:
            p = d / n
            if is_side_file(n) or not p.is_file():
                continue
            try:
                st = p.stat()
            except OSError:
                continue
            files.append({"name": n, "size": st.st_size, "modified": _iso(st.st_mtime)})
    files.sort(key=lambda f: f["name"].lower())
    return {"folder": folder, "files": files}


def outputs_file(project: str, folder: str, name: str) -> pathlib.Path:
    """The path of one file of an outputs folder row, for the viewer and the download. Raises UploadError unless `name` is a plain file name
    of a file that really is inside that folder (no separators, no '..', no link that leaves it)."""
    if not name or name != pathlib.PurePath(name).name or name in (".", "..") or "\\" in name or "/" in name or "\x00" in name:
        raise UploadError("not a file of this folder")
    for d in _folder_dirs(project, folder):
        p = d / name
        try:
            if p.is_file() and not is_side_file(name) and p.resolve().parent == d.resolve():
                return p
        except OSError:
            continue
    raise UploadError("no such file in this folder")


def _is_excellon(path: pathlib.Path) -> bool:
    try:
        with open(path, "rb") as fh:
            return b"M48" in fh.read(2048)
    except OSError:
        return False


_X2_CMD = re.compile(rb"^[ \t]*%T[FAO][.A-Za-z]", re.M)       # an X2 extended command: %TF.FileFunction*%, %TA.AperFunction*%, %TO.N,...*%
X2_FIX = ("These are Gerber X2 files (they hold %TF/%TA/%TO attribute commands). JLC's Altium guide asks for Gerber Files (RS-274X). "
          "Fix: in Altium open the OutJob, remove the \"Gerber X2 Files\" output under Fabrication Outputs and add \"Gerber Files\" "
          "(RS-274X) to the same Folder Structure container, then press Generate outputs again. An OutJob this app makes already uses "
          "Gerber Files (RS-274X).")


def _is_x2(path: pathlib.Path) -> bool:
    """A real Gerber X2 file: one %TF, %TA or %TO extended command on a line of its own (E2E 20/12 #6). Altium's RS-274X export writes the
    same facts as "G04 #@! TF." comments: a comment is no command, every RS-274X reader skips it, so a file with only those is RS-274X."""
    try:
        with open(path, "rb") as fh:
            body = fh.read(1 << 20)
    except OSError:
        return False
    return bool(_X2_CMD.search(body))


def _walk(roots: list[pathlib.Path]):
    """(path, stat) of every file under the roots, not in a backup or history folder."""
    seen = 0
    for root in roots:
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS]
            for name in files:
                if is_side_file(name):           # Altium's aperture macro file and run reports are no outputs
                    continue
                seen += 1
                if seen > MAX_WALK:
                    return
                p = pathlib.Path(dirpath) / name
                try:
                    yield p, p.stat()
                except OSError:
                    continue


def _stem(p: pathlib.Path) -> str:
    return p.stem.lower()


def find_set(project: str) -> dict[str, Any]:
    """The newest Gerber set and the NC drill files that go with it, in the linked Altium outputs: {gerbers, drills, roots}.
    Each is a list of (path, stat)."""
    roots = _roots(project)
    if not roots:
        raise UploadError("No Altium outputs folder to read. Link the Altium project in Settings, then run the OutJob "
                          "(Generate content) in Altium.")
    gerber: dict[tuple[str, str], list] = {}
    drills: dict[str, list] = {}
    for p, st in _walk(roots):
        c = classify(p.name)
        if not c or st.st_size == 0:
            continue
        if c[0] == "drill":
            if _is_excellon(p):
                drills.setdefault(str(p.parent), []).append((p, st))
        else:
            gerber.setdefault((str(p.parent), _stem(p)), []).append((p, st))
    if not gerber:
        names = ", ".join(r.name for r in roots)
        raise UploadError(f"No Gerber files (.GTL .GBL .GTS ...) under {names}. Run the OutJob in Altium "
                          "(Generate content), then try again.")
    newest = lambda files: max(st.st_mtime for _, st in files)
    (gdir, gstem), gfiles = max(gerber.items(), key=lambda kv: (newest(kv[1]), len(kv[1])))
    # the drill files: the same folder when it has them, else the folder written closest in time to the Gerbers
    pick = None
    if gdir in drills:
        pick = gdir
    elif drills:
        pick = min(drills, key=lambda d: abs(newest(drills[d]) - newest(gfiles)))
    dfiles = drills.get(pick, [])
    same = [(p, st) for p, st in dfiles if _stem(p).startswith(gstem)]
    return {"gerbers": sorted(gfiles, key=lambda x: x[0].name.lower()),
            "drills": sorted(same or dfiles, key=lambda x: x[0].name.lower()), "roots": roots}


EMPTY_SCAN_BYTES = 262144


def _has_draws(data: bytes) -> bool:
    """Whether a Gerber has any coordinate data or D01/D03 operation once its comments and %...% parameter blocks
    (format, apertures) are taken out. A header-only file (Altium's, when nothing was drawn on the layer) has none."""
    text = re.sub(rb"%.*?%", b"", data, flags=re.S)
    text = re.sub(rb"G04[^*]*\*", b"", text)
    return re.search(rb"[XY][-+]?\d|D0[13]\*", text) is not None


def _problems(entries: list[dict]) -> tuple[list[dict], list[str]]:
    """What the set lacks and what looks wrong, from the file list ({name, group, layer})."""
    have = {e["layer"] for e in entries}
    groups = [e["group"] for e in entries]
    missing, warnings = [], []

    def lack(layer, ext, level, why):
        missing.append({"layer": layer, "ext": ext, "level": level, "why": why})

    if "Top copper" not in have:
        lack("Top copper", ".GTL", "problem", "JLC builds the board from the copper layers.")
    if "outline" not in groups:
        lack("Board outline", ".GM1 or .GKO", "problem", "JLC cancels an order without an outline layer.")
    elif all(e.get("empty") for e in entries if e["group"] == "outline"):
        lack("Board outline", ".GM1 or .GKO", "problem",
             "The outline layer has no drawing: draw the board shape on it (Altium: Design » Board Shape » Create "
             "Primitives From Board Shape, on Mechanical 1) and run the outputs again.")
    if "drill" not in groups:
        lack("NC drill", ".TXT (Excellon)", "problem", "JLC cancels an order without a drill file, unless the board has no holes.")
    if "Top solder mask" not in have:
        lack("Top solder mask", ".GTS", "problem", "A missing mask layer covers the whole board in mask.")
    if "Bottom copper" not in have:
        lack("Bottom copper", ".GBL", "note", "Only a one-layer board has none.")
    elif "Bottom solder mask" not in have:
        lack("Bottom solder mask", ".GBS", "problem", "A missing mask layer covers the whole board in mask.")
    for layer, ext in (("Top silkscreen", ".GTO"), ("Bottom silkscreen", ".GBO")):
        if layer not in have and (layer.startswith("Top") or "Bottom copper" in have):
            lack(layer, ext, "note", "The board will carry no printing on that side.")
    outlines = [e["name"] for e in entries if e["group"] == "outline"]
    if len(outlines) > 1:
        warnings.append(f"{len(outlines)} outline layers ({', '.join(outlines)}): keep one, JLC may take the wrong one.")
    if "plane" in groups:
        warnings.append("Inner plane layers (.GP1): JLC's site does not look for them. Check the inner layers in JLCDFM.")
    return missing, warnings


def board_facts(pcb) -> dict[str, Any] | None:
    """What the output files must show of the PcbDoc: {"plated": [hole mm...], "unplated": [...], "box": (w, h) mm or None,
    "copper": layer count or None}. None when the file cannot be read (the content check is then skipped)."""
    try:
        from altium import pcbdoc
        import preview_pcb
        doc = pcbdoc.read_pcbdoc(pcb)
        plated = [v["hole_mm"] for v in doc.get("vias") or [] if (v.get("hole_mm") or 0) > 0]
        unplated = []
        for p in doc.get("drilled_pads") or []:
            if (p.get("hole_mm") or 0) > 0:
                (plated if p.get("plated") else unplated).append(p["hole_mm"])
        poly = preview_pcb.get_board_outline(pcb)
        box = (max(x for x, _ in poly) - min(x for x, _ in poly), max(y for _, y in poly) - min(y for _, y in poly)) if poly else None
        return {"plated": plated, "unplated": unplated, "box": box, "copper": pcbdoc.copper_layer_count(pcb)}
    except Exception:
        return None


def content_problems(z: zipfile.ZipFile, entries: list[dict], facts: dict[str, Any], skipped: list[str] | None = None) -> list[dict]:
    """The produced files against the PcbDoc (gerber_check): holes, outline size, copper layer count. Entries like _problems' `missing`."""
    out = []

    def add(layer, ext, msgs):
        out.extend({"layer": layer, "ext": ext, "level": "problem", "why": m} for m in msgs)

    def read(name):
        with z.open(name) as fh:
            data = fh.read(gerber_check.MAX_BYTES + 1)
        return None if len(data) > gerber_check.MAX_BYTES else data.decode("latin-1")

    drills, drill_ok = [], True
    for e in entries:
        if e["group"] == "drill":
            text = read(e["name"])
            d = gerber_check.parse_excellon(text) if text is not None else None
            if d is None:
                drill_ok = False                                  # one drill file unread: no comparison of a partial count
                if skipped is not None:
                    skipped.append(f"drill files not checked: {e['name']} "
                                   + ("is too large to read" if text is None else "is not an Excellon file"))
            else:
                drills.append(d)
    if drill_ok:
        add("NC drill", ".TXT (Excellon)", gerber_check.drill_problems(drills, facts))
    extents = []
    for e in entries:
        if e["group"] == "outline" and not e.get("empty") and (text := read(e["name"])) is not None \
                and (ex := gerber_check.parse_gerber_extent(text)):
            extents.append(ex)
    add("Board outline", ".GM1 or .GKO", gerber_check.outline_problems(extents, facts.get("box")))
    copper = [e["name"] for e in entries if e["group"] in ("copper", "plane")]
    probs, notes = gerber_check.copper_problems(copper, facts.get("copper"))
    add("Copper layers", ".GTL .GBL .G1 ...", probs)
    out.extend({"layer": "Bottom copper", "ext": ".GBL", "level": "note", "why": m} for m in notes)
    return out


def geometry_problems(z: zipfile.ZipFile, entries: list[dict], skipped: list[str], pcb=None) -> list[dict]:
    """Mask web, copper to NPTH and copper to routed edge (gerber_geometry), read from the zip's own files. Entries like content_problems'."""
    import gerber_geometry
    files: dict[str, list[str]] = {"mask": [], "copper": [], "outline": [], "npth": []}
    mask_sides: list[int | None] = []
    for e in entries:
        grp = e["group"]
        if grp not in ("mask", "copper", "outline", "drill") or e.get("empty"):
            continue
        with z.open(e["name"]) as fh:
            data = fh.read(gerber_check.MAX_BYTES * 8 + 1)
        if len(data) > gerber_check.MAX_BYTES * 8:
            skipped.append(f"{e['name']} is too large to read for the geometry check")
            continue
        text = data.decode("latin-1")
        if grp == "drill":
            d = gerber_check.parse_excellon(text)
            named_npth = bool(re.search(r"non[-_ ]?plated|npth", e["name"], re.I))      # a file Altium names NonPlated, with no TYPE comment inside
            if d is not None and (d["plated"] is False or (d["plated"] is None and named_npth)):
                files["npth"].append(text)
        else:
            files[grp].append(text)
            if grp == "mask":
                mask_sides.append(1 if e["name"].lower().endswith(".gts") else 32 if e["name"].lower().endswith(".gbs") else None)
    board = None
    if pcb:
        try:
            from altium.pcbdoc import read_pcbdoc
            doc = read_pcbdoc(str(pcb), geometry=True)
            from altium import pcbdoc
            b6 = dict(pcbdoc._pairs(pcbdoc._board6_text(pcb)))
            board = {"vias": doc.get("vias") or [], "pads": doc.get("pads") or [], "mask_sides": mask_sides,
                     "origin": (pcbdoc.mil_to_mm(b6.get("ORIGINX") or "0mil"), pcbdoc.mil_to_mm(b6.get("ORIGINY") or "0mil"))}
        except Exception:       # noqa: BLE001 - without the PcbDoc the pair and the bare vias are "not determined"
            skipped.append("the PcbDoc could not be read: vias are not told apart from pads in the mask check")
    msgs, skip = gerber_geometry.problems(files, board)
    skipped += skip
    layer = {"mask web": ("Top/bottom solder mask", ".GTS .GBS"), "non-plated": ("NC drill", ".TXT"), "routed": ("Board outline", ".GM1 or .GKO"),
             "bare via": ("Top/bottom solder mask", ".GTS .GBS")}
    out = []
    for m in msgs:
        key = "mask web" if "mask web" in m else "bare via" if "bare via" in m else "non-plated" if "non-plated" in m else "routed"
        out.append({"layer": layer[key][0], "ext": layer[key][1], "level": "geometry", "why": m})
    return out


_FACTS: dict[tuple, Any] = {}


def _facts_cached(pcb) -> dict[str, Any] | None:
    try:
        key = (str(pcb), pathlib.Path(pcb).stat().st_mtime_ns)
    except OSError:
        return None
    if key not in _FACTS:
        if len(_FACTS) > 8:
            _FACTS.clear()
        _FACTS[key] = board_facts(pcb)
    return _FACTS[key]


def _describe(path: pathlib.Path, pcb=None) -> dict[str, Any]:
    """The zip as it is on disk: its files by layer, when they were written, what is missing. With the linked PcbDoc the files'
    content is compared with it (holes, outline, copper layers); an unreadable PcbDoc skips that, with a note."""
    with zipfile.ZipFile(path) as z:
        entries = []
        for i in z.infolist():
            c = classify(i.filename)
            when = dt.datetime(*i.date_time).isoformat(timespec="seconds")
            entries.append({"name": i.filename, "group": c[0] if c else "other", "layer": c[1] if c else "Other",
                            "bytes": i.file_size, "modified": when})
            if c and c[0] == "outline":
                with z.open(i) as fh:
                    entries[-1]["empty"] = not _has_draws(fh.read(EMPTY_SCAN_BYTES))
        missing, warnings = _problems(entries)
        geo_skipped: list[str] = []
        try:                       # R2/W37: mask webs, copper to NPTH and copper to the routed edge, from the files alone
            missing += geometry_problems(z, entries, geo_skipped, pcb)
        except (OSError, zipfile.BadZipFile, ValueError, KeyError):
            geo_skipped.append("the output files could not be read for the geometry check")
        facts = _facts_cached(pcb) if pcb else None
        check = {"checked": False, "note": "no PcbDoc linked" if not pcb else "the PcbDoc could not be read"}
        if facts:
            try:
                skipped: list[str] = []
                found = content_problems(z, entries, facts, skipped)
                if any(m["layer"] == "Bottom copper" for m in found):
                    missing = [m for m in missing if m["layer"] != "Bottom copper"]     # the content note says it better
                missing += found
                check = {"checked": not skipped, "note": "; ".join(skipped)}
            except (OSError, zipfile.BadZipFile, ValueError):
                check["note"] = "the output files could not be read for the content check"
    size = path.stat().st_size
    if size > ZIP_LIMIT_MB * 1024 * 1024:
        warnings.append(f"The zip is {size / 1048576:.0f} MB; JLCDFM takes up to {ZIP_LIMIT_MB} MB.")
    exports = path.parent
    name = workspace.safe_name(path.name[: -len("_gerbers.zip")])
    assembly = {"bom": f"{name}_BOM_jlc.csv", "cpl": f"{name}_cpl.csv"}
    assembly = {k: (v if (exports / v).is_file() else None) for k, v in assembly.items()}
    if geo_skipped:
        check["geometry_not_checked"] = geo_skipped
    return {
        "exists": True, "zip": path.name, "bytes": size, "built": _iso(path.stat().st_mtime),
        "generated": max((e["modified"] for e in entries), default=None), "files": entries,
        "complete": not any(m["level"] == "problem" for m in missing), "missing": missing, "warnings": warnings,
        "assembly": assembly, "content_check": check,
    }


def zip_info(project: str) -> dict[str, Any]:
    """What gerber_zip made last time, or {"exists": False}."""
    path = _zip_path(project)
    if not path.is_file():
        return {"exists": False, "zip": path.name}
    try:
        import lineage
        info = _describe(path, lineage.linked_pcb(project))
    except (zipfile.BadZipFile, OSError):
        return {"exists": False, "zip": path.name}
    import store
    single = store.single_pin_nets(project)
    if single:          # an older zip of a design gerber_zip refuses today is never "Done" (live 16/12)
        info["missing"].insert(0, {"layer": "Connections", "ext": path.name, "level": "problem", "why": "Do not send this zip: " + _single_pin_words(single)
                                   + " Connect the other end of each, or mark the pin as NC when it is meant to stay open, then make the zip again."})
        info["complete"] = False
    if zip_stale(project, path) or zip_stale(project):
        info["missing"].insert(0, {"layer": "Out of date", "ext": path.name, "level": "problem", "why": ZIP_STALE_WHY})
        info["complete"] = False
        info["stale"] = True
    return info


def _single_pin_words(single):
    named = [f"{n} (only {pin})" for n, pin in list(single.items())[:4]]
    return (f"{len(single)} {'net' if len(single) == 1 else 'nets'} of the design {'has' if len(single) == 1 else 'have'} only one connected pin: "
            f"{', '.join(named)}{f' and {len(single) - 4} more' if len(single) > 4 else ''}.")


def gerber_zip(project: str) -> dict[str, Any]:
    """Build projects/<p>/exports/<p>_gerbers.zip from the newest Gerber + NC drill set in the linked Altium outputs.
    Raises UploadError when there is nothing to read. The set is written even when layers are missing: `missing` says which.
    Refused (UploadError, nothing written) while a net of the design has only one connected pin: the board would be made without that
    connection (live 16/12: a flash and an IMU whose SPI pins were marked NC went to the zip)."""
    import store
    single = store.single_pin_nets(project)
    if single:
        raise UploadError("The JLC zip was not made: " + _single_pin_words(single) + " "
                          "The board would be made without those connections. Connect the other end of each on the Schematic page "
                          "(or ask the agent to), or mark the pin as NC when it is meant to stay open, then make the zip again.")
    found = find_set(project)
    files, seen = [], set()
    for p, st in found["gerbers"] + found["drills"]:
        if p.name.lower() in seen:
            continue                                                  # two files of one name cannot sit in a flat zip
        seen.add(p.name.lower())
        files.append((p, st))
    out = _zip_path(project)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for p, _ in files:
            z.write(p, arcname=p.name)                                # flat: JLC wants no folder inside the archive
    os.replace(tmp, out)
    import lineage
    res = _describe(out, lineage.linked_pcb(project))
    newest = max(st.st_mtime for _, st in files)
    stale = [p.name for p, st in files if newest - st.st_mtime > 3600 and classify(p.name)[0] != "drill"]
    if stale:
        res["warnings"].append(f"{', '.join(stale)} written more than an hour before the rest: an old export? Generate the outputs again.")
    if found["drills"] and abs(max(st.st_mtime for _, st in found["drills"]) - max(st.st_mtime for _, st in found["gerbers"])) > 3600:
        res["warnings"].append("The drill files were written more than an hour apart from the Gerbers: generate both again.")
    if any(_is_x2(p) for p, _ in found["gerbers"]):
        res["warnings"].append(X2_FIX)
    res["source"] = str(found["gerbers"][0][0].parent)
    if found["drills"] and found["drills"][0][0].parent != found["gerbers"][0][0].parent:
        res["drill_source"] = str(found["drills"][0][0].parent)
    res["built_now"] = True
    try:
        from altium import bridge
        design = bridge.design_problems(project)
    except Exception:                                    # the zip is still made; this only adds a warning
        design = []
    if design:
        res["warnings"].append(f"The board does not match the design ({len(design)} problem(s)): " + names_list(design, 5, " | ") + ". These Gerbers would be made without those connections.")
    import lineage
    pcb = lineage.linked_pcb(project)
    rec = lineage.note(project, out, lambda: [lineage.file_input("drill" if classify(p.name)[0] == "drill" else "gerber", p)
                                              for p, _ in files] + ([lineage.file_input("pcb", pcb)] if pcb else []),
                       "gerber_zip", source=res["source"])
    early = lineage.check(project, rec)["reasons"] if rec else []
    res["warnings"] += [w[0].upper() + w[1:] + ": generate the outputs in Altium again." for w in early if "saved after" in w]
    try:
        import pin_decisions
        pin_decisions.write_manifest(project)            # the accepted risks travel with the zip, beside it
    except Exception:       # noqa: BLE001 - the zip is made; the manifest is its companion
        pass
    try:
        import order_note
        order_note.write(project)                        # W35/W36: the order note, read from the files, beside the zip
    except Exception as exc:       # noqa: BLE001
        res["warnings"].append(f"The order note could not be written: {exc}")
    return res


def order_zip_path(project: str) -> pathlib.Path:
    return workspace.project_dir(project) / "exports" / f"{workspace.safe_name(project)}_jlc_order.zip"


ZIP_SLACK_S = 5.0       # the BOM and CPL are written a moment before the zip that holds them


_NEWEST = {}            # project -> (when asked, newest Gerber/drill time): one walk of the outputs folder serves one state build


def _gerbers_newest(project: str) -> float:
    hit = _NEWEST.get(project)
    if hit and time.monotonic() - hit[0] < 2.0:
        return hit[1]
    try:
        found = find_set(project)
        newest = max((st.st_mtime for _, st in found["gerbers"] + found["drills"]), default=0.0)
    except Exception:       # noqa: BLE001 - no outputs to read
        newest = 0.0
    _NEWEST[project] = (time.monotonic(), newest)
    return newest


def _sources_newest(project: str, with_csv: bool = True) -> float:
    """When the newest file a JLC zip is made from was written: the Gerber + drill set in the Altium outputs, and (the order zip) the BOM
    and CPL csv."""
    newest = _gerbers_newest(project)
    if not with_csv:
        return newest
    ex = workspace.project_dir(project) / "exports"
    name = workspace.safe_name(project)
    for f in (ex / f"{name}_BOM_jlc.csv", ex / f"{name}_cpl.csv"):
        if f.is_file():
            newest = max(newest, f.stat().st_mtime)
    return newest


def zip_stale(project: str, path: pathlib.Path | None = None, with_csv: bool | None = None) -> bool:
    """True when the zip (the order zip by default) is older than a file it is made from (live 21/12: new outputs from Altium, and the
    zip of the earlier ones still read "1 h ago" with no mark). A zip that does not exist is not stale: it is missing."""
    path = path or order_zip_path(project)
    if not path.is_file():
        return False
    if with_csv is None:            # the Gerber zip holds only the Gerbers and the drill files; the order zip also the BOM and CPL
        with_csv = path.name == order_zip_path(project).name
    return _sources_newest(project, with_csv) > path.stat().st_mtime + ZIP_SLACK_S


ZIP_STALE_WHY = ("Files it is made from (the Gerbers, the drill file, the BOM or the pick and place file) are newer than this zip. "
                 "Make the zip again before you upload it or run DFM.")


def order_package(project: str) -> dict[str, Any]:
    """ONE zip for JLC: the Gerbers and the NC drill (flat, as in the Gerber zip), the JLC BOM csv and the CPL csv. Builds the Gerber zip first
    (same gate, same checks), then adds the assembly files that exist; says in `missing_assembly` which of them did not. Generic: no part is named."""
    res = gerber_zip(project)
    src = _zip_path(project)
    exports = src.parent
    name = workspace.safe_name(project)
    extra = [(f"{name}_BOM_jlc.csv", "BOM"), (f"{name}_cpl.csv", "CPL")]
    out = order_zip_path(project)
    tmp = out.with_name(out.name + ".part")
    added, missing, stale = [], [], []
    try:
        import lineage
        recs = lineage.latest(project)
    except Exception:       # noqa: BLE001 - freshness unknown: the files are zipped, said nowhere as stale
        lineage, recs = None, {}
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for i in zin.infolist():
            z.writestr(i.filename, zin.read(i.filename))
        for fname, what in extra:
            f = exports / fname
            if f.is_file():
                z.write(f, arcname=fname)
                added.append(fname)
                try:        # a file the export failed to renew is old: it is zipped, but the page says it is not the current design
                    rec = recs.get(lineage._key(project, f)) if lineage else None
                    if lineage and (not rec or lineage.check(project, rec)["status"] != "fresh"):     # no lineage record: not known to be current
                        stale.append(what)
                except Exception:       # noqa: BLE001
                    pass
            else:
                missing.append(what)
    os.replace(tmp, out)
    res["order_zip"] = out.name
    res["order_zip_files"] = [e["name"] for e in res.get("files", [])] + added
    res["missing_assembly"] = missing
    res["stale_assembly"] = stale
    for what in stale:
        res.setdefault("warnings", []).append(f"The {what} in the zip is older than the design: it was not made again. Make it again, then make the zip.")
    try:        # JLC cannot match a line with an empty LCSC Part #: the zip says so (the same lines as the BOM csv, export_bom.table)
        from skills import export_bom
        needs = export_bom.table(project, "jlc")["needs_lcsc"]
    except Exception:       # noqa: BLE001
        needs = []
    res["needs_lcsc"] = needs
    if needs:
        res.setdefault("warnings", []).append(f"{len(needs)} BOM line(s) have no LCSC Part # in the zip: {names_list(needs, 8)}. JLC cannot match them to a part.")
    return res


# ---------------------------------------------------------------- 2. the report in Downloads

def downloads_dir() -> pathlib.Path:
    """Where the browser saves. One resolver for the whole system: workspace.downloads_dir()."""
    return workspace.downloads_dir()


def _arrived(st: os.stat_result) -> float:
    """When the file came to this folder. The creation time on Windows, so a browser that stamps the server's
    Last-Modified date on a download does not make a new file look old."""
    return max(st.st_mtime, getattr(st, "st_birthtime", st.st_ctime))


def _other_projects(project: str) -> list[str]:
    """The names of the other projects of the workspace."""
    try:
        return sorted(d.name for d in workspace.projects_dir().iterdir()
                      if d.is_dir() and d.name != project and not d.name.startswith((".", "_")))
    except OSError:
        return []


def _belongs_elsewhere(project: str, fname: str, others: list[str]) -> str | None:
    """The other project a report file name points to ("DFM analysis report_<other>_gerbers.pdf"), when it names no
    word of this project: a report of a neighbour board must not land in this one."""
    low = fname.lower()
    mine = project.lower() in low
    for o in others:
        if len(o) >= 3 and o.lower() in low and not mine and o.lower() not in project.lower():
            return o
    return None


def since(project: str) -> dt.datetime:
    """A report is new when it arrived after this: the newest report of the project, or the zip made for it, whichever is
    later; with neither, the last day."""
    marks = [t for t in (dfm.last_ingest_at(project),) if t]
    z = _zip_path(project)
    if z.is_file():
        marks.append(dt.datetime.fromtimestamp(z.stat().st_mtime))
    return max(marks) if marks else dt.datetime.now() - dt.timedelta(hours=FIRST_WINDOW_H)


def pickup(project: str, kind: str | None = None, name: str | None = None, downloads: str | pathlib.Path | None = None) -> dict[str, Any]:
    """Add the JLCDFM reports that are new in the Downloads folder to the project.

    Only the folder listing and the matching PDFs are read: a file is opened when its name is a JLCDFM report name, it
    arrived after since(project) (or it is `name`), and it starts with `%PDF-`. A report whose header does not say what it
    covers is not added: it comes back under `pending` until `kind` ('pcb', 'smt' or 'both') or the student says.
    Returns {ok, folder, folder_exists, since, found, pending, skipped, older, older_files}."""
    if kind is not None and kind not in dfm.KINDS:
        raise ValueError(f"kind must be one of {', '.join(dfm.KINDS)}")
    if name is not None and (pathlib.PurePath(name).name != name or not DFM_NAME.match(name)):
        raise ValueError("name must be the file name of a JLCDFM report in the Downloads folder")
    folder = pathlib.Path(downloads) if downloads else downloads_dir()
    cutoff = since(project)
    res: dict[str, Any] = {"ok": True, "folder": str(folder), "folder_exists": folder.is_dir(), "since": cutoff.isoformat(timespec="seconds"),
                           "found": [], "pending": [], "skipped": [], "older": 0}
    if not res["folder_exists"]:
        res["ok"] = False
        return res
    cands, older = [], []
    try:
        with os.scandir(folder) as it:
            for e in it:
                if not DFM_NAME.match(e.name) or (name is not None and e.name != name):
                    continue
                try:
                    if not e.is_file():
                        continue
                    st = e.stat()
                except OSError:
                    continue
                at = dt.datetime.fromtimestamp(_arrived(st))
                if name is None and at < cutoff:
                    res["older"] += 1
                    older.append({"name": e.name, "bytes": st.st_size, "arrived": at.isoformat(timespec="seconds")})
                    continue
                cands.append((at, e.path, e.name, st.st_size))
    except OSError as exc:
        res["ok"], res["error"] = False, f"could not list {folder}: {exc}"
        return res
    # the names of the older ones (newest first): the student can still pick one with `name`
    res["older_files"] = sorted(older, key=lambda o: o["arrived"], reverse=True)[:5]
    known = dfm.ingested_hashes(project)
    others = _other_projects(project)
    for at, path, fname, size in sorted(cands)[:MAX_PICKUP]:
        item = {"name": fname, "bytes": size, "arrived": at.isoformat(timespec="seconds")}
        if name is None and (other := _belongs_elsewhere(project, fname, others)):
            res["skipped"].append({**item, "reason": f"named for the project {other}, not this one (add it by name to take it anyway)"})
            continue
        if size > MAX_REPORT_MB * 1024 * 1024:
            res["skipped"].append({**item, "reason": f"larger than {MAX_REPORT_MB} MB"})
            continue
        try:
            raw = pathlib.Path(path).read_bytes()
        except OSError as exc:
            res["skipped"].append({**item, "reason": f"could not be read: {exc}"})
            continue
        if not raw.startswith(b"%PDF-"):
            res["skipped"].append({**item, "reason": "not a PDF (empty or still downloading?)"})
            continue
        sha = dfm.pdf_sha256(raw)
        if sha in known:
            res["skipped"].append({**item, "reason": "already added", "stem": known[sha]})
            continue
        if name is None and (other := next((o for o in others if sha in dfm.ingested_hashes(o)), None)):
            res["skipped"].append({**item, "reason": f"already added to the project {other} (add it by name to take it anyway)"})
            continue
        try:
            r = dfm.ingest_pdf(raw, project, name=fname, kind=kind or "auto", source="downloads")
        except dfm.KindUnknown as exc:
            res["pending"].append({**item, "reason": str(exc)})
            continue
        except Exception as exc:                                       # a PDF of another kind, or a damaged one
            res["skipped"].append({**item, "reason": f"could not be read as a JLCDFM report: {exc}"})
            continue
        known[sha] = r["stem"]
        res["found"].append({**item, "stem": r["stem"], "kind": r["kind"], "slices": r["slices"],
                             "kind_from": "you" if kind else "the report header"})
    return res
