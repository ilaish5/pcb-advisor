"""Stream A: what Altium said about the board, kept. Every place / route / DRC / outputs run appends one record to
projects/<p>/board-log.jsonl (append-only), so the answer outlives the page's toast and the page reload.

    {"ts", "op": "place|route|drc|outputs", "ok", "pcb", "pcb_sha256",
     "drc": {"rules": {...}, "total", "unrouted", "clean", "violations": [...]} | None,
     "summary": {"placed", "routed", "failed", "tracks", "vias", "open_nets", "files"}, "warnings": [...], "error"}

The record only restates fields of the bridge's result dicts (nothing is guessed). `latest()` is what the stage model reads:
the newest record of each op and `board_check`, the newest successful record that carries a design rule check, with `stale` true
when the PcbDoc has changed since (size / mtime / hash differ). Reading is by stat only; the PcbDoc is hashed when a record is written.
"""
import pathlib
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ext  # noqa: E402
import store  # noqa: E402

LOG = "board-log.jsonl"
OPS = ("place", "route", "drc", "outputs")


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _drc_of(op, res):
    """The design rule check carried by a result, in the record's shape; None when the result has none (never a guess)."""
    if op == "drc":
        if not isinstance(res, dict) or "total" not in res:
            return None
        return {"rules": dict(res.get("rules") or {}), "total": _int(res.get("total")), "unrouted": _int(res.get("unrouted")) or 0,
                "clean": bool(res.get("clean")), "complete": bool(res.get("complete")), "stopped": bool(res.get("stopped")),
                "violations": list(res.get("violations") or [])}
    if op == "route" and isinstance(res, dict) and res.get("drc_total") is not None:
        rules = dict(res.get("drc_rules") or {})
        return {"rules": rules, "total": _int(res.get("drc_total")), "unrouted": sum(n for k, n in rules.items() if k.startswith("Un-Routed Net")),
                "clean": bool(res.get("drc_clean")), "complete": bool(res.get("drc_complete")),
                "stopped": bool(res.get("drc_stopped")), "violations": list(res.get("drc_violations") or [])}
    return None


def _summary_of(op, res):
    if not isinstance(res, dict):
        return {}
    if op == "place":
        return {"placed": len(res.get("placed") or [])}
    if op == "route":
        failed = [x[0] if isinstance(x, (list, tuple)) else x for x in res.get("failed") or []]
        return {"routed": len(res.get("routed") or []), "failed": len(failed), "tracks": _int(res.get("tracks")) or 0,
                "vias": _int(res.get("vias")) or 0, "open_nets": list(res.get("open_nets") or failed)}
    if op == "outputs":
        return {"files": len(res.get("files") or [])}
    return {}


def _pcb(project):
    try:
        import lineage
        pcb = lineage.linked_pcb(project)
        return (str(pcb), lineage.sha256_file(pcb)) if pcb else ("", "")
    except Exception:       # noqa: BLE001 - a record is never lost because the file could not be hashed
        return "", ""


