"""Where a design rule violation comes from: the part's own footprint, the router, or the placement.

Altium's report lines name the objects ("Pad J1-3(10mm,4mm) Top Layer And Pad J1-4(...)", "Via (x,y) ... And Track (...)"). From
those names alone a violation is classified:

    footprint  two pads of the SAME part (a fine-pitch footprint: nothing the router or the placement can change)
    router     a via or a track is one of the objects (the router drew it)
    placement  pads of two different parts
    placement  also: one pad with text, a region or a hole (objects are named, one is not a router object)
    unknown    the line names no object at all (never guessed)

classify() gives the violations per rule with these origins; table() joins them with the JLC map into the table the student
and the agent read: {rule, n, by_origin, jlc, jlc_level, explained}. "explained" = every violation of the rule has an origin.
"""
import re

from checks import drc_jlc_map

_PAD = re.compile(r"\bPad\s+([A-Za-z]+\d+)\s*-\s*([A-Za-z0-9_.+-]+)", re.I)
_ROUTER = re.compile(r"\b(Via|Track|Arc)\b", re.I)


def pair(message):
    """The two kinds of object one violation line names between "Between" / "And": "pad-pad", "pad-via", "via-via", ... or None."""
    names = [n.lower() for n in re.findall(r"(?<![\w-])(Pad|Via|Track|Arc|Fill|Region|Polygon|Text)\b(?=\s*[A-Za-z0-9_.+-]*\s*\()", str(message), re.I)]
    return "-".join(sorted(names[:2])) if len(names) >= 2 else None


def origin(message):
    """The origin of one violation line ("Rule: text"), see the module doc."""
    text = str(message)
    if _ROUTER.search(text):
        return "router"
    pads = _PAD.findall(text)
    if len(pads) >= 2:
        return "footprint" if len({r.upper() for r, _ in pads}) == 1 else "placement"
    try:       # a line that names objects but not two pads (a pad and text or a region, a polygon, a hole): placement or the board's own copper
        import violation_pairs
        named = violation_pairs.objects(text)
    except Exception:       # noqa: BLE001
        named = ()
    if named:
        return "placement"
    return "unknown"


def library_part(message):
    """The designator of the part when the violation line is inside that one part's own footprint (its pads only: a ring that is too
    thin on one pad, a mask dam between two pads of the part), else "". Never a via, track, text or region, and never two parts."""
    text = str(message)
    if _ROUTER.search(text):
        return ""
    pads = _PAD.findall(text)
    refs = {r.upper() for r, _ in pads}
    if not pads or len(refs) != 1:
        return ""
    try:
        import violation_pairs
        named = violation_pairs.objects(text)
    except Exception:       # noqa: BLE001
        return ""
    if not named or any(not n.lower().startswith("pad ") for n in named):
        return ""
    return refs.pop()


# The rules a footprint can own (its pads and holes alone decide them). Connectivity rules (Un-Routed Net, Short-Circuit, Net Antennae)
# are never here: two pads of one part can be open or shorted whatever the footprint is.
_FOOTPRINT_RULES = ("minimum annular ring", "minimum solder mask sliver", "solder mask expansion", "hole size", "hole to hole", "clearance")


def library_lines(violations):
    """[(designator, line)] of the violation lines of a footprint rule (_FOOTPRINT_RULES) that sit inside one part's own pads (library_part)."""
    out = []
    for v in violations or []:
        rule, _, rest = str(v).partition(":")
        if not drc_jlc_map.short(rule).lower().startswith(_FOOTPRINT_RULES):
            continue
        ref = library_part(rest or v)
        if ref:
            out.append((ref, str(v)))
    return out


def library_parts(violations):
    """{designator: n} of library_lines."""
    out = {}
    for ref, _ in library_lines(violations):
        out[ref] = out.get(ref, 0) + 1
    return out


