"""
The model: the project's logs -> one dict the UI and the agent both read.

Nothing here decides anything. store.py folds the logs; this file puts the
pieces side by side (idea, BOM, sheets, library, sources, conversations).
"""
import datetime as dt
import hashlib
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project as project_mod  # noqa: E402
import session as session_mod  # noqa: E402
import sources                 # noqa: E402
import store                   # noqa: E402
import workspace               # noqa: E402

CITE = re.compile(r"\{\{src:([^|}]+)(?:\|([^}]*))?\}\}")
REF = re.compile(r"\{\{ref:([^}]+)\}\}")


def project_dir(name=None):
    return workspace.project_dir(name)


load_jsonl = store.read_jsonl
load_idea = store.load_idea
load_idea_working = store.load_idea_working


def save_idea(project, idea):
    return store.save_idea(project, idea)


def list_projects():
    return project_mod.list_all()


def create_project(name):
    return project_mod.create(name)


# ---------------------------------------------------------------- sources

def _size(n):
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def _kind(name):
    return (pathlib.Path(name).suffix.lstrip(".") or "file").upper()


def _chat_with_cites(project, sess):
    """The conversation, each agent record with citations carrying `cites` (background.py): {"state": "checking"}
    while the check runs, then {"state": "done", "items": {"file|locator": {"status", "reason"}}}."""
    import background
    chat = session_mod.load_chat(project, sess)
    backfill_check_chips(project, chat)
    drop_stale_ref_warnings(project, chat)
    for m in chat:
        c = background.cites_for(project, sess, m)
        if c:
            m["cites"] = c
    return chat


_REF_WARNING = re.compile(r"^bom\.check: WARNING: (?:(.+?) named in the reply but in no BOM line|the reply says these are set, but no BOM line or waiting card holds them: (.+)$)")


def drop_stale_ref_warnings(project, chat):
    """C30: "C16, C17 named in the reply but in no BOM line" (and "the reply says these are set, but ...: C2 = C15850") is true when the turn
    ends; once BOM lines or cards waiting hold those designators (and codes) it is not. The stored record is kept; what is served names only
    the ones still missing, and none means no warning."""
    marks = [(m, a) for m in chat if isinstance(m, dict) for a in m.get("applied") or [] if isinstance(a, str) and _REF_WARNING.match(a)]
    if not marks:
        return chat
    try:
        held, codes = store.held_supply(project)
    except Exception:          # noqa: BLE001 - the chat is served as stored
        return chat

    def missing(item):
        ref, _, code = item.partition(" = ")
        return ref not in held if not code else code.upper() not in codes.get(ref, set())
    for m, a in marks:
        g = _REF_WARNING.match(a)
        body = g.group(1) or g.group(2)
        named = [r.strip() for r in body.split(",") if r.strip()]
        left = [r for r in named if missing(r)]
        new = "" if not left else a if left == named else a.replace(body, ", ".join(left), 1)
        m["applied"] = [x for x in (new if x == a else x for x in m["applied"]) if x]
        if isinstance(m.get("warned"), dict) and a in m["warned"]:
            w = m["warned"].pop(a)
            if new:
                m["warned"][new] = w.replace(body, ", ".join(left), 1)
    return chat


_CHECK_CACHE = {}          # project -> (stamp of its turn logs, {message ts: the check chips of that turn's recorded calls})


def _turn_check_chips(project):
    """{ts: check chips} from the turn log: what each engine turn RAN (the recorded calls), read once per change of the log files."""
    import agent
    base = store.pdir(project)
    files = [base / "turns-log.1.jsonl", base / "turns-log.jsonl"]
    stamp = tuple((f.stat().st_mtime_ns, f.stat().st_size) if f.exists() else None for f in files)
    hit = _CHECK_CACHE.get(project)
    if hit and hit[0] == stamp:
        return hit[1]
    out = {}
    for f in files:
        for t in store.read_jsonl(f):
            if isinstance(t, dict) and t.get("ts") and isinstance(t.get("calls"), list):
                chips = agent._check_chips_from_calls({"calls": t["calls"]})
                if chips:
                    out[t["ts"]] = chips
    _CHECK_CACHE[project] = (stamp, out)
    return out


