"""The last route plan that left nets open, kept in the project's work folder so that "Route the rest and leave X open" does not plan again.

A plan takes minutes on a dense board; the button after a run that drew nothing asks for the same plan with the failed nets left out of
the drawing. The plan is saved with a key of everything it was made from (the board file's content, the rules, the layer set, the pitch,
the nets asked for, the planes and the pour); a run whose key is the same takes the plan from the file, any other run plans again. Any
change to the board or to the rules changes the key. `allow_narrow` is the one input left out of the key: it only says that a partial
route was agreed, and the saved plan (nets drawn at their full width or not at all) is valid for it.
"""
import hashlib
import json
import os
import pathlib
import pickle
import re

NAME = "route-plan.pkl"
VERSION = 1          # raise it when the plan's shape changes: old files then never match


def _norm(x):
    """The value as plain JSON data in a fixed order (dict keys of any kind, sets, tuples, paths)."""
    if isinstance(x, dict):
        return {repr(k) if not isinstance(k, str) else k: _norm(v) for k, v in x.items()}
    if isinstance(x, (set, frozenset)):
        return sorted((_norm(v) for v in x), key=repr)
    if isinstance(x, (list, tuple)):
        return [_norm(v) for v in x]
    return x if x is None or isinstance(x, (str, int, float, bool)) else repr(x)


def key(pcb, rules, **inputs):
    """sha256 of the board file's bytes (`pcb` is the bytes the planning read, or the path), the rules (without allow_narrow) and the other inputs of the plan, or '' when the board cannot be read."""
    try:
        if pcb is None:
            return ""
        board = hashlib.sha256(pcb if isinstance(pcb, bytes) else pathlib.Path(pcb).read_bytes()).hexdigest()
    except OSError:
        return ""
    r = {k: v for k, v in (rules or {}).items() if k != "allow_narrow"}
    body = json.dumps(_norm({"v": VERSION, "board": board, "rules": r, "inputs": inputs}), sort_keys=True)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def fingerprint(pcb):
    """sha256 of the board file's bytes (`pcb` bytes or a path), or '' when it cannot be read."""
    try:
        return hashlib.sha256(pcb if isinstance(pcb, bytes) else pathlib.Path(pcb).read_bytes()).hexdigest() if pcb is not None else ""
    except OSError:
        return ""


def save(folder, k, plan, board=""):
    """Keep `plan` for key k (one plan only: the newest), with `board`: the fingerprint of the PcbDoc as it stands after the run (the offer
    to route the rest is made only while the board still has it). Never raises: a plan that cannot be kept is planned again next time."""
    if not folder or not k:
        return False
    try:
        path = pathlib.Path(folder) / NAME
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps({"key": k, "plan": plan, "board": board}, protocol=4))
        os.replace(tmp, path)
        return True
    except Exception:       # noqa: BLE001
        return False


def load(folder, k):
    """The saved plan when its key is k, else None."""
    if not folder or not k:
        return None
    try:
        data = pickle.loads((pathlib.Path(folder) / NAME).read_bytes())
        return data["plan"] if data.get("key") == k else None
    except Exception:       # noqa: BLE001
        return None


def peek(folder):
    """The saved plan whatever its key (what the board looked like when it was made), or None: the page reads from it that nets are open."""
    if not folder:
        return None
    try:
        return pickle.loads((pathlib.Path(folder) / NAME).read_bytes()).get("plan")
    except Exception:       # noqa: BLE001
        return None


def keep_after_draw(folder, pcb, rules, plan, **inputs):
    """After the draw the board file has other bytes than the plan was made from: keep the plan again under the key of the board as it stands
    now (same rules and inputs) with that board's fingerprint, so that the next "Route the rest" finds it through load() and the page offers it."""
    try:
        data = pathlib.Path(pcb).read_bytes()
    except OSError:
        return False
    return save(folder, key(data, rules, **inputs), plan, fingerprint(data))