def record(project, step, res, ok=True, error=""):
    """Append the record of a finished step. `step` is the button's name (place, route, drc, outputs; others are ignored).
    Returns the record, or None when the step is not one of ours. Never raises: a log that cannot be written is not a failed step."""
    op = {"outputs": "outputs", "place": "place", "route": "route", "drc": "drc"}.get(step)
    if not op:
        return None
    try:
        res = res if isinstance(res, dict) else {}
        pcb, sha = _pcb(project)
        # A DRC record carries the sha of the file it actually checked. A rejected route was checked on the routed board, which the restore
        # has since replaced: that file no longer exists, so its result is NOT stamped on the restored file (it would close or open findings
        # of a board nobody has). The record keeps the step's outcome, without a design rule check.
        rejected = op == "route" and bool(res.get("restored"))
        rec = {"ts": store.now_ms(), "op": op, "ok": bool(ok), "pcb": pcb, "pcb_sha256": sha,
               "drc": _drc_of(op, res) if ok and not rejected else None, "summary": _summary_of(op, res) if ok else {},
               "warnings": [str(w) for w in (res.get("warnings") or [])][:40]}
        if op == "place" and ok:         # what the Layout page shows for this step (its note and grouped warnings): kept so a reload brings the chip back
            rec["answer"] = {"summary": str(res.get("summary") or ""), "warning_items": [{"kind": str(i.get("kind") or "other"), "text": str(i.get("text") or "")}
                                                                                       for i in (res.get("warning_items") or []) if isinstance(i, dict)][:80]}
        if op == "route" and ok:         # C2: a sentence and the run time, kept so the Layout chip shows them (the summary of a route record is only counts)
            s = rec["summary"]
            sentence = str(res.get("summary") or "") or (f"Routed {s.get('routed', 0)} nets, {s.get('failed', 0)} failed ({s.get('tracks', 0)} tracks, {s.get('vias', 0)} vias)."
                                                          if s.get("routed") or s.get("failed") else "Nothing to route.")
            rec["answer"] = {"summary": sentence}
            took = res.get("took") or res.get("elapsed_s") or res.get("elapsed")
            if isinstance(took, (int, float)) and took > 0:
                took = f"{int(took) // 60} min {int(took) % 60} s" if took >= 60 else f"{int(took)} s"
            if took:
                rec["answer"]["took"] = str(took)
        if rejected:
            rec["rejected"] = True
        if error:
            rec["error"] = str(error)[:600]
        return store.append(project, LOG, rec)
    except Exception:       # noqa: BLE001
        return None


def rebase_check(project, old_sha, note="the outline was drawn on Mechanical 1 only"):
    """The newest board check was made on the PcbDoc `old_sha`; the file changed since only by a repair that touches no copper (the
    outline drawn on Mechanical 1), so the check still holds: a copy of it is recorded against the file as it is now. Returns the
    new record, or None (no check on that sha, an unchanged file, or a log that cannot be written)."""
    try:
        recs = records(project)
        chk = next((r for r in reversed(recs) if r.get("ok") and r.get("drc") and r["drc"].get("total") is not None), None)
        pcb, sha = _pcb(project)
        if not chk or not old_sha or chk.get("pcb_sha256") != old_sha or not sha or sha == old_sha:
            return None
        rec = {**{k: v for k, v in chk.items() if k not in ("seq", "stale")}, "ts": store.now_ms(), "pcb": pcb, "pcb_sha256": sha,
               "warnings": list(chk.get("warnings") or []) + [note]}
        return store.append(project, LOG, rec)
    except Exception:       # noqa: BLE001
        return None


def rebase_after_rules(project, old_sha, note="the design rules were written into the board"):
    """Apply rules writes rules into the PcbDoc and touches no part, track or via: every step record made on the PcbDoc `old_sha`
    still holds. A copy of the newest record of each op is recorded against the file as it is now, in the original order, so the
    Layout page is not marked 'changed' after Apply rules. Returns the number of copies (0: nothing to do)."""
    try:
        recs = records(project)
        pcb, sha = _pcb(project)
        if not old_sha or not sha or sha == old_sha:
            return 0
        newest = {}
        for i, r in enumerate(recs):
            op = r.get("op")
            if op in OPS and op != "drc":      # Apply rules changes exactly what the rule check checks: a DRC result is never carried over
                if r.get("pcb_sha256") == old_sha:
                    newest[op] = (i, r)
                else:
                    newest.pop(op, None)       # a newer record made on another file: that op is already out of date
        n = 0
        for _, r in sorted(newest.values(), key=lambda t: t[0]):
            store.append(project, LOG, {**{k: v for k, v in r.items() if k not in ("seq", "stale", "drc")}, "drc": None, "ts": store.now_ms(), "pcb": pcb,
                                        "pcb_sha256": sha, "warnings": list(r.get("warnings") or []) + [note]})
            n += 1
        return n
    except Exception:       # noqa: BLE001
        return 0


