"""
Altium watch: has the student saved a change in Altium that the system has not taken in yet?

The system reads the SchDoc / PcbDoc files from disk, so a change only exists for it once the student saves in Altium: what is not
saved never reaches here (no polling of Altium itself, only of the files' size and time; a file is hashed only when those change).

    projects/<p>/altium-seen.json   {"files": {key: {"file", "known": [sha256, ...], "ts"}}}

`known` holds the content the system knows for that file: the newest first, and a few older ones the tool itself wrote or put back
(a placement restored from its backup is not a change of the student's). A file whose content is not in `known` was changed outside
the tool: `status()` lists it. The tool's own writes are taken in by `adopt()` (called after every Altium run); the student takes
in their own edits with `sync()` ("Update from Altium").

    status(project) -> {"linked", "busy", "changed": [{file, kind, saved_at}], "kinds": [...]}
    adopt(project, since=None) -> [file names]      files that changed (after `since`, a time.time()) become known (the tool wrote them)
    adopt_written(path, project='')               one file the tool wrote outside an Altium run becomes known
    sync(project) -> [file names]                    every file as it is now is what the system knows
    hand_edit(project, path) -> None | {"edited", "taken_in"}   changed by hand since the tool's last write?
"""
import datetime as dt
import json
import os
import pathlib
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project as project_mod  # noqa: E402
import safeio                  # noqa: E402
import store                   # noqa: E402

SEEN = "altium-seen.json"
KNOWN_MAX = 4                  # the newest content and the last few the tool wrote: a restore to one of them is not a change
KINDS = {".schdoc": "schematic", ".pcbdoc": "board"}
_LOCK = threading.Lock()
_PRJ_MEMO = {}                 # {prj path: ((size, mtime_ns), [doc paths])}


def _sha(path):
    import lineage
    return lineage.sha256_file(path)          # memoised on (path, size, mtime_ns): a poll that finds nothing new reads no file


def _key(path):
    return os.path.normcase(str(pathlib.Path(path)))


def docs(project):
    """[Path] of the SchDoc and PcbDoc files of the linked Altium project that exist on disk ([] when nothing is linked)."""
    link = project_mod.altium_link(project)
    prj = pathlib.Path(link.get("project_file") or "")
    out = []
    if link.get("project_file") and prj.is_file():
        st = prj.stat()
        sig = (st.st_size, st.st_mtime_ns)
        hit = _PRJ_MEMO.get(str(prj))
        if hit and hit[0] == sig:
            names = hit[1]
        else:
            try:
                from altium.prjpcb import read_prjpcb
                names = [d for d in read_prjpcb(prj).get("documents", []) if pathlib.PureWindowsPath(d).suffix.lower() in KINDS]
            except Exception:          # noqa: BLE001  an unreadable project file: nothing to watch, never an error on the page
                names = []
            _PRJ_MEMO[str(prj)] = (sig, names)
        for d in names:
            p = pathlib.Path(d.replace("\\", "/"))
            p = p if p.is_absolute() else prj.parent / p
            if p.is_file():
                out.append(p)
    try:
        import lineage
        pcb = lineage.linked_pcb(project)       # a PcbDoc linked by name that the project file does not list is watched too
    except Exception:          # noqa: BLE001
        pcb = None
    if pcb and _key(pcb) not in {_key(p) for p in out}:
        out.append(pathlib.Path(pcb))
    return out


def _load(project):
    try:
        data = json.loads((store.pdir(project) / SEEN).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"files": {}}
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        return {"files": {}}
    return data


def _save(project, data):
    path = store.pdir(project) / SEEN
    path.parent.mkdir(parents=True, exist_ok=True)
    safeio.atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=1))


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _mtime(path):
    try:
        return pathlib.Path(path).stat().st_mtime
    except OSError:
        return None


def _busy():
    """An Altium run of ours is going on: a file may be half written, or written by the tool and not taken in yet."""
    try:
        from altium import bridge
        return bool(bridge.run_in_progress(max_age=900))
    except Exception:          # noqa: BLE001
        return False


def status(project):
    """What changed on disk since the system last took the files in. A file seen for the first time is taken in as it is (nothing
    to compare it with). While an Altium run of ours goes on nothing is reported (busy: the tool is writing)."""
    files = docs(project)
    out = {"linked": bool(files), "busy": False, "changed": [], "kinds": []}
    if not files:
        return out
    if _busy():
        out["busy"] = True
        return out
    with _LOCK:
        data = _load(project)
        seen, dirty = data["files"], False
        for p in files:
            try:
                sha = _sha(p)
            except OSError:
                continue
            rec = seen.get(_key(p))
            if not rec or not rec.get("known"):
                seen[_key(p)] = {"file": str(p), "known": [sha], "ts": _now()}
                dirty = True
                continue
            if sha not in rec["known"]:
                m = _mtime(p)
                out["changed"].append({"file": p.name, "path": str(p), "kind": KINDS.get(p.suffix.lower(), "file"),
                                       "saved_at": dt.datetime.fromtimestamp(m).isoformat(timespec="seconds") if m else ""})
        if dirty:
            _save(project, data)
    out["kinds"] = sorted({c["kind"] for c in out["changed"]})
    return out


def _take(project, pick, tool=False):
    """Every watched file for which pick(path, record) is true becomes known as it is now (newest first). Returns their names.
    tool: the tool wrote this content (recorded as "tool", what hand_edit compares with)."""
    took = []
    with _LOCK:
        data = _load(project)
        seen = data["files"]
        for p in docs(project):
            try:
                sha = _sha(p)
            except OSError:
                continue
            rec = seen.get(_key(p)) or {"file": str(p), "known": []}
            known = [k for k in rec.get("known") or [] if isinstance(k, str)]
            if known and known[0] == sha and (not tool or rec.get("tool") == sha):
                continue
            if not pick(p, known, sha):
                continue
            seen[_key(p)] = {"file": str(p), "known": ([sha] + [k for k in known if k != sha])[:KNOWN_MAX], "ts": _now(),
                             **({"tool": sha} if tool else ({"tool": rec["tool"]} if rec.get("tool") else {}))}
            took.append(p.name)
        if took:
            _save(project, data)
    return took


