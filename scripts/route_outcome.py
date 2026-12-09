"""U4: a rejected route is not a dead end. The route step puts the board file back when Altium's check finds new problems; this module
turns that answer into the end message the student reads:

  * the cause in words, as object pairs with a count that is the number of NEW violation lines of the rejecting check;
  * "restored from backup", said only when the backup's sha256 equals the PcbDoc on disk now (read here, not taken from a flag);
  * at least one next action, and a ledger item for the problems so they do not live in the chat only.

Nothing here talks to Altium. `build` reads the step's result dict and two files.
"""
import collections
import hashlib
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import violation_pairs as vp  # noqa: E402

_RULE_WORDS = {"Clearance": "clearance", "Short-Circuit": "short", "Un-Routed Net": "unrouted connection", "Width": "track width",
               "Minimum Annular Ring": "annular ring", "Board Outline Clearance": "board edge clearance",
               "Silk To Solder Mask Clearance": "silk over a pad", "Hole To Hole Clearance": "hole spacing"}


def sha256_of(path):
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""


def _rose(res):
    """{rule: True} for the rules whose count in Altium's check rose, the way the bridge decides (bridge.route_on drc_problems). None when
    the result carries no counts (an older answer): the line difference alone is used then."""
    after = {vp.rule_of(k): int(v or 0) for k, v in (res.get("drc_after") or {}).items()}
    if not after:
        return None
    before = {vp.rule_of(k): int(v or 0) for k, v in (res.get("drc_before") or {}).items()}
    return {r: n > before.get(r, 0) for r, n in after.items()}


def new_lines(res):
    """The violation lines that rejected the route: lines of a rejecting rule (vp.REJECTING_RULES) whose count rose, that the board did
    not have before the route (a multiset difference). Silk and other rules never rejected it, so they are not the cause (A20/A21)."""
    after = collections.Counter(str(x) for x in res.get("drc_violations") or [])
    before = collections.Counter(str(x) for x in res.get("drc_violations_before") or [])
    rose = _rose(res)
    out = []
    for line, n in after.items():
        if vp.rejects(line) and (rose is None or rose.get(vp.rule_of(line))):
            out += [line] * max(0, n - before.get(line, 0))
    return out


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def causes(res):
    """[{"rule", "a", "b", "count", "words"}] one row per rule and object pair, and the total of NEW violations."""
    lines = new_lines(res)
    rows = vp.group(lines)
    total = len(lines)
    if not lines:        # a result with no detail lines (older bridge answer): the rules' own counts, said as such
        after, before = res.get("drc_after") or {}, res.get("drc_before") or {}
        for rule, n in after.items():
            d = int(n or 0) - int(before.get(rule, 0) or 0)
            if d > 0 and vp.rejects(rule):
                rows.append({"rule": vp.rule_of(rule), "a": "", "b": "", "count": d, "example": ""})
                total += d
    for r in rows:
        r["words"] = vp.pair_words(r)
    return rows, total


def title_of(rows, total):
    by = collections.Counter()
    for r in rows:
        by[r["rule"]] += r["count"]
    if not by:
        return "Route rejected: the board check found new problems"
    parts = [f"{_plural(n, _RULE_WORDS.get(rule, rule.lower() or 'problem'))}" for rule, n in by.most_common(2)]
    more = len(by) - 2
    t = "Route rejected: " + " and ".join(parts) + (f" and {more} more kinds" if more > 0 else "")
    return t if len(t) <= 70 else f"Route rejected: {_plural(total, 'new problem')}"


def open_count(res):
    """Open (un-routed) connections that Altium's check counted on the routed board; 0 when it counted none."""
    try:
        return int((res.get("drc_after") or {}).get("Un-Routed Net", 0) or 0)
    except (TypeError, ValueError):
        return 0


def open_conns(res):
    """[(net, "between ...")] the open connections Altium's check named on the routed board."""
    return vp.unrouted(res.get("drc_violations") or [])


