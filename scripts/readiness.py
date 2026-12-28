"""Before you order: what is still open, counted from what was read back, never from "the step ran" (R2, ACCEPTANCE W33, U3, U7).

    summary(project) -> {"ready": bool, "open": n, "items": [{id, label, count, state, page, why}], "drc": drc_open(project)}

Every number comes from a record of the real artifact: the design rule check Altium wrote for the PcbDoc as it is now (board-log.jsonl,
read back with the PcbDoc sha256), the BOM's pin evidence records, and the requirement rows. A check with no evidence, a check on
an older PcbDoc and a check read only in part are all OPEN, with their state named, and never green. Green (ready) needs every
item at zero and the DRC checked, complete and on the current file.

DRC classes: JLC-reject (a short circuit, an unrouted net: the board is wrong whatever the fab says), cosmetic (silkscreen
rules), and by the value Altium measured on each line against pcb-capabilities.en.md: JLC-reject below the fab minimum, JLC-accept
at or above it. A line with no measured value, or of a rule with no fab number, is unclassified and counts as open.
"""
import re
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import store  # noqa: E402

CLASSES = ("JLC-reject", "JLC-accept", "cosmetic", "unclassified")
_REJECT = ("short-circuit", "un-routed net", "unrouted net")
_COSMETIC = ("silk to silk", "silk to solder mask", "silk to board outline")


def _short(rule):
    """The rule as Altium names it before its parameters: 'Clearance Constraint (Gap=...)' -> 'Clearance Constraint'."""
    return re.split(r"\s*[(:]", str(rule), maxsplit=1)[0].strip()


def drc_class(rule):
    s = _short(rule).lower().replace(" constraint", "")
    if any(s.startswith(x) for x in _REJECT):
        return "JLC-reject"
    if s.startswith("silk") or any(s.startswith(x) for x in _COSMETIC):
        return "cosmetic"
    return "unclassified"


# F-H(a): the fab minima of shared/reference/jlc/pcb-capabilities.en.md, mm
_MASK_BRIDGE_MM, _RING_MM, _EDGE_MM, _VIA_HOLES_MM, _PAD_HOLES_MM = 0.10, 0.15, 0.2, 0.2, 0.45
_TRACK_MM = {2: 0.10, 4: 0.09}          # min track and space, 1 oz
_PAD_SPACE_MM = {"pad-pad": 0.15, "pad-track": 0.10, "arc-pad": 0.10}          # SMD pad to pad of different nets; pad to track
_MEASURED = (re.compile(r"\((?:([\d.]+)\s*(mil|mm)|Collision)\s*<"), re.compile(r"Actual (?:Width|Size|Hole Size)\s*=\s*([\d.]+)\s*(mil|mm)", re.I),
             re.compile(r"\[([\d.]+)\s*(mil|mm)\]\s*$"))


def _measured_mm(line):
    """The value Altium measured on one violation line, in mm (a collision is 0), or None."""
    for rx in _MEASURED:
        m = rx.search(line.strip())
        if m:
            return 0.0 if not m.group(1) else float(m.group(1)) * (0.0254 if m.group(2) == "mil" else 1.0)
    return None


def _track_limit(layers, mm):
    """The 1 oz track and space minimum; with the layer count unknown, None for a value the two columns judge differently."""
    if layers in _TRACK_MM:
        return _TRACK_MM[layers]
    return None if _TRACK_MM[4] - 1e-6 <= mm < _TRACK_MM[2] - 1e-6 else _TRACK_MM[2]


_ON_SILK = re.compile(r"Between.*on\s+(?:Top|Bottom)\s+Overlay", re.I)


def _on_silk(line):
    """True for a violation line whose named object (text, track, arc ...) is on an Overlay layer: silkscreen is printed, never cut."""
    return bool(_ON_SILK.search(line))


