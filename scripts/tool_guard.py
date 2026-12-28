"""Guard for the tool's own files during an agent turn.

The runtime agent may change projects through actions, never the tool's code. When the last running agent turn ends,
anything under the install that changed during the turns (modified, added, deleted) is put back.

  git clone   judged with `git status`; files are restored from the commit (or the bytes they had before the turn when
              the owner had already edited them).
  ZIP install no git and no manifest: a snapshot of size + mtime for every file, plus the bytes of code files (about
              3 MB), taken when the first turn starts. Code files are restored from those bytes. A file that has no
              copy (large or binary) is only reported, never invented.

Off for developers: PCB_ADVISOR_DEV=1, or `agent.protect_tool_files: false` in config.json. Data folders (the workspace
projects folder, whatever it is called), config.json, caches and logs are not the tool. A guard that cannot look (git
fails) does nothing for that turn: it never restores from a bad snapshot.
"""
import hashlib
import os
import pathlib
import re
import subprocess
import sys
import threading

REPO = pathlib.Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", "projects", "workspace", "local"}
SKIP_PREFIX = ("shared/cache/", "shared/datasheets/")
SKIP_FILES = {"config.json"}
SKIP_SUFFIX = (".pyc", ".log", ".jsonl")
CODE_SUFFIX = (".py", ".pas", ".md", ".js", ".html", ".css", ".json", ".txt", ".bat", ".sh", ".ps1", ".yml", ".yaml", ".toml")
MAX_KEEP = 512_000            # a ZIP-install code file bigger than this is only reported


def enabled():
    if os.environ.get("PCB_ADVISOR_DEV") == "1":
        return False
    try:
        import workspace
        return bool(workspace.get("agent.protect_tool_files", True))
    except Exception:
        return True


def _data_prefixes(root):
    """Folders of the workspace that sit inside the install (the projects folder under its configured name)."""
    out = []
    try:
        import workspace
        for p in (workspace.projects_dir(), workspace.home()):
            try:
                rel = pathlib.Path(p).resolve().relative_to(pathlib.Path(root).resolve()).as_posix()
            except (ValueError, OSError):
                continue
            if rel not in ("", "."):
                out.append(rel.rstrip("/") + "/")
    except Exception:
        pass
    return tuple(out)


def _skip(rel, extra=()):
    rel = rel.replace("\\", "/")
    parts = rel.split("/")
    return (any(p in SKIP_DIRS for p in parts[:-1]) or rel.startswith(SKIP_PREFIX + tuple(extra)) or rel in SKIP_FILES
            or rel.endswith(SKIP_SUFFIX))


def _git(root, *args):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    return subprocess.run(["git", *args], cwd=str(root), capture_output=True, encoding="utf-8", errors="replace",
                          timeout=60, env=env)


def _is_git(root):
    if not (pathlib.Path(root) / ".git").exists():
        return False
    try:
        return _git(root, "rev-parse", "--git-dir").returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _read(p):
    try:
        return p.read_bytes()
    except OSError:
        return None


def _git_state(root, extra):
    """{rel: (status, bytes|None)} of every watched file that differs from the commit. Raises when git cannot answer."""
    p = _git(root, "status", "--porcelain", "-z", "--untracked-files=all")
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip()[:200] or "git status failed")
    out, recs, i = {}, p.stdout.split("\0"), 0
    while i < len(recs):
        rec = recs[i]
        i += 1
        if len(rec) < 4:
            continue
        st, rel = rec[:2], rec[3:]
        if st[0] in "RC" and i < len(recs):
            i += 1                                      # the old name of a rename
        if not _skip(rel, extra):
            out[rel] = (st, _read(root / rel))
    return out