def pcb_sha(project):
    """The sha of the linked PcbDoc now ('' when there is none)."""
    return _pcb(project)[1]


def records(project):
    try:
        return store.read_jsonl(store.pdir(project) / LOG)
    except Exception:       # noqa: BLE001
        return []


def _stale(project, rec):
    """True when the PcbDoc is not the one the record was made on (or its file cannot be read)."""
    if not rec:
        return False
    try:
        import lineage
        pcb = lineage.linked_pcb(project)
        if not pcb or not rec.get("pcb_sha256"):
            return True
        return lineage.sha256_file(pcb) != rec["pcb_sha256"]        # memoised on (path, size, mtime_ns): a poll that finds nothing new reads no file
    except Exception:       # noqa: BLE001
        return True


def latest(project):
    """{op: newest record (with "stale")} for the four ops, and "board_check": the newest ok record with a design rule check."""
    recs = records(project)
    out = {}
    for i, r in enumerate(recs):
        if r.get("op") in OPS:
            out[r["op"]] = {**r, "seq": i}       # log order: two steps in the same millisecond still have an order
    out = {k: {**v, "stale": _stale(project, v)} for k, v in out.items()}
    chk = next((r for r in reversed(recs) if r.get("ok") and r.get("drc") and r["drc"].get("total") is not None), None)
    out["board_check"] = {**chk, "stale": _stale(project, chk)} if chk else None
    return out


def place_of_board(project):
    """(record, note): the placement this PcbDoc really came from. The newest successful place record made on the PcbDoc as it is now;
    else the newest successful one with a note that the board changed since (a route or a hand edit follows a placement); never a failed
    attempt. With none, (None, plain words)."""
    recs = [r for r in records(project) if r.get("op") == "place" and r.get("ok")]
    for r in reversed(recs):
        if not _stale(project, r):
            return {**r, "stale": False}, ""
    if recs:
        return {**recs[-1], "stale": True}, "the board changed after this placement (routing or a hand edit)"
    return None, "this board's placement is not recorded"


def run_drc(project, bridge):
    """The Check board step: Altium's batch design rule check on the linked PcbDoc (READ_ONLY), the report parsed as the bridge does.
    Returns parse_drc's dict plus warnings and the line the page shows."""
    prj = bridge._linked(project)
    pcb = bridge._project_pcb(project)
    from altium import bridge as real_bridge  # noqa: PLC0415
    ph = real_bridge.phases(3)
    ph.go("Altium is checking the board against every design rule")
    with tempfile.TemporaryDirectory(prefix="advisor-drc-") as tmp:
        res = bridge.run_drc(prj, pcb, pathlib.Path(tmp) / "drc.txt")
    ph.go("Sorting the findings")
    res = dict(res)
    res["drc_line"] = bridge.drc_line(res)
    ph.end("Checked the board: " + (f"{res['total']} to fix" if res.get("total") else "nothing to fix"), ok=not res.get("total"))
    try:
        import project as projects_mod
        res["layers"] = projects_mod.layers(project)          # the track and space minimum depends on it
        import readiness
        res["usual_board"] = readiness.usual_board(project)
        res["routed"] = readiness.board_routed(project)       # a board with no copper yet has its unrouted nets "not routed yet", not "JLC-reject"
        res["by_class"] = readiness.classify(res.get("rules"), res.get("violations"), res.get("total"), res.get("layers"), res["usual_board"])       # the page colours the answer by the worst class
    except Exception:       # noqa: BLE001
        pass
    why = bridge.DRC_STOPPED if res.get("stopped") else "the design rule check report is incomplete"
    res["warnings"] = [] if res.get("complete") else [f"{why}, so the board is not counted as checked"]
    if res.get("complete") and not res.get("stopped"):       # the conditions must describe the board that was just checked, not an older measurement
        try:
            bridge._record_board_facts(project, pcb, drc_total=res.get("total"))
        except Exception:       # noqa: BLE001 - measuring is a detail of the check, never its failure
            pass
    from checks import edge, routing
    res["warnings"] += edge.findings(pcb)
    res["warning_fix"] = edge.fixes(pcb)          # warning text -> library footprints to fix: the popup offers the agent
    res["warnings"] += routing.notices(pcb)
    return res