def line_class(line, layers=None):
    """The class of one violation line ("Rule: text"). A line without a measured value, or of a rule JLC publishes no number for here,
    is unclassified: never guessed."""
    by_rule = drc_class(line)
    if by_rule != "unclassified":
        return by_rule
    mm = _measured_mm(str(line))
    if mm is None:
        return "unclassified"
    s = _short(line).lower().replace(" constraint", "")
    if s.startswith(("board clearance", "board outline clearance")) and _on_silk(str(line)):
        return "cosmetic"          # silkscreen over the outline is printed, not cut: the fab does not reject the board for it
    if s.startswith("minimum solder mask sliver"):
        limit = _MASK_BRIDGE_MM
    elif s.startswith("minimum annular ring"):
        limit = _RING_MM
    elif s.startswith(("board clearance", "board outline clearance")):
        limit = _EDGE_MM
    elif s.startswith("width"):
        limit = _track_limit(layers, mm)
    elif s.startswith(("clearance", "hole to hole")):          # JLC's spacing minimum depends on what the two objects are
        from checks import drc_origin
        pair = drc_origin.pair(str(line).split(": ", 1)[-1])
        if s.startswith("hole to hole"):
            limit = {"pad-pad": _PAD_HOLES_MM, "via-via": _VIA_HOLES_MM}.get(pair)
        else:
            limit = _track_limit(layers, mm) if pair in ("track-track", "arc-track", "arc-arc") else _PAD_SPACE_MM.get(pair)
            if limit is None and mm >= max(_PAD_SPACE_MM.values()) - 1e-6:
                return "JLC-accept"       # a pair of objects this table has no number for: still above the largest spacing minimum of the fab, so it accepts it
    else:
        return "unclassified"
    if limit is None:
        return "unclassified"
    return "JLC-reject" if mm < limit - 1e-6 else "JLC-accept"


def classify(rules, violations, total=None, layers=None, measured=True):
    """{class: count} of one report. rules: {rule: count}; violations: the report's lines. A counted violation with no line keeps the
    rule's own class (unclassified unless the rule alone says it), and the classes always sum to the larger of total and the rules."""
    lines = {}
    for v in violations or []:
        lines.setdefault(_short(v), []).append(v)
    counts = {}
    for k, n in (rules or {}).items():
        if n:
            counts[_short(k)] = counts.get(_short(k), 0) + n
    out = {c: 0 for c in CLASSES}
    for k, n in counts.items():
        got = lines.get(k, [])[:n]
        for v in got:
            out[line_class(v, layers) if measured else drc_class(k)] += 1
        out[drc_class(k)] += n - len(got)
    listed = sum(counts.values())
    if isinstance(total, int) and total > listed:
        out["unclassified"] += total - listed           # a count the rule table does not explain is never dropped
    return out


_BROKEN_WORDS = (("un-routed net", "open connection"), ("short-circuit", "short"))       # rule kinds that block outputs but are no fab-minimum problem


def broken_words(rule, n):
    """"2 open connections: the board would not work as drawn" for a connectivity rule (open connection, short), else None. By rule kind."""
    s = _short(rule).lower().replace(" constraint", "")
    for key, noun in _BROKEN_WORDS:
        if s.startswith(key) or (key == "un-routed net" and s.startswith("unrouted net")):
            return f"{n} {noun}{'' if n == 1 else 's'}: the board would not work as drawn"
    return None


def broken_count(rules):
    """How many violations of the connectivity rules (open connections, shorts) a {rule: count} table holds."""
    return sum(n for k, n in (rules or {}).items() if n and broken_words(k, n))


def class_words(by_class, not_routed=0, broken=0):
    """"1 JLC-reject, 2 JLC-accept, 0 cosmetic" (and the unclassified ones when there are any). not_routed: Un-Routed Net violations on a board
    that has no copper yet: they are "not routed yet", said apart, never counted as JLC-reject. broken: open connections and shorts: they block
    outputs, but they are not below any fab minimum, so they are said apart too."""
    by = dict(by_class)
    if not_routed:
        by["JLC-reject"] = max(0, by["JLC-reject"] - not_routed)
    broken = max(0, broken - not_routed)
    broken = min(broken, by["JLC-reject"])
    by["JLC-reject"] -= broken
    out = ", ".join(f"{by[c]} {c}" for c in CLASSES if c != "unclassified" or by[c])
    return (out + (f", {not_routed} not routed yet" if not_routed else "")
            + (f", {broken} open connection(s) or short(s): the board would not work as drawn" if broken else ""))