def _open_nets(res):
    out = []
    for n in list(res.get("failed") or []) + list(res.get("saved_open") or []) + list(res.get("open_nets") or []) + [c[0] for c in open_conns(res)]:
        out.append(str(n[0] if isinstance(n, (list, tuple)) else n))
    return list(dict.fromkeys(out))


def kind_of(res, total):
    """The kind of rejection, read from what the bridge said: "drc" (new violations of the rejecting check), "open_nets", "width", "pour",
    "readback", "unchecked", or "other". Each has its own title and next step; the bridge's own words stay as the reason."""
    return kinds_of(res, total)[0]


def kinds_of(res, total):
    """Every kind of problem the result holds, most serious first: new violations, pour, read-back, open nets, width, unchecked.
    A pour or read-back failure outranks open nets in the title; the others are still listed."""
    text = " | ".join(str(p) for p in res.get("problems") or []).lower()
    out = []
    if total:
        out.append("drc")
    if "pour" in text or "plane" in text:
        out.append("pour")
    if "read back" in text:
        out.append("readback")
    if _open_nets(res) or "not routed" in text or "un-routed" in text:
        out.append("open_nets")
    if "width" in text or "narrow" in text:
        out.append("width")
    if "could not be read in full" in text or "unchecked" in text or "incomplete" in text:
        out.append("unchecked")
    return out or ["other"]


def _drawn_words(res):
    """What the router did, said before the rejection: "The router drew all 35 nets (621 tracks, 139 vias). ". "" when the result does not say."""
    try:
        done, failed = len(res.get("routed") or []), len(res.get("failed") or [])
        if not done or res.get("tracks") is None:
            return ""
        some = f"all {done}" if not failed else f"{done} of {done + failed}"
        return f"In this run the router drew {some} nets ({res.get('tracks')} tracks, {res.get('vias') or 0} vias). "
    except (TypeError, ValueError):
        return ""


def reason_of(res):
    """The bridge's own reason, kept: its problems, each cut at a word, never replaced by a generic sentence."""
    out = []
    for p in (res.get("problems") or [])[:3]:
        t = " ".join(str(p).split())
        out.append(t if len(t) <= 200 else t[:200].rsplit(" ", 1)[0] + " ...")
    return "; ".join(out)


_TITLES = {"open_nets": "Route rejected: some nets could not be routed", "width": "Route rejected: tracks would be narrower than the current needs",
           "pour": "Route rejected: the copper pour or plane did not come out", "readback": "Route rejected: the board could not be read back after drawing",
           "unchecked": "Route rejected: the board check could not be read in full", "other": "Route rejected"}
_NEXT = {"open_nets": "Make room near the open nets (move a part, or free a layer), then route again",
         "width": "Check the net currents and the track widths, then route again",
         "pour": "Look at the pour reason above, fix it in Altium, then route again",
         "readback": "Open the board in Altium and look at it, then route again",
         "unchecked": "Run the design rule check in Altium and look at its list, then route again",
         "other": "Look at the reason above, fix what it names, then route again"}


def backup_file(res, pcb):
    b = res.get("backup")
    return pathlib.Path(str(b)) / pathlib.Path(str(pcb)).name if b and pcb else None