def _zip_state(root, extra):
    """{rel: (size, mtime_ns, bytes|None)}: bytes only for code files up to MAX_KEEP."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            f = pathlib.Path(dirpath) / fn
            rel = f.relative_to(root).as_posix()
            if _skip(rel, extra):
                continue
            try:
                st = f.stat()
            except OSError:
                continue
            keep = _read(f) if fn.endswith(CODE_SUFFIX) and st.st_size <= MAX_KEEP else None
            out[rel] = (st.st_size, st.st_mtime_ns, keep)
    return out


def snapshot(root=None):
    """The state to compare with later; state is None (guard off for this turn) when it cannot be taken."""
    root = pathlib.Path(root or REPO)
    snap = {"root": root, "git": False, "state": None, "extra": ()}
    try:
        snap["extra"] = _data_prefixes(root)
        snap["git"] = _is_git(root)
        snap["state"] = _git_state(root, snap["extra"]) if snap["git"] else _zip_state(root, snap["extra"])
    except Exception as exc:
        print(f"[guard] cannot look at the tool's files, guard off for this turn: {exc}", file=sys.stderr, flush=True)
        snap["state"] = None
    return snap


def restore(snap, calls=None, foreign=None):
    """Put the tool's files back to what they were at snapshot(). Returns (restored, unrestored) lists of relative paths.
    Never raises.

    calls=None: every change is put back (the old behaviour, for a caller that does not care who wrote). calls=[...] (the engine's own tool
    calls of the turn, possibly empty): only a file one of those calls wrote is put back; a file that changed without such a call was written by
    some other process, so it is left exactly as it is and its path is appended to `foreign` (W1: a file of someone else is never reverted or
    deleted). calls=UNKNOWN (the engine gave no usable record): only a change to a code file the commit (or the start of the turn) already had
    is put back, because nothing else can be told from a foreign write; every other changed file is left and named as "writer unknown"."""
    try:
        return _restore(snap, calls, foreign)
    except Exception as exc:
        print(f"[guard] restore failed: {exc}", file=sys.stderr, flush=True)
        return [], []


UNKNOWN = "unknown"          # restore(): there is no usable record of the turn's tool calls
CODE_ONLY = (".py", ".pas", ".js", ".html", ".css", ".bat", ".sh", ".ps1", ".yml", ".yaml", ".toml")
_WRITE_TOOL = re.compile(r"^(?:edit|multiedit|write|notebookedit|str_replace\w*|create\w*|replace\w*|write_to_file|apply_patch|delete\w*|move\w*|rename\w*)$", re.I)
_SHELL_TOOL = re.compile(r"bash|shell|powershell|command|exec|terminal|run_", re.I)
_PATH_KEYS = ("file_path", "path", "filePath", "TargetFile", "target_file", "absolute_path", "notebook_path", "file")
_SEGMENT = re.compile(r"\n|;|&&|\|\||\|")
_REDIRECT = re.compile(r"(?<![0-9&<>])>>?\s*(?!&)(\"[^\"]+\"|'[^']+'|[^\s;|&<>]+)")
# commands whose arguments are the files they write: name -> which positional arguments are targets ("all" or "last")
_WRITERS = {"rm": "all", "del": "all", "erase": "all", "remove-item": "all", "mv": "all", "move": "all", "move-item": "all", "tee": "all",
            "touch": "all", "truncate": "all", "unlink": "all", "set-content": "all", "add-content": "all", "out-file": "all", "cp": "last",
            "copy": "last", "copy-item": "last"}


def _unquote(t):
    return t.strip().strip("\"'")


def shell_targets(command):
    """The paths a shell command line clearly writes: the target of a > or >> redirect (never 2> or >&), the arguments of rm / mv / tee / sed -i /
    touch / Set-Content / Out-File / Remove-Item / Move-Item, the destination of cp / Copy-Item, the paths of git checkout / restore. A command that only
    reads (cat, grep, Get-Content, git log, ls) writes nothing, and a path it merely mentions is not a target."""
    out = []
    for seg in _SEGMENT.split(str(command or "")):
        for m in _REDIRECT.finditer(seg):
            out.append(_unquote(m.group(1)))
        toks = seg.replace("\\", "/").split()
        while toks and (re.fullmatch(r"\w+=\S*", toks[0]) or toks[0].lower() in ("sudo", "command", "&")):
            toks = toks[1:]
        if not toks:
            continue
        cmd = toks[0].lower()
        args = [_unquote(t) for t in toks[1:] if not t.startswith(("-", ">", "2>", "<")) or t == "--"]
        args = [a for a in args if a and a != "--" and not re.fullmatch(r"\d?>.*", a)]
        if cmd == "sed" and any(re.fullmatch(r"-\w*i\w*(?:\..*)?|--in-place.*", t) for t in toks[1:]):
            out += args[1:] if args and "-e" not in toks else args      # the first positional is the script unless -e gave it
        elif cmd == "git" and len(toks) > 2 and toks[1].lower() in ("checkout", "restore", "rm"):
            out += [a for a in args[1:] if not a.startswith("-")]
        elif cmd in _WRITERS:
            out += (args[-1:] if _WRITERS[cmd] == "last" else args)
    return [t for t in out if t and t.lower() not in ("/dev/null", "nul", "$null") and not t.startswith("&")]


def _norm(p):
    return str(p or "").replace(chr(92), "/").lower().strip()


def attribute(calls, rels, root):
    """{rel: label of the first call that wrote it} for the changed files `rels`, read from the engine's recorded tool calls (not from the guard's own
    log): a write tool (Write / Edit / MultiEdit / NotebookEdit ...) whose path argument is that file, or a shell call whose command clearly writes
    it (shell_targets). A call that only reads a file never owns it; a change no call accounts for stays unattributed (writer unknown)."""
    root_n = _norm(pathlib.Path(root).resolve().as_posix()).rstrip("/") + "/"
    out = {}

    def rel_of(t):
        n = _norm(t)
        return n[len(root_n):] if n.startswith(root_n) else n.lstrip("./")
    for c in calls or []:
        if not isinstance(c, dict):
            continue
        tool = str(c.get("tool") or "")
        inp = c.get("input") if isinstance(c.get("input"), dict) else {}
        label = str(c.get("label") or tool or "tool call")[:80]
        targets = []
        if _WRITE_TOOL.match(tool):
            targets = [rel_of(inp[k]) for k in _PATH_KEYS if isinstance(inp.get(k), str)]
        elif _SHELL_TOOL.search(tool):
            targets = [rel_of(t) for t in shell_targets(" ; ".join(str(v) for v in inp.values() if isinstance(v, str)))]
        for rel in rels:
            if rel in out:
                continue
            r = _norm(rel)
            if any(t == r or t.endswith("/" + r) or r.endswith("/" + t) for t in targets if t):
                out[rel] = f"{tool or 'tool'} call ({label})" if label and label != tool else f"{tool or 'tool'} call"
    return out


def _put_back(root, rel, was):
    """Put one file of the install back to what it was before the turn (`was` = its (status, bytes) from _git_state, None when it was clean):
    the bytes it had when the owner had already edited it, else the commit's version, or gone when the commit never had it. True when it is
    done; False when git or the file system refused (nothing is claimed)."""
    path = pathlib.Path(root) / rel
    try:
        if was is not None:                     # already edited (or present) before the turn: back to those bytes
            if was[1] is None:
                path.unlink(missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(was[1])
            return True
        if _git(root, "cat-file", "-e", f"HEAD:{rel}").returncode == 0:      # clean before: back to the commit, or gone when new
            _git(root, "reset", "-q", "HEAD", "--", rel)
            return _git(root, "checkout", "--", rel).returncode == 0
        _git(root, "rm", "-f", "-q", "--cached", "--", rel)
        path.unlink(missing_ok=True)
        return not path.exists()
    except (OSError, subprocess.SubprocessError):
        return False


def _restore(snap, calls=None, foreign=None):
    if not snap or snap.get("state") is None:
        return [], []
    root, before = snap["root"], snap["state"]
    restored, unrestored = [], []
    foreign = foreign if foreign is not None else []
    unknown = snap.setdefault("unknown", [])
    unknown.clear()
    mine = None

    def existed(rel):
        if snap["git"]:
            return before.get(rel) is not None or _git(root, "cat-file", "-e", f"HEAD:{rel}").returncode == 0
        return before.get(rel) is not None

    def own(rel):
        """False when the turn's calls do not account for this change: someone else wrote it, so it stays."""
        if calls is None:
            return True
        if calls == UNKNOWN:                       # no record of the turn's calls: nothing is reverted, the change is only named
            unknown.append(rel)
            return False
        if mine is None or rel not in mine:
            foreign.append(rel)
            return False
        return True

    if snap["git"]:
        after = _git_state(root, snap["extra"])
        changed = [r for r in sorted(set(before) | set(after)) if before.get(r) != after.get(r)]
        mine = attribute(calls, changed, root) if isinstance(calls, list) else None
        snap["writers"] = mine or {}
        for rel in changed:
            if not own(rel):
                continue
            if _put_back(root, rel, before.get(rel)):
                restored.append(rel)
            else:
                unrestored.append(rel)          # git or the file system refused: named, and the page offers "Restore system files" (restore_system_files)
        return restored, unrestored
    after = _zip_state(root, snap["extra"])
    changed = []
    for rel in sorted(set(before) | set(after)):
        b, a = before.get(rel), after.get(rel)
        if b is not None and a is not None:
            if b[2] is not None and a[2] is not None:       # bytes are kept: they decide (same size and tick can still differ)
                if b[2] == a[2]:
                    continue
            elif b[:2] == a[:2]:
                continue
        changed.append(rel)
    mine = attribute(calls, changed, root) if isinstance(calls, list) else None
    snap["writers"] = mine or {}
    for rel in changed:
        b = before.get(rel)
        if not own(rel):
            continue
        path = root / rel
        if b is None:                           # new file: remove only code, the tool may write other files by itself
            if rel.endswith(CODE_SUFFIX):
                path.unlink(missing_ok=True)
                restored.append(rel)
            else:
                unrestored.append(rel)
        elif b[2] is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b[2])
            restored.append(rel)
        else:
            unrestored.append(rel)              # no copy and no source of truth in a ZIP install
    return restored, unrestored