def backfill_check_chips(project, chat):
    """R2/W22: an agent message stored before the chips carried the `check` flag (or by an engine with no step stream) is given the check chips of its own
    turn, read from the turn log by the message's timestamp: the chat's "a check ran" never depends on when the message was written. A chip the message
    already has for the script is kept as it is; only the missing ones are added."""
    try:
        by_ts = _turn_check_chips(project)
    except Exception:
        return chat
    for m in chat:
        try:
            if not isinstance(m, dict) or m.get("role") != "agent" or m.get("ts") not in by_ts:
                continue
            have = {str(t.get("script") or "").lower() for t in m.get("tools") or [] if isinstance(t, dict) and t.get("check")}
            # only a real check run (script + check flag) is backfilled; a skip chip ("it checked nothing") has neither and is never added as a check
            add = [c for c in by_ts[m["ts"]] if isinstance(c, dict) and c.get("check") and c.get("script") and str(c["script"]).lower() not in have]
            if add:
                m["tools"] = list(m.get("tools") or []) + add
        except Exception:       # noqa: BLE001 - one malformed chip must never take the whole state page down
            continue
    return chat


def citations(project):
    """{source name: [where it was cited]} from chats and proposals."""
    out = {}
    for row in session_mod.list_all(project):
        for m in session_mod.load_chat(project, row["id"]):
            for name, loc in CITE.findall(m.get("text", "")):
                out.setdefault(name.strip(), []).append((loc or "").strip())
    for p in store.proposals(project):
        for name in p.get("sources", []):
            out.setdefault(name, []).append("proposal " + p["line"])
    return out


def _host(url):
    parts = (url or "").split("/")
    return parts[2] if len(parts) > 2 else ""


def _used_for(used):
    return f"{len(used)} citation{'s' if len(used) != 1 else ''}" + (f" · {used[0]}" if used[0] else "") if used else "—"


def reference_sources(cites):
    """The general reference library (shared/reference/) as source rows: scope shared, read-only, named by the path
    relative to that folder ('jlc/pcb-capabilities.en.md'), which is how a citation names them."""
    rows = []
    for name, path in sources.reference_files().items():
        # a PDF of the library sits beside the .md files that hold its text
        text = path.suffix.lower() == ".md" or any(path.parent.glob("*.md"))
        rows.append({
            "name": name, "scope": "shared", "kind": _kind(name), "present": True, "size": _size(path.stat().st_size),
            "origin": "Reference library", "url": None, "sha256": sources.file_sha256(path)[:8], "text": text,
            "used_for": _used_for(cites.get(name, [])),
        })
    return rows


def list_sources(project):
    """Shared library + shared reference + project sources. A document is a file with a .json sidecar
    (url, sha256, bytes); a sidecar alone still lists, flagged as not present."""
    cites = citations(project)
    rows = []
    for scope, d in (("shared", workspace.datasheets_dir()), ("project", project_dir(project) / "sources")):
        if not d.exists():
            continue
        names = {}
        for f in d.iterdir():
            if f.name.startswith(".") or f.suffix == ".txt":
                continue
            base = f.name
            if f.suffix == ".json" and pathlib.Path(f.name[:-5]).suffix:
                base = f.name[:-5]          # a sidecar: name.pdf.json -> name.pdf
            names[base] = True
        for name in sorted(names):
            path = d / name
            meta_path = d / (name + ".json")
            meta = {}
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except ValueError:
                    meta = {}
            present = path.exists() and path.is_file()
            sha = meta.get("sha256") or (hashlib.sha256(path.read_bytes()).hexdigest() if present and path.stat().st_size < 50_000_000 else "")
            used = cites.get(name, [])
            rows.append({
                "name": name, "scope": scope, "kind": _kind(name), "present": present,
                "size": _size(path.stat().st_size) if present else (_size(meta["bytes"]) if meta.get("bytes") else "—"),
                "origin": meta.get("origin") or _host(meta.get("url")) or "uploaded",
                "url": meta.get("url"), "sha256": sha[:8] if sha else "—",
                "text": (d / (name + ".txt")).exists() or (path.suffix in (".md", ".txt") and present),
                "text_state": sources.text_state(path) if present else "not_read",
                "used_for": _used_for(used),
            })
    # shared datasheets, then the shared reference library, then the project's own documents
    return ([r for r in rows if r["scope"] == "shared"] + reference_sources(cites)
            + [r for r in rows if r["scope"] == "project"])


# ---------------------------------------------------------------- anchors, sheets

def anchors(project=None):
    """Everything a conversation can be anchored to: a refdes or a sheet id."""
    out = {}
    for line in store.bom_lines(project):
        for ref in line.get("refs", []):
            out[ref] = {"kind": "part", "label": ref, "line": line["key"]}
    for sid in store.sheet_ids(project):
        out[sid] = {"kind": "sheet", "label": f"Sheet {sid}"}
    return out


