"""Stream A: the stage model. One server-derived stages[] that every dot, Next button and gate reads, instead of each view guessing from
the data it happens to hold. Registered with ext.MODEL (model keys: rev, stages, stage_sheets, board_check).

    stages: [{id, state, severity, reason, open, gate: {blocked, why, page, gaps?}, next: {label, act, run?}, primary}]
      state     not_started | in_progress | issues | clean | blocked
      severity  "" | "warn" | "bad": the dot's colour when the state is not clean (clean is green, blocked is red, not_started is neutral)
      open      the number the dot's hint shows (what is left to do), 0 when none
      primary   true for the stage of now[0] (derive_now): where the work goes on; the header, the rail and Next all agree
    now: [{id, what, why, page, act, blocks, tone, run?}]: THE one ranked list of what the student can do (blockers, waiting proposals,
      pins to check, the rest). Derived only from the facts the model already holds; no new store.
      run   set on a next record (and the now item made from it) only when a Next click on another page really starts that step (a key of
            RUNS); the page's Next button reads it (ui/js/shell.js stageNextBtn), never the label. Every other next only moves to its page.
    rev: a digest of name / size / mtime of the files the stages are made from. Stat only: it is computed on every poll.

Nothing here is a new fact: each rule reads a number the model already holds (or the board log, or the gate store.manufacturing_warning).
"""
import hashlib
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ext  # noqa: E402
import pinnames  # noqa: E402
from names_text import names_list  # noqa: E402
import store  # noqa: E402

ORDER = ("idea", "bom", "sch", "pcb", "rules", "outputs", "checks")
# E2E 20/12 #1: ONE rule for every Next. A next record either names an action, and then carries `run` (a key of RUNS) and its label is
# RUNS[run]: a click on it from any other page goes to the page AND presses that page's own button for the step (ui/js/shell.js
# NEXT_RUN_BUTTON), so the gates and the confirmations are the in-page button's; or it carries no run, and then the button says where
# it goes ("Go to Layout", next_button). A stage with a flag raised (state "issues") only opens the page: the student looks first.
RUNS = {"propose": "Propose the parts", "write_sch": "Ask the agent to write the schematic", "draw": "Draw in Altium",
        "erc": "Run ERC", "place": "Place parts", "route": "Route the board", "drc": "Check the board", "outputs": "Generate outputs",
        "jlc_zip": "Download for JLC (zip)", "jlc_zip_again": "Make the JLC zip again"}
LABELS = {"idea": "Idea", "bom": "BOM", "sch": "Schematic", "pcb": "Layout", "rules": "Rules", "outputs": "Outputs", "checks": "DFM"}
STATES = ("not_started", "in_progress", "issues", "clean", "done", "blocked")       # done: the work is finished and every open item was accepted on purpose (green, with the accepted risks named)


