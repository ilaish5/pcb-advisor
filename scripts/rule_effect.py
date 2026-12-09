"""Did a rule change do anything? (R04) The design rule check is run before and after the rules are written; for every kind of rule that was
written, the violations of that kind are counted in both runs and the two numbers are compared. Pure functions: the callers run the check.

A rule that was written and left its violations as they were is said to have had NO EFFECT, plainly. A kind that had no violation before and
none after is not listed (nothing to compare). A check that did not run is "not checked", never a pass."""
import re


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def words(kind):
    """'MinimumSolderMaskSliver' -> 'Minimum Solder Mask Sliver'."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", str(kind))


def count_of(kind, drc_rules):
    """Violations in a parse_drc "rules" dict ({rule name: count}, Altium appends the rule's values to the name) that belong to the kind."""
    k = _norm(kind)
    total = 0
    for name, n in (drc_rules or {}).items():
        nn = _norm(str(name).split("(")[0])
        if nn and (nn.startswith(k) or (len(nn) >= 8 and k.startswith(nn))):
            total += int(n or 0)
    return total


def compare(kinds, before_rules, after_rules):
    """[{"kind", "label", "before", "after", "verdict"}] for the written kinds that had violations before or after.
    verdict: "dropped" (fewer after), "no effect" (the same number), "worse" (more)."""
    rows = []
    for kind in sorted(set(kinds)):
        b, a = count_of(kind, before_rules), count_of(kind, after_rules)
        if b == 0 and a == 0:
            continue
        rows.append({"kind": kind, "label": words(kind), "before": b, "after": a,
                     "verdict": "dropped" if a < b else "worse" if a > b else "no effect"})
    return rows


def lines(rows):
    """One plain sentence per row."""
    out = []
    for r in rows or []:
        if r["verdict"] == "dropped":
            out.append(f"{r['label']}: {r['before']} violations before, {r['after']} after the rule change.")
        elif r["verdict"] == "no effect":
            out.append(f"No effect: {r['label']} still shows {r['after']} violations (was {r['before']}); the rule change did not remove them.")
        else:
            out.append(f"Worse: {r['label']} shows {r['after']} violations after the rule change (was {r['before']}).")
    return out
