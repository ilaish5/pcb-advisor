"""
Verify a library part's pins against its datasheet's pin table.

    python scripts/skills/verify_part.py <project> <line>

The datasheet must be about this part (its first pages name the MPN or its family), and every pin of the part's netlist entry
that has a number and a name must be a ROW of the datasheet's pin table: number and name in the same row (scripts/pintable.py).
The table's pin count is compared with the footprint's pads. A number in prose, in another row or in a diagram proves nothing.
The result is written to library-log.jsonl as verify=pass|mismatch (or "unchecked" when the text cannot prove it, with the
reason in issues). The agent cannot set it, and 'pass' alone does not make a part verified: the student has to accept it too.
The symbol is never evidence: a generated symbol is built from the netlist itself (partlib.symbol_from_netlist).
"""
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import oscompat  # noqa: E402
import pintable  # noqa: E402
import sources   # noqa: E402
import store     # noqa: E402

_NO_MPN = ("", "—", "-")


def _pins_of(project, line):
    """[(ref, [(number, name)])] of the line's parts on the sheets; pins without a number, a name or a real name are left out."""
    out = []
    for sheet in store.sheet_ids(project):
        for part in store.load_sheet(project, sheet).get("parts", []):
            if part["ref"] not in line.get("refs", []):
                continue
            pins = []
            for pin in part.get("pins", []):
                num, name = str(pin.get("num") or "").strip(), str(pin.get("name") or "").strip()
                if num and num != "*" and name:
                    pins.append((num, name))
            out.append((part["ref"], pins))
    return out


def _judge(project, line, ds):
    """{"verify", "issues", ...} for a line whose datasheet `ds` is known."""
    folder = store.pdir(project) / "sources"
    try:
        text = sources.text_of(ds, folder)
    except FileNotFoundError:
        return {"verify": "unchecked", "issues": f"{ds} is not in the library; run scripts/sources.py restore"}
    except sources.UnreadableDocument as exc:
        return {"verify": "unchecked", "datasheet_unreadable": True, "issues": f"{exc}: confirm the pins against the datasheet page"}
    if not text.strip():
        return {"verify": "unchecked", "datasheet_unreadable": True, "issues": f"{ds} has no text to read (a scan?): confirm the pins against the page instead"}
    quality = sources.quality(text)
    if quality["state"] == "poor":      # a table in Chinese or a bad scan reads as noise: no pass, no conflict, the student looks
        return {"verify": "unchecked", "datasheet_unreadable": True, "issues": f"{ds}: {quality['why']}; confirm the pins against the datasheet page, or attach an English datasheet"}
    names = [m for m in (line.get("mpn"), line.get("value")) if m and str(m).strip() not in _NO_MPN]
    if not names:
        return {"verify": "unchecked", "issues": "the BOM line has no MPN to match the datasheet to"}
    head = sources.head_of(ds, folder)
    # where the FILE came from is identity evidence too: a supplier datasheet URL names the MPN in its file name. It is read from the
    # sidecar of the attached file (sources.fetch writes it), never from the BOM line's own link: a file attached by hand has no url
    # there, so a wrong PDF keeps the warning
    try:
        link = str((sources._read_meta(folder / ds) or {}).get("url") or "")
    except (OSError, ValueError, AttributeError):
        link = ""
    if not any(sources.mentions_part(head, n) or (link and sources.mentions_part(link, n)) for n in names):
        return {"verify": "unchecked", "issues": f"{ds} does not mention {names[0]}: it may be the datasheet of another part"}
    placed = _pins_of(project, line)
    parts = [(ref, pins) for ref, pins in placed if pins]
    if not parts:
        return {"verify": "unchecked", "issues": "the pins on the sheet lack a number or a name, so there is nothing to compare" if placed
                else store.NO_SHEET_PINS}
    layout = sources.layout_text_of(ds, folder)
    try:
        import partlib
        pads = partlib.footprint_pads(project, line["key"])
        footprint = (store.library_manifest(project).get(line["key"]) or {}).get("footprint") or ""
    except (ImportError, OSError, ValueError, KeyError):
        pads, footprint = None, ""
    package = line.get("package") or footprint
    results = []
    for ref, pins in parts:
        # a pin named by its number is still compared (by its row in the table); a part whose pins ALL carry only numbers has nothing to compare
        named = list(pins) if any(nm.strip().upper() != n.strip().upper() for n, nm in pins) else []
        if not named:
            r = {"verify": "unchecked", "issues": ["the pins are named only by their numbers: nothing to compare with the table"],
                 "notes": [], "evidence": ""}
        else:
            r = pintable.check([layout, text], named, package, pads, mpn=line.get("mpn") or "")
        results.append((ref, r))
    bad = [(ref, r) for ref, r in results if r["verify"] == "mismatch"]
    if bad:
        issues = [f"{ref}: {i}" for ref, r in bad for i in r["issues"]]
        said = "not as in the datasheet's pin table: " + "; ".join(issues[:12])
        # names_only holds the sentence it speaks of, so it dies with it when anything else rewrites the issues
        return {"verify": "mismatch", "issues": said, "names_only": said if all(r.get("names_only") for _, r in bad) else ""}
    weak = [(ref, r) for ref, r in results if r["verify"] != "pass"]
    if weak:
        return {"verify": "unchecked", "issues": "; ".join(f"{ref}: {i}" for ref, r in weak for i in r["issues"])[:600]}
    notes = [f"{ref}: {n}" for ref, r in results for n in r["notes"]]
    out = {"verify": "pass", "issues": ("note: " + "; ".join(notes[:6])) if notes else "", "method": "pin-table",
           "evidence": f"{ds}: " + results[0][1]["evidence"]}
    rec = _evidence_record(project, ds, text, parts[0][1], _symbol_pin_count(project, line), results[0][1].get("compared"))
    if rec:
        out["pins_evidence"] = rec
    return out


