"""Which SolderMaskExpansion rule Altium applies to a via or a pad: the enabled rule of the best priority (lowest number) whose scope
covers the object. Understood scopes are All, IsVia and IsPad (second scope All); a better-priority rule with any other scope may
cover the object (InNet, a component, a polygon), so the answer is then "not known". Imports nothing from the project."""

KIND = "SolderMaskExpansion"
_OBJECTS = ("isvia", "ispad")


def _norm(expr):
    return "".join(str(expr or "all").lower().split()) or "all"


def _prio(r):
    try:
        return int(r.get("PRIORITY", "9999"))
    except (TypeError, ValueError):
        return 9999


def effective(rules, obj, kind=KIND):
    """(rule or None, known): the rule that applies to obj ("via" or "pad") and whether that is certain."""
    want = "is" + obj
    best = None
    for r in rules or []:
        if r.get("RULEKIND") != kind or str(r.get("ENABLED", "TRUE")).upper() == "FALSE":
            continue
        s1, s2 = _norm(r.get("SCOPE1EXPRESSION")), _norm(r.get("SCOPE2EXPRESSION"))
        if s2 == "all" and s1 in ("all", want) and (best is None or _prio(r) < _prio(best)):
            best = r
    for r in rules or []:
        if r.get("RULEKIND") != kind or str(r.get("ENABLED", "TRUE")).upper() == "FALSE":
            continue
        s1, s2 = _norm(r.get("SCOPE1EXPRESSION")), _norm(r.get("SCOPE2EXPRESSION"))
        if (s2 == "all" and s1 in ("all",) + _OBJECTS):
            continue
        if best is None or _prio(r) < _prio(best):
            return best, False
    return best, True


def via_tenting(rules):
    """{"top": bool, "bottom": bool} that the rule for vias sets, or None when it is not known. A side the rule does not name is not
    tented (Altium's default)."""
    r, known = effective(rules, "via")
    if not known:
        return None
    r = r or {}
    return {side: str(r.get("ISTENTING" + side.upper(), "FALSE")).strip().upper() == "TRUE" for side in ("top", "bottom")}
