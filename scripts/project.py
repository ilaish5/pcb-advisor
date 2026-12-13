"""
Project lifecycle: create from the template, list, read and write project.json.

A project is a folder and nothing else - no database, no index, no registry.
Drop a folder into projects/ and it is a project; zip one up and mail it and it
still works.  `ensure()` repairs a folder that is missing pieces, which is what
makes a hand-made folder as valid as a generated one.
"""
import datetime as dt
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project_guard  # noqa: E402
import safeio  # noqa: E402
import session  # noqa: E402
import board_layers  # noqa: E402
import store  # noqa: E402
import workspace  # noqa: E402

SCHEMA_VERSION = 1
# the design log. The conversation lives in chats/<id>.jsonl, one per session.
LOGS = ("bom-log.jsonl", "supply-log.jsonl", "proposals.jsonl", "library-log.jsonl", "sheet-log.jsonl", "altium-log.jsonl")
DERIVED = ("design-model.json", "bom.json", "artifacts")


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def template_dir():
    return workspace.templates_dir() / "project"


def dir_of(name):
    return workspace.project_dir(name)


def meta_path(name):
    return dir_of(name) / "project.json"


def exists(name):
    return dir_of(name).is_dir()


# ---------------------------------------------------------------- create

def create(name, title=None, brief=""):
    """Instantiate the template under a free name. Returns the name used."""
    safe = _free_name(workspace.safe_name(name))
    dest = dir_of(safe)
    src = template_dir()
    if not src.is_dir():
        raise SystemExit(f"project template missing: {src}")

    shutil.copytree(src, dest)
    (dest / "sources").mkdir(exist_ok=True)
    (dest / "chats").mkdir(exist_ok=True)

    fills = {
        "__NAME__": safe,
        "__TITLE__": title or name or safe,
        "__BRIEF__": brief,
        "__NOW__": now(),
        "__OWNER__": workspace.get("user.name", "") or "",
    }
    for path in (dest / "project.json", dest / "README.md"):
        if path.exists():
            text = path.read_text(encoding="utf-8")
            for token, value in fills.items():
                text = text.replace(token, _escape(value, path.suffix))
            safeio.atomic_write_text(path, text)

    session.create(safe, title="First conversation")

    meta = load_meta(safe)
    meta["schema_version"] = SCHEMA_VERSION
    # the board starts as a copy of your engineering defaults, then diverges
    meta["board"] = {**workspace.get("engineering_defaults", {}), **(meta.get("board") or {})}
    save_meta(safe, meta)
    return safe


def _escape(value, suffix):
    return json.dumps(value, ensure_ascii=False)[1:-1] if suffix == ".json" else value


def _free_name(safe):
    if not dir_of(safe).exists():
        return safe
    n = 2
    while dir_of(f"{safe}-{n}").exists():
        n += 1
    return f"{safe}-{n}"


def ensure(name):
    """Make an existing folder a complete project. Never destroys anything."""
    d = dir_of(name)
    d.mkdir(parents=True, exist_ok=True)
    (d / "sources").mkdir(exist_ok=True)
    (d / "chats").mkdir(exist_ok=True)
    for f in LOGS:
        if not (d / f).exists():
            with project_guard.writing(d / f):
                (d / f).touch()
    (d / "netlist").mkdir(exist_ok=True)
    if not session.list_all(name):
        session.create(name, title="First conversation")
    if not (d / "idea.json").exists():
        store.save_idea(workspace.safe_name(name), store.load_idea(workspace.safe_name(name)))
    if not meta_path(name).exists():
        save_meta(name, {
            "schema_version": SCHEMA_VERSION,
            "name": workspace.safe_name(name),
            "title": name,
            "brief": "",
            "created": now(),
            "updated": now(),
            "owner": workspace.get("user.name", "") or "",
            "status": "draft",
            "tags": [],
            "board": dict(workspace.get("engineering_defaults", {})),
            "altium": {"project_file": "", "pcb_file": "", "outputs_dir": ""},
            "notes": "",
        })
    return workspace.safe_name(name)


# ---------------------------------------------------------------- metadata