def adopt(project, since=None):
    """The tool wrote: files whose content changed (and, with `since`, were written at or after that time) become known. A file the
    student saved before the run started keeps showing as changed."""
    def pick(p, known, sha):
        if since is None:
            return True
        m = _mtime(p)
        return m is not None and m >= since - 2.0      # file times are coarse on some file systems
    return _take(project, pick, tool=True)


def adopt_written(path, project="", only_known=False):
    """The tool itself wrote `path` outside an Altium run (the board shape written into the file, a board copied back from its backup):
    that file only becomes known as the tool's write, for `project` or else every project linked to an Altium project in its folder (live
    16/12: the shape written after a Place showed as "Saved in Altium" in the banner). only_known: a board put back holds what it held before the
    run; content the system had not taken in (a save by hand) stays the student's, so it is not recorded. Never raises."""
    try:
        want = _key(path)
        names = [project] if project else sorted({n for prj in pathlib.Path(path).parent.glob("*.PrjPcb") for n in projects_of(prj)})
        for n in names:
            _take(n, lambda p, known, sha: _key(p) == want and (not only_known or sha in known), tool=True)
    except Exception:          # noqa: BLE001
        pass


def hand_edit(project, path):
    """Was `path` changed by hand since the tool last wrote it? None when the tool's own write is not on record (nothing is
    claimed), else {"edited": bool, "taken_in": bool}: taken_in = the student took the edit in with Update from Altium."""
    try:
        sha = _sha(path)
    except OSError:
        return None
    rec = _load(project)["files"].get(_key(path)) or {}
    if not rec.get("tool"):
        return None
    if sha == rec["tool"]:
        return {"edited": False, "taken_in": False}
    return {"edited": True, "taken_in": bool(rec.get("known")) and rec["known"][0] == sha}


def unsynced(project, path):
    """True when `path` holds saved changes the system has not taken in (the banner's rule: its content is not one the system knows), or the
    tool's own write on record differs from it and the student did not take it in. A file never seen, or no change, is False."""
    try:
        sha = _sha(path)
    except OSError:
        return False
    rec = _load(project)["files"].get(_key(path)) or {}
    known = [k for k in rec.get("known") or [] if isinstance(k, str)]
    if known and sha not in known:
        return True
    hand = hand_edit(project, path)
    return bool(hand and hand["edited"] and not hand["taken_in"])


def sync(project):
    """"Update from Altium": every file as it is now is what the system knows. Returns the names that were new to it."""
    took = _take(project, lambda p, known, sha: True)
    if took:
        store.append(project, "altium-log.jsonl", {"ts": store.now(), "by": "altium-watch", "op": "sync-from-altium", "files": took})
    return took


def values_seen(project):
    """{ref: [altium value, BOM value]} of the value differences the student already saw at the last Update from Altium, or None when
    none was recorded yet (then nothing can be called old)."""
    got = _load(project).get("values_seen")
    return got if isinstance(got, dict) else None


def remember_values(project, values):
    """Record the value differences ([{ref, altium, bom}]) the student has now seen, so the next preview tells a new one (their own change)
    from one that was there before."""
    with _LOCK:
        data = _load(project)
        data["values_seen"] = {v["ref"]: [v["altium"], v["bom"]] for v in values or [] if v.get("ref")}
        _save(project, data)


def projects_of(prj):
    """The projects linked to Altium project file `prj`."""
    want = _key(prj)
    out = []
    try:
        import workspace
        for d in workspace.projects_dir().iterdir():
            name = d.name
            if d.is_dir() and not name.startswith(".") and _key(project_mod.altium_link(name).get("project_file") or "") == want:
                out.append(name)
    except Exception:          # noqa: BLE001
        pass
    return out


def adopt_after_run(commands, since, project=""):
    """Called by the bridge after an Altium run: the project it ran for (or every project linked to the run's PrjPcb) takes in what
    the run wrote. Never raises."""
    try:
        names = [project] if project else []
        if not names:
            prj = next((c[1] for c in commands if len(c) > 1 and str(c[0]).upper() == "PROJECT"), "")
            names = projects_of(prj) if prj else []
        sch = any(str(f).lower().endswith(".schdoc") for c in commands for f in c[1:])
        for n in names:
            adopt(n, since)
            if sch:
                baseline_values(n)
    except Exception:          # noqa: BLE001
        pass


def baseline_values(project):
    """The system itself just drew or changed a schematic: every value difference between Altium and the BOM that exists now is old (the
    student has not made it), so the student's FIRST Update from Altium already tells their own change from these. Only when every watched
    file is taken in (a change the student saved by hand and has not taken in is never made "old" by a later run of the tool).
    Never raises."""
    try:
        if any(unsynced(project, p) for p in docs(project)):
            return False
        import altium_sync
        pv = altium_sync.preview(project)
        if not pv.get("ok") or pv.get("why"):          # no sheet drawn yet: nothing to compare
            return False
        # the file on disk now holds the system's save, but a value that is not the one last known (pv["values"] is every difference
        # the student has not seen) is the student's own unsaved-then-carried change: it stays theirs, the baseline never covers it.
        # With nothing known yet the first baseline is everything the system just drew.
        remember_values(project, pv["values"] + pv["values_before"] if values_seen(project) is None else pv["values_before"])
        return True
    except Exception:          # noqa: BLE001
        return False