def altium_ok(project):
    """{op: time of the newest altium-log entry that ended well} for the three steps whose note the page keeps (a record with an error,
    problems, a restore or failed nets is not a success), and "draw_sheets": [{ts, sheets: [file stems]}] of the good draws, so a
    note about some sheets is dropped only by a draw that drew those sheets. The page drops a failure note once the step has succeeded.
    A draw followed by a "draw-skipped" record missed a planned sheet: it is not a success."""
    out, draws = {}, []
    try:
        records = store.read_jsonl(store.pdir(project) / "altium-log.jsonl")
        partial, last = set(), None
        for i, r in enumerate(records):
            if r.get("op") == "draw-schematic":
                last = i
            elif r.get("op") == "draw-skipped" and r.get("after_draw") and last is not None:
                partial.add(last)
        for i, r in enumerate(records):
            if i in partial:
                continue
            if r.get("op") in ("draw-schematic", "place-pcb", "route-pcb") and store.log_ok(r) and r.get("ts"):
                out[r["op"]] = r["ts"]
                if r["op"] == "draw-schematic":
                    ids = [str(k) for k in (r.get("sheet_docs") or {})]      # sheet ids, so a draw on Main.SchDoc clears sheet 01's note
                    draws.append({"ts": r["ts"], "sheets": ids + [pathlib.Path(str(x).replace("\\", "/")).stem for x in r.get("sheets") or []]})
    except Exception:
        pass
    out["draw_sheets"] = draws[-20:]
    return out


def sheets(project):
    out = []
    old = set(store.redraw_needed(project))
    for sid in store.sheet_ids(project):
        s = store.load_sheet(project, sid)
        out.append({"id": sid, "title": s.get("title", ""), **({"redraw_needed": True} if sid in old else {}),
                    "sections": s.get("sections", []),
                    "parts": {p["ref"]: {"section": p.get("section"),
                                         "nets": store.nets_of(project, p["ref"])}
                              for p in s.get("parts", [])}})
    link = project_mod.altium_link(project)
    if link.get("project_file"):
        pf = pathlib.Path(link["project_file"])
        if pf.is_file():
            try:
                from altium.prjpcb import read_prjpcb
                prj_info = read_prjpcb(pf)
                drawn_on = {v.lower() for v in store.sheet_docs(project).values()}      # files that hold a plan sheet (Main.SchDoc)
                for s in prj_info.get("sheets", []):
                    s_name = pathlib.Path(s.replace("\\", "/")).name
                    s_stem = pathlib.Path(s.replace("\\", "/")).stem
                    if s_name.lower() in drawn_on:
                        continue
                    if not any(x["id"] in (s_name, s_stem) or s_stem.startswith(x["id"] + " ") for x in out if not x.get("altium")):      # plan "02" is file "02 RP2040.SchDoc"
                        out.append({"id": s_stem, "title": s_stem, "sections": [], "parts": {}, "altium": True, "file": s_name})
            except Exception:
                pass
    return out


def part_context(project, ref):
    """What the agent knows about one part. Built here, so any agent gets the same card."""
    line = next((l for l in store.bom(project, write=False) if ref in l.get("refs", [])), None)
    if not line:
        return None
    where = []
    for sid in store.sheet_ids(project):
        sheet = store.load_sheet(project, sid)
        titles = {s["id"]: s.get("title", "") for s in sheet.get("sections", [])}
        for p in sheet.get("parts", []):
            if p["ref"] == ref:
                where.append({"sheet": sid, "block": p.get("section"), "title": titles.get(p.get("section"), "")})
    return {"ref": ref, "line": line["key"], "mpn": line.get("mpn"), "value": line.get("value"),
            "manufacturer": line.get("manufacturer"), "package": line.get("package"),
            "description": line.get("description"), "datasheet": line.get("datasheet"),
            "refs": line.get("refs", []), "where": where,
            "nets": sorted({n for r in line.get("refs", []) for n in store.nets_of(project, r)}), "library": line.get("library"),
            "note": line.get("note"), "role": line.get("role", ""), "availability": line.get("availability"),
            "library_type": line.get("library_type"), "risk": line.get("risk", [])}


# ---------------------------------------------------------------- build

def _altium_changes(project):
    """Files the student saved in Altium since the system last took them in (altium_watch.status); never takes the state down."""
    try:
        import altium_watch
        return altium_watch.status(project)
    except Exception as exc:      # noqa: BLE001
        return {"linked": False, "busy": False, "changed": [], "kinds": [], "error": f"could not look at the Altium files: {exc}"}


def _design_findings(project):
    """Interface pins left NC and Idea requirements whose parts are on no sheet (checks.coverage), with the student's "intended" marks."""
    from checks import coverage
    return coverage.design_findings(project)


def _ops(project):
    """F-A / B1: which long operations run now (server-held, survives a reload), the ones a restart interrupted, and the p10-p90 of the last runs."""
    try:
        import ops
        return ops.view(project)
    except Exception:       # noqa: BLE001
        return {}