def build(project, res, pcb=None):
    """The outcome of a rejected route, or None when the route was not rejected (nothing restored). Never raises."""
    try:
        if not isinstance(res, dict) or not res.get("restored"):
            return None
        if pcb is None:
            import lineage
            pcb = lineage.linked_pcb(project)
        rows, total = causes(res)
        kind = kind_of(res, total)
        bk = backup_file(res, pcb)
        bsha, csha = (sha256_of(bk) if bk else ""), (sha256_of(pcb) if pcb else "")
        verified = bool(bsha) and bsha == csha
        nets = _open_nets(res)
        if kind == "drc":
            title = title_of(rows, total)
            cause = "; ".join(r["words"] for r in rows[:6]) + (f"; and {len(rows) - 6} more pairs" if len(rows) > 6 else "")
            count = total
            first = "Move the parts named above, then route again" if any(r.get("a") for r in rows) else _NEXT["other"]
            if res.get("problems"):         # a route with new clearances still lists its other problems (an incomplete check, a pour ...)
                cause += "; also: " + reason_of(res)
        else:
            title = _TITLES[kind]
            cause = reason_of(res)
            n_conn = open_count(res)
            every_net = False
            if kind == "open_nets" and n_conn and not res.get("failed"):     # the router drew every net; Altium's check found connections open
                shown = f" ({', '.join(nets[:5])}{' ...' if len(nets) > 5 else ''})" if nets else ""
                title = f"Route rejected: {_plural(n_conn, 'connection')} left open on the routed board{shown}"
                pads = "; ".join(f"{n}: {b}" if b else n for n, b in open_conns(res)[:3])
                others = "; ".join(" ".join(str(p).split()) for p in (res.get("problems") or []) if "un-routed" not in str(p).lower())
                every_net = True
                cause = (_drawn_words(res) + f"Altium's check of that routed board found {_plural(n_conn, 'connection')} still open"
                         + (f" ({pads})" if pads else "") + ("; also: " + others if others else ""))
            elif kind == "open_nets" and nets:
                title = f"Route rejected: {_plural(len(nets), 'net')} could not be routed ({', '.join(nets[:5])}{' ...' if len(nets) > 5 else ''})"
                cause = _drawn_words(res) + cause
            count = n_conn if every_net else len(nets) if kind == "open_nets" and nets else (open_count(res) or len(res.get("problems") or [])) if kind == "open_nets" else len(res.get("problems") or [])
            first = _NEXT[kind]
            rest = [k for k in kinds_of(res, total)[1:] if k in _TITLES]
            if rest:                        # every problem kind is still said, in the cause
                cause += ("; " if cause else "") + "also: " + ", ".join(_TITLES[k].split(": ", 1)[-1] for k in rest)
        restored = (f"Restored from backup: the board file is the same as before the route (checked, sha256 {csha[:12]})." if verified else
                    "The board file could NOT be confirmed as restored: it differs from the backup. Look at the file in Altium before going on.")
        nxt = [{"id": "findings", "label": "See the problems in Findings"}, {"id": "route_again", "label": first}]
        if kind == "open_nets" or res.get("partial_offer"):
            left = ", ".join(nets[:4]) + (" ..." if len(nets) > 4 else "") if nets else _plural(open_count(res), "connection") if open_count(res) else "the open nets"
            nxt.append({"id": "partial", "label": f"Route again, keep the tracks, and leave {left} open"})
        out = {"rejected": True, "kind": kind, "kinds": kinds_of(res, total), "raw_problems": [str(p) for p in res.get("problems") or []], "title": title, "count": count or None, "causes": rows[:30], "cause_text": cause, "restored": verified,
               "restored_claimed": bool(res.get("restored")), "backup_sha256": bsha, "pcb_sha256": csha, "next": nxt,
               "message": f"{title}. {restored}" + (f" Cause: {cause}." if cause else ""), "restored_text": restored}
        try:
            import ledger
            it = ledger.add(project, f"route:{csha[:16] or bsha[:16] or 'x'}", "hand_step", title,
                            (f"Cause: {cause}. " if cause else "") + first + ", by pressing Route board.",
                            page="pcb", check={"type": "manual"}, source="route", severity="warn")
            out["ledger_id"] = it["id"]
        except Exception:       # noqa: BLE001 - the answer is never lost because the ledger could not be written
            pass
        return out
    except Exception as exc:       # noqa: BLE001
        print(f"(route outcome not built: {type(exc).__name__}: {exc})", file=sys.stderr)
        if isinstance(res, dict) and res.get("restored"):         # the worst case has its own plain message, never a raw path or a trace
            msg = ("The route was rejected. The tool could not read the board files to confirm that the board was put back, so it cannot "
                   "say it was restored. Look at the file in Altium before going on.")
            return {"rejected": True, "title": "Route rejected", "count": None, "causes": [], "cause_text": "", "restored": False,
                    "restored_claimed": True, "backup_sha256": "", "pcb_sha256": "", "next": [{"id": "findings", "label": "See the problems in Findings"}],
                    "message": msg, "restored_text": msg}
        return None


