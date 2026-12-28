"""
The activity log of a project: one chronological, append-only timeline of everything that happened in it.

    projects/<p>/activity.jsonl     one JSON line per event: {"ts", "source", "kind", "data"}

source is one of
    user    what the student saw, clicked, wrote (mirrors usage-log.jsonl)
    agent   each engine turn and every tool call it made, with its input and its result
    altium  every Altium batch in full (commands with their fields, the script's log lines, seconds, ok or the error),
            and the records of altium-log.jsonl
    chat    every line written to a chat transcript (chats/<session>.jsonl)
    system  the per-stage logs the server writes (bom-log, board-log, erc-log, proposals, ...)

The existing files stay exactly as they were; this file is written beside them and is never rolled, cut or pruned.
Each string field is kept up to FIELD_MAX characters (a note says how much was cut); values of secret-named keys and
secret-looking text (API keys, bearer tokens, password=...) are hidden. Logging never breaks the app: add() never raises.

export_zip(project) builds the download: activity.jsonl, every per-project log (rolled files too), proposals and the chats,
with the user's profile folder written as C:\\Users\\<user>.
"""
import datetime as dt
import io
import json
import pathlib
import re
import threading
import zipfile

FILE = "activity.jsonl"
SOURCES = ("user", "agent", "altium", "chat", "system")
FIELD_MAX = 20000               # characters kept of one string field
MAX_ITEMS = 500                 # items kept of one list
MAX_DEPTH = 8
# a key whose value is a credential: the name ends in one of these words (tokens_in / tokens_out are counts, not secrets)
SECRET_KEY = re.compile(r"(?i)(?:^|[_\-.])(?:api[_-]?key|apikey|private[_-]?key|secret[_-]?key|token|access[_-]?token|refresh[_-]?token|password|passwd|secret|"
                        r"client[_-]?secret|cookie|set[_-]?cookie|authorization|auth|credentials?)$")
_lock = threading.Lock()


def path(project):
    import workspace
    return workspace.projects_dir() / project / FILE


def _scrub(text):
    import runlog
    return runlog._scrub(text)


def _cut(text):
    total = len(text)
    if total <= FIELD_MAX:
        return _scrub(text)
    import runlog
    window = _scrub(text[:FIELD_MAX + runlog.SCRUB_MARGIN])      # cut before scrubbing: a huge text is never scanned whole
    return window[:FIELD_MAX] + f"...[cut: {total - FIELD_MAX} more of {total} chars]"


