"""
Did the outputs really come out? A step that says "Altium wrote 12 files" is only a claim: Altium reported
"Documents Printed: 0" and the schematic PDF was not there, and nothing said so.

verify() looks at the disk after every output step. Every output the OutJob is set to make (its output types) must have
produced a file, every file claimed must exist and not be empty, and for an order with assembly the BOM and the CPL
must be there too. What is missing is named, so the student is told and the step does not read as done.

The CPL that is checked is the one the student uploads, exports/<project>_cpl.csv (never Altium's own Pick Place file):
its rows are compared with the linked PcbDoc and its sha256 is recorded.

    python scripts/outputs_check.py <project>        the check of the last outputs, again, from the disk
"""
import configparser
import collections
import csv
import hashlib
import io
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import store  # noqa: E402

RECORD = "outputs-check.json"

# OutJob output type -> (kind, what the student calls it)
OUTJOB_KINDS = {
    "schematic print": ("pdf", "Schematic PDF"),
    "pdf": ("pdf", "Schematic PDF"),
    "bom_parttype": ("bom", "Bill of materials"),
    "bom": ("bom", "Bill of materials"),
    "gerber": ("gerber", "Gerber files"),
    "nc drill": ("drill", "NC drill files"),
    "pick place": ("cpl", "Pick and place (CPL)"),
}
DEFAULT_KINDS = [("pdf", "Schematic PDF"), ("bom", "Bill of materials"), ("gerber", "Gerber files"), ("drill", "NC drill files")]
LABEL = {"pdf": "Schematic PDF", "bom": "Bill of materials", "gerber": "Gerber files", "drill": "NC drill files",
         "cpl": "Pick and place (CPL)"}


def outjob_kinds(outjob) -> list[tuple[str, str]]:
    """[(kind, label)] of the output types an OutJob file makes, in file order; [] when it cannot be read."""
    if not outjob or not pathlib.Path(outjob).is_file():
        return []
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read(str(outjob), encoding="latin-1")
    except configparser.Error:
        return []
    out = []
    for sec in cp.sections():
        if not sec.startswith("OutputGroup"):
            continue
        for key, val in cp.items(sec):
            if re.fullmatch(r"OutputType\d+", key):
                hit = OUTJOB_KINDS.get(val.strip().lower())
                if hit and hit not in out:
                    out.append(hit)
    return out


# files Altium writes next to the outputs that are not outputs: the Gerber aperture macro library (<project>-macro.APR_LIB, empty
# whenever the apertures are embedded in the RS-274X files, as ours are), the run's status / report logs (E14)
_SIDE_FILE = re.compile(r"\.(?:apr_lib|apr|log|rep|drr|extrep)$|^status report\b", re.I)


def is_side_file(name) -> bool:
    """A file Altium writes beside the outputs that is not one of them (never listed, never checked as empty, never zipped)."""
    return bool(_SIDE_FILE.search(pathlib.PurePath(str(name)).name))


def is_bom_path(path) -> bool:
    """A BOM file by its own name or by its folder, whatever OutJob wrote it (ours: BOM/<project>.csv, a student's:
    Assembly/Bill of Materials-X.xlsx). The one classifier: bridge's BOM fallback and kind_of() both ask it."""
    p = pathlib.PurePath(path)
    low = p.name.lower()
    return (p.parent.name.lower() == "bom" or "bom" in re.split(r"[^a-z]+", low) or "bill of materials" in low
            or "bom_" in low)


def kind_of(name) -> str | None:
    """Which output a file is: pdf, bom, gerber, drill, cpl (by its path and extension), else None. Pass the full path when it is
    known: a file in a BOM/ folder is a BOM whatever it is called."""
    import jlc_upload
    low = pathlib.PurePath(name).name.lower()
    ext = pathlib.PurePath(name).suffix.lower()
    if ext == ".pdf":
        return "pdf"
    if is_bom_path(name):
        return "bom"
    if "pick" in low and "place" in low or "_cpl" in low or low.endswith("cpl.csv") or "centroid" in low:
        return "cpl"
    cls = jlc_upload.classify(name)
    if cls and cls[0] == "drill":
        return "drill"
    if cls:
        return "gerber"
    return None


def upload_cpl(project: str) -> pathlib.Path:
    return store.pdir(project) / "exports" / f"{project}_cpl.csv"


def check_cpl(project: str) -> dict:
    """{file, sha256, problems} of the uploaded CPL, compared with what the linked PcbDoc gives now."""
    path = upload_cpl(project)
    try:
        data = path.read_bytes()
    except OSError:
        return {"file": path.name, "sha256": None, "problems": [f"{path.name} is not there: export the CPL"]}
    res = {"file": path.name, "sha256": hashlib.sha256(data).hexdigest(), "problems": []}
    try:
        import project as project_mod
        from skills import export_cpl
        pcb = project_mod.altium_link(project).get("pcb_file")
        if not pcb or not pathlib.Path(pcb).is_file():
            res["problems"].append(f"{path.name} was not checked: no placed PcbDoc is linked")
            return res
        rows = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
        got = {r["Designator"]: r for r in rows}
        twice = sorted(ref for ref, n in collections.Counter(r["Designator"] for r in rows).items() if n > 1)
        if twice:
            res["problems"].append(f"{path.name} lists {', '.join(twice[:6])}" + (" ..." if len(twice) > 6 else "")
                                   + " more than once: export the CPL again")
        want = {r["Designator"]: r for r in export_cpl.cpl_rows(project, pcb)}
        bad = sorted(ref for ref in set(got) | set(want) if got.get(ref) != want.get(ref))
    except Exception as exc:      # noqa: BLE001 - fail closed: say it was not checked
        res["problems"].append(f"{path.name} was not checked ({type(exc).__name__}: {exc})")
        return res
    if bad:
        res["problems"].append(f"{path.name} differs from the linked PcbDoc for {', '.join(bad[:6])}"
                               + (" ..." if len(bad) > 6 else "") + ": export the CPL again")
    return res