def _attach_routing_audit(project, res, pcb=None):
    """Run the offline routing acute-angle / off-45 audit on the linked PcbDoc and attach notices.
    Strictly informational (never rejects or blocks a route); fails closed with a 'not read' notice
    when a linked PcbDoc cannot be read."""
    try:
        if pcb is None:
            import lineage
            pcb = lineage.linked_pcb(project)
        if not pcb:
            return
        from checks import routing
        audit = routing.audit_pcb(pcb)
        res["routing_audit"] = audit
        if audit.get("notices"):
            res["routing_notices"] = list(audit["notices"])
            existing = list(res.get("warnings") or [])
            for n in audit["notices"]:
                if n not in existing:
                    existing.append(n)
            res["warnings"] = existing
    except Exception:       # noqa: BLE001 - an audit notice must never break a completed route
        pass


def pair_notices(res):
    """R01: one plain line per differential pair the router found. A pair is said to be routed as a pair only when it was measured
    on the drawn tracks (same layer, kept gap, matched vias); otherwise the line says it was not, with the measured facts."""
    out = []
    for e in (res.get("pairs") or []) if isinstance(res, dict) else []:
        try:
            a, b = e["nets"]
            pn = e.get("per_net") or {}
            names = {1: "Top", 32: "Bottom", 2: "Mid-Layer 1", 3: "Mid-Layer 2"}
            facts = ", ".join(f"{n}: layer {'+'.join(names.get(l, str(l)) for l in pn[n]['layers']) or 'none'}, {pn[n]['vias']} via(s)"
                              for n in (a, b) if n in pn)
            if e.get("coupled") and e.get("same_layer") and e.get("via_match"):
                share = e.get("coupled_share")
                meas = (f"gap {e.get('gap_mm')} mm on {round(share * 100)} % of the length" if share is not None else f"gap {e.get('gap_mm')} mm")
                if e.get("max_gap_mm") is not None:
                    meas += f", widest {e['max_gap_mm']} mm"
                out.append(f"{a}/{b} routed as a pair ({meas}; {facts}).")
            else:
                why = str(e.get("note") or "").replace("not routed as a coupled pair: ", "")
                if e.get("coupled"):
                    why = "the two nets are not on one layer with matching vias"
                out.append(f"{a}/{b} NOT routed as a pair: {why}" + (f" ({facts})" if facts else "") + ".")
        except Exception:       # noqa: BLE001 - a malformed record says nothing rather than something false
            continue
    return out


def plane_notices(res):
    """R02: say when signals were routed on a layer that also holds a plane (layer, net count)."""
    ps = res.get("plane_signals") if isinstance(res, dict) else None
    if not ps:
        return []
    return [f"{ps.get('nets')} signal net(s) run on {ps.get('layer')}, which also holds a plane (the plane is poured around them)."]   # bridge uses these words too


def attach(project, res, pcb=None):
    """Put the outcome on the step's result and make its message the summary (the raw summary stays as `summary_raw`).
    For a non-rejected route, attach offline routing angle audit notices."""
    o = build(project, res, pcb=pcb)
    if o:
        res["outcome"] = o
        res["summary_raw"] = res.get("summary", "")
        res["summary"] = o["message"]
        return res
    if isinstance(res, dict) and not res.get("restored"):
        extra = pair_notices(res) + plane_notices(res)
        if extra:
            res["warnings"] = list(res.get("warnings") or []) + [x for x in extra if x not in (res.get("warnings") or [])]
        _attach_routing_audit(project, res, pcb=pcb)
    return res


def has_noise(text):
    """True when text holds what the collapsed message must not: paths, error classes, script names, hex codes, float noise."""
    return bool(re.search(r"[A-Za-z]:\\|\\\\|\.py\b|\.pas\b|\.js\b|Error\b|0x[0-9A-Fa-f]+|\d\.\d{5,}", text or ""))