def _idea_stale(project, idea):
    """W2: entities in the description/diagram that no longer match the board or BOM; a failed check says so instead of showing none."""
    try:
        import idea_stale
        return {"marks": idea_stale.marks(project, idea)}
    except Exception as exc:
        return {"marks": [], "error": f"stale check failed: {exc}"}


def _idea_conflicts(idea):
    """W3: requirement pairs that cannot both hold (idea_conflicts); a failed check says so instead of showing none. Informs only."""
    try:
        import idea_conflicts
        return {"items": idea_conflicts.for_idea(idea)}
    except Exception as exc:      # noqa: BLE001
        return {"items": [], "error": f"conflict check failed: {exc}"}


def build(project=None, session=None):
    """The model dict. The derived BOM, the pin gaps and the pin fingerprints are each computed once for this build (store.build_scope)."""
    with store.build_scope():
        return _build(project, session)


def _build(project=None, session=None):
    project = workspace.safe_name(project or workspace.default_project())
    pdir = project_dir(project)
    meta = project_mod.load_meta(project)
    sess = session_mod.current(project, session)
    idea = store.load_idea_working(project)       # the draft when there is one; stages downstream read the saved idea
    idea = store.board_from_text(dict(idea), saved=not store.has_idea_draft(project))      # the Board size fields show the size the idea's text states at once, not only after a Save
    lines = store.bom(project)
    tot = store.totals(lines)
    props = store.proposals(project)
    sessions = session_mod.list_all(project)
    checks_list = []
    try:
        import dfm
        checks_list = dfm.list_checks(project)
    except Exception:
        pass
    exports_list = []
    exp_dir = pdir / "exports"
    if exp_dir.is_dir():
        exports_list = [{"name": f.name, "size": f.stat().st_size,
                         "modified": dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds")}
                        for f in sorted(exp_dir.iterdir()) if f.is_file()]
        try:                                     # a JLC zip older than the outputs it is made from says so on its row
            import jlc_upload
            zips = {jlc_upload.order_zip_path(project).name, jlc_upload._zip_path(project).name}
            for e in exports_list:
                if e["name"] in zips and jlc_upload.zip_stale(project, exp_dir / e["name"]):
                    e["zip_stale"] = jlc_upload.ZIP_STALE_WHY
        except Exception:                        # noqa: BLE001 - a courtesy mark, never a failure of the state
            pass
        try:                                     # where each file came from and whether it still matches the design
            import lineage
            rows = lineage.by_name(project)
            for e in exports_list:
                row = rows.get(e["name"])
                if row:
                    e["lineage"] = {k: row.get(k) for k in ("status", "reasons", "written", "tool", "version", "needs_generate")}
        except Exception as exc:                 # lineage never takes the state down
            for e in exports_list:
                e["lineage"] = {"status": "unknown", "reasons": [f"lineage could not be read: {exc}"]}

    import preview_pcb
    placement_plan = preview_pcb.load_placement_plan(project)
    out = {
        "project": project,
        "title": meta.get("title") or project,
        "meta": meta,
        "board": {**workspace.get("engineering_defaults", {}), **(meta.get("board") or {})},
        "idea": idea,
        "idea_draft": store.idea_draft_info(project),
        "idea_stale": _idea_stale(project, idea),
        "idea_conflicts": _idea_conflicts(idea),
        "ops": _ops(project),
        "diagram": idea.get("diagram", {"shapes": [], "connectors": [], "frames": []}),
        "placement_plan": placement_plan,
        "bom": lines,
        "totals": tot,
        "proposals": props,
        "history": store.history(project),
        "autonomy": store.autonomy(),
        "sheets": sheets(project),
        "altium_ok": altium_ok(project),
        "altium_changes": _altium_changes(project),
        "sheet_gaps": store.sheet_gaps(project),
        "bom_count_check": store.bom_design_count(project),
        "design_findings": _design_findings(project),
        "library": store.library_view(project),
        "sources": list_sources(project),
        "checks": checks_list,
        "exports": exports_list,
        "exports_dir": str(exp_dir),         # O5: the full folder the files are in, shown on the Outputs page
        "chat": _chat_with_cites(project, sess),
        "session": sess,
        "sessions": sessions,
        "memory": session_mod.read_memory(project, sess),
        "progress": {
            "pending_proposals": sum(1 for p in props if p["status"] == "pending"),
            "to_verify": tot["to_verify"], "out_of_stock": tot["out_of_stock"],
        },
    }
    import ext
    ext.load()
    return ext.merge(ext.MODEL, project, out)


def write(project=None, session=None):
    m = build(project, session)
    pdir = project_dir(m["project"])
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "design-model.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    return m


if __name__ == "__main__":
    import oscompat
    oscompat.utf8_stdio()
    print(json.dumps(build(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=2))
