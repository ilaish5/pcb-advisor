"""
Self-update from the git repository the tool was cloned from.

    python pcb.py update            fetch, list what is new, update, check it starts, roll back if it does not
    python pcb.py update --check    only say whether an update is waiting
    python pcb.py version           which commit this install is on

The server checks once at every start, in the background (no network or a slow one never delays it), and the UI
shows an Update button when this install is behind. An update is a fast-forward of the current branch and nothing
else: edits to tracked files, local commits, or a branch with no upstream stop it with the reason, and nothing is
overwritten. After the pull the requirements are installed again when requirements.txt changed, and a smoke check
runs (every module the server needs imports). When that fails the install goes back to the commit it was on.
Projects and config.json live outside git and are never touched.
"""
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
GITHUB = "https://github.com/ilaish5/pcb-advisor"
LOG = "update-log.jsonl"
MAX_COMMITS = 20
# What has to import for the server to come up. A broken update fails here, before the restart.
SMOKE = "import serve, agent, gateway, model, store, lineage, introspect, update, runtime_pack"

_version_cache: dict = {}


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def git(*args, repo=None, timeout=30):
    """Run git in the install. Never prompts: a remote that wants a password fails instead of hanging the server."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "SSH_ASKPASS": "", "GCM_INTERACTIVE": "never",
           "LC_ALL": "C"}
    return subprocess.run(["git", *args], cwd=str(repo or REPO), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env)


def _out(*args, repo=None, timeout=30):
    p = git(*args, repo=repo, timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError((p.stderr or p.stdout or f"git {args[0]} failed").strip().splitlines()[-1][:300])
    return p.stdout.strip()


def kind(repo=None) -> str:
    """'git' | 'zip' (no .git: unpacked from a download) | 'no-git' (a clone, but git is not installed)."""
    root = pathlib.Path(repo or REPO)
    if not (root / ".git").exists():
        return "zip"
    return "git" if shutil.which("git") else "no-git"


def version(repo=None) -> dict:
    """{kind, commit, date, branch}. Read once per process: the commit only changes through apply(), which restarts."""
    key = str(repo or REPO)
    if key in _version_cache:
        return _version_cache[key]
    k = kind(repo)
    v = {"kind": k, "commit": "", "date": "", "branch": ""}
    if k == "git":
        try:
            v["commit"], v["date"] = _out("log", "-1", "--format=%h%x09%cI", repo=repo).split("\t")
            v["branch"] = _out("rev-parse", "--abbrev-ref", "HEAD", repo=repo)
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
            pass
    _version_cache[key] = v
    return v


def _log(record):
    try:
        import workspace
        path = workspace.home() / LOG
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass                    # the log is a convenience; an update must not fail on it


def check(fetch=True, repo=None) -> dict:
    """Is there an update, and may it be applied here? Never raises."""
    k = kind(repo)
    res = {"kind": k, "checked": _now(), "current": version(repo).get("commit", ""), "latest": "", "branch": "",
           "upstream": "", "behind": 0, "ahead": 0, "commits": [], "dirty": [], "can_update": False,
           "reason": "", "error": "", "url": GITHUB}
    if k == "zip":
        res["reason"] = ("Installed from a ZIP, so it cannot update itself. Install git, then run the installer again "
                         "in this folder: it turns the folder into a clone and keeps your projects. Or download the new ZIP from "
                         f"{GITHUB}")
        return res
    if k == "no-git":
        res["reason"] = "git is not installed, so the tool cannot update itself. Install git, or download the new ZIP."
        return res
    try:
        res["branch"] = _out("rev-parse", "--abbrev-ref", "HEAD", repo=repo)
        if res["branch"] == "HEAD":
            res["reason"] = "Not on a branch (a detached checkout): update by hand."
            return res
        up = git("rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}", repo=repo)
        if up.returncode != 0:
            res["reason"] = f"Branch {res['branch']} does not track a remote branch: update by hand."
            return res
        res["upstream"] = up.stdout.strip()
        if fetch:
            remote = res["upstream"].split("/", 1)[0]
            f = git("fetch", "--quiet", remote, repo=repo, timeout=25)
            if f.returncode != 0:
                res["error"] = "Could not reach GitHub: " + ((f.stderr or "").strip().splitlines() or ["no answer"])[-1][:200]
        ahead, behind = _out("rev-list", "--left-right", "--count", "HEAD...@{u}", repo=repo).split()
        res["ahead"], res["behind"] = int(ahead), int(behind)
        res["latest"] = _out("rev-parse", "--short", "@{u}", repo=repo)
        if res["behind"]:
            shown, skipped = _change_list(repo)
            res["commits"], res["skipped"] = shown[:MAX_COMMITS], skipped
        rows = _status_rows(repo)
        res["dirty"] = [f for _, f in rows]
        res["undo"] = [undo_command(xy, f) for xy, f in rows]
        res["can_backup"] = bool(rows) and all(xy.strip() in ("M", "MM", "D") for xy, _ in rows)
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        res["error"] = str(exc)
        return res

    if not res["behind"]:
        res["reason"] = "Up to date."
    elif res["ahead"]:
        res["reason"] = (f"This install has {res['ahead']} commit(s) of its own that are not on GitHub: "
                         "update by hand (git pull).")
    elif res["dirty"]:
        n = len(res["dirty"])
        res["reason"] = (f"{n} file(s) of the tool were edited here ({', '.join(res['dirty'][:3])}"
                         + (f" and {n - 3} more" if n > 3 else "") + "). To undo the edits, run in the tool's folder: "
                         + "; ".join(res["undo"]) + "."
                         + (" Or press Back up and update: the edited files are copied aside first." if res["can_backup"] else ""))
    else:
        res["can_update"] = True
    return res


def _status_rows(repo=None):
    """[(XY, path)] of the tracked files edited here, the raw names (-z: no quoting); a rename gives its new name, marked by its R."""
    raw = git("status", "--porcelain", "-z", "--untracked-files=no", repo=repo).stdout
    parts, rows, i = raw.split("\0"), [], 0
    while i < len(parts):
        ent = parts[i]
        i += 1
        if len(ent) < 4:
            continue
        xy, path = ent[:2], ent[3:]
        if "R" in xy or "C" in xy:
            i += 1                      # the old name of a rename / copy follows
        rows.append((xy, path))
    return rows


def _quote(path):
    """A path as one argument of a command the student pastes (a space or a shell character gets double quotes)."""
    return f'"{path}"' if any(c in path for c in " \t&()[]{};'$`!") else path


def undo_command(xy, path):
    """The exact command that undoes one local edit (E2E 20/12 #10a): `git checkout -- <file>` puts back the committed file; an edit that
    was also staged (git add) needs `git checkout HEAD -- <file>`, which the plain form would leave as it is."""
    staged = xy[:1] not in (" ", "?")
    return f"git checkout {'HEAD ' if staged else ''}-- {_quote(path)}"


# E2E 20/12 #10b: what the student is shown of an update. Merges, handoff notes, test-only, CI and docs-only commits are not a change of the tool
# they use: they are counted, never listed.
_NOT_A_CHANGE = re.compile(r"^(?:merge\b|handoff\b|ci\b|tests?\b|docs?\b|wip\b)|\bci (?:green|fix|only)\b", re.I)
_DOC_FILE = re.compile(r"(?:^|/)(?:docs?|tests?)/|\.(?:md|txt|rst)$", re.I)


def _change_list(repo=None):
    """([{sha, date, subject}] the student-facing commits, newest first; the number of the others) of HEAD..@{u}."""
    log = _out("log", "--format=%x00%h%x09%cI%x09%P%x09%s", "--name-only", "HEAD..@{u}", repo=repo, timeout=60)
    shown, skipped = [], 0
    for block in log.split("\x00")[1:]:
        head, _, files = block.partition("\n")
        sha, date, parents, subject = (head.split("\t", 3) + ["", "", ""])[:4]
        names = [f for f in files.splitlines() if f.strip()]
        merge = len(parents.split()) > 1
        if merge or _NOT_A_CHANGE.search(subject.strip()) or (names and all(_DOC_FILE.search(f) for f in names)):
            skipped += 1
            continue
        shown.append({"sha": sha, "date": date, "subject": subject})
    return shown, skipped


def _backup_edits(files, repo=None, into=None):
    """Copy the edited files of the tool aside (into <workspace>/update-backup/<time>/, same relative paths) and undo the edits. Returns the
    folder. A file that cannot be copied stops it before anything is undone."""
    root = pathlib.Path(repo or REPO)
    if into is None:
        import workspace
        into = workspace.home() / "update-backup"
    dest = pathlib.Path(into) / dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    for f in files:
        src = root / f
        if src.is_file():
            (dest / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / f)
    _out("checkout", "HEAD", "--", *files, repo=repo)
    return dest


def _requirements_sha(repo=None):
    p = pathlib.Path(repo or REPO) / "requirements.txt"
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else ""


def _pip(repo=None):
    p = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"],
                       cwd=str(repo or REPO), capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        raise RuntimeError("pip install failed: " + ((p.stderr or p.stdout).strip().splitlines() or ["?"])[-1][:300])


def smoke(repo=None) -> str:
    """'' when the updated tool imports; else the error. Runs in a fresh interpreter, so this process's modules
    (the old code) do not hide a broken import."""
    root = pathlib.Path(repo or REPO)
    code = f"import sys; sys.path.insert(0, {str(root / 'scripts')!r}); sys.path.insert(0, {str(root / 'scripts' / 'skills')!r}); {SMOKE}"
    try:
        p = subprocess.run([sys.executable, "-c", code], cwd=str(root), capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return "the updated tool did not finish loading in 120 s"
    if p.returncode != 0:
        return ((p.stderr or p.stdout).strip().splitlines() or ["it did not start"])[-1][:300]
    return ""


def apply(repo=None, smoke_check=None, backup=False, backup_into=None) -> dict:
    """Fast-forward to the remote branch, install requirements if they changed, smoke-check, roll back on failure.
    backup: when local edits are the only thing in the way (check: can_backup), copy them aside and undo them first (`backup` in the result).
    {ok, from, to, commits, reason, rolled_back}."""
    smoke_check = smoke_check or smoke
    st = check(fetch=True, repo=repo)
    res = {"ok": False, "from": st["current"], "to": st["current"], "commits": st["commits"], "rolled_back": False,
           "reason": ""}
    if backup and not st["can_update"] and st.get("can_backup") and st["behind"] and not st["ahead"] and not st["error"]:
        try:
            res["backup"] = str(_backup_edits(st["dirty"], repo=repo, into=backup_into))
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
            res["reason"] = f"The edited files could not be backed up ({exc}); nothing was changed."
            return res
        st = check(fetch=False, repo=repo)
    if not st["can_update"]:
        res["reason"] = st["error"] or st["reason"]
        return res
    try:
        old = _out("rev-parse", "HEAD", repo=repo)
        req = _requirements_sha(repo)
        _out("merge", "--ff-only", "@{u}", repo=repo, timeout=120)
        res["to"] = _out("rev-parse", "--short", "HEAD", repo=repo)
        req_changed = _requirements_sha(repo) != req
        problem = ""
        if req_changed:
            try:
                _pip(repo)
            except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
                problem = str(exc)
        problem = problem or smoke_check(repo)
        if problem:
            _out("reset", "--hard", old, repo=repo)
            if req_changed:
                try:
                    _pip(repo)
                except (RuntimeError, OSError, subprocess.SubprocessError):
                    pass
            res.update(rolled_back=True, to=res["from"],
                       reason=f"The new version did not start ({problem}). Went back to {res['from']}; nothing else changed.")
        else:
            res["ok"] = True
            res["requirements"] = req_changed
            _version_cache.pop(str(repo or REPO), None)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        res["reason"] = str(exc)
    _log({"ts": _now(), **{k: res[k] for k in ("ok", "from", "to", "rolled_back", "reason")},
          "commits": len(res["commits"])})
    return res


def main(argv=None):
    import oscompat
    oscompat.utf8_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "version":
        v = version()
        print(f"pcb-advisor {v['commit'] or '(no git)'} {v['date'][:10]} {v['branch']}".rstrip())
        return 0
    st = check(fetch=True)
    if st["error"]:
        print(st["error"])
    if not st["behind"]:
        print(st["reason"] or "Up to date.")
        return 0
    print(f"{st['behind']} new change(s) on {st['upstream']} (this install: {st['current']}, latest: {st['latest']}):")
    for c in st["commits"]:
        print(f"  {c['sha']}  {c['date'][:10]}  {c['subject']}")
    if "--check" in args:
        return 0
    if not st["can_update"]:
        print(st["reason"])
        return 1
    res = apply()
    if res["ok"]:
        print(f"Updated {res['from']} -> {res['to']}" + (" (requirements installed again)" if res.get("requirements") else "")
              + ". Restart the server to use it.")
        return 0
    print(res["reason"])
    return 1


if __name__ == "__main__":
    sys.path.insert(0, str(REPO / "scripts"))
    raise SystemExit(main())