def classify(violations, doc=None):
    """{rule short name: {"n", "by_origin": {origin: n}, "examples": [first 3 lines]}} from the report's violation lines."""
    out = {}
    for v in violations or []:
        rule, _, rest = str(v).partition(":")
        key = drc_jlc_map.short(rule) or "unknown rule"
        e = out.setdefault(key, {"n": 0, "by_origin": {}, "examples": [], "pairs": {}})
        p = pair(rest or v) or "objects not named"
        e["pairs"][p] = e["pairs"].get(p, 0) + 1
        o = origin(rest or v)
        e["n"] += 1
        e["by_origin"][o] = e["by_origin"].get(o, 0) + 1
        if len(e["examples"]) < 3:
            e["examples"].append(str(v)[:200])
    return out


def table(drc, doc=None):
    """Rows for the DRC result {"rules": {name: count}, "violations": [...]}: one per rule that has violations, largest first.
    n is the report's own count; when the report lists fewer detail lines than that, the difference is "unlisted" (not explained)."""
    if not isinstance(drc, dict):
        return []
    by_rule = classify(drc.get("violations"), doc)
    rows = []
    counts = {}
    for name, n in (drc.get("rules") or {}).items():
        k = drc_jlc_map.short(name)
        counts[k] = counts.get(k, 0) + n
    for k, n in counts.items():
        if not n:
            continue
        got = by_rule.get(k, {"n": 0, "by_origin": {}, "examples": [], "pairs": {}})
        by_origin = dict(got["by_origin"])
        if n > got["n"]:
            by_origin["unlisted"] = n - got["n"]
        item = drc_jlc_map.jlc_item(k)
        rows.append({"rule": k, "n": n, "by_origin": by_origin, "jlc": item, "jlc_level": drc_jlc_map.level(k),
                     "explained": "unknown" not in by_origin and "unlisted" not in by_origin, "examples": got["examples"], "pairs": got["pairs"]})
    return sorted(rows, key=lambda r: -r["n"])


def new_unwatched(before, after, watched, before_lines=None, after_lines=None):
    """Rules NOT in `watched` (bridge.DRC_WATCHED) whose count rose from `before` to `after` ({rule: count} dicts, full rule text
    keys): ["Minimum Solder Mask Sliver 7 -> 21 (+14)"]. The pass criteria of a route do not change; this only says what they miss.
    Two things are never blamed on the route: a rule the check before the route did not count at all (0 -> N then compares a rule that
    was not checked with one that was), and a violation inside one part's own footprint (two pads of the same part: "footprint"
    origin, see origin()) when the violation lines (before_lines, after_lines) are given: only the rest of the count is compared."""
    def fold(d, lines):
        out = {}
        own = {}
        for ln in lines or []:               # footprint-origin lines of each rule: the route cannot have made them
            rule, _, rest = str(ln).partition(":")
            if origin(rest or ln) == "footprint":
                k = drc_jlc_map.short(rule)
                own[k] = own.get(k, 0) + 1
        for name, n in (d or {}).items():
            if not any(str(name).startswith(w) for w in watched):
                k = drc_jlc_map.short(name)
                out[k] = out.get(k, 0) + n
        return {k: max(0, n - own.get(k, 0)) for k, n in out.items()}, set(out)
    (b, b_seen), (a, _) = fold(before, before_lines), fold(after, after_lines)
    return [f"{k} {b.get(k, 0)} -> {n} (+{n - b.get(k, 0)})" for k, n in sorted(a.items()) if k in b_seen and n > b.get(k, 0)]


_NUM = r"(-?\d+(?:\.\d+)?)(mil|mm)"
_VIA_POS = re.compile(r"(?<![\w-])Via\s*\(\s*" + _NUM + r"\s*,\s*" + _NUM + r"\s*\)", re.I)
_TRACK_ENDS = re.compile(r"(?<![\w-])Track\s*\(\s*" + _NUM + r"\s*,\s*" + _NUM + r"\s*\)\s*\(\s*" + _NUM + r"\s*,\s*" + _NUM + r"\s*\)", re.I)
_VIA_SAME_MM = 0.02       # a track end this close to a via's centre is the copper the via's mask opening exposes


