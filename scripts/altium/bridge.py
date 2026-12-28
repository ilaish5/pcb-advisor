#!/usr/bin/env python3
"""
Two-way link to a running Altium Designer: create the project, add documents, draw a schematic skeleton.

    python scripts/altium/bridge.py status
    python scripts/altium/bridge.py new-project <project>      PrjPcb + one PcbDoc + one SchDoc per sheet, linked
    python scripts/altium/bridge.py add-sheet <project> <name> | add-pcb <project>
    python scripts/altium/bridge.py skeleton <project> [<sheet>]  title block, parameters, one text frame per section;
                                                                 no components, safe to repeat
    python scripts/altium/bridge.py draw-schematic <project> [<sheet>] [--replace]
                                                                 the netlist drawn as a schematic: parts from the project SchLib,
                                                                 a stub + net label / power port per pin, checked after the save
    python scripts/altium/bridge.py import-rules <project>       the advisor's rule set into the linked PcbDoc, by rule name
    python scripts/altium/bridge.py run-outjob <project>         Gerber, NC drill, BOM, pick and place into the outputs folder
    python scripts/altium/bridge.py open <project>
    python scripts/altium/bridge.py build-library <project>      the project's Altium library (SchLib, PcbLib, 3D, LibPkg,
                                                                 compiled IntLib, installed and added to the Altium
                                                                 project as a project library) next to the Altium project

How: Altium runs a DelphiScript from scripts/altium/bridge/ (`X2.EXE -RScriptingSystem:RunScript(...)`); the request
and the answer go through files in a fixed folder. The script mechanism is adapted from altium-mcp (MIT, Copyright (c)
2025 Siddharth Ahuja, see bridge/LICENSE-altium-mcp). A script runtime error leaves Altium's script executor paused;
we notice (the script never starts or stops logging), release it with `X2.EXE -REditScript:Stop` and say so.

import-rules adds or updates the rules the preset, the Rules tab's extra rules and rules-off.json call for (matched by
name; the student's own rules are never deleted) and reads the PcbDoc back to confirm. run-outjob adds our OutJob
(scripts/outjob.py) to the project when it has none, then runs its Folder Structure containers.

build-library turns library/build/ (scripts/partlib.py prepare, run first when it is stale) into
<altium project>/Library/<Project>-Lib.SchLib / .PcbLib / 3D/*.step / .LibPkg and the IntLib, always from the shipped
templates (bridge/templates), so a rebuild never duplicates parts, then reads the files back to count and check them.

Only the server changes Altium: the CLI above is for the person running the tool, and an agent working in the student's
shell gets "Altium changes go through actions". Developers set PCB_ADVISOR_DEV=1 to use the writing operations by hand.

Every write copies the files it will change into <altium project>/.advisor-backup/<time>/ first (undo = copy back)
and is logged in the advisor project's altium-log.jsonl. Windows with Altium Designer only; elsewhere every
operation says so instead of failing obscurely. Components and routes are never touched.
"""
import argparse
import configparser
import datetime as dt
import json
import math
import ntpath
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from html.parser import HTMLParser

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import board_layers  # noqa: E402
import jlc_upload  # noqa: E402
import outjob  # noqa: E402
import partlib  # noqa: E402
import partlib_mech  # noqa: E402
import partlib_order  # noqa: E402
import progress  # noqa: E402
import project as project_mod  # noqa: E402
import rule_kinds  # noqa: E402
import rules as rules_mod  # noqa: E402
import runlog  # noqa: E402
import store  # noqa: E402
from names_text import names_list, sentence  # noqa: E402
import violation_pairs as vp  # noqa: E402
import workspace  # noqa: E402
from altium import AltiumReadError, foreground, layout, registry, winproc  # noqa: E402
from altium.lib import read_pcblib, read_schlib  # noqa: E402
from altium.prjpcb import read_prjpcb as _read_prjpcb  # noqa: E402
from altium.schdoc import read_schdoc  # noqa: E402

BRIDGE_DIR = pathlib.Path(__file__).resolve().parent / "bridge"
SCRIPT_PROJECT = BRIDGE_DIR / "AdvisorBridge.PrjScr"      # the shipped source; Altium runs a staged copy (stage_script)
SCRIPT_FILES = ("AdvisorBridge.PrjScr", "AdvisorBridge.pas")
STAGE_PREFIX = "AdvisorBridge-"
STAGE_KEEP = 2
EXCHANGE = pathlib.Path(os.environ.get("PUBLIC") or r"C:\Users\Public") / "pcb-advisor-bridge"   # the .pas uses the same
TAG = "[advisor]"                       # first word of every text frame we draw; how a re-run finds its own frames
BACKUP_DIR = ".advisor-backup"
MIN_PRJPCB = "[Design]\r\nVersion=1.0\r\n"      # Altium fills in the rest when it saves
_lock = threading.Lock()


class BridgeError(ValueError):      # a ValueError, so apply_actions reports it as a refused action
    pass


def _then(text, more):
    """One sentence, then the next: `text` ends in a period before `more` is added (live 21/12: "...or use fewer parts The board ...")."""
    more = str(more or "").strip()
    return sentence(text) + (" " + more if more else "")


UNSAVED_HOW = " Press Save in Altium here, or click the PCB tab in Altium and press Ctrl+S, then run the step again."


class SaveNotDone(BridgeError):
    """C18: Altium was sent the save and the save did not happen. `short` is the sentence without the by-hand words; `by_hand` is the plain
    fallback (kept in str(exc)). `save_offer`: the page offers one button that saves through the bridge and runs the step again."""
    save_offer = True

    def __init__(self, short, by_hand, kind="sheets"):
        super().__init__(short + " " + by_hand)
        self.short, self.by_hand, self.save_kind = short, by_hand, kind


class BoardUnsaved(BridgeError):
    """The board is open in Altium with unsaved changes: nothing was changed. `save_offer`: the page offers Save in Altium (one click)."""
    save_offer = True


def _more(items, n):
    """A list for the student: the first n, then "and N more". Never a bare "..." that a cut label turns into "... …"."""
    return names_list(items, n)       # the shared helper (names_text): one rule for every list the student reads


def unsaved_error(text):
    """The refusal for unsaved changes, with how to clear it (once): Save in Altium on the page, or Ctrl+S in Altium. One wording for every
    place that refuses on them (the script's own ERR line, the stack and outline steps)."""
    t = str(text).strip()
    for junk in ("save or close it first (click the PCB tab in Altium and press Ctrl+S). ", "save or close it first. ", "save or close it first; "):
        t = t.replace(junk, "")
    if "Ctrl+S" not in t:
        t = t.rstrip(".") + "." + UNSAVED_HOW
    return BoardUnsaved(t)


LOCK_WAIT = 1800        # the longest wait for another program's Altium step (its own limits end it long before)


class _ExchangeLock:
    """One advisor process at a time on the exchange folder (the server, the command line and an agent all write the same
    request.txt). A byte lock on <exchange>\\bridge.lock: Windows releases it when its process ends, so a crashed one never leaves
    it held. Where there is no msvcrt (no Altium either) it locks nothing. Ported from altium-mcp (MIT), server/exchange_lock.py,
    commit c0f86da."""

    def __enter__(self):
        self._file = None
        try:
            import msvcrt
        except ImportError:
            return self
        EXCHANGE.mkdir(parents=True, exist_ok=True)
        f = open(EXCHANGE / "bridge.lock", "a+b")
        t0 = None
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                t0 = t0 or time.time()
                waited = time.time() - t0
                if waited >= LOCK_WAIT:
                    f.close()
                    raise BridgeError("**Another advisor program is still using Altium** - nothing was sent. Let it finish (or close it), "
                                      "then run the step again.")
                report_progress({"text": "Waiting for another advisor step in Altium to finish", "elapsed": round(waited, 1), "quiet_s": 0})
                time.sleep(0.5)
        self._file = f
        return self

    def __exit__(self, *exc):
        f, self._file = self._file, None
        if f is not None:
            try:
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            f.close()
        return False


# The refusals a retry may fix without asking again (W3): the server assigns the code where it raises, never infers it from the
# wording. Frozen: a new code is a new consent decision (pinned by test_agent_retry).
NEUTRAL_CODES = frozenset({"pins.unmapped", "sheet.too_big", "prereq.library_not_built", "prereq.no_project", "prereq.no_netlist",
                           "prereq.rules_not_imported"})


class Refusal(BridgeError):
    """The router refused before it touched the board (parts off the board, no inner-layer rest run): a caller that wants to go on with another
    engine must stop on it and show the same message."""


class Fixable(BridgeError):
    """A refusal with a server-assigned code from NEUTRAL_CODES: the fix changes how the action runs, not what or whether."""

    def __init__(self, code, message):
        if code not in NEUTRAL_CODES:
            raise ValueError(f"not a neutral code: {code}")
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------- Altium side

def _host_check():
    """Refuse first, write nothing: the bridge works only on Windows (new_project asks before it makes a folder or a file)."""
    if sys.platform != "win32":
        raise BridgeError("The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows.")


def _exe():
    _host_check()
    path = workspace.get("altium.install_path", "")
    if path and (pathlib.Path(path) / "X2.EXE").is_file():
        return str(pathlib.Path(path) / "X2.EXE")
    for inst in registry.find_installs():
        if inst.get("exe"):
            return inst["exe"]
    raise BridgeError("Altium Designer was not found. Set its folder in Settings (altium.install_path).")


def stage_root():
    """Where the content-addressed script copies live (not the install folder: that one is replaced by updates)."""
    base = os.environ.get("LOCALAPPDATA") or str(pathlib.Path.home() / "AppData" / "Local")
    return pathlib.Path(base) / "pcb-advisor" / "script-stage"


def stage_script(src_dir=None, root=None, keep=STAGE_KEEP):
    """Copy AdvisorBridge.PrjScr + .pas into <root>/AdvisorBridge-<sha12 of both>/ and return the staged .PrjScr path.
    Altium keeps the compiled script of a script project it has opened, so a changed .pas under the same path is never
    reloaded (new commands fail as 'unknown command'). A different content gives a different project path, which Altium
    loads fresh. Same content -> same path (nothing copied twice). Older staged folders beyond `keep` are deleted
    (newest by use first; the one just staged always stays)."""
    import hashlib
    src_dir = pathlib.Path(src_dir) if src_dir else BRIDGE_DIR
    root = pathlib.Path(root) if root else stage_root()
    h = hashlib.sha256()
    for name in SCRIPT_FILES:
        f = src_dir / name
        if not f.is_file():
            raise BridgeError(f"bridge script missing: {f}")
        h.update(name.encode("ascii") + b"\x00" + f.read_bytes() + b"\x00")
    dest = root / f"{STAGE_PREFIX}{h.hexdigest()[:12]}"
    if not all((dest / n).is_file() for n in SCRIPT_FILES):
        tmp = root / f".tmp-{os.getpid()}-{time.time_ns()}"
        tmp.mkdir(parents=True, exist_ok=True)
        try:
            for name in SCRIPT_FILES:
                shutil.copy2(src_dir / name, tmp / name)
            if dest.exists():
                shutil.rmtree(dest, ignore_errors=True)
            tmp.rename(dest)
        except OSError:
            shutil.rmtree(tmp, ignore_errors=True)
            if not all((dest / n).is_file() for n in SCRIPT_FILES):
                raise
    try:
        os.utime(dest, None)            # "last used", so cleanup keeps the copies still in use
        olds = sorted((d for d in root.iterdir() if d.is_dir() and d.name.startswith(STAGE_PREFIX) and d != dest),
                      key=lambda d: d.stat().st_mtime, reverse=True)
        for d in olds[max(0, keep - 1):]:
            shutil.rmtree(d, ignore_errors=True)
    except OSError:
        pass
    return dest / "AdvisorBridge.PrjScr"


def _running():
    return bool(_x2_pids())


def _x2_pids():
    """The process ids of the running X2.EXE (a set); None when the process list cannot be read."""
    try:
        return winproc.pids_by_name("X2.EXE")
    except Exception:        # noqa: BLE001 - an unreadable process list is "not known", never an error of its own
        return None


def _altium_gone(depends):
    """True when every X2.EXE process in `depends` (the Altium a script runs in) has exited. False when nothing is known: an empty set
    (none seen) or a process list that cannot be read is never taken for a crash."""
    if not depends:
        return False
    now = _x2_pids()
    return now is not None and not (set(depends) & now)


def _crashed(commands, depends, where):
    """The script's Altium is gone: logged (run log and the project's activity, source altium kind crash) and said in plain words."""
    project = getattr(runlog.ctx, "project", "") or ""
    info = {"commands": [str(c[0]) for c in commands if c], "pids": sorted(depends), "while": where}
    runlog.event("altium-crash", project=project, **info)
    try:
        import activity
        activity.add(project, "altium", "crash", info)
    except Exception:        # noqa: BLE001 - the log never stops the answer
        pass
    flag_path("start").unlink(missing_ok=True)       # nothing runs any more: the run is not "in progress"
    (EXCHANGE / "request.txt").unlink(missing_ok=True)
    err = BridgeError(ALTIUM_CRASHED)
    err.crashed = True
    return err


def _note_unreadable(commands):
    runlog.event("x2-process-list", readable=False, commands=[str(c[0]) for c in commands],
                 why="the list of running processes could not be read: the check for a second Altium and the ownership record were skipped")
    PREFLIGHT_NOTES.append((getattr(runlog.ctx, "project", "") or "", "**I could not read the list of running programs** - the check that no second "
                            "Altium has opened was skipped for this step, and Altium will not be closed for you if it hangs."))
    del PREFLIGHT_NOTES[:-50]


def _new_x2(before, launcher=None):
    """The X2.EXE processes that are new since `before` (a set) other than the launcher process itself, sorted; [] when the process list
    cannot be read. A launch into a running Altium makes the launcher process hand its request over and EXIT: it is judged by that
    (see _run_commands), never by a timer. A cold start makes the one Altium. Any other new X2.EXE is a second Altium, which has its
    own script executor and its own documents: nothing it answers is an answer of the Altium the project is open in."""
    now = _x2_pids()
    if now is None or before is None:
        return []
    own = getattr(launcher, "pid", None)
    return sorted(now - before - ({own} if own else set()))


def _windowed(pids):
    """The processes among `pids` that own a visible, titled top-level window: an Altium the student can see and close. A launcher that
    waits to hand its RunScript over to a busy Altium has none (live 21/12: four Routes failed as "a second Altium" while only one
    Altium was open: the first launch of a run waited for an Altium that had not taken it yet, and the second launch was answered)."""
    pids = set(pids or ())
    return {w.get("pid") for w in _x2_windows() if w.get("pid") in pids and w.get("visible") and not w.get("owner") and w.get("title")}


def _let_go(proc, why):
    """A launch of ours that is still alive with no window of its own: the RunScript that waits to be handed over. It is ended (it is our
    own process; a late hand-over would run a request that is not its own) and logged; nobody is told to close a window that is not there."""
    try:
        proc.terminate()
    except Exception:        # noqa: BLE001 - it ended by itself meanwhile
        pass
    runlog.event("x2-launcher-ended", project=getattr(runlog.ctx, "project", "") or "", pid=getattr(proc, "pid", None), why=why)


def _ok_only(parts):
    """True for a box whose only button is OK (the script error box: "[TMessageForm] Error: OK"). Any other box (Yes/No/Cancel,
    "Save changes?") is a question for the owner: Enter would pick its default button, so nothing is ever pressed on it."""
    return bool(parts) and all(str(t).replace("&", "").strip().lower() == "ok" for t in parts)


def _dialog_boxes():
    """Every visible dialog box owned by X2.EXE: class #32770 or TMessageForm. One dict each: hwnd, cls, line "[class] title: texts"
    (the texts are the child windows' captions, the buttons; a message drawn as a label is not readable) and ok_only.
    Looks only. [] when Altium is not running or this is not Windows."""
    try:
        import ctypes
        from ctypes import wintypes
        pids = _x2_pids() or set()
        user32 = ctypes.windll.user32
        found = []

        def text_of(hwnd):
            buf = ctypes.create_unicode_buffer(1024)
            user32.GetWindowTextW(hwnd, buf, 1024)
            return buf.value.strip()

        def describe(hwnd, cls):
            parts, buttons = [], {}

            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def child(h, _):
                t = text_of(h)
                if t:
                    parts.append(t)
                    buttons[t] = h
                return True
            user32.EnumChildWindows(hwnd, child, 0)
            return {"hwnd": hwnd, "cls": cls, "line": f"[{cls}] {text_of(hwnd)}: " + " / ".join(parts), "ok_only": _ok_only(parts),
                    "title": text_of(hwnd), "buttons": buttons}

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                cls = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(hwnd, cls, 64)
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if cls.value in ("#32770", "TMessageForm") and pid.value in pids:
                    found.append(describe(hwnd, cls.value))
            return True

        user32.EnumWindows(each, 0)
        return found
    except Exception:
        return []


STOP_REQUESTED = "Stop requested: I will stop right after this step."      # said after the window's own line (the script is still running inside Altium)
SIGN_IN_OPEN = "Altium is showing its Sign In window: sign in to Altium (or choose to work offline) so it stops asking, then click again."
_BUSY_BOX = re.compile(r"another instance of\b.{0,40}\bbut it is busy", re.I)
_DIALOG_CLASSES = ("#32770", "TMessageForm")     # message boxes: the foreign-box path owns them, never the modal check


def _x2_windows():
    """Every top-level window of X2.EXE as {hwnd, title, cls, visible, enabled, owner}. Looks only. [] when Altium is not running or this is
    not Windows."""
    try:
        import ctypes
        from ctypes import wintypes
        pids = _x2_pids() or set()
        user32 = ctypes.windll.user32
        user32.GetWindow.restype = wintypes.HWND
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                cls, title = ctypes.create_unicode_buffer(128), ctypes.create_unicode_buffer(512)
                user32.GetClassNameW(hwnd, cls, 128)
                user32.GetWindowTextW(hwnd, title, 512)
                found.append({"hwnd": hwnd, "pid": pid.value, "title": title.value.strip(), "cls": cls.value, "visible": bool(user32.IsWindowVisible(hwnd)),
                              "enabled": bool(user32.IsWindowEnabled(hwnd)), "owner": int(user32.GetWindow(hwnd, 4) or 0),    # 4 = GW_OWNER
                              "tool": bool(user32.GetWindowLongW(hwnd, -20) & 0x80)})       # -20 = GWL_EXSTYLE, 0x80 = WS_EX_TOOLWINDOW
            return True
        user32.EnumWindows(each, 0)
        return found
    except Exception:       # noqa: BLE001 - unreadable windows answer nothing
        return []


_OWN_DIALOGS = ("TSitusSetup",)       # the autorouter's dialog is pressed by altium/situs.py a moment after it opens: not a window that blocks the step


def modal_blocker(windows):
    """The plain sentence for a window of Altium that blocks it, or "". Narrow on purpose (a false positive blocks every step; when in doubt
    it says nothing): a modal is a visible, enabled, titled window OWNED BY a visible top-level Altium window that is disabled. A window
    titled "Sign In" is named as such; any other is named by its title, but only when no message box (#32770 / TMessageForm) is open (the
    box path owns that case) and the window is not a tool window. Pure: `windows` is _x2_windows(). Nothing is ever closed or pressed."""
    # the live Sign In window (HwndWrapper) is a top-level window the main one does not own: it counts only with evidence that Altium is held (a
    # visible top-level Altium window is disabled); a visible, harmless Sign In next to an enabled main window blocks nothing
    if (any(w.get("visible") and not w.get("owner") and (w.get("title") or "").strip().lower() == "sign in" for w in windows)
            and any(w.get("visible") and not w.get("enabled", True) and not w.get("owner") and w.get("title") for w in windows)):
        return SIGN_IN_OPEN
    if any(w.get("visible") and w.get("cls") in _DIALOG_CLASSES for w in windows):
        return ""
    off = {w["hwnd"] for w in windows if w.get("visible") and not w.get("enabled", True) and not w.get("owner") and w.get("title")}
    owned = [w for w in windows if w.get("visible") and w.get("enabled", True) and w.get("owner") in off and w.get("title")
             and not w.get("tool") and w.get("cls") not in _OWN_DIALOGS]
    for w in owned:
        if w["title"].strip().lower() == "sign in":
            return SIGN_IN_OPEN
    if owned:
        return f"Altium has a window open that blocks it ({owned[0]['title'][:60]}): close it, then click again."
    return ""


def busy_instance_box(text):
    """True for Altium's "There is another instance of ... but it is busy" box: the symptom of a modal window (seen live: Sign In)."""
    return bool(_BUSY_BOX.search(" ".join(str(text).split())))


def plain_blocker(windows, boxes):
    """What the student reads when Altium did not start a script: the modal window if one is open, else (when a "busy" box was shown) the same
    kind of sentence without a title. "" when neither. The raw box text stays in the log, never in this sentence."""
    named = modal_blocker(windows)
    if named:
        return named
    if any(busy_instance_box(b) for b in boxes):
        return "Altium has a window open that blocks it: close it, then click again."
    return ""


MODAL_WORDS = re.compile(r"sign in window|window open that blocks it", re.I)
_PURE_REFUSAL = re.compile(re.escape(SIGN_IN_OPEN) + r"|Altium has a window open that blocks it( \([^)]*\))?: close it, then click again\.")


SIGN_IN_SEEN = {"episodes": 0, "open": False}       # Sign In windows seen holding Altium (a window that stays open is ONE episode); read by the setup check


_SIGN_IN_FILE = ".signin-episodes"      # in the projects folder (like .last-project): the count survives a server restart


def _episodes_file():
    return workspace.projects_dir() / _SIGN_IN_FILE


def _load_episodes():
    """Fold the stored count in once per process. Never raises: a missing or unreadable file is a count of 0."""
    if SIGN_IN_SEEN.get("loaded"):
        return
    SIGN_IN_SEEN["loaded"] = True
    try:
        SIGN_IN_SEEN["episodes"] += max(0, int(_episodes_file().read_text(encoding="utf-8").strip() or 0))
    except (OSError, ValueError):
        pass


def note_sign_in(said):
    """Count the Sign In window the checks above saw: an episode starts when it was not the last thing seen. Never raises."""
    now = said == SIGN_IN_OPEN
    if now and not SIGN_IN_SEEN["open"]:
        _load_episodes()
        SIGN_IN_SEEN["episodes"] += 1
        try:
            _episodes_file().write_text(str(SIGN_IN_SEEN["episodes"]), encoding="utf-8")
        except OSError:
            pass
    SIGN_IN_SEEN["open"] = now


def sign_in_episodes():
    _load_episodes()
    return SIGN_IN_SEEN["episodes"]


def modal_now():
    """The sentence of the window of Altium's own that blocks it right now ("" when none, or when it cannot be looked at: a failed look never
    holds a run). Looks only; the same evidence rule as modal_blocker."""
    try:
        said = modal_blocker(_x2_windows())
    except Exception:  # noqa: BLE001 - not knowing is not a reason to wait
        return ""
    note_sign_in(said)
    return said


def modal_refusal(exc):
    """How a stopped step relates to a blocking window: "pure" (the refusal before anything was written: re-running the step is always safe),
    "mixed" (the step stopped for that window after it had written: the words carry the half-changed advice) or "" (some other failure)."""
    text = str(exc)
    if _PURE_REFUSAL.fullmatch(text.strip()):
        return "pure"
    return "mixed" if MODAL_WORDS.search(text) else ""


def hold_for_modal():
    """Before a script is launched: when this thread's run has a gate that can wait (a button / agent run), wait here while a window of Altium's
    own is open and go on when it closes. That is the SAME wait as before the step (serve._modal_wait): a step of several scripts (Place: check,
    place, save, check again) meets the window between two of them as well, and must not give up its half-done board for it. Nothing is
    written or launched while waiting, so going on is always safe. Without a gate (a caller that cannot wait) nothing happens here."""
    wait = getattr(getattr(_PROGRESS, "gate", None), "wait", None)
    if wait:
        wait()


def check_no_modal():
    """Before any bridge step: refuse (BridgeError, plain sentence) while a modal window of Altium's own is open. Nothing is closed."""
    wins = _x2_windows()
    said = modal_blocker(wins)
    note_sign_in(said)
    if said:
        runlog.event("altium-modal-window", project=getattr(runlog.ctx, "project", "") or "", text=said,
                     windows=[f"{w.get('cls')}: {w.get('title')}" for w in wins if w.get("visible")][:12])
        raise BridgeError(said)


# Altium's own offers to install updates are Yes / No boxes that come up by themselves some seconds after it starts and hold every
# later step (seen live 29/11, one after the other: "There is an update 26.12.2.9 available for Altium Designer. Would like to review
# and install it?" and "There are new versions of extensions available. Would like to review and install them?"). They are the only
# questions answered for the student, with No (nothing is installed), and only when the box's text was read and says one of them.
_UPDATE_OFFER = re.compile(r"there is an update\b.{0,30}\bavailable for altium designer\b.{0,40}\breview and install it"
                           r"|there are new versions of extensions available\b.{0,40}\breview and install them", re.I)
UPDATE_DECLINED = ("Altium offered to install updates; I answered **No** so the step could go on. Nothing was installed - update from "
                   "Altium when you like.")


def _box_text(hwnd):
    """The text painted in a window, read by Windows' OCR (bridge/read_box.ps1); "" when it cannot be read. Looks only."""
    try:
        got = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                              str(BRIDGE_DIR / "read_box.ps1"), "-Handle", str(int(hwnd))], capture_output=True, text=True, errors="replace",
                             timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return " ".join(got.stdout.split()) if got.returncode == 0 else ""
    except Exception:       # noqa: BLE001 - unreadable text answers nothing
        return ""


def _click(hwnd):
    """A left click posted to that button's own middle (Altium's themed button ignores BM_CLICK, seen live 29/11); never Enter,
    which would press the box's default, Yes."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    at = ((r.bottom // 2) << 16) | (r.right // 2)
    user32.PostMessageW(hwnd, 0x0201, 1, at)          # WM_LBUTTONDOWN
    user32.PostMessageW(hwnd, 0x0202, 0, at)          # WM_LBUTTONUP


def _box_open(hwnd):
    import ctypes
    return bool(ctypes.windll.user32.IsWindowVisible(hwnd))


def decline_update_offer(wait=5.0, follow=3.0):
    """Press No on Altium's update offers while one is open (a second one comes up when the first closes). Any other box, and one whose text is not read, is left alone.
    True when an offer was declined and its box closed."""
    done = False
    try:
        for _ in range(4):
            if not _decline_one(wait):
                break
            done = True
            time.sleep(follow)
    except Exception:       # noqa: BLE001 - the box then stays and is reported as before
        pass
    return done


def _decline_one(wait):
    for b in _dialog_boxes():
        buttons = {k.replace("&", "").lower(): v for k, v in (b.get("buttons") or {}).items() if k.startswith("&")}
        if b["cls"] != "TMessageForm" or b.get("title") != "Confirm" or set(buttons) != {"yes", "no"}:
            continue
        text = _box_text(b["hwnd"])
        if not _UPDATE_OFFER.search(text):
            continue
        _click(buttons["no"])
        end = time.time() + wait
        while _box_open(b["hwnd"]) and time.time() < end:
            time.sleep(0.2)
        if _box_open(b["hwnd"]):
            continue
        DIALOG_LOG.append("(answered No) " + text[:200])
        project = getattr(runlog.ctx, "project", "") or ""
        runlog.event("altium-update-offer", project=project, answered="No", text=text[:200])
        if (project, UPDATE_DECLINED) not in PREFLIGHT_NOTES:
            PREFLIGHT_NOTES.append((project, UPDATE_DECLINED))
            del PREFLIGHT_NOTES[:-50]
        return True
    return False


def _post_close(hwnd):
    """IDCANCEL to a #32770 box, as its own Cancel button sends it (a box with no close button ignores WM_CLOSE).
    Ported from altium-mcp (MIT), server/sandbox.py, commit c0f86da."""
    import ctypes
    ctypes.windll.user32.PostMessageW(hwnd, 0x0111, 2, 0)         # WM_COMMAND, IDCANCEL


def _with_text(box):
    """The box's line plus the message it shows, when the window is there and its text can be read."""
    try:
        text = _box_text(box["hwnd"]) if _box_open(box["hwnd"]) else ""
    except Exception:       # noqa: BLE001 - the line without the text still says there is a box
        text = ""
    return box["line"] + (f" | says: {text[:300]}" if text else "")


def _post_enter(hwnd):
    import ctypes
    ctypes.windll.user32.PostMessageW(hwnd, 0x0100, 13, 0)        # WM_KEYDOWN, VK_RETURN
    ctypes.windll.user32.PostMessageW(hwnd, 0x0101, 13, 0)        # WM_KEYUP


def _close_dialogs(only_look=False):
    """Close the dialog boxes Altium left open, so the next script can run. A box that was already open when this run was launched
    (_RUN["before"]) is the owner's and is left alone, except a script error box (our own paused script). A #32770 box gets IDCANCEL. A TMessageForm gets
    Enter ONLY when OK is its only button (a script error box): a box that asks something (Save changes? Yes/No/Cancel) is
    never pressed, it is listed as "(left open, not pressed) ...". Returns one "[class] title: texts" line per box, each logged
    first, so a stall can be explained. only_look=True presses and logs nothing: it reports every box that is open."""
    try:
        boxes = _dialog_boxes()
        if not only_look and any(b.get("title") == "Confirm" for b in boxes) and decline_update_offer():
            boxes = _dialog_boxes()
        if only_look:
            return [b["line"] for b in boxes]
        closed = []
        for b in boxes:
            line = _with_text(b)                    # read before the box is answered
            if b["hwnd"] in _RUN["before"] and not _script_error_box(b):
                closed.append("(open before this step, not pressed) " + line)
                continue
            if b["cls"] == "#32770":
                _post_close(b["hwnd"])
            elif b["ok_only"]:
                _post_enter(b["hwnd"])
            else:
                closed.append("(left open, not pressed) " + line)
                continue
            closed.append(line)
        for line in closed:
            DIALOG_LOG.append(line)
        return closed
    except Exception:
        return []


BLOCKED = ("**Altium cannot run scripts right now** - a script is paused or blocked in Altium. In Altium, open the script tab "
           "with the highlighted line and press Run (F9) until the highlight is gone, then close any box; if that does not help, "
           "save your work and restart Altium.")
NOT_STARTED = ("**Altium cannot run scripts right now** - Altium did not start the script. Open Altium, sign in if it asks you to, close any "
               "message box that is open, and then try again.")
SLOW_START = ("**Altium is still starting** - it was started for this step and did not take the script within {m} minutes (a slow start: "
              "little free memory makes it much slower). Nothing was changed. Wait until Altium's window is open and settled, then run the step "
              "again; Altium is not started a second time.")
SECOND_ALTIUM = ("**A second Altium was started** - the script was launched and a new Altium process stayed alive next to the one that "
                 "was running")
SECOND_ALTIUM_TAIL = (" I did not trust anything it answered; close the extra Altium window and run the step again.")
_SCRIPT_TITLE = re.compile(r"AdvisorBridge|\.PrjScr|\.pas\b", re.I)
_PAUSED_WORDS = re.compile(r"paus|debug|breakpoint|stopped at", re.I)
PREFLIGHT_NOTES = []    # one line per paused run released before a command; the server shows them (take_preflight_notes)
MODAL_AFTER = 15        # seconds without a log line after which the wait looks for an open Altium error box
DIALOG_LOG = []         # every dialog closed this session, "[class] title: text"


def _script_state():
    """Look (close nothing, send nothing) for a script of ours that Altium left paused. The TRIGGER is an open script error box:
    a TMessageForm owned by X2.EXE whose only button is OK ("boxes"). Seen live, a paused run leaves that box and nothing else.
    "foreign" lists every other open box (a TMessageForm that asks something, any #32770): those are the owner's, never pressed.
    "windows" is extra LOGGING only: top-level X2 windows whose title names the script in a paused or debug state. Seen live
    (Altium 26.8) the script editor is a tab inside the main window, whose title shows the project, so it is normally empty
    and never decides anything. All empty when Altium is not running or this is not Windows."""
    out = {"boxes": [], "foreign": [], "windows": []}
    try:
        for b in _dialog_boxes():
            (out["boxes"] if b["cls"] == "TMessageForm" and b["ok_only"] else out["foreign"]).append(b["line"])
        if not out["boxes"]:
            return out              # the titles are logging for a release only: nothing to look up when nothing is released
        import ctypes
        from ctypes import wintypes
        pids = _x2_pids() or set()
        user32 = ctypes.windll.user32

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pids:
                    buf = ctypes.create_unicode_buffer(512)
                    user32.GetWindowTextW(hwnd, buf, 512)
                    t = buf.value.strip()
                    if _SCRIPT_TITLE.search(t) and _PAUSED_WORDS.search(t):
                        out["windows"].append(t)
            return True
        user32.EnumWindows(each, 0)
    except Exception:
        pass
    return out


def preflight(strict=False, pause_context=True):
    """Before a command is sent (strict=True) and after an error: a script left paused in Altium makes every later RunScript raise
    an empty error box and never start. When an OK-only script error box is open (see _script_state), stop the run (release_executor:
    press OK on it, -REditScript:Stop) BEFORE sending, look again, log it in the run log and keep one line for the student, tagged
    with the project. If any OTHER box is open (a question for the owner: Save changes?), nothing is pressed or closed: strict raises
    a BridgeError that says to answer it first, otherwise it just returns None. Nothing in the owner's open documents is touched.
    Keeps NO student line itself: _note_release(rec) writes it once a script has really started. Returns the record, or None when
    there was nothing to do. Altium's update offer alone is answered No first (decline_update_offer)."""
    try:
        state = _script_state()
        if any(str(line).startswith("[TMessageForm] Confirm:") for line in state["foreign"]) and decline_update_offer():
            state = _script_state()
    except Exception:
        return None
    project = getattr(runlog.ctx, "project", "") or ""
    if state["foreign"]:
        if strict:
            runlog.event("altium-preflight", project=project, blocked_by=state["foreign"])
            said = [_with_text(b) for b in _dialog_boxes() if b["line"] in state["foreign"]] or state["foreign"]
            plain = plain_blocker(_x2_windows(), said)
            if plain:
                runlog.event("altium-preflight-plain", project=project, text=plain, boxes=said)     # the raw box text stays in the log
                raise BridgeError(plain)
            raise BridgeError("**A message box is open in Altium** - answer it in Altium, then try again. Nothing was pressed or sent. "
                              "Details: " + " | ".join(said)[:600])
        return None
    if not state["boxes"]:
        return None
    try:
        # an OK-only error box on a running Altium is the evidence: resume with RunMacro, Stop last. After a failed COLD start there is none
        # (a sign-in or licence box): pause_context=False then
        shown = release_executor(pause_context=pause_context)
        left = _script_state()
        # a box that is gone is NOT proof that Altium is clean (seen live: Stop and OK removed the box, the next RunScript still failed):
        # whether the release worked is known only when the next script starts (start.flag); _run_commands says so then
        rec = {"found": state["boxes"], "windows": state["windows"], "released": shown, "box_still_open": bool(left["boxes"] or left["foreign"]),
               "project": project}
        runlog.event("altium-preflight", project=project, **{k: v for k, v in rec.items() if k != "project"})
        if project:
            _log(project, "preflight", **{k: v for k, v in rec.items() if k != "project"})
        return rec
    except Exception:
        return None


def _note_release(rec):
    """A script really started (start.flag) after preflight() released a paused run: only now is the release known to have worked.
    One line for the student, tagged with the project."""
    PREFLIGHT_NOTES.append((rec["project"], "**A script was paused in Altium** - I stopped it and the next step started. WARNING: "
                            "Details: " + " | ".join(rec["found"])[:400]))
    del PREFLIGHT_NOTES[:-50]


def take_preflight_notes(project=""):
    """The lines preflight() kept for this project since the last call (the server puts them under the step's result as a
    warning), and forgets them; another project's lines stay for its own steps."""
    mine = [n for pr, n in PREFLIGHT_NOTES if pr == (project or "")]
    PREFLIGHT_NOTES[:] = [(pr, n) for pr, n in PREFLIGHT_NOTES if pr != (project or "")]
    return mine


def _editscript(command):
    """Send one -REditScript:<command> to the running Altium (the script editor's own commands: RunMacro = F9, Stop = Ctrl+F3)."""
    try:
        if command != "Stop":       # after a Stop the student may be told to go to Altium: no guard pulls them back
            foreground.watch(_x2_pids)
        subprocess.Popen(f'"{_exe()}" -REditScript:{command}')
    except OSError:
        pass


# One request, one token. The token is the first line of request.txt (TOKEN<TAB>x). The script names its flags with it (start-x.flag,
# end-x.flag) and CONSUMES request.txt when it starts: so the flag of an earlier run (the paused one a RunMacro resumed) is never taken
# for ours, and a RunScript that Altium starts late finds no request and does nothing. A request runs at most once.
_RUN = {"token": "", "cold": False, "evidence": False, "reached": False, "before": frozenset()}


def request_reached():
    """True when the last request this process sent was CONSUMED by the script (it started: the start flag was seen), whatever became of
    the flags since: a run we gave up on has its start flag removed, and that is not "nothing reached Altium". A caller that must clean
    up after a failed batch asks this, never whether the start flag exists."""
    return bool(_RUN["reached"])


def flag_path(kind, token=None):
    """The start / end flag of the run this process sent last (or of `token`)."""
    return EXCHANGE / f"{kind}-{token or _RUN['token']}.flag"


def _ended_since(since):
    """True when some run (ours, or the paused one a RunMacro resumed) wrote an end flag at or after `since` (epoch seconds)."""
    try:
        return any(p.stat().st_mtime >= since - 1 for p in EXCHANGE.glob("end-*.flag"))
    except OSError:
        return False


def _wait_end(seconds, since):
    """True when a run's end flag shows up within the seconds (a resumed run that ran to its end)."""
    t0 = time.time()
    while time.time() - t0 < seconds:
        if _ended_since(since):
            return True
        time.sleep(0.5)
    return _ended_since(since)


def _prune_flags():
    """Flags of runs that are long over (and the old fixed-name ones) go; the recent ones may belong to a run still paused."""
    try:
        for pat in ("start-*.flag", "end-*.flag"):
            for p in EXCHANGE.glob(pat):
                if time.time() - p.stat().st_mtime > 3600:
                    p.unlink(missing_ok=True)
        for name in ("start.flag", "end.flag"):
            (EXCHANGE / name).unlink(missing_ok=True)
    except OSError:
        pass


def run_in_progress(max_age=1800):
    """True when a request of ours waits for Altium, or a run of ours started and has not ended, in the last max_age seconds: what the
    doctor reads to say "a step is running now"."""
    now = time.time()
    try:
        req = EXCHANGE / "request.txt"
        if req.is_file() and now - req.stat().st_mtime < max_age:
            return True
        starts = sorted(EXCHANGE.glob("start-*.flag"), key=lambda p: p.stat().st_mtime)
        if not starts or now - starts[-1].stat().st_mtime >= max_age:
            return False                                  # only the newest run counts: an older one that never ended is dead
        return not (EXCHANGE / ("end-" + starts[-1].name[len("start-"):])).exists()
    except OSError:
        return False


_PROGRESS = threading.local()


class progress_to:
    """`with progress_to(fn):` the slow operations inside tell fn what they are doing: fn({"text": ..., "elapsed": ..., ...}). The server
    passes the function that puts it on the running step's line (one request thread, one step). Never raises into the work."""

    def __init__(self, fn):
        self.fn = fn

    def __enter__(self):
        self.prev, self.prev_box = getattr(_PROGRESS, "fn", None), getattr(_PROGRESS, "box", None)
        self.box = {}                       # the last router count, kept for the "Altium is working" line (the router reports from its own thread)

        def wrapped(info, fn=self.fn, box=self.box):
            if isinstance(info, dict) and "done" in info and "total" in info:
                box["count"] = (info["done"], info["total"])
            if isinstance(info, dict) and (info.get("phases") or info.get("what_now")) and "quiet_s" not in info:
                box["rec"] = info              # the stage the step is in: the heartbeat repeats it while Altium works
            return fn(info)
        _PROGRESS.fn = wrapped if self.fn else self.fn
        _PROGRESS.box = self.box
        return self

    def __exit__(self, *exc):
        _PROGRESS.fn, _PROGRESS.box = self.prev, self.prev_box


class mid_run_gate:
    """`with mid_run_gate(stop, say, clear):` while a script of this thread runs, the wait for its result also looks for a window of Altium's
    own that blocks it (Sign In). stop() is the student's Stop (it raises; inside a running script that only records the request: the run stops after it); say(sentence) shows what the wait is for; clear() takes that
    line away once the window is gone. `seen` says that a window was there during the wait (a result lost after it may be asked for again)."""

    def __init__(self, stop, say, clear, wait=None):
        self.stop, self.say, self.clear, self.seen, self.wait = stop, say, clear, False, wait      # wait(): hold a launch while a window is open

    def __enter__(self):
        self.prev = getattr(_PROGRESS, "gate", None)
        _PROGRESS.gate = self
        return self

    def __exit__(self, *exc):
        _PROGRESS.gate = self.prev
        return False


def forget_progress_record():
    """A new step of the run began: the stage and the count of the step before are not its own, so the heartbeat must not repeat them."""
    box = getattr(_PROGRESS, "box", None)
    if box is not None:
        box.pop("rec", None)
        box.pop("count", None)


def progress_fn():
    """The function the current thread reports to (None outside a step), for work that reports from another thread."""
    return getattr(_PROGRESS, "fn", None)


def phases(count):
    """A step told as stages (progress.Phases bound to this thread's report): ph = phases(4); ph.go("Placing 14 parts in Altium")."""
    return progress.Phases(report_progress, count)


def heartbeat_info(rec, count, quiet, elapsed):
    """What the step's line says every PROGRESS_EVERY seconds while one script runs in Altium. The stage or count the step reported last (rec) stays
    as it was: only the clock and the quiet note are new. Nothing here counts anything: a script that is one blocking batch tells no more than that."""
    if not rec:
        return {"text": working_text(count, quiet), "elapsed": elapsed, "quiet_s": quiet}
    words = rec.get("what_now", "")
    return {**rec, "text": words + (f" (no news from Altium for {int(quiet)} s)" if quiet >= 10 else ""), "elapsed": elapsed, "quiet_s": quiet}


def working_text(count, quiet):
    """The line of a step while Altium works: the router's count of its result (not a heartbeat's older one), and a quiet note."""
    return ("Altium is working" + (f", router: {count[0]} of {count[1]} nets routed" if count else "")
            + (f" (no news from it for {int(quiet)} s)" if quiet >= 10 else ""))


def report_progress(info):
    fn = progress_fn()
    if fn:
        try:
            fn(info)
        except progress.Cancelled:
            raise                # Stop pressed while the router plans: nothing is drawn yet
        except Exception:        # noqa: BLE001 - showing progress never stops the work
            pass


class macro_budget:
    """At most TWO RunMacro for everything inside the block: one _run_commands call, or one ERC step with its cleanup call. Blocks
    nest; the outermost one counts."""
    depth, left = 0, 2

    def __enter__(self):
        if macro_budget.depth == 0:
            macro_budget.left = 2
        macro_budget.depth += 1
        return self

    def __exit__(self, *exc):
        macro_budget.depth -= 1
        return False


RESUME_WAIT = 6        # seconds a resumed run gets to reach its end flag
ALIVE_WAIT = 2.5       # seconds after pressing OK in which a log line or an end flag shows that nothing was paused


SETTLE_QUIET = 10      # seconds without a log line after which a run that went on after an OK is taken for stalled
SETTLE_MAX = 600       # the longest wait for such a run


def settle_failed_run():
    """After a batch that reached Altium failed: a script that an OK let go on may still be working on files the caller is about to
    delete or to rely on. Waits while its log moves, up to its end flag (True); one that has gone quiet is not waited for, and one that
    was moving and stops moving is stopped (Stop). False when the run did not end by itself. Only stats the log: never opens it."""
    if not request_reached():
        return True
    t0 = time.time()
    while not flag_path("end").exists():
        st = _stat(EXCHANGE / "log.txt")
        quiet = time.time() - st[1] / 1e9 if st else SETTLE_QUIET + 1
        if quiet > SETTLE_QUIET or time.time() - t0 > SETTLE_MAX:
            if time.time() - t0 < 1:                       # quiet at the start: the release already stopped it
                return False
            _editscript("Stop")
            time.sleep(2)
            _close_dialogs()
            runlog.event("altium-release", step="settle-stop", quiet_s=round(quiet, 1))
            return False
        time.sleep(0.5)
    return True


_ERROR_TITLE = re.compile(r"^\[TMessageForm\]\s*(?:script\s+)?error\s*:", re.I)


def _script_error_box(box):
    """A script that Altium left paused shows an Error box with OK only (\"[TMessageForm] Error: OK\", seen live). Any other OK-only box
    (a licence warning, an information box) is a box to close, but it is no evidence that a script is paused: RunMacro (F9) with nothing
    paused would run the active script document and raise a new error box."""
    return box["cls"] == "TMessageForm" and box["ok_only"] and bool(_ERROR_TITLE.match(str(box.get("line", ""))))


def release_executor(pause_context=False, final=True):
    """Free Altium of a script it left paused after a runtime error (every later script would silently do nothing). Altium's debugger
    pauses at an exception even inside try/except; what resumes it from outside is F9's own command, -REditScript:RunMacro
    (seen live, Altium 26.8; there is no EditScript:Run). The order:
      (a) press OK on the OK-only boxes (never on a box that asks something);
      (b) only with evidence of a pause (pause_context: a RunScript of ours raised an OK-only error box without starting, or our run
          started and stopped logging, AND an OK-only error box was open, and no question box; never on a cold start, where such a box
          is a sign-in or licence box): wait ALIVE_WAIT after the OK. A log line or an end flag in that time means nothing was paused
          (the OK alone let the run go on): no RunMacro. Otherwise send RunMacro and wait for an end flag. RunMacro with nothing paused
          would run the ACTIVE script document and raise a new error box;
      (c) press OK on the boxes the resumed script left;
      (d) when our run still has not ended after (b) and it started, repeat (b) once: at most TWO RunMacro for the whole macro_budget
          (one command batch, or one ERC step with its cleanup call);
      Stop only as the last resort: when nothing was resumed (no RunMacro sent) or `final` and the run still has not ended.
    Every step goes to the run log. Returns the dialog texts. _RUN["evidence"] says whether ANY release of this call had evidence of a
    pause; the evidence is an OK-only box titled Error (_script_error_box), not any OK-only box."""
    with macro_budget():
        t_rel = time.time()
        boxes = _dialog_boxes()
        ok_open = any(_script_error_box(b) for b in boxes)
        asking = any(b["cls"] == "TMessageForm" and not b["ok_only"] for b in boxes)
        log0 = _stat(EXCHANGE / "log.txt")
        started = bool(_RUN["token"]) and flag_path("start").exists() and not flag_path("end").exists()
        seen = _close_dialogs()                                                     # (a)
        evidence = bool(pause_context and ok_open and not asking)
        _RUN["evidence"] = bool(_RUN["evidence"] or evidence)      # the whole call's history (reset when a request is sent), not the last release's
        runlog.event("altium-release", step="ok-boxes", boxes=seen, evidence=evidence)
        macros, resumed, moving = 0, False, False
        if evidence:
            t_a = time.time()
            while time.time() - t_a < ALIVE_WAIT and not (resumed or moving):
                if _ended_since(t_rel):
                    resumed = True
                elif _stat(EXCHANGE / "log.txt") != log0:
                    moving = True
                else:
                    time.sleep(0.25)
            runlog.event("altium-release", step="alive-check", ended=resumed, moving=moving)
            if moving:
                resumed = _wait_end(RESUME_WAIT, t_rel)    # a run that goes on is given time: never RunMacro'd, never stopped
            limit = 0 if (resumed or moving) else (2 if started else 1)
            while macros < limit and macro_budget.left > 0:
                macros += 1
                macro_budget.left -= 1
                _editscript("RunMacro")                                             # (b)
                resumed = _wait_end(RESUME_WAIT, t_rel)
                after = _close_dialogs()                                            # (c)
                seen += after
                runlog.event("altium-release", step="runmacro", n=macros, run_ended=resumed, boxes=after, budget_left=macro_budget.left)
                if resumed or not started:                                          # (d) only a run of ours that has not ended is tried again
                    break
        if not resumed and not moving and (macros == 0 or final):
            _editscript("Stop")                                                     # the last resort
            time.sleep(2)
            seen += _close_dialogs()            # the error window can appear only once the executor is stopped
            runlog.event("altium-release", step="stop", macros=macros)
        return seen


_PATH_FIELD = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\)")


def long_path(text):
    """A path as Altium names the documents it opens: backslashes, and 8.3 short names (ABCDEF~1) expanded; given another spelling it
    opens a second copy of a document that is open. Links and mapped drives stay as written. A path that is not there only gets
    backslashes. Ported from altium-mcp (MIT), server/altium_files.py long_path, commit c0f86da."""
    if sys.platform != "win32":
        return text
    import ctypes
    text = os.path.normpath(text)
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetLongPathNameW(text, buf, len(buf))
    return buf.value if 0 < n < len(buf) else text


def _field(value):
    """One request field: a path in Altium's own spelling, then made readable for the script (_ascii)."""
    value = str(value)
    return _ascii(long_path(value) if _PATH_FIELD.match(value) else value)


def _ascii(text):
    """The script reads the request as ANSI text: keep it plain ASCII. Text that is shown (a title, a label) is transliterated
    (draw.transliterate: Hebrew letters by a table, accents dropped, anything else '_'), never '?'. A file path with a character
    that does not fit cannot be fixed that way (another path would be opened): that is an error."""
    text = str(text)
    if text.isascii():
        return text
    if _PATH_FIELD.match(text):
        raise BridgeError(f"The path {text!r} has a character that Altium's script cannot read (the script reads plain ASCII only). "
                          "Move the project to a folder whose whole path is letters, digits and spaces only (e.g. C:\\Users\\Public\\Documents\\Altium).")
    from altium import draw
    return draw.transliterate(text)


def _read(path):
    try:
        return pathlib.Path(path).read_text(encoding="ascii", errors="replace").splitlines()
    except OSError:
        return []


def _log_when_still():
    """The script's log lines once the file has stopped changing (two looks 0.6 s apart agree), None otherwise: a script that may still be
    running must not have its log opened (Altium saves it without sharing and a failed save pauses the script). What it returns is
    only ever the words of an error (the last line a script that did NOT finish logged, which may be a half-written one): never a result."""
    p = EXCHANGE / "log.txt"
    a = _stat(p)
    time.sleep(0.6)
    return _read(p) if a == _stat(p) else None


def _stat(path):
    """(size, mtime) of a file, or None. Only a stat: Altium writes log.txt and response.txt without sharing, so we must
    never open them while the script runs (a read at the wrong moment makes Altium's save fail and the script freeze)."""
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


READ_ONLY = {"PING", "PROJECT", "PCBCHECK", "PCBEXTENT", "FPINFO", "DRAWCHECK", "CHECKINST", "DRC", "DOCSTATE", "STACKINFO", "STACKDIEL", "FOCUSDOC"}   # all other commands change Altium
_server = False


def allow_writes():
    """Called once by the server process: from then on this process may send Altium-changing commands (its actions and the
    student's own buttons). Other processes (the agent's shell, the CLI) cannot, unless PCB_ADVISOR_DEV=1."""
    global _server
    _server = True


def _check_writes_allowed(commands):
    if _server or os.environ.get("PCB_ADVISOR_DEV") == "1":
        return
    bad = sorted({str(c[0]).upper() for c in commands if str(c[0]).upper() not in READ_ONLY})
    if bad:
        raise BridgeError("Altium changes go through actions (altium.draw_schematic, altium.place_pcb, altium.route_pcb, "
                          "library.build, ...); the CLI is read-only for agents. Refused: " + ", ".join(bad) + ". Nothing was changed.")


def _cmd_args(commands):
    """The commands as sent (name and fields), each cut, at most 40 of them: what a debugger needs to replay a batch."""
    out = []
    for c in list(commands)[:40]:
        try:
            out.append([str(x)[:200] for x in c][:12])
        except Exception:
            out.append([repr(c)[:200]])
    return out


MODAL_PROBE_QUIET = 5.0       # while a script still logs within this many seconds, only Sign In is said (an Altium progress window does not hold a script that writes its log)
ALTIUM_CRASHED = ("**Altium closed unexpectedly (it crashed).** Press Retry: the app opens Altium again and runs this step again.")
CRASH_PROBE_EVERY = 2.0       # seconds between two looks at whether the Altium a running script depends on still exists (E2E 21/12: a crash read as "No progress")
MODAL_PROBE_EVERY = 2.0       # seconds between two looks for a blocking window while a script runs (a run with a gate looks on every tick, chatty script or not: Place keeps logging while Sign In is open): one tick of the progress line (PROGRESS_EVERY), so the line never says "no news" for a tick without a look
PROGRESS_EVERY = 2.0          # seconds between two progress reports of a running script (the step's line shows them)
LONG_RUN_FACTOR = 4          # see _run_commands: a script that keeps logging may take this many times total_timeout


def _command_paths(commands):
    return [pathlib.Path(str(f)) for c in commands for f in c[1:] if re.match(r"^(?:[A-Za-z]:[\\/]|/)", str(f))]


def _safe_roots():
    """The folders that hold only copies: the temp folder and the advisor's scratch folder."""
    roots = [pathlib.Path(tempfile.gettempdir()).resolve()]
    return roots + [p for p in (altium_base() / "acc-scratch",) if p.exists()]


def _in_roots(path, roots):
    try:
        r = pathlib.Path(path).resolve()
    except OSError:
        return False
    return any(r == root or root in r.parents for root in roots)


def _restart_safe(commands):
    """May a stuck Altium be closed? Only when what it holds is not the student's own work: every file the stuck batch names is a copy
    (in a temp or scratch folder, or in the advisor's backup copies) and nothing it was asked to open is a project of the owner.
    Altium cannot be asked what is unsaved while it is stuck, so an unknown is a no."""
    paths = _command_paths(commands)
    roots = _safe_roots()
    return bool(paths) and all(_in_roots(p, roots) for p in paths)


# The Altium the advisor started itself (the X2.EXE process ids it saw appear on a cold start, with no Altium running before) and
# whether every batch it has been given since named copies only. Only such an Altium may be closed when it is stuck: an Altium the
# student started, or one that was ever given a project of theirs, may hold their unsaved work, and what it holds cannot be asked
# while it is stuck. Unknown is a no.
_ALTIUM = {"pids": set(), "copies_only": False, "names": set()}


def _names_of(commands):
    """The FULL (lower case) file names the batches gave this Altium: the files named, and the files beside them when they are in a
    folder of their own (the copy's own documents); never a part of a name, and never what lies in the shared temp folder."""
    out, shared = set(), {pathlib.Path(tempfile.gettempdir()).resolve()}
    for p in _command_paths(commands):
        out.add(p.name.lower())
        try:
            if p.parent.resolve() not in shared:
                out |= {f.name.lower() for f in list(p.parent.iterdir())[:500] if f.is_file()}
        except OSError:
            pass
    return out


def _note_altium(commands, cold, before, now=None):
    copies = _restart_safe(commands)
    if cold:
        if before == set() and now:          # known: no Altium was running, so the one running now is the one this call started
            _ALTIUM.update(pids=set(now), copies_only=copies, names=_names_of(commands))
        else:
            _ALTIUM.update(pids=set(), copies_only=False, names=set())
    else:
        mine = bool(before) and bool(_ALTIUM["pids"]) and before <= _ALTIUM["pids"]      # every running Altium is one of ours
        _ALTIUM["copies_only"] = bool(_ALTIUM["copies_only"] and copies and mine)
        _ALTIUM["names"] = _ALTIUM["names"] | _names_of(commands)


_DOC_EXT = re.compile(r"\.(?:PrjPcb|PcbDoc|SchDoc|PcbLib|SchLib|IntLib|OutJob|DsnWrk)\b", re.I)


def _windows():
    return sys.platform == "win32"


def _x2_titles(pids):
    """The titles of the visible top-level windows of those X2.EXE processes (a list); None when they cannot be read."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, out = ctypes.windll.user32, []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pids:
                    buf = ctypes.create_unicode_buffer(512)
                    user32.GetWindowTextW(hwnd, buf, 512)
                    out.append(buf.value.strip())
            return True
        user32.EnumWindows(each, 0)
        return out
    except Exception:      # noqa: BLE001 - not known is a no
        return None


def project_open_state(project_file):
    """Is Altium up, and does one of its windows name this project file? {"running", "window", "open"}; looks only, never starts anything.
    "open" is True when an X2.EXE window title carries the .PrjPcb name; a project added to a running Altium's group may not show in the
    title, so the UI also stops waiting after its own cap."""
    name = pathlib.Path(str(project_file or "")).name.lower()
    pids = _x2_pids() if _windows() else None
    titles = _x2_titles(pids) if pids else []
    titles = titles or []
    return {"running": bool(pids), "window": bool(titles), "open": bool(name) and any(name in t.lower() for t in titles)}


REACH_REASON = "Altium is not reachable."
REACH_ACTION = "Open Altium, then click Check Altium again."


def classify_reach(is_windows, pids, titles, modal):
    """THE one "Altium not reachable" state, pure: {"state", "reachable", "reason", "action", "detail"}. reachable is True, False, or None (not known).
    ok: a window is up. closed: no Altium process; on Windows a step starts Altium itself, so this does NOT gate. starting: a process without a
    window yet. modal: a window of Altium's own blocks it (named in `reason`). unsupported: this computer is not Windows (the platform words are
    `detail`, for developers only). unknown: the process list or the titles could not be read: nothing is gated on a guess."""
    if not is_windows:
        return {"state": "unsupported", "reachable": False, "reason": REACH_REASON, "action": REACH_ACTION, "detail": "this computer is not Windows"}
    if pids is None or (pids and titles is None):
        return {"state": "unknown", "reachable": None, "reason": "", "action": "", "detail": "Altium's processes or windows could not be read"}
    if not pids:
        return {"state": "closed", "reachable": True, "reason": "", "action": "", "detail": "Altium is closed: a step starts it"}
    if modal:
        return {"state": "modal", "reachable": False, "reason": modal, "action": "", "detail": modal}
    if not titles:
        return {"state": "starting", "reachable": False, "reason": "Altium is still starting.", "action": "Wait until it is open, then click Check Altium again.",
                "detail": "Altium has no window yet"}
    return {"state": "ok", "reachable": True, "reason": "", "action": "", "detail": ""}


def reach():
    """Looks only (no script is started, nothing is pressed or closed): is Altium up, showing a window and not held by a modal one?"""
    win = _windows()
    pids = _x2_pids() if win else None
    titles = _x2_titles(pids) if pids else []
    modal = ""
    if pids and titles:
        try:
            modal = modal_blocker(_x2_windows())
        except Exception:      # noqa: BLE001 - not known is not a modal
            modal = ""
    return classify_reach(win, pids, titles, modal)


_TITLE_SEP = re.compile(r"\s+[-\u2013\u2014]\s+|[\[\]()|]")
_DOC_END = re.compile(r"\.(?:PrjPcb|PcbDoc|SchDoc|PcbLib|SchLib|IntLib|OutJob|DsnWrk)$", re.I)


def _title_docs(title):
    """The exact document names a window title carries ('Altium Designer - Board.PcbDoc *' -> ['Board.PcbDoc']): the pieces between
    the separators that end in a document extension (a trailing * marks an unsaved one). A path in the title is kept whole."""
    return [seg for seg in (s.strip().rstrip("*").strip() for s in _TITLE_SEP.split(title)) if _DOC_END.search(seg)]


def _exists_outside_copies(name):
    """Is there a file of this name in the owner's Altium folder that is not in a folder of copies? Then the name alone cannot say whose
    document a window shows. Not known (too many folders, unreadable) is yes."""
    roots, seen = _safe_roots(), 0
    try:
        for dirpath, _dirs, files in os.walk(altium_base()):
            seen += 1
            if seen > 20000:
                return True
            if any(f.lower() == name for f in files) and not _in_roots(dirpath, roots):
                return True
    except OSError:
        return True
    return False


def _holds_only_ours(pids):
    """Has the owner put work of their own into this Altium since the advisor started it? Seen from outside: a window title that names a
    document that is not, by its EXACT name, one of the copies the advisor gave it (or whose name is also a file of the owner's), or a
    question box (Save changes?) that is open. A title that names a document and cannot be read, and not known, are a no."""
    titles = _x2_titles(pids)
    if titles is None:
        return False
    roots = _safe_roots()
    for t in titles:
        if not _DOC_EXT.search(t):
            continue
        docs = _title_docs(t)
        if not docs:
            return False
        for d in docs:
            if re.search(r"[\\/]|^[A-Za-z]:", d):
                if not _in_roots(d, roots):
                    return False
            elif d.lower() not in _ALTIUM["names"] or _exists_outside_copies(d.lower()):
                return False
    return not _script_state()["foreign"]


def _restart_allowed(commands):
    now = _x2_pids()
    return (bool(now) and now <= _ALTIUM["pids"] and bool(_ALTIUM["copies_only"]) and _restart_safe(commands)
            and _holds_only_ours(now))


# The one-click way out when the guard above refuses. At the refusal ONE stuck instance is identified (the only X2.EXE running, or the only one
# whose main window is hung) and recorded with its creation time. The student's click on "Close Altium and retry" closes exactly that process
# (close_stuck_altium), after checking that it is still the same process and still hung. With several instances and none identified there is no
# offer: the message names the open Altium windows. The automatic path never closes anything.
OFFER_TTL = 600.0            # seconds: an offer older than this is not acted on
_STUCK_OFFER = {"pid": None, "created": None, "docs": [], "docs_known": False, "windows": [], "pending": False, "ts": 0.0}


def _hung_pids(pids):
    """The subset of `pids` that has a visible top-level window Windows calls hung (IsHungAppWindow); None when it cannot be read."""
    try:
        import ctypes
        from ctypes import wintypes
        user32, out = ctypes.windll.user32, set()

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            if user32.IsWindowVisible(hwnd):
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                if pid.value in pids and user32.IsHungAppWindow(hwnd):
                    out.add(pid.value)
            return True
        user32.EnumWindows(each, 0)
        return out
    except Exception:      # noqa: BLE001 - not known
        return None


def _proc_created(pid):
    """The creation time of a process (an integer that identifies it against PID reuse); None when it cannot be read."""
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wintypes.HANDLE
        h = k32.OpenProcess(0x1000, False, int(pid))          # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            c, e, k, u = (wintypes.FILETIME() for _ in range(4))
            if not k32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
                return None
            return (c.dwHighDateTime << 32) | c.dwLowDateTime
        finally:
            k32.CloseHandle(h)
    except Exception:      # noqa: BLE001
        return None


def _offer_close(commands):
    _STUCK_OFFER.update(pid=None, created=None, docs=[], docs_known=False, windows=[], pending=False, ts=time.time())
    try:
        pids = set(_x2_pids() or set())
        if not pids:
            return
        per = {p: _x2_titles({p}) for p in sorted(pids)}
        _STUCK_OFFER["windows"] = [f"X2.EXE {p}: " + (" | ".join(t for t in per[p] if t) if per[p] else "title not readable") for p in per]
        hung = _hung_pids(pids)
        target = None
        if hung is not None and len(hung & pids) == 1:
            target = next(iter(hung & pids))
        elif len(pids) == 1 and (hung is None or not hung or hung <= pids):
            target = next(iter(pids))
        created = _proc_created(target) if target else None
        if target is None or created is None:
            return                                          # several candidates, or no way to tell the process again: no offer
        titles = per[target]
        docs = []
        for t in titles or []:
            docs += [d for d in _title_docs(t) if d not in docs]
        _STUCK_OFFER.update(pid=target, created=created, docs=docs[:8], docs_known=titles is not None, pending=True)
    except Exception:      # noqa: BLE001 - the offer is a help; the refusal stands without it
        _STUCK_OFFER.update(pid=None, created=None, pending=False)


def stuck_offer():
    """{'pid', 'docs', 'docs_known'} when the last stuck run was refused a close, one instance was identified and the offer is not
    older than OFFER_TTL; None otherwise."""
    o = _STUCK_OFFER
    if not (o["pending"] and o["pid"] and time.time() - o["ts"] <= OFFER_TTL):
        return None
    return {"pid": o["pid"], "docs": list(o["docs"]), "docs_known": bool(o["docs_known"])}


def close_stuck_altium(timeout=20.0):
    """The student's click on "Close Altium and retry": closes the ONE instance recorded at the refusal (by process id, never by image name),
    only when the offer is still pending and not expired, the process is still the same one (creation time) and its window is still hung.
    Waits for it to exit, forgets what Altium held (the next step starts it the usual way) and logs it. Returns {'closed': [pids],
    'docs': [...], 'note': why nothing was closed}; a stale button, a process that is gone or one that recovered closes nothing."""
    o = _STUCK_OFFER
    docs, pid = list(o["docs"]), o["pid"]

    def nothing(why, event=True):
        if event:
            runlog.event("altium-restart", done=False, by="student-click", pid=pid, docs=docs, why=why)
        return {"closed": [], "docs": docs, "note": why}
    if not (o["pending"] and pid):
        return nothing("there was nothing recorded to close")
    if time.time() - o["ts"] > OFFER_TTL:
        o["pending"] = False
        return nothing("the offer to close Altium had expired, so nothing was closed")
    now = _x2_pids()
    if now is None:
        raise BridgeError("I could not read the list of running programs, so I cannot tell which process is Altium. "
                          "Press Close Altium and retry again in a moment.")
    if pid not in now or _proc_created(pid) != o["created"]:
        o["pending"] = False
        return nothing("that Altium was already closed (or its process id belongs to another program now), so nothing was closed")
    hung = _hung_pids({pid})
    if hung is not None and pid not in hung:
        o["pending"] = False
        return nothing("Altium is responding again, so nothing was closed")
    subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=30)       # by process id, never by image name
    t0 = time.time()
    while time.time() - t0 < timeout:
        left = _x2_pids()
        if left is not None and pid not in left:
            break
        time.sleep(0.5)
    else:
        runlog.event("altium-restart", done=False, by="student-click", pid=pid, docs=docs, why="Altium did not exit after the close")
        raise BridgeError(f"Altium did not close within {int(timeout)} seconds. Press Close Altium and retry again.")
    _ALTIUM.update(pids=set(), copies_only=False, names=set())
    o.update(pending=False, pid=None)
    runlog.event("altium-restart", done=True, by="student-click", pid=pid, pids=[pid], docs=docs,
                 why="the student chose to close a stuck Altium that may have held unsaved work")
    return {"closed": [pid], "docs": docs, "note": ""}


def _restart_stuck(commands, stall_timeout, t_log):
    """The last resort, after the proven release (OK on the box, RunMacro) did not bring the run back: the start flag is older than the
    stall limit and the log did not move in that time, so Altium is closed (X2.EXE) when `_restart_safe` says nothing of the student's
    is open; the next step starts it again. Logged in the run log. Returns the one line the student reads, '' when nothing was done."""
    _STUCK_OFFER["pending"] = False
    try:
        if not _windows():
            return ""
        start = flag_path("start")
        if not start.exists() or time.time() - start.stat().st_mtime <= stall_timeout or time.time() - t_log <= stall_timeout:
            return ""
        if not _restart_allowed(commands):
            runlog.event("altium-restart", done=False, why="this Altium was not started by the advisor for copies only: it may hold unsaved work",
                         commands=[str(c[0]) for c in commands])
            _offer_close(commands)
            if _STUCK_OFFER["pending"]:
                return ("Altium has stopped responding. I did not close it, because it may hold your own unsaved work. Press Close Altium "
                        "and retry on the step (anything unsaved in Altium is lost), or save your work in Altium first and run the step again.")
            wins = "; ".join(_STUCK_OFFER["windows"])
            return ("Altium has stopped responding. I did not close it, because it may hold your own unsaved work, and I cannot tell which "
                    "of the open Altium windows is the stuck one" + (f" ({wins})" if wins else "") + ". Close the stuck one yourself (the one "
                    "that does not respond), then run the step again.")
        # the list is read again here, after the checks: an Altium the student opened in the gap is not in the record and is left alone
        mine = sorted((_x2_pids() or set()) & _ALTIUM["pids"])
        if not mine:
            return ""                                   # none of the recorded ones is running any more: nothing to close
        subprocess.run(["taskkill", "/F"] + [a for p in mine for a in ("/PID", str(p))], capture_output=True, timeout=30)   # by process id, never by image name
        _ALTIUM.update(pids=set(), copies_only=False, names=set())
        runlog.event("altium-restart", done=True, pids=mine, commands=[str(c[0]) for c in commands])
        return "Altium had stopped responding, so I closed it (only copies were open); the next step opens it again."
    except Exception:      # noqa: BLE001 - the last resort never turns the error it comes from into another one
        return ""


BUSY = ("**Altium is not answering** - nothing was sent to it. Wait until it responds (a long job of its own may be running), then "
        "run the step again.")


def _wait_until_answering(commands, pids, limit):
    """Before a script is sent to a running Altium: one whose window Windows calls hung would only queue it and the start would time
    out. Waits up to `limit` seconds for it (saying so on the step's line), then fails with nothing sent and offers the one-click
    close. Ported from altium-mcp (MIT), server/sandbox.py altium_hung, commit c0f86da."""
    t0 = time.time()
    while pids and _hung_pids(pids):
        if time.time() - t0 >= limit:
            _offer_close(commands)
            err = BridgeError(BUSY)
            err.close_offer = stuck_offer()
            runlog.event("altium-preflight", project=getattr(runlog.ctx, "project", "") or "", hung=True, waited=round(time.time() - t0, 1))
            raise err
        report_progress({"text": "Altium is busy; waiting for it to answer", "elapsed": round(time.time() - t0, 1), "quiet_s": 0})
        time.sleep(1)


def _warn_near_limits(pids):
    """One line for the student when Altium is close to the handle or memory limit at which it crashes. Only a warning."""
    for pid in sorted(pids or ()):
        text = winproc.limit_warning(winproc.resources(pid))
        if text:
            note = (getattr(runlog.ctx, "project", "") or "", text)
            if not any(n[0] == note[0] and n[1].split("**")[1:2] == text.split("**")[1:2] for n in PREFLIGHT_NOTES):
                PREFLIGHT_NOTES.append(note)
                del PREFLIGHT_NOTES[:-50]
            runlog.event("altium-limit", project=note[0], pid=pid, text=text)


_FOCUS_SKIP = {"PROJECT", "DOCSTATE", "PING", "FOCUSDOC"}      # a batch of only these changes and shows nothing: no focus is taken
_FOCUS_CLOSES = {"REVERT"}                                      # the document is closed by this command: nothing to focus after it
_DOC_SUFFIXES = (".pcbdoc", ".schdoc")


def _in_tree(folder, home):
    """True when normalised `folder` is `home` or a folder below it (a project's documents may sit in sub-folders)."""
    return folder == home or folder.startswith(home.rstrip("\\") + "\\")


def _with_focus(commands):
    """`commands` plus, at the end, FOCUSDOC for the project's PcbDoc or SchDoc the batch worked on last (a document of the folder of the
    batch's own PROJECT), so after an app action Altium shows the project's document, not the board that was open last (C39). Unchanged when
    the batch has no PROJECT, only reads the state, or ends with a command that closes that document. Works on any document, never on a name."""
    cmds = [tuple(c) for c in commands]
    prj = next((str(c[1]) for c in cmds if c and str(c[0]).upper() == "PROJECT" and len(c) > 1), "")
    if not prj or all(str(c[0]).upper() in _FOCUS_SKIP for c in cmds):
        return commands
    home = ntpath.normcase(ntpath.dirname(prj.replace("/", "\\")))
    last = None
    for c in cmds:
        for f in c[1:]:
            f = str(f)
            if f.lower().endswith(_DOC_SUFFIXES) and _in_tree(ntpath.normcase(ntpath.dirname(f.replace("/", "\\"))), home):
                last = (f, str(c[0]).upper())
    if not last or last[1] in _FOCUS_CLOSES:
        return commands
    return cmds + [("FOCUSDOC", last[0])]


def run_commands(commands, start_timeout=45, stall_timeout=60, total_timeout=300, on_sent=None):
    """_run_commands, with one run-log record per batch: the commands with their fields, seconds, ok or the full error (it carries the dialog
    texts), the script's last log lines, and the project it ran for (when the server set one)."""
    t0 = time.time()
    commands = _with_focus(commands)
    names = [str(c[0]) for c in commands]
    project = getattr(runlog.ctx, "project", "") or ""
    try:
        with macro_budget():           # at most two RunMacro for this batch, its cleanup included
            try:
                log = _run_commands(commands, start_timeout, stall_timeout, total_timeout, on_sent)
            finally:                   # what this run wrote is the tool's, not a change the student saved (altium_watch)
                import altium_watch
                altium_watch.adopt_after_run(commands, t0, project)
    except BaseException as exc:
        foreground.stop()              # the student may now be told to go to Altium: nothing pulls the window back
        runlog.event("altium", commands=names, args=_cmd_args(commands), project=project, seconds=round(time.time() - t0, 1), ok=False,
                     error=f"{type(exc).__name__}: {exc}", dialogs=DIALOG_LOG[-10:])
        _activity(project, commands, t0, False, error=f"{type(exc).__name__}: {exc}", dialogs=list(DIALOG_LOG[-10:]))
        raise
    foreground.stop(grace=1.0)         # Altium may still be coming to the front from the last launch
    runlog.event("altium", commands=names, args=_cmd_args(commands), project=project, seconds=round(time.time() - t0, 1), ok=True,
                 result=[str(x)[:300] for x in (log or [])[-15:]] if isinstance(log, (list, tuple)) else "")
    _activity(project, commands, t0, True, result=[str(x) for x in log] if isinstance(log, (list, tuple)) else str(log or ""))
    return log


def _activity(project, commands, t0, ok, **fields):
    """The batch in full in the project's activity log (activity.jsonl, never pruned, unlike the run log): every command with all of
    its fields, the script's log lines, seconds, ok or the error. Never raises."""
    if not project:
        return
    try:
        import activity
        cmds = []
        for c in commands:
            try:
                cmds.append([str(x) for x in c])
            except Exception:
                cmds.append([repr(c)])
        activity.from_altium(project, {"commands": [c[0] if c else "" for c in cmds], "args": cmds,
                                       "seconds": round(time.time() - t0, 2), "ok": ok, **fields})
    except Exception:
        pass


def _run_commands(commands, start_timeout=45, stall_timeout=60, total_timeout=300, on_sent=None):
    """Send command lines (tab separated fields) to Altium, wait for DONE. Returns the script's log lines.
    Raises BridgeError with the last step when the script does not start, stops logging or reports an error.
    While the script runs we only look at whether our start / end flag exist and whether log.txt grows. The request carries a token
    (see _RUN): the flags we wait for are this request's own, never those of the run a RunMacro resumed, and the request is removed
    again when the script did not start, so a late RunScript cannot run it after we reported the failure."""
    _check_writes_allowed(commands)
    exe = _exe()
    script = stage_script()            # a changed script is a new project path: Altium loads it fresh
    with _lock, _ExchangeLock():
        sent = False        # whether this run launched anything into Altium
        try:
            EXCHANGE.mkdir(parents=True, exist_ok=True)
            _prune_flags()
            for name in ("request.txt", "response.txt", "log.txt"):      # a request left by a process that died is nobody's to run
                (EXCHANGE / name).unlink(missing_ok=True)
            tok = uuid.uuid4().hex[:12]
            _RUN.update(token=tok, cold=False, evidence=False, reached=False, before=frozenset())
            body = "TOKEN\t" + tok + "\r\n" + "\r\n".join("\t".join(_field(f) for f in c) for c in commands) + "\r\n"
            cold = not _running()          # Altium has to start first: that takes a while
            _RUN["cold"] = cold
            released = None
            try:
                if not cold:
                    hold_for_modal()                      # a run that can wait (it has a gate) waits for the window here; never launched into
                    check_no_modal()                      # ... any other caller: refused at once
                    running = _x2_pids()
                    _wait_until_answering(commands, running, max(stall_timeout, 60))
                    _warn_near_limits(running)
                    released = preflight(strict=True)     # a run left paused by an earlier error would swallow this one
                    hold_for_modal()
                    check_no_modal()                      # Sign In or any window that blocks Altium: before anything is written or launched
                before = _x2_pids()         # None when the process list cannot be read: the checks that need it are skipped, never failed ...
                if before is None:
                    _note_unreadable(commands)      # ... but said, in the run log and to the student
                elif not cold and not before and not _running():       # it was closed while we waited: this launch starts it, with a cold start's patience
                    cold = _RUN["cold"] = True
                if not cold:
                    _note_altium(commands, False, before)
                _RUN["before"] = frozenset(b["hwnd"] for b in _dialog_boxes()) if before and not cold else frozenset()      # the owner's
                # written only now: while Altium was waited for or cleaned up (RunMacro runs AdvisorBridge>Run) there was nothing to run,
                # so a refused step cannot run later
                (EXCHANGE / "request.txt").write_bytes(body.encode("ascii"))     # bytes: text mode would double the CR on Windows
                launcher, launchers = None, []
                for attempt in (1, 2):
                    # a start that came late needs no second RunScript; and a cold start is launched ONCE: a second X2.EXE launched into an
                    # Altium that is still starting finds no running instance to hand over to and becomes a second Altium (live 16/12: a slow
                    # start on an 8 GB PC, 424 s, three X2.EXE). The first launch's RunScript runs the request once Altium is up.
                    if attempt == 1 or (not cold and not flag_path("start").exists()):
                        sent = True
                        foreground.watch(_x2_pids)         # Altium comes to the front for this: the student's window gets it back
                        launcher = subprocess.Popen(f'"{exe}" -RScriptingSystem:RunScript(ProjectName="{script}"|ProcName="AdvisorBridge>Run")')
                        launchers.append(launcher)
                    t0 = time.time()
                    started = False
                    t_win = t_crash = 0.0
                    while time.time() - t0 < start_timeout * (8 if cold else 1):
                        if flag_path("start").exists():
                            started = True
                            _RUN["reached"] = True
                            break
                        if not cold and time.time() - t_crash >= CRASH_PROBE_EVERY:
                            t_crash = time.time()
                            if _altium_gone(before):
                                raise _crashed(commands, before, "start")
                        if time.time() - t_win >= MODAL_PROBE_EVERY:      # Sign In right after the launch: the same hold as before a launch, and its time is nobody's start timeout
                            h0 = time.time()
                            hold_for_modal()
                            t_win = time.time()
                            t0 += t_win - h0
                        time.sleep(0.5)
                    extra = _new_x2(before, None if cold else launcher)       # a cold start's launcher IS the Altium that starts
                    if extra and not cold:
                        extra = sorted(_windowed(extra))      # a new process with no window is a hand-over of someone's launch, not an Altium
                    if cold and started:
                        _note_altium(commands, True, before, _x2_pids())
                    if len(extra) > (1 if cold else 0):    # a new Altium beyond the one a cold start makes: its answer is not trusted
                        raise BridgeError(SECOND_ALTIUM + f" (X2.EXE process {', '.join(map(str, extra))})." + SECOND_ALTIUM_TAIL)
                    if started:
                        for old in ([] if cold else launchers[:-1]):
                            if getattr(old, "poll", None) and old.poll() is None:      # one with a window was a second Altium above
                                _let_go(old, "the first launch waited for an Altium that was busy; the next launch started the script")
                        if released:
                            _note_release(released)         # the run that was paused is gone: this script started
                        if on_sent:
                            on_sent()                       # the script is running in Altium: whatever waits for what it opens (a dialog) starts its clock now
                        break
                    # a paused executor ignores new scripts: release it and try once more. Only an OK-only error box on a running Altium
                    # (not a cold start: there it is a sign-in or licence box) counts as a pause. A cold start is only waited for again, with
                    # its OK boxes pressed: nothing is launched into it (Stop and RunMacro are X2.EXE launches too)
                    shown = _close_dialogs() if cold else release_executor(pause_context=True, final=(attempt == 2))
                    if flag_path("start").exists():
                        _RUN["reached"] = True                 # it came late, after the wait: the request was consumed all the same
                    if attempt == 2 and not flag_path("start").exists():
                        if _RUN["evidence"]:
                            raise BridgeError(BLOCKED + " Altium did not start the script (a script error or a dialog box was blocking it"
                                              + (f": {' | '.join(shown)}" if shown else "") + "). "
                                              "I released the script executor and closed dialogs once and tried again.")
                        plain = plain_blocker(_x2_windows(), shown)
                        if plain:
                            runlog.event("altium-not-started", project=getattr(runlog.ctx, "project", "") or "", text=plain, boxes=shown)
                            raise BridgeError(plain)
                        if cold and _x2_pids() and not shown:       # Altium is there and still loading: said as that, nothing more launched
                            raise BridgeError(SLOW_START.format(m=max(1, round(start_timeout * 16 / 60))))
                        raise BridgeError(NOT_STARTED + (" Dialog: " + " | ".join(shown) if shown else "") +
                                          " (Altium's own message boxes cannot be read from here.)")
            except BaseException:
                if not flag_path("start").exists():
                    (EXCHANGE / "request.txt").unlink(missing_ok=True)       # nothing consumed it: nobody may run it now
                raise
            # a warm launch's process must hand its request to the running Altium and exit; one that stays alive IS another Altium (judged below,
            # when the run has ended, by the process and not by a timer)
            watch = launcher if (not cold and before is not None and launcher is not None and getattr(launcher, "poll", None)
                                 and launcher.poll() is None) else None
            t_log, last, t0 = time.time(), _stat(EXCHANGE / "log.txt"), time.time()
            t_look, t_rep = t_log, 0.0
            t_probe, t_tick, in_modal, shown_modal, stop_asked = 0.0, time.time(), False, False, False
            depends, t_crash = (_x2_pids() or set()), time.time()      # the Altium the script runs in: if it exits, the run ends at once
            gate = getattr(_PROGRESS, "gate", None)
            hard = total_timeout * LONG_RUN_FACTOR      # the cap of a script that is still logging: only a runaway reaches it (see below)
            try:
                while not flag_path("end").exists():
                    if depends and time.time() - t_crash >= CRASH_PROBE_EVERY:
                        t_crash = time.time()
                        if _altium_gone(depends) and not flag_path("end").exists():
                            raise _crashed(commands, depends, "run")
                    now = _stat(EXCHANGE / "log.txt")
                    if now != last:
                        last, t_log = now, time.time()
                    # a window of Altium's own holds the script. Only a run with a gate (a button / agent run: it has Stop and a line to say it on) looks;
                    # only the Sign In window freezes the clocks (that time is nobody's stall). Any other window is said, never waited out for free:
                    # an Altium progress dialog must not make a run endless. Stop here is a request: the script is running inside Altium and ends
                    # by itself, so nothing is raised; the run stops right after it (before the next step)
                    if gate and time.time() - t_probe >= MODAL_PROBE_EVERY:
                        t_probe = time.time()
                        said = modal_now()
                        if said and said != SIGN_IN_OPEN and time.time() - t_log < MODAL_PROBE_QUIET:
                            said = ""        # the script still logs: this window (a progress dialog) is not holding it
                        try:
                            if said:
                                gate.seen = True
                                in_modal = said == SIGN_IN_OPEN
                                shown_modal = True
                                if not stop_asked:
                                    try:
                                        gate.stop()
                                    except Exception:  # noqa: BLE001 - StepStopped of the caller: the script cannot be stopped from here
                                        stop_asked = True
                                gate.say(said + "\n" + STOP_REQUESTED if stop_asked else said)       # the window's line stays: it is what the student has to act on
                            elif shown_modal:
                                in_modal = shown_modal = False
                                t_log = time.time()          # it closed: the script gets its whole stall time again
                                gate.clear()
                        except BaseException:
                            gate.clear()
                            raise
                    tick, t_tick = time.time() - t_tick, time.time()
                    if in_modal:
                        t_log, t0 = t_log + tick, t0 + tick     # neither the stall nor the runaway clock runs while the window is open
                        time.sleep(0.5)
                        continue
                    if progress_fn() and time.time() - t_rep >= PROGRESS_EVERY:       # the step's line says that Altium works, and for how long
                        t_rep = time.time()                                          # from the file's stat only: the log is never opened while it runs
                        quiet = round(t_rep - t_log, 1)
                        box = getattr(_PROGRESS, "box", None) or {}
                        report_progress(heartbeat_info(box.get("rec"), box.get("count"), quiet, round(t_rep - t0, 1)))
                    boxed = False
                    if time.time() - t_log > MODAL_AFTER and time.time() - t_look > MODAL_AFTER / 3:
                        # a script that stops logging while an Altium error box is open will not go on: do not wait out the stall timeout
                        t_look = time.time()
                        boxed = any(d.startswith("[TMessageForm]") for d in _close_dialogs(only_look=True))
                    # A script that goes on logging is alive and is never cut off for taking long (a wall clock cap on a valid operation is a
                    # failure that is no one's fault): it is cut off when it stops logging (stall_timeout) or an error box is open. total_timeout
                    # is what the operation is expected to take; only LONG_RUN_FACTOR times it, still going, is taken for a runaway.
                    runaway = time.time() - t0 > hard
                    if boxed or time.time() - t_log > stall_timeout or runaway:
                        shown = release_executor(pause_context=True)
                        if flag_path("end").exists():
                            break                                   # resumed with RunMacro and ran to its end: read its answer as usual
                        if _stat(EXCHANGE / "log.txt") != last and not runaway:
                            last, t_log, t_look = _stat(EXCHANGE / "log.txt"), time.time(), time.time()      # the release let it go on: it is working
                            continue
                        if runaway:                                 # still logging at the end of its longest time: stopped, not left running
                            _editscript("Stop")
                            time.sleep(2)
                            shown += _close_dialogs()
                        log = _log_when_still()                     # read only once the script is stopped (a log that still moves is not opened)
                        restarted = _restart_stuck(commands, stall_timeout, t_log)
                        flag_path("start").unlink(missing_ok=True)  # a run we gave up on is not "in progress" any more
                        last_line = log[-1] if log else ("a step I could not read: the log was still changing" if log is None else "nothing")
                        err = BridgeError("Altium stopped in the middle of the script, after: "
                                          f"{last_line}. I released the script executor."
                                          + (f" Dialogs: {' | '.join(shown)}" if shown else "") + (" " + restarted if restarted else ""))
                        err.close_offer = stuck_offer()        # set only when the guard refused a close: the page then offers the one-click way
                        raise err
                    time.sleep(0.5)
            finally:
                if gate and shown_modal:
                    gate.clear()        # however the wait ends (end flag first, error, Stop): no Sign In line outlives it
            if watch is not None:           # the run is over: the launcher that was left alive is judged by exiting, within the stall limit
                t_w = time.time()
                while watch.poll() is None and time.time() - t_w < stall_timeout:
                    time.sleep(0.5)
                if watch.poll() is None:
                    if getattr(watch, "pid", None) in _windowed({getattr(watch, "pid", None)}):
                        raise BridgeError(SECOND_ALTIUM + f" (X2.EXE process {getattr(watch, 'pid', '?')})." + SECOND_ALTIUM_TAIL)
                    _let_go(watch, "the launch did not exit after the run ended and has no window: the script ran in the open Altium")
            resp, log = _read(EXCHANGE / "response.txt"), _read(EXCHANGE / "log.txt")
            errs = [r for r in resp if r.startswith("ERR")]
            if errs:
                msg = "Altium refused a step: " + "; ".join(e[4:] for e in errs) + f" (last step: {log[-1] if log else '-'})"
                raise unsaved_error(msg) if "the board is open in Altium with unsaved changes" in msg else BridgeError(msg)       # a sheet's refusal has its own way out (draw_schematic saves it)
            if "DONE" not in resp:
                raise BridgeError(f"Altium ended the script without finishing it, after: {log[-1] if log else 'nothing'}.")
            return log
        except BridgeError:
            # leave Altium clean for the next command, still under the lock (no other program's run is under way). Only after a launch of
            # our own: after a refusal before it (busy, a foreign box, writes not allowed) nothing may be pressed or sent
            if sent and _running() and not (_RUN["cold"] and not _RUN["reached"]):     # a cold start that never ran our script: nothing to clean, and a
                preflight(pause_context=not _RUN["cold"])                             # launch into an Altium still starting would be a second one
            raise


def status():
    out = {"windows": sys.platform == "win32", "exe": "", "running": False, "executor": "not tested", "error": "", "script": ""}
    try:
        out["exe"] = _exe()
    except BridgeError as exc:
        out["error"] = str(exc)
        return out
    try:
        out["script"] = str(stage_script())
    except (BridgeError, OSError) as exc:
        out["error"] = str(exc)
        return out
    out["running"] = _running()
    if out["running"]:
        try:
            run_commands([("PING",)], start_timeout=20)
            out["executor"] = "ok"
        except BridgeError as exc:
            out["executor"] = "blocked"
            out["error"] = str(exc)
    return out


# ---------------------------------------------------------------- the Altium project on disk

def altium_base():
    """Where Altium projects live: config altium.projects_dir, else the Altium folder of the Public profile."""
    cfg = (workspace.get("altium.projects_dir", "") or "").strip()
    if cfg:
        return pathlib.Path(cfg).expanduser()
    return pathlib.Path(os.environ.get("PUBLIC") or r"C:\Users\Public") / "Documents" / "Altium"


def _file_name(text, fallback):
    """A Windows file name that stays ASCII (Altium's script reads ANSI)."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", _ascii(text))
    s = re.sub(r"[?\s]+", " ", s).strip(" .")[:60].strip(" .")
    return s or fallback


def _stamp():
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def _backup(prj_file, files):
    """Copy the files that exist into <project>/.advisor-backup/<time>/; returns that folder (or '' if nothing to save)."""
    files = [pathlib.Path(f) for f in files if pathlib.Path(f).is_file()]
    if not files:
        return ""
    dest = base = pathlib.Path(prj_file).parent / BACKUP_DIR / _stamp()
    n = 1
    while dest.exists():                 # two backups in the same second never share (and overwrite) a folder
        n += 1
        dest = base.with_name(f"{base.name}-{n}")
    dest.mkdir(parents=True)
    for f in files:
        shutil.copy2(f, dest / f.name)
    return str(dest)


SAME_NAME = "uninstalled same-name "          # the script's log line for an installed library of our file name


def _log(project, op, **fields):
    store.append(project, "altium-log.jsonl", {"ts": store.now(), "by": "altium-bridge", "op": op, **fields})


def read_prjpcb(prj):
    try:
        return _read_prjpcb(prj)
    except AltiumReadError as exc:
        raise BridgeError(str(exc)) from exc


def _linked(project):
    prj = project_mod.altium_link(project).get("project_file")
    if not prj or not pathlib.Path(prj).is_file():
        raise Fixable("prereq.no_project", "No Altium project is linked to this project yet. Create one first.")
    return pathlib.Path(prj)


def _sheets(project):
    """[(id, title, sheet dict)] of the advisor sheets, in order."""
    out = []
    for sid in store.sheet_ids(project):
        sh = store.load_sheet(project, sid)
        out.append((sid, str(sh.get("title") or sid), sh))
    return out


def _sch_name(sid, title):
    return f"{sid} {_file_name(title, 'Sheet')}.SchDoc"


def _find_doc(prj_file, name_or_id, kind=".schdoc", bare=False, skip=()):
    """The project's document that belongs to a sheet id (its name starts with '<id> ') or has exactly that name. bare: only the one
    named by the bare id ('02.SchDoc'; _sheet_doc takes it only when this tool made it or it is empty). skip: lower-cased file names
    that another sheet owns: they are passed over and the search goes on."""
    summary = read_prjpcb(prj_file)
    for d in summary["documents"]:
        base = pathlib.PureWindowsPath(d).name
        if not base.lower().endswith(kind):
            continue
        if bare:
            hit = base[:-len(kind)].lower() == str(name_or_id).lower()
        else:
            hit = base.lower() == str(name_or_id).lower() or base.startswith(f"{name_or_id} ")
        if hit and base.lower() not in skip:
            return prj_file.parent / pathlib.Path(d.replace("\\", "/"))
    return None


def _fresh_doc(project, prj, sid, title, used=()):
    """The path of a SchDoc made for sheet `sid` ('<id> <title>.SchDoc'). It must be new: a file that exists, is a document of the
    project, or is the file of another sheet (the record, or `used` in this call) is an error, never overwritten or shared."""
    target = prj.parent / _sch_name(sid, title)
    low = target.name.lower()
    owner = [k for k, v in _logged_sheet_docs(project).items() if v.lower() == low and k != str(sid)]
    in_prj = {pathlib.PureWindowsPath(d).name.lower() for d in read_prjpcb(prj)["documents"]}
    if target.exists() or low in in_prj or low in {pathlib.Path(u).name.lower() for u in used} or owner:
        raise BridgeError(f"{target.name} is taken already" + (f" (it holds sheet {owner[0]})" if owner else "") + f", so sheet {sid} cannot "
                          "get a new file with that name. Nothing was changed: rename or remove that file in Altium, or give sheet "
                          f"{sid} another title.")
    return target


PLACEHOLDER_SHEET = "Main.SchDoc"       # the sheet new_project makes when no sheet is planned yet


def _logged_sheet_docs(project):
    """{sheet id: SchDoc file name} as recorded in altium-log.jsonl (store.sheet_docs)."""
    return store.sheet_docs(project)


def _blank_after_save(prj, doc):
    """Whether `doc` is an empty sheet once Altium's unsaved changes to it are saved: a hand drawing that is not saved yet counts. A
    save that fails is a 'no' (the sheet is then not taken over), never an error that stops the action."""
    from altium.schdoc import is_blank_sheet
    try:
        save_open_sheets(prj, [doc])
    except BridgeError:
        return False
    return is_blank_sheet(doc)


def _sheet_doc(project, prj, sid, taken=(), adopt=True, how=None):
    """The project SchDoc that holds advisor sheet `sid`, or None (a new one is made then): the one recorded for it (add_sheet,
    skeleton, draw), else the one named after it ('<id> ...'), else a bare '<id>.SchDoc' this tool made or that is empty, else the
    empty placeholder this tool made (Main.SchDoc, made when no sheet was planned yet) when no other sheet uses it: the first sheet is
    drawn on it instead of leaving it behind empty. A sheet that is taken over (a bare '<id>.SchDoc', the placeholder, or the file
    of a removed sheet of the same id) is saved first when Altium holds unsaved changes to it and is checked empty then; `how` (a
    list) gets "adopted", and the draw never wipes it. Only a candidate is saved. A recorded file that is no longer in the project
    (renamed or removed in Altium) is an error, never a reason to make a second copy of the sheet. `taken`: paths already given to
    another sheet in the same call; adopt=False: nothing is taken over or saved (the file that would hold the sheet, for reports)."""
    from altium.schdoc import is_blank_sheet
    sheets = read_prjpcb(prj)["sheets"]
    in_prj = {pathlib.PureWindowsPath(d).name.lower(): prj.parent / pathlib.Path(d.replace("\\", "/")) for d in sheets}
    logged = _logged_sheet_docs(project)
    claimed = {v.lower() for k, v in logged.items() if k != str(sid)}          # one file, one sheet: what another sheet is drawn on is not free
    claimed |= {pathlib.Path(t).name.lower() for t in taken}

    name = logged.get(str(sid))
    if name:
        if name.lower() in claimed:
            raise BridgeError(f"Sheet {sid} and another sheet are both recorded on {name}. Nothing was changed: one file holds one sheet; "
                              "give one of them its own file (rename the sheet's file in Altium to start with its id).")
        if name.lower() in in_prj:
            return in_prj[name.lower()]
        moved = _find_doc(prj, sid, skip=claimed)          # renamed in Altium to a name that starts with the sheet id: that file holds it now
        if moved is not None:
            _log(project, "sheet-docs", sheet_docs={str(sid): moved.name}, was=name)
            return moved
        raise BridgeError(f"Sheet {sid} was drawn on {name}, which is no longer in the Altium project (renamed or removed there?). "
                          f"Nothing was changed, so that no second copy of sheet {sid} is made: put {name} back in the project, "
                          f"or give the sheet file that now holds it a name that starts with '{sid} ' (e.g. '{sid} <title>.SchDoc').")
    def take(doc):
        if how is not None:
            how.append("adopted")
        return doc

    doc = _find_doc(prj, sid, skip=claimed)
    if doc is not None:
        if not adopt or str(sid) not in store.sheet_docs_reset(project):
            return doc
        if doc.is_file() and _blank_after_save(prj, doc):      # the file of a removed sheet with this id: only when empty
            return take(doc)
        raise BridgeError(f"{doc.name} belongs to an earlier sheet {sid} that was removed, and it still holds a drawing. Nothing was "
                          f"changed: rename or remove {doc.name} in Altium (it is not wiped for the new sheet {sid}).")
    made = _tool_made_sheets(project)
    doc = _find_doc(prj, sid, bare=True, skip=claimed)       # a plan sheet whose id is the file's name owns that file before the placeholder rule below
    if doc is not None and doc.is_file():
        if not adopt:
            if doc.name.lower() in made or is_blank_sheet(doc):
                return doc
        elif _blank_after_save(prj, doc) or doc.name.lower() in made:
            return take(doc)                             # never wiped: a drawing on it stops the draw
    ph = in_prj.get(PLACEHOLDER_SHEET.lower())
    if not adopt or ph is None or ph in taken or not ph.is_file() or PLACEHOLDER_SHEET.lower() not in made:
        return None
    if PLACEHOLDER_SHEET.lower() in claimed:
        return None                                      # another sheet is drawn on it
    stem = PLACEHOLDER_SHEET[:-len(".SchDoc")].lower()
    if any(str(o).lower() == stem for o in store.sheet_ids(project) if str(o) != str(sid)):
        return None                                      # a planned sheet is named after it (id Main): that sheet owns it, not the first other sheet
    if not _blank_after_save(prj, ph):
        return None
    return take(ph)


def _doc_key(prj, rel):
    """A PrjPcb DocumentPath as one comparable string: relative to the PrjPcb folder, slashes and case ignored. A PrjPcb holds
    Altium (Windows) paths, so case is ignored on every host: os.path.normcase alone keeps the case off Windows."""
    return os.path.normcase(os.path.normpath(str(prj.parent / pathlib.Path(str(rel).replace("\\", "/"))))).casefold()


def intlib_in_project(prj, intlib):
    """True when the PrjPcb file lists the IntLib as one of its documents (a project library)."""
    want = _doc_key(prj, intlib)
    return any(_doc_key(prj, d) == want for d in read_prjpcb(prj)["documents"])


def add_intlib_to_project(prj, intlib, force=False):
    """Make the IntLib a document of the Altium project. Altium's installed-libraries list does not feed the schematic ECO
    (Update PCB says Footprint Not Found); a project library does. Idempotent. Returns True when the saved PrjPcb lists it.
    force=True sends the add and the save even when the saved file already lists the IntLib: after the build took the library
    out of the OPEN project (LIBRELEASE) the file still lists it but Altium's project no longer does."""
    prj, intlib = pathlib.Path(prj), pathlib.Path(intlib)
    try:
        if not intlib.is_file() or not prj.is_file():
            return False
        if force or not intlib_in_project(prj, intlib):
            run_commands([("PROJECT", str(prj)), ("ADDDOC", str(prj), str(intlib)), ("SAVEPRJ", str(prj))])
        return intlib_in_project(prj, intlib)
    except (BridgeError, AltiumReadError, OSError, ValueError):
        return False


def ensure_sheets_in_project(prj, files):
    """Every SchDoc in `files` must be a document of the saved PrjPcb. Altium's own add can miss a new sheet (it lands in the project
    that has the focus), so a missing one is added by hand once (ADDDOC + SAVEPRJ) and the PrjPcb read again; a sheet still missing
    then is an error that names it. Returns the files that had to be added by hand."""
    prj = pathlib.Path(prj)
    files = [pathlib.Path(f) for f in files]

    def missing():
        have = {_doc_key(prj, d) for d in read_prjpcb(prj)["documents"]}
        return [f for f in files if _doc_key(prj, f) not in have]

    lost = missing()
    if lost:
        cmds = [("PROJECT", str(prj))] + [("ADDDOC", str(prj), str(f)) for f in lost if f.is_file()] + [("SAVEPRJ", str(prj))]
        run_commands(cmds)
        still = missing()
        if still:
            raise BridgeError(f"The sheet file(s) {', '.join(f.name for f in still)} are not in the Altium project {prj.name} "
                              "(Altium did not add them). Add them by hand: right-click the project > Add Existing to Project, then File > Save All.")
    return lost


CREATE_MARK = ".advisor-created.json"      # beside the PrjPcb the advisor made: which advisor project's create made it


def _own_create(folder, project, prj):
    """True when the Altium project in `folder` is the one the advisor's own create made for `project` (its mark names this project and
    this PrjPcb) and no project is linked yet: a create that stopped half-way is picked up. Any other project in the folder is foreign."""
    try:
        mark = json.loads((pathlib.Path(folder) / CREATE_MARK).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(mark, dict) or mark.get("project") != project or mark.get("prjpcb") != pathlib.Path(prj).name or not pathlib.Path(prj).is_file():
        return False
    try:
        linked = (project_mod.load_meta(project).get("altium") or {}).get("project_file")
    except Exception:          # noqa: BLE001
        linked = None
    return not linked


def new_project(project):
    """Create the Altium project for an advisor project: PrjPcb, one PcbDoc, one SchDoc per sheet. Links it."""
    _host_check()
    meta = project_mod.load_meta(project)
    name = _file_name(meta.get("title") or project, _file_name(project, "Project"))
    folder = altium_base() / name
    sheets = _sheets(project)
    sch_files = [_sch_name(sid, title) for sid, title, _ in sheets] or ["Main.SchDoc"]
    prj = folder / f"{name}.PrjPcb"
    pcb = folder / f"{name}.PcbDoc"
    resumed = folder.is_dir() and any(f.suffix.lower() == ".prjpcb" for f in folder.iterdir())
    if resumed and not _own_create(folder, project, prj):
        raise BridgeError(f"{folder} already holds an Altium project; I never overwrite one. Link it instead.")
    folder.mkdir(parents=True, exist_ok=True)
    if not resumed:
        (folder / CREATE_MARK).write_text(json.dumps({"project": project, "prjpcb": prj.name, "at": store.now()}), encoding="utf-8")
        prj.write_bytes(MIN_PRJPCB.encode("ascii"))
    # a create of our own that stopped after Altium made some of the files (live 16/12: the script ran after the step was reported failed)
    # is picked up: only the documents that are not there yet are made, nothing that is there is written again
    todo = [f for f in sch_files if not (folder / f).is_file()]
    cmds = [("PROJECT", str(prj))] + [("SCH", str(folder / f)) for f in todo]
    cmds += ([] if resumed and pcb.is_file() else [("PCB", str(pcb))]) + [("SAVEPRJ", str(prj))]
    try:
        run_commands(cmds)
    except BridgeError as exc:
        raise BridgeError(f"{exc} Press Create the Altium project again when Altium is open: it picks up what this attempt made "
                          "and makes the rest (nothing is overwritten).") from exc
    ensure_sheets_in_project(prj, [folder / f for f in sch_files])
    summary = read_prjpcb(prj)
    if not pcb.is_file() or len(summary["sheets"]) != len(sch_files):
        raise BridgeError("Altium ran the script but the project does not list all its documents: "
                          f"{summary['documents']}. Check Altium for a dialog box.")
    project_mod.set_altium_link(project, project_file=str(prj), pcb_file=str(pcb))
    spec, board_notes, size_applied = _apply_new_board_spec(project, prj, pcb)          # the PcbDoc starts as the Idea says (size, layers)
    intlib = library_paths(project)["intlib"]
    lib_in = add_intlib_to_project(prj, intlib) if intlib.is_file() else None      # a library built before the project existed
    if lib_in:
        summary = read_prjpcb(prj)
    _log(project, "new-project", project_file=str(prj), documents=summary["documents"], library_in_project=lib_in,
         layers=spec["layers"], layers_source=spec["layers_source"], size_applied=size_applied)
    return {"project_file": str(prj), "pcb_file": str(pcb), "documents": summary["documents"], "layers": spec["layers"],
            "layers_source": spec["layers_source"], "size_mm": spec["size_mm"], "size_source": spec["size_source"],
            "size_applied": size_applied, "notes": board_notes}


def _planned_sheet(project, name):
    """(id, title, by_title) of the advisor sheet `name` means: by its id ('02', '02 Logic', '02 Logic.SchDoc'; by_title False) or,
    when no id matches, by its title alone (by_title True; a title two sheets share is an error asking for the id). None: no plan sheet."""
    key = str(name or "").strip().lower()
    if not key:
        return None
    sheets = _sheets(project)
    for sid, title, _sh in sheets:
        if key in (str(sid).lower(), f"{sid} {title}".lower(), _sch_name(sid, title).lower()):
            return sid, title, False
    by_title = [(sid, title) for sid, title, _sh in sheets if str(title).lower() == key]
    if len(by_title) > 1:
        raise BridgeError(f"'{name}' is the title of sheets {', '.join(s for s, _ in by_title)}: name the sheet by its id. Nothing was added.")
    return (by_title[0][0], by_title[0][1], True) if by_title else None


def add_sheet(project, name):
    """A new SchDoc in the Altium project. A planned sheet (named by its id or title) gets the file the draw and skeleton steps use
    for it: the empty Main.SchDoc the project started with when no sheet uses it yet, else <id> <title>.SchDoc; when it has a file
    already nothing is made (by its id: that file is returned; by its title alone: an error that names the file). No empty look-alike
    is left next to the drawn sheet. The file is recorded for the sheet (sheet_docs)."""
    prj = _linked(project)
    planned = _planned_sheet(project, name)
    if planned:
        sid, title, by_title = planned
        how = []
        have = _sheet_doc(project, prj, sid, how=how)
        if have is not None and not how:
            if by_title:
                raise BridgeError(f"'{name}' is the title of planned sheet {sid}, which has its file already ({have.name}); nothing was "
                                  "added. Give a separate sheet another name, or name the planned sheet by its id.")
            return {"file": str(have), "backup": "", "existing": True}
        if have is not None:              # the empty Main.SchDoc: this sheet's file from now on, nothing new is made
            _log(project, "add-sheet", file=str(have), adopted=True, sheet_docs={sid: have.name})
            return {"file": str(have), "backup": "", "adopted": True}
        name = _sch_name(sid, title)
    fname = _file_name(name, "Sheet")
    fname = fname if fname.lower().endswith(".schdoc") else fname + ".SchDoc"
    target = prj.parent / fname
    if target.exists() or fname.lower() in {v.lower() for v in _logged_sheet_docs(project).values()}:
        raise BridgeError(f"{fname} already exists in the Altium project.")
    backup = _backup(prj, [prj])
    run_commands([("PROJECT", str(prj)), ("SCH", str(target)), ("SAVEPRJ", str(prj))])
    if not target.is_file():
        raise BridgeError("Altium ran the script but did not write the sheet. Check Altium for a dialog box.")
    ensure_sheets_in_project(prj, [target])
    _log(project, "add-sheet", file=str(target), backup=backup, **({"sheet_docs": {planned[0]: target.name}} if planned else {}))
    return {"file": str(target), "backup": backup}


def _apply_new_board_spec(project, prj, target):
    """Make the new PcbDoc `target` what the Idea says: its layer stack and its outline (Altium's placeholder is 152 x 101 mm, 2 layers).
    Used by new_project and add_pcb alike, so a fresh board never differs from the Idea. Never raises for the board's sake: a step that
    fails is a note. Returns (spec, notes, size_applied)."""
    spec = new_board_spec(project)
    notes = list(spec["notes"])
    if spec["layers"] == 4:          # the Idea's layer count is set on the new board now, not only when the parts are placed
        try:
            ensure_stack(prj, target, 4)
        except (BridgeError, AltiumReadError, OSError) as exc:     # never blocks: placing the parts sets the stack-up again and says what is wrong then
            notes.append(f"The 4 layer stack-up could not be set on the new board yet ({exc}); it is set again when the parts are placed.")
    size_applied = False
    if spec["size_mm"]:              # the Idea's outline is drawn on the new board now (Altium's placeholder is 152 x 101 mm)
        from altium import layout
        box = layout.plan_outline(tuple(spec["size_mm"]))
        try:
            if box is None:
                raise BridgeError("the size is outside 10 to 500 mm")
            run_commands([("PROJECT", str(prj))] + layout.plan_commands(target, box, True, [], {}, [], None))
            run_commands([("PROJECT", str(prj)), ("REVERT", str(target))])      # closed: the board shape is written in the file, and Altium's next save cannot overwrite it
            why = _write_shape(target, box)
            if why:
                raise BridgeError(why)
            size_applied = True
        except (BridgeError, AltiumReadError, OSError) as exc:
            notes.append(f"The board outline is drawn to {spec['size_mm'][0]:g} x {spec['size_mm'][1]:g} mm when the parts are placed "
                         f"(it could not be drawn on the new board yet: {exc}).")
    return spec, notes, size_applied


def add_pcb(project):
    prj = _linked(project)
    n = len(read_prjpcb(prj)["pcbs"])
    target = prj.parent / (f"{prj.stem}.PcbDoc" if n == 0 else f"{prj.stem} {n + 1}.PcbDoc")
    if target.exists():
        raise BridgeError(f"{target.name} already exists.")
    backup = _backup(prj, [prj])
    run_commands([("PROJECT", str(prj)), ("PCB", str(target)), ("SAVEPRJ", str(prj))])
    if not target.is_file():
        raise BridgeError("Altium ran the script but did not write the PCB. Check Altium for a dialog box.")
    if not project_mod.altium_link(project).get("pcb_file"):
        project_mod.set_altium_link(project, project_file=str(prj), pcb_file=str(target))
    spec, notes, size_applied = _apply_new_board_spec(project, prj, target)
    _log(project, "add-pcb", file=str(target), backup=backup, layers=spec["layers"], layers_source=spec["layers_source"],
         size_applied=size_applied)
    return {"file": str(target), "backup": backup, "layers": spec["layers"], "layers_source": spec["layers_source"],
            "size_mm": spec["size_mm"], "size_source": spec["size_source"], "size_applied": size_applied, "notes": notes}


def new_board_spec(project):
    """What a new board is made as: the layer count and size the Idea has confirmed ("idea"), else the tool's default ("default", and
    the notes say so). add_pcb draws the size as the outline; when that fails the notes say it is drawn when the parts are placed."""
    brd = project_mod.board(project) or {}
    raw = brd.get("layers")
    valid = raw is not None and not board_layers.stored_problem({"layers": raw})
    layers = board_layers.of_board({"layers": raw}) if valid else board_layers.DEFAULT_LAYERS
    stored_ok = valid and brd.get("layers_source") == "idea"       # the engineering default in project.json is not the student's choice
    size = _board_size(project)
    notes = []
    if not stored_ok:
        notes.append(f"The Idea has no confirmed layer count: the new board is {layers} layers (the default). Set it in the Idea to change it.")
    if not size:
        notes.append("The Idea has no confirmed board size: the new board keeps Altium's placeholder outline until a size is set in the Idea.")
    return {"layers": layers, "layers_source": "idea" if stored_ok else "default", "size_mm": list(size) if size else None,
            "size_source": "idea" if size else "default", "notes": notes}


# ---------------------------------------------------------------- the skeleton

def _clip(items, limit):
    text = ", ".join(items)
    return text if len(text) <= limit else text[:limit].rsplit(",", 1)[0] + ", ..."


def section_frames(sheet):
    """[(heading, [lines])] one per planned section: the refs and nets that belong there."""
    parts = [p for p in sheet.get("parts", []) if isinstance(p, dict) and p.get("ref")]
    sections = [s for s in sheet.get("sections", []) if isinstance(s, dict) and s.get("id")]
    if not sections:
        sections = [{"id": "", "title": "All parts"}]
    first = sections[0]["id"]
    ids = {s["id"] for s in sections}
    out = []
    for s in sections:
        mine = [p for p in parts if (p.get("section") if p.get("section") in ids else first) == s["id"]]
        nets = []
        for p in mine:
            for pin in p.get("pins", []):
                n = (pin.get("net") or "").strip() if isinstance(pin, dict) else ""
                if n and n.upper() != "NC" and n not in nets:     # NC marks an unconnected pin, not a net
                    nets.append(n)
        head = f"{s['id']} - {s.get('title') or ''}".strip(" -") if s["id"] else str(s.get("title") or "")
        out.append((head, [f"Parts: {_clip([str(p['ref']) for p in mine], 300) or '(none yet)'}",
                           f"Nets: {_clip(nets, 300) or '(none yet)'}"]))
    return out


def skeleton_commands(path, sheet_title, project_title, author, frames):
    """The script lines that (re)draw one sheet's skeleton. Frames made earlier are removed first (they carry TAG)."""
    p = str(path)
    cmds = [("CLEAR", p), ("TITLEBLOCK", p), ("PARAM", p, "Title", sheet_title), ("PARAM", p, "ProjectName", project_title)]
    if author:
        cmds.append(("PARAM", p, "Author", author))
    cols = 2 if len(frames) <= 6 else 3
    rows = max(1, math.ceil(len(frames) / cols))
    gap, left, top = 200, 500, 7000                      # mils, on an A4 sheet (11500 x 7600 drawing area)
    w = (10500 - gap * (cols - 1)) // cols
    h = min(2200, (6200 - gap * (rows - 1)) // rows)
    for i, (head, lines) in enumerate(frames):
        r, c = divmod(i, cols)
        x, y = left + c * (w + gap), top - (r + 1) * h - r * gap
        text = "\\n".join([f"{TAG} {head}"] + lines)
        cmds.append(("FRAME", p, str(x), str(y), str(w), str(h), text))
    cmds.append(("SAVE", p))
    return cmds


def skeleton(project, sheet=None):
    """Title block, parameters and one text frame per planned section on each SchDoc. No components. Safe to repeat."""
    prj = _linked(project)
    meta = project_mod.load_meta(project)
    ptitle = str(meta.get("title") or project)
    author = str(workspace.get("user.name", "") or "")
    planned = _sheets(project)
    if sheet is not None:
        planned = [s for s in planned if s[0] == str(sheet)]
        if not planned:
            raise BridgeError(f"No sheet {sheet} in this project.")
    cmds, todo, existing, new_docs, sheet_docs = [("PROJECT", str(prj))], [], [], [], {}
    if planned:
        for sid, title, sh in planned:
            doc = _sheet_doc(project, prj, sid, taken=existing)
            if doc is None:
                doc = _fresh_doc(project, prj, sid, title, existing + new_docs)
                new_docs.append(doc)
            else:
                existing.append(doc)
            sheet_docs[sid] = doc.name
            todo.append((doc, title, section_frames(sh)))
    else:
        doc = _find_doc(prj, "Main.SchDoc")
        if doc is None and read_prjpcb(prj)["sheets"]:
            doc = prj.parent / pathlib.Path(read_prjpcb(prj)["sheets"][0].replace("\\", "/"))
        if doc is None:
            doc = prj.parent / "Main.SchDoc"
            new_docs.append(doc)
        else:
            existing.append(doc)
        todo.append((doc, ptitle, [("No sheets planned yet", ["Parts: (none yet)", "Nets: (none yet)"])]))
    backup = _backup(prj, existing + ([prj] if new_docs else []))
    cmds += [("SCH", str(d)) for d in new_docs]
    for doc, title, frames in todo:
        cmds += skeleton_commands(doc, title, ptitle, author, frames)
    if new_docs:
        cmds.append(("SAVEPRJ", str(prj)))
    run_commands(cmds)
    _log(project, "skeleton", sheets=[str(d) for d, _, _ in todo], created=[str(d) for d in new_docs], backup=backup, sheet_docs=sheet_docs)
    return {"sheets": [str(d) for d, _, _ in todo], "created": [str(d) for d in new_docs], "backup": backup}


# ---------------------------------------------------------------- drawing the schematic

DRAWN_KINDS = ("components", "wires", "net_labels", "power_ports", "ports", "junctions", "no_erc")   # what a redraw wipes


def _sheet_symbols(project, sheet, lib_symbols):
    """{ref: library symbol dict} for the parts of one netlist sheet: BOM line -> library manifest -> the SchLib's symbol."""
    manifest = store.library_manifest(project)
    key = {r: l["key"] for l in store.bom_lines(project) for r in (l.get("refs") or [l["key"]])}
    out = {}
    for part in sheet.get("parts", []):
        ref = part.get("ref")
        sym = (manifest.get(key.get(ref)) or {}).get("symbol")
        if sym and sym in lib_symbols:
            out[ref] = lib_symbols[sym]
    return out


def circular_pin_warnings(project, refs):
    """One warning per ref whose library symbol was generated from the netlist itself and whose pins no datasheet pin table
    verified (and no student accepted): the draw step's comparison of netlist and symbol is then the netlist against itself."""
    manifest = store.library_manifest(project)
    out = []
    for line in store.bom(project, write=False):
        if not set(line.get("refs") or []) & set(refs) or line.get("pins_status") in ("verified", "accepted", ""):
            continue
        if partlib.symbol_from_netlist(manifest.get(line["key"])):
            out.append(f"{', '.join(r for r in line['refs'] if r in refs)}: pins UNVERIFIED: the symbol was generated from the netlist, "
                       "so matching the netlist against it proves nothing; only the datasheet's pin table (verify_part) or the student's accept does")
    return out


class AliasError(BridgeError):
    """The drawn net names clash: nothing that depends on the nets can be trusted until the student renames one net."""


def drawn_names(project, extra=()):
    """{net: drawn name} of the project (draw.alias_map), a BridgeError instead of the conflict."""
    from altium import draw
    try:
        return draw.alias_map(project, extra)
    except draw.AliasConflict as exc:
        raise AliasError(f"Net names clash after the schematic's plain-ASCII renaming: {exc}. Nothing was changed.") from exc


def _file_sig(path):
    try:
        st = pathlib.Path(path).stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


SAVE_BY_HAND = ("In Altium click that sheet's tab, press Ctrl+S (or close the sheet and answer Yes to Save), then ask me to draw again. "
                "Nothing was changed.")


def save_open_sheets(prj, docs, by_hand=None):
    """Saves the sheets Altium holds open with unsaved changes (the student's own edits: nothing is lost, the backup that follows
    then covers them). Returns the file names saved. A sheet that is closed or clean is left alone. A save that did not happen (the
    file is unchanged, or Altium still reports unsaved changes) is an error, before anything else is done."""
    state = run_commands([("PROJECT", str(prj))] + [("DOCSTATE", str(d)) for d in docs])
    states = [l for l in state if l.startswith("docstate ")]
    dirty = [d for d, l in zip(docs, states) if "modified=1" in l] if len(states) == len(docs) else []
    if not dirty:
        return []
    before = {d: _file_sig(d) for d in dirty}
    todo = dirty
    for attempt in range(2):       # one more try by the tool itself before the student is asked to press Ctrl+S (a save sent at a busy moment is lost)
        run_commands([("PROJECT", str(prj))] + [("SAVE", str(d)) for d in todo])
        again = run_commands([("PROJECT", str(prj))] + [("DOCSTATE", str(d)) for d in dirty])
        still = [d for d, l in zip(dirty, [l for l in again if l.startswith("docstate ")]) if "modified=1" in l]
        unchanged = [d for d in dirty if _file_sig(d) == before[d]]
        if not (still or unchanged):
            break
        todo = still or unchanged
    if still or unchanged:
        names = ", ".join(d.name for d in (still or unchanged))
        raise SaveNotDone(f"I tried to save {names} in Altium but the save did not happen.", by_hand or SAVE_BY_HAND,
                          "sheets" if by_hand is None else "board")
    return [d.name for d in dirty]


def save_sheets(project):
    """C18: Save in Altium and run again, for the sheets: the linked project's open sheets with unsaved changes, saved through the bridge's own
    SAVE command and read back. Returns the file names saved. Raises SaveNotDone (the plain words kept) when the save still does not happen."""
    prj = _linked(project)
    return save_open_sheets(prj, [d for d in _project_docs(prj) if d.suffix.lower() == ".schdoc"])


def save_board(project):
    """Save in Altium (one click): the linked PcbDoc, when Altium holds it open with unsaved changes (the student's own edits: nothing is lost, the
    save is what the step that refused was waiting for). Uses the bridge's own DOCSTATE and SAVE commands, read back like the sheets' save. Returns
    the file names saved ([] when Altium holds no unsaved changes of the board)."""
    return save_open_sheets(_linked(project), [_project_pcb(project)],
                            by_hand="In Altium click the PCB tab, press Ctrl+S (or close the board and answer Yes to Save), then run the step again. Nothing was changed.")


def refuse_footprint_errors(project, refs, what):
    """Fail closed: a part whose library footprint has converter errors (store.footprint_errors) is not placed on the board (what="place").
    One message names every such part, what is wrong and how to fix it. Nothing has been changed when this raises. The draw does not call
    this any more: the schematic carries no copper, so such a part is drawn with its real symbol and listed (draw_schematic)."""
    msg = store.footprint_error_text(store.footprint_error_parts(project, refs=set(refs)), f"Cannot {what}")
    if msg:
        raise BridgeError(msg + " Nothing was changed.")


def draft_library_path(project):
    """The SchLib the placeholder symbols of a draft draw live in: next to the project library, never inside it (the library build
    starts from the template and verify_library_files refuses a symbol that is not ours)."""
    lp = library_paths(project)
    return lp["folder"] / f"{lp['name']}-Draft.SchLib"


def _project_symbols(lp):
    """({symbol name: symbol} of the project SchLib, why it has none): a SchLib that is missing or cannot be read gives no symbols (every
    part is then drawn as a placeholder), never an error."""
    if not lp["schlib"].is_file():
        return {}, "the project library is not built yet"
    try:
        return {s["name"]: s for s in read_schlib(lp["schlib"])["symbols"]}, ""
    except Exception as exc:                  # noqa: BLE001  a broken file of any kind: the draft draw goes on without it
        return {}, f"the project library could not be read ({str(exc)[:80]})"


def _placeholder_reasons(sheet, symbols, lib_why):
    """{ref: {"why", "detail"}} of the parts of one netlist sheet that cannot be drawn from the project library: no symbol for the part
    (or no library), a symbol whose pins do not fit the netlist's, a symbol of several parts. {} = every part has a symbol that fits."""
    from altium import draw
    out = {}
    for part in sheet.get("parts", []):
        if not isinstance(part, dict) or not part.get("ref"):
            continue
        sym = symbols.get(part["ref"])
        if sym is None:
            out[part["ref"]] = {"why": draw.NO_SYMBOL, "detail": lib_why or "the library has no symbol for this part"}
            continue
        problems = draw.symbol_problems(part, sym)
        if problems:
            multi = all("several parts" in m for m in problems)
            out[part["ref"]] = {"why": draw.MULTI_SYMBOL if multi else draw.BAD_SYMBOL, "detail": problems[0]}
    return out


def _draft_close_args(path):
    return [str(path.with_suffix(e)) if e != ".SchLib" else str(path) for e in (".LibPkg", ".SchLib", ".PcbLib", ".IntLib")]


def draw_needs_library(project, sheet=None):
    """True when the draw would draw a part as a placeholder only because the library is OLDER than the design (a part with no symbol in a
    library that library_stale says is out of date): building the library first may give it a symbol. A library that is up to date, or
    none to read, or a part the build cannot give a symbol, is False. File checks only; never raises."""
    from altium import draw
    try:
        if not library_stale(project):
            return False
        symbols, _why = _project_symbols(library_paths(project))
        for sid, _t, sh in _sheets(project):
            if sheet is not None and sid != str(sheet):
                continue
            if any(r["why"] == draw.NO_SYMBOL for r in _placeholder_reasons(sh, _sheet_symbols(project, sh, symbols), "").values()):
                return True
    except Exception:                         # noqa: BLE001  a check that fails plans nothing: the draw then gives its own answer
        pass
    return False


def build_draft_library(project, items):
    """Make the draft SchLib holding `items` ({symbol name: draw.placeholder()}) through Altium, then read it back and compare every symbol
    (pins, comment, designator) with what was asked. Returns the file. A BridgeError names what differs; nothing is drawn from it then."""
    path = draft_library_path(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    run_commands([("LIBCLOSE", *_draft_close_args(path))])      # closes what is open, ignores what is not there
    _check_unlocked([path])
    shutil.copyfile(TEMPLATES / "Template.SchLib", path)
    work = store.pdir(project) / "draft-library"
    work.mkdir(parents=True, exist_ok=True)
    _write_ansi(work / "symbols_spec.txt", "\n".join([f"LIBRARY|{path}"] + [ln for it in items.values() for ln in it["spec"]]) + "\n")
    _write_ansi(work / "props.txt", "".join(it["props"] + "\n" for it in items.values()))
    run_commands([("SYMBATCH", str(path), str(work / "symbols_spec.txt")), ("SYMREMOVE", str(path), TEMPLATE_SYMBOL),
                  ("SYMPROPS", str(path), str(work / "props.txt")), ("SAVELIB", str(path), "SchLib")], stall_timeout=120, total_timeout=300)
    got = {s["name"]: s for s in read_schlib(path)["symbols"]}
    bad = [f"{n} is not in the draft library" for n in items if n not in got] + [f"{n} is not ours" for n in got if n not in items]
    for n, it in items.items():
        s = got.get(n)
        if s is None:
            continue
        want = sorted((p["number"], p["name"], "Passive") for p in it["symbol"]["pins"])
        if sorted((p["number"], p["name"], p["electrical"]) for p in s["pins"]) != want:
            bad.append(f"{n}: its pins differ ({len(s['pins'])} made, {len(want)} asked)")
        if s["comment"] != it["symbol"]["comment"] or s["designator"] != it["symbol"]["designator"]:
            bad.append(f"{n}: its comment or designator differs")
    if bad:
        raise BridgeError("The placeholder symbols could not be made in Altium: " + "; ".join(bad[:6]) + ". Nothing was drawn.")
    return path


def _close_draft_library(project):
    """Best effort: the draft SchLib is only read while the parts are placed; it is not left open in Altium."""
    try:
        run_commands([("LIBCLOSE", *_draft_close_args(draft_library_path(project)))])
    except (BridgeError, OSError):
        pass


def sheet_fit(project, sheet=None):
    """Does each netlist sheet fit a drawn sheet? The same layout check Draw makes (draw.plan_sheet), without touching Altium or any
    file: [{"sheet", "fits", "size": "A4" | "A3" | None, "message"}]. A part that does not fit A4 is drawn on A3 by itself ("size");
    fits False = too big even for A3 (message says why and how the design could be split); None = not known (an error reading the
    sheet or its symbols). Never raises for one bad sheet."""
    from altium import draw
    lp = library_paths(project)
    lib_symbols, lib_why = _project_symbols(lp)
    aliases = drawn_names(project)
    out = []
    for sid, _title, sh in _sheets(project):
        if sheet is not None and str(sid) != str(sheet):
            continue
        try:
            syms = _sheet_symbols(project, sh, lib_symbols)
            phs = _placeholder_reasons(sh, syms, lib_why)
            for k, (ref, ph) in enumerate(phs.items(), 1):
                ph["name"], ph["schlib"], ph["sheet"] = draw.placeholder_name(ref) + f"_{k}", str(draft_library_path(project)), sid
            plan = draw.plan_sheet(sh, syms, lp["schlib"], pathlib.Path("fit-check.SchDoc"), aliases=aliases, placeholders=phs)
        except Exception as exc:     # noqa: BLE001 - one bad sheet is no verdict on the fit: unknown (None), never "too big", never a crash
            out.append({"sheet": sid, "fits": None, "size": None, "message": f"{type(exc).__name__}: {exc}"})
            continue
        too_big = plan.get("fix_code") == "sheet.too_big"
        size = plan.get("sheet_size")
        # fits: True / False; None = the layout was not reached (another error, e.g. a pin that is not mapped, comes first)
        out.append({"sheet": sid, "fits": True if size else (False if too_big else None), "size": size,
                    "message": f"fits on an {size} sheet" if size else "; ".join(plan["errors"][:4]), "too_big": too_big})
    return out


from limits import MAX_AUTO_SHEETS  # noqa: E402  (one number for the code and for the limits text)
# a design that needs more sheets than this is not split by the tool: that is the student's call


def _split_sheet(project, sid, sh, groups):
    """Spread one netlist sheet over several, one per group of `draw.suggest_sheets` (each checked to fit). The first group keeps the
    sheet's id, the others get the next free numbers; a net used in two groups keeps its name (a label on each sheet). Every write is
    logged (undoable). Returns ([new sheet ids], [nets that run between the new sheets]), or None when nothing was changed."""
    from altium import draw
    sections = [x for x in sh.get("sections", []) if isinstance(x, dict) and x.get("id")]
    ids = {x["id"] for x in sections}
    first = sections[0]["id"] if sections else ""
    taken, made, pieces = set(store.sheet_ids(project)), [], []
    for k, group in enumerate(groups):
        wanted = {i: (None if r is None else set(r)) for i, r in group}
        parts = []
        for p in sh.get("parts", []):
            if not isinstance(p, dict):
                continue
            sec = p.get("section") if p.get("section") in ids else first
            if sec in wanted and (wanted[sec] is None or p.get("ref") in wanted[sec]):
                parts.append(p)
        secs = [x for x in sections if x["id"] in {(p.get("section") if p.get("section") in ids else first) for p in parts}]
        if k == 0:
            nid, title = sid, sh.get("title")
        else:
            n = 2
            while f"{n:02d}" in taken:
                n += 1
            nid, title = f"{n:02d}", (secs[0].get("title") if secs else None) or f"Sheet {n:02d}"
            taken.add(nid)
        pieces.append((nid, {**sh, "id": nid, "title": title or nid, "sections": secs, "parts": parts}))
    used = [{str(pin.get("net")) for p in piece["parts"] for pin in p.get("pins", []) if isinstance(pin, dict) and pin.get("net")}
            for _n, piece in pieces]
    crossing = sorted(n for n in set().union(*used) if sum(n in u for u in used) > 1 and draw.net_kind(n) == "label")
    for nid, piece in pieces[1:] + pieces[:1]:         # the new sheets first: the original is rewritten last
        res = store.write_sheet_logged(project, nid, piece, by="server")
        if not res.get("ok"):
            for done in made:
                store.remove_sheet_logged(project, done, by="server")
            return None
        if nid != sid:
            made.append(nid)
    return made, crossing


def plural_sheets(n):
    return f"{n} sheet" + ("" if n == 1 else "s")


def unsynced_draw_words(doc_name):
    """The refusal of a draw over saved edits the netlist does not have (one sentence for draw_schematic and for serve.step_refusal)."""
    return ("Your saved changes in Altium are not taken in yet. Click Update from Altium first, or Draw anyway "
            f"(your changes are lost). {doc_name} was edited and saved in Altium. Nothing was changed.")


def draw_unsynced_refusal(project, sheet=None):
    """The words of the refusal when a sheet to draw holds saved edits in Altium that the netlist does not have, else "". Read-only: nothing is
    adopted, saved or built, so the step's plan can ask it before any preparation (library build, sheet fitting) runs."""
    from altium.schdoc import read_schdoc
    import altium_watch
    try:
        prj = _linked(project)
        planned = _sheets(project)
        if sheet is not None:
            want = {str(x) for x in (sheet if isinstance(sheet, (list, tuple, set)) else [sheet])}
            planned = [x for x in planned if x[0] in want]
        taken = []
        for sid, _title, _sh in planned:
            doc = _sheet_doc(project, prj, sid, taken=taken, adopt=False)
            if doc is None or not doc.is_file():
                continue
            taken.append(doc)
            if sum(len(read_schdoc(doc).get(k, [])) for k in DRAWN_KINDS) and altium_watch.unsynced(project, doc):
                return unsynced_draw_words(doc.name)
    except Exception:      # noqa: BLE001 - only a preview: the draw itself asks again and raises its own errors
        return ""
    return ""


def draw_schematic(project, sheet=None, replace=False, _split=True, discard_unsynced=False):
    """Draw the netlist sheet(s) of the project in Altium: every part from the project SchLib, a wire stub on every connected pin
    ending in a power port or a net label, a No ERC cross on NC pins. Then the saved SchDoc is read back and compared with the netlist.
    Always a DRAFT when it has to be: a part the library has no symbol for (or none was built, or its symbol does not fit the
    netlist's pins) is drawn as a PLACEHOLDER, a rectangle with the netlist's own pins (draw.placeholder), every net still connected;
    the result and the log list them (`placeholders`), the sheet's heading says DRAFT, and store.manufacturing_warning blocks the
    outputs until a later draw has the real symbols. A part whose library footprint is in error is drawn with its symbol (the
    schematic carries no copper); the placement still refuses it. Refuses a sheet that already has components unless replace is true
    (the old SchDoc is copied to .advisor-backup first). The SchDoc comes from the PrjPcb (a new one is added when there is none)."""
    from altium import draw
    from altium.schdoc import read_schdoc
    prj = _linked(project)
    lp = library_paths(project)
    planned = _sheets(project)
    if sheet is not None:
        want = {str(x) for x in (sheet if isinstance(sheet, (list, tuple, set)) else [sheet])}
        planned = [s for s in planned if s[0] in want]
    if not planned:
        raise Fixable("prereq.no_netlist", "There is no netlist sheet to draw" + (f" (no sheet {sheet})" if sheet is not None else "")
                      + ": write the netlist first (netlist.write).")
    ph = phases(3)
    ph.go(f"Planning {plural_sheets(len(planned))}")
    all_refs = {p.get("ref") for _s, _t, sh in planned for p in sh.get("parts", []) if isinstance(p, dict)}
    fp_bad = {r: i["footprint"] for i in store.footprint_error_parts(project, refs=all_refs) for r in i["refs"]}
    bom_refs = {r for l in store.bom_lines(project) for r in (l.get("refs") or [l["key"]])}
    lib_symbols, lib_why = _project_symbols(lp)
    manifest = store.library_manifest(project)
    key = {r: l["key"] for l in store.bom_lines(project) for r in (l.get("refs") or [l["key"]])}
    plans, existing, new_docs, adopted = [], [], [], set()
    draft_items, draft_names = {}, set()
    skipped = []             # [(sheet id, why)]: sheets too big even for A3, not drawn
    hand_redraw = []         # sheets edited by hand and taken in with Update from Altium: their wiring is in the netlist, their layout is redrawn
    # one drawn name per net for the whole design (a net on two sheets keeps one name; two names never share one)
    aliases = drawn_names(project)
    for sid, title, sh in planned:
        errors, _ = store.check_sheet(sh, bom_refs)
        if errors:
            raise BridgeError(f"Sheet {sid} cannot be drawn: " + "; ".join(errors[:6]))
        how = []
        doc = _sheet_doc(project, prj, sid, taken=existing, how=how)
        if how:
            adopted.add(doc)
        if doc is None:
            doc = _fresh_doc(project, prj, sid, title, existing + new_docs)
            new_docs.append(doc)
        elif doc.is_file():
            existing.append(doc)
            have = sum(len(read_schdoc(doc).get(k, [])) for k in DRAWN_KINDS)
            unsynced = False
            if have:
                import altium_watch
                unsynced = altium_watch.unsynced(project, doc)
                if unsynced and not discard_unsynced:       # BEFORE any "replace" question: a redraw now would drop wiring the netlist does not have
                    err = BridgeError(unsynced_draw_words(doc.name))
                    err.unsynced_offer = True
                    raise err
            if have and not replace:
                raise BridgeError(f"{doc.name} already has {have} objects (parts, wires, labels). I never wipe a drawing: say so if it "
                                  "should be redrawn (replace), the old file is kept in .advisor-backup.")
            if have and not unsynced:
                hand = altium_watch.hand_edit(project, doc)
                if hand and hand["edited"]:
                    hand_redraw.append(doc.name)
        syms = _sheet_symbols(project, sh, lib_symbols)
        phs = _placeholder_reasons(sh, syms, lib_why)
        by_ref = {p.get("ref"): p for p in sh.get("parts", []) if isinstance(p, dict)}
        names, mine = set(draft_names), {}
        for ref, pl in phs.items():
            name, n = draw.placeholder_name(ref), 1
            while name in names:
                n += 1
                name = f"{draw.placeholder_name(ref)}_{n}"
            names.add(name)
            pl["name"], pl["schlib"], pl["sheet"] = name, str(draft_library_path(project)), sid
            mine[name] = draw.placeholder(by_ref[ref], pl["why"], name)
        plan = draw.plan_sheet(sh, syms, lp["schlib"], doc, replace=replace and doc not in adopted,
                               aliases=aliases, placeholders=phs)      # a sheet taken over as empty is never wiped: anything on it stops the draw
        if plan["errors"]:
            msg = f"Sheet {sid} cannot be drawn: " + "; ".join(plan["errors"][:8])
            if plan.get("fix_code") == "sheet.too_big" and _split and plan.get("split") and len(plan["split"]) <= MAX_AUTO_SHEETS:
                # one sheet does not fit on A4 or A3, but the parts spread over a few sheets that each fit: the tool does it now, in this
                # same Draw (it is what the student would be told to ask for), and says so; the other sheets of the run are drawn too
                done = _split_sheet(project, sid, sh, plan["split"])
                if done:
                    new_ids, crossing = done
                    again = [s_[0] for s_ in planned] + new_ids if sheet is not None else None
                    res = draw_schematic(project, again, replace, _split=False, discard_unsynced=discard_unsynced)
                    note = (f"Sheet {sid} did not fit on one sheet, so it is now {len(new_ids) + 1} sheets ({', '.join([sid] + new_ids)}). "
                            + (f"Nets that run between them: {', '.join(crossing[:8])}." if crossing else "No net runs between them."))
                    res["warnings"] = [note] + list(res.get("warnings") or [])
                    res["split_sheets"] = [sid] + new_ids
                    return res
            if plan.get("fix_code") == "sheet.too_big":
                # too big even for A3: this sheet is reported and the others are still drawn (one bad sheet never blocks the Draw)
                skipped.append((sid, msg))
                for lst in (existing, new_docs):
                    if doc in lst:
                        lst.remove(doc)
                adopted.discard(doc)
                continue
            raise Fixable(plan["fix_code"], msg) if plan.get("fix_code") in NEUTRAL_CODES else BridgeError(msg)
        draft_names |= set(mine)
        draft_items.update(mine)
        plan["draft"] = [{"sheet": sid, "ref": r, "why": pl["why"], "detail": pl["detail"]} for r, pl in phs.items()]
        # a footprint link is checked on the sheet only for a part that has one: a placeholder has none, and a footprint in error was never
        # written to the PcbLib (the part's schematic symbol is fine; the placement refuses it)
        plans.append((sid, doc, plan, {r: (None if r in phs or r in fp_bad else (manifest.get(key.get(r)) or {}).get("footprint")) for r in key}))
    if not plans:            # every sheet asked for is too big: nothing to draw, and the reason of the first one is the answer
        raise Fixable("sheet.too_big", " | ".join(m for _s, m in skipped))
    saved_first = save_open_sheets(prj, existing) if existing else []      # before the backup, so the backup holds the student's latest edits
    backup = _backup(prj, existing + ([prj] if new_docs else []))
    if existing:        # Altium's own view first: anything on the sheet stops the run before it touches anything
        try:
            run_commands([("PROJECT", str(prj))] + [("DRAWCHECK", str(d), "1" if replace and d not in adopted else "0") for d in existing])
        except BridgeError as exc:
            if "unsaved changes" in str(exc):
                raise BridgeError((f"I saved {', '.join(saved_first)}, but Altium reports new unsaved changes in a sheet. "
                                   if saved_first else "A sheet is open in Altium with unsaved changes that could not be saved from here. ")
                                  + SAVE_BY_HAND) from exc
            raise
    if draft_items:        # the placeholder symbols are made and read back before anything is drawn
        build_draft_library(project, draft_items)
    head = [("SCH", str(d)) for d in new_docs]
    titles = {sid: title for sid, title, _ in planned}
    runs = []                                  # one script run per sheet (each sheet's lines end with its own SAVE), so the line can count sheets
    for sid, doc, plan, _fp in plans:
        pc = list(plan["commands"])
        if doc.name.lower() == PLACEHOLDER_SHEET.lower() and pc:      # the empty sheet the project started with, drawn on: its title block
            pc[1:1] = [("PARAM", str(doc), "Title", titles.get(sid, sid))]      # gets the sheet's title, not the project's
        runs.append(pc)
    runs[0] = head + runs[0]
    if new_docs:
        runs[-1] = runs[-1] + [("SAVEPRJ", str(prj))]
    ph.go(f"Drawing {plural_sheets(len(plans))} in Altium, then saving the project")
    try:
        for n_drawn, run in enumerate(runs):
            run_commands([("PROJECT", str(prj))] + run, total_timeout=900)       # no Stop between sheets: the earlier ones are saved, the run goes on to the end
            if n_drawn < len(runs) - 1:
                ph.count_in_stage(f"Drew {n_drawn + 1} of {len(runs)} sheets", n_drawn + 1, len(runs), "sheets", event_text=f"Drew sheet {n_drawn + 1} of {len(runs)}")
    except BridgeError as exc:
        # a half-drawn sheet must not be saveable by the student: close it without saving (the file on disk is still the old one)
        raise _half_sheets(exc, project, prj, [d for _, d, _, _ in plans]) from exc
    finally:
        if draft_items:
            _close_draft_library(project)
    # the sheets are in the Altium project now: their files are recorded before anything below can fail, so a later run never
    # makes a second copy of a sheet whose check broke off
    _log(project, "sheet-docs", sheet_docs={sid: d.name for sid, d, _, _ in plans}, created=[str(d) for d in new_docs])
    if new_docs:
        ensure_sheets_in_project(prj, new_docs)      # every new sheet, not only the first one, must be in the saved project
    problems, parts, nets = [], 0, set()
    check_problems = []          # the part of problems that is a check_schematic finding on a sheet that WAS drawn and saved
    warnings = [f"{m} The sheet was NOT drawn; the other sheets were." for _s, m in skipped]
    big = {sid: plan.get("sheet_size") for sid, _d, plan, _fp in plans if plan.get("sheet_size") not in (None, "A4")}
    warnings += [f"sheet {sid} is drawn on an {size} sheet (its parts do not fit on A4)" for sid, size in big.items()]
    if hand_redraw:
        warnings.append(f"{', '.join(hand_redraw)} had hand edits that you took in with Update from Altium: the wiring and parts are kept (they "
                        "are in the netlist), the layout of the sheet is drawn anew.")
    ph.go("Reading the saved sheets back", done=0, total=len(plans), unit="sheets")
    for n_read, (sid, doc, plan, fps) in enumerate(plans):
        ph.count_in_stage(f"Checked {n_read} of {len(plans)} sheets against the netlist", n_read, len(plans), "sheets")
        warnings += plan["warnings"] + circular_pin_warnings(project, [p["ref"] for p in plan["parts"] if isinstance(p, dict) and p.get("ref")])
        parts += len(plan["parts"])
        nets |= set(plan["expected"])
        try:
            saved = read_schdoc(doc)
        except (AltiumReadError, OSError) as exc:
            problems.append(f"sheet {sid}: the saved SchDoc could not be read back: {exc}")
            continue
        problems += [f"sheet {sid}: {m}" for m in draw.verify_sheet(plan, saved, fps)]
        if str(sid).strip():
            from checks.schematic import check_schematic
            found = [f for f in check_schematic(doc)["findings"] if f.get("severity") == "error"]
            here = [f"sheet {sid}: {f['message']}" for f in found[:5]]
            check_problems += here
            problems += here
    draft = {sid: [{"ref": x["ref"], "why": x["why"], "detail": x["detail"]} for x in plan["draft"]] for sid, _d, plan, _fp in plans}
    drafted = [x for _sid, _d, plan, _fp in plans for x in plan["draft"]]
    fp_listed = sorted(p["ref"] for _sid, _d, plan, _fp in plans for p in plan["parts"] if p["ref"] in fp_bad)
    if fp_listed:
        warnings.append(f"{', '.join(fp_listed[:12])}: the library footprint is in error, so the part has no footprint to place yet "
                        "(drawn with its symbol; fix the footprint and build the library)")
    _log(project, "draw-schematic", sheets=[str(d) for _, d, _, _ in plans], parts=parts, nets=len(nets), replace=bool(replace),
         created=[str(d) for d in new_docs], backup=backup, problems=problems, check_problems=check_problems, warnings=warnings,
         sheet_docs={sid: d.name for sid, d, _, _ in plans}, draft=draft, footprint_errors=fp_listed)
    if saved_first:
        warnings.insert(0, f"saved {', '.join(saved_first)} before drawing (it had unsaved changes in Altium)")
    renamed = {n: a for _, _, plan, _ in plans for n, a in plan.get("renamed", {}).items()}
    res = {"sheets": [str(d) for _, d, _, _ in plans], "parts": parts, "nets": sorted(nets), "warnings": warnings,
           "problems": problems, "backup": backup, "created": [str(d) for d in new_docs], "saved_first": saved_first,
           "renamed_nets": renamed, "placeholders": drafted, "footprint_errors": fp_listed,
           "sheet_sizes": {sid: plan.get("sheet_size") for sid, _d, plan, _fp in plans}, "skipped": [{"sheet": s, "why": m} for s, m in skipped]}
    if not problems:
        res["stale"] = remove_stale_sheets(project, prj)
        res["warnings"] += [f"{x['name']} was left in the project: {x['why']}" for x in res["stale"]["left"] if x["name"]]
    if problems:
        raise BridgeError(f"Drawn and saved {parts} parts, but the sheet does not match the netlist: " + "; ".join(problems[:6])
                          + (f" (+{len(problems) - 6} more)" if len(problems) > 6 else ""))
    return res


def _tool_made_sheets(project):
    """Lower-cased file names of the SchDocs this tool created for the project (altium-log.jsonl: new-project, add-sheet, skeleton,
    draw-schematic)."""
    out = set()
    for e in store.read_jsonl(store.pdir(project) / "altium-log.jsonl"):
        names = list(e.get("created") or []) + list(e.get("documents") or []) + ([e["file"]] if e.get("file") else [])
        out |= {pathlib.PureWindowsPath(str(n)).name.lower() for n in names if str(n).lower().endswith(".schdoc")}
    return out


def remove_stale_sheets(project, prj):
    """After a draw: REPORT (never remove) the SchDocs of the project that this tool created, that no sheet of the design uses any
    more (a placeholder such as Main.SchDoc, or a sheet renamed when the netlist was split) and that hold nothing of a design.
    Removal through Altium's script API was tried on a live project and left duplicate [Document] sections in the PrjPcb, and the
    bridge cannot close and reload a project, so the tool does not touch the project's document list or any file. The student
    removes them in Altium (right-click > Remove from Project). A sheet with content, or one the student made, is not named at all.
    Returns {"removed": [] (always), "left": [{"name", "why"}]}; never raises."""
    from altium.schdoc import is_blank_sheet
    res = {"removed": [], "left": []}
    try:
        keep = {_sheet_doc(project, prj, sid, adopt=False) for sid, _t, _s in _sheets(project)}
        keep = {os.path.normcase(str(d)) for d in keep if d}
        made = _tool_made_sheets(project)
        for d in read_prjpcb(prj)["sheets"]:
            doc = prj.parent / pathlib.Path(d.replace("\\", "/"))
            if os.path.normcase(str(doc)) in keep or doc.name.lower() not in made or not doc.is_file():
                continue
            if is_blank_sheet(doc):
                res["left"].append({"name": doc.name, "why": "it is empty and no sheet of the design uses it any more; remove it in Altium "
                                                             "(right-click it in the Projects panel > Remove from Project)"})
    except (BridgeError, AltiumReadError, OSError, ValueError) as exc:
        res["left"].append({"name": "", "why": f"the empty leftover sheets could not be checked: {exc}"})
    return res


# ---------------------------------------------------------------- placing the parts on the PCB

NEW_BOARD_BOX_MIL = (1000, 1000, 7000, 5000)       # the outline a new PcbDoc starts with: a placeholder, not a drawn board
MM_PER_MIL = 0.0254


def _pcbcheck_info(log):
    """What the PCBCHECK step logged: {objects, parts, tracks, points, box_mil (x0, y0, x1, y1)} (None when it did not log)."""
    for line in reversed(log):
        if line.startswith("pcbcheck "):
            kv = dict(re.findall(r"(\w+)=(\S+)", line))
            try:
                box = tuple(int(v) for v in kv["box_mil"].split(","))
                pts = int(kv["outline_pts"])
                # rect=1: the four points are an axis aligned rectangle (the Pascal side checks the corners); a log without the
                # flag (older script) can only say how many points there are
                return {"objects": int(kv["objects"]), "parts": int(kv["parts"]), "tracks": int(kv["tracks"]),
                        "points": pts, "box_mil": box, "rect": (kv["rect"] == "1") if "rect" in kv else pts == 4}
            except (KeyError, ValueError):
                return None
    return None


DRC_LIMIT = 500         # Altium's default "stop when N violations found": a total this high is a cut-off list, not a full one
_DRC_ERROR = re.compile(r"^ERROR\s*[:|]", re.I)          # any error line of the report: it was not made in full


def parse_drc(path):
    """The batch design rule check text report: {"rules": {rule text: count}, "violations": [message], "unrouted": n, "total": n,
    "complete": bool, "clean": bool, "stopped": bool}. stopped: Altium ended the check at its violation limit (its "ERROR : ... DRC was
    stopped" line, or a total of DRC_LIMIT or more), so the counts are lower bounds and the report is never complete or clean (the stop
    flag is ported from altium-mcp (MIT), server/drc.py parse_report, commit c0f86da). The "Rule Violations|Total|N" line is not a rule: it is the report's own total. total is the sum
    of the rules; complete is True only when that Total line exists AND equals the sum (a truncated report fails this), at least one
    rule line was read, every "Rule Violations" line has a whole-number count, no rule is listed twice with different counts, and
    details do not appear under a zero total. clean = complete and total == 0: anything else is unchecked."""
    try:
        text = pathlib.Path(path).read_text(encoding="cp1252", errors="replace")
    except OSError:
        return None
    rules, violations = {}, []
    complete = True
    stated = None
    stopped = False
    for line in text.splitlines():
        if _DRC_ERROR.match(line.strip()):
            complete = False
            stopped = stopped or "stopped" in line.lower()
        parts = line.split("|")
        if parts[0].startswith("Rule Violations"):
            if len(parts) == 3 and parts[1].strip() and parts[2].strip().isdigit():
                name, n = parts[1].strip(), int(parts[2])
                if name.lower() == "total":
                    if stated is not None and stated != n:
                        complete = False
                    stated = n
                    continue
                if rules.get(name, n) != n:
                    complete = False
                rules[name] = n
            else:
                complete = False                    # a rule line that cannot be read: its count is unknown
        elif len(parts) >= 4 and parts[1] == "" and parts[2] == "":
            violations.append(f"{parts[0].strip()}: {parts[3].strip()}")
    total = sum(rules.values())
    if not rules or stated is None or stated != total or (violations and total == 0):
        complete = False
    stopped = stopped or max(total, stated or 0) >= DRC_LIMIT
    complete = complete and not stopped
    unrouted = sum(v for k, v in rules.items() if k.startswith("Un-Routed Net"))
    return {"rules": rules, "violations": violations, "unrouted": unrouted, "total": total,
            "complete": complete, "clean": bool(complete and total == 0), "stopped": stopped}


DRC_STOPPED = "Altium stopped the check at its violation limit, so the list is cut off: fix some violations and check again"


def drc_clean(res):
    """True only for a fully parsed report with no violation at all; a missing, partial or unknown-format report is never clean."""
    return bool(isinstance(res, dict) and res.get("complete") is True and res.get("total") == 0 and res.get("rules"))


def _drc_short(name):
    """"Clearance Constraint (Gap=0.127mm) (All),(All)" -> "Clearance": the rule's name without the values Altium appends."""
    return re.split(r" \(|:", name, maxsplit=1)[0].replace(" Constraint", "").strip()


def drc_line(res):
    """Every rule of the report with its violation count, absolute numbers ("Clearance 0, Width 0, Un-Routed Net 3, ... total 3"), or
    "unchecked" when the report is missing or was not read in full."""
    if not isinstance(res, dict) or not res.get("rules"):
        return "unchecked (no readable design rule check report)"
    shown = {}                                   # two rules of one kind (other scope or value) are one name: their counts add up
    for k, v in res["rules"].items():
        shown[_drc_short(k)] = shown.get(_drc_short(k), 0) + v
    body = ", ".join(f"{k} {v}" for k, v in shown.items())
    if res.get("stopped"):
        return f"unchecked ({DRC_STOPPED}; read so far: {body}, total {res.get('total', 0)})"
    if not res.get("complete"):
        return f"unchecked (the report was not read in full; read so far: {body}, total {res.get('total', 0)})"
    return f"{body}, total {res['total']}" + (" (clean)" if drc_clean(res) else "")


def _netlist_parts(project):
    """[{ref, footprint, symbol, pins}] of every netlist sheet: the footprint and symbol come from the library manifest."""
    manifest = store.library_manifest(project)
    lines = {l["key"]: l for l in store.bom_lines(project)}
    key = {r: l["key"] for l in lines.values() for r in (l.get("refs") or [l["key"]])}
    parts, seen = [], set()
    for _sid, _title, sh in _sheets(project):
        for p in sh.get("parts", []):
            if not isinstance(p, dict) or not p.get("ref") or p["ref"] in seen:
                continue
            seen.add(p["ref"])
            m = manifest.get(key.get(p["ref"])) or {}
            line = lines.get(key.get(p["ref"])) or {}
            parts.append({"ref": p["ref"], "footprint": m.get("footprint") or "", "symbol": m.get("symbol") or "",
                          "lib_ref": m.get("symbol") or "", "pins": p.get("pins", []),
                          # the BOM line, for the placement rules (cap value, regulator, crystal); not "value": PLACEFP sets that into Altium
                          "bom_value": line.get("value") or "", "bom_description": line.get("description") or "",
                          "bom_role": line.get("role") or "", "bom_mpn": line.get("mpn") or "",
                          # a radio module's antenna side (library manifest rf, a heuristic): the placer puts it at an edge, antenna out
                          "rf_antenna_deg": partlib_mech.rf_side_degrees(m.get("rf"))})
    from altium import draw
    return draw.alias_parts(parts, drawn_names(project))          # the pads carry the names the schematic was drawn with


def _fit_inputs(project):
    """([parts], {footprint name: footprint}) of the BOM for layout.board_fit: the real footprints when the library is built, else the
    package of each BOM line."""
    manifest = store.library_manifest(project)
    parts = []
    for line in store.bom_lines(project):
        for ref in line.get("refs") or []:
            parts.append({"ref": ref, "footprint": (manifest.get(line["key"]) or {}).get("footprint") or "",
                          "package": line.get("package") or "", "description": line.get("description") or ""})
    fps = {}
    try:
        pcblib = library_paths(project)["pcblib"]          # needs a linked Altium project; without one there is no library yet
        fps = {f["name"]: f for f in read_pcblib(pcblib)["footprints"]} if pcblib.is_file() else {}
    except (BridgeError, AltiumReadError, OSError, KeyError, ValueError):
        fps = {}
    return parts, fps


def _fit_size(project):
    """((w, h) mm, source) of the board the coverage is measured on: the outline in the project's PcbDoc when there is one (the board the
    parts go on, read from the file), else the idea's size. (None, "") when neither says."""
    from altium.pcbdoc import board_shape_box
    pcb = None
    try:
        pcb = _project_pcb(project)
        box = board_shape_box(pcb) if pcb and pathlib.Path(pcb).is_file() else None
    except Exception:                                    # noqa: BLE001 - an estimate must never stop a step
        box = None
    if box and box[2] - box[0] > 0 and box[3] - box[1] > 0 and not (abs(box[2] - box[0] - 152.4) < 0.1 and abs(box[3] - box[1] - 152.4) < 0.1):
        return (round(box[2] - box[0], 3), round(box[3] - box[1], 3)), "file"        # not the 6 x 6 in placeholder of a new board
    size = _board_size(project)
    return (size, "idea") if size else (None, "")


def board_fit_check(project, fallback=None):
    """THE board coverage of a project: the layout.board_fit result (parts' area against the board), plus size, source ("file": the
    PcbDoc's outline, "idea": the idea's size) and text (layout.fit_text, '' when the board is fine). board_size_advice, the Place warning,
    the Place refusal's figures and the route's size offer all read it, so they state one percent and one recommendation. The real
    footprints are used when the library is built, the package of each BOM line otherwise. `fallback`: the size to measure when neither
    the file nor the idea has one. None when there are no parts. Never changes anything and never raises."""
    from altium import layout
    try:
        size, source = _fit_size(project)
        parts, fps = _fit_inputs(project)
        fit = layout.board_fit(parts, size or fallback, fps)
        if not fit:
            return None
        fit["source"] = source
        return dict(fit, size=size or fallback, text=layout.fit_text(fit, size or fallback))
    except Exception:                                    # an estimate must never stop a step
        return None


def board_size_advice(project):
    """The system's number for the board size, for the agent (CURRENT STATE `board_size_advice`): {recommended_mm: [w, h] or None (the
    board has room), board_mm, area_mm2, fill_pct, basis, board_source}. board_fit_check, the one coverage of the Place warning and refusal.
    With no size anywhere it is the square that holds the parts. None while the BOM has no parts. Never raises."""
    from altium import layout
    try:
        fit = board_fit_check(project, fallback=(100.0, 100.0))
        if not fit:
            return None
        size = fit["size"] if fit["source"] else None
        out = {"area_mm2": round(fit["area"]), "basis": "estimated from package sizes" if not fit["from_library"] else
               "library footprints" if not fit["estimated"] else "library footprints and package estimates",
               "rule": f"parts cover at most {round(100 * layout.TARGET_FILL)}% of the board; say recommended_mm, never a size of your own"}
        if size:
            out.update(board_mm=[size[0], size[1]], board_source="the outline in the board file" if fit["source"] == "file" else "the idea's board size",
                       fill_pct=round(100 * fit["fill"]), recommended_mm=list(layout.recommend_size(fit["area"], size) or []) or None)
        else:
            out["recommended_mm"] = list(layout.recommend_size(fit["area"], (1.0, 1.0)))
        return out
    except Exception:                                    # an estimate must never stop a turn
        return None


def _board_size(project):
    from altium import layout
    path = store.pdir(project) / "idea.json"
    try:
        idea = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        idea = {}
    return layout.board_size(idea)


def _clearance_mm(project):
    try:
        return float(project_mod.board(project).get("min_clearance_mm") or 0)
    except (TypeError, ValueError):
        return 0.0


def _stack_count(pcb):
    """Copper layers of the board file, None when it cannot be read."""
    from altium import pcbdoc
    try:
        return pcbdoc.copper_layer_count(pcb)
    except (AltiumReadError, OSError):
        return None


def stack_mismatch(layers, have):
    """Why a board whose file holds `have` copper layers cannot be worked on as a `layers` layer board ("" when it can: the same count,
    or a 2 layer file that gets its two inner layers added). Taking layers away is not done by this tool."""
    if have is None and layers == 2:
        return ""                          # a file whose stack-up record is not there is the default 2 layer board
    if have is None:
        return "the stack-up of the board file could not be read, so its number of copper layers is not known"
    if have == layers or (layers == 4 and have == 2):
        return ""
    return (f"the project says {layers} copper layers but the board file has {have}: " +
            ("this tool does not take inner layers out of a board; make a new board for a 2 layer design" if have > layers else
             "this tool only adds the two inner layers of the 4 layer stack-up to a 2 layer board"))


class StackNotVerified(BridgeError):
    """The board has its copper layers but not the JLC values, and the stack values of the file were not written. `added`: the two inner
    layers were added by this call."""
    added = False


class StackBoardDirty(BoardUnsaved):
    """The board is open in Altium with unsaved changes: nothing is closed, written or put back."""


def ensure_stack(prj, pcb, layers):
    """The board file is made a `layers` layer board with the stack-up of shared/reference/jlc/stackups.json. A 2 layer file of a 4
    layer project gets Mid-Layer 1 and 2 (the STACK command) and is saved; then the JLC values are written into the closed file
    (pcbdoc.set_stack: temp copy, full read-back, only then replaced) when the file holds Altium's defaults or the layers were just
    added. Values somebody else chose are never overwritten. A 2 layer project's board is never given values. The caller has backed
    the file up. Returns True when layers were added. Raises StackNotVerified on ANY difference left between the file and the profile,
    BridgeError when the layers could not be added (the board is closed without saving)."""
    from altium import pcbdoc
    have = _stack_count(pcb)
    why = stack_mismatch(layers, have)
    if why:
        raise BridgeError(why[0].upper() + why[1:] + ". Nothing was changed.")
    if layers != 4:
        return False
    added = have != 4
    if added:
        try:
            run_commands([("PROJECT", str(prj)), ("STACK", str(pcb), str(layers)), ("PCBSAVE", str(pcb))])
            run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])
            got = pcbdoc.copper_layer_count(pcb)
        except (BridgeError, AltiumReadError, OSError) as exc:
            raise _half_changed(BridgeError(f"the {layers} layer stack-up could not be set in Altium ({exc})"), prj, pcb, "set up") from exc
        if got != layers:
            raise _half_changed(BridgeError(f"the {layers} layer stack-up was not saved (the file has {got} copper layers)"), prj, pcb, "set up")
    try:
        _write_stack_values(prj, pcb, added)
    except StackNotVerified as exc:
        exc.added = added
        raise
    return added


def _write_stack_values(prj, pcb, added):
    from altium import pcbdoc
    try:
        profile = pcbdoc.stack_profile(layers=4)
        got = pcbdoc.read_stack(pcb)
    except (AltiumReadError, OSError, ValueError, KeyError) as exc:
        raise StackNotVerified(f"The layer stack-up could not be read, so it is not verified and was not changed ({exc}).") from exc
    code, diffs = profile["code"], pcbdoc.stack_diffs(got, profile)
    if not diffs:
        return
    if not (added or pcbdoc.stack_is_altium_default(got)):
        raise StackNotVerified(f"The board's layer stack-up is not {code} and holds values this tool did not write, so it was left as it is "
                               f"({'; '.join(diffs[:3])}{f'; {len(diffs) - 3} more' if len(diffs) > 3 else ''}). Impedance numbers for "
                               f"{code} do not apply to this board; set the stack-up in Altium's Layer Stack Manager if you want {code}.")
    state = run_commands([("PROJECT", str(prj)), ("DOCSTATE", str(pcb))])
    if any(l.startswith("docstate open modified=1") for l in state):
        raise StackBoardDirty(str(unsaved_error("The board is open in Altium with unsaved changes. Nothing was changed.")))
    run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])          # closed: Altium's next save cannot overwrite what is written now
    try:
        pcbdoc.set_stack(pcb, profile)
        left = pcbdoc.stack_diffs(pcbdoc.read_stack(pcb), profile)
    except (AltiumReadError, OSError, ValueError) as exc:
        raise StackNotVerified(f"The {code} stack-up could not be written; the stack-up values of the board file are as they were ({exc}).") from exc
    finally:                                              # written by the tool, outside an Altium run: never a save by hand
        import altium_watch
        altium_watch.adopt_written(pcb, getattr(runlog.ctx, "project", "") or "")
    if left:
        raise StackNotVerified(f"The {code} stack-up does not read back from the board file: {'; '.join(left[:3])}.")
    try:                                                  # Altium's own typed read of what was just written (seen live: [] on a written copy)
        seen = stack_altium_check(prj, pcb)
    except BridgeError as exc:
        raise StackNotVerified(f"The {code} stack-up was written, but Altium could not be asked to confirm it ({exc}).") from exc
    if seen:
        raise StackNotVerified(f"Altium does not read the {code} stack-up from the board file: {'; '.join(seen[:3])}.")


def stack_altium_check(prj, pcb):
    """What Altium itself holds for the stack of the board (STACKDIEL, read only) against the profile: a list of differences, []
    when Altium reports the profile. A value Altium did not report is a difference, never a match. Run by ensure_stack after it
    writes the values (seen live: [] on a board ensure_stack wrote)."""
    from altium import pcbdoc
    profile = pcbdoc.stack_profile(layers=4)
    code, copper, diel = profile["code"], profile["copper_mil"], profile["dielectrics"]
    lines = [l[len("stackdiel "):] for l in run_commands([("PROJECT", str(prj)), ("STACKDIEL", str(pcb))]) if l.startswith("stackdiel ")]
    if len(lines) != len(copper):
        return [f"Altium reported {len(lines)} copper layers, {code} has {len(copper)}"]
    out = []
    for i, line in enumerate(lines):          # top down; the bottom layer's own dielectric (if any) is not part of the stack
        row = dict(part.split("=", 1) for part in line.split("|")[1:] if "=" in part)

        def num(key):
            try:
                value = float(row[key].replace(",", "."))
            except (KeyError, ValueError):
                return None
            return value if math.isfinite(value) else None       # NaN compares as "within tolerance": it is not read
        t = num("copper_mil")
        if t is None or abs(t - copper[i]) * 0.0254 > pcbdoc.STACK_TOL_MM:
            out.append(f"copper L{i + 1}: Altium has {'not read' if t is None else f'{t:g} mil'}, {code} has {copper[i]} mil")
        if i == len(diel):
            break
        w, h, er, kind = diel[i], num("height_mil"), num("er"), num("type")
        if h is None or er is None or kind is None:
            out.append(f"dielectric L{i + 1}-L{i + 2}: not read")
        elif abs(h * 0.0254 - w["height_mm"]) > pcbdoc.STACK_TOL_MM or abs(er - w["er"]) > pcbdoc.STACK_ER_TOL or kind != w["type"]:
            out.append(f"dielectric L{i + 1}-L{i + 2}: Altium has {h * 0.0254:.4f} mm Er {er} type {kind:.0f}, {code} has "
                       f"{w['height_mm']} mm Er {w['er']} type {w['type']}")
    return out


class BoardHalfChanged(BridgeError):
    """A writing step stopped part-way and the document could not be closed from here: `reload_offer` ("board" or "sheet"): the page offers
    one click to reload it from disk (the bridge's own REVERT)."""
    reload_offer = "board"


RELOAD_WORDS = "Reload the board from disk"
_RELOAD_SHEETS = {}     # project -> the SchDocs a half-drawn sheet left open, for reload_board(project, "sheet")


def _discard_words(what):
    """ONE next step: the one click. (The cause's own advice, such as "sign in, then click again", is dropped by _cause_words.)"""
    return (f"Altium could not close the half-{what} board from here. Click {RELOAD_WORDS} (it discards every unsaved change to the board "
            f"in Altium and opens the same file again; the file on disk is kept).")


def _cause_words(exc):
    """The cause of a stop as a fact, without its own next step: a message that ends in advice ("..., then click again") would be a second
    next step beside the reload click. Only the part before its first colon is kept then."""
    text = str(exc)
    if re.search(r"\b(click|try|run it) again\b", text, re.I):
        text = text.split(":")[0].rstrip(". ") + "."
    return text


def _revert(prj, pcb, what):
    """The words that follow a refusal after writes started: the board was closed without saving (the file on disk is as it was), or it
    could not be closed from here and the page offers one click, Reload the board from disk."""
    try:
        run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])
        return " The unfinished board was closed in Altium without saving; the file on disk is as it was."
    except BridgeError:
        return " " + _discard_words(what)


def _half_changed(exc, prj, pcb, what, tail=""):
    """The error to raise after a step's writes started: exc's text plus _revert's words (and `tail`); the reload offer is set only when
    the board is still open in Altium."""
    words = _revert(prj, pcb, what)
    return (BoardHalfChanged if RELOAD_WORDS in words else BridgeError)(_cause_words(exc) + words + tail)


def _half_sheets(exc, project, prj, docs):
    """After a sheet draw stopped: close the half-drawn sheets without saving, or offer one click (Reload the sheets from disk)."""
    try:
        run_commands([("PROJECT", str(prj))] + [("REVERT", str(d)) for d in docs])
        return BridgeError(_then(str(exc), "The unfinished sheet was closed in Altium without saving; the file on disk is as it was."))
    except BridgeError:
        _RELOAD_SHEETS[project] = [str(d) for d in docs]
        err = BoardHalfChanged(_cause_words(exc) + " Altium could not close the half-drawn sheet from here. Click Reload the sheets from disk (it "
                               "discards every unsaved change to those sheets in Altium; the files on disk are kept).")
        err.reload_offer = "sheet"
        return err


def reload_board(project, kind="board"):
    """Reload from disk (one click): Altium closes the linked PcbDoc (or, kind "sheet", the sheets a draw left half-drawn) without saving and
    opens the same file again (the bridge's REOPEN): the document stays open, as the file on disk has it. Raises BridgeError when Altium refuses (its own plain sentence)."""
    prj = _linked(project)
    docs = _RELOAD_SHEETS.get(project) if kind == "sheet" else [str(_project_pcb(project))]
    if not docs:
        raise BridgeError("Nothing is waiting to be reloaded.")
    try:
        run_commands([("PROJECT", str(prj))] + [("REOPEN", d, "SCH" if kind == "sheet" else "PCB") for d in docs])      # closed without saving, then the SAME file opened again
    except BridgeError as exc:
        m = re.search(r"could not close (.+?) \(last step", str(exc))      # the script checks that the document is really closed before it opens it again
        if not m:
            raise
        shown = re.split(r"[\\/]", m.group(1))[-1]
        raise BridgeError(f"Altium did not let me close {shown}; close it in Altium without saving, then click Reload again.") from None
    if kind == "sheet":
        _RELOAD_SHEETS.pop(project, None)
    return True


def _restore(prj, pcb, backup, strict=False):
    """Put the backed-up PcbDoc back after a placement that did not verify: Altium closes the board without saving, then the file
    is copied back. True when the file on disk is the backup again. strict: the REVERT's BridgeError is raised (after the file is copied, so
    the disk is right at once) instead of swallowed, so the caller can wait for Altium and try again, or say honestly that the open document
    still holds what was rejected."""
    saved = pathlib.Path(backup) / pathlib.Path(pcb).name
    if not saved.is_file():
        return False
    failed = None
    try:
        run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])
    except BridgeError as exc:
        if not strict:
            pass
        failed = exc
    try:
        shutil.copy2(saved, pcb)
    except OSError:
        return False
    import altium_watch
    altium_watch.adopt_written(pcb, getattr(runlog.ctx, "project", "") or "", only_known=True)      # put back by the tool; a save by hand in it that was never taken in still shows
    if failed is not None and strict:
        raise failed
    return True


def _sch_links(prj):
    """{ref: (SchDoc unique id, sheet name)} of the components drawn in the project's SchDocs: what ECO stores in a placed part
    (SourceUniqueId, SourceHierarchicalPath) so that a later Update PCB finds the part instead of adding it twice."""
    out = {}
    try:
        for sh in read_prjpcb(prj)["sheets"]:
            path = pathlib.Path(sh) if pathlib.Path(sh).is_absolute() else pathlib.Path(prj).parent / sh
            if not path.is_file():
                continue
            for c in read_schdoc(path).get("components", []):
                if c.get("ref") and c.get("unique_id"):
                    out.setdefault(c["ref"], (c["unique_id"], path.stem))
    except Exception:                                    # no drawn schematic yet: the part is placed without the link
        pass
    return out


def _shape_differs(pcb, box):
    """The board shape Altium holds (BoardRegions) when it is not the rectangle `box` [x0, y0, x1, y1] mm, else None (also when it
    cannot be read: nothing is known to be wrong then)."""
    from altium.pcbdoc import board_shape_box
    try:
        shape = board_shape_box(pcb)
    except (AltiumReadError, OSError):
        return None
    return shape if shape and any(abs(a - b) > 0.1 for a, b in zip(shape, box)) else None


def _write_shape(pcb, box):
    """Write `box` as the board shape into the closed PcbDoc and read it back. "" when the file holds it now, else why not.
    Altium's scripting changes the outline corners only; the shape a pour is clipped to is a separate record that stays at the
    shape of a new board (T24), so it is written in the file (pcbdoc.set_board_shape)."""
    from altium.pcbdoc import board_shape_box, set_board_shape
    import altium_watch
    try:
        if not set_board_shape(pcb, box):
            return "the board shape record is not a plain rectangle"
        got = board_shape_box(pcb)
    except Exception as exc:        # noqa: BLE001 - an old olefile raises NotImplementedError; any failure falls back to the warning
        return f"the board shape could not be written ({exc})"
    finally:                        # the tool's own write, after the last Altium run: never a save by hand in the banner (live 16/12)
        altium_watch.adopt_written(pcb, getattr(runlog.ctx, "project", "") or "")
    if not got or any(abs(a - b) > 0.1 for a, b in zip(got, box)):
        return "the board shape written is not the one read back"
    return ""


def _fit_shape(prj, pcb, box):
    """After placing: make the board shape Altium holds the outline `box` (mm), closing the saved board first. "" when it is (or
    cannot be told to be anything else), else the reason it could not be set."""
    if _shape_differs(pcb, box) is None:
        return ""
    try:
        state = run_commands([("PROJECT", str(prj)), ("DOCSTATE", str(pcb))])
        if any(l.startswith("docstate open modified=1") for l in state):
            return "the board is open in Altium with unsaved changes"
        run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])
    except BridgeError as exc:
        return str(exc)
    return _write_shape(pcb, box)


def outline_status(project):
    """The idea's board size against the board shape of the PcbDoc (read from the file, Altium is not asked):
    {"idea": [w, h] | None, "pcb": [w, h] | None, "box": [x0, y0, x1, y1] | None, "differs": bool, "parts": n}. differs is True only when
    both sizes are known and one side is off by more than 0.1 mm: the Layout page then offers "Set board to W x H mm"."""
    from altium.pcbdoc import board_shape_box, read_pcbdoc
    size = _board_size(project)
    import project as projects_mod
    out = {"idea": [round(size[0], 3), round(size[1], 3)] if size else None, "pcb": None, "box": None, "differs": False, "parts": 0,
           "layers": projects_mod.layers(project), "pcb_layers": None, "layers_differ": False}
    try:
        pcb = _project_pcb(project)
        if not pcb or not pathlib.Path(pcb).is_file():
            return out
        out["pcb_layers"] = _stack_count(pcb)
        out["layers_differ"] = out["pcb_layers"] is not None and out["pcb_layers"] != out["layers"]
        box = board_shape_box(pcb)
        out["parts"] = len(read_pcbdoc(pathlib.Path(pcb)).get("components", []))
    except Exception:                                    # a status line must never stop a page
        return out
    if box:
        out["box"] = [round(v, 3) for v in box]
        out["pcb"] = [round(box[2] - box[0], 3), round(box[3] - box[1], 3)]
    if out["idea"] and out["pcb"]:
        out["differs"] = any(abs(a - b) > 0.1 for a, b in zip(out["idea"], out["pcb"]))
    return out


def _footprint_boxes(doc):
    """{ref: [x0, y0, x1, y1] mm}: the box of each part's pads (the footprint's extent as far as the saved board tells it); a part with
    no pad is its origin."""
    boxes = {}
    for p in doc.get("pads", []):
        ref, x, y = p.get("ref"), p.get("x_mm"), p.get("y_mm")
        if not ref or x is None or y is None:
            continue
        sx, sy = float(p.get("sx_mm") or 0.0) / 2, float(p.get("sy_mm") or 0.0) / 2
        if round(float(p.get("rot") or 0.0) / 90.0) % 2:
            sx, sy = sy, sx
        b = boxes.setdefault(ref, [x - sx, y - sy, x + sx, y + sy])
        b[:] = [min(b[0], x - sx), min(b[1], y - sy), max(b[2], x + sx), max(b[3], y + sy)]
    for c in doc.get("components", []):
        if c.get("ref") and c["ref"] not in boxes and c.get("x_mm") is not None:
            boxes[c["ref"]] = [c["x_mm"], c["y_mm"], c["x_mm"], c["y_mm"]]
    return boxes


def _parts_outside(pcb, box):
    """Refs of the parts of the saved PcbDoc whose footprint (its pads, not just its origin) is not wholly inside the rectangle `box` (mm)."""
    from altium.pcbdoc import read_pcbdoc
    x0, y0, x1, y1 = box
    doc = read_pcbdoc(pathlib.Path(pcb))
    boxes = _footprint_boxes(doc)
    return sorted(c["ref"] for c in doc.get("components", [])
                  if c.get("ref") and c["ref"] in boxes
                  and not (x0 - 0.01 <= boxes[c["ref"]][0] and boxes[c["ref"]][2] <= x1 + 0.01
                           and y0 - 0.01 <= boxes[c["ref"]][1] and boxes[c["ref"]][3] <= y1 + 0.01))


_OFF_BOARD = {}
NEW_BOARD_SHAPE_MM = (25.4, 25.4, 177.8, 177.8)        # the board shape Altium gives a new PcbDoc (T24), before it is set to the outline


def parts_off_board(project):
    """The one answer to "do parts lie outside the board?": (refs, w, h) of the saved PcbDoc's parts that are not wholly inside its
    current outline (w x h mm, read with board_shape_box, the test is _parts_outside); None when there is no board, no outline or it
    cannot be read; refs is [] when all parts are inside. Cached on the file's mtime and size."""
    from altium.pcbdoc import board_shape_box
    try:
        pcb = _project_pcb(project)
        if not pcb or not pathlib.Path(pcb).is_file():
            return None
        st = pathlib.Path(pcb).stat()
        key = (str(pcb), st.st_mtime_ns, st.st_size)
        if _OFF_BOARD.get("key") != (project, key):
            box = board_shape_box(pcb)
            if box and all(abs(a - b) < 0.2 for a, b in zip(box, NEW_BOARD_SHAPE_MM)):
                box = None              # the shape of a new board (never set to the outline): it says nothing about where the board is
            _OFF_BOARD.clear()
            _OFF_BOARD.update(key=(project, key), val=None if not box else
                              (_parts_outside(pcb, box), round(box[2] - box[0], 3), round(box[3] - box[1], 3)))
        return _OFF_BOARD["val"]
    except Exception:                                    # a status line must never stop a page
        return None


def off_board_line(found):
    """The plain line for parts_off_board's answer ('' when nothing lies outside)."""
    if not found or not found[0]:
        return ""
    n = len(found[0])
    return f"{n} part{'s' if n != 1 else ''} lie{'' if n != 1 else 's'} outside the {found[1]:g} x {found[2]:g} mm board: place the parts again"


def _copper_of(pcb):
    """(tracks, vias, polygons) on the copper layers of the saved PcbDoc, the tracks and polygons as lists of points (mm): what a new
    outline does not move."""
    from altium.pcbdoc import read_pcbdoc
    doc = read_pcbdoc(pathlib.Path(pcb))
    tracks = [[(t["x1_mm"], t["y1_mm"]), (t["x2_mm"], t["y2_mm"])] for t in doc.get("tracks", [])
              if 1 <= (t.get("layer") or 0) <= 32 and not t.get("in_component") and t.get("x1_mm") is not None]
    vias = [[(v["x_mm"], v["y_mm"])] for v in doc.get("vias", []) if v.get("x_mm") is not None]
    polys = [[tuple(p) for p in r.get("points_mm") or []] for r in doc.get("regions", [])
             if r.get("polygon") and 1 <= (r.get("layer") or 0) <= 32 and not r.get("in_component")]
    return tracks, vias, polys


def _copper_outside(tracks, vias, polys, box):
    """The copper items (lists of points, mm) with a point outside box [x0, y0, x1, y1]."""
    x0, y0, x1, y1 = box
    return [pts for pts in tracks + vias + polys
            if any(not (x0 - 0.01 <= px <= x1 + 0.01 and y0 - 0.01 <= py <= y1 + 0.01) for px, py in pts)]


class ResizeNeedsPlace(BridgeError):
    """The new outline would cut copper off: nothing was changed. The page offers one confirm that resizes and places again."""


def _copper_refusal(n, w, h):
    return ResizeNeedsPlace(f"The board has routing outside {w:g} x {h:g} mm ({n} track, via or pour item{'s' if n != 1 else ''} would lie beyond the edge): "
            "place the parts again first (Place, Replace: the routing is removed), then set the size. Nothing was changed.")


RESIZE_STAGES = 3


def resize_stage_text(n, what, total=RESIZE_STAGES):
    """The words of a board resize's stage on its card: "Resizing the board in Altium… (step N of M: changing the outline and saving)"."""
    return f"Resizing the board in Altium… (step {n} of {total}: {what})"


def resize_outline(project, width_mm=None, height_mm=None, replace=False):
    """Change the board outline of the project's existing PcbDoc to width x height mm (default: the idea's board size), the lower
    left corner stays where it is. The PcbDoc is copied to .advisor-backup first; a board that is open in Altium with unsaved changes
    is refused (nothing is changed); parts stay where they are and those that fall outside the new outline are named in `warnings`.
    The four outline corners and the outline drawing on Mechanical 1 (when it is our own four tracks) are set in Altium, the board
    shape a pour is clipped to is written in the closed file (_write_shape), then the file is read back.
    replace=True: copper that would lie outside does not refuse (the Place, Replace that follows removes the routing).
    Returns {"box", "old_box", "backup", "outside", "warnings", "problems", "restored"}."""
    from altium import layout
    from altium.pcbdoc import board_shape_box, read_pcbdoc
    prj, pcb = _linked(project), _project_pcb(project)
    if not pcb or not pathlib.Path(pcb).is_file():
        raise BridgeError("The project has no PcbDoc yet: place the parts first (altium.place_pcb). Nothing was changed.")
    if width_mm is None or height_mm is None:
        size = _board_size(project)
        width_mm, height_mm = size if size else (None, None)
    try:
        w, h = float(width_mm), float(height_mm)
    except (TypeError, ValueError):
        raise BridgeError("Give the board width and height in mm. Nothing was changed.") from None
    if layout.plan_outline((w, h)) is None:
        raise BridgeError("The board must be between 10 and 500 mm on each side. Nothing was changed.")
    try:       # the refusal that needs no Altium comes first (the Altium steps below take about 30 s): the saved file's outline and copper
        shape = board_shape_box(pcb)
        if shape:
            early = _copper_outside(*_copper_of(pcb), [shape[0], shape[1], round(shape[0] + w, 3), round(shape[1] + h, 3)])
            if early and not replace:
                raise _copper_refusal(len(early), w, h)
    except (AltiumReadError, OSError, KeyError):
        pass                    # the full check after the board state is read says it again
    ph = phases(RESIZE_STAGES)          # the card says which stage the resize is in (step-status): a 3 minute wait never looks frozen
    ph.go(resize_stage_text(1, "reading the board"))
    # 20/12: the unsaved-changes check and the outline read in ONE batch (one Altium round trip less). PCBCHECK only reads, and the batch
    # dispatcher clears any modified mark a read leaves; when the board holds unsaved changes the answer below refuses before anything is written.
    state = run_commands([("PROJECT", str(prj)), ("DOCSTATE", str(pcb)), ("PCBCHECK", str(pcb), "1")])
    if any(l.startswith("docstate open modified=1") for l in state):
        raise unsaved_error("The board is open in Altium with unsaved changes. Nothing was changed.")
    info = _pcbcheck_info(state)
    if info is None:
        raise BridgeError("Altium did not report the state of the board. Nothing was changed.")
    if not info["rect"]:
        raise BridgeError("The board outline is not a rectangle, so I cannot resize it: change it in Altium (Design > Board Shape). "
                          "Nothing was changed.")
    old = [round(v * MM_PER_MIL, 3) for v in info["box_mil"]]
    box = [old[0], old[1], round(old[0] + w, 3), round(old[1] + h, 3)]
    warnings = []
    try:
        outside = _parts_outside(pcb, box)
    except (AltiumReadError, OSError, KeyError):
        outside = []
        warnings.append("the parts could not be read to check that they fit inside the new outline: look at the board")
    if outside:
        warnings.insert(0, f"The parts were not moved: place the parts again. {len(outside)} part{'s' if len(outside) != 1 else ''} "
                        f"fall{'s' if len(outside) == 1 else ''} outside the new {w:g} x {h:g} mm outline: "
                        f"{_more(outside, 12)}")
    try:
        tracks, vias, polys = _copper_of(pcb)
    except (AltiumReadError, OSError, KeyError):
        tracks, vias, polys = [], [], []
        warnings.append("the copper of the board could not be read to check it against the new outline: look at the board")
    out_copper = _copper_outside(tracks, vias, polys, box)
    if out_copper and not replace:         # tracks and pours do not move with the outline: a smaller outline would leave copper beyond the board edge
        raise _copper_refusal(len(out_copper), w, h)
    if tracks or vias or polys:
        warnings.append("the board is already routed or poured: its copper stays as it is and a pour keeps its old shape; "
                        "route again (Replace) after the new size so the pours and the clearances to the edge are redone")
    backup = _backup(prj, [pcb])
    ph.go(resize_stage_text(2, "changing the outline and saving"))
    # the close (REVERT) rides in the same batch as the save: a refused step ends the batch, so the board is closed only after PCBSAVE
    # reported its save, and the read-back below still checks the saved file (one Altium round trip less)
    cmds = [("PROJECT", str(prj)), ("OUTLINERESIZE", str(pcb)) + tuple(f"{v:g}" for v in box) + (f"{layout.OUTLINE_WIDTH_MM:g}",),
            ("PCBSAVE", str(pcb)), ("REVERT", str(pcb))]          # closed: the board shape below is written in the file
    try:
        log = run_commands(cmds)
    except BridgeError as exc:
        raise _half_changed(exc, prj, pcb, "resized", f" The earlier file is in {backup}." if backup else "") from exc
    if any("outlineresize drawn=0 kept=" in l and not l.endswith("kept=0") for l in log):
        warnings.append("the outline on Mechanical 1 is a drawing of your own (not our four lines), so it was left as it was: redraw it "
                        "in Altium (Design > Board Shape > Create Primitives From Board Shape)")
    problems = []          # a resize that changed nothing is caught by the read-back below (the saved outline and board shape against the new box)
    ph.go(resize_stage_text(3, "checking the saved board"))
    why = _write_shape(pcb, box)
    if why:
        warnings.append(f"The board shape Altium holds could not be set ({why}). A ground pour would stay empty: redefine the board "
                        "shape in Altium (Design > Board Shape > Redefine Board Shape) before routing")
    try:
        got = board_shape_box(pcb)
        saved = read_pcbdoc(pathlib.Path(pcb), geometry=True)
        after = _pcbcheck_info(run_commands([("PROJECT", str(prj)), ("PCBCHECK", str(pcb), "1")]))
        if after is None or any(abs(v * MM_PER_MIL - b) > 0.05 for v, b in zip(after["box_mil"], box)) or not after["rect"]:
            problems.append(f"the saved board outline is not {w:g} x {h:g} mm")
        if got is None or any(abs(a - b) > 0.1 for a, b in zip(got, box)):
            problems.append("the saved board shape is not the new outline")
        if not any("kept=" in l for l in log):
            problems += layout.outline_drawing_problems(saved, box)
    except (BridgeError, AltiumReadError, OSError) as exc:
        problems.append(f"the resized board could not be read back: {exc}")
    restored = False
    if problems and backup:
        restored = _restore(prj, pcb, backup)
    _log(project, "resize-outline", box=box, old_box=old, backup=backup, outside=outside, problems=problems, warnings=warnings, restored=restored)
    if problems:
        raise BridgeError(_then("The board was resized but did not check out: " + "; ".join(problems[:4]),
                          (" The board file was put back as it was before (backup kept)." if restored else f" The backup is in {backup}.")))
    return {"box": box, "old_box": old, "backup": backup, "outside": outside, "warnings": warnings, "problems": problems, "restored": restored}


def _mechanical_parts(items, outline, fps, parts, refs_lines=None, size=None):
    """The mounting holes (H1..) and keep-outs (KO1..) of the student's confirmed constraints for a board outline, as extra parts to
    place, plus the placement rules the constraints give the planner. Returns (holes, keepouts, rules, warnings): holes and keepouts
    are part dicts {ref, footprint, pins: [], mech: "hole"|"keepout", x, y}; rules is layout.plan_placement's `rules`.
    A footprint the project library does not hold yet is a warning (build the library), never a silent skip."""
    import constraints
    refs, lines = refs_lines if refs_lines else (None, None)
    pl = constraints.plan_for_board(items, outline, refs, lines, size=size)
    warnings = layout.tag_warnings("other", pl["findings"])
    out = {"hole": [], "keepout": []}
    for kind, lst in (("hole", pl["holes"]), ("keepout", pl["keepouts"])):
        for m in lst:
            if m["footprint"] not in fps:
                warnings.append(layout.Warn("holes", f"constraint {m['item']}: the project library has no footprint {m['footprint']} yet, so the {kind} "
                                "was not placed: run library.build, then place again"))
                continue
            out[kind].append({"ref": m["ref"], "footprint": m["footprint"], "symbol": "", "lib_ref": "", "pins": [], "mech": kind,
                              "x": m["x"], "y": m["y"], "rect": m.get("rect"), **({"hole_mm": m["dia"]} if m.get("dia") else {})})
    have = {p["ref"] for p in parts}
    rules = {"fixed": {h["ref"]: (h["x"], h["y"], 0) for h in out["hole"]}, "keepouts": [k["rect"] for k in out["keepout"]],
             "edge": {r: s for r, s in pl["edge"].items() if r in have}, "apart": [], "antenna": {}}
    for r in pl["edge"]:
        if r not in have:
            warnings.append(layout.Warn("other", f"constraint: {r} is not in the netlist, so it was not put at an edge"))
    for a, b, mm in pl["apart"]:
        if a in have and b in have:
            rules["apart"].append((a, b, mm))
        else:
            warnings.append(layout.Warn("other", f"constraint: {a if a not in have else b} is not in the netlist, so the {mm:g} mm distance to it is not enforced"))
    for p in parts:                      # a radio module (library manifest rf) goes to an edge with its antenna outwards
        if p.get("rf_antenna_deg") is not None:
            rules["antenna"][p["ref"]] = p["rf_antenna_deg"]
    return out["hole"], out["keepout"], rules, warnings


_DISTANCE_LINE = re.compile(r"^(?:placement error: )?(\S+) (?:is [\d.]+ mm from |\(load capacitor of |is nearer to the IC )")


def _new_distance_lines(told, found):
    """The distance lines of `found` (the check of the saved board) the warnings already `told` (the planner's) do not say: one line per
    problem. The planner measures a cap to the pin it chose, the check to the nearest supply pin from Altium's pad positions: the same
    cap can have another pin or another tenth of a mm, so a line counts as told when its cap has a distance line (with or without the
    "placement error: " prefix, which the ranking of the warnings keys on) or the same text."""
    capped = {m.group(1) for m in map(_DISTANCE_LINE.match, told) if m}
    same = {w.removeprefix("placement error: ") for w in told}
    return [w for w in found if w not in same and not ((m := _DISTANCE_LINE.match(w)) and m.group(1) in capped)]


PLACED_POSES = ".advisor-placed-poses.json"      # beside the PcbDoc: where the tool's last placement put each part, as saved
HAND_TOL_MM = 0.05


def _pose(c):
    """(x, y, rot, layer) of a read_pcbdoc component, None when its place is not known."""
    if not isinstance(c.get("x_mm"), (int, float)) or not isinstance(c.get("y_mm"), (int, float)):
        return None
    return (round(c["x_mm"], 4), round(c["y_mm"], 4), int(round(c.get("rotation") or 0)) % 360, str(c.get("layer") or "TOP").upper())


def record_placed_poses(pcb, saved, refs, hand=(), outline=None):
    """Keep where the tool's placement put `refs` on the saved board (saved = read_pcbdoc dict), so a later Place can tell the parts the
    student moved by hand. hand: the parts the student placed by hand and a Place kept (F5: a later Place keeps them too); outline: the board
    outline the placement was made on (a later Keep refuses a changed one). Never raises: without the record a later Place keeps nothing."""
    try:
        poses = {c["ref"]: list(_pose(c)) for c in saved.get("components", []) if c.get("ref") in set(refs) and _pose(c)}
        rec = {"poses": poses, "hand": sorted(set(hand) & set(poses))}
        if outline:
            rec["outline"] = [round(float(v), 4) for v in outline]
        pathlib.Path(pcb).with_name(PLACED_POSES).write_text(json.dumps(rec, indent=1), encoding="utf-8")
    except (OSError, TypeError, ValueError):
        pass


def hand_state(pcb, refs=None, doc=None):
    """F5, read only: what Place must know of the board on the table. {"board": {ref: (x, y, rot)} of the top-side parts, "moved_now": the
    parts moved or turned by hand since the last placement (hand_moved), "hand": those plus the parts a Place kept where the student had put
    them and that still stand there, "was": {ref: pose at the last placement} of moved_now, "flipped": parts moved to the bottom side,
    "outline": the outline of the last placement or None, "doc": the board read}. Empty lists when the tool has no record of its placement."""
    from altium.pcbdoc import read_pcbdoc
    out = {"board": {}, "moved_now": [], "hand": [], "was": {}, "flipped": [], "outline": None, "doc": doc}
    try:
        rec = json.loads(pathlib.Path(pcb).with_name(PLACED_POSES).read_text(encoding="utf-8"))
        if out["doc"] is None:
            out["doc"] = read_pcbdoc(pathlib.Path(pcb), geometry=True)
    except Exception:          # noqa: BLE001  no record, or a board that cannot be read: nothing is known to be the student's
        return out
    poses = rec.get("poses") or {}
    for c in out["doc"].get("components", []):
        pose = _pose(c)
        if c.get("ref") and pose and pose[3] == "TOP":
            out["board"][c["ref"]] = pose[:3]
    moved, flipped = hand_moved(pcb, refs)
    out["moved_now"], out["flipped"] = sorted(moved), flipped
    out["was"] = {r: tuple(poses[r][:3]) for r in moved if r in poses}
    kept = [r for r in rec.get("hand") or [] if r in out["board"] and r not in moved and (refs is None or r in refs)]
    out["hand"] = sorted(set(moved) | set(kept))
    if isinstance(rec.get("outline"), list) and len(rec["outline"]) == 4:
        out["outline"] = [float(v) for v in rec["outline"]]
    return out


def hand_moved(pcb, refs=None):
    """({ref: (x, y, rot)} of the parts on the saved board that are not where the tool's last placement put them (moved or turned by
    hand in Altium and saved), [refs moved to the bottom side]). Only parts of `refs` (all when None). ({}, []) when the tool has no
    record of its placement or the board cannot be read: nothing is kept that is not known."""
    from altium.pcbdoc import read_pcbdoc
    try:
        rec = json.loads(pathlib.Path(pcb).with_name(PLACED_POSES).read_text(encoding="utf-8")).get("poses") or {}
        doc = read_pcbdoc(pathlib.Path(pcb), geometry=True)
    except Exception:          # noqa: BLE001  no record, or a board that cannot be read
        return {}, []
    moved, flipped = {}, []
    for c in doc.get("components", []):
        ref = c.get("ref")
        was, now = rec.get(ref), _pose(c)
        if not ref or not was or not now or (refs is not None and ref not in refs):
            continue
        same = abs(now[0] - was[0]) <= HAND_TOL_MM and abs(now[1] - was[1]) <= HAND_TOL_MM and now[2] == int(was[2]) and now[3] == str(was[3]).upper()
        if same:
            continue
        if now[3] != "TOP":
            flipped.append(ref)
        elif now[2] in (0, 90, 180, 270):
            moved[ref] = (now[0], now[1], now[2])
    return moved, sorted(flipped)


CURED_BY_WRITE = re.compile(r" is not on the saved board$| has footprint .*, the netlist says | is on net .*, the netlist says "
                            r"|^parts on the board that are not in the netlist: | sits at \(")      # read-back problems that writing the board cures
PLACEMENT_RECORDS = ".advisor-placement-records.json"      # beside the PcbDoc: the decoupling and crystal distances of the last placement
ROUTED_COPPER = ".advisor-routed-copper.json"      # beside the PcbDoc: the tracks, arcs and vias per net as the tool's last route left them, as saved


def _copper_items(doc):
    """{net: [item]} of the copper on a read_pcbdoc dict that belongs to no footprint: a track [t, layer, x1, y1, x2, y2, width] (ends in a
    fixed order), an arc [a, layer, cx, cy, r, a1, a2, width], a via [v, 0, x, y, dia]. Copper without a net is not told apart per net."""
    out = {}
    for t in doc.get("tracks", []):
        if t.get("net") and not t.get("in_component") and t.get("x1_mm") is not None:
            a, b = sorted(((round(t["x1_mm"], 4), round(t["y1_mm"], 4)), (round(t["x2_mm"], 4), round(t["y2_mm"], 4))))
            out.setdefault(t["net"], []).append(["t", t.get("layer"), *a, *b, round(t.get("width_mm") or 0.0, 4)])
    for a in doc.get("arcs", []):
        if a.get("net") and not a.get("in_component") and a.get("cx_mm") is not None:
            out.setdefault(a["net"], []).append(["a", a.get("layer"), a["cx_mm"], a["cy_mm"], a.get("r_mm") or 0.0, a.get("a1") or 0.0, a.get("a2") or 0.0,
                                                 a.get("width_mm") or 0.0])
    for v in doc.get("vias", []):
        if v.get("net") and not v.get("in_component") and v.get("x_mm") is not None:
            out.setdefault(v["net"], []).append(["v", 0, v["x_mm"], v["y_mm"], v.get("dia_mm") or 0.0])
    return out


def _same_item(a, b):
    """The same copper, within HAND_TOL_MM (angles within half a degree): what Altium rounds on save is no hand edit."""
    return (len(a) == len(b) and a[:2] == b[:2]
            and all(abs(x - y) <= (0.5 if a[0] == "a" and i in (5, 6) else HAND_TOL_MM) for i, (x, y) in enumerate(zip(a[2:], b[2:]), 2)))


def _net_differs(was, now):
    free = list(was)
    for it in now:
        k = next((i for i, w in enumerate(free) if _same_item(it, w)), None)
        if k is None:
            return True
        free.pop(k)
    return bool(free)


def record_routed_copper(pcb, saved, keep=()):
    """Keep the copper of the saved board (read_pcbdoc dict) per net as what the tool's route left, so a later Route can tell the nets the
    student routed or changed by hand. The nets of `keep` stay as the record had them (hand work the run did not touch is no tool copper).
    Never raises: without the record a later Route keeps nothing, as before."""
    try:
        path = pathlib.Path(pcb).with_name(ROUTED_COPPER)
        try:
            old = json.loads(path.read_text(encoding="utf-8")).get("nets") or {}
        except (OSError, ValueError):
            old = {}
        nets = {n: it for n, it in _copper_items(saved).items() if n not in keep}
        nets.update({n: old[n] for n in keep if n in old})
        path.write_text(json.dumps({"nets": nets}, indent=1), encoding="utf-8")
    except (OSError, TypeError, ValueError):
        pass


def forget_routed_copper(pcb):
    """A new placement removes the routing: the record of it goes too."""
    try:
        pathlib.Path(pcb).with_name(ROUTED_COPPER).unlink()
    except OSError:
        pass


def hand_routed(pcb, doc=None):
    """[nets] whose copper on the saved board (`doc`: its read_pcbdoc dict, read from `pcb` when not given) differs from what the tool's last
    route recorded: copper added, moved or deleted by hand in Altium and saved. [] when the tool has no record of a route or the board
    cannot be read: nothing is kept that is not known."""
    from altium.pcbdoc import read_pcbdoc
    try:
        rec = json.loads(pathlib.Path(pcb).with_name(ROUTED_COPPER).read_text(encoding="utf-8")).get("nets")
        if not isinstance(rec, dict):
            return []
        now = _copper_items(doc if doc is not None else read_pcbdoc(pathlib.Path(pcb), geometry=True))
    except Exception:          # noqa: BLE001  no record, or a board that cannot be read
        return []
    return sorted(n for n in set(rec) | set(now) if _net_differs(rec.get(n) or [], now.get(n) or []))


def movable_copper(pcb, doc, exclude=()):
    """{net: [the track and via dicts of `doc` (read_pcbdoc) of that net]}: the routed copper a rest run may take up and route again.
    Only a net whose copper on the board is exactly what the tool's last route recorded (ROUTED_COPPER) counts, all of it tracks and
    vias outside footprints; a net the student routed or changed by hand (hand_routed), a net with arcs, copper without a net, the nets
    of `exclude`, and everything when there is no record, are not known to be the tool's own: they are never moved."""
    try:
        rec = json.loads(pathlib.Path(pcb).with_name(ROUTED_COPPER).read_text(encoding="utf-8")).get("nets")
    except (OSError, ValueError, AttributeError):
        return {}
    if not isinstance(rec, dict):
        return {}
    out = {}
    for net, items in _copper_items(doc).items():
        if net in exclude or net not in rec or any(i[0] == "a" for i in items) or _net_differs(rec.get(net) or [], items):
            continue
        out[net] = [o for k in ("tracks", "vias") for o in doc.get(k, []) if o.get("net") == net and not o.get("in_component")]
    return out


def _previous_board(pcb, parts, replace):
    """(records, poses) of the placement that is on the board now: layout.constraint_records of the saved PcbDoc and {IC ref: (x, y, rot)}
    of its U/IC parts, so the student's own moves count and a record file of an older version without offsets does no harm. When
    the board cannot be read: the record file's records and no poses. ({}, {}) when not replacing."""
    if not replace:
        return {}, {}
    from altium import layout
    from altium.pcbdoc import read_pcbdoc
    try:
        doc = read_pcbdoc(pathlib.Path(pcb), geometry=True)
        want = {p["ref"] for p in parts if layout.is_ic_ref(p["ref"])}
        poses = {c["ref"]: (c["x_mm"], c["y_mm"], int(round(c.get("rotation") or 0)) % 360) for c in doc.get("components", [])
                 if c.get("ref") in want and isinstance(c.get("x_mm"), (int, float)) and isinstance(c.get("y_mm"), (int, float))
                 and int(round(c.get("rotation") or 0)) % 360 in (0, 90, 180, 270)}
        return layout.constraint_records(doc, parts), poses
    except Exception:                 # a parse error (struct.error ...) must not stop the placement
        pass
    try:
        rec = json.loads(pathlib.Path(pcb).with_name(PLACEMENT_RECORDS).read_text(encoding="utf-8"))
        return (rec if isinstance(rec, dict) else {}), {}
    except (OSError, ValueError):
        return {}, {}


def _previous_records(pcb, parts, replace):
    return _previous_board(pcb, parts, replace)[0]


def _routing_lost(pcb):
    """{tracks, vias, pours} of copper on the saved PcbDoc: what a new placement deletes. {} when the file cannot be read (the
    caller then says it without numbers, never guesses them)."""
    from altium.pcbdoc import read_pcbdoc
    try:
        doc = read_pcbdoc(pathlib.Path(pcb))
    except Exception:          # only wording depends on this: a parse error (struct.error ...) must not abort the chat turn
        return {}
    cu = lambda it: isinstance(it.get("layer"), int) and 1 <= it["layer"] <= 32
    return {"tracks": sum(1 for t in doc.get("tracks", []) if cu(t)), "vias": len(doc.get("vias", [])),
            "pours": len(doc.get("polygons", []))}


def _routing_words(lost):
    """"12 tracks, 3 vias and 1 pour" for the counts of _routing_lost, '' when nothing is there or nothing is known."""
    bits = [f"{n} {w if n != 1 else w.rstrip('s')}" for w, n in (("tracks", lost.get("tracks", 0)), ("vias", lost.get("vias", 0)),
                                                                  ("pours", lost.get("pours", 0))) if n]
    return ", ".join(bits[:-1]) + (" and " if len(bits) > 1 else "") + bits[-1] if bits else ""


PLACE_CHUNK = 4          # parts per script run: about 15-30 s, so the step's line can say "Placed 8 of 14 parts" between runs


def split_place_commands(cmds, chunk=PLACE_CHUNK):
    """The place batch as consecutive runs of the same commands in the same order: [head + first parts], [parts], ..., [last parts + tail].
    A part is its PLACEFP line with the PADNET lines that follow it; head is everything before the first PLACEFP (runs once, in the first
    run), tail everything after the last part's lines (PCBSAVE ..., runs once, in the last run). Returns (runs, parts per run)."""
    first = next((i for i, c in enumerate(cmds) if c[0] == "PLACEFP"), len(cmds))
    groups = []
    end = first
    for i in range(first, len(cmds)):
        if cmds[i][0] == "PLACEFP":
            groups.append([cmds[i]])
        elif cmds[i][0] == "PADNET" and groups:
            groups[-1].append(cmds[i])
        else:
            break
        end = i + 1
    if not groups:
        return [list(cmds)], [0]
    runs = [[c for g in groups[i:i + chunk] for c in g] for i in range(0, len(groups), chunk)]
    counts = [sum(1 for c in r if c[0] == "PLACEFP") for r in runs]
    runs[0] = list(cmds[:first]) + runs[0]
    runs[-1] = runs[-1] + list(cmds[end:])
    return runs, counts


def _run_place_chunks(prj, pcb, cmds, ph):
    """Run the place batch chunk by chunk and tell the count after each one. Nothing is saved before the last run (PCBSAVE is in its tail), so
    a failure in any run, or a Stop between two runs, closes the board without saving: the file on disk is as it was (see _half_changed)."""
    runs, counts = split_place_commands(cmds)
    total, done = sum(counts), 0
    gate = getattr(_PROGRESS, "gate", None)
    for n, (run, k) in enumerate(zip(runs, counts)):
        try:
            if n and gate:
                gate.stop()                       # the student's Stop: raises between two runs, never inside one
            run_commands([("PROJECT", str(prj))] + run, total_timeout=900)
        except BridgeError as exc:
            raise _half_changed(exc, prj, pcb, "placed") from exc
        except BaseException as exc:              # Stop (or anything else) between runs: the unsaved board is closed, the file stays as it was
            words = _revert(prj, pcb, "placed")
            if RELOAD_WORDS in words:
                raise BoardHalfChanged(_cause_words(exc) + words) from exc
            raise
        done += k
        if total and n < len(runs) - 1:
            ph.count_in_stage(f"Placed {done} of {total} parts", done, total, "parts", event_text=f"Placed parts {done - k + 1}-{done}")


BOARD_NOT_EMPTY = re.compile(r"the board already has \d+ parts or copper objects")      # PCBCHECK without replace
SILK_LABEL = re.compile(r"^designators? |: designator is not shown on the board$")      # a fault of a designator's silkscreen, not of copper or a part


def place_on(prj, pcb, pcblib, parts, size=None, clearance_mm=0.0, replace=False, connector_dirs=None, edge_copper_mm=0.3,
             constraint_items=None, refs_lines=None, layers=2, keep_hand=True, model_said=()):
    """Place `parts` ([{ref, footprint, lib_ref, pins}]) from the PcbLib on the PcbDoc, create the outline from `size` when the board
    only has the placeholder outline of a new PcbDoc (an outline somebody drew is kept), save, and read the file back.
    Refuses a board that already has parts or copper unless replace is true; the PcbDoc is copied to .advisor-backup first.
    Returns {"placed", "outline", "outline_created", "warnings", "backup", "problems", "drc"}; problems non-empty = placed but
    the saved file does not match the netlist."""
    from altium import layout
    from altium.pcbdoc import read_pcbdoc
    prj, pcb, pcblib = pathlib.Path(prj), pathlib.Path(pcb), pathlib.Path(pcblib)
    fps = _place_inputs(pcb, pcblib, parts, layers)       # the refusals before any Altium command (place_check runs the same)
    for name in model_said:                    # the library line already says this footprint's 3D model is in the wrong place (one rule, one finding)
        if name in fps:
            fps[name]["model_said"] = True
    ph = phases(5)
    ph.go("Checking the board and the library before placing")
    lost = _routing_lost(pcb) if pathlib.Path(pcb).is_file() else {}
    routed = _routing_words(lost)
    settled = None          # C54: the refusal a Place without replace gives when the board would have to change after all
    try:
        log = run_commands([("PROJECT", str(prj)), ("PCBCHECK", str(pcb), "1" if replace else "0")])     # Altium's own view first
    except BridgeError as exc:
        if not BOARD_NOT_EMPTY.search(str(exc)):
            raise
        refusal = exc
        if routed:
            # the refusal says what is lost, in numbers: the one confirm (Replace) is then an informed one
            said = re.sub(r"(the board already has \d+ parts or copper objects)",
                          rf"\1, among them routing of {routed} that placing again deletes", str(exc), count=1)
            refusal = BridgeError(said + ". Replacing deletes that routing and places the parts anew; a part the student moved by hand in "
                                     "Altium and saved stays where they put it (the board file is copied to a backup first).")
        st = hand_state(pcb, {p["ref"] for p in parts}) if keep_hand else {"hand": []}
        if not st["hand"] or st["moved_now"] or st["flipped"]:
            raise refusal from exc
        # nothing moved since a Place kept the hand moves: plan the Keep (reads only); it is the answer when nothing has to move
        settled, replace = refusal, True
        log = run_commands([("PROJECT", str(prj)), ("PCBCHECK", str(pcb), "1")])
    info = _pcbcheck_info(log)
    if info is None:
        raise BridgeError("Altium did not report the state of the board.")
    placeholder = info["box_mil"] == NEW_BOARD_BOX_MIL and info["points"] == 4 and info["parts"] == 0
    if info["box_mil"] == NEW_BOARD_BOX_MIL and info["points"] == 4 and info["parts"] > 0:
        raise BridgeError("The board has parts and an outline of exactly the size of a new board: I cannot tell whether that outline was "
                          "drawn on purpose. Ask the student whether it is the real board outline.")
    if not placeholder and not info["rect"]:
        raise BridgeError("The board outline is not a rectangle, so I cannot tell whether the parts fit inside it. Draw a rectangular "
                          "outline in Altium (or delete the outline so I create one from the board size) and try again.")
    warnings = []
    routing_said = f"Placing again deleted the routing of the board ({routed}); the earlier file is in the backup folder." if replace and routed else ""
    if placeholder:
        outline = layout.plan_outline(size)
        if outline is None:
            raise BridgeError("The board has no outline yet and the project does not say how big the board is (idea: board size). "
                              "Ask the student for the board width and height in mm (do not guess), record it with idea.update, or draw the outline in Altium first. Nothing was changed.")
        create = True
    else:
        outline = [round(v * MM_PER_MIL, 3) for v in info["box_mil"]]
        create = False
    # which way each connector opens: read from its footprint (a connector whose opening cannot be told is still warned about by the
    # planner); an explicit entry of the caller wins. Without this every connector got the "check the mating face" warning.
    derived = {p["ref"]: layout.opening_dir(fps[p["footprint"]]) for p in parts if layout.is_connector(p["ref"]) and p.get("footprint") in fps}
    connector_dirs = {**{r: d for r, d in derived.items() if d is not None}, **(connector_dirs or {})}
    holes, keepouts, rules, mech_warnings = _mechanical_parts(constraint_items or [], outline, fps, parts, refs_lines, size)
    rf = layout.rf_rules(parts, fps)         # a radio module / antenna connector gets its rule without anybody asking (kiln LTE run, E6)
    for r, d in rf["antenna"].items():
        rules["antenna"].setdefault(r, d)
    rules["edge"].update({r: s for r, s in rf["edge"].items() if r not in rules["antenna"] and r not in rules["edge"]})
    rules["apart"] += rf["apart"]
    mech_warnings = mech_warnings + layout.tag_warnings("other", rf["notes"])
    # W20: the board on the table is only compared with (regression_warnings below), never started from. A plan that starts from
    # the last board's caps and IC poses drifts: the same BOM placed twice gave caps 2.5 -> 7.3 mm from their pin (live 11/12).
    previous, _poses = _previous_board(pcb, parts, replace)
    kept, said, state, pre_bad = [], [], None, []
    if replace and keep_hand and not placeholder:      # F5: parts the student placed by hand: they stay, and so does every other part
        state = hand_state(pcb, {p["ref"] for p in parts})
    if state and (state["hand"] or state["flipped"]):
        kept = state["hand"]

        def refuse(why):
            err = BridgeError(f"{why}. Nothing was changed. Place everything again to place every part anew (the parts you moved too).")
            err.full_offer = True          # the page offers "Place everything again" (the click is the consent)
            return err
        if state["flipped"]:
            raise refuse(f"{', '.join(state['flipped'][:8])} {'were' if len(state['flipped']) != 1 else 'was'} moved to the bottom side by hand; "
                         "keeping the other parts works on the top side only")
        if state["outline"] and any(abs(a - b) > 0.05 for a, b in zip(state["outline"], outline)):
            w0, h0 = state["outline"][2] - state["outline"][0], state["outline"][3] - state["outline"][1]
            raise refuse(f"The board outline changed since the last placement ({w0:g} x {h0:g} mm then, {outline[2] - outline[0]:g} x "
                         f"{outline[3] - outline[1]:g} mm now), so the parts cannot simply stay where they are")
        ph.go(f"Keeping the parts where they are, {len(kept)} placed by hand")
        # the board as it is against the design, with the read-back a written board gets (verify_layout): a problem a write cures (a net, a
        # footprint, a part, a hole or keep-out of the rules) writes the board with every part where it stands; one it cannot cure (two parts
        # the student put too close, their silkscreen) is named as a warning and never causes a write, nor an undo of the write
        import constraints
        doc0 = state["doc"] or {}
        comps = {c.get("ref"): c for c in doc0.get("components", [])}
        ko_refs = {k["ref"] for k in keepouts}
        known = {p["ref"] for p in parts + holes} | ko_refs
        stale_ko = sorted(r for r in comps if r not in known and re.fullmatch(re.escape(constraints.KEEPOUT_PREFIX) + r"\d+", str(r)))
        board_now = {r: pose for r, pose in state["board"].items() if r not in ko_refs and r not in stale_ko}
        changed_fp = {p["ref"]: p["footprint"] for p in parts + holes
                      if p["ref"] in comps and comps[p["ref"]].get("pattern") and comps[p["ref"]]["pattern"] != p["footprint"]}
        mech_places = [{"ref": m["ref"], "x": m["x"], "y": m["y"], "rot": 0} for m in holes + keepouts]
        design = layout.verify_layout(doc0, parts + holes + keepouts, outline, clearance_mm, places=mech_places, footprints=fps,
                                      edge_copper_mm=edge_copper_mm)
        cure = [d for d in design if CURED_BY_WRITE.search(d)]
        pre_bad = [d for d in design if d not in cure]
        if layers == 4 and _stack_count(pcb) != 4:
            cure.append(f"the board is set to 4 copper layers and the file has {_stack_count(pcb) or 'an unknown number of'}")
        res = layout.keep_placement(parts + holes, fps, outline, board_now, kept, state["moved_now"], clearance_mm=clearance_mm,
                                    connector_dirs=connector_dirs, edge_copper_mm=edge_copper_mm, rules=rules, was=state["was"], changed_fp=changed_fp)
        if res["refusal"]:
            raise refuse(res["refusal"][0].upper() + res["refusal"][1:])
        cure = [d for d in cure if not any(d.startswith(f"{r} has footprint ") for r in res["changed_fp"])]      # said as its own sentence
        if cure:
            res["why_write"] = [f"The board did not match the design ({names_list(cure, 4, '; ')}), so it was "
                                "written again with every part where it stands."]
            res["unchanged"] = False          # its places are the board's poses: every part is written where it stands
        if settled and not res["unchanged"]:       # the board would be written and its routing removed: never without the question
            raise settled
        said = layout.keep_words(res, kept)
        if res["unchanged"]:              # nothing has to move and nothing is missing: no Altium write, the routing stays (F5 item 4)
            warnings += layout.tag_warnings("other", [f"board check: {d}" for d in pre_bad])      # still on the board: nothing was written
            saved = state["doc"]
            record_placed_poses(pcb, saved, [p["ref"] for p in parts], hand=kept, outline=outline)
            warnings += mech_warnings + layout.verify_notices(saved) + _new_distance_lines(warnings, layout.decap_distance_warnings(saved, parts))
            try:
                from checks import board as board_checks
                drills = [f["message"] for f in board_checks.check_drills(saved)]
            except Exception:                                # a check that cannot run must not hide the result
                drills = []
            warnings = list(dict.fromkeys(warnings))
            return {"placed": [], "outline": outline, "outline_created": False, "warnings": warnings, "warning_items": layout.warning_items(warnings),
                    "backup": "", "problems": [], "pads": len(saved.get("pads", [])), "restored": False, "places": [], "drill_findings": drills,
                    "kept_by_hand": kept, "unchanged": True, "moved": {}, "new": [], "keep_said": said,
                    "mechanical": {"holes": [h["ref"] for h in holes], "keepouts": [k["ref"] for k in keepouts]}}
        plan = {"places": res["places"], "warnings": [], "errors": [], "findings": res["findings"]}
    else:
        ph.go(f"Planning where the {len(parts)} parts go")
        plan = layout.plan_placement(parts + holes, fps, outline, clearance_mm=clearance_mm, connector_dirs=connector_dirs,
                                     edge_copper_mm=edge_copper_mm, rules=rules)
    if plan["errors"]:
        msg = "The parts cannot be placed: " + "; ".join(plan["errors"][:6])
        offer = plan.get("size_offer")
        if offer and size and not placeholder and abs(size[0] * size[1] - (outline[2] - outline[0]) * (outline[3] - outline[1])) > 1.0:
            msg += f" (the board file's outline is the one measured; the idea says {layout.size_words(size)})"
        err = BridgeError(sentence(msg))              # one sentence, ended: what the page or the server adds after it starts a new one
        if offer:
            err.size_offer = list(offer)          # the page offers the recommended size on the resize button
        raise err
    if routing_said:
        if kept:
            said.append(routing_said)        # Keep: said with what moved, so the warnings of the board stay the same on the next Place
        else:
            warnings.append(layout.Warn("other", routing_said))
    warnings += mech_warnings + plan["warnings"]
    plan["places"] = plan["places"] + [{"ref": k["ref"], "footprint": k["footprint"], "x": k["x"], "y": k["y"], "rot": 0,
                                        "label": [k["x"], k["y"]], "label_h": layout.LABEL_H, "label_rot": 0} for k in keepouts]
    parts = parts + holes + keepouts
    backup = board_backup(prj, pcb, kind="place", parts=info["parts"])        # with the side files, so Back to the previous placement can bring it all back
    if layers == 4:          # the stack-up is set before anything is placed (the backup above holds the board as it was)
        try:
            ensure_stack(prj, pcb, 4)
        except StackNotVerified as exc:      # nothing of the stack values was written: said in words, the placement goes on
            warnings.append(layout.Warn("other", str(exc)))
        except StackBoardDirty:              # unsaved edits of the student: never closed, never put back over
            raise
        except BridgeError as exc:           # a stack-up that failed halfway must not leave the file changed
            back = _restore(prj, pcb, backup) if backup else False
            raise BridgeError(_then(str(exc), " The board file was put back as it was before (backup kept)." if back else f" The backup is in {backup}.")) from exc
    links = _sch_links(prj)
    parts = [dict(p, uid=links[p["ref"]][0], sheet=links[p["ref"]][1]) if p["ref"] in links else p for p in parts]
    try:                                                 # did somebody already draw the outline? (it is then never touched)
        before_tracks, before_arcs = layout.outline_layer_free(read_pcbdoc(pcb))
        had_drawing = bool(before_tracks or before_arcs)
    except (AltiumReadError, OSError):
        had_drawing = False
    cmds = layout.plan_commands(pcb, outline, create, plan["places"], fps, parts, pcblib, replace=replace, draw_outline=True)
    ph.go(f"Placing {len(plan['places'])} parts in Altium, then saving the board")
    _run_place_chunks(prj, pcb, cmds, ph)
    ph.go("Reading the saved board back")
    problems = []
    try:
        saved = read_pcbdoc(pcb, geometry=True)
    except (AltiumReadError, OSError) as exc:
        back = _restore(prj, pcb, backup) if backup else False
        raise BridgeError(_then(f"Placed and saved, but the PcbDoc could not be read back: {exc}",
                                " The board file was put back as it was before (backup kept)." if back else f" The backup is in {backup}.")) from exc
    ph.go("Checking the placement against the plan and the netlist")
    found = layout.verify_layout(saved, parts, outline, clearance_mm, places=plan["places"], footprints=fps, edge_copper_mm=edge_copper_mm)
    # Keep: what was on the board before and still is never undoes the write, it is a warning; what the write cured (a part moved out of the way) is not said
    warnings += layout.tag_warnings("other", [f"board check: {d}" for d in found if d in pre_bad])
    found = [d for d in found if d not in pre_bad]
    if kept:            # live 16/12: in a Keep a designator's silkscreen never rejects the placement (R1, not moved, "over pad J1-3"): a warning
        label = [d for d in found if SILK_LABEL.search(d)]
        warnings += layout.tag_warnings("other", [f"silkscreen: {d} - move or hide that designator in Altium; the placement stands" for d in label])
        found = [d for d in found if d not in label]
    problems += found
    warnings += layout.verify_notices(saved)                      # what could not be checked: a notice, never a reason to undo
    warnings += _new_distance_lines(warnings, layout.decap_distance_warnings(saved, parts))   # a far decoupling cap is a warning, never a reason to undo the placement
    try:        # R3 / W24: a re-placement that put a constrained part (decoupling cap, crystal) farther from its pin than the last one names that record
        rec_file = pcb.with_name(PLACEMENT_RECORDS)
        now_rec = layout.constraint_records(saved, parts)
        before_rec = previous or (json.loads(rec_file.read_text(encoding="utf-8")) if rec_file.is_file() else {})   # the board on the table (the planner is not given it, W20): only the comparison below uses it
        if not kept:                 # Keep names every part it moved and why (keep_said): no second, changing list in the warnings
            warnings += layout.regression_warnings(before_rec, now_rec)
        if not problems:
            rec_file.write_text(json.dumps(now_rec, indent=1), encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        warnings.append(layout.Warn("other", f"decoupling and crystal distances were not compared with the previous placement (the record could not be read or written: {type(exc).__name__}); the placement stands"))
    drawing = layout.outline_drawing_problems(saved, outline)      # a closed drawing of the board shape on the outline layer
    if had_drawing:                                      # the student's own drawing stays; a mismatch is theirs to look at
        warnings += layout.tag_warnings("other", drawing)
    else:
        problems += drawing
    try:                                                 # the outline Altium really holds, after the save
        after = _pcbcheck_info(run_commands([("PROJECT", str(prj)), ("PCBCHECK", str(pcb), "1")]))
    except BridgeError:
        after = None
    if after is not None:
        got = [v * MM_PER_MIL for v in after["box_mil"]]
        if any(abs(a - b) > 0.05 for a, b in zip(got, outline)) or not after["rect"]:
            problems.append(f"the saved board outline is {[round(v, 2) for v in got]} mm with {after['points']} points, planned {outline}")
    if not problems:                                     # the shape a pour is clipped to must be the outline too (T24)
        why = _fit_shape(prj, pcb, [v * MM_PER_MIL for v in after["box_mil"]] if after is not None else outline)
        if why:
            warnings.append(layout.Warn("other", f"The board shape Altium holds is not the board outline and could not be set ({why}). A ground pour would stay "
                            "empty: redefine the board shape in Altium (Design > Board Shape > Redefine Board Shape) before routing"))
    try:
        from checks import board as board_checks
        drills = [f["message"] for f in board_checks.check_drills(saved)]
    except Exception:                                    # a check that cannot run must not hide the placement result
        drills = []
    restored = False
    if problems and backup:
        restored = _restore(prj, pcb, backup)
    warnings = list(dict.fromkeys(warnings))             # the planner and the check of the saved board can say the same thing: once, order kept
    mech = {p["ref"] for p in holes + keepouts}
    if not problems:                                     # where this placement put each part: what a later Place compares with (hand_moved)
        forget_routed_copper(pcb)                        # the placement removed the routing: nothing is left of what a route drew
        record_placed_poses(pcb, saved, [p["ref"] for p in plan["places"] if p["ref"] not in mech], hand=kept, outline=outline)
    if not problems and not restored:
        _mark_done(backup, pcb)        # a real placement: its backup is the board "Back to the previous placement" brings back
    return {"placed": [p["ref"] for p in plan["places"] if p["ref"] not in mech], "outline": outline, "outline_created": create,
            "warnings": warnings, "warning_items": layout.warning_items(warnings), "backup": backup, "problems": problems, "pads": len(saved.get("pads", [])), "restored": restored,
            "places": plan["places"], "drill_findings": drills, "kept_by_hand": sorted(kept), "keep_said": said, "unchanged": False,
            "moved": dict(res["move"]) if kept else {}, "new": list(res["new"]) if kept else [],
            "mechanical": {"holes": [h["ref"] for h in holes], "keepouts": [k["ref"] for k in keepouts]}}


def _place_file_refusals(project, prj, parts, footprints=True):
    """The refusals of Place that the project's files decide (no Altium command): footprints with converter errors, a draft schematic, parts
    the schematic does not hold yet. Raises BridgeError; reads only. place_pcb and place_check both run it, so the rules live here once.
    footprints=False: the footprint check is left to the run (a library build planned before it makes the footprints anew)."""
    if footprints:
        refuse_footprint_errors(project, {p["ref"] for p in parts}, "place")
    draft = store.draft_parts(project)
    if draft:           # the one place a draft schematic stops work: the redraw that replaces a placeholder gives the part a new schematic id
        refs = [x["ref"] for x in draft]
        raise BridgeError(f"The schematic is still a draft: {_more(refs, 8)} "
                          f"{'is a placeholder' if len(refs) == 1 else 'are placeholders'}, not the library symbol. Build the library and draw the "
                          "schematic again (Schematic page), then place the parts: a part placed now is linked to the placeholder's schematic id, "
                          "the redraw makes a new component with a new id, and Update PCB would then add the part again. Nothing was changed.")
    links = _sch_links(prj)
    undrawn = sorted({p["ref"] for p in parts if p["ref"] not in links})
    if undrawn:                  # parts placed without their schematic link are added a second time by the first Update PCB
        raise BridgeError("The schematic is not drawn in Altium for " + _more(undrawn, 8)
                          + ": draw it first (altium.draw_schematic, with the student's agreement). A part placed without the link to its "
                          "schematic symbol is duplicated by the first Update PCB. Nothing was changed.")


def _place_inputs(pcb, pcblib, parts, layers, library=True):
    """The refusals place_on makes before its first Altium command: no library, no parts, text Altium cannot take, a footprint the library
    lacks, a board file whose layer count the project does not match. Raises; reads only. Returns {footprint name: footprint} of the PcbLib
    ({} with library=False: the library checks are left to the run, which builds a missing library or part first)."""
    from altium import layout
    if library and not pcblib.is_file():
        raise Fixable("prereq.library_not_built", "The project library is not built yet: run library.build first, the footprints are placed from it.")
    if not parts:
        raise Fixable("prereq.no_netlist", "There are no parts in the netlist to place: write the netlist first (netlist.write).")
    bad = layout.text_problems(parts)
    if bad:
        raise BridgeError("; ".join(bad[:6]))
    fps = {}
    if library:
        fps = {f["name"]: f for f in read_pcblib(pcblib)["footprints"]}
        missing = sorted({p["ref"] for p in parts if p.get("footprint") not in fps})
        if missing:
            raise Fixable("prereq.library_not_built", f"No footprint in the project library for {', '.join(missing[:8])}: run library.build first.")
    if pcb is not None and pathlib.Path(pcb).is_file():
        why_stack = stack_mismatch(layers, _stack_count(pcb))
        if why_stack:
            raise BridgeError(why_stack[0].upper() + why_stack[1:] + ". Nothing was changed.")
    return fps


def place_check(project, plan=()):
    """Read-only: raises the refusal Place would give before its first Altium command (BridgeError, the same words), else returns
    {"hand": parts moved by hand (hand_state), "moved_now": those moved since the last placement, "flipped", "missing": netlist parts not on
    the board} (empty lists when the tool has no record of its own placement).
    Writes nothing, sends Altium nothing, takes no lock: the page asks this before its "Place the parts again?" question, so an unrelated
    refusal comes first. The same functions as place_pcb / place_on (_place_file_refusals, _place_inputs, constraints.blocking).
    plan: the preparations the step button runs before Place (serve.step_plan): with "library.build" the library checks are left to the run,
    with "altium.add_pcb" the board file checks. A part missing from the library is never a refusal here: the button builds it first.
    Not checked (they need Altium or happen during the run): a board that is open and unsaved, parts or copper already on the board, the
    outline, room for the parts."""
    plan = set(plan or ())
    prj = _linked(project)
    pcb = None if "altium.add_pcb" in plan else _project_pcb(project)
    parts = _netlist_parts(project)
    building = "library.build" in plan
    _place_file_refusals(project, prj, parts, footprints=not building)
    import constraints
    unbound = constraints.blocking(project)          # reads only (names resolve in memory); place_pcb binds them first, which changes no answer
    if unbound:
        raise BridgeError(unbound)
    import project as projects_mod
    _place_inputs(pcb, library_paths(project)["pcblib"], parts, projects_mod.layers(project), library=False)
    out = {"hand": [], "moved_now": [], "missing": [], "flipped": []}
    if pcb is not None and pathlib.Path(pcb).is_file():      # F5: which parts the student moved by hand, which are not on the board yet
        refs = {p["ref"] for p in parts}
        state = hand_state(pcb, refs)
        if state["doc"] is not None and pathlib.Path(pcb).with_name(PLACED_POSES).is_file():
            on_board = {c.get("ref") for c in state["doc"].get("components", [])}
            out = {"hand": list(state["hand"]), "moved_now": list(state["moved_now"]), "flipped": list(state["flipped"]),
                   "missing": sorted(r for r in refs if r not in on_board)}
    return out


def place_pcb(project, replace=False, keep_hand=True):
    """altium.place_pcb: the netlist's parts on the project's PcbDoc (footprints from the project PcbLib, linked and netted like
    Update PCB does it), board outline from the idea's board size when the PcbDoc has none yet."""
    prj = _linked(project)
    pcb = _project_pcb(project)
    from altium import route_cache
    plan_file = pathlib.Path(store.pdir(project)) / route_cache.NAME
    try:
        kept_plan = plan_file.read_bytes() if plan_file.is_file() else None      # F5: back on disk only if the board is not written
    except OSError:
        kept_plan = None
    route_cache.clear(store.pdir(project))      # a placed board never keeps an old route plan
    lp = library_paths(project)
    parts = _netlist_parts(project)
    _place_file_refusals(project, prj, parts)
    import constraints
    constraints.bind_when_bom_settled(project)
    unbound = constraints.blocking(project)      # a confirmed constraint with no part would be silently dropped by the placer
    if unbound:
        raise BridgeError(unbound)
    fit = board_fit_check(project)                       # the same estimate the BOM approval gave; the figures also go in the refusal
    items = constraints.confirmed(store.load_idea(project))      # the SAVED idea: only what the student confirmed with Save
    import project as projects_mod
    try:
        res = place_on(prj, pcb, lp["pcblib"], parts, size=_board_size(project), clearance_mm=_clearance_mm(project), replace=replace,
                       layers=projects_mod.layers(project), constraint_items=items, refs_lines=constraints.known_refs(project) if items else None,
                       keep_hand=keep_hand,
                       model_said={m.get("footprint") for m in store.library_manifest(project).values()
                                   if isinstance(m, dict) and m.get("model3d") == "unaligned" and m.get("footprint")})
    except BridgeError as exc:
        if kept_plan is not None and BOARD_NOT_EMPTY.search(str(exc)):       # refused because the board is not empty: nothing was written, its route plan still holds
            try:
                plan_file.write_bytes(kept_plan)
            except OSError:
                pass
        raise
    if kept_plan is not None:
        try:
            if res.get("unchanged"):       # F5: a Keep that had nothing to move wrote nothing: the board's route plan still holds
                plan_file.write_bytes(kept_plan)
            else:                          # the plan of the board before goes into its backup: it comes back with that board
                _backup_route_cache(project, res.get("backup"), kept_plan)
        except OSError:
            pass
    if not res["problems"]:
        facts = _record_board_facts(project, pcb, outline=res["outline"])
        res["warnings"] = _unmet_requirements(project, facts) + list(res["warnings"])
    if res.get("mechanical", {}).get("holes") or res.get("mechanical", {}).get("keepouts"):
        res["warnings"] = list(res["warnings"]) + [layout.Warn("holes",
            "Mounting holes / keep-outs (" + ", ".join(res["mechanical"]["holes"] + res["mechanical"]["keepouts"]) + ") are not in the "
            "schematic: Altium's Update PCB will offer to remove them. Do not accept those removals.")]
    if fit and fit["text"]:
        res["warnings"] = [layout.Warn("other", fit["text"], size=fit["suggest"])] + list(res["warnings"])
    bad_layers = board_layers.stored_problem(projects_mod.board(project))
    if bad_layers:                                       # an invalid stored count is built as 2 layers: never silently
        res["warnings"] = [layout.Warn("other", bad_layers)] + list(res["warnings"])
    _log(project, "place-pcb", pcb=str(pcb), parts=len(res["placed"]), outline=res["outline"], replace=bool(replace),
         backup=res["backup"], problems=res["problems"], warnings=res["warnings"])
    res["warnings"] = list(dict.fromkeys(res["warnings"] + layout.tag_warnings("other", [f"drill check: {m}" for m in res["drill_findings"][:6]]
                                         + [f"design vs board: {m}" for m in design_problems(project)[:6]])))
    if not res["problems"] and not res.get("restored"):
        try:        # G11: a practice the placer could not meet is the student's decision: a Findings item (one-click accept), never a block
            import ledger
            ledger.sync_placement(project, res["warnings"])
        except Exception as exc:       # noqa: BLE001 - the warnings stay in the answer
            res["warnings"] = list(res["warnings"]) + [layout.Warn("other", f"the placement warnings could not be written to the findings list ({type(exc).__name__}): they stay in this answer")]
    if res["problems"]:
        err = BridgeError(f"Placed {len(res['placed'])} parts but the saved board does not check out: "
                          + "; ".join(res["problems"][:6]) + (f" (+{len(res['problems']) - 6} more)" if len(res["problems"]) > 6 else "")
                          + (" The board file was put back as it was before (backup kept)." if res["restored"] else " The backup is in " + str(res["backup"]) + ".")
                          + (" Place everything again to place every part anew (the parts you moved too)." if res.get("kept_by_hand") else ""))
        err.full_offer = bool(res.get("kept_by_hand"))       # a Keep refused for a real reason (copper, courtyard, outline) carries the way on
        raise err
    res["warning_items"] = layout.warning_items(res["warnings"])      # the kind of each warning, as it was made (the page groups by it)
    return res


# ---------------------------------------------------------------- Back to the previous placement (F5 B)

BOARD_SIDE = (PLACED_POSES, PLACEMENT_RECORDS, ROUTED_COPPER)      # the files beside the PcbDoc that describe it: they go and come back with it
BACK_MARK = "advisor-board.json"      # in a backup folder: what it holds {kind, pcb, side, route_cache, parts, done, after}


def _sha(path):
    import hashlib
    try:
        return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def board_backup(prj, pcb, kind="place", parts=0):
    """The PcbDoc and its side files (BOARD_SIDE) copied into a new backup folder, with a mark that says what it holds. The mark says done
    only once the write it was made for succeeded (_mark_done). Returns the folder, or "" when there was no board file."""
    pcb = pathlib.Path(pcb)
    side = [pcb.with_name(n) for n in BOARD_SIDE if pcb.with_name(n).is_file()]
    dest = _backup(prj, [pcb] + side)
    if dest and pathlib.Path(dest).is_dir():
        try:
            (pathlib.Path(dest) / BACK_MARK).write_text(json.dumps({"kind": kind, "pcb": pcb.name, "side": [f.name for f in side],
                                                                     "route_cache": False, "parts": int(parts or 0), "done": False, "after": ""}), encoding="utf-8")
        except OSError:
            pass
    return dest


def _mark(backup):
    try:
        m = json.loads((pathlib.Path(backup) / BACK_MARK).read_text(encoding="utf-8"))
        return m if isinstance(m, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def _mark_update(backup, **fields):
    m = _mark(backup) if backup else None
    if m is None:
        return
    try:
        (pathlib.Path(backup) / BACK_MARK).write_text(json.dumps({**m, **fields}), encoding="utf-8")
    except OSError:
        pass


def _mark_done(backup, pcb):
    """The write the backup was made for succeeded: the board as it left it (its sha) is what a later change is measured against."""
    _mark_update(backup, done=True, after=_sha(pcb))


def _backup_route_cache(project, backup, data=None):
    """The route plan kept for the board before a write (`data`: its bytes, else the file now) goes into that board's backup (the plan
    is keyed by the board's bytes)."""
    from altium import route_cache
    src = pathlib.Path(store.pdir(project)) / route_cache.NAME
    if not backup or _mark(backup) is None or (data is None and not src.is_file()):
        return
    try:
        if data is None:
            shutil.copy2(src, pathlib.Path(backup) / route_cache.NAME)
        else:
            (pathlib.Path(backup) / route_cache.NAME).write_bytes(data)
        _mark_update(backup, route_cache=True)
    except OSError:
        pass


def _previous_mark(prj, pcb):
    """(folder, mark) of the newest backup a placement (or a step back) finished with, for this board; (None, None) when there is none."""
    root = pathlib.Path(prj).parent / BACKUP_DIR
    try:
        folders = sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name, reverse=True)
    except OSError:
        return None, None
    for d in folders:
        m = _mark(d)
        if m and m.get("done") and m.get("pcb") == pathlib.Path(pcb).name:
            return d, m
    return None, None


def previous_placement(project, detail=False):
    """Read only: the earlier board "Back to the previous placement" would bring back, or None. Offered only when the newest finished placement
    (or step back) replaced a board that held parts: going back to an empty board is no placement. detail: also whether the board changed
    after that write ("changed") and, if so, what going back removes ("what": plain words)."""
    try:
        prj = _linked(project)
        pcb = _project_pcb(project)
    except Exception:          # noqa: BLE001  no linked project or board: nothing to go back to
        return None
    folder, m = _previous_mark(prj, pcb)
    if folder is None or int(m.get("parts") or 0) <= 0 or not (folder / m["pcb"]).is_file():
        return None
    stamp = folder.name[:15]
    made = f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}" if len(stamp) == 15 else folder.name
    out = {"backup": str(folder), "made": made, "kind": m.get("kind") or "place"}
    if detail:
        changed = bool(m.get("after")) and _sha(pcb) != m["after"]
        out["changed"] = changed
        out["what"] = _changed_words(pcb) if changed else ""
    return out


def _changed_words(pcb):
    """What changed on the board since the tool last wrote it, in plain words: the routing, parts moved by hand, else edits."""
    from altium.pcbdoc import read_pcbdoc
    said = []
    try:
        doc = read_pcbdoc(pathlib.Path(pcb), geometry=True)
        nets = _copper_items(doc)
        if nets:
            said.append(f"the routing of {len(nets)} net{'s' if len(nets) != 1 else ''}")
        moved, flipped = hand_moved(pcb)
        hand = sorted(set(moved) | set(flipped))
        if hand:
            said.append(f"the moves you made by hand ({_more(hand, 8)})")
    except Exception:          # noqa: BLE001  a board that cannot be read: the plain sentence below still holds
        pass
    return " and ".join(said) if said else "edits saved in Altium"


def place_back(project, changed_ok=False):
    """Back to the previous placement: the board of the newest finished placement's backup comes back, with its side files and route plan.
    The board as it is now is backed up first (same kind of backup), so the same button leads forward again. A board that changed after that
    write is put back only with changed_ok (the page's one confirm says what goes). Altium closes the board without saving and the file is
    copied back (_restore, strict); the restored file is checked against the backup."""
    from altium import route_cache
    from altium.pcbdoc import read_pcbdoc
    prj = _linked(project)
    pcb = pathlib.Path(_project_pcb(project))
    prev = previous_placement(project, detail=True)
    if prev is None:
        raise BridgeError("There is no earlier placement to go back to. Nothing was changed.")
    if prev["changed"] and not changed_ok:
        raise BridgeError(f"The board changed after that placement ({prev['what']}); going back removes that. Nothing was changed.")
    folder = pathlib.Path(prev["backup"])
    m = _mark(folder)
    log = run_commands([("PROJECT", str(prj)), ("PCBCHECK", str(pcb), "1")])      # unsaved changes in Altium: the usual refusal, before anything is copied
    info = _pcbcheck_info(log) or {"parts": 0}
    now = board_backup(prj, pcb, kind="back", parts=info["parts"])
    if not now:
        raise BridgeError("The board as it is now could not be copied to the backup, so nothing was changed.")
    _backup_route_cache(project, now)
    try:
        back = _restore(prj, pcb, folder, strict=True)
    except BridgeError as exc:          # the file is the earlier board already; Altium still shows the old document
        raise BridgeError(f"The earlier board file is back on disk, but Altium did not close the open board ({exc}). Close the board in Altium "
                          f"without saving and open it again. The board as it was is in {now}.") from exc
    if not back or _sha(pcb) != _sha(folder / m["pcb"]):
        raise BridgeError(f"The earlier board could not be copied back. The board as it was is in {now}.")
    try:            # the copy keeps the backup's old file time: the board gets the time of now, and is the tool's own write (altium_watch)
        t0 = time.time()
        os.utime(pcb, None)
        import altium_watch
        altium_watch.adopt(project, since=t0)
    except Exception:          # noqa: BLE001  never a reason to stop: the board is back
        pass
    try:
        read_pcbdoc(pcb, geometry=True)
    except Exception as exc:          # noqa: BLE001  the copy is byte for byte the backup; a file that does not read is said, never hidden
        raise BridgeError(f"The earlier board was copied back but cannot be read ({type(exc).__name__}). The board as it was is in {now}.") from exc
    for name in BOARD_SIDE:            # the side files of that board, and none that it did not have
        try:
            if name in (m.get("side") or []):
                shutil.copy2(folder / name, pcb.with_name(name))
            else:
                pcb.with_name(name).unlink(missing_ok=True)
        except OSError:
            pass
    cache = pathlib.Path(store.pdir(project)) / route_cache.NAME
    try:
        if m.get("route_cache") and (folder / route_cache.NAME).is_file():
            shutil.copy2(folder / route_cache.NAME, cache)
        else:
            route_cache.clear(store.pdir(project))
    except OSError:
        route_cache.clear(store.pdir(project))
    _mark_update(now, done=True, after=_sha(pcb))
    _record_board_facts(project, pcb)
    _log(project, "place-back", pcb=str(pcb), restored=str(folder), backup=now)
    return {"ok": True, "restored": str(folder), "backup": now, "made": prev["made"],
            "message": f"The board is back as it was before the placement of {prev['made']}, its routing included. The board as it was "
                       "a moment ago is kept in the backup: the same button brings it back."}


DRC_WATCHED = ("Clearance Constraint", "Short-Circuit", "Un-Routed Net", "Width Constraint", "Hole To Hole", "Minimum Annular Ring")


def _drc_counts(res):
    """{watched rule: count} of a parse_drc result (prefix match: Altium appends the rule values to the name)."""
    out = {}
    for name, n in (res or {}).get("rules", {}).items():
        for w in DRC_WATCHED:
            if name.startswith(w):
                out[w] = out.get(w, 0) + n
    return out


def _partial_ok(problem, failed=()):
    """A problem that a partly routed board (agreed with the student) has by definition: nets left open. With `failed` (the nets
    the router left open, plan["failed"] names or (name, why) pairs) also a problem that follows from one of those nets alone: a pad
    of a failed net the pour does not join (the kiln run: GND failed, "pad J1-1 (GND) is not joined by the pour or a track" restored
    678 tracks), or a ground routed to a pour that is missing when that ground is itself a failed net. A new clearance, short or
    width violation is never one of them."""
    if problem.startswith(("not routed", "too narrow")) or "open nets" in problem or "un-routed connection" in problem:
        return True
    nets = {f[0] if isinstance(f, (list, tuple)) else f for f in failed or ()}
    m = re.match(r"pad \S+ \((.+?)\) is not joined by the pour or a track$", problem)
    if m:
        return m.group(1) in nets
    m = re.match(r"(\S+) was routed to the pour .* the \1 pads are not connected$", problem)
    return bool(m) and m.group(1) in nets


def _short_why(why):
    """A router's reason for one net in a few words: what comes before its details in brackets, at most 90 characters."""
    t = " ".join(str(why).split())
    m = re.match(r"not routed \((.+)\)$", t)
    t = m.group(1) if m else t        # the router's own wrapper "not routed (ran out of time)" says the reason inside the brackets
    t = re.split(r"\s*\(", t, maxsplit=1)[0].strip() or t
    return t if len(t) <= 90 else t[:89].rstrip() + "…"


def route_failure_words(routed, failed, names=None):
    """The first line of a route that drew nothing because nets could not be routed: how many of all, which, why in a few words, and that
    nothing was drawn yet. The nets are named the way the student's netlist names them."""
    names = names or {}
    nets = [names.get(n, n) for n, _ in failed]
    total = len(routed) + len(failed)
    said = ", ".join(nets[:5]) + (f" and {len(nets) - 5} more" if len(nets) > 5 else "")
    why = list(dict.fromkeys(_short_why(w) for _, w in failed))
    reason = why[0] if len(why) == 1 else f"{why[0]} (the others differ: see the details)" if why else "no way found"
    return (f"{len(routed)} of {total} nets routed; {said} could not be routed: {reason}. Nothing was drawn yet.")


def route_failed_for_space(failed):
    """True when some net failed for want of room (the router found no way), not for time or budget: a bigger board can help then."""
    return any(str(w).startswith("no way") or str(w).strip() == "not routed" for _, w in failed)


def route_on(prj, pcb, replace=False, seconds=None, keep_partial=False, pitch=0.1, pour=True, currents=None, estimates=None, copper=None, names=None, stale_library=None,
             keepout_fn=None, layers=2, crystal_refs=None, plane_assign=None, plan_cache=None, rest_nets=None, hand=None):
    """Route the placed PcbDoc with the agent's own router (scripts/altium/route.py; Altium's autorouter cannot be run from a
    script), draw the tracks and vias, save, then check the saved file two ways: our own unrouted() on the read-back file and
    Altium's batch design rule check (no new clearance / short / width / un-routed violations over the check made before routing).
    rest_nets (the open nets of a partly routed board, read from the board's own check): the copper on the board is read as a kept plan
    (route.plan_from_board) and route.plan_rest rips up the nets that wall the open ones in; a plan that closes a net without losing one
    is drawn like a full route (ROUTEBEGIN 1, every track and via, the planes and the pour poured again). A board with copper this tool
    did not draw (hand work) is not redrawn: the open nets are then routed with all existing copper as fixed obstacles (nothing is
    ripped up, nothing is redrawn). A net still closed off is said with its reason.
    hand (nets the student routed or changed by hand, hand_routed): the complete ones keep their copper and are never ripped up or routed again;
    the answer says "kept as you routed them: N nets" (res["kept_by_hand"]).
    A net that cannot be routed is reported with the reason; without keep_partial nothing is drawn then. Any failed check puts the
    backed-up file back. Returns {routed, failed, tracks, vias, problems, restored, backup, drc_before, drc_after, summary, ...}."""
    import tempfile
    from altium import layout, route
    from altium.pcbdoc import read_pcbdoc, poured_copper
    prj, pcb = pathlib.Path(prj), pathlib.Path(pcb)
    log = run_commands([("PROJECT", str(prj)), ("PCBCHECK", str(pcb), "1" if replace or rest_nets else "0", "route")])   # unsaved / existing copper (the rest run adds to it)
    info = _pcbcheck_info(log)
    if info is None:
        raise BridgeError("Altium did not report the state of the board.")
    if info["parts"] == 0:
        raise BridgeError("There are no parts on the board: place the parts first (altium.place_pcb).")
    if not info["rect"] or info["box_mil"] == NEW_BOARD_BOX_MIL:
        raise BridgeError("The board outline is not a rectangle drawn for this board (or is still the placeholder of a new board): "
                          "place the parts first so that it gets its outline.")
    box = [v * MM_PER_MIL for v in info["box_mil"]]
    try:
        board_bytes = pathlib.Path(pcb).read_bytes()
    except OSError:
        board_bytes = None
    # the plan key is made from the bytes read here with the document, not from the file as the checks leave it
    doc = read_pcbdoc(pcb)
    pre_nets = set(_copper_items(doc))        # the nets that have copper before this run
    if replace:      # the copper that is about to be removed is no obstacle: only what belongs to a footprint stays
        doc = dict(doc, tracks=[t for t in doc.get("tracks", []) if t.get("in_component")],
                   arcs=[a for a in doc.get("arcs", []) if a.get("in_component")], vias=[],
                   fills=[f for f in doc.get("fills", []) if f.get("in_component")],
                   regions=[g for g in doc.get("regions", []) if g.get("in_component")])
    if not doc.get("nets"):
        raise BridgeError("The board has no nets: the pads carry none, so there is nothing to route (place the parts again).")
    mismatch = stack_mismatch(layers, _stack_count(pcb))
    if mismatch:
        return {"routed": [], "failed": [], "tracks": 0, "vias": 0, "stats": {}, "rules": {}, "widths": {}, "backup": "",
                "problems": ["not routed, nothing was drawn: " + mismatch], "refusals": [mismatch], "restored": False,
                "drc_before": {}, "drc_after": {}, "drc_line": "unchecked (not run)", "drc_clean": False, "drills": [], "written": False,
                "pour": None, "pour_warning": "", "pour_warnings": [],
                "summary": "not routed, nothing was drawn: " + mismatch}
    rules = route.rules_from_doc(doc)
    rules.update(net_current=currents or {}, net_estimate=estimates or {}, allow_narrow=bool(keep_partial), **(copper or {}))      # widths by current (netcurrent.py)
    rules["crystal_refs"] = list(crystal_refs or ())        # R3 / W31: crystals the BOM names by role (a Y or X ref is found by itself)
    rules["crystal_as_finding"] = True                      # a crystal rule break is drawn and recorded as an open finding, never a reason to draw nothing
    # E2E 20/12: Altium's check rejected a route the router counted as complete, and "Route again" on the board put back made the very
    # same plan. A rejection kept for this board (route_cache.remember_rejected) moves the vias Altium found joined to nothing, and a plan
    # that was rejected already is never drawn again.
    from altium import route_cache
    rejected_before = route_cache.rejected(plan_cache, route_cache.fingerprint(board_bytes)) if plan_cache and board_bytes is not None else None
    if rejected_before and rejected_before.get("avoid_vias"):
        rules["avoid_vias"] = [list(v) for v in rejected_before["avoid_vias"]]
    cap_warn = []
    py_keepouts = []
    if keepout_fn:          # the keep-outs this program holds itself: obstacles of the router and cut-outs of the pour, whatever Altium keeps
        py_keepouts = keepout_fn(box, doc)
        rules["keepout_rects"] = py_keepouts
    npth = npth_keepouts(doc)          # W32(b): 0.2 mm of no copper, pours included, around each unplated hole whatever its footprint draws
    if npth:
        rules["keepout_rects"] = list(rules.get("keepout_rects") or []) + npth
    refused = route.capability_check(doc, rules, box, pitch, warnings=cap_warn, layers=layers)      # what this router cannot do is said before anything is run or drawn
    if refused:
        return {"routed": [], "failed": [], "tracks": 0, "vias": 0, "stats": {}, "rules": {}, "widths": {}, "backup": "",
                "problems": ["not routed, nothing was drawn: " + "; ".join(refused)], "refusals": refused, "restored": False,
                "drc_before": {}, "drc_after": {}, "drc_line": "unchecked (not run)", "drc_clean": False, "drills": [], "written": False,
                "pour": None, "pour_warning": "", "pour_warnings": [],
                "summary": "not routed, nothing was drawn: " + "; ".join(refused)}
    # F-H(b): a width rule that cannot leave a pin is said now, naming the pin, not after minutes of searching. With keep_partial (the
    # student's "route the rest and leave these open") the route goes on and leaves those nets open.
    stuck = route.width_infeasible(doc, box, rules, pitch)
    if stuck and not keep_partial:
        said = "; ".join(f"{n} ({why})" for n, why in stuck[:5]) + (f"; and {len(stuck) - 5} more nets" if len(stuck) > 5 else "")
        return {"routed": [], "failed": stuck, "tracks": 0, "vias": 0, "stats": {}, "rules": {}, "widths": {}, "backup": "",
                "problems": ["not routed, nothing was drawn: " + said], "restored": False, "drc_before": {}, "drc_after": {},
                "drc_line": "unchecked (not run)", "drc_clean": False, "drills": [], "written": False, "pour": None, "pour_warning": "",
                "pour_warnings": [], "summary": route_failure_words([], stuck, names)}
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="advisor-drc-"))
    ph = phases(4)
    ph.go("Checking the board in Altium before routing")
    drc_before_full = run_drc(prj, pcb, tmp / "before.txt")
    drc_before = _drc_counts(drc_before_full)
    plane_ignored = []
    planes = route.plane_nets_for(doc, assign=plane_assign, ignored=plane_ignored) if layers == 4 else {}
    cap_warn.extend(f"plane choice {x} not used" for x in plane_ignored)        # 4 layers: ground and the main supply are planes on the inner layers
    pour_net = route.pour_net_for(doc) if pour and not planes else None      # (the bottom layer then carries signals only)
    if layers == 4 and not planes:
        cap_warn.append("no ground net with 3 pads or more, so the inner layers have no ground plane (Mid-Layer 1 is left empty; Mid-Layer 2 holds only tracks)")
    shape = _shape_differs(pcb, box) if (pour_net or planes) and not rest_nets else None      # a pour is clipped to the board shape Altium holds: set it to the outline below (a rest run: see below)
    # The ground is planned as poured (each pad dropped to the pour by a short stub and a via) only when the pour is certain to be drawn
    # as planned: a board shape that has to be rewritten first could fail, and then the ground would have no copper; that board is
    # planned with the ground routed by tracks (the pour is still drawn on top).
    ph.go(f"Planning the routes. {route.bound_words(seconds or route.SECONDS_MAX, route.WALL_SAFETY if not seconds else 1.0)}", elapsed=0)
    # seconds is one SEGMENT of 120 s; the routing goes on in further segments while nets are still closing, up to route.SECONDS_MAX, and
    # stops sooner only when a whole segment brought nothing (the nets left open then say so). A caller that names `seconds` names the cap.
    only = {n for n in rest_nets if n in doc.get("nets", ())} or None if rest_nets else None
    kept = None
    # an open net that has hand copper: the redraw (ROUTEBEGIN 1) would delete it, so the run is add-only and nothing is ever removed
    open_hand = {n for n in (only or ()) if n in (hand or ()) and n in pre_nets} if rest_nets else set()
    if rest_nets and only:
        kept = None if open_hand else route.plan_from_board(doc, [n for n in rest_nets if n in doc.get("nets", ())], planes, pour_net, hand=hand)[0]      # the board's own copper as a kept plan
        if kept:        # drawn like a full route: everything is removed and drawn again, the planes and the pour poured again
            doc = dict(doc, tracks=[t for t in doc.get("tracks", []) if t.get("in_component")],
                       arcs=[a for a in doc.get("arcs", []) if a.get("in_component")], vias=[],
                       fills=[f for f in doc.get("fills", []) if f.get("in_component")],
                       regions=[g for g in doc.get("regions", []) if g.get("in_component")])
            shape = _shape_differs(pcb, box) if (pour_net or planes) else None
        else:           # hand work stays: no new pour; the pour as it is stays, joins no net, is never deleted, and is no obstacle (route_commands
            pour_net = None     # ends with REPOUR: Altium pours it again around the new tracks with its own clearance; see route.fixed_shapes)
    if rest_nets and not only:
        raise BridgeError("The open nets (" + ", ".join(map(str, rest_nets[:5])) + ") are not nets of the board file: nothing was changed. Check the board again, then route the rest.")
    if stuck and not rest_nets:          # the student agreed to leave nets open: these stay open, they are never drawn narrower than their rule
        held = {n for n, _ in stuck}
        only = {p.get("net") for p in doc.get("pads", []) if p.get("net") and p["net"] not in held}
    elif stuck and only:      # a rest run: exactly the rest nets, minus the stuck ones (nets already connected are not planned or drawn again)
        only = only - {n for n, _ in stuck}
    # O1: a plan that left nets open is kept (route_cache) with a key of everything it was made from. The "Route the rest and leave X open"
    # click asks for that same plan, with the failed nets left open: it takes the kept plan instead of planning for minutes again. Any
    # change of the board file or of the rules is another key.
    kin = dict(replace=bool(replace), layers=layers, pitch=pitch, only=sorted(only) if only else None, planes=planes,
               pour_net=None if shape else pour_net, shaped=bool(shape))
    ckey = route_cache.key(board_bytes, rules, **kin) if plan_cache and not rest_nets else ""      # a rest run plans the open nets only: its plan is not the board's
    bfp = route_cache.fingerprint(board_bytes)
    plan = route_cache.load(plan_cache, ckey) if keep_partial and ckey else None
    if plan is not None:
        report_progress(progress.make("Using the route planned a moment ago: nothing is planned again", phase=2, phases=4, elapsed=0))
        if plan["failed"]:      # the rest run puts its effort on the open nets: rip-up of their neighbours, a bigger budget; a better plan is kept again
            better = route.plan_rest(doc, box, rules, plan, only=only, pitch=pitch, seconds=seconds or route.SEGMENT_S, max_seconds=None if seconds else route.SECONDS_MAX,
                                     progress=progress_fn(), pour_net=None if shape else pour_net, planes=planes, layers=layers)
            if len(better["failed"]) < len(plan["failed"]):
                route_cache.save(plan_cache, ckey, better, bfp) if better["failed"] else route_cache.clear(plan_cache)
            plan = better
    elif kept:      # a rest run on a drawn board: rip-up of the nets that wall the open ones in, the first ring without the planes
        plan = route.plan_rest(doc, box, rules, kept, only=only, pitch=pitch, seconds=seconds or route.SEGMENT_S, max_seconds=None if seconds else route.SECONDS_MAX,
                               progress=progress_fn(), pour_net=None if shape else pour_net, planes=planes, layers=layers)
    else:
        plan = route.plan_routes(doc, box, rules, only=only, pitch=pitch, seconds=seconds or route.SEGMENT_S, max_seconds=None if seconds else route.SECONDS_MAX,
                                 progress=progress_fn(), pour_net=None if shape else pour_net, planes=planes, layers=layers)
        if ckey:        # a plan that left nets open is kept; a new plan with none open removes an older kept one
            if plan["failed"]:
                route_cache.save(plan_cache, ckey, plan, bfp)
            else:
                route_cache.clear(plan_cache)
    moved = []
    if rest_nets and not kept and plan["failed"]:
        # the rest run beside kept copper: an open net whose exit another net's routed copper blocks may take that copper up (the nets
        # nearest the exit first, more in steps) and route those nets again with it. Only the tool's own routing moves, never hand work.
        poured = {g.get("polygon_net") or g.get("net") for g in doc.get("regions", []) if g.get("polygon")}
        hand_now = set(hand or ()) | set(hand_routed(pcb, doc))
        movable = movable_copper(pcb, doc, exclude=hand_now | set(only or ()) | set(planes) | poured)
        if movable:
            plan = route.rest_ripup(doc, box, rules, plan, movable, only=only, pitch=pitch, seconds=seconds or route.SEGMENT_S, planes=planes,
                                    layers=layers, progress=progress_fn())
        moved = list((plan.get("ripped_up") or {}).get("nets") or [])
        if moved:       # the copper taken up is deleted by the write: the checks below see the board as it will be
            gone = {id(o) for o in plan["ripped_up"]["copper"]}
            doc = dict(doc, tracks=[t for t in doc.get("tracks", []) if id(t) not in gone], vias=[v for v in doc.get("vias", []) if id(v) not in gone])
        plan["failed"] = [(n, route.blocker_words(doc, n, why, movable, hand_now)) for n, why in plan["failed"]]
    held_hand = sorted(plan.get("hand") or ()) if kept else sorted(n for n in (hand or ()) if n in pre_nets and n not in (only or ()))
    no_gain = bool(kept) and len(plan["failed"]) >= len(kept["failed"])      # the rest run closed no net: the board is left as it is
    if stuck:
        why_stuck = dict(stuck)
        plan["failed"] = [(n, why_stuck.get(n, w)) for n, w in plan["failed"]] + [f for f in stuck if f[0] not in {n for n, _ in plan["failed"]}]
    pour_dep = bool(plan.get("pour") and plan["pour"].get("mode") == "drops")       # some ground pad is joined by the pour alone
    names = names or {}                  # {drawn name: netlist name}: the PcbDoc carries the drawn names, the student knows the netlist's
    shown = {names.get(n, n): w for n, w in plan["widths"].items()}
    pour_skipped = ""
    res = {"routed": plan["routed"], "failed": plan["failed"], "tracks": plan["stats"]["tracks"], "vias": plan["stats"]["vias"],
           "stats": plan["stats"], "rules": {k: v for k, v in rules.items() if k not in ("net_width", "net_current", "net_estimate")}, "widths": shown, "backup": "", "problems": [],
           "restored": False, "drc_before": drc_before, "drc_after": {}, "drills": [], "written": False, "pour": pour_net, "pour_warning": pour_skipped,
           "pour_warnings": [], "capability_warnings": cap_warn, "drc_line": "unchecked (not run)", "drc_clean": False,
           "keepouts_held": len(py_keepouts), "planes": dict(planes), "layers": layers,
           "pairs": list(plan.get("pairs") or []), "plane_signals": plan.get("plane_signals")}
    if plan.get("plane_signals"):             # R02: said once, with the words route_outcome.attach uses (its duplicate check then matches)
        import route_outcome
        cap_warn.extend(route_outcome.plane_notices(plan))
    if plan["failed"] and (not keep_partial or (rest_nets and (not plan["items"] or no_gain))):      # a rest run that closed nothing draws nothing
        res["summary"] = route_failure_words(plan["routed"], plan["failed"], names)
        res["board_mm"] = [round(box[2] - box[0], 3), round(box[3] - box[1], 3)]
        return res
    if rejected_before and route_cache.plan_hash(plan) in (rejected_before.get("plans") or ()):
        said = ("not routed, nothing was drawn: the router found the same route that Altium's check rejected on this board before"
                + (f" ({rejected_before['said']})" if rejected_before.get("said") else "")
                + ", so drawing it again would fail the same way. Give the router other room: move the parts named there apart, or make "
                "the board larger (Place again after), then route again")
        res["problems"] = [said]
        res["summary"] = said
        res["board_mm"] = [round(box[2] - box[0], 3), round(box[3] - box[1], 3)]
        return res
    from altium import netcurrent as netcurrent_mod
    narrow = netcurrent_mod.width_problems(plan["widths"], names)      # only with keep_partial a net is drawn narrower than its current needs
    bad = route.violations(doc, plan["items"], rules, box)          # our own exact check of what we are about to draw
    from altium import crystal as crystal_mod
    res["crystal_open"] = crystal_mod.violations(doc, plan["items"], rules)      # R3 / W31: said with its numbers, kept open as a finding; the route is still drawn
    if bad:
        res["problems"] = ["the route would break the rules (nothing drawn): " + "; ".join(bad[:5])]
        res["summary"] = res["problems"][0]
        return res
    res["backup"] = _backup(prj, [pcb])
    try:
        # A board that was placed in this same Altium session is still held with the pad nets of the placing script: a pour made on
        # it keeps no clearance from other-net through-hole pads (seen 2026-11-11, T28: the DRC found shorts to J1-1 and J2-1). The
        # board is saved and unchanged here (checked again just now: the first PCBCHECK ran before the DRC and the planning, minutes ago,
        # and REVERT closes without asking), so closing it and drawing on the file's own state is safe.
        state = run_commands([("PROJECT", str(prj)), ("DOCSTATE", str(pcb))])
        if any(l.startswith("docstate open modified=1") for l in state):
            raise unsaved_error("The board is open in Altium with unsaved changes. Nothing was changed.")
        run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])
        if shape:       # the board is closed and saved: set the shape it holds to the outline (backup taken above), then pour as usual
            why = _write_shape(pcb, box)
            if why and planes:      # the planes are the ground and the supply: without them the board is not connected
                raise BridgeError(f"the inner planes cannot be poured: the board shape Altium holds ({', '.join(f'{v:g}' for v in shape)} mm) is "
                                  f"not the board outline ({', '.join(f'{v:g}' for v in box)} mm) and could not be set ({why}). Redefine the "
                                  "board shape in Altium (Design > Board Shape > Redefine Board Shape) and route again")
            if why:
                name, pour_net, res["pour"] = pour_net, None, None
                res["pour_warning"] = (f"no {name} pour: the board shape Altium holds ({', '.join(f'{v:g}' for v in shape)} mm) is not the board "
                                                      f"outline ({', '.join(f'{v:g}' for v in box)} mm) and could not be set ({why}), so a pour would stay empty. Redefine the "
                                                      "board shape in Altium (Design > Board Shape > Redefine Board Shape) and route again if you want a ground plane")
            else:
                res["shape_fixed"] = [round(v, 3) for v in box]
        if layers == 4:
            try:
                if ensure_stack(prj, pcb, 4):
                    res["stack_added"] = True
            except StackNotVerified as exc:      # the route is still drawn; the stack is said to be not JLC's
                res["stack_added"] = exc.added
                cap_warn.append(str(exc))
        n_done, n_all = len(plan["routed"]), len(plan["routed"]) + len(plan["failed"])      # the router's last heartbeat count is stale: this is its result
        ph.end(f"Routing planned: {n_done} of {n_all} nets" + (f"; open: {', '.join(str(f[0]) for f in plan['failed'][:4])}{', ...' if len(plan['failed']) > 4 else ''}" if plan["failed"] else ""),
               ok=not plan["failed"])
        ph.go(f"Drawing {plan['stats']['tracks']} tracks and {plan['stats']['vias']} vias in Altium ({n_done} of {n_all} nets routed)",
              done=n_done, total=n_all, unit="nets", open=n_all - n_done)
        run_commands([("PROJECT", str(prj))] + route.route_commands(pcb, plan["items"], bool(replace or kept), pour_net=pour_net, box=box,
                                                                     edge=rules["edge"], keepouts=_footprint_keepouts(doc) + py_keepouts + npth,
                                                                     planes=None if rest_nets and not kept else planes, add=bool(rest_nets and not kept),
                                                                     remove=(plan.get("ripped_up") or {}).get("copper") or ()), total_timeout=1500)
    except BridgeError as exc:
        if str(exc).startswith("The board is open in Altium with unsaved changes"):      # nothing was drawn: leave the student's edits alone
            raise
        # the board shape and the stack-up are written to the file before the route is drawn: the backup goes back, not just a close
        back = _restore(prj, pcb, res["backup"]) if res.get("backup") else False
        if back:
            raise BridgeError(_then(str(exc), " The board file was put back as it was before (backup kept).")) from exc
        raise _half_changed(exc, prj, pcb, "routed", f" The backup is in {res['backup']}.") from exc
    res["written"] = True
    ph.go("Reading the board back and checking the copper in Altium")
    probs = []
    open_nets = []
    after = {}
    try:        # whatever goes wrong from here on (read back, reload, the check itself) puts the backed-up board back
        saved = read_pcbdoc(pcb, geometry=True)
        open_nets = layout.unrouted(saved)
        if pour_dep:      # unrouted() does not read pours: the ground pads that the pour joins show as open here; the pour is checked below
            open_nets = [(n, t) for n, t in open_nets if n != pour_net]
        if planes:        # likewise the plane nets: their pads are joined by stub, via and the inner pour, checked below (pourcheck, DRC)
            open_nets = [(n, t) for n, t in open_nets if n not in planes]
        if open_nets:
            probs.append("the saved board still has open nets: " + "; ".join(f"{n} ({', '.join(t[:4])})" for n, t in open_nets[:5]))
        try:    # Altium checks connectivity from what it loaded: close the board (saved, nothing lost) so the check reads the file again
            run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])
        except BridgeError as exc:
            probs.append(f"the board could not be reloaded for the design rule check: {exc}")
        drc = run_drc(prj, pcb, tmp / "after.txt")
    except (BridgeError, AltiumReadError, OSError) as exc:
        res["restored"] = _restore(prj, pcb, res["backup"])
        res["problems"] = [f"after drawing, the board could not be read back or checked ({exc})"]
        res["summary"] = _then(res["problems"][0], " The board file was put back as it was before (backup kept)." if res["restored"]
                               else f" The backup is in {res['backup']}.")
        res["written"] = True
        return res
    after = _drc_counts(drc)

    def drc_problems(after, drc):
        out = []
        if after.get("Un-Routed Net", 0) > 0:
            out.append(f"Altium's design rule check reports {after['Un-Routed Net']} un-routed connections")
        for w in vp.REJECTING_RULES:
            if after.get(w, 0) > drc_before.get(w, 0):
                out.append(f"Altium's design rule check reports {after[w] - drc_before.get(w, 0)} new {w} violations "
                           f"({'; '.join(v for v in drc['violations'] if vp.rule_of(v) == vp.rule_of(w))[:300]})")
        return out

    new_probs = drc_problems(after, drc)
    if pour_net and new_probs and not pour_dep:       # the pour may be all that is wrong: take only the polygon off, keep the tracks, and check again
        # (not when the ground was routed to the pour: without the pour its pads are not connected, so the board is put back as it was)
        only_pour = all(after.get(w, 0) - drc_before.get(w, 0) <= sum(1 for v in drc["violations"] if v.startswith(w) and "polygon" in v.lower())
                        for w in vp.REJECTING_RULES) and after.get("Un-Routed Net", 0) == 0
        if only_pour:
            try:
                run_commands([("PROJECT", str(prj)), ("POLYDEL", str(pcb)), ("PCBSAVE", str(pcb))])
                run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])
                drc2 = run_drc(prj, pcb, tmp / "after-nopour.txt")
                saved2 = read_pcbdoc(pcb, geometry=True)       # the numbers below come from the file as it is now, without the polygon
                open2 = layout.unrouted(saved2)
                left = poured_copper(pcb)
            except (BridgeError, AltiumReadError, OSError) as exc:
                res["restored"] = _restore(prj, pcb, res["backup"])
                res["problems"] = [f"the {pour_net} pour broke the rules and taking it off failed ({exc})"]
                res["summary"] = _then(res["problems"][0], " The board file was put back as it was before (backup kept)." if res["restored"]
                                       else f" The backup is in {res['backup']}.")
                return res
            else:
                after2 = _drc_counts(drc2)
                new_probs2 = drc_problems(after2, drc2)
                if not new_probs2 and not left:        # no polygon copper may be left in the file
                    after, drc, new_probs = after2, drc2, []
                    saved, open_nets = saved2, open2
                    if open_nets:
                        probs.append("the saved board still has open nets: " + "; ".join(f"{n} ({', '.join(t[:4])})" for n, t in open_nets[:5]))
                    res["pour"], pour_net = None, None
                    res["pour_warning"] = ("the ground pour was taken off again: Altium's design rule check found it too close to other copper. "
                                           + ("" if pour_dep else "All GND pads are connected by tracks; ")
                                           + "add a pour in Altium (Place > Polygon Pour) if you want a ground plane")
    res["drc_after"] = after
    res.update(drc_rules=dict(drc.get("rules") or {}), drc_total=drc.get("total"), drc_clean=drc_clean(drc), drc_complete=bool(drc.get("complete")), drc_stopped=bool(drc.get("stopped")), drc_line=drc_line(drc),
               drc_violations=list(drc.get("violations") or [])[:3000], drc_violations_before=list(drc_before_full.get("violations") or [])[:3000])
    res.update(_drc_explained(drc_before_full, drc, saved))
    res.update(_open_via_info(saved, res["drc_violations"]))
    if drc.get("stopped"):
        probs.append(f"the board is unchecked (not clean): {DRC_STOPPED}")
    elif not drc.get("complete"):
        probs.append("Altium's design rule check report could not be read in full, so the board is unchecked (not clean): "
                     "run the design rule check in Altium (Tools > Design Rule Check) and look at the list")
    elif not drc_before_full.get("complete") and not drc_before_full.get("stopped"):
        probs.append("the design rule check made before routing could not be read in full, so new violations cannot be told from old ones: unchecked")
    probs += new_probs
    if pour_net:       # Altium can accept the polygon and still leave it empty: look for copper in the saved file
        try:
            filled = poured_copper(pcb)
        except (AltiumReadError, OSError):
            filled = None
        if filled is None:      # not checked is not the same as empty
            res["pour"] = None
            res["pour_warning"] = (f"the {pour_net} pour could not be checked in the saved file: look at the bottom layer in Altium, "
                                   "and repour it with Tools > Polygon Pours > Repour All if it is empty")
        elif not filled:
            res["pour"] = None
            res["pour_warning"] = (f"the {pour_net} pour was drawn but Altium did not fill it (no copper): repour it in Altium with "
                                   "Tools > Polygon Pours > Repour All, or route without it")
    for pn, pl in sorted(planes.items(), key=lambda kv: kv[1]):      # fail closed: a plane net is joined by its inner pour alone
        try:
            filled = poured_copper(pcb, layer=route.PLANE_CODES[pl])
        except (AltiumReadError, OSError):
            filled = None
        if not filled:
            probs.append(f"the {pn} plane on {pl.replace('mid', 'Mid-Layer ')} was drawn but is not in the saved board as copper "
                         f"({'could not be checked' if filled is None else 'Altium did not fill it'}): the {pn} pads are not connected")
        else:
            pc_probs, pc_warns = _pour_findings(saved, pn)
            probs += pc_probs
            res["pour_warnings"] = list(res.get("pour_warnings", [])) + pc_warns
    if pour_dep and not res["pour"]:       # fail closed: the ground was routed to the pour, so without the pour it is not routed at all
        probs.append(f"{pour_net} was routed to the pour on the bottom layer but the pour is not in the saved board (see the pour warning): "
                     f"the {pour_net} pads are not connected")
    if res["pour"]:         # the pour exists in the file: islands (cut-off copper) and pads it does not reach
        pc_probs, res["pour_warnings"] = _pour_findings(saved, pour_net)
        probs += pc_probs
    try:
        from checks import board as board_checks
        res["drills"] = [f["message"] for f in board_checks.check_drills(saved)]
        res["footprint_findings"] = [f["message"] for f in board_checks.check_footprint_rules(saved, stale_library)]
    except Exception:
        pass
    probs += narrow                      # drawn narrow as agreed: the step is not finished
    if plan["failed"]:
        probs.append("not routed: " + "; ".join(f"{n} ({why})" for n, why in plan["failed"]))
    res["problems"] = probs
    # nets still open on the saved board, ours and the ones Altium's check names (the route plan's own "failed" list may name fewer)
    res["saved_open"] = list(dict.fromkeys([n for n, _ in open_nets] + ([n for n, _ in vp.unrouted(drc.get("violations"))] if after.get("Un-Routed Net", 0) else [])))
    if probs and not (keep_partial and all(_partial_ok(p, plan["failed"]) for p in probs)):
        res["restored"] = _restore(prj, pcb, res["backup"])
    if res["restored"] and new_probs and plan_cache and bfp:      # put back for what Altium's check found (not for a check that could not be read): never drawn again on this board
        opened = vp.unrouted(drc.get("violations")) if after.get("Un-Routed Net", 0) else []
        route_cache.remember_rejected(plan_cache, bfp, plan, drc.get("violations") or (),
                                      "; ".join(f"{n}: {t}" if t else n for n, t in opened[:3]) or "; ".join(probs[:2])[:300])
    elif res["written"] and not res["restored"] and plan_cache:
        route_cache.forget_rejected(plan_cache)
    if ckey and plan["failed"]:     # the board now has other bytes than the plan was made from: keep the plan under the key of the board as it stands, so the rest click finds it
        route_cache.keep_after_draw(plan_cache, pcb, rules, plan, **kin)
    # copper this run did not draw stays as the record had it; a net the tool itself routed now gets a fresh record; an open net that
    # had hand copper keeps the old one (its hand copper is still the student's)
    keep_rec = set(held_hand) if kept else (set(pre_nets) - set(only or ()) - set(moved) | open_hand) if rest_nets else set()
    if res["written"] and not res["restored"]:
        record_routed_copper(pcb, saved, keep=keep_rec)
    res["kept_by_hand"] = [names.get(n, n) for n in held_hand]
    res["moved_nets"] = [names.get(n, n) for n in moved]
    res["summary"] = (f"{len(plan['routed'])} nets routed with {res['tracks']} tracks and {res['vias']} vias"
                      + (f", {pour_net} poured on the bottom layer" if res["pour"] else "")
                      + (", planes: " + ", ".join(f"{n} on {pl}" for n, pl in sorted(planes.items(), key=lambda kv: kv[1])) if planes else "") + f", saved; own check: "
                      f"{'no open nets' if not open_nets else str(len(open_nets)) + ' open nets'}; Altium DRC: "
                      f"{res['drc_line']} ({drc_before.get('Clearance Constraint', 0)} clearance before routing)"
                      + ("; " + wl if (wl := _width_line(shown)) else "")
                      + (f"; kept as you routed them: {len(held_hand)} net{'s' if len(held_hand) != 1 else ''}" if held_hand else "")
                      + (f"; to make room, this program took up its own earlier routing of {', '.join(res['moved_nets'])} and routed "
                         f"{'it' if len(moved) == 1 else 'them'} again (your hand routing was not moved)" if moved and not res["restored"] else ""))
    return res


def _record_board_facts(project, pcb, drc_total=None, outline=None, doc=None):
    """Measure the saved board against the confirmed constraints and keep it (constraints.record_facts): what the agent may state
    about the board comes from this and from nothing else. Never raises; returns the facts or None."""
    try:
        import constraints
        from altium import pcbdoc
        doc = doc or pcbdoc.read_pcbdoc(pcb, geometry=True)
        outline = outline or pcbdoc.board_shape_box(pcb) or (constraints.load_facts(project) or {}).get("outline")
        return constraints.record_facts(project, doc, outline, pcb=pcb, drc_total=drc_total, size=_board_size(project))
    except Exception:                       # noqa: BLE001
        return None


UNMET = "requirement not met: "
UNCHECKED = "requirement not checked: "
CHANCE = "requirement met by chance: "


def _edge_note(f, facts):
    """One sentence for a requirement that puts a part at an edge while no constraint holds it, said only as far as the measurement
    goes: not met (a measured part on another side or at no edge), met by chance (every part is on the side but nothing keeps it
    there) or not checked (no measurement, or a name that is no part of the BOM)."""
    who, side, refs = ", ".join(f.get("refs") or []) or f.get("subject", ""), f["side"], f.get("refs") or []
    base = f"{who} on the {side} edge, no constraint holds it"
    if not refs:
        return layout.Warn("unchecked", UNCHECKED + f"{base} - \"{who}\" is not a part of the BOM, so where it is is not known: pick its part on the Layout page")
    if not facts or "on_board" not in facts:
        return layout.Warn("unchecked", UNCHECKED + f"{base} - the board could not be measured")
    where = {p["ref"]: p["side"] for p in facts.get("edge_parts") or []}
    near = {p["ref"]: p.get("sides") or [p["side"]] for p in facts.get("edge_parts") or []}     # every side within the edge gap, as the constraint check judges
    on_board = set(facts.get("on_board") or [])
    missing = [r for r in refs if r not in on_board]
    if missing:
        return layout.Warn("unchecked", UNCHECKED + f"{base} - {', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not on the board")
    wrong = [r for r in refs if side not in near.get(r, [])]
    if wrong:
        return layout.Warn("requirement", UNMET + base + " - " + ", ".join(f"{r} is " + (f"on the {where[r]} edge" if r in where else "not at an edge") for r in wrong) + " - add the edge constraint on the Layout page and place again")
    return layout.Warn("chance", CHANCE + f"{who} {'is' if len(refs) == 1 else 'are'} on the {side} edge, but no constraint holds {'it' if len(refs) == 1 else 'them'}, so a new placement may move {'it' if len(refs) == 1 else 'them'}")


def _unmet_requirements(project, facts):
    """What the placed board does not meet, in words, for the result of a placement: a confirmed constraint the measurement found violated,
    and a requirement that puts a part at an edge while no constraint holds it (the placer reads constraints only), said as _edge_note
    does. Never raises; [] when there is nothing to say."""
    out = []
    try:
        for r in (facts or {}).get("requirements") or []:
            if r.get("status") == "violated":
                out.append(layout.Warn("requirement", f"{UNMET}{r.get('need')} ({r.get('measured')})"))
        from checks import coverage
        for f in coverage.all_findings(project):
            if f["id"] == "edge_uncovered" and not f.get("intended"):
                out.append(_edge_note(f, facts))
    except Exception:                       # noqa: BLE001 - a note about the board never fails a placement
        pass
    return out


def _footprint_keepouts(doc):
    """[[x0, y0, x1, y1]] mm keep-out areas that footprints carry (an antenna area, a keep-out of a constraint): the ground pour is
    drawn around them. [] when the board has none or they cannot be read."""
    try:
        from checks import requirements
        return requirements.component_keepouts(doc)
    except Exception:                       # noqa: BLE001 - a pour without the cut-out is the old behaviour, never a failed route
        return []


def _drc_explained(before, after, doc=None):
    """{"drc_origin": table, "new_unwatched": [...]} of the route's design rule check: each rule's violations by origin (footprint,
    router, placement) with the JLC item it maps to, and the rules the pass criteria (DRC_WATCHED) do not watch that got worse
    by the route. Never raises: this only explains, it does not decide."""
    try:
        from checks import drc_origin
        return {"drc_origin": drc_origin.table(after, doc),
                "new_unwatched": drc_origin.new_unwatched((before or {}).get("rules"), (after or {}).get("rules"), DRC_WATCHED,
                                                         (before or {}).get("violations"), (after or {}).get("violations"))}
    except Exception:                       # noqa: BLE001
        return {"drc_origin": [], "new_unwatched": []}


def _open_via_info(saved, violations):
    """{"open_vias", "vias_total", "via_note"} of the saved board read back after the route: a via is open on a side when its tent bit
    is clear and the SolderMaskExpansion rule does not tent that side. via_note is "" when none is open. Never raises."""
    try:
        from checks import drc_origin
        n_open, total = drc_origin.open_via_count(saved)
        return {"open_vias": n_open or 0, "vias_total": total, "via_note": drc_origin.open_via_note(violations, n_open, total) if n_open else ""}
    except Exception:                       # noqa: BLE001 - this only explains
        return {"open_vias": 0, "vias_total": 0, "via_note": ""}


def _pour_findings(saved, net):
    """(problems, warnings) of pourcheck.check on the board read back after the pour was drawn. A pad the pour and the tracks do not
    join is a problem; a cut-off piece of copper is a warning (with the Remove Dead Copper note when that is off); a check that did not
    run, or raised, is the warning "pour not checked": never ok."""
    from altium import pourcheck
    try:
        pc = pourcheck.check(saved, net=net)
    except Exception as exc:        # noqa: BLE001 - whatever goes wrong, the pour is not known to be fine
        return [], [f"{net} pour not checked ({type(exc).__name__}: {exc}): look at the pour in Altium for cut-off copper and unconnected pads"]
    if not isinstance(pc, dict) or pc.get("checked") is not True:
        why = (pc.get("note") if isinstance(pc, dict) else "") or "no answer"
        return [], [f"{net} pour not checked: {why} Look at the pour in Altium for cut-off copper and unconnected pads"]
    probs = [f"pad {u.get('ref')}-{u.get('name')} ({net}) is not joined by the pour or a track" for u in pc.get("unjoined_pads", [])]
    warns = []
    if pc.get("islands"):
        warns.append(f"{len(pc['islands'])} cut-off piece(s) of {net} copper in the pour (" + ", ".join(
            f"{i.get('area_mm2')} mm2 at {i.get('bbox_mm')}" for i in pc["islands"][:4]) + "); " + (pc.get("note") or ""))
    return probs, warns


def _width_line(widths):
    from altium import netcurrent
    return netcurrent.width_line(widths)


def net_current_inputs(project, strict=True):
    """What route_on sizes the tracks by: {currents (set by the student, approved), estimates (a regulator's rated output current from
    the BOM), copper {copper_oz, temp_rise_c} from project.json board.* if present, names {drawn name: netlist name}}. The nets are
    keyed by the name the PcbDoc carries (draw.alias_map: a Hebrew net is drawn under an ASCII alias). strict=False (the Rules tab)
    keeps the netlist names when the aliases clash instead of raising."""
    from altium import netcurrent
    import project as projects
    board = projects.load_meta(project).get("board") or {}
    copper = {k: float(board[k]) for k in ("copper_oz", "temp_rise_c") if isinstance(board.get(k), (int, float)) and board[k] > 0}
    cur = store.net_currents(project)
    est = netcurrent.regulator_currents(store.bom_lines(project), [sh for _, _, sh in _sheets(project)])
    try:
        al = drawn_names(project, list(cur) + list(est))
    except AliasError:
        if strict:
            raise
        al = {}
    names = {a: n for n, a in al.items() if a != n}
    return {"currents": {al.get(n, n): v for n, v in cur.items()}, "copper": copper,
            "estimates": {al.get(n, n): v for n, v in est.items()}, "names": names}


def _last_drawn_widths(project):
    """{netlist net: width drawn} of the last route that was saved without problems (altium-log.jsonl), else {}."""
    for e in reversed(store.read_jsonl(store.pdir(project) / "altium-log.jsonl")):
        if e.get("op") == "route-pcb":
            return {} if e.get("problems") or e.get("restored") or e.get("failed") else (e.get("drawn_widths") or {})
    return {}


def plane_choices(project):
    """What the Layout page's plane control shows (R06): {layers, assigned: {mid1, mid2}, nets: supply/ground first, then the rest,
    warnings: "plane choice ... not used: reason" lines from the last route, only while the assignment is the one that route ran with}."""
    from altium import route
    listed = {(p.get("net") or "").strip() for _, _, sh in _sheets(project) for part in sh.get("parts", []) for p in part.get("pins", [])}
    listed.discard("")
    nets = sorted(listed, key=lambda n: (0 if (route._is_gnd(n) or route._RAIL.match(n)) else 1, n.lower()))
    assigned = project_mod.plane_nets(project)
    warnings = []
    for e in reversed(store.read_jsonl(store.pdir(project) / "altium-log.jsonl")):
        if e.get("op") == "route-pcb":
            if (e.get("plane_assign") or {}) == assigned:
                warnings = [str(w) for w in e.get("plane_warnings") or []]
            break
    return {"layers": project_mod.layers(project), "assigned": assigned, "nets": nets, "warnings": warnings}


def net_current_rows(project):
    """What the Rules tab shows: {nets: [{net, current_a, source, width_mm, note, drawn_mm}], copper_oz, temp_rise_c}. Rows are the
    supply (rail) nets of the netlist, every net with a current and every regulator output. Widths come from the same rules the router
    uses (the linked PcbDoc's width rules, InNet rules included, when there is one; else the JLC defaults); drawn_mm is the width of
    the last saved route."""
    from altium import netcurrent, route
    inp = net_current_inputs(project, strict=False)
    al = {n: a for a, n in inp["names"].items()}                     # netlist name -> drawn name
    listed = {(p.get("net") or "").strip() for _, _, sh in _sheets(project) for part in sh.get("parts", []) for p in part.get("pins", [])}
    listed.discard("")
    drawn = {n: al.get(n, n) for n in listed}
    nets = sorted(n for n in listed if route._RAIL.match(drawn[n]) or drawn[n] in inp["currents"] or drawn[n] in inp["estimates"])
    rules = None
    try:
        from altium import pcbdoc
        rules = route.rules_from_doc(pcbdoc.read_pcbdoc(_project_pcb(project)))
    except (BridgeError, AltiumReadError, OSError):
        pass
    rules = rules or route.rules_from_doc({})
    oz, rise = inp["copper"].get("copper_oz", 1.0), inp["copper"].get("temp_rise_c", 10.0)
    w = netcurrent.net_widths([drawn[n] for n in nets], rules, inp["currents"], inp["estimates"], oz, rise,
                              is_rail=lambda n: bool(route._RAIL.match(n)))
    last = _last_drawn_widths(project)
    from altium import pair as _pair
    back = {drawn[n]: n for n in listed}
    pairs = []
    # net names only: the router gets its pads from the PcbDoc, where a pad "name" is the pad number, so a pair known only by a pin name is not coupled
    for p_net, n_net, _kind in _pair.find_pairs(sorted(drawn.values())):
        pw, gap = _pair._widths(rules, p_net, n_net)
        pairs.append({"p": back.get(p_net, p_net), "n": back.get(n_net, n_net), "width_mm": round(pw, 3), "gap_mm": round(gap, 3)})
    return {"nets": [{"net": n, **w[drawn[n]], "drawn_mm": last.get(n)} for n in nets], "copper_oz": oz, "temp_rise_c": rise,
            "all_nets": sorted(listed), "pairs": pairs}


def _size_offer(project, res):
    """[w, h] of the recommended board size (layout.recommend_size, the one rule) for a route that found no room, or None when the board is
    already as big as the rule asks. Never raises."""
    from altium import layout
    try:
        fit = board_fit_check(project)
        size = tuple(res.get("board_mm") or ()) or (fit or {}).get("size")
        rec = layout.recommend_size(fit["area"], size) if fit and size else None
        return list(rec) if rec else None
    except Exception:           # noqa: BLE001 - an offer is a convenience
        return None


def _hand_copper_nets(pcb):
    """hand_routed nets that still have copper on the saved board: a net the student deleted has nothing to keep and is routed as any open net."""
    from altium.pcbdoc import read_pcbdoc
    hand = hand_routed(pcb)
    if not hand:
        return []
    try:
        have = set(_copper_items(read_pcbdoc(pathlib.Path(pcb), geometry=True)))
    except Exception:      # noqa: BLE001
        return []
    return [n for n in hand if n in have]


def _open_nets_on_board(pcb, layers, plane_assign):
    """[nets] that tracks and vias do not join on the saved board; the plane nets and the pour net are joined by their pour and not listed."""
    from altium import layout, route
    from altium.pcbdoc import read_pcbdoc
    doc = read_pcbdoc(pathlib.Path(pcb), geometry=True)
    planes = route.plane_nets_for(doc, assign=plane_assign) if layers == 4 else {}
    pour = route.pour_net_for(doc) if not planes else None
    return [n for n, _ in layout.unrouted(doc) if n not in planes and n != pour]


def _route_refusals(project):
    """What stops any routing of this board, before anything is touched: parts off the outline, JLC rules not imported. Raises Refusal / Fixable
    with the router's own message (route_pcb and the Situs fallback both ask it first)."""
    off = off_board_line(parts_off_board(project))      # no Altium run is spent on a board whose parts lie off the outline
    if off:
        raise Refusal(off + ". Nothing was changed.")
    missing = rules_missing(project)      # widths, clearances and vias come from the board rules: Altium's defaults are not JLC's
    if missing:
        raise Fixable("prereq.rules_not_imported", "Import the JLC rules first (altium.import_rules), then route: the board does not have "
                      + _more(missing, 6) + ". Nothing was changed.")


def _no_rest_refusal(project):
    """Raises Refusal when the rest run is refused for this board (copper on inner layers it cannot read): the same sentence as route_pcb's."""
    import board_results
    got = board_results._route_rest(project, {}).get("route_rest") or {}
    if got.get("no_rest"):
        raise Refusal(got["no_rest"] + " Nothing was changed.")
    return got


def route_pcb(project, replace=False, keep_partial=False, keep_hand=True):
    """altium.route_pcb: the placed board routed by the agent's router (see route_on). Raises BridgeError with the reason when it did
    not end up with a fully routed, rule-clean board; the file is then as it was (backup kept).
    keep_hand (default): the nets the student routed or changed by hand in Altium and saved (hand_routed) keep their copper. A full route
    (replace) then becomes a rest run: only the nets still open are routed, the hand-routed ones are fixed and never ripped up. keep_hand=False
    ("Route again, ignoring my hand routing") routes everything anew."""
    prj = _linked(project)
    pcb = _project_pcb(project)
    _route_refusals(project)
    try:
        stale = partlib.converter_stale(project)        # tells the silk-to-mask finding whether "rebuild the library" is true
    except Exception:
        stale = None
    caps = capabilities_cached()
    import project as projects_mod
    from altium import crystal as crystal_mod
    rest = None
    if keep_partial and not replace:       # a partly routed board: the open nets come from the board's own check (or its kept plan), no file of the last run is needed
        got = _no_rest_refusal(project)       # decided from the same layer facts the rest run checks: refused now, not after a minute of work
        rest = got.get("open") or None
    hand = _hand_copper_nets(pcb) if keep_hand else []
    if hand and replace and not rest and _inner_copper_refused(project):      # the rest run refuses this board: the normal full route, hand copper is removed (the page's gate and buttons say so: S.route_keeps_hand false)
        hand = []
    if hand and replace and not rest:      # a full route would delete the student's copper (ROUTEBEGIN 1 removes every track): only the open nets are routed
        rest = _open_nets_on_board(pcb, projects_mod.layers(project), projects_mod.plane_nets(project)) or None
        if rest:
            replace = False
        else:
            return _nothing_to_route(hand, project, prj, pcb)
    res = route_on(prj, pcb, replace=replace, keep_partial=keep_partial, rest_nets=rest, hand=hand, stale_library=stale, layers=projects_mod.layers(project), plane_assign=projects_mod.plane_nets(project),
                   plan_cache=store.pdir(project), **net_current_inputs(project),
                   keepout_fn=lambda box, doc: python_keepouts(project, doc, box), crystal_refs=crystal_mod.refs_from_bom(store.bom_lines(project)))
    if caps is not None and not caps.get("keepout_layer", True) and res.get("keepouts_held"):
        res.setdefault("capability_warnings", []).append(keepout_notice(caps))
    from altium import netcurrent
    open_nets = list(dict.fromkeys([n for n, _ in res["failed"]] + list(res.get("saved_open") or []) + [n for n, _ in vp.unrouted(res.get("drc_violations"))]))     # every open net, not only the ones the plan failed on
    _log(project, "route-pcb", pcb=str(pcb), routed=res["routed"], failed=[n for n, _ in res["failed"]], tracks=res["tracks"],
         vias=res["vias"], replace=bool(replace), keep_partial=bool(keep_partial), backup=res["backup"], problems=res["problems"],
         restored=res["restored"], rest=bool(rest), open_nets=open_nets, drc_before=res["drc_before"], drc_after=res["drc_after"],
         drawn_widths={n: w["width_mm"] for n, w in res["widths"].items() if w["width_mm"] is not None},
         plane_assign=project_mod.plane_nets(project),
         plane_warnings=[w for w in res.get("capability_warnings", []) if str(w).startswith("plane choice")])
    why = dict(res["failed"])
    partial_kept = bool(keep_partial and open_nets and res["written"] and not res["restored"] and res["problems"]
                        and all(_partial_ok(p) for p in res["problems"]))        # the student asked for it: tracks stay, the answer names the open nets
    if not partial_kept and (res["problems"] or res["failed"] or not res["written"]):
        err = BridgeError(res["summary"] if not res["written"] else
                          sentence("The route does not check out: " + "; ".join(res["problems"][:5]))
                          + f" Altium DRC, every rule: {res.get('drc_line') or 'unchecked'}."
                          + (" The board file was put back as it was before (backup kept)." if res["restored"]
                             else f" Tracks stay on the board (partial, as agreed); backup in {res['backup']}." if keep_partial
                             else f" Backup in {res['backup']}."))
        if res["restored"]:
            err.route_result = res          # the step's whole answer rides on the error: the server says what was rejected and what was restored (U4)
        if res["failed"] and not res["written"] and (not keep_partial or rest):
            if not keep_partial:
                err.open_nets = open_nets          # the page offers "route the rest and leave these open": the student's click is the consent
            err.failed_why = {n: _short_why(w) for n, w in res["failed"]}      # the reason of each net, for the details
            offer = _size_offer(project, res) if route_failed_for_space(res["failed"]) else None
            if offer:
                err.size_offer = offer          # no room: the page also offers the recommended board size (the existing resize button)
        elif open_nets and res["restored"] and not keep_partial and res["problems"] and all(_partial_ok(p, res["failed"]) for p in res["problems"]):
            err.open_nets = open_nets     # only open connections were wrong: the page offers a new route that keeps its tracks (this one was put back)
        raise err
    res["warnings"] = ([res["pour_warning"]] if res.get("pour_warning") and not res["restored"] else []) + res.get("pour_warnings", []) + res.get("capability_warnings", []) + [f"drill check: {m}" for m in res["drills"][:6]] + [f"footprint: {m}" for m in res.get("footprint_findings", [])[:6]] + [f"design vs board: {m}" for m in design_problems(project)[:6]]
    bad_layers = board_layers.stored_problem(projects_mod.board(project))
    if bad_layers:
        res["warnings"] = [bad_layers] + list(res["warnings"])
    res["warnings"] += [f"track width: {m}" for m in netcurrent.width_warnings(res["widths"])]
    if res["written"] and not res["restored"]:
        from checks import edge
        res["warnings"] += edge.findings(pcb)
        res["warning_fix"] = edge.fixes(pcb)          # warning text -> library footprints to fix: the popup offers the agent
    res["warnings"] += [f"not in the route's pass criteria, got worse: {m}" for m in res.get("new_unwatched", [])]
    if res.get("via_note") and res["written"] and not res["restored"]:
        res["warnings"].append(res["via_note"])
    _record_board_facts(project, pcb, drc_total=res.get("drc_total"))
    import readiness
    res["usual_board"] = readiness.usual_board(project)
    if res.get("crystal_open") and res["written"] and not res["restored"]:
        _crystal_findings(project, res)
    if partial_kept:
        res["open_nets"] = open_nets
        if route_failed_for_space(res["failed"]) or any("board bigger" in str(w) for _, w in res["failed"]):
            offer = _size_offer(project, res)
            if offer:
                res["size_offer"] = offer          # the next step "a bigger board" as the size button of the answer
        res["summary"] += "; PARTIAL ROUTE, left open: " + ", ".join(f"{n} ({why[n]})" if n in why else n for n in open_nets)
        res["warnings"] = [f"open nets, not routed: {', '.join(open_nets)}"] + [f"route check: {m}" for m in res["problems"] if not m.startswith("not routed")] + res["warnings"]
    return res


def _situs_busy(exc):
    """Altium's own "not answering" / "did not start the script" errors: nothing was sent, so waiting and sending again is safe."""
    text = str(exc)
    return isinstance(exc, BridgeError) and (text.startswith((BUSY, NOT_STARTED, BLOCKED, SIGN_IN_OPEN)) or "window open that blocks it" in text)


def _rest_tried(project, open_now):
    """True when our router's own REST run (route_pcb on the open nets, with their rip-up; the log says `rest`, and not `restored`) was the last
    to touch the board and left these nets open (`open_nets`): Altium's autorouter is the step after it, never before."""
    try:
        alog = store.read_jsonl(store.pdir(project) / "altium-log.jsonl")
    except Exception:       # noqa: BLE001 - no log: our router has not been seen to run
        return False
    last = next((e for e in reversed(alog) if e.get("op") in ("route-pcb", "route-situs")), None)
    if not last or last.get("op") != "route-pcb":
        return False
    if not last.get("rest") or last.get("restored"):       # a full route (even a failed one that was put back) has not tried the rip-up of the rest path
        return False
    left = set(last.get("open_nets") or last.get("failed") or [])
    return bool(left) and set(open_now) <= left


def route_situs(project):
    """altium.route_pcb with situs=true: Altium's own autorouter (Situs) on the nets our router and its rip-up left open, as a fallback and
    never the first pass (altium/situs.py has the order and the gate). Raises BridgeError with a plain message when the board is not taken
    (our own result is then back as it was); returns a route-shaped result when it is: 0 open nets, 0 shorts, 0 clearance errors, 0 dead
    stubs, planes whole. res["engines"] says which engine routed which nets."""
    from altium import route, situs
    from altium.pcbdoc import poured_copper, read_pcbdoc
    import readiness
    prj, pcb = _linked(project), _project_pcb(project)
    layers, plane_assign = project_mod.layers(project), project_mod.plane_nets(project)
    if not readiness.board_has_copper(project):
        raise BridgeError("Altium's autorouter is only offered after our router has run and left nets open: route the board first. Nothing was changed.")
    _route_refusals(project)          # our router's own refusals (parts off the board, JLC rules not imported, inner copper): shown as they are, Situs never runs after them
    open_now = _open_nets_on_board(pcb, layers, plane_assign)
    if not open_now:
        raise BridgeError("No net is open on the board, so there is nothing for Altium's autorouter to do. Nothing was changed.")
    _no_rest_refusal(project)
    if not _rest_tried(project, open_now):          # the order is our router, its rip-up, then Altium's: the rip-up runs here when it has not run on these nets
        report_progress(progress.make("Our router tries the open nets first, with rip-up of their neighbours", phase=1, phases=5))
        try:
            ours = route_pcb(project, keep_partial=True)
        except (Refusal, Fixable):
            raise          # our router refused the board: its message, and Situs never runs on it
        except BridgeError as exc:
            report_progress(progress.event(f"Our router's rip-up could not close them: {str(exc)[:140]}", False))
        else:
            open_now = _open_nets_on_board(pcb, layers, plane_assign)
            if not open_now:
                return ours
    hand = _hand_copper_nets(pcb)            # the student's own copper, as it is before Situs: our router keeps it
    doc0 = read_pcbdoc(pcb, geometry=True)
    planes = route.plane_nets_for(doc0, assign=plane_assign) if layers == 4 else {}
    pour_net = route.pour_net_for(doc0) if not planes else None
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="advisor-situs-"))
    fn = progress_fn()

    def report(info):
        try:
            if fn:
                fn(info)
        except progress.Cancelled:
            raise
        except Exception:       # noqa: BLE001 - showing progress never stops the work
            pass

    kept_drc = {}

    def checked(name):
        run_commands([("PROJECT", str(prj)), ("REVERT", str(pcb))])          # Altium checks what it loaded: read the file again
        res = run_drc(prj, pcb, tmp / name)
        if res.get("stopped") or not res.get("complete"):
            raise BridgeError("Altium's design rule check could not be read in full")
        kept_drc["res"] = res
        return res

    def drc_counts():
        return _drc_counts(checked("situs-final.txt"))

    lock_all = {n for n in _copper_items(doc0) if n not in open_now}

    def bad_nets(doc):         # nets of the shorts and clearance errors the check names, taken up like open nets (the locked ones never)
        return situs.violation_nets(checked("situs-mid.txt").get("violations"), doc, skip=lock_all)

    def plane_problems(doc):
        out = []
        for net, layer in sorted(planes.items(), key=lambda kv: kv[1]):
            try:
                filled = poured_copper(pcb, layer=route.PLANE_CODES[layer])
            except (AltiumReadError, OSError):
                filled = None
            out += [f"the {net} plane on {layer.replace('mid', 'Mid-Layer ')} is not poured"] if not filled else _pour_findings(doc, net)[0]
        if pour_net:
            try:
                filled = poured_copper(pcb)
            except (AltiumReadError, OSError):
                filled = None
            out += [f"the {pour_net} pour is empty"] if not filled else _pour_findings(doc, pour_net)[0]
        return out

    def not_open(doc):
        return [n for n, _ in layout.unrouted(doc) if n not in planes and n != pour_net]

    from altium import crystal as crystal_mod
    env = situs.Env(
        run=run_commands, report=report, backup=lambda: _backup(prj, [pcb]), restore=lambda b: _restore(prj, pcb, b, strict=True),
        read=lambda: read_pcbdoc(pcb, geometry=True), drawn_nets=lambda doc: sorted(_copper_items(doc)), open_nets=not_open,
        lock_nets=lambda doc, open_: [n for n in _copper_items(doc) if n not in open_], drc=drc_counts, bad_nets=bad_nets, plane_problems=plane_problems,
        rest=lambda nets: route_on(prj, pcb, keep_partial=True, rest_nets=nets, hand=hand, layers=layers, plane_assign=plane_assign, plan_cache=store.pdir(project),
                                   **net_current_inputs(project), keepout_fn=lambda box, doc: python_keepouts(project, doc, box),
                                   crystal_refs=crystal_mod.refs_from_bom(store.bom_lines(project))),
        pids=lambda: set(_x2_pids() or ()), busy=_situs_busy, win=situs.Win(), pour_nets=set(planes) | ({pour_net} if pour_net else set()),
        off_layers=["mid1", "mid2"] if layers == 4 else [])
    res = situs.run(env, prj, pcb, open_now)
    _log(project, "route-situs", pcb=str(pcb), status=res["status"], engines=res.get("engines"), reasons=res.get("reasons"), restored=res.get("restored"),
         backup=res.get("backup"), open_before=open_now)
    if res["status"] != "accepted":
        err = BridgeError(res["summary"])
        err.situs_result = res
        raise err
    saved = read_pcbdoc(pcb, geometry=True)
    record_routed_copper(pcb, saved, keep=set(hand))          # Altium's copper is now the tool's own record: a later route does not read it as the student's hand work
    try:
        from altium import route_cache
        route_cache.clear(store.pdir(project))      # the kept plan belongs to the board before Altium's autorouter
    except Exception:       # noqa: BLE001 - a stale plan is refused by its key anyway
        pass
    _record_board_facts(project, pcb)
    drc = kept_drc.get("res") or {}
    engines = res["engines"]
    every = sorted({n for ns in engines.values() for n in ns})
    return {"routed": every, "failed": [], "tracks": len(_tracks_of(saved)), "vias": sum(1 for v in saved.get("vias", []) if not v.get("in_component")), "stats": {},
            "rules": {}, "widths": {}, "backup": res["backup"], "problems": [], "restored": False, "drc_before": {}, "drc_after": _drc_counts(drc), "drc_line": drc_line(drc),
            "drc_rules": dict(drc.get("rules") or {}), "drc_total": drc.get("total"), "drc_clean": drc_clean(drc), "drc_complete": bool(drc.get("complete")),
            "drc_violations": list(drc.get("violations") or [])[:3000], "drills": [], "written": True, "pour": pour_net, "pour_warning": "", "pour_warnings": [], "warnings": [], "layers": layers,
            "engines": engines, "summary": res["summary"]}


def _tracks_of(doc):
    return [t for t in doc.get("tracks", []) if not t.get("in_component")]


def _inner_copper_refused(project):
    """True when the board has copper on inner layers the router cannot see: the same check (stages.inner_copper) as board_results._route_rest's
    no_rest, so a full route turned into a rest run is refused like the rest offer is."""
    try:
        import stages
        return bool(stages.inner_copper(project))
    except Exception:      # noqa: BLE001 - the router's own capability check still refuses what it cannot draw
        return False


def _nothing_to_route(hand, project=None, prj=None, pcb=None):
    """The answer of a route that has nothing to do: every net is joined and the nets the student routed stay as they are (nothing is drawn).
    The board is as it was, so its design rule check is kept when it was made on this very file (same fingerprint); a board that changed since
    (a hand edit saved in Altium, a resize) gets the check as a full route does, so the page never reads "unchecked" after a run that was fine."""
    kept = sorted(hand)
    said = (f"nothing to route: every net is already connected; kept as you routed them: {len(kept)} net{'s' if len(kept) != 1 else ''}. "
            "To route all again, use Route again, ignoring my hand routing.")
    res = {"routed": [], "failed": [], "tracks": 0, "vias": 0, "stats": {}, "rules": {}, "widths": {}, "backup": "", "problems": [], "restored": False,
           "drc_before": {}, "drc_after": {}, "drc_line": "unchecked (not run)", "drc_clean": False, "drills": [], "written": False, "pour": None,
           "pour_warning": "", "pour_warnings": [], "warnings": [], "kept_by_hand": kept, "summary": said, "unchanged": True}
    if not project:
        return res
    try:
        import board_results
        chk = board_results.latest(project).get("board_check")
    except Exception:       # noqa: BLE001 - no record read: the check is run below
        chk = None
    d = (chk or {}).get("drc") or {}
    if chk and not chk.get("stale") and d.get("complete"):
        # the file is the one the check was made on: that result stands (it stays the board's check in the log, no new record is needed)
        kept_chk = {"rules": d.get("rules"), "total": d.get("total"), "complete": True, "stopped": d.get("stopped")}
        res["drc_line"] = drc_line(kept_chk) + " (as last checked: the board is unchanged)"
        res.update(drc_rules=dict(d.get("rules") or {}), drc_total=d.get("total"), drc_complete=True, drc_clean=drc_clean(kept_chk), drc_stopped=bool(d.get("stopped")),
               drc_violations=list(d.get("violations") or [])[:3000])       # the numbers too: the page's tone reads them, not the line
        return res
    if not (prj and pcb):
        return res
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="advisor-drc-"))
    try:
        drc = run_drc(prj, pcb, tmp / "after.txt")
    except BridgeError as exc:
        res["warnings"].append(f"the board check could not be run: {exc}")
        return res
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    res.update(drc_rules=dict(drc.get("rules") or {}), drc_total=drc.get("total"), drc_clean=drc_clean(drc), drc_complete=bool(drc.get("complete")),
               drc_stopped=bool(drc.get("stopped")), drc_line=drc_line(drc), drc_violations=list(drc.get("violations") or [])[:3000], drc_after=_drc_counts(drc))
    if drc.get("complete") and not drc.get("stopped"):
        _record_board_facts(project, pcb, drc_total=drc.get("total"))
    return res


def _crystal_findings(project, res):
    """R3 / W31: the crystal rules a drawn route breaks (a path over the limit, copper in the courtyard, a via on a crystal net) are open findings with their
    numbers: in the findings ledger, in the step's open nets and in its warnings. The route stays drawn; the page offers Route again and Keep it."""
    msgs = list(res["crystal_open"])
    nets = []
    for m in msgs:
        mm = re.search(r"\b(?:on|of) (\S+?)(?: \(| runs)|(\S+) track is", m)
        net = (mm.group(1) or mm.group(2)) if mm else ""
        if net and net not in nets:
            nets.append(net)
    res["open_nets"] = list(dict.fromkeys(list(res.get("open_nets") or []) + nets))
    res["warnings"] = [f"crystal rule, open finding: {m}" for m in msgs] + list(res.get("warnings") or [])
    res["summary"] = f"{res.get('summary', '')}; OPEN FINDING (crystal): " + "; ".join(msgs[:3])
    try:
        import ledger
        for m in msgs:
            ledger.add(project, "crystal:" + re.sub(r"[^A-Za-z0-9]+", "-", m.split(":")[0] + " " + m[:60]).strip("-").lower(), "limit",
                       "A crystal rule is broken on the routed board", m, page="pcb", source="route", severity="warn")
    except Exception as exc:       # noqa: BLE001 - the finding is still in the answer and the warnings; the ledger line is a convenience
        res["warnings"].append(f"the crystal finding could not be written to the findings list ({type(exc).__name__}): it stays in this answer")


def run_drc(prj, pcb, report):
    """The design rule check of Altium on the board, by script (no dialog). Returns parse_drc(report)."""
    run_commands([("PROJECT", str(prj)), ("DRC", str(pcb), str(report))])
    res = parse_drc(report)
    if res is None:
        raise BridgeError("Altium did not write the design rule check report.")
    return res


# ---------------------------------------------------------------- Altium's own electrical rules check (the schematic)
#
# Altium's ERC (what Compile shows in the Messages panel) is read from the file Altium itself writes: an OutJob output "Electrical
# Rules Check" on a Folder Structure medium writes <base>/ERC/<project>.html (found live, Altium 26.8). The script never walks
# DM_Violations / DM_ErrorLevelString: that call raised an exception and left the script debugger paused.

ERC_DIR = ".advisor-erc"                  # inside the Altium project folder, only while the check runs: the OutJob and the report are removed after
ERC_HEADING = re.compile(r"Electrical Rule Check Report", re.I)
ERC_CLEAN_ROW = re.compile(r"^Successful Compile; No Violations Found\.?$", re.I)


class _ErcHtml(HTMLParser):
    """The tables of Altium's ERC report as [{"class": the table's class, "rows": [[(cell class, th|td, text)]]}], the page's h1 and whether
    </html> was seen."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.h1, self.tables, self.closed = [], [], False
        self._in_h1 = self._cell = self._row = None

    def handle_starttag(self, tag, attrs):
        if tag == "h1":
            self._in_h1 = []
        elif tag == "table":
            self.tables.append({"class": dict(attrs).get("class", "") or "", "rows": []})
        elif tag == "tr" and self.tables:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = [dict(attrs).get("class", "") or "", tag, []]

    def handle_data(self, data):
        if self._in_h1 is not None:
            self._in_h1.append(data)
        if self._cell is not None:
            self._cell[2].append(data)

    def handle_endtag(self, tag):
        if tag == "h1" and self._in_h1 is not None:
            self.h1.append(" ".join("".join(self._in_h1).split()))
            self._in_h1 = None
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append((self._cell[0], self._cell[1], " ".join("".join(self._cell[2]).split())))
            self._cell = None
        elif tag == "tr" and self._row is not None and self.tables:
            self.tables[-1]["rows"].append(self._row)
            self._row = None
        elif tag == "html":
            self.closed = True


_ERC_NET = re.compile(r"^Net (?P<net>.+?) (?P<what>(?:has|contains|is|with|was|are)(?![A-Za-z]).*)$")
_ERC_COMPONENT = re.compile(r"^(?P<obj>Component .+?)(?: at (?P<loc>-?[\d.]+\w*,\s*-?[\d.]+\w*))?: (?P<kind>.+)$")
_ERC_AT = re.compile(r"\s+at\s+\(?(?P<loc>-?[\d.]+\w*\s*,\s*-?[\d.]+\w*)\)?$")
_ERC_NETS = re.compile(r"^Nets (?P<obj>.+?) (?P<what>has multiple names)$")
_ERC_SUBJECT = re.compile(r"^(?P<obj>\S+) (?P<what>contains .+)$")


def erc_split(message):
    """(kind, object, location) of an ERC message, best effort and only for grouping: the message itself is always shown as Altium
    wrote it. "Net CS has only one pin (Pin J4-24)" -> ("Net has only one pin", "Pin J4-24", ""); "Floating Power Object 5V at (3000mil,
    4300mil)" -> ("Floating Power Object", "5V", "3000mil,4300mil"); "Component C3 at 3320mil,2940mil: Component revision is Out of
    Date" -> ("Component revision is Out of Date", "Component C3", "3320mil,2940mil")."""
    m = " ".join(str(message).split())
    obj = loc = ""
    comp = _ERC_COMPONENT.match(m)
    if comp:
        return comp.group("kind").rstrip(". "), comp.group("obj"), comp.group("loc") or ""
    m = m.rstrip(" .")
    if m.endswith(")"):                                   # the details in the last balanced parentheses, nested ones included
        depth = 0
        for i in range(len(m) - 1, -1, -1):
            depth += (m[i] == ")") - (m[i] == "(")
            if depth == 0:
                obj, m = m[i + 1:-1].strip(), m[:i].rstrip()
                break
    if obj and re.fullmatch(r"-?[\d.]+\w*\s*,\s*-?[\d.]+\w*", obj):   # the parentheses held a place, not an object
        obj, loc = "", obj
    if m.endswith(" at"):                                 # "... at (3000mil,4300mil)": the place went with the parentheses
        m = m[:-3]
    at = _ERC_AT.search(m)
    if at:
        loc, m = at.group("loc").strip(), m[:at.start()]
    net = _ERC_NET.match(m)
    if net:
        return "Net " + net.group("what").rstrip(". "), obj or net.group("net"), loc
    nets = _ERC_NETS.match(m)
    if nets:
        return "Nets have multiple names", nets.group("obj"), loc
    subject = _ERC_SUBJECT.match(m)
    if subject:
        return "Net " + subject.group("what"), obj or subject.group("obj"), loc
    off = re.match(r"^(?P<kind>Off grid \w+) (?P<obj>.+)$", m)       # "Off grid Port NET at 1564.9mil,3500mil": one kind per object type
    if off:
        return off.group("kind"), obj or off.group("obj"), loc
    words = m.split(" ")
    if len(words) > 2 and (re.search(r"[0-9]", words[-1]) and len(words) > 3 or "?" in words[-1]):          # "Duplicate Component Designators C?", "Floating Power Object 5V"
        return " ".join(words[:-1]), obj or words[-1], loc
    return m, obj, loc


def parse_erc(path):
    """Altium's ERC report (the HTML the Electrical Rules Check output writes): None when the file cannot be read, else
    {"complete": bool, "clean": bool, "rows": [{level, class, document, message, kind, object, location}], "n_errors": n, "n_warnings": n,
    "total": n, "kinds": {kind: n}, "problems": [why it was not read in full]}.
    complete is True only when the page is Altium's ERC report (its heading), has its Class | Document | Message header, ends with
    </html> (a cut file fails this), every row was understood (a class other than Error, Warning or Fatal Error is NOT understood) and
    the page says exactly one of two things: violation rows, or the line "Successful Compile; No Violations Found." Anything else
    is unreadable output, never clean. clean = complete and that line. errors / warnings / total / kinds are None unless complete."""
    try:
        raw = pathlib.Path(path).read_bytes()
    except OSError:
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    ps = _ErcHtml()
    try:
        ps.feed(text)
        ps.close()
    except Exception as exc:      # noqa: BLE001 - the parser's own refusal is a report that was not read
        return {"complete": False, "clean": False, "rows": [], "n_errors": None, "n_warnings": None, "total": None, "kinds": None,
                "problems": [f"the report could not be parsed ({type(exc).__name__})"]}
    problems, rows, marker, header = [], [], False, False
    if not any(ERC_HEADING.search(h) for h in ps.h1):
        problems.append("the file is not an Electrical Rule Check report (no heading)")
    if not ps.closed:
        problems.append("the report is cut off (no closing </html>)")
    for table in ps.tables:
        # the date / time / file name block at the top of the page is no message table (found live); a table is the messages one when it
        # has the Class | Document | Message header, and any other table is a page this parser does not know
        if table["class"] == "front_matter" and not any(c[1] == "th" for r in table["rows"] for c in r):
            continue
        for row in table["rows"]:
            cells = [c[2] for c in row]
            if all(c[1] == "th" for c in row) and [c.lower() for c in cells] == ["class", "document", "message"]:
                header = True
            elif all(c[1] == "td" for c in row) and len(row) == 3:
                cls = cells[0].strip().lower()
                level = "warning" if cls == "warning" else "error" if cls in ("error", "fatal error") else ""
                if not level:
                    problems.append(f"a message of an unknown class: {cells[0]!r}")
                    continue
                try:
                    kind, obj, loc = erc_split(cells[2])
                except Exception:      # noqa: BLE001 - the grouping is a nicety: the message is kept as Altium wrote it
                    kind, obj, loc = cells[2], "", ""
                rows.append({"level": level, "class": cells[0], "document": cells[1], "message": cells[2], "kind": kind, "object": obj,
                             "location": loc})
            elif all(c[1] == "td" for c in row) and len(row) == 1 and ERC_CLEAN_ROW.match(cells[0]):
                marker = True
            else:
                problems.append("a row that is not a message: " + " | ".join(cells)[:80])
    if not header:
        problems.append("the Class | Document | Message header is missing")
    if marker and rows:
        problems.append("the report says both 'no violations' and lists some")
    if not marker and not rows and not problems:
        problems.append("the report lists no message and does not say 'No Violations Found'")
    complete = not problems
    kinds = {}
    for r in rows:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    out = {"complete": complete, "clean": bool(complete and marker), "rows": rows, "problems": problems}
    out.update({"n_errors": sum(1 for r in rows if r["level"] == "error"), "n_warnings": sum(1 for r in rows if r["level"] == "warning"),
                "total": len(rows), "kinds": kinds} if complete else {"n_errors": None, "n_warnings": None, "total": None, "kinds": None})
    return out


def erc_line(res):
    """One sentence, absolute numbers: "3 errors, 28 warnings" / "no violations (clean)" / "unchecked (why)": a count only for a report read in full."""
    if not isinstance(res, dict) or res.get("complete") is not True:
        why = "; ".join((res or {}).get("problems") or []) if isinstance(res, dict) else ""
        return "unchecked (" + (why or "no readable ERC report") + ")"
    if res.get("clean"):
        return "no violations (clean)"
    return f"{res['n_errors']} error{'' if res['n_errors'] == 1 else 's'}, {res['n_warnings']} warning{'' if res['n_warnings'] == 1 else 's'}"


def erc_project_settings(prj):
    """({violation type: level 0-3}, {matrix row: 17 letters}, from_project) of the project file's own [Electrical Rules Check] and
    [ERC Connection Matrix]: what Compile uses, so the report says what the student sees in Altium. Empty (Altium's defaults) when the
    file has no such section or cannot be read."""
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    try:
        cp.read(str(prj), encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, configparser.Error):
        return {}, {}, False
    levels, matrix = {}, {}
    if cp.has_section("Electrical Rules Check"):
        for k, v in cp.items("Electrical Rules Check"):
            m = re.fullmatch(r"Type(\d+)", k)
            if m and v.strip() in ("0", "1", "2", "3"):
                levels[int(m.group(1))] = v.strip()
    if cp.has_section("ERC Connection Matrix"):
        for k, v in cp.items("ERC Connection Matrix"):
            m = re.fullmatch(r"L(\d+)", k)
            if m and re.fullmatch(r"[NWEF]{17}", v.strip()):
                matrix[int(m.group(1))] = v.strip()
    return levels, matrix, bool(levels)


def erc_inputs(prj):
    """{sheet file: sha256} of the project's schematic sheets that are on the disk (what an ERC result was made from) - a changed sheet
    makes the result stale. The ERC settings of the project file are part of it (under its own name)."""
    import hashlib
    import lineage
    prj = pathlib.Path(prj)
    out = {}
    for rel in read_prjpcb(prj)["sheets"]:
        f = prj.parent / pathlib.Path(rel.replace("\\", "/"))
        if f.is_file():
            out[rel] = lineage.sha256_file(f)
    levels, matrix, _ = erc_project_settings(prj)
    out["(ERC settings)"] = hashlib.sha256(json.dumps([sorted(levels.items()), sorted(matrix.items())]).encode()).hexdigest()
    return out


def erc_check(prj, keep_report):
    """The ERC step as ONE unit for the RunMacro budget (the check, its cleanup call and the DOCSTATE read: two RunMacro at most)."""
    with macro_budget():
        return _erc_check(prj, keep_report)


def _erc_check(prj, keep_report):
    """Altium's own electrical rules check of the Altium project `prj`, read from the report file Altium writes (no script call
    walks the violations). Our OutJob with the Electrical Rules Check output (the project's own levels and connection matrix) is
    added to the open project, run, and taken out again; the OutJob and the report are removed from the student's folder (the report
    is copied to `keep_report` first), and a document that was saved before stays marked saved. The project file itself is marked
    modified by adding and taking out the OutJob: that mark is OURS (unless the owner had unsaved changes in it) and is cleared too, on
    every path, so Altium does not ask the owner "Save changes?" and nothing rewrites the PrjPcb. Returns parse_erc's dict plus
    {report, levels_from, unsaved, warnings, line, inputs}. A report Altium did not write, or that cannot be read, is a BridgeError:
    never a clean result."""
    prj = pathlib.Path(prj)
    summary = read_prjpcb(prj)
    sheets = [prj.parent / pathlib.Path(rel.replace("\\", "/")) for rel in summary["sheets"]]
    if not any(f.is_file() for f in sheets):
        raise BridgeError("The Altium project has no schematic sheet on the disk yet: draw the schematic first. (An empty project would "
                          "be reported as having no violations, which says nothing.)")
    unsaved = None
    try:
        unsaved = unsaved_documents(prj)
    except BridgeError:
        pass                                              # not known: nothing is marked saved below
    levels, matrix, from_project = erc_project_settings(prj)
    work = prj.parent / ERC_DIR
    out_dir = work / "report"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    oj = work / "ERC.OutJob"
    oj.write_text(outjob.erc_outjob(levels, matrix, base=str(out_dir)), encoding="utf-8")
    # the modified marks to clear once the OutJob is out: every document that was saved before (all of them are cleared only when the state
    # is known), and ALWAYS the project file, whose change (the OutJob added and removed) is ours; an unknown state marks no sheet or board
    docs = _project_docs(prj)
    unmark = [("UNMARK", str(d)) for d in docs if d.name == prj.name or (unsaved is not None and d.name not in unsaved)]
    if unsaved is not None and prj.name in unsaved:
        unmark = [c for c in unmark if pathlib.Path(c[1]).name != prj.name]      # the owner's own unsaved change in the project stays
    cmds = [("PROJECT", str(prj)), ("OUTJOB", str(oj), "Folder Structure", str(out_dir), "GeneratedFiles"), ("LIBRELEASE", str(prj), str(oj)), *unmark]
    t0 = time.time() - 2
    released = False
    try:
        run_commands(cmds, total_timeout=300)
        released = True
    except BridgeError:
        if not request_reached():
            shutil.rmtree(work, ignore_errors=True)      # nothing reached Altium (it never started the script): the project cannot point at it
            raise
        settle_failed_run()   # a run an OK let go on may still be using the OutJob: it ends (or is stopped) before anything is taken out
        try:                  # the OutJob may have joined the open project, and the script stopped before taking it out and before the marks
            run_commands([("PROJECT", str(prj)), ("LIBRELEASE", str(prj), str(oj)), *unmark])
            shutil.rmtree(work, ignore_errors=True)
        except BridgeError:
            pass                                          # the file stays then, so the project does not point at a missing document
        raise
    try:
        reports = sorted(p for p in (out_dir / "ERC").glob("*.html") if p.stat().st_mtime >= t0) if (out_dir / "ERC").is_dir() else []
        if not reports:
            raise BridgeError("Altium ran the Electrical Rules Check but wrote no report file. Nothing is counted as checked.")
        res = parse_erc(reports[0])
        if res is None:
            raise BridgeError("Altium wrote the ERC report but it could not be read. Nothing is counted as checked.")
        keep_report = pathlib.Path(keep_report)
        keep_report.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(reports[0], keep_report)
    finally:
        if released:
            shutil.rmtree(work, ignore_errors=True)       # the OutJob and the report leave the student's folder
    warnings = []
    if unsaved:
        warnings.append(f"Altium has unsaved changes in {', '.join(unsaved)}: the check may not match the saved files. Save them in Altium and check again.")
    if not res["complete"]:
        warnings.append("Altium's ERC report was not read in full, so the schematic is not counted as checked: " + "; ".join(res["problems"]))
    res = {**res, "report": str(keep_report), "levels_from": "project" if from_project else "default", "unsaved": unsaved,
           "warnings": warnings, "inputs": erc_inputs(prj)}
    res["line"] = erc_line(res)
    return res


def refuse_unsaved_sheets(prj):
    """C18: the check reads the files on the disk, so a sheet Altium holds open with unsaved changes would be checked in its old state.
    Raises SaveNotDone (the page then offers Save in Altium and check again); nothing is saved or changed here."""
    docs = [d for d in _project_docs(prj) if d.suffix.lower() == ".schdoc"]
    if not docs:
        return
    state = run_commands([("PROJECT", str(prj))] + [("DOCSTATE", str(d)) for d in docs])
    states = [l for l in state if l.startswith("docstate ")]
    dirty = [d for d, l in zip(docs, states) if "modified=1" in l] if len(states) == len(docs) else []
    if dirty:
        raise SaveNotDone(f"{', '.join(d.name for d in dirty)} has unsaved changes in Altium, so the check would read the old file.",
                          "In Altium click that sheet's tab, press Ctrl+S, then run the check again. Nothing was changed.", "sheets")


def run_erc(project):
    """The Check schematic step: erc_check on the linked Altium project, the report kept under projects/<p>/erc/, the run logged."""
    refuse_unsaved_sheets(_linked(project))
    res = erc_check(_linked(project), store.pdir(project) / "erc" / "report.html")
    _log(project, "run-erc", complete=res["complete"], clean=res["clean"], errors=res["n_errors"], warnings_count=res["n_warnings"],
         problems=res["problems"], levels_from=res["levels_from"], unsaved=res["unsaved"])
    return res


# ---------------------------------------------------------------- the rules

# kind -> {.RUL record key: the Altium rule property that script sets}. Lengths go over as Altium's internal unit
# (1 mil = 10000); a property that starts with "Layer" is set on every signal layer; ViasUnderSMD's flag is 0 or 1.
RULE_PROPS = {
    "Clearance": {"GAP": "Gap"},
    "BoardOutlineClearance": {"GAP": "Gap"},
    "Width": {"MINLIMIT": "LayerMinWidth", "MAXLIMIT": "LayerMaxWidth", "PREFEREDWIDTH": "LayerFavoredWidth"},
    "RoutingVias": {"MINHOLEWIDTH": "MinHoleWidth", "MAXHOLEWIDTH": "MaxHoleWidth", "HOLEWIDTH": "PreferedHoleWidth",
                    "MINWIDTH": "MinWidth", "MAXWIDTH": "MaxWidth", "WIDTH": "PreferedWidth"},
    "HoleSize": {"MINLIMIT": "MinLimit", "MAXLIMIT": "MaxLimit"},
    "MinimumAnnularRing": {"MINIMUMRING": "MinimumRing"},
    "SolderMaskExpansion": {"EXPANSION": "Expansion"},
    "PasteMaskExpansion": {"EXPANSION": "Expansion"},
    "HoleToHoleClearance": {"GAP": "Gap"},
    "SilkToSolderMaskClearance": {"MINSILKSCREENTOMASKGAP": "SilkToMaskGap"},
    "SilkToSilkClearance": {"SILKTOSILKCLEARANCE": "SilkToSilkClearance"},
    "ComponentClearance": {"GAP": "Gap", "VERTICALGAP": "VerticalGap"},
    "MinimumSolderMaskSliver": {"MINSOLDERMASKWIDTH": "MinSolderMaskSliver"},
    "ViasUnderSMD": {"ALLOWED": "Allowed"},
    # R06: the board's differential pair rule (the file record carries a width per layer; the top layer's stands for all, the script sets all)
    "DiffPairsRouting": {"TOPLAYER_MINWIDTH": "DPMinWidth", "TOPLAYER_MAXWIDTH": "DPMaxWidth", "TOPLAYER_PREFWIDTH": "DPPrefWidth",
                         "MINLIMIT": "DPMinGap", "MAXLIMIT": "DPMaxGap", "MOSTFREQGAP": "DPPrefGap"},
}
COORD_PER_MM = 10000 / 0.0254        # Altium's internal length unit per mm
COORD_SLACK = 50                     # 0.005 mil: the board file rounds what we wrote


def _coord(text):
    mm = rules_mod.to_mm(text)
    return None if mm is None else int(round(mm * COORD_PER_MM))


def _rule_values(rec):
    """{script property: integer} of one rule record, or None when a value of it is not a length."""
    out = {}
    for key, prop in RULE_PROPS[rec["RULEKIND"]].items():
        if key not in rec:
            continue
        val = int(str(rec[key]).strip().upper() == "TRUE") if prop == "Allowed" else _coord(rec[key])
        if val is None:
            return None
        out[prop] = val
    return out


def _same_values(want, got):
    """The board's values (a script property each) equal the wanted ones, within the file's rounding."""
    return all(abs(got.get(k, -10 ** 9) - v) <= (0 if k == "Allowed" else COORD_SLACK) for k, v in want.items())


def _project_pcb(project):
    link = project_mod.altium_link(project)
    name = link.get("pcb_file")
    pcb = pathlib.Path(name) if name else None
    if pcb and not pcb.is_file() and link.get("project_file"):
        pcb = pathlib.Path(link["project_file"]).parent / name
    if not pcb or not pcb.is_file():
        raise BridgeError("The linked Altium project has no PcbDoc yet. Add one first (add-pcb).")
    return pcb


def _json_list(project, name):
    try:
        val = json.loads((store.pdir(project) / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return val if isinstance(val, list) else []


def _plan_records(project, pcb):
    off = {n for n in _json_list(project, "rules-off.json") if isinstance(n, str)}
    preset = [r for r in rules_mod.get_preset_rule_records(project_mod.board(project)) if r.get("NAME") not in off]
    records = rule_kinds.append_extra_records(rules_mod.board_rul_records(pcb, preset), _json_list(project, "rules.json"))
    return _drawn_rule_records(project, records)


def _drawn_rule_records(project, records):
    """The rule records under the names the board carries: InNet('...') in a scope is the net's drawn name (the one source: the
    project's alias map), and a rule name that is not plain ASCII is its transliteration (kept in the same file, so the next
    import finds the rule again by the same exact name)."""
    from altium import draw
    nets = [n for r in records for k in ("SCOPE1EXPRESSION", "SCOPE2EXPRESSION") for n in draw.scope_nets(r.get(k))]
    al = drawn_names(project, nets)
    out = []
    for r in records:
        r = dict(r)
        for k in ("SCOPE1EXPRESSION", "SCOPE2EXPRESSION"):
            if k in r:
                r[k] = draw.alias_scope(r[k], al)
        out.append(r)
    names = [r.get("NAME", "") for r in out]
    if not all(draw._plain(n) for n in names):
        path = store.pdir(project) / "rule-names.json"
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        try:
            got, changed = draw.assign_aliases(saved if isinstance(saved, dict) else {}, names, guard_power=False)
        except draw.AliasConflict as exc:
            raise AliasError(f"Two rules would get the same plain-ASCII name: {exc}. Rename one of the rules. Nothing was changed.") from exc
        if changed:
            path.write_text(json.dumps(got, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        for r in out:
            r["NAME"] = got.get(r.get("NAME", ""), r.get("NAME", ""))
    return out


TENT_KEYS = ("ISTENTINGTOP", "ISTENTINGBOTTOM")


def _rul_only(rec):
    """A record that asks for tenting (a tent key TRUE), which the script path cannot set (the RULE command writes lengths only): it
    reaches the board by the .RUL file. A record with the tent keys FALSE (Altium's default) is an ordinary rule: its length is written."""
    return any(str(rec.get(k, "FALSE")).strip().upper() == "TRUE" for k in TENT_KEYS)


def _on_boards_own_diffpair(rec, board_rules):
    """W4: rule_plan writes a differential pair extra rule onto the board's only DiffPairsRouting rule (under that rule's name). Such a
    record is present when that rule already has its values, so it is judged by the board's rule, not by its own name."""
    if rec.get("RULEKIND") != "DiffPairsRouting":
        return False
    own = [r for r in board_rules if r.get("RULEKIND") == "DiffPairsRouting" and r.get("NAME")]
    if len(own) != 1:
        return False
    return _same_values(_rule_values(rec) or {}, _rule_values(own[0]) or {}) and rules_mod._rule_scopes(own[0]) == rules_mod._rule_scopes(rec)


def rules_missing(project):
    """Names of the advisor rules import_rules writes that the linked PcbDoc FILE does not have ([] without a PcbDoc)."""
    try:
        pcb = _project_pcb(project)
        rules = rules_mod.read_pcbdoc(pcb).get("rules", [])
        have = {r.get("NAME") for r in rules}
        return [r["NAME"] for r in _plan_records(project, pcb)
                if r.get("RULEKIND") in RULE_PROPS and r.get("NAME") and r["NAME"] not in have and not _rul_only(r) and _rule_values(r) is not None
                and not _on_boards_own_diffpair(r, rules)]
    except AliasError:
        raise                  # never "nothing missing": the rules could not be planned, the caller must say so
    except (BridgeError, AltiumReadError, OSError):
        return []


def rules_never_imported(project):
    """True when the linked PcbDoc lacks advisor rules and no import into THIS PcbDoc is in the project's Altium log: the board
    still has Altium's defaults. Once an import ran, what is missing or different on the board is the student's own edit. (The
    rule names cannot tell: the plan merges the JLC values into the board's own rules, under the board's names.)"""
    try:
        pcb = _project_pcb(project)
        if not rules_missing(project):
            return False
        here = str(pathlib.Path(pcb)).lower()
        return not any(r.get("op") == "import-rules" and "error" not in r and str(r.get("pcb", "")).lower() == here
                       for r in store.read_jsonl(store.pdir(project) / "altium-log.jsonl"))
    except AliasError:
        return True            # the import step will refuse with the reason
    except (BridgeError, AltiumReadError, OSError):
        return False


def drill_problems(project):
    """Messages for vias and holes JLC cannot make, read from the linked PcbDoc file ([] without one). Runs with the outputs."""
    try:
        from checks import board
        return [f["message"] for f in board.check_drills(rules_mod.read_pcbdoc(_project_pcb(project))) if f["severity"] == "error"]
    except (BridgeError, AltiumReadError, OSError, ImportError):
        return []


def design_problems(project):
    """Messages for a PcbDoc that does not carry the design: the agent's netlist (intent) against the board's pads, and
    the SchDocs (nets with one pin) and SchDoc-vs-board connectivity. [] without a PcbDoc. Runs with the outputs."""
    try:
        from checks import schematic
        pcb = rules_mod.read_pcbdoc(_project_pcb(project))
        from altium import draw
        al = drawn_names(project)
        out = [f["message"] for f in schematic.check_intent_vs_board(
                   [dict(sh, parts=draw.alias_parts(sh.get("parts", []), al)) for sh in (store.load_sheet(project, s) for s in store.sheet_ids(project))], pcb)
               if f["severity"] == "error"]
    except AliasError as exc:
        return [f"the design could not be compared with the board: {exc}"]
    except (BridgeError, AltiumReadError, OSError, ImportError):
        return []
    try:
        prj = _linked(project)
        if read_prjpcb(prj)["sheets"]:
            res = schematic.check_schematic(prj, board=pcb)
            out += [f["message"] for f in res["findings"]
                    if f["id"] == "board_netlist_mismatch" or (f["id"] == "single_pin_net" and f["message"].startswith("Net '"))]
    except Exception:                                   # an unreadable SchDoc must not hide the intent findings
        pass
    return out


def rules_in_altium(log):
    """Rule names of Altium's in-memory board from a RULESIN run's log, or None when the log has no complete list."""
    names, total = [], None
    for ln in log:
        if ln.startswith("RULEIN "):
            names.append(ln[7:])
        elif ln.startswith("RULESIN ") and ln[8:].strip().isdigit():
            total = int(ln[8:])
    return names if total is not None and total == len(names) else None


def rule_plan(project, pcb):
    """What the PcbDoc needs: ([(record, script values)] to add or change, [{name, kind, why}] skipped). The record set is
    what the Download .RUL gives (preset minus the rules turned off, existing rules of the same kind and scope updated,
    extra rules added); a rule the board already has in the same state is left alone."""
    records = _plan_records(project, pcb)
    board = {r.get("NAME"): r for r in rules_mod.read_pcbdoc(pcb).get("rules", [])}
    todo, skipped = [], []
    for rec in records:
        name, kind, have = rec.get("NAME", ""), rec.get("RULEKIND", ""), board.get(rec.get("NAME"))
        if _rul_only(rec):          # never written by script and not reported as a hand step (A50): the tool tents its own vias (manual
            continue                # mask mode); the rule only reaches the board by the downloaded .RUL, for vias the student draws
        if kind not in RULE_PROPS:
            if have is None or any(have.get(k) != v for k, v in rec.items()):
                skipped.append({"name": name, "kind": kind, "why": "this kind of rule cannot be written to Altium yet"})
            continue
        if kind == "DiffPairsRouting" and have is None:       # only the board's own differential pair rule is changed (the script cannot add this kind)
            own = [r for r in board.values() if r.get("RULEKIND") == kind and r.get("NAME")]
            if len(own) != 1:
                skipped.append({"name": name, "kind": kind, "why": "the board does not have exactly one differential pair rule to change; import the downloaded .RUL in Altium (Design > Rules > Import Rules)"})
                continue
            have = own[0]
            rec = dict(rec, NAME=have["NAME"])
        if have is not None and have.get("RULEKIND") != kind:
            skipped.append({"name": name, "kind": kind, "why": f"the board has a {have.get('RULEKIND')} rule with this name"})
            continue
        vals = _rule_values(rec)
        text = name + rec.get("SCOPE1EXPRESSION", "") + rec.get("SCOPE2EXPRESSION", "")
        if vals is None or any(ord(c) < 32 for c in text):
            skipped.append({"name": name, "kind": kind, "why": "a value or the name is not usable"})
            continue
        if (have is not None and _same_values(vals, _rule_values(have) or {})
                and rules_mod._rule_scopes(have) == rules_mod._rule_scopes(rec)):     # the priority is not ours to set
            continue
        todo.append((rec, vals))
    return todo, skipped


def rule_commands(pcb, todo):
    cmds = [("RULE", str(pcb), rec["RULEKIND"], rec["NAME"], rec.get("SCOPE1EXPRESSION", "All"),
             rec.get("SCOPE2EXPRESSION", "All"), str(rules_mod._prio(rec)), *[f"{k}={v}" for k, v in vals.items()])
            for rec, vals in todo]
    # MASKSYNC: Altium caches each pad's rule-driven mask expansion and a scripted rule change does not refresh it, so the DRC
    # measured the old expansion (R03/R05, seen live 11/12/2026: 0 mil rule, pads still at 2 mil, 98 false slivers).
    return cmds + [("MASKSYNC", str(pcb)), ("SAVE", str(pcb)), ("RULESIN", str(pcb))]


def _try_drc(prj, pcb, stem):
    """parse_drc result of a design rule check into a temporary report, or None when it could not run (never raises)."""
    import tempfile
    try:
        with tempfile.TemporaryDirectory() as d:
            return run_drc(prj, pcb, pathlib.Path(d) / f"{stem}.txt")
    except Exception:       # noqa: BLE001 - the effect is then "not checked", the rules are in either way
        return None


def import_rules(project):
    """Put the advisor's rules into the linked PcbDoc. Returns {created, updated, skipped, unconfirmed, backup}."""
    prj = _linked(project)
    pcb = _project_pcb(project)
    todo, skipped = rule_plan(project, pcb)
    res = {"created": [], "updated": [], "skipped": skipped, "unconfirmed": [], "not_in_altium": [], "backup": "", "message": ""}
    if not todo:
        return res
    ph = phases(4)
    ph.go("Checking the board against the design rules before the change")
    before = {r.get("NAME") for r in rules_mod.read_pcbdoc(pcb).get("rules", [])}
    res["backup"] = _backup(prj, [pcb])
    drc_b = _try_drc(prj, pcb, "rules-before")          # R04: the check before, to compare with the check after
    ph.go(f"Applying {len(todo)} rules in Altium")
    log = run_commands([("PROJECT", str(prj)), *rule_commands(pcb, todo)])
    ph.go("Reading back the rules Altium kept")
    mem = rules_in_altium(log or [])         # what Altium holds in memory: a save from Altium writes this, not our file
    after = {r.get("NAME"): r for r in rules_mod.read_pcbdoc(pcb).get("rules", [])}
    for rec, vals in todo:
        got = after.get(rec["NAME"])
        (res["updated"] if rec["NAME"] in before else res["created"]).append(rec["NAME"])
        if got is None or not _same_values(vals, _rule_values(got) or {}):
            res["unconfirmed"].append(rec["NAME"])      # Altium did not keep what we wrote: the Rules tab will show it
        if mem is not None and rec["NAME"] not in mem:
            res["not_in_altium"].append(rec["NAME"])
            if rec["NAME"] not in res["unconfirmed"]:
                res["unconfirmed"].append(rec["NAME"])
    import rule_effect
    ph.go("Checking the board again with the new rules")
    drc_a = _try_drc(prj, pcb, "rules-after")
    if drc_b is None or drc_a is None:
        res["effect"] = {"checked": False, "rows": [], "lines": ["Effect of the rule change: not checked (the design rule check did not run)."]}
    else:
        rows = rule_effect.compare({rec["RULEKIND"] for rec, _ in todo}, drc_b.get("rules", {}), drc_a.get("rules", {}))
        res["effect"] = {"checked": True, "rows": rows, "lines": rule_effect.lines(rows)}
    if res["not_in_altium"]:
        res["message"] = (f"Altium's open board does not have {', '.join(res['not_in_altium'])}: a save from Altium would drop "
                          "them. Import again with the board open.")
    _log(project, "import-rules", pcb=str(pcb), backup=res["backup"], skipped=[s["name"] for s in skipped],
         **{k: res[k] for k in ("created", "updated", "unconfirmed", "not_in_altium")})
    return res


# ---------------------------------------------------------------- the OutJob

def outjob_containers(path):
    """[(medium name, base path, kind)] of the OutJob's containers that write files: "GeneratedFiles" (Folder Structure: Gerbers,
    drill, BOM, pick and place) first, then "Publish" (PDF: the schematic prints). A PDF container is run by another Altium process
    than a folder one (WorkspaceManager:Print, not GenerateReport): leaving it out is why the Schematic PDF was never made (E14)."""
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    cp.read(str(path), encoding="latin-1")
    out = []
    for kind in ("GeneratedFiles", "Publish"):
        for sec in cp.sections():
            if not sec.startswith("OutputGroup"):
                continue
            for key, val in cp.items(sec):
                m = re.fullmatch(r"OutputMedium(\d+)", key)
                if m and cp.get(sec, key + "_Type", fallback="") == kind and val not in [o[0] for o in out] and _medium_used(cp, sec, m.group(1)):
                    out.append((val, cp.get("PublishSettings", f"OutputBasePath{m.group(1)}", fallback=""), kind))
    return out


def _old_pdfs(path):
    """The files the OutJob's PDF containers wrote before and Altium would ask about ("already exists. Do you wish to overwrite?", a modal
    box that stops the script; live 24/12): containers with the prompt left on and a plain file name."""
    cp = configparser.RawConfigParser(strict=False, interpolation=None)
    cp.optionxform = str
    cp.read(str(path), encoding="latin-1")
    out = []
    for key, val in (cp.items("PublishSettings") if cp.has_section("PublishSettings") else []):
        m = re.fullmatch(r"OutputFileName(\d+)", key)
        if not m or not val.strip() or cp.get("PublishSettings", f"PromptOverwrite{m.group(1)}", fallback="1").strip() == "0":
            continue
        base = cp.get("PublishSettings", f"OutputBasePath{m.group(1)}", fallback="").replace("\\", "/")
        f = pathlib.Path(path).parent / base / val.strip()
        if f.suffix.lower() == ".pdf" and f.is_file():
            out.append(f)
    return out


def _medium_used(cp, sec, n):
    """Whether any enabled output of the group is sent to medium n (OutputEnabledK_OutputMediumN=1). A group with no such keys at all
    (an OutJob written by hand) counts every medium as used."""
    keys = [k for k, _ in cp.items(sec) if re.fullmatch(r"OutputEnabled\d+_OutputMedium\d+", k)]
    if not keys:
        return True
    for k in keys:
        out_n = re.fullmatch(r"OutputEnabled(\d+)_OutputMedium(\d+)", k)
        if out_n.group(2) == n and cp.get(sec, k).strip() == "1" and cp.get(sec, f"OutputEnabled{out_n.group(1)}", fallback="1").strip() == "1":
            return True
    return False


def repair_outline(prj, pcb):
    """A board placed before the outline was drawn has its board shape set but nothing on Mechanical 1, so the outline Gerber
    (.GM1) comes out empty. When that layer holds no drawing of its own and the board shape is a real rectangle, draw the shape
    there (4 tracks, like Design > Board Shape > Create Primitives From Board Shape), save with a backup and read the file back.
    Anything else is left alone. Returns {"drawn": bool, "backup": str, "warning": str}."""
    from altium import layout
    from altium.pcbdoc import read_pcbdoc
    out = {"drawn": False, "backup": "", "warning": ""}
    try:
        doc = read_pcbdoc(pcb)
    except (AltiumReadError, OSError):
        return out
    tracks, arcs = layout.outline_layer_free(doc)
    if tracks or arcs:
        return out                                       # somebody's drawing: never touched (a mismatch is reported by the checks)
    info = _pcbcheck_info(run_commands([("PROJECT", str(prj)), ("PCBCHECK", str(pcb), "1")]))     # refuses unsaved changes
    if info is None or (info["box_mil"] == NEW_BOARD_BOX_MIL and info["parts"] == 0):
        return out                                       # no board yet (the placeholder of a new PcbDoc): nothing to draw
    if not info["rect"] or info["box_mil"] == NEW_BOARD_BOX_MIL:
        out["warning"] = ("The outline layer (Mechanical 1) has no drawing and the board shape is not a plain rectangle (or still the "
                          "placeholder of a new board), so I did not draw it: use Design > Board Shape > Create Primitives From Board Shape "
                          "in Altium, or the outline Gerber will be empty.")
        return out
    box = [round(v * MM_PER_MIL, 3) for v in info["box_mil"]]
    backup = _backup(prj, [pcb])
    cmds = [("PROJECT", str(prj)), ("OUTLINEDRAW", str(pcb)) + tuple(f"{v:g}" for v in box) + (f"{layout.OUTLINE_WIDTH_MM:g}",),
            ("PCBSAVE", str(pcb))]
    try:
        run_commands(cmds)
        probs = layout.outline_drawing_problems(read_pcbdoc(pcb), box)
    except (BridgeError, AltiumReadError, OSError) as exc:
        probs = [str(exc)]
    if probs:
        back = _restore(prj, pcb, backup) if backup else False
        out["warning"] = ("I tried to draw the missing board outline on Mechanical 1 but it did not check out (" + "; ".join(probs[:3]) + ")"
                          + ("; the board file was put back as it was." if back else "; the backup is in " + str(backup) + "."))
        return out
    return {"drawn": True, "backup": backup, "warning": "", "box": box}


def _new_outjob(project, prj, summary):
    """Write our OutJob next to the project file. -> (file, the backup of the project file, the Altium commands that add it to the project)."""
    if summary["outjobs"]:
        raise BridgeError("The project's OutJob has no Folder Structure output to run.")
    target = prj.parent / f"{prj.stem}.OutJob"
    backup = _backup(prj, [prj])
    if not target.exists():          # a file already there (an earlier add that failed halfway, or the student's own) is added as it is, never overwritten
        outjob.generate_outjob(project, filename=target.name, out_dir=prj.parent)
    return target, backup, [("ADDDOC", str(prj), str(target)), ("SAVEPRJ", str(prj))]


def add_outjob(project):
    """Make our OutJob and add it to the Altium project (the visible first step of the Generate outputs button). Nothing is run.
    Returns {file, backup}; a project that already lists an OutJob is left as it is."""
    prj = _linked(project)
    summary = read_prjpcb(prj)
    if summary["outjobs"]:
        return {"file": "", "backup": ""}
    target, backup, cmds = _new_outjob(project, prj, summary)
    run_commands([("PROJECT", str(prj)), *cmds])
    _log(project, "add-outjob", outjob=str(target), backup=backup)
    return {"file": str(target), "backup": backup}


def put_outjob_in_project(project, generated):
    """Copy the OutJob the tool just made (`generated`, in exports/) into the linked Altium project's folder, next to the project file,
    under the name the Generate outputs step expects (_new_outjob). A different file already there (the student's own, or an earlier
    one) is saved to the backup folder first; an identical one is left alone. The project file is not touched: the Generate outputs
    step adds the OutJob to the project. A project that already lists an OutJob is left as it is (-> `listed` names it, nothing written). Raises Fixable when no project is linked. -> {file, folder, backup}."""
    prj = _linked(project)
    listed = read_prjpcb(prj)["outjobs"]
    if listed:          # the project already has an OutJob (the Generate outputs step uses it, the student may have changed it): nothing is written
        return {"file": "", "folder": str(prj.parent), "backup": "", "listed": pathlib.PurePosixPath(listed[0].replace("\\", "/")).name}
    target = prj.parent / f"{prj.stem}.OutJob"
    new = pathlib.Path(generated).read_bytes()
    backup = ""
    if target.is_file() and target.read_bytes() != new:
        backup = _backup(prj, [target])
    if not target.is_file() or backup:
        target.write_bytes(new)
    _log(project, "put-outjob", outjob=str(target), backup=backup)
    return {"file": target.name, "folder": str(prj.parent), "backup": backup}


def _project_docs(prj):
    """The project's sheets and boards that are on the disk, then the project file itself."""
    summary = read_prjpcb(prj)
    docs = [prj.parent / pathlib.Path(rel.replace("\\", "/")) for rel in summary["sheets"] + summary["pcbs"]]
    return [d for d in docs if d.is_file()] + [prj]


def unsaved_documents(prj):
    """Names of the project's documents that Altium holds open with unsaved changes (DOCSTATE, read only), [] when all are
    saved. Raises BridgeError when Altium cannot be asked. Outputs made then may not match the files on disk."""
    docs = _project_docs(prj)
    state = [l for l in run_commands([("PROJECT", str(prj))] + [("DOCSTATE", str(d)) for d in docs]) if l.startswith("docstate ")]
    if len(state) != len(docs):
        return []                                      # an answer that does not match what was asked says nothing
    return [d.name for d, l in zip(docs, state) if "modified=1" in l]


def _pcb_sha(project):
    try:
        import lineage
        pcb = lineage.linked_pcb(project)
        return lineage.sha256_file(pcb) if pcb else ""
    except Exception:       # noqa: BLE001 - no hash is no rebase
        return ""


def _rebase_board_check(project, old_sha):
    """repair_outline changed the PcbDoc (outline tracks on Mechanical 1 only): keep the board check made on the file before it valid."""
    import board_results
    board_results.rebase_check(project, old_sha)


def _outjob_close_cmds(prj, target):
    """[("REVERT", OutJob)] to send after the outputs, so Altium is not left showing the OutJob editor; [] when the student holds unsaved
    changes in that OutJob (REVERT closes without saving) or when Altium cannot be asked."""
    try:
        state = run_commands([("PROJECT", str(prj)), ("DOCSTATE", str(target))])
    except BridgeError:
        return []
    safe = any(l.startswith("docstate closed") or l.startswith("docstate open modified=0") for l in state)      # an unclear answer never closes
    return [("REVERT", str(target))] if safe and not any(l.startswith("docstate open modified=1") for l in state) else []


def run_outjob(project):
    """Run the project's OutJob (ours is added first when it has none). Before the outputs, a board whose outline layer is empty gets
    its rectangular board shape drawn on Mechanical 1 (repair_outline). Returns {outjob, added, containers, files, backup, warnings,
    outline_drawn}."""
    prj = _linked(project)
    ph = phases(3)
    ph.go("Checking the board and the OutJob before generating")
    outline_note, outline_drawn = [], False
    try:
        try:
            pcb_file = _project_pcb(project)
        except BridgeError:
            pcb_file = None                              # no PcbDoc in the project: nothing to repair
        sha_before = _pcb_sha(project) if pcb_file else ""
        fix = repair_outline(prj, pcb_file) if pcb_file else {"drawn": False, "warning": ""}
        outline_drawn = fix["drawn"]
        if fix["drawn"]:
            _rebase_board_check(project, sha_before)       # the outline is no copper: the board check made before still holds
            outline_note.append(f"The outline layer (Mechanical 1) was empty: drew the board shape {fix['box']} mm there (backup {fix['backup']}).")
        elif fix["warning"]:
            outline_note.append(fix["warning"])
    except BridgeError as exc:
        outline_note.append(f"Could not check the outline layer ({exc}); if the outline Gerber is empty, draw the board shape on Mechanical 1.")
    summary = read_prjpcb(prj)
    target, added, backup = None, False, ""
    for rel in summary["outjobs"]:
        cand = prj.parent / pathlib.Path(rel.replace("\\", "/"))
        if cand.is_file() and outjob_containers(cand):
            target = cand
            break
    unsaved = None                                       # None: not known; then nothing is marked saved below
    try:                                                 # outputs made from a project with unsaved edits do not match its files
        unsaved = unsaved_documents(prj)
    except BridgeError as exc:
        outline_note.append(f"Could not check whether Altium holds unsaved changes ({exc}).")
    if unsaved:
        outline_note.insert(0, f"Altium has unsaved changes in {', '.join(unsaved)}: the outputs may not match the saved files. "
                               "Save them in Altium (Ctrl+S) and generate the outputs again.")
    cmds = [("PROJECT", str(prj))]
    if target is None:
        target, backup, add_cmds = _new_outjob(project, prj, summary)
        cmds += add_cmds
        added = True
    boxes = outjob_containers(target)
    cmds += [("OUTJOB", str(target), medium, base, kind) for medium, base, kind in boxes]
    # making outputs changes no design, but Altium can mark the board or a sheet modified while it plots them: a document that was
    # saved before the run is marked saved again, so the next step does not report unsaved changes the student never made (E14)
    # only when the unsaved check answered: without it a document the student really left unsaved would lose Altium's prompt
    if unsaved is not None:
        cmds += [("UNMARK", str(d)) for d in _project_docs(prj) if d.name not in unsaved]
    cmds += _outjob_close_cmds(prj, target)
    t0 = time.time() - 2
    ph.go("Altium is generating the outputs (Gerber, drill, BOM, pick and place)")
    old, kept = _old_pdfs(target), ""
    if old:
        kept = _backup(prj, old)
        try:
            for f in old:
                f.unlink()
        except OSError as exc:       # open in a PDF reader: Altium could not write it either
            raise BridgeError(f"{f.name} is open in another program, so Altium cannot write it again: close it and press the button again. Nothing was changed.") from exc
    try:
        run_commands(cmds, total_timeout=600)
    except BaseException:
        for f in old:                # no new one was written: the earlier PDF is put back
            if not f.exists():
                shutil.copy2(pathlib.Path(kept) / f.name, f)
        raise
    ph.go("Reading the files Altium wrote")
    import outputs_check
    roots = jlc_upload._roots(project) or [prj.parent / "Outputs"]     # the linked folder, Altium's "Project Outputs for ..."
    files = []
    for root in roots:
        for dirpath, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d.lower() != BACKUP_DIR]
            files += [str(pathlib.Path(dirpath, n)) for n in names if pathlib.Path(dirpath, n).stat().st_mtime >= t0
                      and not outputs_check.is_side_file(n)]     # Altium's aperture macro file and reports are no outputs (E14)
    if not files:
        raise BridgeError(f"Altium ran the OutJob but wrote no files under {roots[0]}. Open the OutJob in Altium and check its containers.")
    bom_files, bom_notes = _bom_into_outputs(project, roots, files)
    files += bom_files
    real = {r for l in store.bom_lines(project) for r in (l.get("refs") or [])}
    mech_gone = []
    for f in files:             # the OutJob's Pick Place output has no designator filter: holes and keep-outs are taken out of the CSV here
        mech_gone += outjob.strip_mechanical_rows(f, real)
    if mech_gone:
        bom_notes = list(bom_notes) + [f"Left {', '.join(sorted(set(mech_gone)))} (mounting holes / keep-outs, no parts) out of Altium's pick-and-place file."]
    try:
        missing = rules_missing(project)
    except AliasError as exc:
        missing = []
        outline_note = list(outline_note) + [f"The JLC rules could not be checked: {exc}"]
    warnings = outline_note + ([f"The JLC rules ({', '.join(missing)}) are no longer in the PcbDoc; DRC and outputs ran against Altium's "
                                "defaults. Import the rules again."] if missing else [])
    drills = drill_problems(project)
    if drills:
        warnings.append(f"{len(drills)} hole(s) JLC cannot make: " + names_list(drills, 5, "; "))
    design = design_problems(project)
    if design:
        warnings.append(f"The board does not match the design ({len(design)} problem(s)): " + names_list(design, 5, " | ") + ". Fix this before ordering.")
    warnings += bom_notes                  # the least urgent: last
    import order_options
    import outputs_check
    opts = order_options.get(project)
    cpl_files = []
    if opts["assembly"]:                   # an order with assembly needs the CPL: made here from the placed board, never left to a click
        try:
            from skills import export_cpl
            cpl = export_cpl.export_cpl(project)
            home = workspace.home()
            cpl_path = pathlib.Path(cpl["file"])
            cpl_files = [str(cpl_path if cpl_path.is_absolute() else home / cpl_path)]
            warnings += cpl.get("warnings", [])
        except Exception as exc:
            warnings.append(f"The pick and place file (CPL) could not be made ({type(exc).__name__}: {exc}). Export it on the Outputs page.")
    check = outputs_check.verify(project, files, outjob=target, options=opts, extra=cpl_files)
    check["unsaved"] = unsaved
    outputs_check.save(project, check)
    warnings = list(check["warnings"]) + warnings          # what is missing comes first: it decides whether the step did its job
    warnings += _zip_again(project, check, t0)          # a manufacturing zip made before packs the old Gerbers: it is made again from these, in the same step
    _log(project, "run-outjob", outjob=str(target), added=added, files=len(files), backup=backup, rules_missing=missing,
         missing=check["missing"], empty=check["empty"], unsaved=unsaved)
    return {"outjob": str(target), "added": added, "containers": [m for m, _, _ in boxes], "files": sorted(files), "backup": backup,
            "warnings": warnings, "outline_drawn": outline_drawn, "outputs_check": check}


def _zip_again(project, check, t0):
    """The Gerber zip that exists is made again from the files just written (it would be "Out of date" and need a click otherwise),
    but only when this run's outputs are complete and fresh: the check is ok, nothing missing or empty, and the newest Gerber set
    is one this run wrote (a failed Gerber container would otherwise pack an old set as "built now"). Otherwise the zip stays
    "Out of date" with its own Make again. Returns a list of warnings (gerber_zip's own included); never raises."""
    try:
        import jlc_upload
        if not jlc_upload.zip_info(project).get("exists"):
            return []
        if store.manufacturing_block(project):          # an unrouted board or an unfinished design: the zip stays as it was, its own button says why
            return []
        if not check or not check.get("ok") or check.get("missing") or check.get("empty"):
            return ["The Gerber zip was not made again: this run's outputs are not complete. It stays out of date; generate the outputs again."]
        found = jlc_upload.find_set(project)
        if any(st.st_mtime < t0 for _, st in found["gerbers"]):
            return ["The Gerber zip was not made again: the newest Gerber set is not from this run. It stays out of date; generate the outputs again."]
        return list(jlc_upload.gerber_zip(project).get("warnings") or [])
    except Exception as exc:        # noqa: BLE001 - the outputs are written; the zip has its own button
        return [f"The Gerber zip was not made again ({exc}): press Make again on the Outputs page."]


def _is_bom(path):
    """A BOM file by its own name or folder, whatever OutJob wrote it (ours: BOM/..., a student's: Assembly/Bill of Materials-X.xlsx)."""
    import outputs_check
    return outputs_check.is_bom_path(path)       # one classifier for the BOM fallback and the outputs check


def _bom_into_outputs(project, roots, written):
    """Altium's BOM output writes nothing on a machine without Excel (the OutJob's BOM folder stayed empty, T23): when no BOM
    file came out of this run, the advisor's own JLC BOM (the one Export writes) goes into the empty BOM folder Altium made, else
    into a BOM folder beside the files this run wrote. Returns (files added, warnings); never raises: a BOM that cannot be made
    is a warning, not a reason to fail the outputs."""
    if any(_is_bom(f) for f in written):
        return [], []
    try:
        from skills import export_bom
        res = export_bom.export(project, "jlc")
        if not res.get("lines"):
            return [], ["Altium wrote no BOM and the project's BOM has no lines to export."]
        src = pathlib.Path(res["file"])
        src = src if src.is_absolute() else workspace.home() / src
        empty = [d for root in roots for d in pathlib.Path(root).rglob("*")
                 if d.is_dir() and d.name.lower() == "bom" and BACKUP_DIR not in (x.lower() for x in d.parts) and not any(d.iterdir())]
        here = pathlib.Path(os.path.commonpath([str(pathlib.Path(f).parent) for f in written])) if written else pathlib.Path(roots[0])
        if here.name.lower() in ("gerber", "nc drill", "pick place", "bom"):          # the run's own output-type folder: go up one
            here = here.parent
        dest = (empty[0] if empty else here / "BOM") / src.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        note = (f"Altium wrote no BOM, so {dest.parent.name}/{dest.name} is the advisor's JLC BOM (the one Export writes)"
                + (f"; {len(res['needs_lcsc'])} line(s) have no LCSC number ({', '.join(res['needs_lcsc'][:5])}): run Check stock"
                   if res.get("needs_lcsc") else "") + "." + (" " + res["left_out_text"] if res.get("left_out_text") else ""))
        return [str(dest)], [note]
    except Exception as exc:
        return [], [f"Altium wrote no BOM and the advisor's could not be made ({type(exc).__name__}: {exc}). Export it on the BOM page."]


def open_project(project):
    prj = _linked(project)
    run_commands([("PROJECT", str(prj))])
    return {"project_file": str(prj)}


def create(project):
    """new-project + skeleton: what the Create button and the agent's altium.create_project run."""
    res = new_project(project)
    try:
        res["skeleton"] = skeleton(project)
    except (BridgeError, AltiumReadError) as exc:
        # the project exists and is linked by now: report the skeleton as a warning, it can be redrawn alone
        res["skeleton_error"] = f"The project was created, but its title block and frames were not drawn: {exc}"
    return res


# ---------------------------------------------------------------- the project library

TEMPLATES = BRIDGE_DIR / "templates"
TEMPLATE_SYMBOL = "__ADVISOR_TEMPLATE__"                 # the dummy part each template library holds; removed after the real ones are in
TEMPLATE_FOOTPRINT = "__ADVISOR_TEMPLATE__"
LIB_INPUTS = ("bom-log.jsonl", "supply-log.jsonl")      # (and netlist/): what partlib.prepare reads

KEEPOUT_LAYER_CODE = 56
CAPS_SPEC = ["FPLIB|<PCBLIB>", "FOOTPRINT|CAPS_TEST|capability probe of the advisor (scratch library, never installed)",
             "PAD|1|0|0|0|Top Layer|1|0|0|0|0|40|40|1|",
             "PAD||200|0|0|Multi-Layer|0|125.984|0|0|0|125.984|125.984|1|",            # an unplated hole (a mounting hole)
             "PAD||400|0|0|Multi-Layer|0|40|2|120|0|120|80|1|",                        # a slotted unplated hole
             "REGION|Keep-Out Layer|0|-100|-100|100|-100|100|100|-100|100",
             "TRACK|-100|-100|100|-100|10|Keep-Out Layer", "TRACK|100|-100|100|100|10|Keep-Out Layer",
             "TRACK|100|100|-100|100|10|Keep-Out Layer", "TRACK|-100|100|-100|-100|10|Keep-Out Layer"]


def _script_hash():
    import hashlib
    h = hashlib.sha256()
    for name in SCRIPT_FILES:
        f = BRIDGE_DIR / name
        h.update(name.encode("ascii") + b"\x00" + (f.read_bytes() if f.is_file() else b"") + b"\x00")
    return h.hexdigest()[:12]


def capabilities_path():
    return stage_root().parent / "capabilities.json"


def capabilities(force=False, runner=None, cache=None):
    """What this Altium and this script can do with the mechanical footprints (holes, keep-outs), found out by a probe, not assumed:
    a scratch PcbLib with one footprint holding a Keep-Out layer region and tracks, an unplated hole and a slotted hole is made by the
    existing FPBATCH, saved, and read back with read_pcblib. Cached per script hash in `cache` (default: next to the staged scripts):
    the probe runs once for a script version, `force` runs it again.
    Returns {"pas_hash", "checked_at", "keepout_layer": bool, "npth": bool, "slot": None (the reader does not tell a slot: look in
    Altium), "problems": [str], "cached": bool}. A keepout_layer of False means the Keep-Out layer name did not take: the caller
    keeps the keep-out in the placer / router / pour only (Python side) and says so. Raises BridgeError when Altium cannot be run."""
    import tempfile
    cache = pathlib.Path(cache) if cache else capabilities_path()
    h = _script_hash()
    if not force:
        try:
            got = json.loads(cache.read_text(encoding="utf-8"))
            if got.get("pas_hash") == h:
                return dict(got, cached=True)
        except (OSError, ValueError):
            pass
    run = runner or run_commands
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="advisor-caps-"))
    problems = []
    try:
        lib = tmp / "caps.PcbLib"
        shutil.copyfile(TEMPLATES / "Template.PcbLib", lib)
        spec = tmp / "caps_spec.txt"
        _write_ansi(spec, "\r\n".join(CAPS_SPEC).replace("<PCBLIB>", str(lib)) + "\r\n")
        # REVERT closes the scratch library again: left open it stays the active document in Altium, and its file is deleted below
        # (live 21/12: "caps.PcbLib *" in front after Build library)
        run([("FPBATCH", str(lib), str(spec)), ("SAVELIB", str(lib), "PcbLib"), ("REVERT", str(lib))], stall_timeout=120, total_timeout=300)
        fp = next((f for f in read_pcblib(lib)["footprints"] if f["name"] == "CAPS_TEST"), None)
        if fp is None:
            problems.append("the probe footprint is not in the scratch library")
            keepout = npth = False
        else:
            keepout = fp.get("layers", {}).get(KEEPOUT_LAYER_CODE, 0) >= 5
            npth = any(p.get("hole", 0) > 0 and p.get("plated") is False for p in fp["pads"])
            if not keepout:
                problems.append("objects on 'Keep-Out Layer' did not arrive on the keep-out layer")
            if not npth:
                problems.append("an unplated hole did not arrive unplated")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    res = {"pas_hash": h, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "keepout_layer": keepout, "npth": npth, "slot": None,
           "problems": problems}
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(res, indent=1), encoding="utf-8")
    except OSError:
        pass
    return dict(res, cached=False)


def _capabilities_notice(project):
    """A line for the library build when the project holds holes / keep-outs (or a radio module's antenna keep-out) and the probe found
    that Altium does not keep them; "" otherwise. A probe that cannot run is a line too: never assumed fine."""
    try:
        needs = bool(partlib_mech.mech_specs(project)) or any((e or {}).get("rf", {}).get("keepout_box")
                                                              for e in store.library_manifest(project).values())
    except Exception:                       # noqa: BLE001
        needs = False
    if not needs:
        return ""
    try:
        caps = capabilities()
    except (BridgeError, AltiumReadError, OSError) as exc:
        return f"Could not check that Altium keeps keep-out and unplated-hole objects in a footprint ({exc}): look at them in the PcbLib."
    return keepout_notice(caps)


def keepout_notice(caps):
    """What the keep-outs protect, said exactly, from a capabilities() answer: "" when Altium keeps them. When the Keep-Out layer did not
    take, they are not objects of the PcbLib / PcbDoc: this program's placer, router and ground pour still keep the confirmed
    keep-out rectangles and a radio module's antenna area clear (they are passed to them directly); Altium's own checks, its
    autorouter and anything the student draws or moves by hand are not stopped."""
    out = []
    if not caps.get("keepout_layer", True):
        out.append("Altium did not keep objects on the Keep-Out layer in a footprint, so the keep-outs (confirmed constraints, a radio "
                   "module's antenna area) are not objects of the library or the board. Protected: this program's placer, router and "
                   "ground pour keep those rectangles clear (checked after the route). Not protected: Altium's own design rule check, "
                   "its autorouter, and anything moved or routed by hand. Look at the PcbLib.")
    if not caps.get("npth", True):
        out.append("Altium did not keep an unplated mounting hole unplated in a footprint: look at the holes in the PcbLib.")
    if not out and caps.get("problems"):
        out.append("Altium did not keep these in a footprint (" + "; ".join(caps["problems"]) + "). Look at the PcbLib.")
    return " ".join(out)


def capabilities_cached():
    """The saved capabilities() answer for this script version, or None (never runs Altium)."""
    try:
        got = json.loads(capabilities_path().read_text(encoding="utf-8"))
        return got if got.get("pas_hash") == _script_hash() else None
    except (OSError, ValueError):
        return None


def _rotate_box(box, rot, bottom, x, y):
    """A footprint-frame box [x0, y0, x1, y1] on a component at (x, y) turned `rot` degrees counter-clockwise (mirrored in x when it is
    on the bottom layer), as a board-frame box."""
    import math
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = []
    for px, py in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])):
        px = -px if bottom else px
        pts.append((x + px * c - py * s, y + px * s + py * c))
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return [round(min(xs), 3), round(min(ys), 3), round(max(xs), 3), round(max(ys), 3)]


def npth_keepouts(doc, gap=0.2):
    """[[x0, y0, x1, y1]] mm: a square around every unplated hole of the board (vendor footprints' pegs too), `gap` from its wall."""
    out = []
    for p in (doc or {}).get("pads", []):
        if (p.get("hole_mm") or 0) > 0 and p.get("plated") is False:
            r = p["hole_mm"] / 2 + gap
            out.append([round(p["x_mm"] - r, 4), round(p["y_mm"] - r, 4), round(p["x_mm"] + r, 4), round(p["y_mm"] + r, 4)])
    return out


def python_keepouts(project, doc, outline):
    """[[x0, y0, x1, y1]] mm: the keep-out areas this program holds itself, as obstacles for the router and the pour whatever Altium
    keeps: the student's CONFIRMED keep-out constraints (board mm from the outline) and the antenna keep-out of every radio module on
    the board (library manifest `rf.keepout_box`, placed with the component's position, rotation and side)."""
    import constraints
    rects = []
    try:
        items = constraints.confirmed(store.load_idea(project))
        if items:
            plan = constraints.plan_for_board(items, outline, *constraints.known_refs(project), size=_board_size(project))
            rects += [k["rect"] for k in plan["keepouts"]]
    except Exception:                       # noqa: BLE001 - a constraint that cannot be read is a missing protection, said by the notice
        pass
    try:
        man = store.library_manifest(project)
        by_ref = {r: l["key"] for l in store.bom_lines(project) for r in (l.get("refs") or [])}
        for c in doc.get("components", []):
            box = ((man.get(by_ref.get(c.get("ref"))) or {}).get("rf") or {}).get("keepout_box")
            if box:
                rects.append(_rotate_box(box, float(c.get("rotation") or 0), str(c.get("layer") or "").lower().startswith("bottom"),
                                         c["x_mm"], c["y_mm"]))
    except Exception:                       # noqa: BLE001
        pass
    try:            # a radio module the library did not mark (found by its antenna pin or its U.FL connector): the antenna strip of its footprint
        rects += _derived_rf_keepouts(project, doc, {r for r in by_ref if ((man.get(by_ref[r]) or {}).get("rf") or {}).get("keepout_box")})
    except Exception:                       # noqa: BLE001
        pass
    return rects


def _derived_rf_keepouts(project, doc, done=()):
    """Board boxes of the antenna keep-outs layout.rf_rules finds for the placed components (refs in `done` already have one)."""
    from altium import layout
    fps = {f["name"]: f for f in read_pcblib(library_paths(project)["pcblib"])["footprints"]}
    boxes = layout.rf_rules(_netlist_parts(project), fps)["keepouts"]
    return [_rotate_box(boxes[c["ref"]], float(c.get("rotation") or 0), str(c.get("layer") or "").lower().startswith("bottom"),
                        c["x_mm"], c["y_mm"]) for c in doc.get("components", []) if c.get("ref") in boxes and c["ref"] not in done]


def library_paths(project):
    """Where the project's Altium library goes: <altium project folder>/Library/<Project>-Lib.*"""
    prj = _linked(project)
    name = f"{_file_name(prj.stem, 'Project')}-Lib"
    folder = prj.parent / "Library"
    return {"prj": prj, "name": name, "folder": folder, "schlib": folder / f"{name}.SchLib",
            "pcblib": folder / f"{name}.PcbLib", "libpkg": folder / f"{name}.LibPkg", "d3": folder / "3D",
            "intlib": folder / f"Project Outputs for {name}" / f"{name}.IntLib"}


def library_stale(project):
    """True when library/build is missing, was made by other converter code, or is older than the BOM, a netlist sheet or
    a vendor zip (one in Sources, or a Downloads zip carrying a BOM line's MPN), or a stock check changed a line's LCSC code."""
    lib = partlib.library_dir(project)
    man = lib / "manifest.json"
    if not man.is_file() or not (lib / "build" / "parts.json").is_file():
        return True
    try:
        if (lib / "converter.txt").read_text(encoding="utf-8").strip() != partlib.converter_fingerprint():
            return True
    except OSError:
        return True
    try:                                    # the holes / keep-outs of the confirmed constraints are part of the library
        if (lib / "mech.sig").read_text(encoding="utf-8").strip() != partlib_mech.mech_signature(project):
            return True
    except OSError:
        if partlib_mech.mech_specs(project):
            return True
    pd = store.pdir(project)
    inputs = [pd / n for n in LIB_INPUTS] + (sorted((pd / "netlist").rglob("*")) if (pd / "netlist").is_dir() else [])
    since = man.stat().st_mtime
    if partlib.vendor_zip_newer(project, since):
        return True
    newer = [f for f in inputs if f.is_file() and f.stat().st_mtime > since]
    if any(f.name != "supply-log.jsonl" for f in newer):
        return True
    if not newer:
        return False
    return partlib_order.supply_codes_changed(project)      # a stock check is stale only when it changed a line's LCSC code


def _spec_lines(path):
    try:
        return pathlib.Path(path).read_text(encoding="cp1252", errors="replace").splitlines()
    except OSError:
        return []


def spec_symbols(path):
    """{symbol: [(pin number, name, type)]} of a symbols_spec.txt"""
    out, cur = {}, None
    for ln in _spec_lines(path):
        f = ln.split("|")
        if f[0] == "SYMBOL":
            cur = out.setdefault(f[1], [])
        elif f[0] == "PIN" and cur is not None:
            cur.append((f[1], f[2], f[3].replace("eElectric", "")))
    return out


def spec_footprints(path):
    """{footprint: pad count} of a footprints_spec.txt"""
    out, cur = {}, None
    for ln in _spec_lines(path):
        f = ln.split("|")
        if f[0] == "FOOTPRINT":
            cur = f[1]
            out[cur] = 0
        elif f[0] == "PAD" and cur is not None:
            out[cur] += 1
    return out


def check_ansi(lp, build):
    """Refuse, with the offending text, what Altium would receive as '?'. A path goes to Altium inside the request, which
    is plain ASCII; the spec files are read as Windows ANSI (cp1252), so a Hebrew name or a Chinese description cannot go in."""
    bad = []
    for label, path in (("the Altium project path", lp["prj"]), ("the library folder", lp["folder"])):
        if not str(path).isascii():
            bad.append(f"{label} {path} has letters outside plain ASCII")
    for name, enc in (("symbols_spec.txt", "cp1252"), ("footprints_spec.txt", "cp1252"), ("links.txt", "utf-8"), ("props.txt", "utf-8")):
        f = build / name
        if not f.is_file():
            continue
        try:
            text = f.read_bytes().decode(enc)
            text.encode("cp1252")
        except UnicodeError as exc:
            bad.append(f"{name} has text that is not Windows (cp1252) text: {str(exc)[:80]}")
    try:
        parts = json.loads((build / "parts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        parts = {}
    texts = [(f"parameter {k} of {n}", str(v)) for n, s in parts.get("symbols", {}).items() for k, v in s.get("params", {}).items()]
    texts += [("footprint name", n) for n in parts.get("footprints", {})] + [("symbol name", n) for n in parts.get("symbols", {})]
    for label, text in texts:
        try:
            text.encode("cp1252")
        except UnicodeEncodeError as exc:
            bad.append(f"{label} has {exc.object[exc.start]!r}: {text[:60]!r}")
    if bad:
        raise BridgeError("Altium's library scripts can only read Windows (cp1252) text and an ASCII path, so I did not "
                          "build: " + "; ".join(bad[:6]) + ". Rename it, or move the Altium project to a plain-letter folder.")


def _write_ansi(path, text):
    pathlib.Path(path).write_bytes(text.encode("cp1252", "replace"))


def library_files(project, lp):
    """Write the spec files Altium reads (real paths in; single backslashes) into library/build/altium/.
    Returns (paths, expected) where expected describes what the finished library must hold."""
    lib = partlib.library_dir(project)
    build = lib / "build"
    out = build / "altium"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    parts = json.loads((build / "parts.json").read_text(encoding="utf-8"))
    sym_spec = (build / "symbols_spec.txt").read_text(encoding="cp1252", errors="replace")
    fp_spec = (build / "footprints_spec.txt").read_text(encoding="cp1252", errors="replace")
    _write_ansi(out / "symbols_spec.txt", sym_spec.replace("<SCHLIB>", str(lp["schlib"])))
    _write_ansi(out / "footprints_spec.txt", fp_spec.replace("<PCBLIB>", str(lp["pcblib"])))
    _write_ansi(out / "links.txt", (build / "links.txt").read_text(encoding="utf-8"))
    _write_ansi(out / "props.txt", (build / "props.txt").read_text(encoding="utf-8"))
    params = [f"{n}|{k}|{v}" for n, s in parts["symbols"].items() for k, v in s.get("params", {}).items() if str(v).strip()]
    _write_ansi(out / "params.txt", "\r\n".join(params) + "\r\n")
    links = dict(ln.split("=", 1) for ln in (build / "links.txt").read_text(encoding="utf-8").splitlines() if "=" in ln)
    props = dict(ln.split("=", 1) for ln in (build / "props.txt").read_text(encoding="utf-8").splitlines() if "=" in ln)
    lp["d3"].mkdir(parents=True, exist_ok=True)
    attach = [f"LIB|{lp['pcblib']}"]
    bodies = {}
    for fpn, info in parts["footprints"].items():
        steps = [lib / s for s in info.get("steps", []) if (lib / s).is_file()]
        if not steps or info.get("errors"):         # a footprint in error is not in the spec: no body to attach to it
            continue
        dest = lp["d3"] / f"{_file_name(fpn, 'model')}.step"
        shutil.copyfile(steps[0], dest)
        m = info.get("model") or {}
        seat = m.get("seat", 0 if info.get("tht") else 1)
        attach.append("FP|" + "|".join(str(v) for v in (fpn, dest, m.get("rx", 0), m.get("ry", 0), m.get("rz", 0),
                                                        m.get("dx", 0), m.get("dy", 0), seat)))
        bodies[fpn] = dest.name
    _write_ansi(out / "attach3d.txt", "\r\n".join(attach) + "\r\n")
    _write_ansi(out / "hide.txt", "".join(f"{n}=1\r\n" for n, s in parts["symbols"].items() if s.get("hide_pin_names")))
    pins = spec_symbols(out / "symbols_spec.txt")
    expected = {"symbols": {n: {"pins": pins.get(n, []), "footprint": links.get(n, ""), "props": props.get(n, "|").split("|", 1),
                                "hide": bool(s.get("hide_pin_names")), "params": s.get("params", {})}
                            for n, s in parts["symbols"].items()},
                "footprints": spec_footprints(out / "footprints_spec.txt"), "bodies": bodies}
    return {k: out / v for k, v in (("symbols", "symbols_spec.txt"), ("footprints", "footprints_spec.txt"), ("links", "links.txt"),
                                    ("props", "props.txt"), ("params", "params.txt"), ("attach", "attach3d.txt"),
                                    ("hide", "hide.txt"))}, expected


def write_libpkg(lp):
    text = ("[Design]\r\nVersion=1.0\r\nOutputPath=\r\n\r\n"
            f"[Document1]\r\nDocumentPath={lp['schlib'].name}\r\n\r\n[Document2]\r\nDocumentPath={lp['pcblib'].name}\r\n")
    lp["libpkg"].write_bytes(text.encode("ascii"))


def verify_library_files(lp, expected):
    """Read the SchLib and PcbLib back. Returns (problems [str], per-symbol problems {symbol: [str]},
    per-footprint problems, counts)."""
    problems, per_symbol, per_fp = [], {}, {}
    sch, pcb = read_schlib(lp["schlib"]), read_pcblib(lp["pcblib"])
    syms = {s["name"]: s for s in sch["symbols"]}
    fps = {f["name"]: f for f in pcb["footprints"]}

    def sym_bad(name, msg):
        per_symbol.setdefault(name, []).append(msg)

    def fp_bad(name, msg):
        per_fp.setdefault(name, []).append(msg)
    for extra in sorted(set(syms) - set(expected["symbols"])):
        problems.append(f"the SchLib holds a symbol that is not ours: {extra}")
    for extra in sorted(set(fps) - set(expected["footprints"])):
        problems.append(f"the PcbLib holds a footprint that is not ours: {extra}")
    for name, want in expected["symbols"].items():
        got = syms.get(name)
        if got is None:
            sym_bad(name, "not in the SchLib")
            continue
        pins = [(p["number"], p["name"], p["electrical"]) for p in got["pins"]]
        if sorted(pins) != sorted(want["pins"]):
            sym_bad(name, f"pins differ: {len(pins)} in the library, {len(want['pins'])} in the spec")
        if want["hide"] and any(p["show_name"] for p in got["pins"]):
            sym_bad(name, "pin names are still shown on a 2-pin part" if len(want["pins"]) == 2
                    else "pin names are still shown although they do not fit in the symbol body")
        prefix, comment = (want["props"] + ["", ""])[:2]
        if got["designator"] != f"{prefix}?":
            sym_bad(name, f"designator {got['designator']!r}, expected {prefix}?")
        if got["comment"] != comment:
            sym_bad(name, f"comment {got['comment']!r}, expected {comment!r}")
        for k, v in want["params"].items():
            if str(v).strip() and got["params"].get(k) != str(v).strip():
                sym_bad(name, f"parameter {k} is {got['params'].get(k)!r}, expected {v!r}")
        if got["footprints"] != [want["footprint"]]:
            sym_bad(name, f"footprint link {got['footprints']}, expected {want['footprint']}")
        elif want["footprint"] not in fps:
            sym_bad(name, f"linked footprint {want['footprint']} is not in the PcbLib")
        if got["pinned_paths"]:
            sym_bad(name, "the footprint link is pinned to a file path")
    for name, pads in expected["footprints"].items():
        got = fps.get(name)
        if got is None:
            fp_bad(name, "not in the PcbLib")
            continue
        if len(got["pads"]) != pads:
            fp_bad(name, f"{len(got['pads'])} pads in the library, {pads} in the spec")
        if any(pad["layer"] == 0 for pad in got["pads"]):
            fp_bad(name, "a pad is on no layer")
        want_bodies = 1 if name in expected["bodies"] else 0
        if len(got["bodies"]) != want_bodies:
            fp_bad(name, f"{len(got['bodies'])} 3D bodies, expected {want_bodies}")
    counts = {"symbols": len(syms), "footprints": len(fps), "pads": sum(len(f["pads"]) for f in fps.values()),
              "bodies": sum(len(f["bodies"]) for f in fps.values()), "models": len(pcb["models"])}
    return problems, per_symbol, per_fp, counts


def _mark_built(project, expected, per_symbol, per_fp, ok_intlib):
    """Write `built` (and `built_issues`) on every line of library/manifest.json; returns {line: bool}."""
    path = partlib.library_dir(project) / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    res = {}
    for key, e in manifest.items():
        sym, fp = e.get("symbol"), e.get("footprint")
        issues = []
        if not sym:
            issues.append("no symbol was made for this line")
        else:
            issues += per_symbol.get(sym, []) + per_fp.get(fp, [])
            if sym not in expected["symbols"]:
                issues.append("not part of this build")
            if not ok_intlib:
                issues.append("the IntLib was not compiled and installed")
        e["built"] = not issues
        if issues:
            e["built_issues"] = issues
        else:
            e.pop("built_issues", None)
        res[key] = e["built"]
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return res


def _check_unlocked(files):
    """Refuse up front when a library file cannot be opened for writing (Altium still holds it): saying so now beats
    a script that stalls for minutes on it."""
    for f in files:
        if pathlib.Path(f).is_file():
            try:
                with open(f, "r+b"):
                    pass
            except OSError as exc:
                raise BridgeError(f"{f} is locked ({exc.strerror or exc}): Altium still has the library open or installed. "
                                  "Close the library project in Altium (or restart Altium) and build again.") from exc


def _mark_failed(project, reason):
    """Every line of the manifest becomes built: false after a build that did not finish (a stale true would lie)."""
    path = partlib.library_dir(project) / "manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for e in manifest.values():
        if isinstance(e, dict):
            e["built"] = False
            e["built_issues"] = [reason]
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _restore_library(project, lp, backup):
    """After a failed build: put the previous SchLib, PcbLib, LibPkg, IntLib and 3D models back from the backup and install
    the old IntLib again. Without a backup (a first build) the half-made files are removed. Returns a sentence for the error."""
    try:
        run_commands([("LIBCLOSE", str(lp["libpkg"]), str(lp["schlib"]), str(lp["pcblib"]), str(lp["intlib"]))])
    except BridgeError:
        pass
    failed = []            # B1(d): every file that could not be put back, with the system's own error (WinError 1224 and the like)
    try:
        for step in (lp["d3"].glob("*.step") if lp["d3"].is_dir() else []):
            try:
                step.unlink()
            except OSError as exc:
                failed.append(f"{step.name}: {exc}")
        if not backup:
            for k in ("schlib", "pcblib", "libpkg", "intlib"):
                try:
                    lp[k].unlink(missing_ok=True)
                except OSError as exc:
                    failed.append(f"{lp[k].name}: {exc}")
            if failed:
                _log(project, "build-library", restore_failed=failed)
                return "There was no earlier library; these half-made files could NOT be removed: " + "; ".join(failed) + "."
            return "There was no earlier library, so the half-made files were removed."
        for f in pathlib.Path(backup).iterdir():
            dest = {".schlib": lp["schlib"], ".pcblib": lp["pcblib"], ".libpkg": lp["libpkg"], ".intlib": lp["intlib"]}.get(f.suffix.lower())
            if f.suffix.lower() == ".step":
                dest = lp["d3"] / f.name
            if dest is not None:
                try:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)
                except OSError as exc:
                    failed.append(f"{dest.name}: {exc}")
    except OSError as exc:
        failed.append(str(exc))
    if failed:
        _log(project, "build-library", restore_failed=failed, backup=str(backup))
        return "The earlier library could NOT be fully put back: " + "; ".join(failed) + f". Close the library in Altium; the earlier files are in {backup}."
    if (pathlib.Path(backup) / lp["intlib"].name).is_file():
        try:
            run_commands([("INSTALL", str(lp["intlib"]))])
            return "The earlier library was put back and installed again."
        except (BridgeError, AltiumReadError) as exc:
            return f"The earlier library files were put back but its IntLib is NOT installed in Altium ({exc})."
    return "The earlier library files were put back."


def _create_libraries(project, lp, release=False):
    """Steps 1 and 2 of build_library; safe to run again (every run starts from the templates).
    release=True: the IntLib is a library of the open Altium project, so it is taken out of that project first (Altium holds a
    project library open and cannot write the file again: "Could not create integrated library").
    Returns (expected, per-symbol problems, per-footprint problems, other problems, counts)."""
    # 1. nothing of the old library may stay open or installed in Altium; then the files are ours to replace
    lp["folder"].mkdir(parents=True, exist_ok=True)
    close = [("LIBCLOSE", str(lp["libpkg"]), str(lp["schlib"]), str(lp["pcblib"]), str(lp["intlib"]))]
    run_commands(([("LIBRELEASE", str(lp["prj"]), str(lp["intlib"]))] if release else []) + close)
    _check_unlocked([lp["intlib"], lp["schlib"], lp["pcblib"], lp["libpkg"]])
    for old_step in (lp["d3"].glob("*.step") if lp["d3"].is_dir() else []):
        old_step.unlink()
    shutil.copyfile(TEMPLATES / "Template.SchLib", lp["schlib"])
    shutil.copyfile(TEMPLATES / "Template.PcbLib", lp["pcblib"])
    files, expected = library_files(project, lp)
    write_libpkg(lp)
    # 2. footprints, symbols, links, properties, pin names, 3D bodies; then read the two files back
    cmds = [("FPBATCH", str(lp["pcblib"]), str(files["footprints"])),
            ("FPREMOVE", str(lp["pcblib"]), TEMPLATE_FOOTPRINT), ("SAVELIB", str(lp["pcblib"]), "PcbLib"),
            ("SYMBATCH", str(lp["schlib"]), str(files["symbols"])),
            ("SYMREMOVE", str(lp["schlib"]), TEMPLATE_SYMBOL),
            ("SYMLINK", str(lp["schlib"]), str(files["links"])),
            ("SYMPROPS", str(lp["schlib"]), str(files["props"])),
            ("SYMPARAMS", str(lp["schlib"]), str(files["params"])),
            ("HIDEPINS", str(lp["schlib"]), str(files["hide"])), ("SAVELIB", str(lp["schlib"]), "SchLib")]
    if expected["bodies"]:
        cmds.append(("ATTACH3D", str(files["attach"])))
    run_commands(cmds, stall_timeout=120, total_timeout=900)
    return (expected, *verify_library_files(lp, expected))


def build_library(project, fetch=True):
    """Build the project's Altium library from library/build and install the IntLib. Returns the result dict."""
    lp = library_paths(project)
    prj = lp["prj"]
    prepared = False
    need_prep = bool(library_stale(project) or partlib_order.params_stale(project))      # an order-only swap leaves Altium's parameters old
    steps, done_steps = (4 if need_prep else 3), 0           # the "Step n of N" lines of the page: N is true for this build
    if need_prep:
        done_steps = 1
        report_progress(progress.make(f"Step 1 of {steps}: preparing the parts (downloading models when they are needed)", phase=1, phases=steps))
        partlib.prepare(project, fetch=fetch)
        prepared = True
    build = partlib.library_dir(project) / "build"
    check_ansi(lp, build)
    syms, _fps = spec_symbols(build / "symbols_spec.txt"), spec_footprints(build / "footprints_spec.txt")
    if not syms or not (build / "parts.json").is_file():
        raise BridgeError("The library data has no symbols to build. Prepare the part library first and fix its issues.")
    old = [lp[k] for k in ("schlib", "pcblib", "libpkg", "intlib")] + (sorted(lp["d3"].glob("*.step")) if lp["d3"].is_dir() else [])
    try:
        release = lp["intlib"].is_file() and prj.is_file() and intlib_in_project(prj, lp["intlib"])
    except (AltiumReadError, OSError, ValueError):
        release = False
    backup = _backup(prj, old)
    t0 = time.time() - 2
    marked = False
    try:
        for attempt in (1, 2):         # Altium sometimes stops in the middle of a batch; a rebuild from the templates is safe
            try:
                report_progress(progress.make(f"Step {done_steps + 1} of {steps}: making {len(syms)} symbols and footprints in Altium", phase=done_steps + 1, phases=steps))
                expected, problems, per_symbol, per_fp, counts = _create_libraries(project, lp, release)
                break
            except BridgeError as exc:
                if attempt == 2 or "stopped in the middle" not in str(exc):
                    raise
                _log(project, "build-library", retry=str(exc))
        if problems or per_symbol or per_fp:
            _mark_built(project, expected, per_symbol, per_fp, False)
            marked = True
            detail = problems + [f"{n}: {'; '.join(m)}" for n, m in {**per_symbol, **per_fp}.items()]
            raise BridgeError("The library was built but the files read back wrong, so it was not compiled: "
                              + " | ".join(detail[:8]))
        # 3. compile and install; then the IntLib file and Altium's list of installed libraries are checked. The first compile
        #    of a new project's library once stopped on an Altium error box (Blinker 555, 15/11) and the same build passed when
        #    run again; compiling only reads the saved libraries, so it is run once more
        report_progress(progress.make(f"Step {done_steps + 2} of {steps}: compiling the IntLib and installing it in Altium", phase=done_steps + 2, phases=steps))
        for attempt in (1, 2):
            try:
                log = run_commands([("COMPILE", str(lp["libpkg"]), str(lp["intlib"])), ("CHECKINST", str(lp["intlib"]))],
                                   stall_timeout=180, total_timeout=900)
                break
            except BridgeError as exc:
                if attempt == 2 or "stopped in the middle" not in str(exc):
                    if "[TMessageForm]" in str(exc):
                        raise BridgeError("Altium showed an error box while compiling the library (its text is not readable from "
                                          f"here; seen before: it could not write {lp['intlib'].name} because something still holds that "
                                          "file open). The box was closed. Close the library in Altium (Projects and Libraries panels) "
                                          "and build again. " + str(exc)) from exc
                    raise
                _log(project, "build-library", retry=f"compile: {exc}")
    except (BridgeError, AltiumReadError, OSError) as exc:
        if not marked:
            _mark_failed(project, f"the build did not finish: {exc}")
        note = _restore_library(project, lp, backup)
        if release:            # never leave the project without its library
            if add_intlib_to_project(prj, lp["intlib"], force=True):
                note += f" {lp['intlib'].name} is a library of {prj.name} again."
            else:
                note += f" {lp['intlib'].name} could NOT be added back to {prj.name}: add it in Altium (Projects panel, Add Existing to Project)."
        _log(project, "build-library", error=str(exc), backup=backup, restored=note)
        raise BridgeError(_then(str(exc), note)) from exc
    report_progress(progress.make(f"Step {done_steps + 3} of {steps}: checking the library and adding it to the Altium project", phase=done_steps + 3, phases=steps))
    installed = any(ln.startswith("INSTALLED yes") for ln in log)
    intlib = lp["intlib"]
    fresh = intlib.is_file() and intlib.stat().st_size > 0 and intlib.stat().st_mtime >= t0
    issues = []
    if not fresh:
        issues.append(f"The IntLib {intlib} was not written by this build (an installed library can stay locked; "
                      "restart Altium and build again).")
    if not installed:
        issues.append("Altium does not list the IntLib as installed.")
    caps_notice = _capabilities_notice(project)
    notices = take_preflight_notes(project) + ([caps_notice] if caps_notice else []) + [f"Another installed library had the same name and was removed from Altium's installed list: "
               f"{ln[len(SAME_NAME):].strip()} (Altium matches libraries by file name)."
               for ln in log if ln.startswith(SAME_NAME)]
    # the installed list is not what the schematic ECO reads: the IntLib must be a library of the Altium project itself
    in_project = add_intlib_to_project(prj, intlib, force=release) if (fresh or release) else False
    if not in_project:
        issues.append(f"The project library is not part of {prj.name}: the ECO will say Footprint Not Found. "
                      f"Add {intlib} to the project in Altium (Projects panel, right-click the project, Add Existing to Project) and save it.")
    built = _mark_built(project, expected, {}, {}, fresh and installed)
    if fresh and installed:
        partlib_order.clear_params_stale(project)
    res = {"schlib": str(lp["schlib"]), "pcblib": str(lp["pcblib"]), "libpkg": str(lp["libpkg"]), "intlib": str(intlib),
           "folder_3d": str(lp["d3"]), "counts": counts, "intlib_fresh": fresh, "installed": installed,
           "in_project": in_project,
           "built": sum(built.values()), "lines": len(built), "prepared": prepared, "backup": backup, "issues": issues,
           "notices": notices}
    _log(project, "build-library", **res)
    if issues:
        raise BridgeError(" ".join(issues))
    return res


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="op", required=True)
    sub.add_parser("status")
    for op in ("new-project", "add-pcb", "open", "import-rules", "run-outjob", "build-library"):
        sub.add_parser(op).add_argument("project")
    p = sub.add_parser("add-sheet")
    p.add_argument("project")
    p.add_argument("name")
    p = sub.add_parser("draw-schematic")
    p.add_argument("project")
    p.add_argument("sheet", nargs="?")
    p.add_argument("--replace", action="store_true")
    p = sub.add_parser("skeleton")
    p.add_argument("project")
    p.add_argument("sheet", nargs="?")
    a = ap.parse_args(argv)
    try:
        if a.op == "status":
            res = status()
        elif a.op == "new-project":
            res = create(a.project)
        elif a.op == "add-sheet":
            res = add_sheet(a.project, a.name)
        elif a.op == "add-pcb":
            res = add_pcb(a.project)
        elif a.op == "skeleton":
            res = skeleton(a.project, a.sheet)
        elif a.op == "draw-schematic":
            res = draw_schematic(a.project, a.sheet, a.replace)
        elif a.op == "import-rules":
            res = import_rules(a.project)
        elif a.op == "run-outjob":
            blocked = store.manufacturing_block(a.project)           # the design's refusal and the board's (unrouted nets); pins only warn
            if blocked:
                print(f"Error: {blocked}", file=sys.stderr)
                return 1
            res = run_outjob(a.project)
        elif a.op == "build-library":
            res = build_library(a.project)
        else:
            res = open_project(a.project)
    except (BridgeError, AltiumReadError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