def _plural(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def count_words(lines, parts):
    """THE words for a count of BOM rows: a line is one BOM row, parts are the sum of their quantities (the UI's lineCountText says the same)."""
    return f"{_plural(lines, 'line')}, {_plural(parts, 'part')}"


def proposed_counts(model):
    """{lines, parts} of the BOM proposals waiting for approval (a delete is no proposed part; the UI's propCounts counts the same way)."""
    known = {l.get("key"): l for l in model.get("bom") or []}
    lines = parts = 0
    for p in model.get("proposals") or []:
        c = p.get("changes") or {}
        if p.get("status") != "pending" or p.get("kind", "bom") != "bom" or c.get("deleted") or c.get("remove") or str(p.get("kind") or "").startswith("delete"):
            continue
        refs = (c.get("refs") if isinstance(c.get("refs"), list) and c.get("refs") else None) or (known.get(p.get("line")) or {}).get("refs") or [p.get("line")]
        lines += 1
        parts += len(refs)
    return {"lines": lines, "parts": parts}


def _stage(sid, state, reason="", severity="", open_=0, gate=None, next_=None):
    nxt = dict(next_ or {"label": "", "act": ""})
    if not nxt.get("run"):
        nxt.pop("run", None)
    if nxt.get("label"):
        nxt["button"] = next_button(nxt)
    return {"id": sid, "state": state, "severity": severity, "reason": reason, "open": int(open_ or 0),
            "gate": gate or {"blocked": False, "why": "", "page": ""}, "next": nxt, "primary": False}


def _go(sid, label=None):
    return {"label": label or LABELS[sid], "act": "go:" + sid}


def next_button(nxt):
    """The words of the Next BUTTON for a next record (E2E 20/12 #1): the action itself when the click starts it (run), else where it goes."""
    nxt = nxt or {}
    if nxt.get("run") in RUNS:
        return RUNS[nxt["run"]]
    act = str(nxt.get("act") or "")
    page = act[3:] if act.startswith("go:") else ""
    return f"Go to {LABELS[page]}" if page in LABELS else str(nxt.get("label") or "")


# ---------------------------------------------------------------- the rules, one per stage

def idea_stage(model):
    idea = model.get("idea") or {}
    if idea.get("confirmed"):
        # R2/W5: confirmed is not clean while an assumption of the agent is still open, or an item changed after the confirmation
        open_assumed = [i for i in idea.get("agreed") or [] if store.is_assumed(i) and i.get("status") != "confirmed"]
        if open_assumed or idea.get("changed_since_confirm"):
            why = (f"{len(open_assumed)} assumption{'s' if len(open_assumed) != 1 else ''} not confirmed by you yet" if open_assumed
                   else "An item changed after you confirmed the idea")
            return _stage("idea", "in_progress", why, open_=len(open_assumed) or 1, next_={"label": "Confirm the idea", "act": "go:idea"})
        return _stage("idea", "clean", "Confirmed", next_=_go("bom", "Next: BOM"))
    draft = (model.get("idea_draft") or {}).get("active")
    has = bool(draft or idea.get("items") or idea.get("goal") or idea.get("description") or idea.get("requirements"))
    return _stage("idea", "in_progress" if has else "not_started", "Not confirmed yet", next_={"label": "Confirm the idea", "act": "go:idea"})


_NONE = re.compile(r"^[-\u2013\u2014\s]*$")          # "-" and an em dash stand for "none", as on the BOM page


def no_part_number(lines):
    """UX 18/12: the BOM lines to buy that have no part number yet (no MPN and no supplier code) and no library part (a line whose symbol
    and footprint the library already holds, or a standard part, is drawn as a real part): the library has no model to fetch for them, so a
    drawing shows them as placeholders unless the tool can generate the package. [(line, placeholder?)]"""
    try:
        from partlib_generate import package_key
    except Exception:          # noqa: BLE001 - every bare line is then counted as a placeholder
        def package_key(_pkg):
            return None
    out = []
    for l in lines or []:
        if l.get("dnp") or l.get("nobuy") or not l.get("refs") or not store.qty(l):
            continue
        if any(not _NONE.match(str(l.get(k) or "")) for k in ("mpn", "lcsc", "code")) or l.get("library") in ("ok", "review", "std"):
            continue
        out.append((l, not package_key(l.get("package") or "")))
    return out


def bom_stage(model, pins=0):
    """The BOM's counts, server side (what shell.js stageStatus('bom') used to count in the browser)."""
    total = out = wrong = review = unchecked = n_parts = 0
    for l in model.get("bom") or []:
        if l.get("dnp") or l.get("nobuy"):
            continue
        total += 1
        n_parts += store.qty(l)
        supply = l.get("supply")
        if any(isinstance(v, dict) and v.get("code_mismatch") for v in (supply or {}).values()):
            wrong += 1
        elif supply is None:
            unchecked += 1
        elif not store.best_offer(l):
            out += 1
        elif l.get("library") in ("review", "missing"):
            review += 1
    if not total:
        # W3: parts the agent proposed are waiting: approving them is the next step, whatever the idea says
        waiting = [p for p in model.get("proposals") or [] if p.get("status") == "pending" and p.get("kind", "bom") == "bom"]
        if waiting:
            pc = proposed_counts(model)
            return _stage("bom", "not_started", f"{count_words(pc['lines'], pc['parts'])} proposed, waiting for your approval", next_={"label": "Approve the proposed parts", "act": "go:bom"})
        # the next step is the idea only while it is not confirmed; after that the parts are the work (the chat chip said "Idea" for ever)
        if (model.get("idea") or {}).get("confirmed"):
            return _stage("bom", "not_started", "No parts yet", next_={"label": "Propose the parts", "act": "go:bom", "run": "propose"})
        return _stage("bom", "not_started", "No parts yet", next_={"label": "Confirm the idea", "act": "go:idea"})
    parts = []
    if out:
        parts.append(f"{out} out of stock")
    if wrong:
        parts.append(f"{wrong} with the wrong LCSC code")
    # one end state of the approval: every line approved says so with the BOM's own counts; what the library and the stock check still need is said
    # by their own stage and page, never in the BOM's header (E-M7)
    held = proposed_counts(model)["lines"]
    # while proposals wait, the item keeps E-#8's "why it stays": they are what is open; the approved counts replace it once nothing is held
    pc = proposed_counts(model)
    approved = f"{count_words(pc['lines'], pc['parts'])} proposed, waiting for your approval" if held else "BOM approved: " + count_words(total, n_parts)
    nxt = _go("sch", "Next: Schematic")
    if out + wrong:
        return _stage("bom", "issues", ", ".join(parts), "bad", out + wrong, next_={"label": "Fix the BOM", "act": "go:bom"})
    bare = [] if held else no_part_number(model.get("bom"))
    if bare:            # UX 18/12: finishing the BOM comes before the drawing; never "BOM approved ... Next: draw" while lines have no part number
        n, ph = len(bare), sum(1 for _, x in bare if x)
        return {**_stage("bom", "issues", f"{n} of {_plural(total, 'BOM line')} {'has' if n == 1 else 'have'} no part number", "warn", n,
                         next_={"label": f"Find the missing part numbers ({n})", "act": "go:bom"}), "no_pn": n, "no_pn_placeholders": ph}
    if review + unchecked:
        return _stage("bom", "in_progress" if unchecked and not review else "issues", approved, "warn", review + unchecked, next_={"label": "Review the BOM", "act": "go:bom"})
    if pins:       # stock and library are fine; the parts whose pins nobody checked yet wait (store.pins_to_resolve, the gate's own count): amber, never blocking
        return _stage("bom", "issues", f"Library built, {_pins_words(pins)} to check", "warn", pins, next_=nxt)
    return _stage("bom", "clean", f"{approved}, all in stock", next_=nxt)


def sheets_counts(model):
    """The one sheet count the Schematic dot, the Layout header and the Schematic header read: the plan's sheets, the sheets only
    Altium has (read from the linked project), and the total a person is told."""
    rows = model.get("sheets") or []
    plan = sum(1 for s in rows if not s.get("altium"))
    alt = sum(1 for s in rows if s.get("altium"))
    return {"plan": plan, "altium": alt, "total": plan or alt}


def sch_stage(project, model):
    counts = sheets_counts(model)
    if not counts["total"]:
        # E2E 20/12 #2: once the BOM has lines the work here is the schematic itself, never a pointer back to the BOM ("Next: BOM" after
        # "BOM approved"); only with no BOM line yet does the schematic wait on the BOM
        if any(not (l.get("dnp") or l.get("nobuy")) for l in model.get("bom") or []):
            return _stage("sch", "not_started", "No schematic yet", next_={"label": "Ask the agent to write the schematic", "act": "go:sch", "run": "write_sch"})
        return _stage("sch", "not_started", "No schematic yet", next_=_go("bom"))
    gaps = store.pin_gaps(project)
    sg = model.get("sheet_gaps") or {}
    missing_parts = list(sg.get("parts") or [])
    n_open, n_unl = len(gaps["open"]), len(gaps["unlisted"])
    pads = store.pad_gaps(project)          # footprint pads no net answers for, and netlist pins naming no pad (pin_model.pad_report)
    n_pad, n_nopad = len(pads["pads"]), len(pads["nopad"])
    opened = n_open + n_unl + n_pad + n_nopad + len(missing_parts)
    draft = store.draft_parts(project)
    if opened:
        said = []
        if n_open:
            said.append(f"{_plural(n_open, 'open pin')}")
        if n_unl:
            said.append(f"{_plural(n_unl, 'pin')} missing from the netlist")
        if n_pad:
            said.append(f"{_plural(n_pad, 'footprint pad')} with no net and no NC")
        if n_nopad:
            said.append(f"{_plural(n_nopad, 'netlist pin')} naming a pad the footprint does not have")
        if missing_parts:
            said.append(f"{_plural(len(missing_parts), 'part')} not in the BOM or not approved yet")
        if draft:
            said.append(f"{_plural(len(draft), 'placeholder part')} (draft)")
        return _stage("sch", "issues", ", ".join(said), "warn", opened + len(draft), next_={"label": "Fix the schematic", "act": "go:sch"})
    if draft:           # drawn, but not finished: never "clean" while a part is only a rectangle with the netlist's pins
        return _stage("sch", "in_progress", f"Draft: {_plural(len(draft), 'placeholder part')} ({names_list([x['ref'] for x in draft], 4)}), no real library symbol yet", "warn", len(draft),
                      next_={"label": "Build the library, draw again", "act": "go:sch"})
    missing, failed = store.undrawn_sheets(project)
    if failed:          # a draw that missed a planned sheet failed: never green on the sheets that did get drawn
        return {**_stage("sch", "issues", f"{'Sheet' if len(failed) == 1 else 'Sheets'} {', '.join(failed)} could not be drawn", "bad",
                         len(failed), next_={"label": "Fix the schematic", "act": "go:sch"}), "undrawn": True}
    if missing:
        return {**_stage("sch", "in_progress", f"{'Sheet' if len(missing) == 1 else 'Sheets'} {', '.join(missing)} not drawn in Altium yet",
                         "warn", len(missing), next_={"label": "Draw in Altium", "act": "go:sch", "run": "draw"}), "undrawn": True}
    # a drawn title note about pins that is out of date never turns the stage amber or offers "Draw again" (a redraw would lay out a
    # hand-edited sheet anew): it is a quiet chip on the sheet (model.sheets "redraw_needed", ui pvRedrawNote)
    drawn = bool(store.sheet_docs(project))
    if not drawn:
        if not store.sheet_ids(project):       # the same condition the bridge refuses on (no netlist sheet): never offer Draw with nothing to draw
            return {**_stage("sch", "in_progress", f"{_plural(counts['total'], 'sheet')} planned, no netlist written yet", next_={"label": "Ask the agent to write the schematic", "act": "go:sch", "run": "write_sch"}), "undrawn": True}       # C16: the words of the page's primary button (previews.js pvAskDraw)
        return {**_stage("sch", "in_progress", f"{_plural(counts['total'], 'sheet')} planned, not drawn in Altium yet", next_={"label": "Draw in Altium", "act": "go:sch", "run": "draw"}), "undrawn": True}
    erc = _erc(project)
    if not erc or erc.get("state") == "unchecked" or erc.get("stale"):       # green needs the required check to have run on the file as it is
        why = "ERC has not been run yet" if not erc else "the last ERC is out of date or was not read in full"
        return _stage("sch", "in_progress", f"{_plural(counts['total'], 'sheet')} drawn; {why}", next_={"label": "Run ERC", "act": "go:sch", "run": "erc"})
    if erc.get("state") == "violations":
        n = (erc.get("counts") or {}).get("total")
        if _erc_all_accepted(project, erc, n):
            return _stage("sch", "done", f"{_plural(counts['total'], 'sheet')}; ERC findings accepted", next_=_go("pcb", "Next: Layout"))
        return _stage("sch", "issues", f"ERC found {n if isinstance(n, int) else 'some'} violation(s)", "warn", n if isinstance(n, int) else 1,
                      next_={"label": "Review ERC", "act": "go:sch"})
    return _stage("sch", "clean", _plural(counts["total"], "sheet"), next_=_go("pcb", "Next: Layout"))


def _erc_all_accepted(project, erc, total):
    """True when the findings the student accepted for THIS ERC run (ledger items of check type erc, keyed to the run's seq) cover every
    violation of it and none of that run is still open. Findings of other kinds on the page say nothing about the ERC."""
    if not isinstance(total, int) or total <= 0 or erc.get("seq") is None:
        return False
    try:
        import ledger
        ledger.sync_erc(project)
        items = [i for i in ledger.load(project)["items"] if (i.get("check") or {}).get("type") == "erc" and (i.get("check") or {}).get("seq") == erc.get("seq")]
    except Exception:       # noqa: BLE001 - unreadable is not accepted
        return False
    if any(i["state"] in ledger.OPEN_STATES for i in items):
        return False
    return sum(int(i.get("count") or 0) for i in items if i["state"] == "accepted") >= total


def draft_summary(project):
    """What the Schematic page says about a drawn draft: {"parts": [{sheet, ref, why, detail}], "footprint_errors": [ref], "text": one line}.
    parts is empty when the drawn schematic holds no placeholder."""
    parts = store.draft_parts(project)
    fp = []
    for e in reversed(store.read_jsonl(store.pdir(project) / "altium-log.jsonl")):
        if e.get("op") == "draw-schematic":
            now = {r for i in store.footprint_error_parts(project) for r in i["refs"]}        # still in error now
            fp = [str(r) for r in e.get("footprint_errors") or [] if r in now]
            break
    if not parts and not fp:
        return {"parts": [], "footprint_errors": [], "text": ""}
    said = []
    if parts:
        said.append(f"Draft: {_plural(len(parts), 'part')} drawn as {'a placeholder' if len(parts) == 1 else 'placeholders'}, no real library symbol yet "
                    f"({names_list([x['ref'] for x in parts], 8)})")
    if fp:
        said.append(f"{names_list(fp, 8)}: footprint in error")
    return {"parts": parts, "footprint_errors": fp, "text": "; ".join(said)}


def board_check_of(lt):
    """The board_check the page shows from board_results.latest(): None when no check was ever recorded."""
    chk = (lt or {}).get("board_check")
    if not chk:
        return None
    d = chk.get("drc") or {}
    rules = {k: n for k, n in (d.get("rules") or {}).items() if n}
    return {"op": chk.get("op"), "ts": chk.get("ts"), "total": d.get("total"), "unrouted": d.get("unrouted") or 0, "clean": bool(d.get("clean")),
            "complete": d.get("complete", True), "stopped": bool(d.get("stopped")), "stale": bool(chk.get("stale")), "rules": rules, "violations": len(d.get("violations") or [])}


def _drc_words(chk):
    names = [f"{store_short(k)} {n}" for k, n in list(chk["rules"].items())[:3]]
    return _plural(chk["total"], "violation") + (f" ({', '.join(names)})" if names else "")


def _drc_split(project, chk):
    """{accepted, fix, accept, cosmetic} of the board check by the one classifier (readiness.drc_open), the same split the Board DRC chip says
    ("N to fix" = JLC-reject + not classified); None when the chip would say the plain violation count instead (the check is stale,
    partial, or its classes do not add up to the total)."""
    try:
        import readiness
        d = readiness.drc_open(project)
    except Exception:       # noqa: BLE001 - no split known: the plain total is said
        return None
    bc = d.get("by_class") or {}
    # a finding the student accepted for this file leaves drc_open's classes: it is counted as accepted, never as a fault again (live 24/12)
    if any(a.get("anyway") for a in d.get("accepted") or []):      # passed with Make anyway (JLC may reject it): stays amber or red, never "done"
        return None
    acc = (chk.get("total") or 0) - d["total"] if d.get("accepted") and isinstance(d.get("total"), int) else 0
    if d.get("state") != "checked" or sum(bc.get(c, 0) for c in readiness.CLASSES) + d.get("not_routed", 0) + acc != chk.get("total"):
        return None
    return {"accepted": acc, "not_routed": d.get("not_routed", 0), "fix": bc["JLC-reject"] + bc["unclassified"], "accept": bc["JLC-accept"], "cosmetic": bc["cosmetic"]}


def store_short(name):
    import re
    return re.split(r" \(|:", name, maxsplit=1)[0].replace(" Constraint", "").strip()


def pcb_stage(project, model, lt):
    ok_log = model.get("altium_ok") or {}
    place, route = lt.get("place"), lt.get("route")
    placed = bool((place and place.get("ok")) or (route and route.get("ok")) or ok_log.get("place-pcb") or ok_log.get("route-pcb"))
    routed = bool((route and route.get("ok")) or ok_log.get("route-pcb"))
    if routed and place and place.get("ok") and route and place.get("seq", -1) > route.get("seq", -1):
        routed = False         # placed again after the last route: the copper is gone
    if not placed:
        if store.draft_parts(project):           # place_pcb refuses a draft schematic: the first step is on the Schematic page
            return _stage("pcb", "not_started", "Parts not placed yet; the schematic is still a draft", next_={"label": "Build the library, draw again", "act": "go:sch"})
        return _stage("pcb", "not_started", "Parts not placed yet", next_={"label": "Place parts", "act": "go:pcb", "run": "place"})
    try:
        from altium import bridge
        off = bridge.off_board_line(bridge.parts_off_board(project))
    except Exception:       # noqa: BLE001 - no board to read: the other steps decide
        off = ""
    if off:                 # a resize keeps the parts where they were: the student must place them again before anything else
        return _stage("pcb", "issues", off, "bad", 1, next_={"label": "Place the parts again", "act": "go:pcb"})
    chk = board_check_of(lt)
    if route and route.get("rejected") and not route.get("ok") and not (place and place.get("seq", -1) > route.get("seq", -1)):
        why = " ".join(str(route.get("error") or "").split())
        was_routed = False
        try:
            import board_results
            recs = board_results.records(project)[:route.get("seq", 0)]
            for r in reversed(recs):
                if r.get("op") == "place" and r.get("ok"):
                    break
                if r.get("op") == "route" and r.get("ok") and not r.get("rejected"):
                    was_routed = True
                    break
        except Exception:       # noqa: BLE001
            was_routed = bool(ok_log.get("route-pcb"))
        head = ("The last route was rejected and the board was put back as it was: still routed" if was_routed
                else "The last route was rejected and the board was put back unrouted")
        return _stage("pcb", "issues", head + (f": {why[:240]}" if why else ""), "warn", 1, next_={"label": "Route the board" if not was_routed else "See the problems", "act": "go:pcb"})
    # the newest step's record was made on another PcbDoc than the one on disk now (an outline resize, a hand edit in Altium): amber, never the hollow
    # "in progress" dot, so the Layout page is not read as untouched (C31)
    newest = max((r for r in (place, route, lt.get("drc")) if r and r.get("ok")), key=lambda r: r.get("seq", -1), default=None)
    changed = bool(newest and newest.get("stale"))
    if not routed:
        if changed:
            return _stage("pcb", "issues", "The board changed since the last step (the outline was resized or the board was edited): look at the parts, place them again if they do not fit, then route",
                          "warn", 1, next_={"label": "Route the board", "act": "go:pcb"})
        return _stage("pcb", "in_progress", "Placed, not routed yet", next_={"label": "Route the board", "act": "go:pcb", "run": "route"})
    open_nets = list(((route or {}).get("summary") or {}).get("open_nets") or []) if route and route.get("ok") else []
    if open_nets:
        return _stage("pcb", "issues", f"{_plural(len(open_nets), 'net')} left open: {', '.join(open_nets[:6])}", "bad", len(open_nets), next_={"label": "Finish the routing", "act": "go:pcb"})
    if not chk:
        if changed:
            return _stage("pcb", "issues", "The board changed since the last step (the outline was resized or the board was edited): check it again", "warn", 1,
                          next_={"label": "Check the board", "act": "go:pcb"})
        return _stage("pcb", "in_progress", "Routed, board check not run", next_={"label": "Check the board", "act": "go:pcb", "run": "drc"})
    if not chk["complete"]:
        return _stage("pcb", "in_progress", "The board check stopped at Altium's violation limit: fix some, check again" if chk.get("stopped") else "The board check report was incomplete: run it again", "warn", 0, next_={"label": "Check the board", "act": "go:pcb", "run": "drc"})
    if chk["stale"]:       # a check that is out of date (a resize, a hand edit) is not a fault: amber, one click to check again, never "Fix the board"
        return _stage("pcb", "issues", "The board changed since the last check: check it again", "warn", 1, next_={"label": "Check the board again", "act": "go:pcb"})
    if chk["total"]:
        extra = ""
        split = _drc_split(project, chk)
        if split and split["not_routed"]:       # no copper yet: the unrouted nets are said first, never hidden in a "0 to fix"
            n = split["not_routed"]
            return _stage("pcb", "issues", f"{_plural(n, 'net')} not routed yet" + (f"; {split['fix']} more to fix" if split["fix"] else ""), "bad", n + split["fix"],
                          next_={"label": "Route the board", "act": "go:pcb"})
        if split and split["fix"] != chk["total"]:
            # ONE number on every page: the "to fix" count the Board DRC chip shows (the 127 lines are named, not counted as 127 problems)
            words = f"{split['fix']} to fix · {split['accept']} OK at JLC · {split['cosmetic']} cosmetic" + (f" · {split['accepted']} accepted" if split["accepted"] else "") + f"; {_drc_words(chk)} in all"
            if not split["fix"] and not split["accept"] and not chk["stale"] and not _routing_unchecked(project):
                # only cosmetic items left: done (green), the same as the neutral Board DRC chip - never "clean", the items stay named
                return _stage("pcb", "done", "Board check: " + words + extra, next_=_go("rules", "Next: Rules"))
            return _stage("pcb", "issues", "Board check: " + words + extra, "bad" if split["fix"] else "warn", split["fix"],
                          next_={"label": "Fix the board" if split["fix"] else "See the board check", "act": "go:pcb"})
        return _stage("pcb", "issues", "Board check: " + _drc_words(chk) + extra, "bad", chk["total"], next_={"label": "Fix the board", "act": "go:pcb"})
    if _routing_unchecked(project):       # the check did not run the Un-Routed Net rule: "clean" would say the copper is complete, which nothing on record says
        return _stage("pcb", "issues", "Board check: routing completeness not checked", "warn", 1, next_={"label": "Check the board", "act": "go:pcb"})
    return _stage("pcb", "clean", "Board check clean", next_=_go("rules", "Next: Rules"))


# the rules diff reads the PcbDoc: kept until the PcbDoc or the rule files change
_RULES_MEMO = {}


def _stat(path):
    try:
        st = pathlib.Path(path).stat()
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _routing_unchecked(project):
    """True when the board check did not run the Un-Routed Net rule (or that is not known): nothing on record says the copper is complete."""
    try:
        import readiness
        return bool(readiness.unchecked_state(project))
    except Exception:       # noqa: BLE001 - not known is handled as "not checked" by the gate, not invented here
        return False


def _linked_pcb(project):
    try:
        import lineage
        return lineage.linked_pcb(project)
    except Exception:       # noqa: BLE001
        return None


def rules_result_key(d):
    """Python twin of rules.js rulesResult(): 'below' | 'covered' | 'missing' | 'extra' | 'match' | 'stricter' | 'tighter' | 'differs'."""
    verdict, st = d.get("verdict"), d.get("status") or d.get("Status")
    if verdict == "below_fab_min":
        return "below"
    if d.get("tool_covered"):
        return "covered"        # a tenting rule the script never writes: the tool covers it, the page says "Covered by the tool", it is no difference
    if st == "missing_on_board":
        return "missing"
    if st == "extra_on_board":
        return "extra"
    if st == "match" or verdict == "same":
        return "match"
    if verdict == "safer":
        return "stricter"
    if verdict == "tighter_ok":
        return "tighter"
    return "differs"


def rules_counts(diff):
    """{below, differ} of a rules diff: the Rules page's own count (rules.js rulesSummary), so the rail and the page cannot say two numbers.
    differ = the rows that need a look: missing, tighter, differs. Covered, matching, stricter and extra rows are not."""
    keys = [rules_result_key(d) for d in diff]
    return {"below": keys.count("below"), "differ": sum(1 for k in keys if k in ("missing", "tighter", "differs"))}


def rules_state(project):
    """{"linked", "below", "differ", "missing_in_pcb": [names]} or None when it cannot be told (never a guess). Memoised on the stat
    of the PcbDoc and the rule files: a poll that finds none changed reads nothing."""
    pcb = _linked_pcb(project)
    if not pcb:
        return {"linked": False, "below": 0, "differ": 0, "missing_in_pcb": []}
    pdir = store.pdir(project)
    key = (str(pcb), _stat(pcb), _stat(pdir / "rules.json"), _stat(pdir / "rules-off.json"), _stat(pdir / "project.json"))
    hit = _RULES_MEMO.get(project)
    if hit and hit[0] == key:
        return hit[1]
    try:
        import project as project_mod
        import rules as rules_mod
        from altium import bridge, read_pcbdoc
        off = []
        try:
            val = json.loads((pdir / "rules-off.json").read_text(encoding="utf-8"))
            off = [n for n in val if isinstance(n, str)] if isinstance(val, list) else []
        except (OSError, ValueError):
            pass
        preset = rules_mod.get_jlc_preset(project_mod.board(project))
        doc = read_pcbdoc(pcb)
        diff = rules_mod.diff_rules(doc.get("rules", []), [r for r in preset.get("rules", []) if r.get("name") not in off], board_geom=doc)
        res = {"linked": True, **rules_counts(diff), "missing_in_pcb": list(bridge.rules_missing(project))}
    except Exception:       # noqa: BLE001 - the dot stays neutral
        res = None
    _RULES_MEMO[project] = (key, res)
    return res


def _skipped_rules(project):
    """Names of the enabled extra rules the .RUL export leaves out (an unsupported kind): never a silent drop, never a clear status."""
    try:
        import rule_kinds
        rows = json.loads((store.pdir(project) / "rules.json").read_text(encoding="utf-8"))
        return [r.get("name") for r in rule_kinds.mark_skipped(rows if isinstance(rows, list) else [], board=True) if isinstance(r, dict) and r.get("skipped")]
    except (OSError, ValueError, ImportError):
        return []


def rules_stage(project):
    rs = rules_state(project)
    nxt = _go("outputs", "Next: Outputs")
    left = _skipped_rules(project)
    if left:
        return _stage("rules", "issues", _plural(len(left), "extra rule") + " skipped (not written to the board): " + ", ".join(left[:5]), "warn", len(left),
                      next_={"label": "Rules", "act": "go:rules"})
    if rs is None:
        return _stage("rules", "not_started", "", next_={"label": "Rules", "act": "go:rules"})
    if not rs["linked"]:
        return _stage("rules", "not_started", "No board linked, so nothing to compare", next_={"label": "Rules", "act": "go:rules"})
    gone = len(rs["missing_in_pcb"])
    fix = {"label": "Apply the rules", "act": "go:rules"}
    if rs["below"]:
        return _stage("rules", "issues", _plural(rs["below"], "rule") + " below the JLC minimum" + (f", {gone} missing from the PcbDoc" if gone else ""), "bad", rs["below"] + gone, next_=fix)
    if gone or rs["differ"]:
        said = ([f"{_plural(gone, 'rule')} missing from the PcbDoc"] if gone else []) + ([f"{_plural(rs['differ'], 'rule')} differ from the preset"] if rs["differ"] else [])
        return _stage("rules", "issues", ", ".join(said), "warn", gone + rs["differ"], next_=fix)
    return _stage("rules", "clean", "The rule set matches the JLC preset", next_=nxt)


def _gate_gaps(project):
    """Everything a net or an NC mark must still settle, for the gate and the Schematic page: pin_gaps' open and unlisted pins and the
    footprint pads / netlist pins of pin_model.pad_report. Each pin carries what the page needs to offer the right click: `kind`
    (shell | thermal | duplicate | pad: the first three are never swept up by "Mark all as NC"), `net` (the net of its same-named
    twin), `wirable` (the library symbol can carry a net on it)."""
    gaps, pads, kinds = store.pin_gaps(project), store.pad_gaps(project), store.pad_kinds(project)
    single = store.single_pin_nets(project)

    def tag(i):
        keep = store.nc_keep_reason(i.get("name"), single)      # never swept up by "Mark all as NC": a question for the student or the agent
        k = kinds.get(store.pad_key(i["ref"], i["num"]))
        if not k:
            return {**i, "kind": "", "twin_net": "", "suggest_net": "", "wirable": True, "keep": keep}
        suggest = k["net"] or ("GND" if k["kind"] == "shell" and store._net_known(project, "GND") else "")
        return {**i, "kind": k["kind"], "twin_net": k["net"], "suggest_net": suggest, "wirable": k["wirable"], "keep": keep}
    return {"open": [tag(i) for i in gaps["open"]], "unlisted": [tag(i) for i in gaps["unlisted"]],
            "pads": [tag(i) for i in pads["pads"]], "nopad": pads["nopad"]}


_PCB_MEMO = {}
_ROUTING_MEMO = {}


def routing_audit(project, routed=False):
    """Offline routing angle/acute-corner audit of the linked PcbDoc, memoised on stat.
    Returns None when no PcbDoc is linked. Strictly a notice (never alters stage state or gate).
    Fails closed with a 'not read' notice when a routed board's PcbDoc cannot be read."""
    pcb = _linked_pcb(project)
    if not pcb:
        return None
    key = (str(pcb), _stat(pcb))
    hit = _ROUTING_MEMO.get(project)
    if hit and hit[0] == key:
        raw = hit[1]
    else:
        try:
            from checks import routing
            raw = routing.audit_pcb(pcb)
        except Exception as exc:       # noqa: BLE001 - fail closed
            raw = {"read": False, "why": str(exc), "segments": 0, "acute_corners": [], "off_angle": [],
                   "notices": ["Routing angle audit: not read (the board file could not be read)."]}
        _ROUTING_MEMO[project] = (key, raw)
    if not raw.get("read"):
        notices = list(raw.get("notices") or []) if routed else []
        return {"read": False, "segments": 0, "acute": 0, "off_angle": 0, "notices": notices}
    return {
        "read": True,
        "segments": int(raw.get("segments") or 0),
        "acute": len(raw.get("acute_corners") or []),
        "off_angle": len(raw.get("off_angle") or []),
        "notices": list(raw.get("notices") or []),
    }


def _pcb_routed(model, lt):
    ok_log = model.get("altium_ok") or {}
    place, route = (lt or {}).get("place"), (lt or {}).get("route")
    routed = bool((route and route.get("ok")) or ok_log.get("route-pcb"))
    if routed and place and place.get("ok") and route and place.get("seq", -1) > route.get("seq", -1):
        routed = False
    return routed


def _pcb_content(project):
    """(parts, copper) of the linked PcbDoc: has it components, has it routed tracks. A board placed or routed by hand in Altium leaves
    nothing in the board log. Unreadable or not linked: (False, False)."""
    return _pcb_read(project) or (False, False)


def _pcb_read(project):
    """(parts, copper) when the linked PcbDoc was read, None when it is not linked or cannot be read (unknown is not "empty").
    Memoised on the file's stat."""
    pcb = _linked_pcb(project)
    if not pcb:
        return None
    key = (str(pcb), _stat(pcb))
    hit = _PCB_MEMO.get(project)
    if hit and hit[0] == key:
        return hit[1]
    try:
        from altium import read_pcbdoc
        doc = read_pcbdoc(pcb)
        res = (bool(doc.get("components")), any(t.get("net") for t in doc.get("tracks") or []))
        pads = {}
        for p_ in doc.get("pads") or []:
            if p_.get("net"):
                pads[p_["net"]] = pads.get(p_["net"], 0) + 1
        from altium import route as _route
        _PCB_NETS[project] = (key, sum(1 for n in pads.values() if n > 1), {l: _route.inner_copper(doc, l) for l in (2, 4)})
    except Exception:       # noqa: BLE001 - never a guess
        res = None
    _PCB_MEMO[project] = (key, res)
    return res


_PCB_NETS = {}


def copper_nets(project):
    """How many nets the linked PcbDoc has to connect (two pads or more; planes and pours count): the one total of "routed" and "open" (0 when unreadable)."""
    if not _pcb_read(project):
        return 0
    hit = _PCB_NETS.get(project)
    return hit[1] if hit else 0


def inner_copper(project, layers=None):
    """Layer codes of inner-layer copper the router cannot draw around on the linked board ([] when none or unreadable)."""
    if layers is None:
        import project as projects_mod
        layers = projects_mod.layers(project)
    if not _pcb_read(project):
        return []
    hit = _PCB_NETS.get(project)
    return list(hit[2].get(4 if layers == 4 else 2) or []) if hit else []


def _board_started(project, model):
    """True once a board was placed, routed or checked (the board log, an Altium step that succeeded, or parts / tracks in the linked PcbDoc)."""
    import board_results
    try:
        lt = board_results.latest(project)
    except Exception:       # noqa: BLE001
        lt = {}
    ok_log = model.get("altium_ok") or {}
    return bool(lt.get("place") or lt.get("route") or lt.get("board_check") or ok_log.get("place-pcb") or ok_log.get("route-pcb")) or any(_pcb_content(project))


NO_PROJECT = "No Altium project linked"


def _altium_linked(project):
    """True when an Altium project file is linked and exists. Unreadable counts as linked: no cause is invented."""
    try:
        import pathlib
        import project as project_mod
        prj = project_mod.altium_link(project).get("project_file")
        return bool(prj and pathlib.Path(prj).is_file())
    except Exception:       # noqa: BLE001
        return True


def blocker_label(design="", page="", pins=0, draft=0, linked=True):
    """The short name of what holds the outputs back (the Now item's `what`, the primary button): the cause, never a generic label."""
    if draft and not linked:
        return NO_PROJECT
    if pins:
        return f"Decide {_plural(pins, 'open pin')}"
    if draft:
        return "Build the library, draw again"       # the Schematic stage's own words for a draft (no run: the build comes first)
    if page == "checks":
        return "Fix the design problems"
    return "Fix what holds the outputs back"


NOT_OUTPUTS = ("unverified_parts",)       # readiness items an earlier step owns: Outputs lists them, but they do not count for its dot


def _order_zip_state(project):
    """"made", "missing" or "stale" (older than the outputs it is made from) for the zip for JLC (Gerbers, drill, BOM, pick and place).
    Unknown counts as made: Next then goes on to DFM as before."""
    try:
        import jlc_upload
        if not jlc_upload.order_zip_path(project).is_file():
            return "missing"
        return "stale" if jlc_upload.zip_stale(project) else "made"
    except Exception:       # noqa: BLE001 - a courtesy for the Next words, never a failure of the stages
        return "made"


def outputs_stage(project, model):
    """Blocked exactly when store.manufacturing_block says so: one gate for the button, the dot, the banner and the agent. That is the
    design (store.manufacturing_warning: footprints, open pins, a draft) and the board (store.route_block: unrouted nets, or a board
    never routed or checked). Unverified or conflicting pins never block: they ride along as `pins_warning` (store.pins_warning)."""
    why = design = ""
    try:
        design = store.manufacturing_warning(project)
        why = store.manufacturing_block(project)
    except Exception:       # noqa: BLE001
        why = ""
    try:
        warn = store.pins_warning(project)
    except Exception:       # noqa: BLE001
        warn = ""
    try:
        import readiness
        ready = readiness.summary(project, model.get("bom"))
    except Exception as exc:       # noqa: BLE001 - what cannot be counted is not "nothing open"
        ready = {"ready": False, "open": 1, "drc": {}, "items": [{"id": "unknown", "label": "Readiness could not be worked out", "count": 1,
                                                              "state": "not_checked", "page": "outputs", "why": str(exc)[:200]}]}
    try:
        import readiness
        bs = readiness.board_state(project)       # the board's own state, whatever the gate or a Make anyway says
        board_open, board_kind = bs["text"], bs["kind"]
    except Exception:       # noqa: BLE001
        board_open, board_kind = "", ""
    cpl_flags = []
    try:
        from skills import export_cpl
        blk = export_cpl.manifest_block(project)          # the CPL centre-gap findings stay on the page while this CPL file is the one made from them
        if blk and blk.get("current"):
            cpl_flags = [f["text"] for f in blk.get("findings") or [] if f.get("text")]
    except Exception:       # noqa: BLE001
        pass
    if why:
        started = _board_started(project, model)
        if not design and not started:
            # nothing to do wrong yet: no board was placed, routed or checked. The files stay refused (the gate says why), but the stage is
            # "not started", neutral, with no count: a new project must not open on a red 1
            st = _stage("outputs", "not_started", "Not started yet: the board has not been placed, routed or checked",
                        gate={"blocked": True, "why": why, "page": "pcb", "quiet": True, "design": "", "board_started": False},
                        next_={"label": "Place parts", "act": "go:pcb", "run": "place"})
            st["pins_warning"] = warn
            st["readiness"] = ready
            st.update(board_open=board_open, board_open_kind=board_kind, cpl_flags=cpl_flags)
            return st
        gaps = _gate_gaps(project)
        has_pins = bool(gaps["open"] or gaps["unlisted"] or gaps["pads"] or gaps["nopad"])
        page = "sch" if has_pins or store.draft_parts(project) else ("checks" if design else "pcb")
        gate = {"blocked": True, "why": why, "page": page, "quiet": False, "design": design, "board_started": started}
        try:
            import readiness
            nc = readiness.unchecked_state(project)         # the check cannot say whether every net is routed: the page offers Make anyway (recorded as not checked)
            if nc and not design:
                gate["unchecked"] = {"code": nc["code"], "why": nc["why"]}
            if not design and readiness.reject_block(project):         # rejects are named with their own one-click button, whether or not the report was read in full
                gate["reject"] = readiness.drc_open(project)["by_class"]["JLC-reject"]
        except Exception:       # noqa: BLE001 - no offer is better than a wrong one
            pass
        if has_pins:
            gate["gaps"] = gaps
            gate["nc_proposal"] = store.nc_proposal(project)
        n_gaps = len(gaps["open"]) + len(gaps["unlisted"]) + len(gaps["pads"]) + len(gaps["nopad"])
        label = ("Check the board" if _pcb_content(project)[1] else "Route the board") if page == "pcb" else blocker_label(
            design=design, page=page, pins=n_gaps, draft=len(store.draft_parts(project)), linked=_altium_linked(project))
        if label == NO_PROJECT:        # the control that unblocks it is the Layout page's link / create button
            page = gate["page"] = "pcb"
        st = _stage("outputs", "blocked", why, "bad", len(gaps["open"]) + len(gaps["unlisted"]) + len(gaps["pads"]) + len(gaps["nopad"]) or 1, gate=gate,
                    next_={"label": label, "act": "go:" + page, "run": "route" if label == RUNS["route"] else ("drc" if label == RUNS["drc"] else None)})
        st["pins_warning"] = warn
        st["readiness"] = ready
        st.update(board_open=board_open, board_open_kind=board_kind, cpl_flags=cpl_flags)
        return st
    ex = model.get("exports") or []
    # an item an earlier step owns (the BOM's pins to check) never colours this dot: said once as plain text, with its owner named
    own_items = [i for i in ready["items"] if i["id"] not in NOT_OUTPUTS]
    own = {"items": own_items, "open": sum(i["count"] for i in own_items)}
    ready["owned_open"] = own["open"]
    theirs = [i for i in ready["items"] if i["id"] in NOT_OUTPUTS]
    waiting = ("; waiting on DFM: " + "; ".join(i["label"] for i in theirs)) if theirs else ""
    # E2E 21/12: once the files are made, the zip for JLC comes before DFM (DFM reads that zip): Next never skips it. Its click presses the
    # page's own zip button, so the gate is that button's (a blocked board keeps it disabled, with its reason)
    # A zip older than the outputs is made again first (live 21/12: Next said "Add a DFM report" over a zip of the earlier files). A clean
    # stage is passed over by derive_now, so a missing or old zip keeps this stage open (warn) with the zip as its one next step.
    zip_state = _order_zip_state(project)
    after = {"label": RUNS["jlc_zip"], "act": "go:outputs", "run": "jlc_zip"}
    if zip_state == "stale":
        after = {"label": RUNS["jlc_zip_again"], "act": "go:outputs", "run": "jlc_zip_again"}
    zip_why = {"missing": "the zip for JLC is not made yet", "stale": "the zip for JLC is older than these files: make it again before DFM"}.get(zip_state, "")
    if zip_state == "made":
        after = _go("checks", "Next: DFM")
    if not ex:
        st = _stage("outputs", "not_started", "Nothing generated yet", next_={"label": "Generate outputs", "act": "go:outputs", "run": "outputs"})
    else:
        old = [e for e in ex if (e.get("lineage") or {}).get("status") in ("stale", "edited")]
        if old:
            st = _stage("outputs", "issues", f"{_plural(len(old), 'file')} out of date with the design: export again", "warn", len(old), next_={"label": "Export again", "act": "go:outputs"})
        elif own["open"]:
            # green is for "nothing open", never for "files exist": the checks Outputs owns are named and counted; an earlier step's item is said once, plain
            st = _stage("outputs", "issues", f"{_plural(len(ex), 'file')} made; before you order: " + "; ".join(i["label"] for i in own["items"]) + waiting,
                        "bad" if any(i["id"] in ("drc_reject",) for i in own["items"]) else "warn", own["open"], next_=after)
        elif zip_why:
            st = _stage("outputs", "issues", _plural(len(ex), "file") + " made; " + zip_why + waiting, "warn", 1, next_=after)
        else:
            st = _stage("outputs", "clean", _plural(len(ex), "file") + waiting, next_=after)
    st["pins_warning"] = warn
    st["readiness"] = ready
    st.update(board_open=board_open, board_open_kind=board_kind, cpl_flags=cpl_flags)
    return st


def checks_stage(model):
    cs = model.get("checks") or []
    if not cs:
        return _stage("checks", "not_started", "No reports yet", next_={"label": "Add a DFM report", "act": "go:checks"})
    real = sum(int(c.get("triage_real") or 0) for c in cs)
    open_ = sum(int(c.get("triage_open") or 0) for c in cs)
    empty = sum(1 for c in cs if not c.get("triage_count"))
    fix = {"label": "Review the DFM report", "act": "go:checks"}
    if real:
        return _stage("checks", "issues", _plural(real, "real issue") + (f", {open_} to review" if open_ else ""), "bad", real + open_, next_=fix)
    if open_:
        return _stage("checks", "issues", f"{open_} to review", "warn", open_, next_=fix)
    if empty:       # a report whose findings were never read in is not a clean report
        return _stage("checks", "in_progress", _plural(len(cs), "report") + ", none of it triaged yet", "", 0, next_=fix)
    return _stage("checks", "clean", "All reviewed")


# ---------------------------------------------------------------- the model

def _pins_words(n):
    return f"{n} part's pins" if n == 1 else f"{n} parts' pins"


def _pins_waiting_count(project):
    """THE count of parts whose pins wait for a check: store.pins_to_resolve rows that can be decided now (what the BOM chip, the gate's
    warning and the agent count). None when it cannot be told: then nothing is said about it."""
    try:
        return sum(1 for r in store.pins_to_resolve(project) if r.get("decidable", True))
    except Exception:       # noqa: BLE001 - not known is not "zero parts wait", but nothing is invented either
        return None


def derive(project, model):
    """The stages of the project from the model dict built so far (+ the board log and the gate), and the one `now` list.
    Returns (stages, board_check, now)."""
    import board_results
    lt = board_results.latest(project)
    pcb_st = pcb_stage(project, model, lt)
    ra = routing_audit(project, routed=_pcb_routed(model, lt))
    if ra and ra.get("notices"):
        pcb_st["notices"] = list(ra["notices"])
    pins = _pins_waiting_count(project) or 0
    stages = [idea_stage(model), bom_stage(model, pins), sch_stage(project, model), pcb_st, rules_stage(project),
              outputs_stage(project, model), checks_stage(model)]
    idea = model.get("idea") or {}
    change = idea_change_summary(project, placed=_board_started(project, model)) if idea.get("confirmed") and idea.get("changed_since_confirm") else None
    now = derive_now(model, stages, pins, change)
    _mark_primary(stages, now)
    return stages, board_check_of(lt), now


IDEA_CHANGED_WHAT = "Idea changed after you confirmed it: re-confirm it"
IDEA_CHANGED_WHY = ("Board size and layer count from the requirements were already applied when you saved. Re-confirming only marks the idea confirmed. "
                    "Parts, schematic and layout are not changed or re-checked: look at them against what changed.")


def _layers_of(idea):
    """The layer count the newest requirement states (the rule store.sync_layers_from_idea applies at Save), or None."""
    import board_layers
    best, best_ts = None, ""
    for it in (idea or {}).get("agreed") or []:
        n = board_layers.from_text(it.get("topic"), it.get("text"))
        if n in board_layers.LAYER_CHOICES and str(it.get("ts") or "") >= best_ts:
            best, best_ts = n, str(it.get("ts") or "")
    return best


def _size_of(idea):
    b = (idea or {}).get("board") or {}
    return (b["width_mm"], b["height_mm"]) if b.get("width_mm") and b.get("height_mm") else None


def idea_change_summary(project, placed=False):
    """What changed in the idea since it was confirmed: {changes: [short phrases], touches: str} from store.idea_versions (the last version at or
    before idea.confirmed_at) against the saved idea; None when no such version exists or nothing differs (the caller then says it in general
    words). Layers and board size touch Layout and Rules; requirement items and the description touch BOM and Schematic (and Layout once the
    board was placed)."""
    import board_layers
    try:
        saved = store.load_idea(project)
        at = str(saved.get("confirmed_at") or "")
        prev = [v for v in store.idea_versions(project) if at and str(v.get("ts") or "") <= at and isinstance(v.get("idea"), dict)]
    except Exception:       # noqa: BLE001 - not known is the general text, never a guess
        return None
    if not prev:
        return None
    old = prev[-1]["idea"]
    board, items = [], []
    lo, ln = _layers_of(old), _layers_of(saved)
    if ln is not None and lo != ln:
        board.append(f"layers {lo if lo is not None else '?'}\u2192{ln}")
    so, sn = _size_of(old), _size_of(saved)
    if sn and so and so != sn:
        board.append(f"size {so[0]:g}\u00d7{so[1]:g}\u2192{sn[0]:g}\u00d7{sn[1]:g} mm")
    oa = {i.get("topic"): i for i in old.get("agreed") or []}
    na = {i.get("topic"): i for i in saved.get("agreed") or []}
    about_layers = lambda i: board_layers.from_text(i.get("topic"), i.get("text")) is not None       # noqa: E731 - said as "layers a\u2192b"
    for t in sorted(set(oa) | set(na), key=str):
        a, b = oa.get(t), na.get(t)
        if any(x and about_layers(x) for x in (a, b)) and board:
            continue
        if a is None:
            items.append(f"{t} added")
        elif b is None:
            items.append(f"{t} removed")
        elif (a.get("text"), a.get("status")) != (b.get("text"), b.get("status")):
            items.append(f"{t} edited")
    if (old.get("goal") or "") != (saved.get("goal") or ""):
        items.append("description edited")
    changes = board + items
    if not changes:
        return None
    touches = []
    if board:
        touches.append("Layout and Rules (" + ("layers" if any(c.startswith("layers") for c in board) else "") + (", " if len(board) > 1 else "")
                       + ("board size" if any(c.startswith("size") for c in board) else "") + ")")
    if items:
        touches.append(("BOM, Schematic and Layout" if placed else "BOM and Schematic") + " (requirements)")
    return {"changes": changes, "touches": "; ".join(touches)}


def _idea_changed_item(summary):
    if not summary:
        return _item("idea:changed", IDEA_CHANGED_WHAT, IDEA_CHANGED_WHY, "idea", tone="warn")
    ch = summary["changes"]
    shown = ", ".join(ch[:3]) + (f", and {len(ch) - 3} more" if len(ch) > 3 else "")
    why = (f"This touches: {summary['touches']}. Board size and layer count from the requirements were already applied when you saved. "
           "Re-confirming only marks the idea confirmed. Parts, schematic and layout are not changed or re-checked: look at them against what changed.")
    return _item("idea:changed", f"Changed since you confirmed: {shown}; re-confirm it", why, "idea", tone="warn")


def _item(id_, what, why, page, act=None, blocks=False, tone="", run=None):
    it = {"id": id_, "what": what, "why": why, "page": page, "act": act or "go:" + page, "blocks": bool(blocks), "tone": tone}
    if run:
        it["run"] = run         # the click starts this step (RUNS): only when the item says the next record's own words
    it["button"] = next_button({"run": run, "act": it["act"], "label": what})       # E2E 20/12 #1: the Next button's words, one rule
    return it


def idea_open_count(idea):
    """THE count of idea proposals waiting: exactly what the page's Accept all acts on (store.accept_all_proposed): requirements with status
    "proposed", a proposed description, and every board constraint not yet confirmed. The header, the draft bar, the Next line and the Now item read this one."""
    import constraints
    idea = idea or {}
    n = sum(1 for i in idea.get("agreed") or [] if i.get("status") == "proposed")
    if idea.get("goal_status") == "proposed" and str(idea.get("goal") or "").strip():
        n += 1
    return n + sum(1 for c in constraints.of(idea) if c.get("status") != "confirmed")


def derive_now(model, stages, pins=0, idea_change=None):
    """THE one list of what the student can do, ranked: 1 blockers (a stage that is blocked, or in a bad state), 2 proposals waiting on any
    page (idea proposals and drafts, proposed BOM parts), 3 parts whose pins wait for a check, 4 every other stage that has work left in
    stage order. An idea edited after it was confirmed is an item too (`idea:changed`): it stays in the list until re-confirmed and sits
    next to the top, but never first while another non-blocking item exists, so Next does not jump back to the Idea. The Schematic's
    ERC findings (which the student may accept) come last. Nothing here is a new fact: the stage rows, the idea, the proposals and the
    pins count the model holds."""
    by = {s["id"]: s for s in stages}
    idea = model.get("idea") or {}
    blockers, waiting, rest, last = [], [], [], []
    n_prop = idea_open_count(idea)
    draft = model.get("idea_draft") or {}
    changes = int(draft.get("changes") or 0) if draft.get("active") else 0
    idea_waiting = bool(n_prop or changes)
    if idea_waiting:
        what = f"{_plural(n_prop, 'idea proposal')} waiting" if n_prop else "Idea draft not saved yet"      # never the raw count of changed objects
        then = "confirm the idea" if not idea.get("confirmed") else "confirm it again"
        it = _item("idea:waiting", what, ("Accept or edit them on the Idea page, then " if n_prop else "Check it on the Idea page, then ") + then + " (that saves the draft too)", "idea", tone="warn")
        it["n"] = n_prop
        waiting.append(it)
    n_bom = sum(1 for p in model.get("proposals") or [] if p.get("status") == "pending" and p.get("kind", "bom") == "bom")
    if n_bom:
        pc = proposed_counts(model)
        what = f"{count_words(pc['lines'], pc['parts'])} proposed" if pc["lines"] else _plural(n_bom, "proposed change")       # only deletes waiting: no parts to count
        waiting.append(_item("bom:proposals", f"{what}, waiting for your approval", "Approve or dismiss them on the BOM page", "bom", tone="warn"))
    changed = bool(idea.get("confirmed") and idea.get("changed_since_confirm"))
    pins_item = _item("bom:pins", f"{_pins_words(pins)} to check", "Confirm them against the datasheet on the BOM page; this holds nothing back", "bom", tone="warn") if pins else None
    earlier_open = False        # N9: a stage later in ORDER is never the blocker (never red) while an earlier stage still has work: the real order leads
    for sid in ORDER:
        st = by.get(sid)
        if not st or st["state"] in ("clean", "done"):
            continue
        was_open = earlier_open
        if sid == "idea" and (idea_waiting or changed):
            continue                    # said by idea:waiting / idea:changed
        if sid == "bom" and ((pins_item and str(st.get("reason")).startswith("Library built,")) or (n_bom and st["state"] == "not_started")):
            continue                    # said by bom:pins / bom:proposals
        gate = st.get("gate") or {}
        real = (st["state"] == "blocked" and not gate.get("quiet")) or (st["state"] == "issues" and st.get("severity") == "bad")
        blocks = real and not was_open
        if st["state"] in ("not_started", "blocked") or real:       # only work that really comes first holds later stages back: warn-level issues and items said elsewhere do not
            earlier_open = True
        nxt = st.get("next") or {}
        if sid == "sch" and st["state"] == "in_progress" and nxt.get("run") == "erc":
            earlier_open = True         # E2E 21/12 (c): a drawn schematic whose ERC has not run comes before Layout: Next says "Run ERC", never "Route the board" over a page that says ERC has not been run
        act = nxt.get("act") or "go:" + sid
        page = act[3:] if act.startswith("go:") and act[3:] in LABELS else sid       # the page the step is on (a blocked Outputs says "Route the board": Layout)
        what = nxt.get("label") or LABELS[sid]
        if page != sid and what == f"Next: {LABELS[page]}":           # E2E 20/12 (b): a bare pointer to another page says that page's own step
            own = str(((by.get(page) or {}).get("next") or {}).get("label") or "")           # on DFM: "Add a DFM report", never "Next: DFM"
            what = own if own and not own.startswith("Next: ") else f"Go to {LABELS[page]}"
        if sid == "bom" and str(st.get("reason") or "").startswith("BOM approved"):
            what = st["reason"]           # E-M7: the one end state; its next step is added below, from the item that follows it
        elif sid == "bom" and what == "Review the BOM" and st.get("reason"):
            what = f"Review the BOM: {st['reason']}"           # E-#8: the item says why it stays, from the very state that keeps it
        why = st.get("reason") or ""
        if sid == "bom" and st.get("no_pn"):
            why += ". Ask the agent to find them at JLC (Find the missing part numbers on the BOM page); you approve each card as usual"
        elif sid == "rules" and blocks and (by.get("pcb") or {}).get("state") not in ("clean", "done"):
            # E2E 21/12: Rules ahead of Route is on purpose (the router reads its widths and clearances from the board's rules); said, not surprising
            why += ". This comes before Route: the router reads the track widths and clearances from these rules, so applying them first keeps the tracks within what JLC can make"
            what = f"{what} before you route"
        elif sid == "sch" and (by.get("bom") or {}).get("no_pn_placeholders") and (st.get("undrawn") or st["state"] == "not_started"):
            k = by["bom"]["no_pn_placeholders"]
            why += f". You can draw now, but {_plural(k, 'part')} with no part number {'is' if k == 1 else 'are'} then drawn as placeholders"
        item = _item("stage:" + sid, what, why, page, act, blocks,
                     "bad" if blocks else ("warn" if st.get("severity") == "bad" else (st.get("severity") or "")),
                     nxt.get("run") if what == nxt.get("label") else None)
        if blocks:
            blockers.append(item)
        elif sid == "sch" and st["state"] == "issues":
            last.append(item)
        else:
            rest.append(item)
    non = waiting + ([pins_item] if pins_item else []) + rest + last
    if changed:
        non.insert(min(1, len(non)), _idea_changed_item(idea_change))
    out = blockers + non
    if out and out[0]["id"] == "stage:bom" and out[0]["what"].startswith("BOM approved"):       # E-M7: ONE next step, the item that comes after
        # E2E 20/12 #2: "Next:" never names the stage that is done (an item that only points back to the BOM is skipped)
        then = next((n for n in out[1:] if n["page"] != "bom" and n["what"] not in (LABELS["bom"], "Next: BOM")), None)
        step = (then or {}).get("what") or ((by.get("bom") or {}).get("next") or {}).get("label") or "Schematic"
        out[0]["what"] = f"{out[0]['what']}. Next: {str(step).removeprefix('Next: ')}"
        if then:        # E2E 21/12: the words say the next step, so the button goes there too (never "Next: write the schematic" beside "Go to BOM")
            out[0].update({k: then[k] for k in ("page", "act", "button") if k in then})
            if then.get("run"):
                out[0]["run"] = then["run"]
            else:
                out[0].pop("run", None)
    return out


def _mark_primary(stages, now=None):
    """primary = the stage of now[0], so the header, the rail and every Next agree. (Before: the first stage that was not clean.)"""
    if now is None:
        now = derive_now({}, stages, 0)
    page = now[0]["page"] if now else None
    for s in stages:
        s["primary"] = s["id"] == page


_CONVERSATION_LOG = re.compile(r"usage-log|chat|conversation|thread|session", re.I)    # written on every chat line / click: no stage is made from them


def rev(project):
    """A digest of what the stages are made from: name, size and mtime_ns of the logs, the idea files, the netlist, the library
    manifest, the rule files, the check reports and the linked PcbDoc. Stat only, never a read: this runs on every poll."""
    pdir = store.pdir(project)
    paths = []
    try:
        paths += [p for pat in ("*.jsonl", "idea*.json", "rules*.json", "project.json") for p in pdir.glob(pat)
                  if not _CONVERSATION_LOG.search(p.name)]
        paths += list((pdir / "netlist").glob("*")) + list((pdir / "checks").glob("*/*.json")) + list((pdir / "exports").glob("*"))
        paths.append(pdir / "library" / "manifest.json")
    except OSError:
        pass
    pcb = _linked_pcb(project)
    if pcb:
        paths.append(pcb)
    rows = []
    for p in paths:
        st = _stat(p)
        if st:
            rows.append((str(p.name), p.parent.name, st[0], st[1]))
    return hashlib.sha1(json.dumps(sorted(rows)).encode("utf-8")).hexdigest()[:16]


def _erc(project):
    """Altium's own ERC result of the schematic (erc_results.public), or None when it was never run / cannot be read: the page then shows no count."""
    try:
        import erc_results
        return erc_results.public(project)
    except Exception:       # noqa: BLE001 - never a guess: no result, so no count
        return None


def _mcp_checks(project):
    """Offline MCP second-opinion findings from the last draw-schematic run (information only, never blocking), or None."""
    try:
        from mcpcheck import runner as mcp_runner
        return mcp_runner.public(project)
    except Exception:       # noqa: BLE001 - never blocks model build
        return None


def _net_facts(project):
    """net_count (distinct net names of the netlist, None without one) and net_has_nc, from one walk of the sheets."""
    names = store.net_names(project)
    return {"net_count": len(names) or None, "net_has_nc": any(pinnames.is_nc_net(n) for n in names)}


@ext.register("model")
def _model(project, model):
    import board_results
    stages, chk, now = derive(project, model)
    ra = routing_audit(project, routed=_pcb_routed(model, board_results.latest(project)))
    return {"rev": rev(project), "stages": stages, "now": now, "stage_sheets": sheets_counts(model), **_net_facts(project), "board_check": chk,
            "routing_audit": ra, "nc_proposal": store.nc_proposal(project), "draft": draft_summary(project), "erc": _erc(project),
            "mcp_checks": _mcp_checks(project)}


@ext.register("post")
def _post(handler, path, body):
    """POST /api/nc/mark {items?: [{sheet, ref, num}], net?}: mark the open and unlisted pins and the footprint pads NC (all of them without
    items, except shell / exposed / duplicate pads; the UI always sends the exact list it shows). With items, net sets that net (GND or one
    the design has) instead of NC: the click that connects a shell pad to GND or a duplicate pad to its twin's net. POST /api/nc/approve {items?}: the student's one click on the agent's NC proposal (items = the
    ones left ticked; none = all). POST /api/nc/dismiss: drop the proposal."""
    if path not in ("/api/nc/mark", "/api/nc/approve", "/api/nc/dismiss"):
        return None
    project = handler.project()
    items = body.get("items") if isinstance(body, dict) else None
    if items is not None and not (isinstance(items, list) and all(isinstance(i, dict) for i in items)):
        raise ext.HTTPError(400, "\"items\" must be a list of {sheet, ref, num}")
    if path == "/api/nc/dismiss":
        store.clear_nc_proposal(project)
        return {"ok": True}
    net = str(body.get("net") or "NC").strip() if isinstance(body, dict) else "NC"
    if net != "NC" and (path != "/api/nc/mark" or items is None):
        raise ext.HTTPError(400, "\"net\" other than NC is only for /api/nc/mark with the listed pins")
    try:
        res = store.approve_nc(project, items) if path == "/api/nc/approve" else store.mark_pins_nc(project, items, net=net, bulk=bool(isinstance(body, dict) and body.get("bulk")))
    except ValueError as exc:
        raise ext.HTTPError(400, str(exc))
    return {"ok": True, **res}
