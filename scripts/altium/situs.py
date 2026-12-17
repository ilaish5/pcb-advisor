"""Altium's own autorouter (Situs) as a FALLBACK for the agent's router (docs/router-research-2026-12-13.md, Q5).

Never the first pass and never the last word. The order is: our router, its targeted rip-up (route.plan_rest), Situs on the nets that
are still open, our router once more on what Situs left open, and then the student. Pure Python around two Altium commands
(SITUS, TRACKDEL in bridge/AdvisorBridge.pas): the Altium side is reached through the small `Env` below, so every step can be tested
with stubs. Nothing here names a net, a part or a board."""
import math
import re
import threading
import time

from altium import route as rt

SITUS_DIALOG = "TSitusSetup"               # the modal "Situs Routing Strategies" dialog of PCB:AutoRoute (seen live 13/12)
ROUTE_ALL = "Route All"
RIP_UP = "Rip-up Violations After Routing"      # ticked on purpose: with it Situs takes up the routes that break a rule (0 shorts, live 13/12)
LOCK_PRE = "Lock All Pre-routes"                # off: our own locks protect our copper
DIALOG_WAIT_S = 60.0
RUN_LIMIT_S = 900                               # what Situs is expected to take (6-7 min in an Altium open for hours, 2 min in a fresh one)
WAIT_LIMIT_S = 40 * 60                          # Altium stayed slow for ~15 min after a run (live): waited for, never counted as a failure
BEAT_S = 10.0                                   # the blocking run says what it waits for this often
TICK_S = 5.0                                    # the wait loops say what they wait for at least this often (the step's line wants <= 15 s)
SETTLE_NOTE = "Altium's autorouter finished"


def offer(n):
    """The one-click next step offered when our router leaves nets open."""
    return f"Try Altium's autorouter on the {n} open net{'s' if n != 1 else ''}"


# ---- the dialog press (UI automation, same pattern as altium-mcp's DRC "Run" press) ----