# One snapshot for all running turns: the first turn takes it, the last one to end restores.
_lock = threading.Lock()
_active = 0
_snap = None


def begin():
    """Call when an agent turn starts. Returns True when the guard watches this turn."""
    global _active, _snap
    if not enabled():
        return False
    with _lock:
        if _active == 0:
            _snap = snapshot()
        _active += 1
    return True


_calls = []            # the engine tool calls of every turn that ran under the shared snapshot
last = {"foreign": [], "writers": {}, "unknown": []}   # the newest restore's verdict (for callers that cannot take end_report's dict)


def end(watched, calls=None):
    """Call when the turn ended (pass begin()'s result). The last active turn restores; the others get ([], []).
    calls: this turn's recorded tool calls, [] when it made none, UNKNOWN when there is no usable record (None: put every change back, as before W1).
    The newest verdict is also in `last`; end_report() returns it with the result."""
    r = end_report(watched, calls)
    return r["restored"], r["unrestored"]


def end_report(watched, calls=None):
    """end() with the whole verdict: {restored, unrestored, foreign, unknown, writers}. A turn that ends while another still runs restores nothing."""
    global _active, _snap
    out = {"restored": [], "unrestored": [], "foreign": [], "unknown": [], "writers": {}}
    if not watched:
        return out
    with _lock:
        if calls is not None and snap_is(_snap):
            if calls == UNKNOWN:
                _snap["no_record"] = UNKNOWN
            else:
                _calls.extend(c for c in calls if isinstance(c, dict))
        elif snap_is(_snap):
            _snap["no_record"] = "legacy"
        _active -= 1
        if _active > 0:
            last.update(foreign=[], writers={}, unknown=[])
            return out
        snap, _snap = _snap, None
        recs = list(_calls)
        _calls.clear()
        foreign = []
        mode = (snap or {}).get("no_record")
        known = None if mode == "legacy" else UNKNOWN if mode == UNKNOWN else recs
        out["restored"], out["unrestored"] = restore(snap, known, foreign)
        _note_unrestored(snap, out["unrestored"])
        out["foreign"] = foreign
        out["unknown"] = list((snap or {}).get("unknown") or [])
        out["writers"] = dict((snap or {}).get("writers") or {})
        last.update(foreign=foreign, writers=out["writers"], unknown=out["unknown"])
        return out