def class_note(rules, violations, total=None, layers=None, measured=True, routed=True):
    """"; JLC classes of the violations: ..." or "" when there is none."""
    if not any((rules or {}).values()):
        return ""
    import readiness
    nr = 0 if routed else readiness.unrouted_count(rules)
    return (f"; JLC classes of the violations: "
            f"{readiness.class_words(readiness.classify(rules, violations, total, layers, measured), nr, readiness.broken_count(rules))}")


def drc_summary(res):
    line = res.get("drc_line") or ""
    if not line:
        return "Altium DRC finished"
    return f"Altium DRC, every rule: {line}" + class_note(res.get("rules"), res.get("violations"), res.get("total"), res.get("layers"), res.get("usual_board", True), res.get("routed", True))



SAME_RUN_SECONDS = 120      # the bridge writes route-pcb at the end of the step; board-log follows it at once


def _same_run(router_ts, board_ts, before_ts):
    """True when the bridge's route-pcb record (router_ts) is the one the newest board-log route record (board_ts) was written for:
    after the board-log route record before it, and at most SAME_RUN_SECONDS before this one."""
    import datetime
    try:
        t = datetime.datetime.fromisoformat(str(router_ts))
        b = datetime.datetime.fromisoformat(str(board_ts))
        prev = datetime.datetime.fromisoformat(str(before_ts)) if before_ts else None
    except ValueError:
        return False
    return (prev is None or t > prev) and 0 <= (b - t).total_seconds() <= SAME_RUN_SECONDS


@ext.register("model")
def _model(project, out):
    """last_place: the newest successful Place answer {ts, summary, warnings, warning_items} (a failed attempt never replaces it), so the Layout page can
    show its chip and grouped warnings again after a reload. Absent when no Place answer was recorded."""
    out_ = {}
    try:
        recs = records(project)
    except Exception:       # noqa: BLE001
        return {}
    rec = next((r for r in reversed(recs) if r.get("op") == "place" and r.get("ok")), None)
    if rec:
        ans = rec.get("answer") or {}
        out_["last_place"] = {"ts": rec.get("ts"), "summary": ans.get("summary") or "", "warnings": list(rec.get("warnings") or []),
                              "warning_items": list(ans.get("warning_items") or []), "stale": _stale(project, rec)}
    out_.update(last_route_of(project, recs))
    try:        # F5 B: the Place result offers "Back to the previous placement" while there is a real earlier board (read only)
        from altium import bridge
        prev = bridge.previous_placement(project)
    except Exception:       # noqa: BLE001
        prev = None
    if prev:
        out_["previous_placement"] = prev
    return out_


def last_route_of(project, recs):
    """last_route: the newest route answer {ts, ok, summary, stale} (C2: the Layout page shows the last route result, with the time its summary
    holds, not only the chat). A failed attempt is shown as such (ok False, its error as the summary). Absent when no route was recorded."""
    rec = next((r for r in reversed(recs) if r.get("op") == "route"), None)
    if not rec:
        return {}
    ans = rec.get("answer") or {}
    text = ans.get("summary") or rec.get("error") or ""
    if not text:
        return {}
    try:
        stale = _stale(project, rec)
    except Exception:       # noqa: BLE001
        stale = False
    out = {"ts": rec.get("ts"), "ok": bool(rec.get("ok")), "summary": str(text), "stale": bool(stale)}
    if ans.get("took"):
        out["took"] = str(ans["took"])
    return {"last_route": out}