def load_meta(name):
    path = meta_path(name)
    if not path.exists():
        return {"name": workspace.safe_name(name), "title": name, "board": {}}
    try:
        meta = json.loads(safeio.read_bytes(path).decode("utf-8-sig"))
        if isinstance(meta, dict):
            return meta
        raise ValueError("project.json is not an object")
    except ValueError:                  # not JSON, or not UTF-8 (UnicodeDecodeError is a ValueError)
        # A stand-in for this read only: the "error" key is never saved (save_meta drops it), and the damaged file is kept as
        # project.json.bad-<time> before anything is written (save_meta -> safeio.keep_copy). meta_problem() tells the student.
        return {"name": workspace.safe_name(name), "title": name, "board": {},
                "error": "project.json is not valid JSON"}


def meta_problem(name):
    """(title, fix) for the readiness banner when project.json was damaged: it cannot be read now, or it was replaced and the
    damaged file is kept beside it as project.json.bad-<time>. None when there is nothing to tell."""
    path = meta_path(name)
    if path.is_file() and not safeio.readable_json(path):
        return ("project.json cannot be read, so the Altium link, board size and notes show as empty.",
                "The file was not changed. The program saves this project on its own (every chat message does), and the first time it "
                "does, the damaged file is kept as project.json.bad-<time> in the project folder and a fresh one is written; open the copy to read or restore your settings.")
    kept = sorted(path.parent.glob("project.json.bad-*"), key=lambda p: p.stat().st_mtime) if path.parent.is_dir() else []
    if kept:
        return (f"project.json was damaged and has been replaced ({kept[-1].name}). The Altium link, board size and notes "
                "were in it and show as empty now.",
                f"Nothing was deleted: the damaged file is kept as {kept[-1].name} in the project folder. Set them again in Settings "
                "or restore them from that file, then delete it to remove this note.")
    return None


def altium_link(name) -> dict:
    meta = load_meta(name)
    alt = meta.get("altium")
    if isinstance(alt, dict):
        return {
            "project_file": str(alt.get("project_file", "") or ""),
            "pcb_file": str(alt.get("pcb_file", "") or ""),
            "outputs_dir": str(alt.get("outputs_dir", "") or ""),
        }
    return {"project_file": "", "pcb_file": "", "outputs_dir": ""}


def set_altium_link(name, project_file="", pcb_file=None, outputs_dir=None) -> dict:
    with project_guard.locked(name):                # load, change and save project.json as one step
        return _set_altium_link(name, project_file, pcb_file, outputs_dir)


def _set_altium_link(name, project_file, pcb_file, outputs_dir) -> dict:
    meta = load_meta(name)
    link = meta.get("altium")
    if not isinstance(link, dict):
        link = {}

    if not project_file:
        link = {
            "project_file": "",
            "pcb_file": str(pcb_file or "") if pcb_file is not None else "",
            "outputs_dir": str(outputs_dir or "") if outputs_dir is not None else "",
        }
        meta["altium"] = link
        save_meta(name, meta)
        return link

    p_path = pathlib.Path(project_file).resolve()
    if pcb_file is None:
        computed_pcb = ""
        try:
            from altium.prjpcb import read_prjpcb
            summary = read_prjpcb(p_path)
            pcbs = summary.get("pcbs", [])
            if len(pcbs) == 1:
                computed_pcb = str((p_path.parent / pathlib.Path(pcbs[0].replace("\\", "/"))).resolve())
        except Exception:
            computed_pcb = ""
        link["pcb_file"] = computed_pcb
    else:
        link["pcb_file"] = str(pathlib.Path(pcb_file).resolve()) if pcb_file else ""

    if outputs_dir is None:
        link["outputs_dir"] = str((p_path.parent / "Outputs").resolve())
    else:
        link["outputs_dir"] = str(pathlib.Path(outputs_dir).resolve()) if outputs_dir else ""

    link["project_file"] = str(p_path)
    meta["altium"] = link
    save_meta(name, meta)
    return link


def save_meta(name, meta):
    path = meta_path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    meta = {k: v for k, v in meta.items() if k != "error"}        # load_meta's stand-in marker is never saved
    text = json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
    with project_guard.locked(name):
        safeio.keep_copy(path)          # a project.json that could not be read is kept as project.json.bad-<time>, never lost
        safeio.atomic_write_text(path, text, around=project_guard.writing)
    return path


