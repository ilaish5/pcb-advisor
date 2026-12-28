"""Give the foreground back when Altium takes it while running our command.

Starting X2.EXE with -RScriptingSystem / -REditScript brings the running Altium to the front about 2 s later, and what the student was
typing elsewhere then lands in Altium, where single letters are shortcuts. It cannot be prevented from outside, so a watcher started
with each launch gives the window that was in front the foreground back once Altium has taken it. It leaves things alone when Altium
was in front already, is not running yet (it should come up), or the student moves to another program meanwhile.

Ported from altium-mcp (MIT), server/foreground_guard.py and server/main.py _bring_to_front, commit c0f86da.
"""
from __future__ import annotations

import sys
import threading
import time

GIVE_BACK, WAIT, STOP = "give_back", "wait", "stop"


class Decider:
    """What to do on each look at the foreground window's process."""

    def __init__(self, previous_pid, altium_pids, max_give_backs=3):
        self.previous_pid = previous_pid
        self.altium_pids = set(altium_pids)
        self.max_give_backs = max_give_backs
        self.given_back = 0
        self.active = bool(previous_pid) and bool(self.altium_pids) and previous_pid not in self.altium_pids

    def step(self, front_pid):
        if not self.active:
            return STOP
        if not front_pid or front_pid == self.previous_pid:
            return WAIT
        if front_pid in self.altium_pids:
            if self.given_back >= self.max_give_backs:
                return STOP
            self.given_back += 1
            return GIVE_BACK
        return STOP        # the student went to another program


class Guard:
    """Watch the foreground for one launch. Ends by itself: `linger` seconds after a give-back, or after `timeout`."""

    def __init__(self, front, pid_of, altium_pids, give_back, timeout=30.0, linger=1.0, poll=0.02):
        self._front, self._pid_of, self._altium_pids, self._give_back = front, pid_of, altium_pids, give_back
        self.timeout, self.linger, self.poll = timeout, linger, poll
        self.previous, self.decider, self.thread, self.given_back = 0, None, None, 0
        self._end, self._stopped = 0.0, threading.Event()

    def stop(self, grace=0.0):
        """End the watch now, or after `grace` seconds more."""
        if grace <= 0:
            self._stopped.set()
        else:
            self._end = min(self._end, time.monotonic() + grace)

    def start(self):
        try:
            self.previous = self._front() or 0
            self.decider = Decider(self._pid_of(self.previous) if self.previous else 0, self._altium_pids() or set())
        except Exception:       # noqa: BLE001 - a guard that cannot start changes nothing
            return self
        if self.decider.active:
            self._end = time.monotonic() + self.timeout
            self.thread = threading.Thread(target=self._run, name="foreground-guard", daemon=True)
            self.thread.start()
        return self

    def join(self, timeout=None):
        if self.thread is not None:
            self.thread.join(timeout)

    def _run(self):
        while time.monotonic() < self._end and not self._stopped.is_set():
            try:
                action = self.decider.step(self._pid_of(self._front() or 0))
            except Exception:       # noqa: BLE001
                action = WAIT
            if action == STOP or self._stopped.is_set():
                break
            if action == GIVE_BACK:
                try:
                    self._give_back(self.previous)
                    self.given_back += 1
                except Exception:       # noqa: BLE001
                    pass
                self._end = min(self._end, time.monotonic() + self.linger)
            time.sleep(self.poll)


def _win32():
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
    for f in (user32.SetForegroundWindow, user32.BringWindowToTop):
        f.argtypes = [wintypes.HWND]

    def thread_pid(hwnd):
        pid = wintypes.DWORD()
        thread = user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)) if hwnd else 0
        return thread, pid.value

    def bring(hwnd):
        # Windows refuses SetForegroundWindow from a background process; attached to the foreground thread it goes through, with no
        # synthetic key press (which would land in the program the student is typing in)
        this, front = kernel32.GetCurrentThreadId(), user32.GetForegroundWindow()
        other = thread_pid(front)[0]
        attached = bool(other) and other != this and bool(user32.AttachThreadInput(this, other, True))
        try:
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(this, other, False)

    return (lambda: user32.GetForegroundWindow() or 0), (lambda hwnd: thread_pid(hwnd)[1]), bring


_current = None         # one guard at a time: an older launch's guard would pull the window back after the step it guarded is over


def stop(grace=0.0):
    """End the guard of the last launch, if any (see Guard.stop)."""
    if _current is not None:
        _current.stop(grace)


def watch(altium_pids):
    """Start a guard for the launch about to be made, ending the one before it; None where there is nothing to guard (not Windows,
    or it cannot start)."""
    global _current
    stop()
    if sys.platform != "win32":
        return None
    try:
        front, pid_of, bring = _win32()
        _current = Guard(front, pid_of, altium_pids, bring).start()
        return _current
    except Exception:       # noqa: BLE001 - never part of whether the command runs
        return None