def clean(v, depth=0):
    """A JSON-safe copy of v: strings cut at FIELD_MAX with a note, secrets hidden, lists at MAX_ITEMS."""
    if isinstance(v, str):
        return _cut(v)
    if v is None or isinstance(v, (bool, int, float)):
        return v
    if depth >= MAX_DEPTH:
        return _cut(json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (dict, list, tuple)) else str(v))
    if isinstance(v, dict):
        return {str(k): ("[hidden]" if SECRET_KEY.search(str(k)) and v[k] not in (None, "", 0, False) else clean(x, depth + 1))
                for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        items = list(v)
        out = [clean(x, depth + 1) for x in items[:MAX_ITEMS]]
        if len(items) > MAX_ITEMS:
            out.append(f"[cut: {len(items) - MAX_ITEMS} more items]")
        return out
    return _cut(str(v))


def _project_name(project):
    """The folder name of an existing project, else ''."""
    try:
        import workspace
        name = workspace.project_dir(project).name if not isinstance(project, str) or not project else project
        if workspace.safe_name(name) != name or not (workspace.projects_dir() / name).is_dir():
            return ""
        return name
    except Exception:
        return ""


def add(project, source, kind, data=None, ts=None):
    """Append one event to the project's timeline. Never raises; a project that does not exist is skipped."""
    try:
        name = _project_name(project)
        if not name:
            return None
        rec = {"ts": ts or dt.datetime.now().isoformat(timespec="milliseconds"),
               "source": source if source in SOURCES else "system", "kind": str(kind or "?"),
               "data": clean(data if data is not None else {})}
        line = json.dumps(rec, ensure_ascii=False, default=str)
        import safeio
        with _lock:
            safeio.append_line(path(name), line)
        return rec
    except Exception:
        return None


def read(project):
    import safeio
    return safeio.jsonl(path(project)) if _project_name(project) else []


# ---------------------------------------------------------------- hooks the writers call

_STORE_SOURCES = {"altium-log.jsonl": "altium"}
_NOT_MIRRORED = ("turns-log", "usage-log", FILE)      # these have their own richer hook (or are this file)


def from_store(project, filename, record):
    """store.append: a per-stage log line (bom-log, board-log, proposals, altium-log, ...) mirrored into the timeline."""
    name = pathlib.PurePath(str(filename)).name
    if name.startswith(_NOT_MIRRORED) or not (name.endswith("-log.jsonl") or name == "proposals.jsonl"):
        return
    add(project, _STORE_SOURCES.get(name, "system"), name[:-len(".jsonl")], record)


def from_usage(project, kind, fields):
    """runlog.usage: what the student saw and did. A step is the server's work; an answer is the agent's."""
    source = "system" if kind == "step" else "agent" if kind == "answer" else "user"
    add(project, source, kind, fields)


def from_chat(project, session, record):
    """session.append: one line of a chat transcript."""
    rec = record if isinstance(record, dict) else {"text": record}
    add(project, "chat", str(rec.get("role") or "message"), {"session": session, **rec})


def from_turn(project, session, kind, res, rec):
    """introspect.record: the engine turn (model, tokens, cost, ok) and then one event per tool call, in full."""
    meta = (res.get("usage") if isinstance(res, dict) else None) or {}
    summary = {k: v for k, v in (rec or {}).items() if k not in ("calls", "raw_events")}
    summary["turn_kind"] = kind
    summary["session"] = session or ""
    turn_ts = (rec or {}).get("started") or (rec or {}).get("ts")
    turn_id = f"{session or ''}@{turn_ts or ''}"
    add(project, "agent", "turn", {"turn": turn_id, **summary})
    calls = meta.get("activity_calls") or meta.get("calls") or []
    for i, c in enumerate(c for c in calls if isinstance(c, dict)):
        data = {"turn": turn_id, "n": i + 1, **{k: v for k, v in c.items() if k != "id"}}
        add(project, "agent", "tool", data, ts=c.get("ts") or None)
    if meta.get("calls_dropped"):
        add(project, "agent", "tools-not-recorded", {"turn": turn_id, "count": meta["calls_dropped"]})
    for d in meta.get("denied") or []:
        if isinstance(d, dict):
            add(project, "agent", "tool-denied", {"turn": turn_id, "tool": d.get("tool"), "input": d.get("input"), "reason": d.get("reason")})
    for ev in meta.get("raw_events") or []:
        add(project, "agent", "engine-event", {"turn": turn_id, "event": ev})


def from_altium(project, data):
    """altium bridge run_commands: one batch in full."""
    add(project, "altium", "batch", data)


# ---------------------------------------------------------------- export

def user_home(text):
    """Every user profile folder (C:\\Users\\<name>, in plain, JSON-escaped or URL form) written as C:\\Users\\<user>:
    the separators of the original are kept, so a JSON file stays valid JSON."""
    import runlog
    if not isinstance(text, str):
        return text

    def one(m):
        found = re.match(r"(?i)(.*?Users" + runlog._SEP + ")", m.group(0))
        lead = found.group(1) if found else m.group(0)
        return "C" + lead[1:] + "<user>"
    return runlog.profile_slugs(runlog._PROFILE_RE.sub(one, text))


def export_files(project):
    """[(arcname, path)] of what the export holds: the timeline, every per-project log (rolled too), proposals and the chats."""
    import workspace
    base = workspace.projects_dir() / project
    out = []
    if (base / FILE).is_file():
        out.append((FILE, base / FILE))
    logs = sorted({*base.glob("*-log.jsonl"), *base.glob("*-log.*.jsonl"), base / "proposals.jsonl"})
    out += [(f"logs/{f.name}", f) for f in logs if f.is_file()]
    if (base / "chats").is_dir():
        out += [(f"chats/{f.relative_to(base / 'chats').as_posix()}", f) for f in sorted((base / "chats").rglob("*")) if f.is_file()]
    return out


README = """PCB Advisor activity log of one project (made on this computer; nothing was sent).

activity.jsonl     everything in time order, one JSON line per event: ts, source (user | agent | altium | chat | system), kind, data.
                   agent "turn" lines are followed by one "tool" line per tool call of that turn (input and result in full,
                   each field up to 20000 characters). altium "batch" lines hold every Altium run in full.
logs/              the per-project logs as the app keeps them (usage, turns, altium, bom, board, erc, library, supply, ...)
chats/             the chat transcripts
Secrets are hidden; the user's profile folder is written as C:\\Users\\<user>.
"""


def export_zip(project):
    """The export as zip bytes. Raises ValueError for a project that does not exist."""
    name = _project_name(project)
    if not name:
        raise ValueError(f"no such project: {project}")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", README)
        for arc, f in export_files(name):
            try:
                data = f.read_bytes()
            except OSError as exc:
                z.writestr(arc + ".error.txt", str(exc))
                continue
            try:
                z.writestr(arc, user_home(data.decode("utf-8")))
            except UnicodeDecodeError:
                z.writestr(arc, data)
    return buf.getvalue()