def offer(folder, pcb):
    """The kept plan only while the PcbDoc at `pcb` is the very board the plan was kept for (no Place, resize, ECO or edit since), else None."""
    if not folder:
        return None
    try:
        data = pickle.loads((pathlib.Path(folder) / NAME).read_bytes())
        fp = fingerprint(pcb)
        return data.get("plan") if fp and data.get("board") == fp else None
    except Exception:       # noqa: BLE001
        return None


def clear(folder):
    """Remove the kept plan: a newer plan with no net open means an older "leave these open" offer no longer matches the board. Never raises."""
    try:
        if folder:
            (pathlib.Path(folder) / NAME).unlink()
    except Exception:       # noqa: BLE001
        pass


# ---- routes that Altium's check rejected after they were drawn
# The planner is deterministic: "Route again" on the board that was put back makes the very plan that was rejected. The rejection is
# kept (the board's fingerprint, the hash of each rejected plan, the vias Altium found joined to nothing) so that the next run on the
# same board plans without those via sites and never draws a plan that was rejected already.
REJECTED = "route-rejected.json"
_VIA_AT = re.compile(r"\bVia\s*\(\s*(-?\d+(?:\.\d+)?)\s*mil\s*,\s*(-?\d+(?:\.\d+)?)\s*mil\s*\)", re.I)
_NET_OF = re.compile(r"\bNet\s+(\S+)\s+Between\b", re.I)


def plan_hash(plan):
    """sha256 of the copper a plan draws (every track and via, in a fixed order): two plans with the same hash draw the same board."""
    rows = []
    for it in (plan or {}).get("items") or ():
        if it.get("kind") == "via":
            rows.append(("v", it.get("net"), round(float(it["x"]), 4), round(float(it["y"]), 4), round(float(it.get("dia") or 0), 4)))
        else:
            rows.append(("t", it.get("net"), it.get("layer"), round(float(it["x1"]), 4), round(float(it["y1"]), 4), round(float(it["x2"]), 4),
                         round(float(it["y2"]), 4), round(float(it.get("width") or 0), 4)))
    body = json.dumps(sorted(rows, key=repr))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def open_vias(lines):
    """[[net, x_mm, y_mm]] of the vias that Un-Routed Net lines of Altium's check name (one end of an open connection)."""
    out = []
    for v in lines or ():
        if not str(v).startswith("Un-Routed"):
            continue
        n = _NET_OF.search(str(v))
        for m in _VIA_AT.finditer(str(v)):
            row = [n.group(1) if n else "", round(float(m.group(1)) * 0.0254, 4), round(float(m.group(2)) * 0.0254, 4)]
            if row not in out:
                out.append(row)
    return out


def remember_rejected(folder, board, plan, lines=(), said=""):
    """Keep that the plan drawn on the board with fingerprint `board` was rejected by Altium's check (`lines`: its report lines; said:
    the words of what was open). A record of another board is replaced. Never raises."""
    if not folder or not board:
        return False
    try:
        old = rejected(folder, board) or {}
        rec = {"board": board, "plans": (list(old.get("plans") or []) + [plan_hash(plan)])[-8:],
               "avoid_vias": [list(v) for v in old.get("avoid_vias") or []], "said": said or old.get("said", "")}
        for v in open_vias(lines):
            if v not in rec["avoid_vias"]:
                rec["avoid_vias"].append(v)
        path = pathlib.Path(folder) / REJECTED
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec), encoding="utf-8")
        os.replace(tmp, path)
        return True
    except Exception:       # noqa: BLE001
        return False


def rejected(folder, board):
    """The rejection record of the board with fingerprint `board`, or None (none kept, or kept for another board)."""
    if not folder or not board:
        return None
    try:
        rec = json.loads((pathlib.Path(folder) / REJECTED).read_text(encoding="utf-8"))
        return rec if isinstance(rec, dict) and rec.get("board") == board else None
    except Exception:       # noqa: BLE001
        return None


def forget_rejected(folder):
    """Remove the rejection record (a route that checked out). Never raises."""
    try:
        if folder:
            (pathlib.Path(folder) / REJECTED).unlink()
    except Exception:       # noqa: BLE001
        pass