def _mm(v, unit):
    return float(v) * (0.0254 if unit.lower() == "mil" else 1.0)


def via_positions(violations):
    """[(x_mm, y_mm)] of every via named in any line of the report."""
    return [(_mm(m[0], m[1]), _mm(m[2], m[3])) for m in (g for ln in violations or [] for g in _VIA_POS.findall(str(ln).partition(":")[2] or str(ln)))]


def via_share(violations, vias=None):
    """{"sliver": n, "silk": n} of the mask-sliver and silk-to-mask lines that come from a via's mask opening: a line that names a via,
    or a track whose end point is a via named anywhere in the same report (the track copper is exposed by that via's opening).
    Altium writes such lines only for a via that has a mask opening. vias: the via positions of the whole report (via_positions), when
    `violations` is only the lines of one rule; default the vias named in `violations`."""
    lines = [str(v) for v in violations or []]
    vias = via_positions(lines) if vias is None else vias
    out = {"sliver": 0, "silk": 0}
    for ln in lines:
        rule, _, rest = ln.partition(":")
        k = drc_jlc_map.short(rule).lower()
        key = "sliver" if k.startswith("minimum solder mask sliver") else "silk" if k.startswith("silk to solder mask") else None
        if key is None:
            continue
        body = rest or ln
        hit = bool(_VIA_POS.search(body))
        if not hit:
            for m in _TRACK_ENDS.findall(body):
                ends = [(_mm(m[0], m[1]), _mm(m[2], m[3])), (_mm(m[4], m[5]), _mm(m[6], m[7]))]
                if any(abs(e[0] - v[0]) < _VIA_SAME_MM and abs(e[1] - v[1]) < _VIA_SAME_MM for e in ends for v in vias):
                    hit = True
                    break
        out[key] += hit
    return out


def open_via_count(doc):
    """(open, total) vias of a saved board (read_pcbdoc dict). A side is open when the via's own tent bit is clear AND the
    SolderMaskExpansion rule that applies to vias (best priority, scope All or IsVia) does not tent that side. open is None when that
    rule is not known (a better-priority rule with another scope) and a via has a clear bit: nothing is claimed then."""
    import mask_rules
    vias = (doc or {}).get("vias") or []
    tent = mask_rules.via_tenting((doc or {}).get("rules") or [])
    n = 0
    for v in vias:
        clear = [s for s in ("top", "bottom") if not v.get("tented_" + s)]       # sides the via's own bit leaves to the rule
        if clear and tent is None:
            return None, len(vias)
        n += any(not tent[s] for s in clear)
    return n, len(vias)


def open_via_note(violations, open_vias=None, total_vias=None):
    """The plain text about vias that have a mask opening, or "" when there is nothing to say. open_vias / total_vias are counted on the
    saved board (parse_vias: no tent bit); the hits are the report's own lines (via_share). With neither fact there is no note."""
    share = via_share(violations)
    hits = [f"{n} {w}" for n, w in ((share["sliver"], "mask sliver"), (share["silk"], "silk over mask")) if n]
    if not open_vias and not hits:
        return ""
    head = (f"Of the {total_vias} vias in the saved board, {open_vias} have a mask opening (they are not tented). " if open_vias else
            "Some vias have a mask opening (they are not tented). ")
    if hits:
        head += f"Altium's check lists {' and '.join(hits)} at them. "
    return (head + "The tool tents the vias it draws, on both sides. Vias that "
            "are still open here were drawn by an earlier route or by hand, or were changed afterwards: route again, or tent them in Altium "
            "(select one via, Find Similar Objects to pick all vias, then tick Tented on top and bottom in Properties). "
            "JLC's via covering guide says a tented via is the usual choice and a bare via needs 0.2 mm to other copper on HASL.")