def _symbol_pin_count(project, line):
    """The number of distinct pin numbers of the line's first part on the sheets, nameless pins included (every pin of the symbol)."""
    for sheet in store.sheet_ids(project):
        for part in store.load_sheet(project, sheet).get("parts", []):
            if part["ref"] in line.get("refs", []):
                return len({str(p.get("num") or "").strip() for p in part.get("pins", []) if str(p.get("num") or "").strip() not in ("", "*")})
    return 0


def _evidence_record(project, ds, text, named_pins, symbol_pins, compared):
    """{doc, sha256, page, pins_compared, symbol_pins, checked_at}: what a 'verified' pin status stands on. Written only when the
    datasheet file is on disk (its sha256 is of that file) and a page of it holds a pin row that was compared (no page is never
    defaulted to 1). symbol_pins counts every pin of the symbol, pins_compared the pins pintable actually took through the table, so a
    part with pins nobody compared is never recorded as fully verified."""
    f = sources.document_path(project, ds)
    if f is None or not isinstance(compared, int):
        return None
    pages = text.split("\f")
    best, best_n = None, 0
    for i, pg in enumerate(pages, 1):
        n = sum(1 for num, name in named_pins
                if re.search(r"(?<![\w.])" + re.escape(num) + r"(?![\w.]).{0,80}?" + re.escape(name[:12]), pg, re.I)
                or (name.strip().upper() == num.strip().upper() and re.search(r"(?m)^\s*" + re.escape(num) + r"(?![\w.])", pg)))
        if n > best_n:
            best, best_n = i, n
    if best is None:
        return None
    return {"doc": ds, "sha256": sources.file_sha256(f), "page": best, "pins_compared": compared, "symbol_pins": symbol_pins,
            "checked_at": store.now()}


def verify(project, key):
    line = next((l for l in store.bom_lines(project) if l["key"] == key), None)
    if not line:
        raise SystemExit(f"no BOM line {key!r}")
    if store._polarised_only(line):
        # a regex cannot tell anode from cathode: only the student's accept clears a diode/LED, nothing is written
        return {"line": key, "verify": "unchecked", "issues": "polarity of a diode/LED is confirmed by the student, not by text matching"}
    ds = line.get("datasheet") or sources.find_for(project, line.get("mpn"))
    result = _judge(project, line, ds) if ds else {"verify": "unchecked", "issues": "no datasheet stored for this part"}
    changes = {"datasheet_unreadable": False, **result, "verified_at": store.now(), "checked_pins": store.sheet_pins_digest(project, line)}     # B15: the row's "Datasheet unreadable" mark lasts until a check reads it
    if result["verify"] != "pass":
        changes["accepted"] = False          # a part that fails is no longer accepted
        changes["method"] = ""               # the earlier pass's method and evidence do not describe this result
        changes["evidence"] = ""
        changes["pins_evidence"] = None
    if result["verify"] == "mismatch":
        changes["pins_accepted"] = False     # new conflicting pins: the student decides again
        changes["pin_decision"] = None
    store.add_library(project, key, changes, by="verify_part")
    store.refresh_pins_source(project)       # clears the "unverified" mark on the sheet parts, or leaves it
    return {"line": key, **result}


if __name__ == "__main__":
    oscompat.utf8_stdio()
    if len(sys.argv) < 3:
        raise SystemExit("usage: verify_part.py <project> <line>")
    print(json.dumps(verify(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=2))