def unrouted_count(rules):
    """How many Un-Routed Net violations a {rule: count} table holds."""
    return sum(n for k, n in (rules or {}).items() if n and _short(k).lower().replace(" constraint", "") in ("un-routed net", "unrouted net"))


def board_routed(project):
    """False only when the PcbDoc is known to have no copper yet (placed, not routed). Unknown is True: nothing is relabelled on a guess."""
    try:
        import stages
        got = stages._pcb_read(project)
        if got is None or not got[0]:       # not linked, unreadable, or no parts: nothing is known about the copper
            return True
        return bool(got[1])
    except Exception:       # noqa: BLE001
        return True


def board_has_copper(project):
    """True only when the PcbDoc was read and has routed tracks. An unreadable board is not known to hold copper (no confirm before a first route)."""
    try:
        import stages
        got = stages._pcb_read(project)
        return bool(got and got[0] and got[1])
    except Exception:       # noqa: BLE001
        return False


def usual_board(project):
    """True for a 1 oz board with a mask colour whose minimum dam is 0.10 mm: the only case the measured limits above are for."""
    try:
        import jlc_preset
        import project as projects_mod
        v = jlc_preset.variant(projects_mod.board(project))
        return float(v["copper_oz"]) <= 1 and v["mask_colour"] not in ("black", "white")
    except Exception:       # noqa: BLE001 - settings that cannot be read judge nothing
        return False


def _plain(rule):
    """The rule name the Findings list uses: _short without ' Constraint'."""
    return _short(rule).replace(" Constraint", "").strip()


def accepted_rules(project, sha):
    """{short rule: {count, reason, anyway}} of the DRC findings the student accepted for the PcbDoc with this sha256 (an accepted finding
    holds for the file it was accepted on only)."""
    try:
        import ledger
        doc = ledger.load(project)
    except Exception:       # noqa: BLE001 - an unreadable ledger accepts nothing
        return {}
    out = {}
    for it in doc.get("items") or []:
        rule = (it.get("check") or {}).get("rule")
        if it.get("kind") == "drc" and it.get("state") == "accepted" and rule and (it.get("accepted_sha256") or "") == (sha or ""):
            out[_plain(rule)] = {"count": it.get("count"), "reason": it.get("reason") or "", "anyway": bool(it.get("accepted_anyway"))}
    return out


def drc_open(project):
    """The design rule check of the PcbDoc as it is now:
    {state: not_checked|stale|partial|checked, total, by_rule, by_class, pcb_sha256, scope, why}. The counts are Altium's own report
    (every rule it ran), so the scope says which rules and how many violations; `by_class` plus `not_routed` sums to `total`."""
    try:
        import board_results
        chk = (board_results.latest(project) or {}).get("board_check")
    except Exception:       # noqa: BLE001 - no readable log is no check
        chk = None
    out = {"state": "not_checked", "total": None, "by_rule": {}, "by_class": {c: 0 for c in CLASSES}, "not_routed": 0, "pcb_sha256": "", "scope": "",
           "why": "no design rule check of the PcbDoc is on record"}
    if not chk:
        return out
    d = chk.get("drc") or {}
    rules = {}
    for k, n in (d.get("rules") or {}).items():
        if n:
            rules[_short(k)] = rules.get(_short(k), 0) + n
    total = d.get("total")
    try:
        import project as projects_mod
        layers = projects_mod.layers(project)
    except Exception:       # noqa: BLE001 - a value the 2 and 4 layer minima judge differently stays unclassified
        layers = None
    acc = accepted_rules(project, chk.get("pcb_sha256") or "")
    all_rules = d.get("rules")
    all_viol = d.get("violations")
    if acc:       # a rule the student accepted for this very file is no longer open: the same set everywhere (gate, order note, rail)
        gone = sum(n for k, n in rules.items() if _plain(k) in acc)
        all_rules = {k: n for k, n in (all_rules or {}).items() if _plain(k) not in acc}
        all_viol = [v for v in all_viol or [] if _plain(v) not in acc]
        rules = {k: n for k, n in rules.items() if _plain(k) not in acc}
        if isinstance(total, int):
            total = max(0, total - gone)
    by_class = classify(all_rules, all_viol, total, layers, usual_board(project))
    measured = usual_board(project)
    reject_by_rule = {}            # W9: how many JLC-reject lines each rule holds (a sliver rule is a reject only by its measured lines)
    for k, n in rules.items():
        got = classify({k: n}, all_viol, None, layers, measured)["JLC-reject"]
        if got:
            reject_by_rule[k] = got
    not_routed = 0
    if not board_routed(project):       # placed, no copper yet: unrouted nets are "not routed yet" (the route gate, one click: Route), not JLC-reject
        not_routed = min(unrouted_count(rules), by_class["JLC-reject"])
        by_class["JLC-reject"] -= not_routed
        reject_by_rule = {k: v for k, v in reject_by_rule.items() if not unrouted_count({k: v})}
    out.update(reject_by_rule=reject_by_rule, not_routed=not_routed, total=total, by_rule=rules, by_class=by_class, pcb_sha256=chk.get("pcb_sha256") or "",
               accepted=[{"rule": k, **v} for k, v in acc.items()],
               scope=f"Altium design rule check, {len(rules)} rule(s) with violations, {total} violation(s) in all"
               + (f"; {len(acc)} accepted rule(s) not counted" if acc else ""))
    if chk.get("stale"):
        out.update(state="stale", why="the PcbDoc changed since this check: it says nothing about the file as it is now")
    elif d.get("complete") is False:
        out.update(state="partial", why="the check report was not read in full, so the counts are a lower bound")
    elif not isinstance(total, int):
        out.update(state="partial", why="the check gave no total")
    else:
        out.update(state="checked", why="")
    return out