def _open_from_check(project):
    """(open nets, routed count) from the newest board check or route result that is not stale (the PcbDoc unchanged since) and found
    connections un-routed, with copper on the board; None otherwise. The names are Altium's un-routed violations, else the route's saved open nets."""
    import readiness
    import stages
    import violation_pairs as vp
    chk = (latest(project) or {}).get("board_check")
    d = (chk or {}).get("drc") or {}
    if not chk or chk.get("stale") or not (d.get("unrouted") or 0) > 0 or not readiness.board_has_copper(project):
        return None
    names = list(dict.fromkeys(n for n, _ in vp.unrouted(d.get("violations"))))
    if not names:
        names = [str(n) for n in (chk.get("summary") or {}).get("open_nets") or []]
    routed = stages.copper_nets(project) - len(names)
    return (names, routed) if names and routed > 0 else None


def rest_refusal(names, inner, size=None):
    """The whole sentence of why "Route the rest" cannot run on this board, naming the open nets, with the next step."""
    open_ = ", ".join(map(str, names[:5])) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
    return (f"{open_} {'stays' if len(names) == 1 else 'stay'} open: the board has copper on inner layers (layer codes {', '.join(map(str, inner))}) "
            "that this tool did not draw, so the router cannot work around it. "
            + (f"Set the board to {size[0]:g} × {size[1]:g} mm, then Place and Route again." if size
               else "Route the board again from Place, or finish these nets by hand in Altium."))


@ext.register("model")
def _route_rest(project, out):
    """route_rest: {open: [nets], routed: n, size: [w, h] | absent} while the board is partly routed, read from the board and not from a file
    of the last run: the newest board check / route result that is not stale reports connections un-routed and the board has copper. The kept
    route plan (route_cache) is only a second source, when its fingerprint is the board's and no check says otherwise. The page then offers
    "Route the rest" and the board size, after a restart too. Absent otherwise."""
    try:
        import stages
        got = _open_from_check(project)
        if not got:
            from altium import route_cache
            import readiness
            plan = route_cache.offer(store.pdir(project), stages._linked_pcb(project))      # only while the PcbDoc is the board the plan was kept for
            chk = (latest(project) or {}).get("board_check")
            if (not plan or not plan.get("failed") or not plan.get("routed") or not readiness.board_has_copper(project)
                    or (chk and not chk.get("stale") and (chk.get("drc") or {}).get("unrouted") == 0)):
                return {}
            got = ([str(n) for n, _ in plan["failed"]], len(plan["routed"]))
        res = {"open": got[0], "routed": got[1]}
        try:
            from altium import bridge
            size = bridge._size_offer(project, {})        # no room for the rest: the page shows the recommended board size beside it
        except Exception:       # noqa: BLE001
            size = None
        if size:
            res["size"] = size
        inner = stages.inner_copper(project)
        if inner:       # the rest run refuses this board: the page offers the board size, not "Route the rest"
            res["no_rest"] = rest_refusal(got[0], inner, size)
        else:        # Altium's own autorouter is the next step when our router and its rip-up left nets open (never silently)
            from altium import situs
            res["situs"] = situs.offer(len(got[0]))
        return {"route_rest": res}
    except Exception:       # noqa: BLE001 - an offer is a convenience
        return {}


@ext.register("model")
def _route_keeps_hand(project, out):
    """route_keeps_hand: False when a full route on this board cannot keep the nets routed by hand (copper on inner layers the rest run refuses,
    the same stages.inner_copper check as bridge.route_pcb); the page then words the gate and its buttons as "removed", not "kept". Absent otherwise."""
    try:
        import stages
        return {"route_keeps_hand": False} if stages.inner_copper(project) else {}
    except Exception:       # noqa: BLE001 - a wording hint only
        return {}