class Win:
    """The Windows calls the presser needs; replaced by a stub in tests."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.c, self.w = ctypes, wintypes
        self.u = ctypes.windll.user32

    def _enum(self, parent=None):
        out = []
        c, w, u = self.c, self.w, self.u

        @c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def cb(h, _):
            out.append(h)
            return True
        (u.EnumChildWindows(parent, cb, 0) if parent else u.EnumWindows(cb, 0))
        return out

    def find_dialog(self, pids):
        for h in self._enum():
            pid, buf = self.w.DWORD(), self.c.create_unicode_buffer(64)
            self.u.GetWindowThreadProcessId(h, self.c.byref(pid))
            self.u.GetClassNameW(h, buf, 64)
            if buf.value == SITUS_DIALOG and pid.value in pids and self.u.IsWindowVisible(h):
                return h
        return None

    def child(self, h, text):
        want = text.lower()
        for k in self._enum(h):
            n = self.u.GetWindowTextLengthW(k)
            buf = self.c.create_unicode_buffer(n + 1)
            self.u.GetWindowTextW(k, buf, n + 1)
            if buf.value.replace("&", "").strip().lower().startswith(want):
                return k
        return None

    def checked(self, btn):
        return bool(self.u.SendMessageW(btn, 0x00F0, 0, 0))       # BM_GETCHECK

    def click(self, btn):
        r = self.w.RECT()
        self.u.GetClientRect(btn, self.c.byref(r))
        at = ((r.bottom // 2) << 16) | min(8, max(r.right // 2, 1))
        self.u.PostMessageW(btn, 0x0201, 1, at)                   # WM_LBUTTONDOWN: the themed buttons ignore BM_CLICK
        self.u.PostMessageW(btn, 0x0202, 0, at)                   # WM_LBUTTONUP

    def visible(self, h):
        return bool(self.u.IsWindowVisible(h))

    def close(self, h):
        self.u.PostMessageW(h, 0x0010, 0, 0)                      # WM_CLOSE = Cancel


def press_dialog(win, pids, wait=DIALOG_WAIT_S, settle=1.0, sleep=time.sleep, clock=time.time, stop=None, armed=None):
    """Wait up to `wait` s for the Situs dialog of one of `pids`, make sure "Rip-up Violations After Routing" is ticked (and "Lock All
    Pre-routes" is not), press "Route All". `armed` (an Event): the clock of `wait` starts when it is set, i.e. when the script is really running
    in Altium (a slow Altium, or the bridge's own waits before the send, must not use up the dialog's time). Both boxes are toggles whose state Altium keeps from the user's last choice: each is read first
    and clicked only to change it. Returns {"state": "pressed" | "no_dialog" | "cancelled", "notes": [...]}. The dialog is never left open:
    when it cannot be set up it is closed (Cancel)."""
    notes = []
    while armed is not None and not armed.is_set():
        if stop and stop.is_set():
            return {"state": "no_dialog", "notes": ["the script was never sent to Altium"]}
        sleep(0.2)
    t0 = clock()
    dlg = win.find_dialog(pids)
    while dlg is None and clock() - t0 < wait and not (stop and stop.is_set()):
        sleep(0.5)
        dlg = win.find_dialog(pids)
    if dlg is None:
        if stop and stop.is_set() and clock() - t0 < wait:       # the script gave Altium back before the wait was over: say that, not the wait
            return {"state": "no_dialog", "notes": [f"Altium's autorouter ended after {int(clock() - t0)} s without showing its dialog"]}
        return {"state": "no_dialog", "notes": [f"Altium's autorouter dialog did not appear within {int(wait)} s"]}
    sleep(settle)
    for text, want in ((RIP_UP, True), (LOCK_PRE, False)):
        box = win.child(dlg, text)
        if box is None:
            if want:         # the one setting that matters (no shorts) cannot be made sure of: nothing is started
                win.close(dlg)
                return {"state": "cancelled", "notes": [f'the "{text}" box was not found in Altium\'s dialog; the dialog was closed']}
            notes.append(f'the "{text}" box was not found')
            continue
        if win.checked(box) != want:
            win.click(box)
            sleep(0.3)
            if win.checked(box) != want:         # the click did nothing, or the state cannot be read: the acceptance gate decides
                notes.append(f'could not confirm the "{text}" box is {"ticked" if want else "off"}')
    go = win.child(dlg, ROUTE_ALL)
    if go is None:
        win.close(dlg)
        return {"state": "cancelled", "notes": notes + ['the "Route All" button was not found; the dialog was closed']}
    win.click(go)
    end = clock() + 10
    while win.visible(dlg) and clock() < end:
        sleep(0.5)
    if win.visible(dlg):
        notes.append("the dialog was still open 10 s after the press")
    return {"state": "pressed", "notes": notes}


class Presser(threading.Thread):
    """press_dialog on its own thread (the SITUS script blocks inside Altium until the dialog is answered)."""

    def __init__(self, win, pids, **kw):
        super().__init__(daemon=True)
        self.stop, self.armed = threading.Event(), threading.Event()
        self.win, self.pids, self.kw, self.result = win, set(pids or ()), dict(kw, stop=self.stop, armed=self.armed), {"state": "pending", "notes": []}

    def arm(self):
        """The script is running in Altium: the dialog's wait starts now."""
        self.armed.set()

    def run(self):
        try:
            self.result = press_dialog(self.win, self.pids, **self.kw)
        except Exception as exc:       # noqa: BLE001 - reported as a dialog that could not be pressed
            self.result = {"state": "no_dialog", "notes": [f"the dialog press failed: {type(exc).__name__}: {exc}"]}


# ---- net antennae: dead track stubs ----

def _tracks(doc):
    return [t for t in doc.get("tracks", []) if t.get("net") and not t.get("in_component") and t.get("x1_mm") is not None]


def dangling(doc, pour_nets=(), tol=0.02):
    """[track] of the board's dead stubs (net antennae), found again after each removal until none is left. A stub is a track with an end
    that touches no pad, via or other track of its net (on its layer; a through-hole pad or via joins every layer). In a net that is poured
    (`pour_nets`: planes, the ground pour) a track end may rest on the pour, which is not read here: such a net's track is a stub only when
    nothing it is joined to reaches a pad of the net. Returns the tracks as read_pcbdoc gives them."""
    pads = [p for p in doc.get("pads", []) if p.get("net") and p.get("ref")]
    vias = [v for v in doc.get("vias", []) if v.get("net") and not v.get("in_component")]
    tracks = _tracks(doc)
    pour_nets = set(pour_nets)
    removed = []
    rects = {id(p): (rt._pad_rect(p), {1, 32} if len(rt._pad_layers(p)) == 2 else {1 if rt._pad_layers(p)[0] == rt.TOP else 32}) for p in pads}

    def seg(t):
        return (t["x1_mm"], t["y1_mm"]), (t["x2_mm"], t["y2_mm"])

    def end_touches(t, e, alive):
        hw = (t.get("width_mm") or 0) / 2 + tol
        for p in pads:
            r, lays = rects[id(p)]
            if p["net"] == t["net"] and (t["layer"] in lays or len(lays) == 2) and rt._seg_rect(e, e, r) <= hw:
                return True
        for v in vias:
            if v["net"] == t["net"] and math.hypot(v["x_mm"] - e[0], v["y_mm"] - e[1]) <= max((v.get("dia_mm") or 0) / 2, tol) + hw:
                return True
        for u in alive:
            if u is not t and u["net"] == t["net"] and u["layer"] == t["layer"]:
                a, b = seg(u)
                if rt._pt_seg(e[0], e[1], a[0], a[1], b[0], b[1]) <= (u.get("width_mm") or 0) / 2 + hw:
                    return True
        return False

    def reaches_pad(t, alive):
        seen, todo = {id(t)}, [t]
        while todo:
            cur = todo.pop()
            for e in seg(cur):
                if any(p["net"] == t["net"] and rt._seg_rect(e, e, rects[id(p)][0]) <= (cur.get("width_mm") or 0) / 2 + tol for p in pads):
                    return True
            for u in alive:
                if id(u) not in seen and u["net"] == t["net"] and u["layer"] == cur["layer"]:
                    a, b = seg(u)
                    if any(rt._pt_seg(e[0], e[1], a[0], a[1], b[0], b[1]) <= (u.get("width_mm") or 0) / 2 + (cur.get("width_mm") or 0) / 2 + tol for e in seg(cur)):
                        seen.add(id(u))
                        todo.append(u)
        return False

    alive = list(tracks)
    for _ in range(100):
        stubs = [t for t in alive if not all(end_touches(t, e, alive) for e in seg(t))]
        stubs = [t for t in stubs if t["net"] not in pour_nets or not reaches_pad(t, alive)]
        if not stubs:
            break
        removed += stubs
        gone = {id(t) for t in stubs}
        alive = [t for t in alive if id(t) not in gone]
    return removed


def trackdel_commands(pcb, stubs):
    return [("TRACKDEL", str(pcb), str(t["layer"]), f"{t['x1_mm']:.4f}", f"{t['y1_mm']:.4f}", f"{t['x2_mm']:.4f}", f"{t['y2_mm']:.4f}") for t in stubs]


_SIDE = re.compile(r"\b(Pad|Via|Track)\b\s*([A-Za-z]{1,4}\d+-[^\s(]+)?\s*((?:\(\s*-?[\d.]+\s*(?:mm|mil)?\s*,\s*-?[\d.]+\s*(?:mm|mil)?\s*\)\s*){1,2})", re.I)
_PT = re.compile(r"\(\s*(-?[\d.]+)\s*(mm|mil)?\s*,\s*(-?[\d.]+)\s*(mm|mil)?\s*\)", re.I)


def violation_nets(lines, doc, skip=(), tol=0.02):
    """[net] that the shorts and clearance errors of Altium's check (report lines) are between: each side (a pad by name, a via or a track by its
    coordinates, in the report's mm or mil) is looked up on the board `doc`. A side that cannot be placed names no net (the gate then sees the
    error). Nets in `skip` (the locked planes) are never named: only the signal side is taken up and routed again."""
    pads = {(p.get("ref"), str(p.get("name"))): p.get("net") for p in doc.get("pads", []) if p.get("ref")}
    out = []
    for line in lines or []:
        if not str(line).startswith(("Short-Circuit", "Clearance")):
            continue
        for kind, name, pts in (m.groups() for m in _SIDE.finditer(str(line))):
            xy = [(float(x) * (0.0254 if (ux or "mm").lower() == "mil" else 1), float(y) * (0.0254 if (uy or "mm").lower() == "mil" else 1))
                  for x, ux, y, uy in _PT.findall(pts)]
            net = None
            if kind.lower() == "pad" and name:
                ref, _, pin = name.rpartition("-")
                net = pads.get((ref, pin))
            elif kind.lower() == "via":
                net = next((v.get("net") for v in doc.get("vias", []) if math.hypot(v["x_mm"] - xy[0][0], v["y_mm"] - xy[0][1]) <= max((v.get("dia_mm") or 0) / 2, tol)), None)
            elif kind.lower() == "track":
                net = next((t.get("net") for t in _tracks(doc) if rt._pt_seg(xy[0][0], xy[0][1], t["x1_mm"], t["y1_mm"], t["x2_mm"], t["y2_mm"]) <= (t.get("width_mm") or 0) / 2 + tol), None)
            if net and net not in skip and net not in out:
                out.append(net)
    return out


def track_key(t):
    a, b = sorted(((round(t["x1_mm"], 3), round(t["y1_mm"], 3)), (round(t["x2_mm"], 3), round(t["y2_mm"], 3))))
    return (t["net"], t["layer"], a, b)


def new_stubs(doc, before, pour_nets=()):
    """The dead stubs of `doc` that were not on the board `before`: only what this run's autorouter can have left is taken away or counted."""
    known = {track_key(t) for t in _tracks(before)}
    return [t for t in dangling(doc, pour_nets) if track_key(t) not in known]


def via_key(v):
    return (v.get("net"), round(v["x_mm"], 3), round(v["y_mm"], 3))


def vias_in_smd_pads(doc):
    """[(via, pad)]: vias of the board whose copper reaches an SMD pad (a pad without a hole). A via in a through-hole pad is not looked at."""
    out = []
    pads = [p for p in doc.get("pads", []) if p.get("ref") and not (p.get("hole_mm") or 0) and p.get("x_mm") is not None]
    for v in doc.get("vias", []):
        if v.get("in_component") or v.get("x_mm") is None:
            continue
        r = (v.get("dia_mm") or 0) / 2
        for p in pads:
            if rt._round_pad(p):
                hit = math.hypot(v["x_mm"] - p["x_mm"], v["y_mm"] - p["y_mm"]) <= max(p.get("sx_mm") or 0, p.get("sy_mm") or 0) / 2 + r
            else:
                hit = rt._seg_rect((v["x_mm"], v["y_mm"]), (v["x_mm"], v["y_mm"]), rt._pad_rect(p)) <= r
            if hit:
                out.append((v, p))
                break
    return out


def new_vias_in_smd_pads(doc, before):
    """The vias on an SMD pad that were not on the board `before`: only what this run put there is counted."""
    known = {via_key(v) for v, _ in vias_in_smd_pads(before)}
    return [(v, p) for v, p in vias_in_smd_pads(doc) if via_key(v) not in known]


# ---- the acceptance gate ----

def gate(open_nets, stubs, drc, plane_problems, via_pads=()):
    """[plain reason] why the board is not accepted; [] when it is: 0 open nets, 0 shorts, 0 clearance errors, 0 antennae, no via on an SMD pad, planes whole.
    `drc` is {rule name: count} (bridge._drc_counts)."""
    why = []
    if open_nets:
        why.append(f"{len(open_nets)} net{'s' if len(open_nets) != 1 else ''} still open ({', '.join(map(str, open_nets[:4]))}{', ...' if len(open_nets) > 4 else ''})")
    if drc.get("Un-Routed Net", 0):
        why.append(f"Altium's check reports {drc['Un-Routed Net']} un-routed connections")
    if drc.get("Short-Circuit", 0):
        why.append(f"{drc['Short-Circuit']} short circuits")
    if drc.get("Clearance Constraint", 0):
        why.append(f"{drc['Clearance Constraint']} clearance errors")
    if stubs:
        why.append(f"{len(stubs)} dead track stubs (net antennae)")
    if via_pads:
        names = ", ".join(f"{p.get('ref')}-{p.get('name')}" for _, p in via_pads[:4])
        why.append(f"{len(via_pads)} via{'s' if len(via_pads) != 1 else ''} on an SMD pad ({names}{', ...' if len(via_pads) > 4 else ''})")
    why += list(plane_problems)
    return why


# ---- the run ----

class Env:
    """What the run needs from Altium and the bridge. Fields (callables unless said): run(commands, **kw) -> log lines;
    report(info); backup() -> folder; restore(folder) -> bool; read() -> board dict; open_nets(doc) -> [net]; drc() -> {rule: count};
    plane_problems(doc) -> [text]; rest(nets) -> our router's result dict; pids() -> Altium's process ids; busy(exc) -> True for 'Altium is not
    answering' errors, which are waited out; drawn_nets(doc) -> nets with copper; bad_nets(doc) -> nets with a short or clearance error (a check of the board); win: a Win; pour_nets: set; lock_nets(doc, open) -> [net]; off_layers: [mid1, ...];
    sleep, clock."""

    def __init__(self, **kw):
        self.sleep, self.clock = time.sleep, time.time
        self.pour_nets, self.off_layers, self.win = set(), [], None
        self.dialog_wait, self.settle = DIALOG_WAIT_S, 1.0
        self.__dict__.update(kw)


def _say(env, text, phase, phases, **extra):
    import progress
    env.report(progress.make(text, phase=phase, phases=phases, **extra))


def _wait_retry(env, fn, text, phase, phases):
    """fn(), and again after Altium answers when it says it is busy (live: ~15 min after a run). Said every TICK_S; never a failure by itself
    before WAIT_LIMIT_S."""
    t0 = env.clock()
    while True:
        try:
            return fn()
        except Exception as exc:       # noqa: BLE001 - only Altium's "not answering" is waited for
            if not env.busy(exc) or env.clock() - t0 >= WAIT_LIMIT_S:
                raise
            why = re.sub(r"\*+", "", str(exc)).strip()[:140]
        end = env.clock() + 15
        while env.clock() < end:
            _say(env, f"{text} (waiting for Altium, {int(env.clock() - t0)} s: {why})", phase, phases, elapsed=round(env.clock() - t0, 1))
            env.sleep(TICK_S)


def _cancel_dialog(env):
    """Altium's autorouter dialog that is still open is closed (Cancel). Never raises."""
    try:
        d = env.win.find_dialog(env.pids()) if env.win else None
        if d:
            env.win.close(d)
    except Exception:       # noqa: BLE001 - closing is best effort
        pass


def copper_changed(doc, before):
    """True when the board `doc` has tracks or vias that `before` has not (or lacks ones it had)."""
    def sig(d):
        return ({track_key(t) for t in _tracks(d)}, {via_key(v) for v in d.get("vias", []) if not v.get("in_component") and v.get("x_mm") is not None})
    return sig(doc) != sig(before)


def _result(status, summary, **kw):
    return {"status": status, "summary": summary, "engines": {}, "restored": False, "reasons": [], "written": False, **kw}


def run(env, prj, pcb, open_nets):
    """Situs on `open_nets` of the drawn board `pcb`, then our router on what it left open, then the gate. Returns a result dict with
    status "accepted" (the board is Altium's plus ours), "kept_ours" (the backup is back), "not_started", "refused" or "failed", `engines`
    ({engine: [nets]}), `reasons` and a plain `summary`. Whatever is not accepted leaves the board as our own router left it."""
    n, P = len(open_nets), 5
    if not open_nets:
        return _result("refused", "Nothing is open: Altium's autorouter is only for the nets our router left open.")
    _say(env, "Checking the board before Altium's autorouter", 1, P)
    log = _wait_retry(env, lambda: env.run([("PROJECT", str(prj)), ("DOCSTATE", str(pcb))]), "Checking the board", 1, P)
    if any(str(x).startswith("docstate open modified=1") for x in log or []):
        return _result("refused", "The board is open in Altium with unsaved changes. Nothing was changed: save it, then try again.")
    doc0 = env.read()
    before_nets = [x for x in env.drawn_nets(doc0) if x not in open_nets]
    lock = list(env.lock_nets(doc0, open_nets))
    env.report({"event": {"text": f"Our router routed {len(before_nets)} nets and left {n} open; Altium's autorouter gets those {n}", "ok": None}})
    backup = env.backup()

    def give_up(status, summary, reasons=(), **kw):
        back, stuck = False, False
        if backup:
            try:
                back = bool(_wait_retry(env, lambda: env.restore(backup), "Putting our own result back", 5, P))
            except Exception:       # noqa: BLE001 - said below: the open document may still hold what was rejected
                back, stuck = False, True
        if back:
            tail = " The board is back as our router left it (backup kept)."
        elif stuck:
            tail = (" The board is NOT back yet: Altium would not let go of it, so the document open in Altium may still hold what was rejected. "
                    f"In Altium close the PcbDoc WITHOUT saving it (do not save), then open it again. Our router's result is in {backup}.")
        else:
            tail = f" The backup is in {backup}."
        return _result(status, summary + tail, restored=back, needs_close=stuck, backup=backup, reasons=list(reasons), **kw)

    try:
        _wait_retry(env, lambda: env.run([("PROJECT", str(prj)), ("REVERT", str(pcb))]), "Reloading the board", 1, P)
        # --- Situs ---
        _say(env, f"Altium's autorouter is routing the {n} open net{'s' if n != 1 else ''}; our copper is locked", 2, P, open=n)
        held = {}
        t0 = env.clock()
        tick = threading.Event()

        def beat():             # the blocking run says what it waits for at least every BEAT_S (the bridge's own heartbeat repeats the stage too)
            while not tick.wait(BEAT_S):
                state = (held.get("p").result if held.get("p") else {}).get("state")
                secs = int(env.clock() - t0)
                if state in ("no_dialog", "cancelled"):      # the dialog was not pressed, so Altium is not routing: say what it is waited for
                    _cancel_dialog(env)                      # one that opened after the press gave up would hold the script: cancelled, never ignored
                    text = f"Altium has not answered yet; its autorouter dialog was not pressed ({secs} s). Waiting for it to give the script back"
                else:
                    text = f"Altium's autorouter is routing the {n} open net{'s' if n != 1 else ''} ({secs} s)"
                _say(env, text, 2, P, open=n, elapsed=round(env.clock() - t0, 1))

        def attempt():          # a new presser for each send: one that waited for a run that was never sent must not press a later dialog
            if held.get("p"):
                held["p"].stop.set()
            held["p"] = Presser(env.win, env.pids(), wait=env.dialog_wait, settle=env.settle)
            held["p"].start()
            return env.run([("PROJECT", str(prj)), ("SITUS", str(pcb), "|".join(lock), "|".join(env.off_layers))],
                           stall_timeout=WAIT_LIMIT_S, total_timeout=RUN_LIMIT_S, on_sent=held["p"].arm)      # the dialog's clock starts when the script runs
        threading.Thread(target=beat, daemon=True).start()
        try:
            log = _wait_retry(env, attempt, "Starting Altium's autorouter", 2, P)
        finally:
            tick.set()
            if held.get("p"):
                held["p"].stop.set()          # the run is over: a presser still waiting for a dialog stops waiting now
                held["p"].join(15)
            _cancel_dialog(env)               # a dialog of ours that is still open is cancelled, never left behind
        presser = held["p"]
        state = presser.result
        text = " ".join(str(x) for x in log or [])
        saved = False
        if state["state"] != "pressed":
            # we did not press it: the student may have pressed Route All themselves. The board tells: new copper means Altium's autorouter ran.
            if "situs ok" in text and "situs rule restored" in text:
                _wait_retry(env, lambda: env.run([("PROJECT", str(prj)), ("PCBSAVE", str(pcb))]), "Saving the board", 3, P)
                saved = True
                if copper_changed(env.read(), doc0):
                    state = {"state": "pressed", "notes": list(state["notes"]) + ["Route All was pressed in Altium's dialog by you; its result is taken"]}
            if state["state"] != "pressed":
                return give_up("not_started", "Altium's autorouter did not start (" + "; ".join(state["notes"] or [state["state"]]) + "). Nothing it did is kept.", state["notes"])
        if "situs ok" not in text:
            return give_up("failed", "Altium's autorouter did not report that it finished.")
        if "situs rule restored" not in text:
            return give_up("failed", "The Routing Layers rule could not be put back after Altium's autorouter.")
        env.report({"event": {"text": SETTLE_NOTE + " (" + (re.search(r"situs ok (\d+)", text).group(1) + " s)"), "ok": True}})
        # --- repoured by the script; dead stubs out ---
        _say(env, "Saving, then removing dead track stubs Altium's autorouter left", 3, P)
        if not saved:
            _wait_retry(env, lambda: env.run([("PROJECT", str(prj)), ("PCBSAVE", str(pcb))]), "Saving the board", 3, P)
        doc1 = env.read()
        stubs = new_stubs(doc1, doc0, env.pour_nets)
        if stubs:
            _wait_retry(env, lambda: env.run([("PROJECT", str(prj))] + trackdel_commands(pcb, stubs) + [("PCBSAVE", str(pcb))]), "Removing dead stubs", 3, P)
            doc1 = env.read()
            env.report({"event": {"text": f"{len(stubs)} dead track stubs removed", "ok": True}})
        left = list(env.open_nets(doc1))
        by_altium = [x for x in open_nets if x not in left]
        # a short or a clearance error that is left (the rip-up box could not be made sure of) is treated like an open net: taken up, routed again
        bad = [x for x in _wait_retry(env, lambda: env.bad_nets(doc1), "Checking the board in Altium", 3, P) if x not in left]
        if bad:
            env.report({"event": {"text": f"{len(bad)} net{'s' if len(bad) != 1 else ''} with a short or clearance error ({', '.join(map(str, bad[:4]))}) will be routed again by our router", "ok": None}})
        # --- our router closes what is left (the rest path on the drawn board) ---
        by_us = []
        if left or bad:
            _say(env, f"Our router is closing the {len(left)} net{'s' if len(left) != 1 else ''} Altium's autorouter left open ({', '.join(map(str, left[:3]))}{', ...' if len(left) > 3 else ''})"
                 + (f" and fixing {len(bad)} with errors" if bad else ""), 4, P, open=len(left))
            try:
                _wait_retry(env, lambda: env.rest(left + bad), "Our router is closing the open nets", 4, P)
            except Exception as exc:       # noqa: BLE001 - the gate below sees what is still open and puts our own result back
                env.report({"event": {"text": f"Our router could not close them: {str(exc)[:160]}", "ok": False}})
        # --- the gate ---
        _say(env, "Checking the board in Altium: open nets, shorts, clearance, dead stubs, planes", 5, P)
        doc2 = env.read()
        final_open = list(env.open_nets(doc2))
        stubs2 = new_stubs(doc2, doc0, env.pour_nets)
        drc = _wait_retry(env, env.drc, "Checking the board in Altium", 5, P)
        why = gate(final_open, stubs2, drc, env.plane_problems(doc2), new_vias_in_smd_pads(doc2, doc0))
        if why:
            return give_up("kept_ours", "Altium's autorouter did not give a clean board (" + "; ".join(why) + "). I kept our own best result.", why,
                           engines={"Altium's autorouter": by_altium}, still_open=final_open)
        by_us = [x for x in left + bad if x not in final_open]
        engines = {"our router": before_nets, "Altium's autorouter": by_altium, "our router, after Altium's": by_us}
        said = (f"Altium's autorouter routed {len(by_altium)} net{'s' if len(by_altium) != 1 else ''} ({', '.join(map(str, by_altium[:6]))}); "
                + (f"our router closed {len(by_us)} more it left open ({', '.join(map(str, by_us[:6]))}); " if by_us else "")
                + f"our router had routed the other {len(before_nets)}. Checked: 0 open nets, 0 shorts, 0 clearance errors, 0 dead stubs, no via on an SMD pad, planes whole.")
        return _result("accepted", said, engines=engines, written=True, backup=backup, stubs_removed=len(stubs), notes=state["notes"], still_open=[])
    except Exception as exc:       # noqa: BLE001 - whatever goes wrong puts our own result back
        return give_up("failed", f"Altium's autorouter step stopped ({type(exc).__name__}: {str(exc)[:200]}).", [str(exc)[:200]])