def check_id(project):
    """What a Make anyway decision is tied to: the PcbDoc sha256 of the latest board check, or - when the check recorded none - the time of that
    check and how many checks the log holds, so a decision never carries over to another check just because both lack a hash."""
    try:
        import board_results
        recs = board_results.records(project)
        chk = (board_results.latest(project) or {}).get("board_check") or {}
        n = sum(1 for r in recs if r.get("ok") and r.get("drc") and r["drc"].get("total") is not None)
        return chk.get("pcb_sha256") or f"ts:{chk.get('ts')}/{n}"
    except Exception:       # noqa: BLE001
        return ""


def unchecked_pin_lines(project, bom=None):
    """The BOM lines (buyable, on the board) whose pins no datasheet pin table checked and no student accepted: store.pins_waiting_lines,
    the same set as the Unverified list and the BOM tag; do-not-buy and DNP lines left out."""
    return [l["key"] for l in store.pins_waiting_lines(project, bom) if not l.get("dnp") and not l.get("nobuy")]


def lines_without_supplier_pn(project, bom=None):
    """The BOM lines whose row in the JLC BOM csv has an empty "LCSC Part #": exactly export_bom.table("jlc")["needs_lcsc"] (a line that is DNP by
    flag or text, or whose refs are on no drawn sheet, is not in the csv and so is no open check). Do-not-buy lines are left out too.
    Generic: read from the line, never from a part or a name."""
    lines = store.bom(project, write=False) if bom is None else bom
    nobuy = {l["key"] for l in lines if l.get("nobuy")}
    try:        # the csv table whenever it can be built, even when the caller passes the model's lines: one source with the JLC BOM csv
        from skills import export_bom
        return [k for k in export_bom.table(project, "jlc")["needs_lcsc"] if k not in nobuy]
    except Exception:       # noqa: BLE001 - the table cannot be read: the line's own state is the fallback
        pass
    try:
        from skills.export_bom import is_dnp
    except Exception:       # noqa: BLE001
        def is_dnp(l):
            return bool(l.get("dnp"))
    out = []
    for l in lines:
        if not l.get("refs") or is_dnp(l) or l.get("nobuy"):
            continue
        if not str(l.get("lcsc") or l.get("code") or "").strip():
            out.append(l["key"])
    return out


def open_conditions(project):
    """Confirmed requirements that are not met on the board as it is now (violated, or unverifiable because the board was not
    measured or changed since)."""
    try:
        import constraints
        return [r for r in constraints.requirement_rows(project) if r.get("status") != "met"]
    except Exception as e:       # noqa: BLE001 - the conditions could not be read: that is not "0 open", it is unchecked, with the reason
        return [{"id": UNREAD, "status": "not_checked", "why": f"{type(e).__name__}: {e}"[:200]}]