@ext.register("summary")
def _agent_summary(project, s):
    """What the agent may say about the last Place / Route / Check board: the record's own numbers and words (the same ones the Layout
    page keeps), so "how many nets routed" and "why did Place fail" are answered from the record or with "unknown", never from memory.
    `stale` is true when the PcbDoc changed since the record. The router's numbers (altium-log route-pcb) go under "route" only when
    they belong to that run; a run that failed before the router wrote anything has none, and an older run's are labelled as earlier."""
    try:
        recs = records(project) if project else []
        last = latest(project) if recs else {}
    except Exception:       # noqa: BLE001 - the agent's context must always build
        return {}
    out = {}
    for op in OPS:
        rec = last.get(op)
        if not rec:
            continue
        row = {"at": rec.get("ts"), "ok": bool(rec.get("ok")), "stale": bool(rec.get("stale"))}
        if rec.get("rejected"):
            row["rejected"] = True
        row.update({k: v for k, v in (rec.get("summary") or {}).items() if v not in (None, "", [])})
        d = rec.get("drc") or {}
        if d.get("total") is not None:
            row["drc_total"], row["unrouted"] = d.get("total"), d.get("unrouted")
        if rec.get("error"):
            row["error"] = str(rec["error"])[:400]
        out[op] = row
    try:
        alog = store.read_jsonl(store.pdir(project) / "altium-log.jsonl") if project else []
    except Exception:       # noqa: BLE001
        alog = []
    r = next((e for e in reversed(alog) if e.get("op") == "route-pcb"), None)
    if r:
        numbers = {"at": r.get("ts"), "routed_nets": len(r.get("routed") or []), "failed_nets": len(r.get("failed") or []),
                   "tracks": r.get("tracks"), "vias": r.get("vias"), "restored": bool(r.get("restored")),
                   "problems": [str(x)[:200] for x in (r.get("problems") or [])][:5]}
        routes = [x for x in recs if x.get("op") == "route"]
        if not routes:
            out["route"] = {"at": r.get("ts"), "router": numbers}
        elif _same_run(r.get("ts"), routes[-1].get("ts"), routes[-2].get("ts") if len(routes) > 1 else ""):
            out["route"]["router"] = numbers
        else:
            # the newest route step failed before the router wrote a record (rules missing, Altium down): these are an earlier run's
            out["earlier_route"] = numbers
    return {"last_board_runs": out} if out else {}


def parts_block(project):
    """Where the placed parts lie on the board (C30): {"box": parts' box, "outline": board box, "margins": {left, right, bottom, top} in mm, "fill": share of the
    board's area the parts' box covers, "off_centre": bool, "empty": bool, "hint": bool}; None when no board or no parts can be read. Generic: only the
    saved PcbDoc's pads and outline. hint = the block is off centre by more than a fifth of the board on an axis, or covers under 40% of the board."""
    try:
        import pathlib
        from altium import bridge
        from altium.pcbdoc import board_shape_box, read_pcbdoc
        pcb = bridge._project_pcb(project)
        if not pcb or not pathlib.Path(pcb).is_file():
            return None
        box = board_shape_box(pcb)
        boxes = bridge._footprint_boxes(read_pcbdoc(pathlib.Path(pcb)))
        if not box or not boxes:
            return None
        return block_geometry(box, list(boxes.values()))
    except Exception:       # noqa: BLE001 - a status line must never stop a page
        return None


def block_geometry(outline, boxes):
    """The pure part of parts_block: outline [x0, y0, x1, y1] and part boxes in the same units."""
    ox0, oy0, ox1, oy1 = outline
    w, h = ox1 - ox0, oy1 - oy0
    if w <= 0 or h <= 0 or not boxes:
        return None
    px0, py0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    px1, py1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    m = {"left": px0 - ox0, "right": ox1 - px1, "bottom": py0 - oy0, "top": oy1 - py1}
    fill = max(0.0, (px1 - px0) * (py1 - py0)) / (w * h)
    off = abs(m["left"] - m["right"]) > 0.2 * w or abs(m["bottom"] - m["top"]) > 0.2 * h
    empty = fill < 0.4
    return {"box": [round(v, 2) for v in (px0, py0, px1, py1)], "outline": [round(v, 2) for v in outline], "margins": {k: round(v, 2) for k, v in m.items()},
            "fill": round(fill, 3), "off_centre": off, "empty": empty, "hint": bool(off or empty)}
