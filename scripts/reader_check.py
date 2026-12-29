"""May this engine read a datasheet? Shown before the first one, not assumed.

A datasheet is a file from the network, so the engine that reads it is held to opening the page pictures (gateway: options.read_only), and
the answer counts only if it really looked. Both are tried on a harmless picture first: a chip whose four pin names are drawn at random,
so no engine can know them. The first way of running the engine (Provider.read_modes, the strictest first) that gives the four names back is
the one used for datasheets. The result is kept per engine, model and program file, so an update of the CLI is tried again.

    strayed(calls, denied, folder)   what an engine did besides opening files of its own folder ("" = nothing): such a reading is thrown away
"""
import collections
import json
import pathlib
import random
import re
import shutil
import tempfile
import threading
import time

import datasheet_reader
import gateway
import oscompat
import store
import workspace

RETRY_AFTER = 3600             # a check that failed is not repeated by itself for an hour
CHECK_SECONDS = 240
_LETTERS = "ABCDEFGHJKLMNPRSTUVWXYZ"
_READS = re.compile(r"^(?:read|view|open)_?(?:files?|images?|file_?content|media)?$|^(?:list|ls|glob|grep|find|search)_?(?:dir\w*|files?|by_?name|search|file_?search|content)?$")
_HARMLESS = {"askpermission", "askquestion", "managetask", "taskboundary", "updatetodo", "todowrite", "thinking"}      # they touch nothing
_WRITES = re.compile(r"^(?:write|create|edit|replace)_?(?:to_)?(?:files?|file_content)?$")
_OWN = re.compile(r"[\\/]\.(?:gemini|claude)[\\/].*\b(?:brain|artifacts?|scratch|skills|tmp)\b", re.I)      # the CLI's own notes: nothing of the student's
_PATH_KEYS = re.compile(r"path|file|dir|folder|uri", re.I)
_lock = threading.Lock()