UNREAD = "conditions_unread"


def board_state(project):
    """{"text", "kind"} of the board's own open state, whatever Make anyway says. kind: "" (copper complete, nothing open), "unfinished"
    (nets really unrouted, or not checked, or a JLC-reject nobody passed) or "accepted" (the only open items were passed by the student's
    Make anyway: said as accepted risks, never as the board being unfinished). Unrouted nets are always "unfinished", with their count."""
    parts, accepted = [], []
    st = {}
    try:
        st = store.route_state(project)
        if not st["ready"]:
            if st.get("unchecked") and readiness_unchecked_passed(project):
                accepted.append("routing not checked: " + st["why"])
            else:
                parts.append(st["why"])
    except Exception:       # noqa: BLE001 - not known is said by the gate, not invented here
        pass
    try:
        d = drc_open(project)
        rej = d["by_class"]["JLC-reject"] if d["state"] in ("checked", "partial") else 0
        nr = d.get("not_routed") or 0
        if nr and not st.get("unrouted"):
            parts.append(f"{nr} net(s) not routed yet")
        if rej > (0 if nr else (st.get("unrouted") or 0)):
            (accepted if override_current(project) else parts).append(f"{rej} DRC violation(s) JLC would reject")
    except Exception:       # noqa: BLE001
        pass
    if parts:
        return {"text": "; ".join(p for p in parts if p), "kind": "unfinished"}
    if accepted:
        return {"text": "made with accepted risks: " + "; ".join(accepted), "kind": "accepted"}
    return {"text": "", "kind": ""}


def readiness_unchecked_passed(project):
    try:
        return bool(unchecked_override_current(project))
    except Exception:       # noqa: BLE001
        return False


def board_open(project):
    """The board's own open state in words ("" when the copper is complete and nothing is open): a file made from such a board is never
    plain "Current", and the order manifest names it. Overrides open the gate, not the board."""
    return board_state(project)["text"]


def _conditions_words(project, conds):
    """The open conditions in the student's words (the requirement's own text, not its internal id), with when the board was last measured:
    "4 mounting holes, 3.2 mm (the board changed since it was last measured); J1 at the top edge (violated: ...)"."""
    at = ""
    try:
        import constraints
        at = str((constraints.load_facts(project) or {}).get("measured_at") or "").replace("T", " ")[:16]
    except Exception:       # noqa: BLE001 - the time is a detail: the conditions are still named
        pass
    parts = []
    for r in conds[:12]:
        text = str(r.get("need") or r.get("id") or "").strip()
        state = str(r.get("measured") or "").strip() if r.get("status") == "unverifiable" else f"not met: {r.get('measured')}" if r.get("measured") else "not met"
        parts.append(f"{text} ({state})" if state else text)
    more = f"; and {len(conds) - 12} more" if len(conds) > 12 else ""
    return "; ".join(parts) + more + (f". The board was last measured {at}" if at else "")


def requirement_total(project):
    """How many confirmed requirements the board has to meet (None when they could not be read): "0 open" means "all met" only when this is above 0."""
    try:
        import constraints
        return len(constraints.requirement_rows(project))
    except Exception:       # noqa: BLE001 - unread is not zero
        return None