def _check_upload(project: str, res: dict, entry: dict) -> None:
    cpl = check_cpl(project)
    entry["found"] = [cpl["file"]] if cpl["sha256"] else []
    entry["sha256"] = cpl["sha256"]
    if not cpl["sha256"]:
        cpl["problems"] = []                    # already named under "not made"
    res["cpl"] = cpl


def _summary(res: dict) -> None:
    """ok / missing / warnings / message from the parts of a check result."""
    res["missing"] = [e["label"] for e in res["expected"] if not e["found"]]
    warnings = []
    if res["missing"]:
        warnings.append("Not made, although the outputs step ran: " + ", ".join(res["missing"])
                        + ". Open the OutJob in Altium and check that output and its container, then generate again.")
    absent, empty = res["absent"], res["empty"]
    if absent:
        warnings.append("Reported as written but not on the disk: " + ", ".join(absent[:6]) + (" ..." if len(absent) > 6 else ""))
    if empty:
        warnings.append("Written empty: " + ", ".join(empty[:6]) + (" ..." if len(empty) > 6 else "") + ". An empty output cannot be used.")
    problems = (res.get("cpl") or {}).get("problems", [])
    warnings += problems
    res["warnings"] = warnings
    res["ok"] = not (res["missing"] or absent or empty or problems)
    res["message"] = "every expected output is there" if res["ok"] else "; ".join(warnings)


def _has_upload(project: str) -> bool:
    try:
        return upload_cpl(project).is_file()
    except (OSError, ValueError):
        return False


def verify(project: str, files, outjob=None, options: dict | None = None, extra=()) -> dict:
    """Check what the outputs step claims against the disk.
    files: the paths the step says it wrote; outjob: the OutJob that ran (its output types are what is expected; without
    it the standard set is); options: order_options.get() (assembly adds the BOM and the CPL); extra: further files that
    count (the CPL the system exports itself).
    Returns {ok, expected: [{kind, label, found: [names]}], missing: [labels], empty: [names], absent: [names], warnings, message}."""
    options = options or {}
    wanted = list(outjob_kinds(outjob)) or list(DEFAULT_KINDS)
    if options.get("assembly"):
        for k in ("bom", "cpl"):
            if k not in [w[0] for w in wanted]:
                wanted.append((k, LABEL[k]))
    if _has_upload(project) and "cpl" not in [w[0] for w in wanted]:       # it is there to be uploaded: it is checked
        wanted.append(("cpl", LABEL["cpl"]))
    paths = [pathlib.Path(f) for f in list(files or []) + list(extra or []) if not is_side_file(f)]
    absent = sorted({p.name for p in paths if not p.is_file()})
    empty = sorted({p.name for p in paths if p.is_file() and p.stat().st_size == 0})
    good = [p for p in paths if p.is_file() and p.stat().st_size > 0]
    expected = [{"kind": k, "label": label, "found": sorted({p.name for p in good if kind_of(p) == k})} for k, label in wanted]
    res = {"checked": len(paths), "expected": expected, "empty": empty, "absent": absent, "at": store.now()}
    entry = next((e for e in expected if e["kind"] == "cpl"), None)
    try:
        uploads = bool(entry) and store.pdir(project).is_dir() and bool(options.get("assembly") or _has_upload(project))
    except (OSError, ValueError):
        uploads = False
    if uploads:
        _check_upload(project, res, entry)
    _summary(res)
    return res


def refresh_cpl(project: str) -> None:
    """After the CPL was exported again: check that file again inside the last record, so the record is never about an older one."""
    res = _read(project)
    if not res or not _has_upload(project):
        return
    entry = next((e for e in res.get("expected", []) if e.get("kind") == "cpl"), None)
    if entry is None:
        entry = {"kind": "cpl", "label": LABEL["cpl"], "found": []}
        res.setdefault("expected", []).append(entry)
    name = upload_cpl(project).name
    res["absent"] = [n for n in res.get("absent", []) if n != name]
    if upload_cpl(project).stat().st_size:
        res["empty"] = [n for n in res.get("empty", []) if n != name]
    _check_upload(project, res, entry)
    _summary(res)
    save(project, res)


def save(project: str, res: dict) -> None:
    """The newest check, kept for the design report and the page."""
    try:
        store._write_text(store.pdir(project) / RECORD, json.dumps(res, ensure_ascii=False, indent=2))
    except OSError:
        pass


def load(project: str) -> dict | None:
    """The newest check; not ok when the uploaded CPL is no longer the file that was checked."""
    res = _read(project)
    cpl = (res or {}).get("cpl") or {}
    if cpl.get("sha256"):
        try:
            now = hashlib.sha256(upload_cpl(project).read_bytes()).hexdigest()
        except OSError:
            now = None
        if now != cpl["sha256"]:
            msg = f"{cpl['file']} changed after it was checked: export the CPL again"
            res = {**res, "ok": False, "stale": True, "warnings": [msg] + res.get("warnings", []), "message": msg}
    return res


def _read(project: str) -> dict | None:
    try:
        return json.loads((store.pdir(project) / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main(argv=None):
    import oscompat
    import order_options
    oscompat.utf8_stdio()
    args = sys.argv[1:] if argv is None else list(argv)
    project = args[0]
    import jlc_upload
    files = []
    for root in jlc_upload._roots(project):
        files += [str(p) for p in pathlib.Path(root).rglob("*") if p.is_file() and ".advisor-backup" not in p.parts]
    res = verify(project, files, options=order_options.get(project))
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