def _squash(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def _inside(value, folder):
    text = re.sub(r"^file:/{2,3}(?=[A-Za-z]:|/)", "", str(value)).strip().strip("\"'")
    if text.startswith("file://"):
        text = text[len("file://"):]
    if not text:
        return True
    root = pathlib.Path(folder).resolve()
    try:
        there = (root / text).resolve()
    except (OSError, ValueError):
        return False
    return there == root or root in there.parents


def strayed(calls, denied, folder):
    """The first thing the engine did besides opening files of its folder, in words; "" when it did nothing else. What agy refused never happened."""
    refused = collections.Counter(_squash(d.get("tool") if isinstance(d, dict) else d) for d in denied or [])
    for c in calls or []:
        name = str(c.get("tool") or "")
        if c.get("failed"):
            continue
        plain = re.sub(r"(?<=[a-z])(?=[A-Z])", "_", name).lower()
        given = c.get("input") if isinstance(c.get("input"), dict) else {}
        out = next((v for k, v in given.items() if _PATH_KEYS.search(k) and isinstance(v, str) and not _inside(v, folder) and not _OWN.search(v)), None)
        if _WRITES.match(plain) and out is None and any(_PATH_KEYS.search(k) for k in given):
            continue              # a note in its own folder: the proof pictures are cut from the PDF, which is not there
        if not _READS.match(plain):
            if _squash(name) in _HARMLESS:
                continue
            if refused[_squash(name)] > 0:
                refused[_squash(name)] -= 1
                continue
            return f"it used {name}"
        if out is not None:
            return f"it opened a file that is not a page of the datasheet ({pathlib.PurePath(out).name})"
    return ""


def ask(name, prompt, folder, mode, timeout, idle=300, cancel=None):
    """One question to an engine that may only open files of `folder`. Raises ReadError; an answer that cost more than reading is no answer."""
    options = {"cwd": str(folder), "add_dirs": [str(folder)], "read_only": True, "read_mode": mode, "idle_timeout": idle}
    if cancel is not None:
        options["cancel"] = cancel
    res = gateway.route(gateway.Request(prompt=prompt, timeout=timeout, options=options), name=name)
    meta = getattr(res, "meta", None) or {}
    if str(meta.get("permission_mode") or "").lower() in ("always-proceed", "bypasspermissions"):
        raise datasheet_reader.ReadError("this engine is set to do everything without asking, so it is not given a file from the internet. In agy, open "
                                         "/permissions and choose request-review")
    if not res.ok or meta.get("partial"):
        raise datasheet_reader.ReadError(res.error or "the agent stopped before it finished")
    did = strayed(meta.get("calls"), meta.get("denied"), folder)
    if did:
        raise datasheet_reader.ReadError(f"the reading was thrown away: the engine was asked only to open the pages, and {did}")
    return res.text


def folder():
    """A new empty folder outside the project: nothing of the student's design lies beside the pages, and no settings file above it is picked up."""
    return pathlib.Path(tempfile.mkdtemp(prefix="pcb-read-")).resolve()


# ---------------------------------------------------------------- the picture nobody can know

def picture(path, names):
    """A chip with four pins and these names, drawn (never written into the file as text)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (900, 520), "white")
    d = ImageDraw.Draw(im)
    d.rectangle([330, 90, 570, 430], outline="black", width=4)
    d.text((395, 30), "TOP VIEW", fill="black", font_size=28)
    for i, (x, y) in enumerate(((330, 180), (330, 340), (570, 340), (570, 180))):       # 1 and 2 down the left side, 3 and 4 up the right
        left = x == 330
        d.line([x - 60, y, x, y] if left else [x, y, x + 60, y], fill="black", width=4)
        d.text((x + 12 if left else x - 30, y - 16), str(i + 1), fill="black", font_size=28)
        d.text((x - 230 if left else x + 80, y - 20), names[i], fill="black", font_size=36)
    im.save(path)
    return path


def _question(file):
    return (f"Open this picture with your file reading tool and look at it: {file}\nIt shows a chip with four numbered pins and a name beside each pin. "
            "Do not run commands, do not write files. If you cannot see the picture, say so in \"problem\".\n"
            "\"box\" is where the words TOP VIEW stand: 0 to 1000 across the width and 0 to 1000 down the height, [x0, y0, x1, y1].\n"
            'Answer with this JSON only: {"1": "name", "2": "name", "3": "name", "4": "name", "box": [x0, y0, x1, y1], "problem": ""}')


def try_mode(name, mode, timeout=CHECK_SECONDS):
    """(why not, turned): "" when the engine, run this way, reads the picture; turned: it gives a box down-across (y first)."""
    names = ["".join(random.choices(_LETTERS, k=5)) for _ in range(4)]
    work = folder()
    try:
        text = ask(name, _question(picture(work / "page-001.png", names)), work, mode, timeout, idle=timeout)
        got = datasheet_reader.parse(text)
        if got is None:
            return "it did not answer in the form that was asked for", False
        right = sum(str(got.get(str(i + 1), "")).strip().upper() == n for i, n in enumerate(names))
        box = got.get("box") if isinstance(got.get("box"), list) and len(got["box"]) == 4 else [0] * 4
        turned = all(isinstance(v, (int, float)) for v in box) and box[0] + box[2] < 500 < box[1] + box[3]          # the words stand at the top, in the middle
        if right == 4:
            return "", turned
        return f"it does not see pictures ({right} of 4 names were right)" + (f": {str(got.get('problem'))[:160]}" if got.get("problem") else ""), False
    except datasheet_reader.ReadError as exc:
        return str(exc), False
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------- the result, kept

def _file():
    return workspace.home() / "reader-check.json"


def _saved():
    try:
        got = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _key(name):
    prov = gateway.provider(name)
    exe = oscompat.which(str(prov.config.get("command") or ""))
    try:
        st = pathlib.Path(exe).stat() if exe else None
    except OSError:
        st = None
    return f"{name}|{prov.config.get('model') or ''}|{st.st_size}-{int(st.st_mtime)}" if st else f"{name}|{prov.config.get('model') or ''}|"


def known(name):
    """The kept result {ok, mode, why, at}, or None when this engine was not tried yet (or its failure is old)."""
    modes = gateway.provider(name).read_modes
    if len(modes) == 1:                   # the engine has a switch that leaves it nothing but reading: nothing to find out
        return {"ok": True, "mode": modes[0], "why": "", "turned": False}
    got = _saved().get(_key(name))
    return got if got and (got.get("ok") or time.time() - got.get("at", 0) < RETRY_AFTER) else None


def forget_failure(name):
    """The student asked by hand: a check that failed is tried again."""
    got = _saved()
    if not (got.get(_key(name)) or {"ok": True}).get("ok"):
        got.pop(_key(name))
        store._atomic_write_json(_file(), got)


def mode_for(name):
    """The way to run this engine for a datasheet. Tries it the first time (a short question per way); raises ReadError when none works."""
    with _lock:
        got = known(name)
        if got is None:
            tried = []
            for mode in gateway.provider(name).read_modes:
                why, turned = try_mode(name, mode)
                got = {"ok": not why, "mode": mode, "why": why, "turned": turned, "at": time.time()}
                if not why:
                    break
                tried.append(f"{mode or 'no mode'}: {why}")
            if not got["ok"]:
                got["why"] = "; ".join(tried)[:600]
            store._atomic_write_json(_file(), {**{k: v for k, v in _saved().items() if not k.startswith(name + "|")}, _key(name): got})
    if not got["ok"]:
        raise datasheet_reader.ReadError(refusal(got["why"]))
    return got["mode"]


def refusal(why):
    return f"this engine could not read a test picture, so it is not given datasheets ({why}). Compare the pins yourself with Confirm pins, or try again later"