def summary(project, bom=None):
    drc = drc_open(project)
    items = []
    if drc["state"] != "checked":
        items.append({"id": "drc_state", "label": "Board check " + drc["state"].replace("_", " "), "count": 1, "state": drc["state"],
                      "page": "pcb", "why": drc["why"]})
    rej, unc, cos = drc["by_class"]["JLC-reject"], drc["by_class"]["unclassified"], drc["by_class"]["cosmetic"]
    if rej:
        items.append({"id": "drc_reject", "label": f"{rej} DRC violation(s) JLC would reject", "count": rej, "state": "open", "page": "pcb",
                      "why": "short circuits and unrouted nets"})
    if drc.get("not_routed"):
        items.append({"id": "not_routed", "label": f"{drc['not_routed']} net(s) not routed yet", "count": drc["not_routed"], "state": "open", "page": "pcb",
                      "why": "the board has no copper yet: press Route board"})
    if unc:
        items.append({"id": "drc_unclassified", "label": f"{unc} DRC violation(s) not classified", "count": unc, "state": "open", "page": "pcb",
                      "why": "no measured size on record: nobody has said whether JLC accepts them"})
    if cos:
        items.append({"id": "drc_cosmetic", "label": f"{cos} cosmetic DRC violation(s)", "count": cos, "state": "open", "page": "pcb", "why": ""})
    nc = unchecked_state(project)
    if nc:
        items.append({"id": "route_unchecked", "label": "Routing not checked: " + nc["why"], "count": 1, "state": "not_checked", "page": "pcb",
                      "why": nc["why"], "made_anyway": nc["made_anyway"]})
    pins = unchecked_pin_lines(project, bom)
    if pins:
        items.append({"id": "unverified_parts", "label": f"{len(pins)} part(s) with pins not checked against a datasheet", "count": len(pins),
                      "state": "open", "page": "checks", "why": ", ".join(pins[:12])})
    nopn = lines_without_supplier_pn(project, bom)
    if nopn:
        items.append({"id": "no_supplier_pn", "label": f"{len(nopn)} BOM line(s) without a supplier part number", "count": len(nopn), "state": "open",
                      "page": "bom", "lines": nopn, "why": ", ".join(nopn[:12]) + ": the JLC BOM has an empty LCSC Part # for them (Find a part for each line)"})
    conds = open_conditions(project)
    if conds and conds[0].get("id") == UNREAD:
        items.append({"id": "open_conditions", "label": "Requirement conditions not checked", "count": 1, "state": "not_checked", "page": "pcb",
                      "why": "the requirement rows could not be read: " + str(conds[0].get("why"))})
    elif conds:
        items.append({"id": "open_conditions", "label": f"{len(conds)} requirement condition(s) not met or not measured",
                      "count": len(conds), "state": "open", "page": "pcb", "why": _conditions_words(project, conds)})
    return {"ready": not items, "open": sum(i["count"] for i in items), "items": items, "drc": drc, "requirement_total": requirement_total(project),
            "made_anyway": made_anyway_state(project)}


def made_anyway_state(project):
    """What the student's Make anyway covers on the board as it is now, straight from the stored records (None when there is none):
    {"reject": {count, open_by_rule, ts} | None, "unchecked": {reason, ts} | None}. The pages word it; nothing is recomputed here."""
    try:
        rej, unc = override_current(project), unchecked_override_current(project)
    except Exception:       # noqa: BLE001 - no record shown is better than a wrong one
        return None
    if not rej and not unc:
        return None
    return {"reject": {"count": rej.get("reject"), "open_by_rule": dict(rej.get("open_by_rule") or {}), "ts": rej.get("ts")} if rej else None,
            "unchecked": {"reason": unc.get("reason") or "", "ts": unc.get("ts")} if unc else None}


def manifest_block(project):
    """What the order manifest states about the open DRC items: the same numbers the Outputs page shows, for the PcbDoc sha256 they
    were counted on, with the scope. Class counts and the per-rule counts both sum to the total."""
    drc = drc_open(project)
    nc = unchecked_state(project)
    state = "partly checked" if nc and drc["state"] == "checked" else drc["state"]       # never "checked" next to a list of what was not checked
    return {"state": state, "pcb_sha256": drc["pcb_sha256"], "total": drc["total"], "scope": drc["scope"] or drc["why"],
            "drc_open_by_rule": drc["by_rule"], "drc_by_class": drc["by_class"], "drc_not_routed": drc.get("not_routed", 0),
            # what the check did NOT cover, in words, for the order note and the manifest: "not checked", never a pass
            "not_checked": ([{"what": "routing completeness (Un-Routed Net rule)", "reason": nc["why"], "made_anyway": nc["made_anyway"]}] if nc else [])}


# ---------------------------------------------------------------- "make anyway": a per-run decision that names what stays open
OVERRIDE = "outputs-override.json"


def _override_path(project):
    return store.pdir(project) / OVERRIDE