def snap_is(snap):
    return isinstance(snap, dict)


# The files the guard could NOT put back (only files the agent's own calls wrote), kept for the one-click "Restore system files" on the page:
# {rel: the (status, bytes) the file had before the turn, or None when it was clean}, and the install they belong to. Nothing else is ever in it.
PENDING = {"root": None, "git": False, "files": {}}


def _note_unrestored(snap, unrestored):
    if not unrestored or not snap_is(snap):
        return
    if PENDING["root"] != snap.get("root"):
        PENDING["files"] = {}
    PENDING.update(root=snap.get("root"), git=bool(snap.get("git")))
    state = snap.get("state") or {}
    for rel in unrestored:
        # `hash` = what the file holds right now (the agent's version): the restore touches it only while it still holds exactly that
        PENDING["files"][rel] = {"was": state.get(rel) if snap.get("git") else None, "hash": _digest(pathlib.Path(snap["root"]) / rel)}


def _digest(path):
    """sha256 of a file's bytes, "absent" when it is not there, None when it cannot be read."""
    try:
        if not path.exists():
            return "absent"
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def pending_restore():
    """The relative paths waiting for Restore system files."""
    return sorted(PENDING["files"])


def restore_system_files():
    """The student's click on "Restore system files": put back the files the guard could not, from the installed version (git, in the tool's own
    install), and say what was restored and what was not and why. Only the files the guard recorded (written by the agent's own calls) are
    touched; project data and every other file are never. Returns {restored, failed: [{file, why}], message}."""
    files, root = dict(PENDING["files"]), PENDING["root"]
    if not files or root is None:
        return {"restored": [], "failed": [], "message": "Nothing is waiting to be restored."}
    root = pathlib.Path(root)
    restored, failed = [], []
    git = _is_git(root)
    for rel, rec in sorted(files.items()):
        p = pathlib.Path(rel)
        was, held = (rec.get("was"), rec.get("hash")) if isinstance(rec, dict) else (rec, None)
        if p.is_absolute() or p.drive or ".." in p.parts or _skip(rel, _data_prefixes(root)):
            failed.append({"file": rel, "why": "not a file of the tool"})          # never project data, config, caches or anything outside the install
        elif not git:
            failed.append({"file": rel, "why": "this copy has no version history to restore from (installed from a ZIP): install a fresh copy"})
        elif held is None or _digest(root / rel) != held:
            failed.append({"file": rel, "why": "it was changed since the agent wrote it, so I left it as it is"})        # never overwrite someone else's later edit
        elif _put_back(root, rel, was):
            restored.append(rel)
        else:
            failed.append({"file": rel, "why": "git could not put it back (is it open in another program?)"})
    for rel in restored:
        PENDING["files"].pop(rel, None)
    msg = (f"Restored {len(restored)} system file(s): {', '.join(restored)}." if restored else "No system file was restored.")
    if failed:
        msg += " Not restored: " + "; ".join(f"{f['file']} ({f['why']})" for f in failed) + "."
    return {"restored": restored, "failed": failed, "message": msg}


