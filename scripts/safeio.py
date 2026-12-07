"""Reading the student's state files without a crash taking the project down.

A crash or a full disk can cut a file anywhere, including inside a multi-byte character (every Hebrew letter is two bytes).
Reading such a file as text raises UnicodeDecodeError for the WHOLE file. Here a log is read line by line from the bytes:
a line that cannot be decoded or parsed is skipped when reading. Nothing is ever rewritten by a read: the bytes stay in the file.
A whole-file JSON that cannot be read raises DamagedFile, whose message names the file and says what to do."""
import contextlib
import errno
import json
import os
import pathlib
import shutil
import threading
import time


_WINDOWS = os.name == "nt"      # a flag (not os.name read each time) so a test can switch the retry
EXT = "\\\\?\\"          # the extended-length prefix: lifts the 259-character limit on Windows


class DamagedFile(ValueError):
    """A state file that exists but cannot be read. The message is for the student: which file, and that it was not changed."""
    def __init__(self, path, reason):
        self.path, self.reason = pathlib.Path(path), str(reason)
        super().__init__(f"{self.path.name} cannot be read ({self.reason}). The file was not changed: "
                         f"{self.path}. Restore it from a backup or move it aside, then reload the page.")


def file_of(exc):
    """The file a UnicodeDecodeError / JSONDecodeError came from, found in the frames that raised it (read_text keeps the path in
    `self`, our own readers in `path`); None when no frame holds an existing file."""
    tb = exc.__traceback__
    frames = []
    while tb:
        frames.append(tb.tb_frame)
        tb = tb.tb_next
    for fr in reversed(frames):
        for key in ("self", "path", "p", "f", "fp"):
            v = fr.f_locals.get(key)
            if isinstance(v, (str, pathlib.PurePath)):
                try:
                    if pathlib.Path(v).is_file():
                        return pathlib.Path(v)
                except (OSError, ValueError):
                    pass
    return None


def text_lines(path):
    """The non-blank lines of a text file as str; a line that is not valid UTF-8 (a torn tail) is left out of the result only."""
    out = []
    for raw in read_bytes(path).split(b"\n"):
        raw = raw.rstrip(b"\r")
        if not raw.strip():
            continue
        try:
            out.append(raw.decode("utf-8"))
        except UnicodeDecodeError:
            continue
    return out


def jsonl(path):
    """The records of a jsonl file; a line that is not valid UTF-8 or not JSON is skipped (and stays in the file)."""
    path = pathlib.Path(path)
    if not path.exists():
        return []
    out = []
    for line in text_lines(path):
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def read_bytes(path):
    """A file's bytes. A folder raises IsADirectoryError on every system (Windows says "permission denied" for it, which would look like a
    lock). On Windows an open is refused with PermissionError for a few ms while another thread or process swaps the file (os.replace in
    atomic_write_text), so that is retried (10 x 20 ms); a lock that stays still raises."""
    path = pathlib.Path(path)
    for attempt in range(10):
        if path.is_dir():
            raise IsADirectoryError(errno.EISDIR, "is a folder, not a file", str(path))
        try:
            return path.read_bytes()
        except PermissionError:
            if not _WINDOWS or attempt == 9:
                raise
            time.sleep(0.02)


def read_text(path, encoding="utf-8-sig"):
    """The text of a whole file, read as read_bytes does (UnicodeDecodeError for bytes that are not valid text, as read_text would)."""
    return read_bytes(path).decode(encoding)


def read_json(path, encoding="utf-8-sig"):
    """A whole-file JSON value. Raises DamagedFile (not UnicodeDecodeError / JSONDecodeError) when the file cannot be read."""
    path = pathlib.Path(path)
    try:
        return json.loads(read_bytes(path).decode(encoding))
    except UnicodeDecodeError as exc:
        raise DamagedFile(path, "it is not valid text: " + str(exc.reason)) from exc
    except json.JSONDecodeError as exc:
        raise DamagedFile(path, f"it is not valid JSON: {exc.msg} at line {exc.lineno}") from exc


def readable_json(path, encoding="utf-8-sig"):
    try:
        read_json(path, encoding)
        return True
    except DamagedFile:
        return False


def keep_copy(path):
    """Before a file that cannot be read is written over: a copy beside it named <file>.bad-<timestamp>. Returns the copy, or None."""
    path = pathlib.Path(path)
    if not path.is_file() or readable_json(path):
        return None
    dest = path.with_name(f"{path.name}.bad-{time.strftime('%Y%m%d-%H%M%S')}")
    n = 1
    while dest.exists():
        n += 1
        dest = path.with_name(f"{path.name}.bad-{time.strftime('%Y%m%d-%H%M%S')}-{n}")
    shutil.copy2(path, dest)
    return dest


def append_line(path, text):
    """Append one line to a log. When the file ends in a torn line (no newline), a newline is written first so the new record
    starts on its own line instead of being glued to the torn one (which would lose both)."""
    data = (text.rstrip("\n") + "\n").encode("utf-8")
    with open(path, "ab+") as fh:
        size = fh.seek(0, 2)
        if size:
            fh.seek(size - 1)
            if fh.read(1) not in (b"\n", b""):
                data = b"\n" + data
        fh.seek(0, 2)
        fh.write(data)


def long_path(path):
    """`path` in a form Windows accepts beyond 259 characters (the extended-length prefix), unchanged elsewhere and for short paths.
    The temp file of a save is longer than its target (".<pid>.<thread>.tmp"), so a target of 245-259 characters used to fail on its temp name."""
    path = pathlib.Path(path)
    if os.name != "nt":
        return path
    s = os.path.abspath(str(path))                  # a relative path is judged by its full length
    if len(s) < 240:
        return path
    if s.startswith(EXT):
        return pathlib.Path(s)
    return pathlib.Path(EXT + "UNC" + s[1:] if s.startswith("\\\\") else EXT + s)


def atomic_write_text(path, text, around=None):
    """Write `path` so a crash or a second reader never sees a half file: a temp file beside it (named per process and thread),
    then os.replace. On Windows os.replace fails with PermissionError while another process holds the file open, so it is retried
    (10 x 50 ms) and only then raised. `around` is a context manager factory (project_guard.writing) held across the replace."""
    real = pathlib.Path(path)
    path = long_path(real)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        with (around(real) if around else contextlib.nullcontext()):
            for attempt in range(10):
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:
                    if attempt < 9:
                        time.sleep(0.05)
                        continue
                    # Another program holds the target without delete sharing (OneDrive/Dropbox sync, antivirus, backup): os.replace is
                    # refused while an in-place write would still work. Never worse than writing in place: do that, and say so once.
                    path.write_text(text, encoding="utf-8")
                    try:
                        import runlog
                        runlog.event("atomic-write-refused", file=path.name, note="os.replace was refused 10 times; written in place")
                    except Exception:           # noqa: BLE001 - a log line never fails the save
                        pass
    finally:
        tmp.unlink(missing_ok=True)
