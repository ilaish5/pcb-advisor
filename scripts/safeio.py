"""Reading the student's state files without a crash taking the project down.

A crash or a full disk can cut a file anywhere, including inside a multi-byte character (every Hebrew letter is two bytes).
Reading such a file as text raises UnicodeDecodeError for the WHOLE file. Here a log is read line by line from the bytes:
a line that cannot be decoded or parsed is skipped when reading. Nothing is ever rewritten by a read: the bytes stay in the file.
A whole-file JSON that cannot be read raises DamagedFile, whose message names the file and says what to do."""
import json
import pathlib
import shutil
import time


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
    for raw in pathlib.Path(path).read_bytes().split(b"\n"):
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


def read_json(path, encoding="utf-8"):
    """A whole-file JSON value. Raises DamagedFile (not UnicodeDecodeError / JSONDecodeError) when the file cannot be read."""
    path = pathlib.Path(path)
    try:
        return json.loads(path.read_bytes().decode(encoding))
    except UnicodeDecodeError as exc:
        raise DamagedFile(path, "it is not valid text: " + str(exc.reason)) from exc
    except json.JSONDecodeError as exc:
        raise DamagedFile(path, f"it is not valid JSON: {exc.msg} at line {exc.lineno}") from exc


def readable_json(path, encoding="utf-8"):
    try:
        read_json(path, encoding)
        return True
    except DamagedFile:
        return False


def keep_copy(path):
    """Before a file that cannot be read is written over: a copy beside it named <file>.bad-<timestamp>. Returns the copy, or None."""
    path = pathlib.Path(path)
    if not path.is_file() or readable_json(path, "utf-8-sig"):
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