def touch(name, **fields):
    """Stamp `updated`, and set any fields passed along with it."""
    with project_guard.locked(name):
        meta = load_meta(name)
        meta.update(fields)
        meta["updated"] = now()
        save_meta(name, meta)
        return meta


def board(name):
    """This board's engineering settings, with the global defaults underneath."""
    out = {**workspace.get("engineering_defaults", {}), **(load_meta(name).get("board") or {})}
    big = largest_hole_mm(name)
    if big and "max_hole_mm" not in out:        # the rules preset must cover the holes the system places itself (jlc_preset: Hole Size max)
        out["max_hole_mm"] = big
    return out


def largest_hole_mm(name):
    """The diameter (mm) of the largest mounting hole the confirmed Idea constraints make the system place, 0.0 when there is none."""
    try:
        import constraints
        idea = json.loads((pathlib.Path(dir_of(name)) / "idea.json").read_text(encoding="utf-8"))
        return max([float(i.get("diameter_mm") or 0) for i in constraints.confirmed(idea) if i.get("kind") == "mounting_hole"] or [0.0])
    except Exception:        # noqa: BLE001 - no idea / unreadable: nothing is added, the preset's own range stands
        return 0.0


def layers(name):
    """The board's copper layer count, 2 or 4 (board_layers): what the Idea chose; 2 when nothing valid is stored."""
    return board_layers.of_board(board(name))


def set_layers(name, value):
    """Store the copper layer count in project.json (`board.layers`): 2 or 4, anything else is refused with ValueError and nothing is
    written. Returns the int. The single writer the Idea page, the agent's requirement text and the meta endpoint share."""
    n = board_layers.check(value)
    with project_guard.locked(name):
        meta = load_meta(name)
        brd = dict(meta.get("board") or {})
        if brd.get("layers") == n and brd.get("layers_source") == "idea":
            return n
        brd["layers"] = n
        brd["layers_source"] = "idea"          # the student chose it (the engineering default is not a choice: new_board_spec tells them apart)
        meta["board"] = brd
        save_meta(name, meta)
    return n


def plane_nets(name):
    """{"mid1": net, "mid2": net} the student or the agent assigned to the inner planes of a 4 layer board (project.json `board.plane_nets`);
    {} when none was set (the router then chooses: ground and the main supply)."""
    pn = board(name).get("plane_nets")
    return {k: v for k, v in pn.items() if k in ("mid1", "mid2") and isinstance(v, str) and v} if isinstance(pn, dict) else {}


def set_plane_nets(name, mapping):
    """Assign a net to an inner plane ({"mid1": "GND", "mid2": "+3V3"}); a layer given as "" is cleared (automatic again). Anything else
    (an unknown layer, a name with control characters or over 80 characters, the same net on both layers) is refused with ValueError and
    nothing is written. Returns the stored mapping. The single writer the agent's action and the endpoint share."""
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("give the plane layers and their nets, e.g. {\"mid1\": \"GND\"}")
    new = {}
    for k, v in mapping.items():
        if k not in ("mid1", "mid2"):
            raise ValueError(f"unknown plane layer {k!r}: use mid1 or mid2")
        v = "" if v is None else str(v).strip()
        if len(v) > 80 or any(ord(c) < 32 for c in v):
            raise ValueError("a net name must be 80 characters or fewer, with no control characters")
        new[k] = v
    with project_guard.locked(name):
        meta = load_meta(name)
        brd = dict(meta.get("board") or {})
        cur = {k: v for k, v in dict(brd.get("plane_nets") or {}).items() if k in ("mid1", "mid2") and v}
        cur.update({k: v for k, v in new.items() if v})
        for k, v in new.items():
            if not v:
                cur.pop(k, None)
        if len(set(cur.values())) < len(cur):
            raise ValueError("one net cannot be the plane on both inner layers")
        brd["plane_nets"] = cur
        meta["board"] = brd
        save_meta(name, meta)
    return cur


# ---------------------------------------------------------------- listing

def _lines(path):
    if not path.exists():
        return []
    return safeio.jsonl(path)