def override_current(project):
    """The Make anyway record when it covers the check as it is now (same PcbDoc sha256, same JLC-reject count), else None. It is not used
    up by a run: Generate outputs and the Gerber zip both read it, so the zip step is not refused after the files were made. A new
    PcbDoc or a different count ends it, and the student is asked again."""
    drc = drc_open(project)
    if drc["state"] not in ("checked", "partial") or not drc["by_class"]["JLC-reject"]:
        return None
    try:
        rec = store.json.loads(_override_path(project).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if rec.get("check_id") == check_id(project) and rec.get("reject") == drc["by_class"]["JLC-reject"]:
        return rec
    return None


def reject_block(project):
    """"" when no JLC-reject DRC item is open on the current PcbDoc, or the student pressed Make anyway for exactly this check; else
    the refusal, with the count and the way past it. (Unrouted nets are route_block's: this adds the other rejects, e.g. shorts.)"""
    drc = drc_open(project)
    n = drc["by_class"]["JLC-reject"] if drc["state"] in ("checked", "partial") else 0       # listed rejects count whatever the read of the report
    if not n:
        return ""
    if override_current(project):
        return ""
    rules = ", ".join(f"{k} {v}" for k, v in drc["by_rule"].items() if drc_class(k) == "JLC-reject")
    rules = f" ({rules})" if rules else ""
    part = " (the report was not read in full, so there may be more)" if drc["state"] == "partial" else ""
    return (f"Not made yet: the board check has {n} violation(s) JLC would reject{rules}{part}. Fix them on the Layout page, "
            "or use Make anyway under Before you order on the Outputs page: the files are made once and the order note lists these open items.")


def make_anyway(project):
    """The student's one-run decision: remember which check (PcbDoc sha256, reject count) it covers and which items stay open."""
    drc = drc_open(project)
    rec = {"ts": store.now(), "pcb_sha256": drc["pcb_sha256"], "check_id": check_id(project), "reject": drc["by_class"]["JLC-reject"],
           "open_by_rule": dict(drc.get("reject_by_rule") or {})}
    store._write_text(_override_path(project), store.json.dumps(rec, indent=2))
    return rec


# The second Make anyway: the board check cannot say whether every net is routed (it did not run the Un-Routed Net rule, or its report was not
# read in full). The student may make the files all the same; the decision covers this PcbDoc and this very reason, and every record the run
# leaves (order note, manifest, readiness card) says "not checked: <reason>", never that the board passed. The rules import cannot re-enable
# the Un-Routed Net rule (it writes only the kinds in bridge.RULE_PROPS), so Make anyway is the one way on besides routing and checking again.
UNCHECKED_OVERRIDE = "outputs-unchecked-override.json"


def _unchecked_path(project):
    return store.pdir(project) / UNCHECKED_OVERRIDE


def unchecked_state(project):
    """{code, why, made_anyway} when the board check cannot tell whether every net is routed, else None."""
    try:
        st = store.route_state(project)
    except Exception:       # noqa: BLE001 - a state that cannot be read offers nothing
        return None
    if not st.get("unchecked"):
        return None
    return {"code": st["unchecked"], "why": st["why"], "made_anyway": bool(unchecked_override_current(project))}


def unchecked_override_current(project):
    """The record when the student pressed Make anyway for this very unchecked state on this PcbDoc, else None."""
    try:
        st = store.route_state(project)
        rec = store.json.loads(_unchecked_path(project).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if st.get("unchecked") and rec.get("code") == st["unchecked"] and rec.get("check_id") == check_id(project):
        return rec
    return None


def make_anyway_unchecked(project):
    """Record the decision for the unchecked state as it is now; None when nothing is unchecked."""
    st = store.route_state(project)
    if not st.get("unchecked"):
        return None
    rec = {"ts": store.now(), "code": st["unchecked"], "reason": st["why"], "pcb_sha256": drc_open(project)["pcb_sha256"], "check_id": check_id(project),
           "status": "not checked"}
    store._write_text(_unchecked_path(project), store.json.dumps(rec, indent=2))
    return rec


def consume_override(project):
    """The recorded decision that covers the check now (for the manifest of the run that just made the files), or None. Not removed here:
    the zip step after the files must pass the same gate; the record lapses by itself when the PcbDoc or the count changes."""
    return override_current(project)
