"""BOM-level decoupling check (T11). For every IC on the BOM: what its datasheet asks at the supply pins (decap_requirements: the cited family
table, else a strict row of the part's own datasheet text) against the capacitors the BOM holds. It fails closed: an IC with no readable datasheet
or no stated requirement is "not checked" (with the reason), never "fine". The BOM has no netlist, so this checks that every slot the datasheet
names has a fitting capacitor on the BOM; how many per pin and where they sit is the schematic and board check.

    review(project) -> {"rows": [...], "findings": [...], "not_checked": [...], "text": "..."}
Each row: {"ref", "mpn", "status": "covered" | "missing" | "not_checked", "missing": [text], "why": text}.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decap_requirements  # noqa: E402
import schematic_review as sr  # noqa: E402
import store  # noqa: E402

# the supply pin names asked for: the generic forms of any datasheet (a family table or the text names the pin group it actually has)
SUPPLY_NAMES = ("VDD", "VDDA", "VDDIO", "VDDIO2", "VDDD", "VCC", "VCCA", "VBAT", "VDDUSB", "VCAP")

_BOM = re.compile(r"\bbom\b", re.I)
_ASKED = re.compile(r"\b(?:review|check|audit|wrong|ok|okay|fine|missing|problems?|issues?|errors?|mistakes?|correct|complete)\b", re.I)


def is_review_request(text):
    """The student asks about the BOM's correctness (review / check / what is wrong / is it ok / anything missing): the tool's own check runs first."""
    t = str(text or "")
    return bool(_BOM.search(t) and _ASKED.search(t))


def _is_ic_line(line):
    refs = line.get("refs") or []
    if not refs:
        return False
    return str(line.get("kind") or "") == "ic" or any(sr._pref(r) in ("U", "IC") for r in refs)


def _cap_pool(lines):
    """[farads] of every fitted capacitor on the BOM, one entry per piece (the quantity counts)."""
    pool = []
    for l in lines:
        if sr._is_dnp(l):
            continue
        refs = l.get("refs") or []
        if not refs or not all(sr._pref(r) == "C" for r in refs):
            continue
        f = sr._farads(l.get("value"))
        if f:
            pool += [f] * max(1, len(refs))
    return pool


def _slots(req):
    """The slots of the first scheme (an alternative scheme is one the datasheet also allows: the first is the one checked)."""
    sch = (req.get("schemes") or [{}])[0]
    return [*sch.get("per_pin", []), *sch.get("per_device", [])], sch.get("why") or ""


def review(project, lines=None, datasheets=None):
    lines = list(store.bom(project, write=False) if lines is None else lines)
    datasheets = (sr._datasheets(project) if datasheets is None else datasheets)
    pool_all = _cap_pool(lines)
    rows = []
    for l in lines:
        if not _is_ic_line(l) or sr._is_dnp(l):
            continue
        ref = ", ".join(l.get("refs") or [])
        mpn = str(l.get("mpn") or "")
        text = next((datasheets.get(r) for r in l.get("refs") or [] if datasheets.get(r)), "")
        reqs = []
        for name in SUPPLY_NAMES:
            r = decap_requirements.requirement(name, mpn, text)
            if r:
                reqs.append((name, r))
        if not reqs:
            why = "its datasheet gives no decoupling value this tool can read" if text else "no readable datasheet text for it in Sources"
            rows.append({"ref": ref, "mpn": mpn, "status": "not_checked", "missing": [], "why": why})
            continue
        if any(r.get("partial") for _n, r in reqs):          # one value read: the other slots are unknown, never "covered"
            rows.append({"ref": ref, "mpn": mpn, "status": "not_checked", "missing": [], "why": "only one value read from its datasheet; other slots not checked"})
            continue
        pool = list(pool_all)
        missing, seen = [], set()
        for name, r in reqs:
            slots, _why = _slots(r)
            for s in slots:
                key = (r.get("group"), s.get("role"), s["farads"])
                if key in seen:
                    continue
                seen.add(key)
                hit = next((c for c in pool if decap_requirements.fits(s.get("role") or "hf", s["farads"], c)), None)
                if hit is None:
                    missing.append(f"{sr._fmt_farads(s['farads'])} {'bulk' if s.get('role') == 'bulk' else 'high-frequency'} for {name}")
                else:
                    pool.remove(hit)
        rows.append({"ref": ref, "mpn": mpn, "status": "missing" if missing else "covered", "missing": missing,
                     "why": "; ".join(sorted({_slots(r)[1] for _n, r in reqs if _slots(r)[1]}))[:300]})
    findings = [f"{r['ref']} ({r['mpn'] or 'no MPN'}): the datasheet asks for {', '.join(r['missing'])}; the BOM has no fitting capacitor" for r in rows if r["status"] == "missing"]
    not_checked = [f"{r['ref']} ({r['why']})" for r in rows if r["status"] == "not_checked"]
    covered = [r["ref"] for r in rows if r["status"] == "covered"]
    if not rows:
        text = "The tool's BOM decoupling check found no IC on the BOM; decoupling not checked."
    else:
        parts = []
        if findings:
            parts.append(f"{len(findings)} IC(s) lack a capacitor their datasheet asks for:\n" + "\n".join("- " + f for f in findings))
        if covered:
            parts.append(f"Datasheet values present on the BOM (quantity per pin not checked): {', '.join(covered)}.")
        if not_checked:
            parts.append(f"Decoupling not checked against the datasheet ({len(not_checked)}): {'; '.join(not_checked[:10])}.")
        text = "The tool's BOM decoupling check:\n" + "\n".join(parts) + "\nThis is not a statement that the BOM is correct."
    return {"rows": rows, "findings": findings, "not_checked": not_checked, "text": text}


if __name__ == "__main__":
    print(review(sys.argv[1])["text"])