FILE_NOTICE = "Other files changed while the agent worked"


def notice_files(files):
    """The changed files worth telling the student about: code and notes of the tool. A picture, a log or a data file that nobody's call names
    is not the tool's behaviour and the guard could not put it back anyway: it stays in the server log only."""
    seen = []
    for f in files:
        if str(f).lower().endswith(CODE_SUFFIX) and f not in seen:
            seen.append(f)
    return seen


def refusal(restored, unrestored=(), foreign=(), writers=None, unknown=()):
    """The message for a guarded turn. The agent is blamed only for a file one of its own tool calls wrote, and the file and the call are named;
    a file somebody else wrote is said to be left as it is (W1)."""
    writers = writers or {}
    parts = []
    mine = list(restored) + list(unrestored)
    if mine:
        files = ", ".join((f"{r} ({writers[r]})" if r in writers else r) for r in mine[:6])
        if unrestored and restored:
            how = "; some were restored, the rest could NOT be"
        elif unrestored:
            how = "; they could NOT be restored. Press Restore system files under this message to put them back from the installed version"
        else:
            how = "; they were restored"
        parts.append(f"the agent edited system files: {files}{how}. System bugs go to the student as a report, not a patch")
    other = notice_files(list(unknown) + list(foreign))
    if other:
        parts.append(f"{FILE_NOTICE} (not part of your board): {', '.join(other[:6])}. Nothing was changed back or deleted; nothing is needed from you")
    return ". ".join(parts)
