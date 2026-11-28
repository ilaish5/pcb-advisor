"""F-A / B1: long operations (an Altium step, the library build) as the server knows them.

projects/<p>/ops.json holds, per kind ("draw", "place", "route", "drc", "library", ...):
  running  {started, pid}          written when the operation begins, removed when it ends
  history  [seconds]               the durations of the last 20 finished runs
A page reloaded in the middle of an operation reads "running" from here, not from its own memory (the old client-only busy flag). A server that was
restarted in the middle of one finds a record with another pid: that run died with the old server, so it is reported as "interrupted" and never as
still running. A stated time is the p10..p90 of the history, and with fewer than 3 finished runs no time is stated at all.
"""
import json
import os
import threading
import time

import store

KEEP = 20
MIN_RUNS = 3
_LOCK = threading.RLock()


def _path(project):
    return store.pdir(project) / "ops.json"


def _load(project):
    try:
        d = json.loads(_path(project).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(project, d):
    store._write_text(_path(project), json.dumps(d, ensure_ascii=False))


def begin(project, kind):
    with _LOCK:
        d = _load(project)
        d.setdefault("running", {})[kind] = {"started": time.time(), "pid": os.getpid()}
        d.get("interrupted", {}).pop(kind, None)
        _save(project, d)


def end(project, kind, seconds=None, ok=True):
    """The run is over. A successful run's duration joins the history (a failed or stopped one says nothing about how long a good run takes)."""
    with _LOCK:
        d = _load(project)
        d.get("running", {}).pop(kind, None)
        if ok and seconds and seconds > 0:
            h = d.setdefault("history", {}).setdefault(kind, [])
            h.append(round(float(seconds), 1))
            del h[:-KEEP]
        _save(project, d)


def _pct(vals, q):
    s = sorted(vals)
    i = (len(s) - 1) * q
    lo, hi = int(i), min(int(i) + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def estimate(project, kind):
    """{"n", "p10", "p90"} seconds of the last runs, or None when fewer than MIN_RUNS finished runs are on record (no number is invented)."""
    h = (_load(project).get("history") or {}).get(kind) or []
    if len(h) < MIN_RUNS:
        return None
    return {"n": len(h), "p10": round(_pct(h, 0.1)), "p90": round(_pct(h, 0.9))}


def say(est):
    """'usually 3 to 7 minutes (last 12 runs)' from an estimate, '' without one."""
    if not est:
        return ""

    def fmt(sec):
        return f"{sec} s" if sec < 90 else f"{round(sec / 60)} min"
    return f"usually {fmt(est['p10'])} to {fmt(est['p90'])} (last {est['n']} runs)"


def view(project):
    """What the page shows: {kind: {"running": bool, "started", "interrupted": bool, "estimate", "say"}} for every kind with a record."""
    with _LOCK:
        d = _load(project)
        out, changed = {}, False
        for kind, r in list((d.get("running") or {}).items()):
            if r.get("pid") != os.getpid():
                d["running"].pop(kind)                      # it died with the server that started it
                d.setdefault("interrupted", {})[kind] = {"started": r.get("started"), "pid": r.get("pid")}
                changed = True
        if changed:
            _save(project, d)
        kinds = set((d.get("history") or {})) | set(d.get("running") or {}) | set(d.get("interrupted") or {})
        for kind in kinds:
            est = estimate(project, kind)
            run = (d.get("running") or {}).get(kind)
            out[kind] = {"running": bool(run), "started": (run or {}).get("started"), "interrupted": kind in (d.get("interrupted") or {}),
                         "estimate": est, "say": say(est)}
        return out