def list_all():
    """Every project in the workspace, newest activity first."""
    root = workspace.projects_dir()
    root.mkdir(parents=True, exist_ok=True)
    out = []
    for d in root.iterdir():
        if not d.is_dir() or d.name.startswith("."):
            continue
        meta = load_meta(d.name)
        idea = store.load_idea(d.name)
        sessions = session.list_all(d.name)
        stamps = [r.get("updated", "") for r in sessions] + [meta.get("updated", "")]
        out.append({
            "name": d.name,
            "title": meta.get("title") or d.name,
            "brief": idea.get("goal") or meta.get("brief") or "",
            "status": meta.get("status", "draft"),
            "lines": len(store.bom_lines(d.name)),
            "sheets": len(store.sheet_ids(d.name)),
            "sessions": len(sessions),
            "messages": sum(x.get("messages", 0) for x in sessions),
            "confirmed": bool(idea.get("confirmed")),
            "updated": max(stamps) if any(stamps) else "",
        })
    out.sort(key=lambda p: p["updated"], reverse=True)
    return out


# ---------------------------------------------------------------- archive (reversible: a folder move, nothing is deleted)

def archive_root():
    return workspace.projects_dir() / ".archive"


def list_archived():
    """The archived projects, newest folder first: [{name, title}] (list_all skips dot-folders, so these never show as projects)."""
    root = archive_root()
    if not root.is_dir():
        return []
    out = []
    for d in sorted((x for x in root.iterdir() if x.is_dir()), key=lambda x: x.stat().st_mtime, reverse=True):
        title = d.name
        try:
            title = json.loads(safeio.read_bytes(d / "project.json").decode("utf-8-sig")).get("title") or d.name
        except (OSError, ValueError, AttributeError):
            pass
        out.append({"name": d.name, "title": str(title)})
    return out


def move_to_archive(name):
    """projects/<name> -> projects/.archive/<name> (a time stamp is added when that name is taken there). Returns the archived name."""
    src = workspace.project_dir(name)
    root = archive_root()
    root.mkdir(parents=True, exist_ok=True)
    dest = root / src.name
    if dest.exists():
        dest = root / f"{src.name}-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}"
    shutil.move(str(src), str(dest))
    return dest.name


def restore_from_archive(name):
    """projects/.archive/<name> -> projects/<name>. Returns the restored name; raises FileExistsError when a live project has that name."""
    if not name or name != pathlib.PureWindowsPath(name).name or name.startswith("."):      # a folder name, never a path
        raise FileNotFoundError(name)
    src = archive_root() / name
    if not src.is_dir():
        raise FileNotFoundError(name)
    dest = workspace.projects_dir() / src.name
    if dest.exists():
        raise FileExistsError(src.name)
    shutil.move(str(src), str(dest))
    return dest.name


# ---------------------------------------------------------------- reset

def reset(name):
    """Back to empty. Your notes and uploaded sources are untouched."""
    d = dir_of(name)
    if not d.exists():
        raise SystemExit(f"no such project: {name}")
    for f in LOGS + ("design-model.json", "bom.json", "idea.json", "altium-seen.json"):
        with project_guard.writing(d / f):
            (d / f).unlink(missing_ok=True)
    for f in sorted((d / "netlist").glob("*")) if (d / "netlist").is_dir() else []:
        with project_guard.writing(f):
            f.unlink(missing_ok=True)
    for sub in ("artifacts", "chats", "netlist", "exports", "library"):
        shutil.rmtree(d / sub, ignore_errors=True)
    ensure(name)
    touch(name)
    return workspace.safe_name(name)


if __name__ == "__main__":
    import oscompat
    oscompat.utf8_stdio()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "new":
        print(create(sys.argv[2] if len(sys.argv) > 2 else "untitled"))
    elif cmd == "reset":
        print(f"reset {reset(sys.argv[2] if len(sys.argv) > 2 else workspace.default_project())}")
    elif cmd == "show":
        print(json.dumps(load_meta(sys.argv[2]), ensure_ascii=False, indent=2))
    else:
        for p in list_all():
            print(f"{p['name']:24} {p['lines']:>3} BOM lines  {p['updated']}  {p['brief'][:40]}")
