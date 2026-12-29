"""
The project's data: append-only logs in, derived views out.

    bom-log.jsonl       every applied BOM change.   -> bom (the lines)
    supply-log.jsonl    every stock/price check.    -> line["supply"]
    proposals.jsonl     what the agent proposed, and what the student decided
    library-log.jsonl   library parts and their verification
    idea.json           goal, agreed items, blocks, links   (server-written)
    netlist/<id>.json   one schematic sheet            (validated before it is written)

The principle: the logs are the truth, everything else is derived.
Nothing here edits a log. bom.json and library.json are rewritten from the logs
on every read, so a hand-edit of either is lost - on purpose.

The only callers that write are the server and the skills in scripts/skills.
"""
import copy
import datetime as dt
import json
import math
import pathlib
import re
import sys
import threading
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import board_layers  # noqa: E402
import diagram_route  # noqa: E402
import pinnames  # noqa: E402
from names_text import names_list  # noqa: E402
import project_guard  # noqa: E402
import qty_text  # noqa: E402
import role_refs  # noqa: E402
import safeio  # noqa: E402
import workspace  # noqa: E402

ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
COLOR_RE = re.compile(r"^(#[0-9A-Fa-f]{3,8}|rgba?\([0-9., %]+\)|[a-zA-Z]{1,20})$")

VALID_SHAPE_TYPES = {
    "box", "block", "rectangle", "ellipse", "diamond", "triangle",
    "rounded_rectangle", "rounded-rectangle", "pill",
    "cloud", "star", "arrow_right", "arrow-right",
    "parallelogram", "hexagon", "octagon",
    "double_arrow", "double-arrow",
    "speech_callout", "speech-callout", "callout",
    "cylinder", "database", "process",
    "note_brace", "note-brace", "brace",
    "sticky", "text",
}
VALID_STROKE_STYLES = {"solid", "dashed", "dotted", "thick"}
VALID_CONNECT_ARROWS = {"none", "end", "both", "start", "to"}
VALID_CONNECT_ROUTES = {"straight", "elbow", "curved"}
VALID_ENDPOINT_SIDES = {"top", "bottom", "left", "right"}
VALID_ENDPOINT_POINTS = VALID_ENDPOINT_SIDES | {"top-left", "top-right", "bottom-right", "bottom-left"}
VALID_ALIGN = {"left", "center", "right"}
VALID_FONT_SIZES = {"S", "M", "L"}
DOMAIN_ALIASES = {"sensor": "sensors", "microcontroller": "mcu", "controller": "mcu", "supply": "power",
                  "communication": "comms", "output": "drive", "input": "io", "debug": "io",
                  "programming": "io", "connector": "io", "battery": "power", "display": "ui", "audio": "drive",
                  "actuator": "drive", "wireless": "rf"}
VALID_DOMAINS = {
    "power", "sensing", "sensors", "mcu", "comms", "rf",
    "drive", "io", "ui", "sticky", "white", "none", "",
}


def _domain(raw):
    """A block's colour group; a name the tool does not know is drawn neutral, never a reason to drop the edit."""
    dom = str(raw or "").strip().lower()
    dom = DOMAIN_ALIASES.get(dom, dom)
    return dom if dom in VALID_DOMAINS else ""

DOMAIN_COLORS = {
    "power": {"fill": "#fef3e2", "stroke": "#e67e22"},
    "sensing": {"fill": "#e8f8f0", "stroke": "#27ae60"},
    "sensors": {"fill": "#e8f8f0", "stroke": "#27ae60"},
    "mcu": {"fill": "#ebf5fb", "stroke": "#2980b9"},
    "comms": {"fill": "#f3ebf9", "stroke": "#8e44ad"},
    "rf": {"fill": "#f3ebf9", "stroke": "#8e44ad"},
    "drive": {"fill": "#fdedec", "stroke": "#c0392b"},
    "io": {"fill": "#fdedec", "stroke": "#c0392b"},
    "ui": {"fill": "#f2f4f4", "stroke": "#7f8c8d"},
}

BOM_FIELDS = ("refs", "value", "description", "mpn", "manufacturer", "package",
              "dnp", "nobuy", "note", "library", "datasheet", "sheet", "role", "lcsc", "footprint_lock", "cpl_rotation")
# `cpl_rotation`: degrees (multiple of 90) added to the PcbDoc rotation of every ref of the line in the CPL export,
# because JLC's 0 follows the tape/reel orientation. Not in BOM_DESCRIPTIVE: it changes what the factory places.
# `lcsc` is a code the student or an import declared for the line; what LCSC answered is in supply-log
# a change to one of these makes the old stock/price answer stale
SUPPLY_KEYS = ("mpn", "lcsc")
# `footprint_lock` is the footprint name an order-only swap proved "same" (design vs ordering: partlib keeps it);
# a change of one of these without a new lock voids the old one: the part is a design change again
LOCK_BREAKS = ("mpn", "lcsc", "package", "value")
CODE_RISK = "LCSC code is another part"       # the risk tag for a supply answer with `code_mismatch`
SUPPLIERS = ("LCSC", "Mouser", "DigiKey")


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def log_ok(rec):
    """An altium-log record that ended well: no error, no problems, nothing restored, nothing failed."""
    return not (rec.get("error") or rec.get("problems") or rec.get("restored") or rec.get("failed"))


def _sheet_doc_records(project):
    """({sheet id: SchDoc file name} as recorded, {ids whose record was dropped and not recorded again})."""
    out, dropped = {}, set()
    for e in read_jsonl(pdir(project) / "altium-log.jsonl"):
        for k in e.get("sheet_docs_drop") or []:
            out.pop(str(k), None)
            dropped.add(str(k))
        for k, v in (e.get("sheet_docs") or {}).items():
            out[str(k)] = str(v)
            dropped.discard(str(k))
    return out, dropped


def sheet_docs(project):
    """{sheet id: SchDoc file name} as the Altium bridge last recorded it (altium-log.jsonl "sheet_docs": written by add_sheet, the
    skeleton and the draw, right after Altium drew), for the sheets the design has now: the record of a removed sheet is not
    used. A sheet may live in a file not named after it (the empty Main.SchDoc a new project starts with is drawn on by the first
    sheet)."""
    live = set(sheet_ids(project))
    return {k: v for k, v in _sheet_doc_records(project)[0].items() if k in live}


def undrawn_sheets(project):
    """([sheet ids of the design with no good drawing], [those a draw could not draw]), from the draw records of altium-log.jsonl
    ("draw-schematic" / "draw-skipped"). A sheet counts as drawn when its recorded SchDoc was drawn by a record that found no mismatch with the netlist
    on it (check_schematic findings, "check_problems", are findings on a drawn sheet, not a missing drawing) and no later draw skipped it. ([], []) when no draw was ever recorded (nothing to hold the sheets against)."""
    good, skipped, seen = {}, set(), False
    for e in read_jsonl(pdir(project) / "altium-log.jsonl"):
        if e.get("op") not in ("draw-schematic", "draw-skipped") or e.get("error") or e.get("restored") or e.get("failed"):
            continue
        seen = True
        found = {str(p) for p in e.get("check_problems") or []}          # check_schematic findings: the sheet is drawn and saved, they are findings on it
        probs = [str(p) for p in e.get("problems") or [] if str(p) not in found]
        for sid, doc in (e.get("sheet_docs") or {}).items():
            good[str(doc).lower()] = not any(p.startswith(f"sheet {sid}:") for p in probs)
            skipped.discard(str(sid))
        for x in e.get("skipped") or []:
            skipped.add(str(x.get("sheet")))
            if x.get("doc"):
                good[str(x["doc"]).lower()] = False
    if not seen:
        return [], []
    docs = sheet_docs(project)
    missing = [s for s in sheet_ids(project) if s in skipped or not good.get(str(docs.get(s) or "").lower())]
    return missing, [s for s in missing if s in skipped]


def sheet_docs_reset(project):
    """Sheet ids made anew after a sheet of that id was removed, not drawn since: a file of the old sheet is theirs only when empty."""
    return _sheet_doc_records(project)[1]


def _drop_sheet_doc(project, sid):
    """A sheet is removed or made anew: its recorded file stops being its file (sheet_docs_reset)."""
    if (pdir(project) / "altium-log.jsonl").is_file() and str(sid) in _sheet_doc_records(project)[0]:
        append(project, "altium-log.jsonl", {"ts": now(), "by": "store", "op": "sheet-docs", "sheet_docs_drop": [str(sid)]})


def now_ms():
    """Log records are ordered against the usage log's clicks (millisecond stamps): a second-precision stamp sorts before the click that caused it."""
    return dt.datetime.now().isoformat(timespec="milliseconds")


def pdir(project):
    return workspace.project_dir(project)


# ---------------------------------------------------------------- files

def read_jsonl(path):
    """The records of a jsonl log. A torn line (cut inside a character or inside the JSON) is skipped when reading and stays in the file."""
    return safeio.jsonl(path)


# ---- one model build = one computation: the derived BOM, the pin gaps and the pin fingerprints are asked for many times while the model
# is built (every stage, every page counter). Inside build_scope() each is computed once; any write through this module drops them all.
_BUILD = threading.local()


class build_scope:
    """`with store.build_scope():` the expensive derived reads below are memoised for the length of the block (this thread only)."""
    def __enter__(self):
        self.outer = getattr(_BUILD, "memo", None) is not None
        if not self.outer:
            _BUILD.memo = {}
        return self

    def __exit__(self, *exc):
        if not self.outer:
            _BUILD.memo = None
        return False


def memoised(key, compute):
    """compute() once per build scope for `key` (a copy comes back each time: callers may change what they get); outside a scope, always."""
    memo = getattr(_BUILD, "memo", None)
    if memo is None:
        return compute()
    if key not in memo:
        memo[key] = copy.deepcopy(compute())
    return copy.deepcopy(memo[key])


def _forget():
    memo = getattr(_BUILD, "memo", None)
    if memo:
        memo.clear()


def _write_text(path, text):
    """write_text for a file the server writes (bom.json, netlist sheets): the project guard is told what was written."""
    _forget()
    safeio.atomic_write_text(path, text, around=project_guard.writing)


def append(project, filename, record):
    _forget()
    path = pdir(project) / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    with project_guard.writing(path):
        safeio.append_line(path, json.dumps(record, ensure_ascii=False))
    import activity
    activity.from_store(pdir(project).name, filename, record)     # the project's timeline (activity.jsonl) gets the same line
    return record


# ---------------------------------------------------------------- BOM

def offset_dropped(line, changes):
    """The CPL rotation offset a change to `line` clears (the part really changes: mpn, lcsc or package differ and
    the change does not set the offset itself), else None."""
    if "cpl_rotation" in changes or not _has_offset(line.get("cpl_rotation")):
        return None
    if any(k in changes and not _same_field(k, changes[k], line.get(k)) for k in ("mpn", "lcsc", "package")):
        return line["cpl_rotation"]
    return None


def _has_offset(v):
    try:
        return bool(float(v))
    except (TypeError, ValueError):
        return False


def bom_lines(project):
    """Fold bom-log.jsonl into lines, in the order they first appeared."""
    lines, first = {}, {}
    for ev in read_jsonl(pdir(project) / "bom-log.jsonl"):
        key = ev.get("line")
        if not key:
            continue
        first.setdefault(key, len(first))     # a deleted line that is restored comes back in its old place
        if ev.get("removed"):                # an undo of a line the log had added, or a deleted line
            lines.pop(key, None)
            continue
        line = lines.setdefault(key, {"key": key, "refs": []})
        ch = ev.get("changes") or {}
        if "footprint_lock" not in ch and any(k in ch for k in LOCK_BREAKS):
            line.pop("footprint_lock", None)
        if offset_dropped(line, ch) is not None:
            line.pop("cpl_rotation", None)       # a turn proved for the old part says nothing about the new one
        line.update(ch)
    for line in lines.values():
        # a line approved without references is still known by its key when that is a designator
        if not line.get("refs") and re.fullmatch(r"[A-Za-z]+\d+", line["key"]):
            line["refs"] = [line["key"]]
    return sorted(lines.values(), key=lambda l: first[l["key"]])


def _supply_fits(ev, line):
    """A supply answer belongs to the MPN it was asked for (as written) and, when it records one, the declared LCSC
    code (any case, any spaces)."""
    norm = lambda v: str(v or "").strip().upper()
    return all((ev.get(k) == line.get(k)) if k == "mpn" else (k not in ev or norm(ev[k]) == norm(line.get(k)))
               for k in SUPPLY_KEYS)


def supply_for(project):
    """Latest answer per (line, supplier), only while it still matches the MPN and the declared LCSC code.
    A line whose MPN or code changed since the last check has no supply: the UI shows
    "checking" until a skill run answers for the new part."""
    by_key = {l["key"]: l for l in bom_lines(project)}
    out = {}
    for ev in read_jsonl(pdir(project) / "supply-log.jsonl"):
        line = by_key.get(ev.get("line"))
        if not line or not _supply_fits(ev, line):
            continue
        item = {
            "stock": ev.get("stock"), "unit_price": ev.get("unit_price"),
            "qty_break": ev.get("qty_break"), "checked_at": ev.get("ts"),
            "source": ev.get("source"),
        }
        for opt_key in ("library_type", "package", "code", "datasheet_url", "exact", "code_mismatch"):
            if opt_key in ev:
                item[opt_key] = ev[opt_key]
        out.setdefault(ev["line"], {})[ev["supplier"]] = item
    return out


def library_parts(project):
    """library-log.jsonl -> {line: entry}. An entry says what exists, where the
    model came from, whether a skill verified it, and whether the STUDENT
    accepted it. 'ok' needs both."""
    parts = {}
    for ev in read_jsonl(pdir(project) / "library-log.jsonl"):
        key = ev.get("line")
        if key:
            parts.setdefault(key, {"line": key}).update(ev.get("changes") or {})
    return parts


def passed_by_table(entry):
    """A pass that the datasheet's pin-table check wrote (method "pin-table"). An older pass, from the text matching that
    could pass a swapped pair, is not a verification."""
    entry = entry or {}
    return entry.get("verify") == "pass" and entry.get("method") == "pin-table"


def _legacy_pass(entry):
    """verify == "pass" without the pin-table method and not accepted by the student: it must be verified again."""
    entry = entry or {}
    return (entry.get("verify") == "pass" and entry.get("method") != "pin-table"
            and not (entry.get("accepted") or entry.get("pins_accepted") or (entry.get("pin_decision") or {}).get("status") == "accepted"))


def ui_entry(entry):
    """The library entry as the page shows it: a legacy pass reads as unchecked (Verify, not Accept). An accept is never revoked."""
    if not _legacy_pass(entry):
        return entry
    return {**entry, "verify": "unchecked", "legacy_pass": True}


def library_status(line, entry):
    if line.get("library") == "std":
        return "std"
    if not entry:
        return "missing"
    have = entry.get("symbol") and entry.get("footprint")
    if not have:
        return "missing"
    if entry.get("verify") == "pass" and entry.get("accepted"):
        return "ok"
    return "review"


def library_manifest(project):
    """library/manifest.json (written by partlib.prepare) as {line: entry}; {} when there is none yet."""
    try:
        man = json.loads(safeio.read_text(pdir(project) / "library" / "manifest.json"))
    except (OSError, ValueError):
        return {}
    return man if isinstance(man, dict) else {}


def manifest_status(status, built):
    """The library state of a line the build pipeline knows: its own verdict unless the student already accepted the part."""
    if status in ("std", "ok") or built is None:
        return status
    if built.get("status") == "error":
        return "error"                       # a footprint the converter could not keep truthfully: its own state, not "to verify"
    if built.get("status") == "missing":
        return "missing"
    return "ok" if built.get("built") else "review"


def line_availability_and_risk(line, best=None, build_qty=5):
    supply = line.get("supply")
    q = qty(line)

    lib_type = ""
    if supply:
        lcsc_sup = supply.get("LCSC") or {}
        lib_type = lcsc_sup.get("library_type") or (best or {}).get("library_type") or ""
    if not lib_type:
        lib_type = line.get("library_type") or ""

    unit_price = best.get("unit_price") if best else None
    cost_per_board = round(q * unit_price, 4) if (unit_price is not None and q > 0) else 0.0

    if supply is None:
        availability = "unchecked"
        risk = ["not checked"]
        return availability, lib_type, cost_per_board, risk

    stock = best.get("stock", 0) if best else 0
    if not best and supply:
        stock = max((s.get("stock") or 0) for s in supply.values())

    board_qty = q if q > 0 else 1
    threshold = board_qty * build_qty * 10

    risk = []
    if stock <= 0:
        availability = "none"
        risk.append("out of stock")
    elif stock < threshold or lib_type == "Extended":
        availability = "low"
        if stock < threshold:
            risk.append("low stock")
        if lib_type == "Extended":
            risk.append("Extended fee")
    else:
        availability = "ok"

    if stock <= 0 and lib_type == "Extended" and "Extended fee" not in risk:
        risk.append("Extended fee")

    exact_flags = [s.get("exact") for s in supply.values() if s.get("exact") is not None]
    if exact_flags and not all(exact_flags):
        risk.append("no exact MPN match")
    if any(s.get("code_mismatch") for s in supply.values()):
        risk.append(CODE_RISK)

    return availability, lib_type, cost_per_board, risk


def bom(project, write=True):
    """The derived BOM: lines + supply + library state. Also written to
    bom.json for any agent that would rather read a file. Without write, once per build_scope."""
    if not write:
        return memoised(("bom", project), lambda: _bom(project, False))
    return _bom(project, True)


def _bom(project, write):
    lines = bom_lines(project)
    supply = supply_for(project)
    lib = library_parts(project)
    man = library_manifest(project)
    sheets, wired = {}, set()
    for sh in sheet_ids(project):
        for part in load_sheet(project, sh).get("parts", []):
            sheets.setdefault(part["ref"], (sh, part.get("section")))
            if any(pin_wired(p) for p in part.get("pins", [])):
                wired.add(part["ref"])
    import order_options
    build_qty = order_options.boards(project)         # the project's own N, else the config default
    if write:
        import pin_decisions
        pin_decisions.stamp_legacy(project, lines, lib)       # a legacy "accepted as is" gets the fingerprint it lasts against
        try:
            import pin_model
            if MODEL_CHECK:
                pin_model.stamp(project, lines, lib)           # the audit record of a part the library model verifies
        except (OSError, KeyError, ValueError, ImportError):
            pass
    for l in lines:
        l["supply"] = supply.get(l["key"])
        entry = lib.get(l["key"])
        l["library"] = manifest_status(library_status(l, entry), man.get(l["key"]))
        l["library_entry"] = ui_entry(entry)
        l["pins_status"], l["pins_issues"] = pins_status(l, entry, project, wired=wired)
        # a conflict of names alone (verify_part): the tag says so; it stays a mismatch with its own look everywhere
        l["pins_names_only"] = l["pins_status"] == "mismatch" and bool(l["pins_issues"]) and (entry or {}).get("names_only") == l["pins_issues"]
        l["pins_basis"] = pins_basis(project, l, entry, l["pins_status"])
        l["pins_evidence"] = (None if l["pins_status"] != "verified" else pins_evidence(project, l, entry)[0] if l["pins_basis"] == "datasheet"
                              else entry["agent_read"]["evidence"] if l["pins_basis"] == "agent_read" else None)
        l["pin_decision"] = _decision_view(project, l, entry) if l["pins_status"] == "accepted" else None
        l["on_sheet"] = sorted({sheets[r][0] + ":" + (sheets[r][1] or "") for r in l.get("refs", []) if r in sheets})
        if l["on_sheet"] and (l["library_entry"] or {}).get("issues") == NO_SHEET_PINS:
            l["library_entry"] = {**l["library_entry"], "issues": STALE_CHECK}
        # refs no netlist sheet places, while sheets exist: an orphan line shows "not on any sheet" with Delete at hand
        l["off_sheet"] = [r for r in l.get("refs", []) if r not in sheets] if sheets else []
        l["role"] = l.get("role") or ""

        b = best_offer(l)
        avail, lib_type, cost_pb, risk = line_availability_and_risk(l, b, build_qty=build_qty)
        l["availability"] = avail
        l["library_type"] = lib_type
        l["cost_per_board"] = cost_pb
        l["risk"] = risk

        sup_dict = l.get("supply") or {}
        lcsc_sup = sup_dict.get("LCSC") or {}
        if lcsc_sup.get("code") and not l.get("code"):
            l["code"] = lcsc_sup["code"]
        if lcsc_sup.get("datasheet_url") and not l.get("datasheet_url"):
            l["datasheet_url"] = lcsc_sup["datasheet_url"]
    short = role_findings(lines)
    for l in lines:
        l["role_finding"] = short.get(l["key"], "")
    rows = [{"key": l["key"], "role": l.get("role"), "refs": l.get("refs")} for l in lines]
    for l, row in zip(lines, rows):
        l["role_missing"] = role_refs.missing_count(row, rows) if l["role_finding"] else 0      # how many parts the one-click card adds
    if write:
        # only a real change is written: the page reads the state (and so this) on every view, which must not touch the file
        p = pdir(project) / "bom.json"
        text = json.dumps([_one_lcsc(l) for l in lines], ensure_ascii=False, indent=2)
        try:
            same = p.read_text(encoding="utf-8") == text
        except (OSError, UnicodeDecodeError):
            same = False
        if not same:
            p.parent.mkdir(parents=True, exist_ok=True)
            _write_text(p, text)
    return lines


def _one_lcsc(line):
    """R3 / F-J (b): bom.json holds one LCSC code per line: the code the line declares (lcsc) wins, else the code LCSC answered (code); both names carry it."""
    one = str(line.get("lcsc") or line.get("code") or "").strip()
    if not one:
        return line
    return {**line, "lcsc": one, "code": one}


def has_part_number(line):
    """A line the suppliers can be asked about: a real MPN (not a dash) or a declared LCSC code."""
    mpn = (line.get("mpn") or "").strip()
    return mpn not in ("", "—", "-") or bool((line.get("lcsc") or "").strip())


def qty(line):
    return 0 if (line.get("dnp") or line.get("nobuy")) else len(line.get("refs", []))


def role_findings(lines, waiting=(), extra=()):
    """{line key: finding} where a line holds fewer parts than its role names (role_refs). With `waiting` (pending BOM
    proposals) each of those is judged as the BOM would read with all of them approved, and the keys are their ids."""
    judged, rows = _role_judged(lines, waiting, extra)
    return {k: f for k, row in judged for f in [role_refs.finding(row, rows)] if f}


def role_missing(lines, waiting=(), extra=()):
    """{key or card id: parts missing}, the same judgement and keys as role_findings, only where there is a finding."""
    judged, rows = _role_judged(lines, waiting, extra)
    return {k: n for k, row in judged for n in [role_refs.missing_count(row, rows)] if n and role_refs.finding(row, rows)}


def _role_judged(lines, waiting=(), extra=()):
    state = {l["key"]: {"key": l["key"], "role": l.get("role"), "refs": l.get("refs")} for l in lines}
    for row in extra:            # the lines the same turn proposes, not recorded yet: their parts count for a line judged before them
        state.setdefault(row["key"], dict(row))
    waiting = [p for p in waiting if not delete_spec(p)]
    for p in waiting:
        row = state.setdefault(p["line"], {"key": p["line"], "role": "", "refs": []})
        row.update({k: v for k, v in (p.get("changes") or {}).items() if k in ("role", "refs")})
    rows = list(state.values())
    judged = [(p["id"], state[p["line"]]) for p in waiting] if waiting else [(r["key"], r) for r in rows]
    return judged, rows


def propose_missing_refs(project, line, session=None):
    """The one-click answer to 'the role names N parts but there are M': a normal pending BOM card that gives the line the next free
    refs of its prefix (propose_bom's qty path), so value, package and MPN stay the line's own. For a line still waiting for approval
    the card is its own card raised (propose_bom replaces it), so there is still ONE card. ValueError when nothing is missing."""
    lines = bom_lines(project)
    waiting = [p for p in proposals(project) if (p.get("kind") or "bom") == "bom" and p.get("status") == "pending"
               and p.get("new") and p.get("line") == line and line not in {l["key"] for l in lines} and not delete_spec(p)]
    if waiting:
        card = waiting[-1]
        n = role_missing(lines, [card]).get(card["id"], 0)
        row = {"refs": list((card.get("changes") or {}).get("refs") or []), "role": (card.get("changes") or {}).get("role")}
    else:
        rows = [{"key": l["key"], "role": l.get("role"), "refs": l.get("refs")} for l in lines]
        row = next((r for r in rows if r["key"] == line), None)
        n = role_refs.missing_count(row, rows) if row else 0
    if n < 1:
        raise ValueError(f"Nothing is missing on {line}: its role does not name more parts than it holds")
    return propose_bom(project, line, {"qty": len(row["refs"]) + n}, session=session,
                       reason=f"Adds the {n} missing part{'s' if n != 1 else ''} the role \"{row['role']}\" names")


def bom_shortfalls(project):
    """{line key: (parts the text says, parts held)} for BOM lines that hold fewer parts than their role or the reason of the card that set it
    implies, for any kind of part (role_refs.shortfall). Passive lines the role check (role_findings) judges are included, counted from the role alone."""
    lines = bom_lines(project)
    reasons = {}
    for ev in read_jsonl(pdir(project) / "bom-log.jsonl"):
        if ev.get("line") and {"role", "refs"} & set(ev.get("changes") or {}):
            reasons[ev["line"]] = ev.get("reason") or ""
    out = {}
    for l in lines:
        others = [(o.get("role"), o.get("refs")) for o in lines if o["key"] != l["key"]]
        got = role_refs.shortfall(l.get("role"), reasons.get(l["key"], ""), l.get("refs"), others)
        if got:
            out[l["key"]] = got
    for k in role_findings(lines):
        if k not in out:
            row = next(l for l in lines if l["key"] == k)
            want = role_refs.parts_named(row.get("role"))
            out[k] = (max(want, len(row.get("refs") or []) + 1), len(row.get("refs") or []))
    return out


def proposal_role_finding(project, pid, extra=()):
    """The role finding of one pending proposal, counting the lines `extra` ({key, role, refs}: the rest of its turn)."""
    waiting = [p for p in proposals(project) if p.get("kind") == "bom" and p.get("status") == "pending" and p.get("line")]
    return role_findings(bom_lines(project), waiting, extra).get(pid, "")


def best_offer(line, supply=None):
    supply = supply if supply is not None else line.get("supply") or {}
    best = None
    for name in SUPPLIERS:
        s = supply.get(name)
        if not s or s.get("unit_price") is None:
            continue
        if (s.get("stock") or 0) >= max(qty(line), 1) and (best is None or s["unit_price"] < best["unit_price"]):
            best = {"supplier": name, **s}
    return best


def totals(lines):
    # 3.07 USD: Economic assembly "Feeder Loading" per Extended part, https://jlcpcb.com/help/article/pcb-assembly-price
    # (page dated Sep 09 2026, read 2026-10-14). Standard assembly charges 1.53 for Basic and Extended alike.
    ext_fee_usd = float(workspace.get("jlc.extended_fee_usd", 3.07))
    t = {"lines": len(lines), "parts": 0, "cost": 0.0, "buy": 0, "in_stock": 0,
         "out_of_stock": 0, "checking": 0, "to_verify": 0, "library_error": 0,
         "cost_per_board": 0.0, "extended_fee": 0.0}
    extended_parts = set()
    total_cost_per_board = 0.0
    for l in lines:
        q = qty(l)
        t["parts"] += q
        if l.get("library") in ("review", "missing") and not (l.get("dnp") or l.get("nobuy")):
            t["to_verify"] += 1          # lines whose library models wait for a look (not pins: pin_counts is that number)
        if l.get("library") == "error":
            t["library_error"] += 1
        if not q:
            continue
        t["buy"] += 1
        if l.get("supply") is None:
            t["checking"] += 1
            continue
        b = best_offer(l)
        if b:
            t["in_stock"] += 1
            line_cost = b["unit_price"] * q
            t["cost"] += line_cost
            total_cost_per_board += line_cost
        else:
            t["out_of_stock"] += 1

        lib_type = l.get("library_type")
        if not lib_type and l.get("supply"):
            lcsc_sup = (l["supply"].get("LCSC") or {})
            lib_type = lcsc_sup.get("library_type")
        if lib_type == "Extended":
            part_id = l.get("mpn") or l.get("code") or l.get("key")
            extended_parts.add(part_id)

    t["cost"] = round(t["cost"], 4)
    t["cost_per_board"] = round(total_cost_per_board, 4)
    t["extended_fee"] = round(len(extended_parts) * ext_fee_usd, 2)
    return t


# ---------------------------------------------------------------- proposals

_CARD_CHECKS = {}              # (project, pid) -> (inputs signature, the checks it gave, or None)
_CARD_CHECK_ERRORS = set()     # (project, pid, error) already written to the run log


def _inputs_sig(project):
    """What a card's checks read, as file stats: the sources (datasheets), the idea, the BOM log. A poll with nothing changed costs a few stats."""
    base, out = pdir(project), []
    try:
        for f in sorted((base / "sources").iterdir()):
            st = f.stat()
            out.append((f.name, st.st_mtime_ns, st.st_size))
    except OSError:
        pass
    for name in ("idea.json", "bom-log.jsonl", "bom.json", "library-log.jsonl"):
        try:
            st = (base / name).stat()
            out.append((name, st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((name, 0, 0))
    return tuple(out)


def _refresh_card_checks(project, r):
    key, sig = (project, r.get("id")), _inputs_sig(project)
    hit = _CARD_CHECKS.get(key)
    if hit and hit[0] == sig:
        pc = hit[1]
    else:
        try:
            import part_checks
            pc = part_checks.check_card(project, r["line"], r.get("changes") or {}, r.get("reason") or "")
            if not (pc["flags"] or pc["not_determined"] or pc["checked"]):
                pc = None
        except Exception as exc:                 # the card keeps what it had; the run log gets one line per card and error
            err = (project, r.get("id"), f"{type(exc).__name__}: {exc}")
            if err not in _CARD_CHECK_ERRORS:
                _CARD_CHECK_ERRORS.add(err)
                try:
                    import runlog
                    runlog.exception("card_checks_failed", exc, project=project, proposal=r.get("id"))
                except Exception:                # noqa: BLE001 - logging never breaks the state
                    pass
            _CARD_CHECKS[key] = (sig, r.get("checks"))
            return
        _CARD_CHECKS[key] = (sig, pc)
    if pc is None:
        r.pop("checks", None)
    else:
        r["checks"] = pc


def proposals(project):
    """proposals.jsonl -> one row per proposal with its current status."""
    rows = {}
    for ev in read_jsonl(pdir(project) / "proposals.jsonl"):
        pid = ev.get("id")
        if not pid:
            continue
        if pid in rows and ev.get("status") in ("approved", "rejected"):
            rows[pid].update(status=ev["status"], decided_at=ev.get("ts"), decided_by=ev.get("by"))
            if ev.get("replaced_by"):
                rows[pid]["replaced_by"] = ev["replaced_by"]
            if ev.get("after_hash"):
                rows[pid]["after_hash"] = ev["after_hash"]
        elif pid in rows and ev.get("status") == "undone":
            rows[pid].update(status="undone", undone_at=ev.get("ts"), undone_by=ev.get("by"))
        elif pid in rows and ev.get("together"):
            rows[pid]["together"] = ev["together"]            # the cards of one move decided together: an undo undoes them together
        elif pid in rows and ev.get("lcsc_match"):
            rows[pid]["lcsc_match"] = ev["lcsc_match"]        # shown on the card only: approving never writes it into the BOM
        elif pid not in rows and not ev.get("lcsc_match"):     # a late lookup answer for a card that is gone makes no row
            rows[pid] = dict(ev)
    for r in rows.values():             # a pending net current shows the value as it is NOW, so the card reads "was 2 A, this sets 0.5 A"
        if r.get("kind") == "net_current" and r.get("status") == "pending":
            now_a = net_currents(project).get(r.get("line"))
            if now_a != (r.get("before") or {}).get("current_a"):
                r["note"] = f"now {now_a:g} A; this sets {r['changes']['current_a']:g} A" if now_a is not None and r["changes"].get("current_a") is not None \
                    else f"changed since it was proposed: now {'no current' if now_a is None else format(now_a, 'g') + ' A'}"
            r["before"] = {"current_a": now_a}
    for r in rows.values():             # B4: a waiting card that said "not checked" runs its checks again when what they read has changed (a datasheet that arrived since)
        if (r.get("kind") or "bom") == "bom" and r.get("status") == "pending" and (r.get("checks") or {}).get("not_determined") and r.get("line"):
            _refresh_card_checks(project, r)
    pend = {i: r for i, r in rows.items() if (r.get("kind") or "bom") == "bom" and r.get("status") == "pending"}
    for r in pend.values():             # B11: cards of one move are decided together; each says so, and names the others
        mates = [pend[i] for i in r.get("needs") or [] if i in pend] + [q for q in pend.values() if r["id"] in (q.get("needs") or [])]
        if mates:
            r["linked"] = [q["id"] for q in mates]
            r["linked_note"] = ("One move: " + ", ".join(f"{q['line']}" for q in mates) + " changes with this card. "
                                "Approving or rejecting either decides both, so no designator is left on no line.")
    waiting = [r for r in rows.values()
               if (r.get("kind") or "bom") == "bom" and r.get("status") == "pending" and r.get("line") and not delete_spec(r)]
    if waiting:                         # the card says when the line would hold fewer parts than its role names
        all_lines = bom_lines(project)
        short, miss = role_findings(all_lines, waiting), role_missing(all_lines, waiting)
        for r in waiting:
            if r["id"] in short:
                r["role_finding"] = short[r["id"]]
                r["role_missing"] = miss.get(r["id"], 0)
    return list(rows.values())


def _new_proposal_id(project):
    """Time-ordered id; a suffix keeps two proposals in the same millisecond apart."""
    base = "p" + dt.datetime.now().strftime("%Y%m%d%H%M%S%f")[:17]
    taken = {p["id"] for p in proposals(project)}
    pid, n = base, 1
    while pid in taken:
        pid, n = f"{base}-{n}", n + 1
    return pid


ORDER_ONLY = ("mpn", "lcsc", "manufacturer", "footprint_lock")      # what an order-only swap may change


def _vet_lock(project, line, changes, known):
    """(changes, note). A `footprint_lock` is kept only when the change touches nothing but the order fields and the
    footprint match is proven now ("same" footprint and function, for the LCSC code of the change, on a library built
    for the current BOM); else it is dropped, the part is a design change as without a lock, and the note says why."""
    bare = {k: v for k, v in changes.items() if k != "footprint_lock"}
    if not changes.get("footprint_lock"):
        return bare, ""
    if not known or not changes.get("lcsc"):
        return bare, "no footprint lock: a new line or a change with no LCSC code proves nothing"
    if set(changes) - set(ORDER_ONLY):
        return bare, "no footprint lock: the change is more than an order swap (" + ", ".join(sorted(set(changes) - set(ORDER_ONLY))) + ")"
    import partlib_order
    m = partlib_order.footprint_match(project, line, changes["lcsc"])
    if m["match"] == "same" and m["footprint"] == changes["footprint_lock"]:
        return changes, ""
    return bare, f"no footprint lock: {m['match']} ({m['why']}): a design change"


def cpl_rotation_value(value):
    """A CPL rotation offset as an int in 0..270 (a multiple of 90, any sign); None for "" / None (clears the offset);
    ValueError for anything else."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        raise ValueError("cpl_rotation must be a number of degrees, a multiple of 90")
    try:
        deg = float(str(value).strip().removesuffix("deg").strip()) if isinstance(value, str) else float(value)
    except (TypeError, ValueError):
        raise ValueError(f"cpl_rotation must be a number of degrees, a multiple of 90, not {value!r}") from None
    if deg != deg or deg in (float("inf"), float("-inf")) or deg % 90:
        raise ValueError(f"cpl_rotation must be a multiple of 90 degrees, not {value!r}")
    return int(deg) % 360


def _cards_equal(a, b):
    """A BOM field value as the card says it against what the line holds: strings by their trimmed text, lists element by element."""
    if isinstance(a, (list, tuple)) or isinstance(b, (list, tuple)):
        return [str(x).strip() for x in (a or [])] == [str(x).strip() for x in (b or [])]
    return str(a if a is not None else "").strip() == str(b if b is not None else "").strip()


def _fmt_field(v):
    return ", ".join(map(str, v)) if isinstance(v, (list, tuple)) else str(v)


def _removal_cards(project, line, ref):
    """Pending cards that take `ref` off `line` (a delete card, or a refs card that no longer lists it): [card]."""
    out = []
    for q in proposals(project):
        if (q.get("kind") or "bom") != "bom" or q.get("status") != "pending" or q.get("line") != line:
            continue
        spec = delete_spec(q)
        if spec is not None:
            if spec[0] == "whole" or ref in (spec[1] or []):
                out.append(q)
        elif isinstance((q.get("changes") or {}).get("refs"), list) and ref not in q["changes"]["refs"]:
            out.append(q)
    return out


def _plan_ref_moves(project, line, changes, existing):
    """B9: what a card that puts designators on `line` needs, decided when the card is PROPOSED, never at the click.
    Returns the ids of the pending cards that take those designators off the line that holds them now (the cards are approved
    or rejected together, see _linked_cards). Refused here when a designator is held by another line and no waiting card
    takes it off, or when another waiting card puts it on a third line."""
    refs = changes.get("refs")
    if not isinstance(refs, list):
        return []
    mine = set(existing.get(line, {}).get("refs") or [])
    added = [r for r in refs if r not in mine]
    if not added:
        return []
    for q in proposals(project):
        if (q.get("kind") or "bom") == "bom" and q.get("status") == "pending" and q.get("line") not in (None, line) and delete_spec(q) is None:
            had = set(existing.get(q["line"], {}).get("refs") or [])
            both = [r for r in added if r in set((q.get("changes") or {}).get("refs") or []) - had]
            if both:
                raise ValueError(f"No card: {', '.join(both)} is already waiting to go on line {q['line']} (card {q['id']}); "
                                 f"a designator is on one line only. Reject that card first, or use other designators")
    needs = []
    for r, other in _duplicate_refs(project, line, added):
        cards = _removal_cards(project, other, r)
        if not cards:
            raise ValueError(f"No card: {r} is on line {other} already (this card is for line {line}); a designator is on one line only. "
                             f"Propose taking {r} off line {other} first (in the same turn, before this card), then this one")
        needs.extend(c["id"] for c in cards if c["id"] not in needs)
    return needs


def _removal_refs(project, q):
    """The designators card `q` takes off its own line: a delete card's, or those a refs card leaves out."""
    cur = next((l for l in bom_lines(project) if l["key"] == q.get("line")), None)
    have = list((cur or {}).get("refs") or [])
    spec = delete_spec(q)
    if spec is not None:
        return have if spec[0] == "whole" else [r for r in spec[1] if r in have]
    new = (q.get("changes") or {}).get("refs")
    return [r for r in have if r not in new] if isinstance(new, list) else []


def linked_ids(project, prop):
    """Ids of the pending cards decided together with `prop` (empty for a card on its own)."""
    return [q["id"] for q in _linked_cards(project, prop)] if (prop.get("kind") or "bom") == "bom" else []


def _linked_cards(project, prop):
    """The other pending cards that must be decided together with `prop` (a designator moves from one line to another on two cards):
    those it needs, those that need it, and theirs. Cards that take designators off a line come first, so approving in this order
    never leaves a designator on two lines or on none."""
    rows = {p["id"]: p for p in proposals(project) if (p.get("kind") or "bom") == "bom" and p.get("status") == "pending"}
    group, todo = {prop["id"]}, [prop["id"]]
    while todo:
        cur = rows.get(todo.pop())
        if not cur:
            continue
        near = [i for i in cur.get("needs") or [] if i in rows] + [i for i, q in rows.items() if cur["id"] in (q.get("needs") or [])]
        for i in near:
            if i not in group:
                group.add(i)
                todo.append(i)
    group.discard(prop["id"])
    return sorted((rows[i] for i in group), key=lambda q: (bool(q.get("needs")), q["ts"]))


def propose_bom(project, line, changes, reason="", sources=(), library=None, session=None, new=False, reserved=(), batch_rows=()):
    """Record a proposal. Nothing about the BOM changes until the student approves.
    `reserved`: refs other proposals of the same turn use (kept free when refs are added for a qty).
    `batch_rows`: [{key, role, refs}] the other cards of the same turn (their parts count toward a role that names several, W7).
    changes {"deleted": true} deletes the line, {"remove": ["R3"]} takes refs off it (propose_bom_delete)."""
    if isinstance(changes, dict) and changes.get("remove") and not changes.get("deleted"):
        pend = [p for p in proposals(project) if p.get("kind") == "bom" and p.get("status") == "pending"
                and p.get("new") and p.get("line") == line]
        if pend and line not in {l["key"] for l in bom_lines(project)}:       # refs of a line not in the BOM yet: off the card
            drop = set(_split_refs(changes["remove"]) or [])
            old = dict(pend[-1].get("changes") or {})
            keep = [r for r in old.get("refs") or [] if r not in drop]
            if not keep:
                raise ValueError(f"{line} would have no refs left: reject its card instead")
            old["refs"] = keep
            if "qty" in old:
                old["qty"] = len(keep)
            return propose_bom(project, line, old, reason=reason or pend[-1].get("reason") or "", sources=sources,
                               library=library, session=session, new=True, reserved=reserved)
    if isinstance(changes, dict) and (changes.get("deleted") or changes.get("remove")):
        return propose_bom_delete(project, line, None if changes.get("deleted") else changes.get("remove"),
                                  reason=reason, sources=sources, session=session)
    unstored = [k for k in changes if k not in STORED_FIELDS]
    if unstored:
        raise ValueError(f"No card: {', '.join(map(str, unstored))} {'is' if len(unstored) == 1 else 'are'} not stored in the BOM "
                         f"(a BOM line holds: {', '.join(BOM_FIELDS)}), so approving it would change nothing; no card was created")
    if "cpl_rotation" in changes:
        changes = {**changes, "cpl_rotation": cpl_rotation_value(changes["cpl_rotation"])}
    asked_changes = dict(changes)
    existing = {l["key"]: l for l in bom_lines(project)}
    older = []
    if line in existing:
        # B10: a newer card for a line replaces the older waiting cards for it (the older ones are shown as "Replaced", and what only
        # they said is not carried over: a part number never inherits the supplier code of another), so there are never two cards
        # for one line that both could be approved.
        linked = {i for p in proposals(project) if p.get("status") == "pending" for i in (p.get("needs") or [])}
        older = [p for p in proposals(project) if (p.get("kind") or "bom") == "bom" and p.get("status") == "pending"
                 and p.get("line") == line and not delete_spec(p) and not p.get("needs") and p["id"] not in linked]
    if line not in existing:
        # a line still waiting for approval: this card replaces it, carrying what it already said
        waiting = [p for p in proposals(project) if p.get("kind") == "bom" and p.get("status") == "pending"
                   and p.get("new") and p.get("line") == line]
        if waiting:
            old = waiting[-1].get("changes") or {}
            asked = changes
            changes, library, new = {**old, **changes}, library or waiting[-1].get("library"), True
            if "qty" in asked and "refs" not in asked and isinstance(old.get("refs"), list):
                # the refs the earlier card got from its qty follow the new qty (more are added below, fewer are cut here)
                want_n = asked["qty"] if isinstance(asked["qty"], int) else int(asked["qty"]) if str(asked["qty"]).strip().isdigit() else 0
                changes["refs"] = old["refs"][:want_n] if want_n >= 1 else old["refs"]
            for p in waiting:
                append(project, "proposals.jsonl", {"id": p["id"], "ts": now_ms(), "status": "rejected", "by": "superseded"})
    if line not in existing and not new:
        raise ValueError(f"no BOM line {line!r} (use new: true to propose a new line)")
    changes, lock_note = _vet_lock(project, line, changes, line in existing)
    if (list(changes) == ["cpl_rotation"] and changes["cpl_rotation"] is None and line in existing
            and not _has_offset(existing[line].get("cpl_rotation"))):
        raise ValueError(f"{line} has no CPL rotation offset to clear")
    before = {k: existing.get(line, {}).get(k) for k in changes}
    if new and line not in existing and "refs" not in changes and re.fullmatch(r"[A-Za-z]+\d+", line):
        changes = {**changes, "refs": [line]}
        before = {**before, "refs": None}
    # The quantity is the number of refs; "qty": 6 with one ref would order one. Add free refs of the same prefix, for a
    # new line and for an existing one (R1 qty 2 -> R1, R2). A quantity that cannot be applied is an error, never dropped.
    want = changes.get("qty")
    if isinstance(want, str) and want.strip().isdigit():
        want = int(want)
    if "qty" in changes:
        if isinstance(want, bool) or not isinstance(want, int) or want < 1:
            raise ValueError(f"qty must be a whole number of parts, 1 or more, not {want!r}")
        refs = changes.get("refs") if isinstance(changes.get("refs"), list) and changes.get("refs") else list(existing.get(line, {}).get("refs") or [])
        if want < len(refs):
            raise ValueError(f"qty {want} is fewer than the {len(refs)} refs of {line} ({', '.join(map(str, refs))}): "
                             "remove the refs you do not want (changes.remove) instead")
        if want > len(refs):
            m = re.fullmatch(r"([A-Za-z]+)\d+", str(refs[0])) if refs else None
            if not m:
                raise ValueError(f"qty {want} for {line}: it has no designator to number the extra parts from; send changes.refs with all {want}")
            taken = {r for l in existing.values() for r in (l.get("refs") or [])}
            taken |= {r for q in proposals(project) if q.get("kind") == "bom" and q.get("status") == "pending"
                      for r in ((q.get("changes") or {}).get("refs") or [])}
            for sh in sheet_ids(project):         # a ref drawn on a sheet but not in the BOM yet is not free either
                taken |= {pt.get("ref") for pt in load_sheet(project, sh).get("parts", [])}
            taken |= set(refs) | set(reserved)
            refs, n = list(refs), 1
            while len(refs) < want:
                if f"{m.group(1)}{n}" not in taken:
                    refs.append(f"{m.group(1)}{n}")
                n += 1
            changes = {**changes, "refs": refs}
            before = {**before, "refs": existing.get(line, {}).get("refs") if line in existing else None}
        if line in existing:
            changes = {k: v for k, v in changes.items() if k != "qty"}      # not a stored field: the refs are the quantity
    if line not in existing or {"role", "refs", "qty"} & set(changes):
        # W7: a role or reason that implies N parts with a card that carries another number is refused here, not warned and approved later
        eff_role = changes["role"] if "role" in changes else existing.get(line, {}).get("role")
        eff_refs = changes["refs"] if isinstance(changes.get("refs"), list) and "refs" in changes else existing.get(line, {}).get("refs") or []
        if not (eff_refs == [] and line not in existing):
            rows = {k: (o.get("role"), o.get("refs")) for k, o in existing.items() if k != line}       # one row per line: the BOM, then what waits, then this turn
            for q in proposals(project):
                if (q.get("kind") or "bom") == "bom" and q.get("status") == "pending" and q.get("line") not in (None, line) and not delete_spec(q):
                    ch = q.get("changes") or {}
                    old = rows.get(q["line"], (None, None))
                    rows[q["line"]] = (ch.get("role", old[0]), ch.get("refs", old[1]))
            for r in batch_rows or []:
                if r.get("key") != line:
                    rows.setdefault(r["key"], (r.get("role"), r.get("refs")))
            count_note = role_refs.count_warning(line, eff_role, reason, eff_refs, list(rows.values()))      # R3 round 2: a warning on the card, never a refusal
            if not count_note:                  # E-#S2: the card's own words state a count (pair, x2, one per pin of 2) that the quantity does not match
                count_note = qty_text.warning(eff_role, " ".join(str(x) for x in (reason, changes.get("note") or existing.get(line, {}).get("note")) if x), eff_refs)
    if line in existing and all(_cards_equal(existing[line].get(k), v) for k, v in changes.items()):
        # W8: a card that would change nothing (every field already holds that value, or the only field was a quantity the line already has) is no card
        shown = ", ".join(f"{k} = {_fmt_field(v)}" for k, v in (asked_changes or changes).items()) or "no field"
        for p in older:             # B10: the newer card says "as it is": the older card it replaces must not stay pending
            append(project, "proposals.jsonl", {"id": p["id"], "ts": now_ms(), "status": "rejected", "by": "superseded"})
        raise ValueError(f"No change: line {line} already has {shown}; no card was created"
                         + (" (the earlier waiting card for this line was replaced and withdrawn)" if older else ""))
    for q in proposals(project):          # W8: the same card already waiting is not a second card (approving both would say "changed" twice)
        if (q.get("kind") or "bom") == "bom" and q.get("status") == "pending" and q.get("line") == line and not delete_spec(q):
            qc = q.get("changes") or {}
            if set(qc) == set(changes) and all(_cards_equal(qc[k], changes[k]) for k in changes) and (q.get("library") or None) == (library or None):
                raise ValueError(f"No new card: the same change to line {line} is already waiting for approval ({q['id']})")
    needs = _plan_ref_moves(project, line, changes, existing)
    pid = _new_proposal_id(project)
    for p in older:
        append(project, "proposals.jsonl", {"id": p["id"], "ts": now_ms(), "status": "rejected", "by": "superseded", "replaced_by": pid})
    rec = {"id": pid, "ts": now_ms(), "kind": "bom", "line": line, "new": bool(new and line not in existing),
           "changes": changes, "before": before, "reason": reason, "sources": list(sources),
           "library": library or None, "session": session, "status": "pending"}
    if "role" in changes and line in existing:
        rec["line_refs"] = list(existing[line].get("refs") or [])        # classify_proposal: is the line a capacitor, whatever its key is
    if needs:
        rec["needs"] = needs
    if older:           # what the replaced cards set, so the agent (and the student) can ask for it again
        rec["replaced"] = [{"id": p["id"], "set": p.get("changes") or {}} for p in older]
    if lock_note:
        rec["lock_note"] = lock_note
    if locals().get("count_note"):
        rec["count_warning"] = count_note
    if line in existing and {"lcsc", "package", "mpn", "footprint_lock"} & set(changes):
        try:                               # C13: a swap says whether the library build is known to make the replacement (cheap, offline); the student sees it on the card
            import partlib
            after = {**existing[line], **{k: v for k, v in changes.items() if k in ("lcsc", "package", "mpn")}}
            if "lcsc" in changes or ("mpn" in changes and changes["mpn"] != existing[line].get("mpn")):
                after.pop("code", None)         # the old part's codes are not the replacement's: only the card's own lcsc counts
                if "lcsc" not in changes:
                    after["lcsc"] = ""
            ok, why = partlib.build_known(project, after)
            rec["build_known"] = bool(ok)
            rec["build_note"] = why[0].upper() + why[1:]
        except Exception:      # noqa: BLE001 - no verdict is better than a wrong one
            pass
    try:                                   # R3 / W13: the datasheet-mandated checks (crystal gm_crit, regulator Tj) ride on the card; they inform, never refuse
        import part_checks
        pc = part_checks.check_card(project, line, changes, reason)
        if pc["flags"] or pc["not_determined"] or pc["checked"]:
            rec["checks"] = pc
    except Exception:
        pass
    cleared = offset_dropped(existing.get(line, {}), changes)
    if cleared is not None:
        rec["clears_offset"] = cleared          # the card says the approval clears it
    return append(project, "proposals.jsonl", rec)


# ---- deleting a BOM line (or some refs of it). Always a proposal ("critical": the student's click in every mode), so it
# shows in the history and Undo puts the line back as it was (the whole line is kept in bom-log.jsonl `before`).

def _split_refs(refs):
    if refs is None or refs is True:
        return None
    if isinstance(refs, str):
        refs = re.split(r"[\s,;]+", refs)
    if not isinstance(refs, (list, tuple)):
        raise ValueError("refs must be a list of designators")
    out = []
    for r in refs:
        r = str(r).strip()
        if r and r not in out:
            out.append(r)
    return out or None


def _line_snapshot(line):
    return {k: v for k, v in line.items() if k != "key"}


def delete_spec(prop):
    """None when `prop` deletes nothing; else the refs it takes off its line, or None inside ("whole", None) for the whole line.
    A BOM proposal with changes.deleted / changes.remove, or a proposal whose kind starts with "delete" on a BOM line."""
    kind = prop.get("kind") or "bom"
    ch = prop.get("changes") or {}
    if kind == "bom" and (ch.get("deleted") or ch.get("remove")):
        refs = None if ch.get("deleted") else _split_refs(ch.get("remove"))
    elif kind.startswith("delete") and prop.get("line"):
        refs = _split_refs(ch.get("remove") or ch.get("refs"))
    else:
        return None
    return ("refs", refs) if refs else ("whole", None)


def propose_bom_delete(project, line, refs=None, reason="", sources=(), session=None, origin="agent"):
    """A proposal to delete BOM line `line`, or only `refs` of it (all of its refs is the whole line). It changes nothing until
    approved. KeyError for an unknown line, ValueError for a ref the line does not hold."""
    cur = next((l for l in bom_lines(project) if l["key"] == line), None)
    if cur is None:
        raise KeyError(f"no BOM line {line!r}")
    refs = _split_refs(refs)
    have = list(cur.get("refs") or [])
    if refs:
        missing = [r for r in refs if r not in have]
        if missing:
            raise ValueError(f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} not on line {line} "
                             f"(its refs: {', '.join(have) or 'none'})")
        if set(refs) == set(have):
            refs = None
    changes = {"remove": [r for r in have if r in refs]} if refs else {"deleted": True}
    rec = {"id": _new_proposal_id(project), "ts": now_ms(), "kind": "bom", "line": line, "new": False,
           "changes": changes, "before": _line_snapshot(cur), "reason": reason, "sources": list(sources or ()),
           "library": None, "session": session, "status": "pending", "origin": origin}
    return append(project, "proposals.jsonl", rec)


def delete_bom_line(project, line, refs=None):
    """The student's Delete: applied at once (by=student), recorded as a proposal so the history lists it and Undo restores it.
    Returns the proposal (its id is what /api/undo takes)."""
    rec = propose_bom_delete(project, line, refs, reason="deleted by the student", origin="student")
    return decide(project, rec["id"], "approved", by="student")


def _apply_bom_delete(project, prop, spec, by):
    """Approve a delete proposal: one bom-log.jsonl entry that holds the line as it was. Refused (ValueError) when the line or
    the refs are gone already, so nothing half-applies."""
    line = prop["line"]
    cur = next((l for l in bom_lines(project) if l["key"] == line), None)
    if cur is None:
        raise ValueError(f"line {line} is no longer in the BOM")
    have = list(cur.get("refs") or [])
    refs = spec[1]
    keep = have
    if refs:
        missing = [r for r in refs if r not in have]
        if missing:
            raise ValueError(f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} no longer on line {line}")
        keep = [r for r in have if r not in refs]
    who = "student" if by == "student" and prop.get("origin") == "student" else "agent-approved"
    append(project, "proposals.jsonl", {"id": prop["id"], "ts": now_ms(), "status": "approved", "by": by})
    entry = {"ts": now_ms(), "by": who, "line": line, "reason": prop.get("reason"), "sources": prop.get("sources"),
             "proposal": prop["id"]}
    if refs and keep:
        append(project, "bom-log.jsonl", {**entry, "changes": {"refs": keep}, "before": {"refs": have}, "deleted": refs})
        return
    append(project, "bom-log.jsonl", {**entry, "removed": True, "changes": {}, "before": _line_snapshot(cur), "deleted": have})
    for p in proposals(project):        # a change still waiting for the deleted line has nothing left to change
        if p.get("status") == "pending" and p.get("line") == line and (p.get("kind") or "bom") == "bom" and not p.get("new"):
            append(project, "proposals.jsonl", {"id": p["id"], "ts": now_ms(), "status": "rejected", "by": "superseded"})


def _undo_bom_delete(project, entry):
    line, refs = entry["line"], entry.get("deleted") or []
    lines = bom_lines(project)
    cur = next((l for l in lines if l["key"] == line), None)
    taken = {r: l["key"] for l in lines if l["key"] != line for r in (l.get("refs") or [])}
    clash = [f"{r} (line {taken[r]})" for r in refs if r in taken]
    if clash:
        raise UndoRefused(f"{', '.join(clash)} {'is' if len(clash) == 1 else 'are'} in the BOM again; "
                          "delete or change that first, then undo")
    if entry.get("removed"):
        if cur is not None:
            raise UndoRefused(f"a line {line} is in the BOM again; delete it first, then undo")
        changes = dict(entry.get("before") or {})
    else:
        if cur is None:
            raise UndoRefused(f"line {line} no longer exists")
        if list(cur.get("refs") or []) != list((entry.get("changes") or {}).get("refs") or []):
            raise UndoRefused(f"the refs of {line} were changed after this; undo that later change first")
        changes = {"refs": (entry.get("before") or {}).get("refs") or []}
    append(project, "bom-log.jsonl", {"ts": now_ms(), "by": "undo", "line": line, "undoes": entry.get("proposal"),
                                      "changes": changes, "before": entry.get("changes"), "reason": "undo of " + str(entry.get("proposal"))})


def validate_diagram(data):
    """Validate diagram object containing shapes, connectors, and frames.
    Rejects unknown types, caps counts and lengths, ensures numbers are finite."""
    if not isinstance(data, dict):
        raise ValueError("diagram must be an object")

    shapes = data.get("shapes", [])
    connectors = data.get("connectors", [])
    frames = data.get("frames", [])

    if not isinstance(shapes, list) or not isinstance(connectors, list) or not isinstance(frames, list):
        raise ValueError("shapes, connectors, and frames must be arrays")

    if len(shapes) > 500:
        raise ValueError("too many shapes (max 500)")
    if len(connectors) > 500:
        raise ValueError("too many connectors (max 500)")
    if len(frames) > 100:
        raise ValueError("too many frames (max 100)")

    valid_shapes = []
    for s in shapes:
        if not isinstance(s, dict):
            raise ValueError("shape must be an object")
        sid = s.get("id")
        if not sid or not isinstance(sid, str) or not ID_RE.match(sid):
            raise ValueError(f"invalid shape id: {sid!r}")
        stype = s.get("type", "block")
        if stype not in VALID_SHAPE_TYPES:
            raise ValueError(f"unknown shape type: {stype!r}")

        for num_field in ("x", "y", "w", "h"):
            val = s.get(num_field)
            if not isinstance(val, (int, float)) or not math.isfinite(val):
                raise ValueError(f"shape {sid} field {num_field} must be finite number")
        w, h = float(s["w"]), float(s["h"])
        if w < 0 or h < 0 or w > 20000 or h > 20000:
            raise ValueError(f"shape {sid} dimensions out of range")

        text = s.get("text", "")
        if not isinstance(text, str) or len(text) > 2000:
            raise ValueError(f"shape {sid} text must be string <= 2000 chars")

        # a whole diagram from the agent names the domain only: the block takes that domain's colours,
        # as add_shape gives them (blocks went white after an Approve)
        dom_colors = DOMAIN_COLORS.get(_domain(s.get("domain")), {"fill": "#ffffff", "stroke": "#1e293b"})
        fill = s.get("fill", dom_colors["fill"])
        stroke = s.get("stroke", dom_colors["stroke"])
        if not isinstance(fill, str) or not COLOR_RE.match(fill):
            raise ValueError(f"shape {sid} invalid fill")
        if not isinstance(stroke, str) or not COLOR_RE.match(stroke):
            raise ValueError(f"shape {sid} invalid stroke")

        stroke_style = s.get("strokeStyle", "solid")
        if stroke_style not in VALID_STROKE_STYLES:
            raise ValueError(f"shape {sid} invalid strokeStyle: {stroke_style}")

        stroke_width = s.get("strokeWidth", 2)
        if not isinstance(stroke_width, (int, float)) or not math.isfinite(stroke_width) or stroke_width < 0 or stroke_width > 50:
            raise ValueError(f"shape {sid} invalid strokeWidth")

        font_size = s.get("fontSize", "M")
        if isinstance(font_size, (int, float)):
            if not math.isfinite(font_size) or font_size < 4 or font_size > 120:
                raise ValueError(f"shape {sid} invalid fontSize")
        elif font_size not in VALID_FONT_SIZES:
            raise ValueError(f"shape {sid} invalid fontSize: {font_size}")

        bold = bool(s.get("bold", False))
        align = s.get("align", "center")
        if align not in VALID_ALIGN:
            raise ValueError(f"shape {sid} invalid align: {align}")

        z = s.get("z", 1)
        if not isinstance(z, (int, float)) or not math.isfinite(z):
            raise ValueError(f"shape {sid} field z must be finite number")

        locked = bool(s.get("locked", False))

        clean_s = {
            "id": sid,
            "type": stype,
            "x": float(s["x"]),
            "y": float(s["y"]),
            "w": float(s["w"]),
            "h": float(s["h"]),
            "text": text,
            "fill": fill,
            "stroke": stroke,
            "strokeStyle": stroke_style,
            "strokeWidth": float(stroke_width),
            "fontSize": font_size,
            "bold": bold,
            "align": align,
            "z": float(z),
            "locked": locked,
        }
        if "domain" in s:
            clean_s["domain"] = _domain(s["domain"])
        if "role" in s and isinstance(s["role"], str) and len(s["role"]) <= 200:
            clean_s["role"] = s["role"]
        valid_shapes.append(clean_s)

    shape_ids = {s["id"] for s in valid_shapes}
    valid_connectors = []
    for c in connectors:
        if not isinstance(c, dict):
            raise ValueError("connector must be an object")
        cid = c.get("id")
        if not cid or not isinstance(cid, str) or not ID_RE.match(cid):
            raise ValueError(f"invalid connector id: {cid!r}")

        def validate_endpoint(ep, name):
            # a bare shape id is the same shorthand add_connector accepts (the agent writes it in full diagrams too)
            if isinstance(ep, str) and ep in shape_ids:
                ep = {"shape": ep, "side": "right" if name == "from" else "left"}
            if not isinstance(ep, dict):
                raise ValueError(f"connector {cid} {name} must be object")
            if "shape" in ep:
                if not isinstance(ep["shape"], str) or not ID_RE.match(ep["shape"]):
                    raise ValueError(f"connector {cid} {name} shape invalid")
                if "point" in ep:
                    point = ep["point"]
                    if not isinstance(point, str) or point not in VALID_ENDPOINT_POINTS:
                        raise ValueError(f"connector {cid} {name} invalid point: {point!r}")
                    # new-style attached end: the shape must exist (legacy side-style ends stay lenient)
                    if ep["shape"] not in shape_ids:
                        raise ValueError(f"connector {cid} {name} references unknown shape: {ep['shape']!r}")
                    return {"shape": ep["shape"], "point": point}
                side = ep.get("side", "right")
                if side not in VALID_ENDPOINT_SIDES:
                    raise ValueError(f"connector {cid} {name} invalid side: {side}")
                return {"shape": ep["shape"], "side": side}
            elif "x" in ep and "y" in ep:
                x, y = ep["x"], ep["y"]
                if not isinstance(x, (int, float)) or not math.isfinite(x) or not isinstance(y, (int, float)) or not math.isfinite(y):
                    raise ValueError(f"connector {cid} {name} coordinates must be finite")
                return {"x": float(x), "y": float(y)}
            else:
                raise ValueError(f"connector {cid} {name} must have shape or x,y")

        ep_from = validate_endpoint(c.get("from"), "from")
        ep_to = validate_endpoint(c.get("to"), "to")

        label = c.get("label", "")
        if not isinstance(label, str) or len(label) > 500:
            raise ValueError(f"connector {cid} label must be string <= 500 chars")

        stroke = c.get("stroke", "#64748b")
        if not isinstance(stroke, str) or not COLOR_RE.match(stroke):
            raise ValueError(f"connector {cid} invalid stroke")

        style = c.get("style", "solid")
        if style not in VALID_STROKE_STYLES:
            raise ValueError(f"connector {cid} invalid style: {style}")

        arrows = c.get("arrows", "end")
        if arrows not in VALID_CONNECT_ARROWS:
            raise ValueError(f"connector {cid} invalid arrows: {arrows}")

        route = c.get("route", "elbow")
        if route not in VALID_CONNECT_ROUTES:
            raise ValueError(f"connector {cid} invalid route: {route}")

        valid_connectors.append({
            "id": cid,
            "from": ep_from,
            "to": ep_to,
            "label": label,
            "stroke": stroke,
            "style": style,
            "arrows": arrows,
            "route": route,
        })

    valid_frames = []
    for f in frames:
        if not isinstance(f, dict):
            raise ValueError("frame must be an object")
        fid = f.get("id")
        if not fid or not isinstance(fid, str) or not ID_RE.match(fid):
            raise ValueError(f"invalid frame id: {fid!r}")

        for num_field in ("x", "y", "w", "h"):
            val = f.get(num_field)
            if not isinstance(val, (int, float)) or not math.isfinite(val):
                raise ValueError(f"frame {fid} field {num_field} must be finite number")
        w, h = float(f["w"]), float(f["h"])
        if w < 0 or h < 0 or w > 20000 or h > 20000:
            raise ValueError(f"frame {fid} dimensions out of range")

        title = f.get("title", "")
        if not isinstance(title, str) or len(title) > 500:
            raise ValueError(f"frame {fid} title must be string <= 500 chars")

        stroke = f.get("stroke", "#94a3b8")
        if not isinstance(stroke, str) or not COLOR_RE.match(stroke):
            raise ValueError(f"frame {fid} invalid stroke")

        valid_frames.append({
            "id": fid,
            "x": float(f["x"]),
            "y": float(f["y"]),
            "w": float(f["w"]),
            "h": float(f["h"]),
            "title": title,
            "stroke": stroke,
        })

    return {
        "shapes": valid_shapes,
        "connectors": valid_connectors,
        "frames": valid_frames,
    }


def migrate_idea_diagram(idea):
    """Ensure idea has diagram with shapes, connectors, frames.
    Migrate old blocks/links if diagram is missing or empty."""
    diagram = idea.get("diagram")
    if not isinstance(diagram, dict):
        diagram = {}
    shapes = list(diagram.get("shapes") or [])
    connectors = list(diagram.get("connectors") or [])
    frames = list(diagram.get("frames") or [])

    blocks = idea.get("blocks") or []
    links = idea.get("links") or []

    id_map = {}

    # If diagram has no shapes but idea has blocks, migrate blocks and links
    if not shapes and blocks:
        for idx, b in enumerate(blocks):
            raw_bid = str(b.get("id") or "")
            if raw_bid and ID_RE.match(raw_bid):
                bid = raw_bid
            else:
                bid = f"block_{idx}"
            if raw_bid:
                id_map[raw_bid] = bid

            x = b.get("x")
            y = b.get("y")
            if x is None or y is None or not isinstance(x, (int, float)) or not math.isfinite(x) or not isinstance(y, (int, float)) or not math.isfinite(y):
                x = 100 + (idx % 3) * 220
                y = 80 + (idx // 3) * 140
            w = b.get("w", 160)
            if not isinstance(w, (int, float)) or not math.isfinite(w):
                w = 160
            h = b.get("h", 64)
            if not isinstance(h, (int, float)) or not math.isfinite(h):
                h = 64

            raw_domain = str(b.get("domain") or "").lower()
            domain = raw_domain if raw_domain in VALID_DOMAINS else ""
            dom_colors = DOMAIN_COLORS.get(domain, {"fill": "#f1f5f9", "stroke": "#64748b"})

            label = str(b.get("label") or bid)
            role = str(b.get("role") or "")
            text = f"{label}\n{role}" if role else label

            raw_fill = b.get("fill")
            fill = raw_fill if (isinstance(raw_fill, str) and COLOR_RE.match(raw_fill)) else dom_colors["fill"]

            raw_stroke = b.get("stroke")
            stroke = raw_stroke if (isinstance(raw_stroke, str) and COLOR_RE.match(raw_stroke)) else dom_colors["stroke"]

            shapes.append({
                "id": bid,
                "type": "block",
                "x": float(x),
                "y": float(y),
                "w": float(w),
                "h": float(h),
                "text": text,
                "fill": fill,
                "stroke": stroke,
                "strokeStyle": "solid",
                "strokeWidth": 2.0,
                "fontSize": "M",
                "bold": True,
                "align": "center",
                "z": float(idx + 1),
                "locked": False,
                "domain": domain,
                "role": role,
            })

        for i, raw in enumerate(links):
            if isinstance(raw, (list, tuple)):
                from_id = raw[0] if len(raw) > 0 else ""
                to_id = raw[1] if len(raw) > 1 else ""
                label = raw[2] if len(raw) > 2 else ""
                safety = bool(raw[3]) if len(raw) > 3 else ("safety" in str(label).lower())
            elif isinstance(raw, dict):
                from_id = raw.get("from") or raw.get("a") or ""
                to_id = raw.get("to") or raw.get("b") or ""
                label = raw.get("label") or ""
                safety = bool(raw.get("safety")) or ("safety" in str(label).lower())
            else:
                continue

            from_str = str(from_id)
            to_str = str(to_id)
            safe_from = id_map.get(from_str, from_str)
            if not ID_RE.match(safe_from):
                safe_from = shapes[0]["id"] if shapes else "block_0"
            safe_to = id_map.get(to_str, to_str)
            if not ID_RE.match(safe_to):
                safe_to = shapes[0]["id"] if shapes else "block_0"

            connectors.append({
                "id": f"conn_{i}",
                "from": {"shape": safe_from, "side": "right"},
                "to": {"shape": safe_to, "side": "left"},
                "label": str(label or ("SAFETY" if safety else "")),
                "stroke": "#dc2626" if safety else "#64748b",
                "style": "dashed" if safety else "solid",
                "arrows": "end",
                "route": "elbow",
            })
    else:
        clean_shapes = []
        for idx, s in enumerate(shapes):
            if not isinstance(s, dict):
                continue
            raw_sid = str(s.get("id") or "")
            sid = raw_sid if (raw_sid and ID_RE.match(raw_sid)) else f"shape_{idx}"
            if raw_sid:
                id_map[raw_sid] = sid

            raw_dom = str(s.get("domain") or "").lower() if "domain" in s else ""
            dom = raw_dom if raw_dom in VALID_DOMAINS else ""
            dom_colors = DOMAIN_COLORS.get(dom, {"fill": "#ffffff", "stroke": "#1e293b"})

            raw_fill = s.get("fill")
            fill = raw_fill if (isinstance(raw_fill, str) and COLOR_RE.match(raw_fill)) else dom_colors["fill"]
            raw_stroke = s.get("stroke")
            stroke = raw_stroke if (isinstance(raw_stroke, str) and COLOR_RE.match(raw_stroke)) else dom_colors["stroke"]

            stype = s.get("type", "block")
            if stype not in VALID_SHAPE_TYPES:
                stype = "block"

            x = s.get("x", 0)
            y = s.get("y", 0)
            w = s.get("w", 160)
            h = s.get("h", 68)
            x = float(x) if isinstance(x, (int, float)) and math.isfinite(x) else 0.0
            y = float(y) if isinstance(y, (int, float)) and math.isfinite(y) else 0.0
            w = float(w) if isinstance(w, (int, float)) and math.isfinite(w) and w > 0 else 160.0
            h = float(h) if isinstance(h, (int, float)) and math.isfinite(h) and h > 0 else 68.0

            s_style = s.get("strokeStyle", "solid")
            if s_style not in VALID_STROKE_STYLES:
                s_style = "solid"

            s_width = s.get("strokeWidth", 2)
            if not isinstance(s_width, (int, float)) or not math.isfinite(s_width):
                s_width = 2.0

            font_sz = s.get("fontSize", "M")
            if isinstance(font_sz, (int, float)):
                if not math.isfinite(font_sz) or font_sz < 4 or font_sz > 120:
                    font_sz = "M"
            elif font_sz not in VALID_FONT_SIZES:
                font_sz = "M"

            align = s.get("align", "center")
            if align not in VALID_ALIGN:
                align = "center"

            z = s.get("z", idx + 1)
            z = float(z) if isinstance(z, (int, float)) and math.isfinite(z) else float(idx + 1)

            clean_s = {
                "id": sid,
                "type": stype,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "text": str(s.get("text") or "")[:2000],
                "fill": fill,
                "stroke": stroke,
                "strokeStyle": s_style,
                "strokeWidth": float(s_width),
                "fontSize": font_sz,
                "bold": bool(s.get("bold", False)),
                "align": align,
                "z": z,
                "locked": bool(s.get("locked", False)),
            }
            if dom:
                clean_s["domain"] = dom
            if "role" in s and isinstance(s["role"], str):
                clean_s["role"] = s["role"][:200]
            clean_shapes.append(clean_s)
        shapes = clean_shapes

        clean_conns = []
        for idx, c in enumerate(connectors):
            if not isinstance(c, dict):
                continue
            raw_cid = str(c.get("id") or "")
            cid = raw_cid if (raw_cid and ID_RE.match(raw_cid)) else f"conn_{idx}"

            raw_stroke = c.get("stroke")
            stroke = raw_stroke if (isinstance(raw_stroke, str) and COLOR_RE.match(raw_stroke)) else "#64748b"
            style = c.get("style", "solid")
            if style not in VALID_STROKE_STYLES:
                style = "solid"
            arrows = c.get("arrows", "end")
            if arrows not in VALID_CONNECT_ARROWS:
                arrows = "end"
            route = c.get("route", "elbow")
            if route not in VALID_CONNECT_ROUTES:
                route = "elbow"

            def sanitize_ep(ep, name):
                if not isinstance(ep, dict):
                    return {"x": 0.0, "y": 0.0}
                if "shape" in ep:
                    raw_sh = str(ep["shape"])
                    safe_sh = id_map.get(raw_sh, raw_sh)
                    if not ID_RE.match(safe_sh):
                        safe_sh = shapes[0]["id"] if shapes else "shape_0"
                    if ep.get("point") in VALID_ENDPOINT_POINTS:
                        return {"shape": safe_sh, "point": ep["point"]}
                    side = ep.get("side", "right")
                    if side not in VALID_ENDPOINT_SIDES:
                        side = "right"
                    return {"shape": safe_sh, "side": side}
                elif "x" in ep and "y" in ep:
                    x, y = ep["x"], ep["y"]
                    x = float(x) if isinstance(x, (int, float)) and math.isfinite(x) else 0.0
                    y = float(y) if isinstance(y, (int, float)) and math.isfinite(y) else 0.0
                    return {"x": x, "y": y}
                return {"x": 0.0, "y": 0.0}

            clean_conns.append({
                "id": cid,
                "from": sanitize_ep(c.get("from"), "from"),
                "to": sanitize_ep(c.get("to"), "to"),
                "label": str(c.get("label") or "")[:500],
                "stroke": stroke,
                "style": style,
                "arrows": arrows,
                "route": route,
            })
        connectors = clean_conns

        clean_frames = []
        for idx, f in enumerate(frames):
            if not isinstance(f, dict):
                continue
            raw_fid = str(f.get("id") or "")
            fid = raw_fid if (raw_fid and ID_RE.match(raw_fid)) else f"frame_{idx}"
            raw_stroke = f.get("stroke")
            stroke = raw_stroke if (isinstance(raw_stroke, str) and COLOR_RE.match(raw_stroke)) else "#94a3b8"
            x = f.get("x", 0)
            y = f.get("y", 0)
            w = f.get("w", 320)
            h = f.get("h", 200)
            x = float(x) if isinstance(x, (int, float)) and math.isfinite(x) else 0.0
            y = float(y) if isinstance(y, (int, float)) and math.isfinite(y) else 0.0
            w = float(w) if isinstance(w, (int, float)) and math.isfinite(w) and w > 0 else 320.0
            h = float(h) if isinstance(h, (int, float)) and math.isfinite(h) and h > 0 else 200.0
            clean_frames.append({
                "id": fid,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "title": str(f.get("title") or "")[:500],
                "stroke": stroke,
            })
        frames = clean_frames

    diagram = validate_diagram({
        "shapes": shapes,
        "connectors": connectors,
        "frames": frames,
    })
    idea["diagram"] = diagram

    # Keep backward compatibility: sync blocks & links from shapes & connectors
    if shapes and not idea.get("blocks"):
        idea["blocks"] = [
            {
                "id": s["id"],
                "label": s.get("text", "").split("\n")[0] or s["id"],
                "role": s.get("role", "") or (s.get("text", "").split("\n", 1)[1] if "\n" in s.get("text", "") else ""),
                "domain": s.get("domain", ""),
                "x": s.get("x", 0),
                "y": s.get("y", 0),
            }
            for s in shapes if s.get("type") in ("block", "rectangle")
        ]
    return idea


def propose_idea_diagram(project, changes, reason="", sources=(), session=None):
    """Record a proposal to update the idea block diagram."""
    pid = _new_proposal_id(project)
    existing = load_idea_working(project)
    before = {
        "blocks": existing.get("blocks", []),
        "links": existing.get("links", []),
        "diagram": existing.get("diagram", {"shapes": [], "connectors": [], "frames": []}),
    }
    rec = {"id": pid, "ts": now_ms(), "kind": "idea_diagram", "line": "diagram",
           "changes": changes, "before": before, "reason": reason, "sources": list(sources),
           "session": session, "status": "pending"}
    return append(project, "proposals.jsonl", rec)


# ---- per-net current: the one source of truth for the width the router gives a net (scripts/altium/netcurrent.py)

def net_currents(project):
    """{net: amps} as approved: the last entry of net-currents.jsonl per net; an entry with no current clears the net."""
    out = {}
    for e in read_jsonl(pdir(project) / "net-currents.jsonl"):
        net = e.get("net")
        if not net:
            continue
        if e.get("current_a") is None:
            out.pop(net, None)
        else:
            out[net] = e["current_a"]
    return out


def propose_net_current(project, net, current_a, reason="", sources=(), session=None):
    """Record a proposal to set (or, with current_a None, clear) the current a net carries. It sizes the tracks of the net, so it is a
    design change: it waits for the student like any change to what is built (classify_proposal: important)."""
    net = str(net or "").strip()
    if not net:
        raise ValueError("a net name is needed")
    if current_a is not None:
        if isinstance(current_a, bool):
            raise ValueError("current_a must be a number of amps, not true / false")
        try:
            current_a = float(current_a)
        except (TypeError, ValueError):
            raise ValueError("current_a must be a number of amps") from None
        if not math.isfinite(current_a) or current_a <= 0:
            raise ValueError("current_a must be a positive number of amps (or empty to clear it)")
    pid = _new_proposal_id(project)
    rec = {"id": pid, "ts": now_ms(), "kind": "net_current", "line": net, "changes": {"current_a": current_a},
           "before": {"current_a": net_currents(project).get(net)}, "reason": reason, "sources": list(sources),
           "session": session, "status": "pending"}
    return append(project, "proposals.jsonl", rec)


def set_net_current(project, net, current_a, by="student", reason="set by the student"):
    """The student's own edit: applied at once (by=student), still recorded as a proposal so it shows in the history and can be undone."""
    rec = propose_net_current(project, net, current_a, reason=reason)
    decide(project, rec["id"], "approved", by=by)
    return rec


def _lock_keeps_library(project, line, lock):
    import partlib_order
    return partlib_order.swap_keeps_library(project, line, lock)


_DECIDE_LOCKS, _DECIDE_LOCKS_GUARD = {}, threading.Lock()


def _part_changed(project, before_line, changes):
    """R3 / W4: a part's MPN changed: the agreed items that rested on the old part and whose cite does not mention the new one become "unverified"
    (idea_cites.part_changed). A failure here never undoes the BOM change."""
    try:
        old, new = (before_line or {}).get("mpn"), (changes or {}).get("mpn")
        if old and new and old != new:
            import idea_cites
            idea_cites.part_changed(project, old, new, (before_line or {}).get("refs") or (), (before_line or {}).get("role") or (changes or {}).get("role") or "",
                                   (before_line or {}).get("key") or "")
    except Exception as exc:
        print(f"idea cites after a part change: {exc}", file=sys.stderr)


def _idea_reconcile(project):
    """C65 / C66: the swap flags follow the BOM (undo, delete, swap back). A failure here never undoes the BOM change."""
    try:
        import idea_cites
        idea_cites.reconcile(project)
    except Exception as exc:
        print(f"idea cites after a BOM change: {exc}", file=sys.stderr)


def decide(project, pid, decision, by="student"):
    """Approve or reject. Approving appends to bom-log.jsonl (and library-log.jsonl) - that is
    the only way an agent-proposed change reaches the BOM. `by` is "student" for a click and
    "auto" when the autonomy setting let a routine change through (the logs are otherwise identical).
    One decision at a time per project (two clicks or a batch plus a click must not both see "pending").
    The same decision again changes nothing and returns the proposal marked "already"; the opposite one fails."""
    with _DECIDE_LOCKS_GUARD:
        lock = _DECIDE_LOCKS.setdefault(project, threading.RLock())
    with lock:
        out = _decide(project, pid, decision, by)
        if decision == "approved" and not out.get("already"):
            _idea_reconcile(project)
        return out


def _decide(project, pid, decision, by, grouped=False):
    if decision not in ("approved", "rejected"):
        raise ValueError("decision must be approved or rejected")
    prop = next((p for p in proposals(project) if p["id"] == pid), None)
    if not prop:
        raise KeyError(f"no such proposal: {pid}")
    if prop["status"] == decision:
        return {**prop, "already": True}
    if prop["status"] != "pending":
        raise ValueError(f"proposal already {prop['status']}")

    group = [] if grouped else _linked_cards(project, prop) if (prop.get("kind") or "bom") == "bom" else []
    if group:           # B11: the cards of one move (a designator off one line, on another) are decided together, whichever one was clicked
        cards = [prop, *group]
        if decision == "rejected":
            for q in cards:
                _decide(project, q["id"], decision, by, grouped=True)
            return prop
        cards.sort(key=lambda c: (bool(c.get("needs")), c["ts"]))        # the cards that take designators off a line first
        gone = {(r, q["line"]) for q in cards for r in _removal_refs(project, q)}
        for q in cards:
            bad = [(r, k) for r, k in _duplicate_refs(project, q["line"], (q.get("changes") or {}).get("refs") or []) if (r, k) not in gone]
            if bad:         # nothing is written unless every card of the move can be applied
                raise ValueError("Refused: " + ", ".join(f"{r} is already on line {k}" for r, k in bad) + f" (the card is for line {q['line']}); "
                                 "a designator is on one line only. Move it off the other line first")
        for q in cards:
            _decide(project, q["id"], decision, by, grouped=True)
        for q in cards:
            append(project, "proposals.jsonl", {"id": q["id"], "ts": now_ms(), "together": [c["id"] for c in cards]})
        return prop
    if decision == "approved":
        if prop.get("kind") == "idea_diagram":
            idea = load_idea_working(project)
            changes = prop.get("changes") or {}
            if "diagram" in changes:
                if not isinstance(changes["diagram"], dict):
                    raise ValueError("diagram must be an object")
                idea["diagram"] = validate_diagram(changes["diagram"])
            for k in ("shapes", "connectors", "frames"):
                if k in changes:
                    if not isinstance(changes[k], list):
                        raise ValueError(f"{k} must be an array")
                    idea.setdefault("diagram", {})[k] = changes[k]
            for k in ("blocks", "links"):
                if k in changes:
                    idea[k] = changes[k]
            if ("blocks" in changes or "links" in changes) and ("diagram" not in changes and "shapes" not in changes):
                migrate_idea_diagram(idea)
            if "diagram" in idea:
                idea["diagram"] = validate_diagram(idea["diagram"])

            save_idea_draft(project, idea)
            append(project, "proposals.jsonl", {"id": pid, "ts": now_ms(), "status": decision, "by": by,
                                                "after_hash": _idea_hash(load_idea_working(project))})
        elif prop.get("kind") == "net_current":
            append(project, "proposals.jsonl", {"id": pid, "ts": now_ms(), "status": decision, "by": by})
            append(project, "net-currents.jsonl", {"ts": now_ms(), "by": by, "net": prop["line"],
                                                   "current_a": (prop.get("changes") or {}).get("current_a"),
                                                   "before": net_currents(project).get(prop["line"]), "proposal": pid})   # the value at approval time
        elif delete_spec(prop) is not None:
            _apply_bom_delete(project, prop, delete_spec(prop), by)
        else:
            new_refs = (prop.get("changes") or {}).get("refs")
            dup = _duplicate_refs(project, prop["line"], new_refs) if new_refs else []
            if dup:        # W10: refused before anything is written, both line keys named
                raise ValueError("Refused: " + ", ".join(f"{r} is already on line {k}" for r, k in dup) +
                                 f" (the card is for line {prop['line']}); a designator is on one line only. Move it off the other line first")
            append(project, "proposals.jsonl", {"id": pid, "ts": now_ms(), "status": decision, "by": by})
            changes, note, fresh = dict(prop["changes"]), "", False
            if changes.get("footprint_lock"):       # proven again now: the library may have changed since the proposal
                try:
                    changes, note = _vet_lock(project, prop["line"], changes, True)
                    fresh = bool(changes.get("footprint_lock")) and _lock_keeps_library(project, prop["line"], changes["footprint_lock"])
                except Exception as exc:            # the proof failing is no proof: a design change
                    changes, note = {k: v for k, v in changes.items() if k != "footprint_lock"}, f"no footprint lock: {exc}"
            changes = _drop_stale_lcsc(project, prop["line"], changes)
            before = prop.get("before")
            cur = next((l for l in bom_lines(project) if l["key"] == prop["line"]), {})
            changes, rebind_lib = _rebind_datasheet(project, cur, changes)
            if "datasheet" in changes and "datasheet" not in (before or {}):
                before = {**(before or {}), "datasheet": cur.get("datasheet")}
            cleared = offset_dropped(cur, changes)
            if cleared is not None:         # kept in `before` so an undo puts the offset back
                before = {**(before or {}), "cpl_rotation": cleared}
            append(project, "bom-log.jsonl", {
                "ts": now_ms(), "by": "agent-approved", "line": prop["line"],
                "changes": changes,
                "before": before, "reason": prop.get("reason"),
                "sources": prop.get("sources"), "proposal": pid})
            _part_changed(project, cur, changes)
            if fresh:           # an order-only swap: the library and the board stay as they are
                try:
                    import partlib_order
                    partlib_order.stamp_swap(project, prop["line"], changes)
                except Exception as exc:            # the BOM change stands, the library just shows stale
                    note = f"the library was not marked current: {exc}"
            if note:
                print(f"decide {pid}: {note}", file=sys.stderr)
                prop = {**prop, "lock_note": note}
            if prop.get("library"):
                append(project, "library-log.jsonl", {
                    "ts": now_ms(), "by": "agent-approved", "line": prop["line"],
                    "changes": prop["library"], "proposal": pid})
            if rebind_lib:
                add_library(project, prop["line"], rebind_lib, by="agent-approved")
    else:
        append(project, "proposals.jsonl", {"id": pid, "ts": now_ms(), "status": decision, "by": by})
    return prop


# ---------------------------------------------------------------- autonomy
#
# "act, show, allow undo; ask only for what matters". The agent.autonomy setting decides which
# proposals are applied without a click:
#   ask        none (every proposal waits for Approve)
#   important  ROUTINE ones are applied at once; IMPORTANT and CRITICAL wait            (default)
#   auto       ROUTINE and IMPORTANT are applied; only CRITICAL waits
# Levels: routine = BOM edits that only describe a line (note, description, datasheet), diagram, notes ...
#         important = a new BOM line, or a real change to what is built or connected (value, package, MPN/LCSC,
#         manufacturer, refs, quantity, DNP, library), confirming the idea, anything that writes Altium files;
#         critical = ordering/upload to the manufacturer,
#         deleting data. An unknown kind is treated as important.
AUTONOMY_MODES = ("ask", "important", "auto")
DEFAULT_AUTONOMY = "important"


def autonomy():
    mode = workspace.get("agent.autonomy", DEFAULT_AUTONOMY)
    return mode if mode in AUTONOMY_MODES else DEFAULT_AUTONOMY


# BOM fields that only describe a line: a change to one of them alters neither what is built nor how it is
# connected. Every other field a BOM proposal touches (value, package, mpn, lcsc, manufacturer, refs, qty, dnp,
# nobuy, library, footprint_lock, a rating such as voltage or tolerance, anything unknown) is "important".
# "role" is descriptive except on a capacitor (classify_proposal).
BOM_DESCRIPTIVE = ("description", "note", "notes", "datasheet", "role", "sheet",
                   "stock", "unit_price", "library_type", "datasheet_url")
# a card may carry only a field the BOM stores: BOM_FIELDS, BOM_DESCRIPTIVE, the quantity (which the refs hold) and the ratings of a part.
# Anything else ({"count": 51}) is not stored by an approval, so a card for it would claim a change that never happens (W8)
RATING_FIELDS = ("volts", "voltage", "watts", "power", "amps", "current", "tol", "tolerance", "diel", "dielectric")
STORED_FIELDS = tuple(dict.fromkeys(BOM_FIELDS + BOM_DESCRIPTIVE + ("qty",) + RATING_FIELDS))
# compared exactly apart from spaces: "1M" and "1m" are different values, and the stock check keys on the MPN as written
BOM_CASE_SENSITIVE = ("value", "mpn")
# keys of a proposal's `library` that only say where a model came from; symbol, footprint, step (the 3D model),
# verify, accepted, pins_accepted and anything unknown change what is built or how it is trusted: "important"
LIBRARY_DESCRIPTIVE = ("model_source", "issues")


def _same_field(key, new, old):
    """True when a proposed value is the one the line already has (spaces, case and an empty marker do not count)."""
    def norm(v):
        if isinstance(v, (list, tuple, set)):
            return sorted((norm(x) for x in v), key=repr)
        if isinstance(v, bool) or v is None:
            return bool(v)
        s = re.sub(r"\s+", "", str(v))
        if s in ("", "—", "-"):
            return False
        return s if key in BOM_CASE_SENSITIVE else s.casefold()
    return norm(new) == norm(old)


def classify_proposal(prop):
    """'routine' | 'important' | 'critical' for one proposal record. The one place that decides."""
    kind = prop.get("kind") or "bom"
    if kind.startswith("delete") or kind in ("order", "upload", "jlc_upload", "jlc"):
        return "critical"
    if kind == "bom":
        ch, before = prop.get("changes") or {}, prop.get("before") or {}
        if ch.get("deleted") or ch.get("remove") or prop.get("needs"):
            return "critical"             # a card that moves designators off another line carries that line's removal: the student's click
        if prop.get("new"):                  # a new line adds a part to the BOM
            return "important"
        if "cpl_rotation" in ch and not _same_field("cpl_rotation", ch["cpl_rotation"], before.get("cpl_rotation")):
            return "critical"                # changes what the factory places: always the student's click, in every mode
        if "role" in ch and not _same_field("role", ch["role"], before.get("role")):
            refs = [*(prop.get("line_refs") or []), *(ch.get("refs") or []), *(before.get("refs") or [])] or [prop.get("line")]
            kinds = [re.fullmatch(r"([A-Z]{1,3})\d+", str(r or ""), re.I) for r in refs]
            if any(not m or m.group(1).upper() == "C" for m in kinds):
                return "important"           # a cap's role says which pin it serves: the student's click; unknown refs count as a cap
        for key, val in ch.items():          # a real change to anything that is built or connected
            if key not in BOM_DESCRIPTIVE and not _same_field(key, val, before.get(key)):
                return "important"
        if any(k not in LIBRARY_DESCRIPTIVE for k in (prop.get("library") or {})):
            return "important"               # a symbol, footprint or 3D model that is merged into the library
        return "routine"
    if kind in ("idea_diagram", "description", "note", "rules", "rules_extra", "sheet", "diagram"):
        return "routine"
    if kind == "net_current":       # sizes the copper of a net: a design change, never applied unasked in ask / important mode
        return "important"
    return "important"          # idea_confirm, altium*, anything unknown


def may_auto_apply(prop, mode=None):
    mode = mode or autonomy()
    level = classify_proposal(prop)
    if mode == "auto":
        return level != "critical"
    if mode == "important":
        return level == "routine"
    return False


def _idea_hash(idea):
    import hashlib
    blob = json.dumps({k: idea.get(k) for k in ("blocks", "links", "diagram")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- undo
#
# Undo is a compensating entry appended to the logs; nothing is rewritten. It restores the `before`
# the proposal recorded. Simple safe rule: it is refused unless the thing still looks exactly as the
# change left it. If something later touched the same line/diagram/sheet, the message says so and
# the student undoes that later change first (i.e. undo works in reverse order, one step at a time).

class UndoRefused(ValueError):
    pass


def _restore_value(key, v):
    if v is not None:
        return v
    return [] if key == "refs" else False if key in ("dnp", "nobuy") else ""


def superseded_by_delete(project, prop):
    """Ids of the pending proposals for the deleted line that the delete threw out (rejected "superseded" when it was approved): an undo
    puts the line back but not these, so the student is told."""
    if not delete_spec(prop):
        return []
    since = str(prop.get("decided_at") or "")
    return [p["id"] for p in proposals(project)
            if p.get("line") == prop.get("line") and p.get("id") != prop.get("id") and p.get("status") == "rejected"
            and p.get("decided_by") == "superseded" and str(p.get("decided_at") or "") >= since]


def undo_proposal(project, pid, by="student", grouped=False):
    prop = next((p for p in proposals(project) if p["id"] == pid), None)
    if not prop:
        raise KeyError(f"no such proposal: {pid}")
    mates = [] if grouped else [q for q in proposals(project) if q["id"] in (prop.get("together") or []) and q["id"] != pid and q["status"] == "approved"]
    if prop["status"] == "approved" and mates:
        return _undo_move(project, prop, mates, by)
    if prop["status"] == "undone":
        raise UndoRefused("this change is already undone")
    if prop["status"] != "approved":
        raise UndoRefused("only an applied change can be undone")
    if prop.get("kind") == "idea_diagram":
        idea = load_idea_working(project)
        if prop.get("after_hash") and _idea_hash(idea) != prop["after_hash"]:
            raise UndoRefused("the diagram was edited after this change; undo is refused so those edits are not lost")
        before = prop.get("before") or {}
        for k in ("blocks", "links", "diagram"):
            if k in before:
                idea[k] = before[k]
        save_idea_draft(project, idea)
    elif prop.get("kind") == "net_current":
        net = prop["line"]
        log = [e for e in read_jsonl(pdir(project) / "net-currents.jsonl") if e.get("net") == net]
        if not log or log[-1].get("proposal") != pid:       # by the entry, not by the value: the same number may have been set again
            raise UndoRefused(f"the current of {net} was changed after this; undo that later change first")
        append(project, "net-currents.jsonl", {"ts": now_ms(), "by": "undo", "net": net, "current_a": log[-1].get("before"), "undoes": pid})
    else:
        entry = next((e for e in read_jsonl(pdir(project) / "bom-log.jsonl") if e.get("proposal") == pid), None)
        if not entry:
            raise UndoRefused("this change left no BOM entry to undo")
        if "deleted" in entry:
            gone = superseded_by_delete(project, prop)        # read before the undo: what the delete threw out, still not asked again
            _undo_bom_delete(project, entry)
            append(project, "proposals.jsonl", {"id": pid, "ts": now_ms(), "status": "undone", "by": by})
            _idea_reconcile(project)
            return {**prop, "superseded": gone}
        cur = next((l for l in bom_lines(project) if l["key"] == entry["line"]), None)
        if cur is None:
            raise UndoRefused(f"line {entry['line']} no longer exists")
        for k, v in (entry.get("changes") or {}).items():
            if cur.get(k) != v:
                raise UndoRefused(f"{entry['line']} was changed after this ({k} is now {cur.get(k)!r}); "
                                  "undo that later change first")
        if prop.get("new"):
            append(project, "bom-log.jsonl", {"ts": now_ms(), "by": "undo", "line": entry["line"], "removed": True,
                                              "changes": {}, "before": entry.get("changes"), "undoes": pid})
        else:
            before = entry.get("before") or prop.get("before") or {}
            keys = list(entry["changes"]) + (["cpl_rotation"] if "cpl_rotation" in before and "cpl_rotation" not in entry["changes"] else [])
            append(project, "bom-log.jsonl", {
                "ts": now_ms(), "by": "undo", "line": entry["line"], "undoes": pid,
                "changes": {k: _restore_value(k, before.get(k)) for k in keys},
                "before": entry.get("changes"), "reason": "undo of " + pid})
        if prop.get("library"):
            append(project, "library-log.jsonl", {"ts": now_ms(), "by": "undo", "line": entry["line"], "undoes": pid,
                                                  "changes": {k: None for k in prop["library"]}})
    append(project, "proposals.jsonl", {"id": pid, "ts": now_ms(), "status": "undone", "by": by})
    _idea_reconcile(project)
    return prop


def _undo_move(project, prop, mates, by):
    """B11: the cards of a move that was approved together are undone together (the card that put the designators on a line first,
    then the one that took them off another), so no designator is left on no line. Nothing stays written if one cannot be undone."""
    files = [pdir(project) / n for n in ("proposals.jsonl", "bom-log.jsonl", "library-log.jsonl")]
    marks = [f.stat().st_size if f.exists() else 0 for f in files]
    cards = sorted([prop, *mates], key=lambda c: (not c.get("needs"), c["ts"]))
    try:
        for c in cards:
            undo_proposal(project, c["id"], by, grouped=True)
    except UndoRefused as exc:
        for f, n in zip(files, marks):          # the logs only grow: cutting back to the sizes before is a clean rollback
            if f.exists():
                with open(f, "r+b") as fh:
                    fh.truncate(n)
        raise UndoRefused(f"this change moved designators together with {', '.join(c['id'] for c in cards if c['id'] != prop['id'])}, "
                          f"so both are undone together, and that cannot be done: {exc}")
    return {**prop, "undone_together": [c["id"] for c in cards]}


def _sheet_hash(sheet):
    import hashlib
    return hashlib.sha1(json.dumps(sheet, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _core_hash(sheet):
    """_sheet_hash without the derived `pins_source` marks: a pin check that ran after a write is not a later write."""
    parts = [{k: v for k, v in p.items() if k != "pins_source"} for p in (sheet or {}).get("parts", [])]
    return _sheet_hash({**(sheet or {}), "parts": parts})


def write_sheet_logged(project, sheet_id, sheet, by="agent"):
    """write_sheet, plus a sheet-log.jsonl entry holding the sheet as it was, so the write can be undone."""
    sid = workspace.safe_name(sheet_id)
    before = load_sheet(project, sid) or None
    res = write_sheet(project, sheet_id, sheet)
    if res.get("ok"):
        checked = recheck_stale_pins(project)   # a pin check made before these pins were on the sheet says nothing about them
        after = load_sheet(project, res["sheet"])
        _restate_guess(project, res, after)
        if differ := [r for c in checked if c["verify"] == "mismatch" for r in c["refs"]]:
            res["warnings"] = res.get("warnings", []) + [f"pins of {', '.join(differ[:8])} differ from the datasheet: look at them and confirm or fix them"]
        if after != before:
            cid = _log_sheet_change(project, res["sheet"], before, after, by)
            res["change"] = cid
    return res


def _log_sheet_change(project, sheet, before, after, by, **extra):
    taken = {e.get("id") for e in read_jsonl(pdir(project) / "sheet-log.jsonl")}
    base = "s" + dt.datetime.now().strftime("%Y%m%d%H%M%S%f")[:17]
    cid, n = base, 1
    while cid in taken:
        cid, n = f"{base}-{n}", n + 1
    append(project, "sheet-log.jsonl", {"id": cid, "ts": now_ms(), "kind": "sheet", "sheet": sheet, "before": before,
                                        "after_hash": _sheet_hash(after), "after_core": _core_hash(after), "by": by, **extra})
    return cid


def remove_sheet_logged(project, sheet_id, by="agent"):
    """Remove a netlist sheet (netlist/<id>.json), undoable (sheet-log.jsonl). The sheet's recorded SchDoc is dropped from the
    record (the file itself stays in Altium: only the student removes a document there) and the undo puts the record back.
    {"ok": False, "errors": [...]} for a sheet that does not exist."""
    sid = workspace.safe_name(sheet_id)
    before = load_sheet(project, sid)
    path = netlist_dir(project) / f"{sid}.json"
    if not before or not path.exists():
        return {"ok": False, "errors": [f"no sheet {sid} (sheets: {', '.join(sheet_ids(project)) or 'none'})"]}
    doc = sheet_docs(project).get(sid)
    with project_guard.writing(path):
        path.unlink(missing_ok=True)
    _drop_sheet_doc(project, sid)
    cid = _log_sheet_change(project, sid, before, {}, by, **({"doc": doc} if doc else {}))
    return {"ok": True, "sheet": sid, "change": cid, "doc": doc}


def rename_sheet_logged(project, old, new, by="agent"):
    """Rename a netlist sheet: the new id gets the sheet (title and parts as they are) and the SchDoc recorded for the old id, the old
    id is removed, so no duplicate is left. Refuses a missing sheet and a new id that is taken. ONE undoable change (the undo puts the
    old sheet and its SchDoc record back and removes the new id together: never two sheets on one SchDoc)."""
    o, n = workspace.safe_name(old), workspace.safe_name(new)
    before = load_sheet(project, o)
    if not before:
        return {"ok": False, "errors": [f"no sheet {o} (sheets: {', '.join(sheet_ids(project)) or 'none'})"]}
    if o == n:
        return {"ok": False, "errors": ["the new id is the old one"]}
    if n in sheet_ids(project):
        return {"ok": False, "errors": [f"sheet {n} exists already: remove it first or pick another id"]}
    doc = sheet_docs(project).get(o)
    res = write_sheet(project, n, {k: v for k, v in before.items() if k != "id"})
    if not res.get("ok"):
        return res
    old_path = netlist_dir(project) / f"{o}.json"
    with project_guard.writing(old_path):
        old_path.unlink(missing_ok=True)
    _drop_sheet_doc(project, o)
    if doc:
        append(project, "altium-log.jsonl", {"ts": now(), "by": "store", "op": "sheet-docs", "sheet_docs": {n: doc}, "was": doc})
    cid = _log_sheet_change(project, n, None, load_sheet(project, n), by, renamed_from=o, old_before=before, **({"doc": doc} if doc else {}))
    return {"ok": True, "sheet": n, "was": o, "doc": doc, "change": cid, "changes": [cid], "warnings": res.get("warnings") or []}


def _sheet_changes(project):
    rows = {}
    for ev in read_jsonl(pdir(project) / "sheet-log.jsonl"):
        cid = ev.get("id")
        if not cid:
            continue
        if cid in rows and ev.get("status") == "undone":
            rows[cid].update(status="undone", undone_at=ev.get("ts"))
        elif cid not in rows:
            rows[cid] = {**ev, "status": "applied"}
    return list(rows.values())


def undo_sheet_write(project, cid, by="student"):
    ch = next((c for c in _sheet_changes(project) if c["id"] == cid), None)
    if not ch:
        raise KeyError(f"no such change: {cid}")
    if ch["status"] == "undone":
        raise UndoRefused("this change is already undone")
    path = netlist_dir(project) / f"{ch['sheet']}.json"
    current = load_sheet(project, ch["sheet"])
    if _sheet_hash(current) != ch["after_hash"] and _core_hash(current) != ch.get("after_core"):
        raise UndoRefused(f"sheet {ch['sheet']} was written again after this; undo that later change first")
    doc = ch.get("doc")
    others = {k for k, v in sheet_docs(project).items() if v == doc and k != ch["sheet"]} if doc else set()
    if ch.get("renamed_from"):           # a rename: the new id goes, the old sheet and its record come back, together
        old = ch["renamed_from"]
        if old in sheet_ids(project):
            raise UndoRefused(f"sheet {old} exists again: remove or rename it first, then undo the rename")
        if others:
            raise UndoRefused(f"{doc} belongs to sheet {', '.join(sorted(others))} now; undo or rename that first")
        with project_guard.writing(path):
            path.unlink(missing_ok=True)
        _drop_sheet_doc(project, ch["sheet"])
        _write_text(netlist_dir(project) / f"{old}.json", json.dumps(ch["old_before"], ensure_ascii=False, indent=2))
        if doc:
            append(project, "altium-log.jsonl", {"ts": now(), "by": "store", "op": "sheet-docs", "sheet_docs": {old: doc}})
    elif ch.get("before") is None:
        with project_guard.writing(path):
            path.unlink(missing_ok=True)
        _drop_sheet_doc(project, ch["sheet"])
    else:
        if others:                       # the SchDoc of the removed sheet went to another sheet meanwhile: never two sheets on one file
            raise UndoRefused(f"{doc} belongs to sheet {', '.join(sorted(others))} now; undo or rename that first")
        _write_text(path, json.dumps(ch["before"], ensure_ascii=False, indent=2))
        if doc:          # an undone removal: the sheet gets its SchDoc record back
            append(project, "altium-log.jsonl", {"ts": now(), "by": "store", "op": "sheet-docs", "sheet_docs": {ch["sheet"]: doc}})
    append(project, "sheet-log.jsonl", {"id": cid, "ts": now_ms(), "status": "undone", "by": by})
    return ch


def undo(project, cid, by="student"):
    """Undo one applied change by its id: 'p...' a proposal, 's...' a sheet write."""
    if str(cid).startswith("s"):
        return undo_sheet_write(project, cid, by)
    return undo_proposal(project, cid, by)


def history(project, limit=40):
    """Applied changes, newest first, each with what the UI needs to show a line and an Undo."""
    out = []
    for p in proposals(project):
        if p.get("status") not in ("approved", "undone"):
            continue
        spec = delete_spec(p)
        if p.get("kind") == "idea_diagram":
            label = "Diagram changed"
        elif spec is not None:
            label = f"{p.get('line')}: " + (f"removed {', '.join(spec[1])}" if spec[1] else "deleted")
        else:
            label = f"{p.get('line')}: " + (", ".join(p.get("changes") or {}) or "change")
        out.append({"id": p["id"], "kind": p.get("kind") or "bom", "label": label, "ts": p.get("decided_at") or p["ts"],
                    "by": p.get("decided_by"), "status": p["status"]})
    for c in _sheet_changes(project):
        out.append({"id": c["id"], "kind": "sheet", "label": f"Sheet {c['sheet']} written", "ts": c["ts"],
                    "by": c.get("by"), "status": "undone" if c["status"] == "undone" else "approved"})
    out.sort(key=lambda r: (r["ts"], r["id"]), reverse=True)
    return out[:limit]


def _drop_stale_lcsc(project, line, changes):
    """A declared LCSC code belongs to the part it was declared for: a new MPN voids it."""
    if "mpn" in changes and "lcsc" not in changes:
        cur = next((l for l in bom_lines(project) if l["key"] == line), None)
        if cur and cur.get("lcsc") and cur.get("mpn") != changes["mpn"]:
            changes["lcsc"] = ""
    return changes


def _names_part(project, doc, mpn):
    """Does the document name this part number (its file name or its text, case and punctuation ignored)?"""
    import sources
    key = sources._key(mpn)
    if len(key) < 4:
        return False
    if key in sources._key(doc):
        return True
    try:
        return key in sources._key(sources.text_of(doc, sources.folder_of(project)))
    except (OSError, ValueError):
        return False


def _rebind_datasheet(project, cur, changes):
    """R2/W12: in the same write that changes the MPN, the datasheet follows. A bound document that does not name the new MPN is
    rebound to the project's document that does (find_for), or unbound; either way the pins are not checked against it any more
    (library verify "unchecked", evidence dropped) and the reason says so. Returns (changes, library changes or None)."""
    if not cur:
        return changes, None
    if "datasheet" in changes:
        # T10: a different document is bound: "unreadable" belonged to the old one
        return changes, ({"datasheet_unreadable": False} if changes["datasheet"] != cur.get("datasheet") else None)
    new_mpn = changes.get("mpn")
    if not new_mpn or new_mpn == cur.get("mpn") or not cur.get("datasheet"):
        return changes, None
    if _names_part(project, cur["datasheet"], new_mpn):
        return changes, None
    import sources
    new = sources.find_for(project, new_mpn) or ""
    changes["datasheet"] = new
    why = (f"the MPN changed to {new_mpn}: datasheet {cur['datasheet']} was not for it" +
           (f", rebound to {new}, pins not compared with it yet" if new else ", unbound, no datasheet for the new part"))
    return changes, {"verify": "unchecked", "issues": why, "pins_evidence": None, "verified_at": now(), "datasheet_unreadable": False}


def _duplicate_refs(project, line, refs):
    """[(ref, other line key)] of the designators in `refs` that another BOM line already holds (W10: refs are unique across lines)."""
    if isinstance(refs, str):                       # "C1, C2" or "C1 C2": a string is a list of designators, never a set of its characters
        refs = [r for r in re.split(r"[\s,;]+", refs) if r]
    mine = set(refs or [])
    return [(r, l["key"]) for l in bom_lines(project) if l["key"] != line for r in (l.get("refs") or []) if r in mine]


def edit_bom(project, line, field, value):
    """The student edits a cell. Allowed fields only; recorded as by=student."""
    if field not in BOM_FIELDS:
        raise ValueError(f"not an editable BOM field: {field}")
    if field == "footprint_lock":
        raise ValueError("footprint_lock is set only by a proposal that proves the footprint is the same")
    if field == "cpl_rotation":
        value = cpl_rotation_value(value)
    existing = {l["key"]: l for l in bom_lines(project)}
    if line not in existing:
        raise KeyError(f"no BOM line {line!r}")
    if existing[line].get(field) == value:
        return None
    changes = {field: value}
    if field == "mpn":
        changes["manufacturer"] = "—"      # unknown until a check answers for the new MPN
        _drop_stale_lcsc(project, line, changes)
    if field == "refs":
        dup = _duplicate_refs(project, line, value)
        if dup:
            raise ValueError("Refused: " + ", ".join(f"{r} is already on line {k}" for r, k in dup) + f" (this is line {line}); a designator is on one line only")
    changes, lib = _rebind_datasheet(project, existing[line], changes)
    rec = append(project, "bom-log.jsonl", {
        "ts": now_ms(), "by": "student", "line": line, "changes": changes,
        "before": {k: existing[line].get(k) for k in changes}})
    _part_changed(project, existing[line], changes)
    _idea_reconcile(project)
    if lib:
        add_library(project, line, lib, by="student")
    return rec


def set_datasheet_url(project, line, url):
    """B15: a datasheet link that was found (the supplier's page, a part lookup) is kept on the line, so it stays when the download
    fails (a bot page, no network) and the part panel can offer it. Not a student edit and not a proposal: by="system"."""
    url = str(url or "").strip()
    if not re.match(r"https?://", url):
        return None
    existing = {l["key"]: l for l in bom_lines(project)}
    if line not in existing or existing[line].get("datasheet_url") == url:
        return None
    return append(project, "bom-log.jsonl", {"ts": now_ms(), "by": "system", "line": line, "changes": {"datasheet_url": url},
                                              "before": {"datasheet_url": existing[line].get("datasheet_url")}})


def add_supply(project, line, supplier, stock, unit_price, mpn, qty_break=10, source="skill",
               library_type=None, package=None, code=None, datasheet_url=None, exact=None, code_mismatch=None,
               declared=None):
    rec = {
        "ts": now_ms(), "line": line, "mpn": mpn, "supplier": supplier, "stock": stock,
        "unit_price": unit_price, "qty_break": qty_break, "source": source,
    }
    if library_type is not None: rec["library_type"] = library_type
    if package is not None: rec["package"] = package
    if code is not None: rec["code"] = code
    if datasheet_url is not None: rec["datasheet_url"] = datasheet_url
    if exact is not None: rec["exact"] = exact
    if code_mismatch: rec["code_mismatch"] = code_mismatch      # the declared code is another part than the MPN
    if declared is not None: rec["lcsc"] = declared             # the code the line declared when this was asked
    return append(project, "supply-log.jsonl", rec)


def add_library(project, line, changes, by="agent"):
    return append(project, "library-log.jsonl", {"ts": now_ms(), "by": by, "line": line, "changes": changes})


# ---------------------------------------------------------------- idea

def _atomic_write_json(path, obj):
    """Write JSON so a crash or a second reader never sees a half file (safeio.atomic_write_text: temp name per thread, Windows retry).
    A file that could not be read is copied to <file>.bad-<time> first."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    safeio.keep_copy(path)
    safeio.atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2), around=project_guard.writing)


def _idea_defaults(idea):
    idea.setdefault("goal", "")
    idea.setdefault("agreed", [])
    idea.setdefault("blocks", [])
    idea.setdefault("links", [])
    idea.setdefault("confirmed", False)
    migrate_idea_diagram(idea)
    return idea


def load_idea(project):
    """The SAVED idea (idea.json). Everything downstream of the idea stage reads this, never the draft."""
    path = pdir(project) / "idea.json"
    if path.exists():
        try:
            idea = json.loads(safeio.read_text(path))
        except ValueError:              # not JSON or not UTF-8; save_idea keeps a copy before it writes over this
            idea = {}
    else:
        old = pdir(project) / "sketch.json"          # v1 projects
        idea = {}
        if old.exists():
            try:
                o = json.loads(safeio.read_text(old))
                idea = {"goal": o.get("brief", ""), "blocks": o.get("blocks", []),
                        "links": o.get("links", []), "confirmed": bool(o.get("confirmed"))}
            except ValueError:
                idea = {}
    return _idea_defaults(idea)


def _normalise_idea(idea):
    if "diagram" in idea:
        if not isinstance(idea["diagram"], dict):
            raise ValueError("diagram must be an object")
        idea["diagram"] = validate_diagram(idea["diagram"])
        # keep blocks/links synced
        shapes = idea["diagram"].get("shapes", [])
        if shapes:
            idea["blocks"] = [
                {
                    "id": s["id"],
                    "label": s.get("text", "").split("\n")[0] or s["id"],
                    "role": s.get("role", "") or (s.get("text", "").split("\n", 1)[1] if "\n" in s.get("text", "") else ""),
                    "domain": s.get("domain", ""),
                    "x": s.get("x", 0),
                    "y": s.get("y", 0),
                }
                for s in shapes if s.get("type") in ("block", "rectangle")
            ]
    return idea


def save_idea(project, idea):
    """Write the SAVED idea. The idea stage's own edits go through save_idea_draft instead."""
    _normalise_idea(idea)
    _atomic_write_json(pdir(project) / "idea.json", idea)
    return idea


# ---- draft: the working copy the agent and the student edit, saved by an explicit Save

IDEA_VERSIONS_KEEP = 20


def idea_draft_path(project):
    return pdir(project) / "idea-draft.json"


def idea_versions_path(project):
    return pdir(project) / "idea-versions.json"


def has_idea_draft(project):
    return idea_draft_path(project).is_file()


def load_idea_working(project):
    """What the student and the agent are looking at: the draft when there is one, else the saved idea."""
    path = idea_draft_path(project)
    if path.is_file():
        try:
            d = json.loads(safeio.read_text(path))
            if isinstance(d, dict) and isinstance(d.get("idea"), dict):
                return _idea_defaults(d["idea"])
        except (ValueError, OSError):      # a draft that cannot be read: the saved idea shows; the bytes stay (a copy is kept before a write)
            pass
    return load_idea(project)


def _diagram_key(x):
    """A shape / connector / frame as a comparable string: numbers to 0.1 (the editor posts 160 for 160.0 and 80.00000001 for 80),
    empty values dropped, so the editor handing back the diagram it was given is not a change."""
    def norm(v):
        if isinstance(v, bool) or v is None:
            return v
        if isinstance(v, (int, float)):
            return round(float(v), 1)
        if isinstance(v, dict):
            return {k: norm(w) for k, w in v.items() if w not in (None, "", [])}
        if isinstance(v, list):
            return [norm(w) for w in v]
        return v
    return json.dumps(norm(x), sort_keys=True)


def idea_changes(saved, draft):
    """How many things differ between the saved idea and the draft: requirements added / removed / changed,
    the description, and diagram shapes / connectors / frames added / removed / changed. Derived, never counted."""
    n = 0
    sa = {i.get("topic"): i for i in saved.get("agreed", [])}
    da = {i.get("topic"): i for i in draft.get("agreed", [])}
    for t in set(sa) | set(da):
        a, b = sa.get(t), da.get(t)
        if a is None or b is None or (a.get("text"), a.get("status")) != (b.get("text"), b.get("status")):
            n += 1
    if (saved.get("goal") or "") != (draft.get("goal") or ""):
        n += 1
    sd, dd = saved.get("diagram") or {}, draft.get("diagram") or {}
    for key in ("shapes", "connectors", "frames"):
        a = {_diagram_key(x) for x in sd.get(key, [])}
        b = {_diagram_key(x) for x in dd.get(key, [])}
        n += max(len(a - b), len(b - a))
    import constraints            # noqa: PLC0415  (constraints imports store)
    return n + constraints.changes(saved, draft)


def idea_draft_marks(saved, draft):
    """Which requirements are new or changed in the draft, and whether the description changed: the UI tags them."""
    sa = {i.get("topic"): i.get("text") for i in saved.get("agreed", [])}
    marks = {i.get("topic"): ("new" if i.get("topic") not in sa else "changed")
             for i in draft.get("agreed", []) if sa.get(i.get("topic")) != i.get("text")}
    sg, dg = (saved.get("goal") or "").strip(), (draft.get("goal") or "").strip()
    return {"items": marks, "goal": False if sg == dg else ("changed" if sg else "new")}


def idea_draft_info(project):
    """For the UI bar: {"active", "changes": n, "since": ts, "marks": {"items": {topic: new|changed}, "goal": bool},
    "versions": [{n, ts, by, summary}]}."""
    versions = [{k: v.get(k) for k in ("n", "ts", "by", "summary")} for v in idea_versions(project)]
    info = {"active": False, "changes": 0, "since": None, "marks": {"items": {}, "goal": False},
            "versions": versions[::-1], "first": not idea_exists(project)}      # first: nothing was ever saved, so the count is "items", not "changes since your last save"
    path = idea_draft_path(project)
    if path.is_file():
        try:
            d = json.loads(safeio.read_text(path))
            info["since"] = d.get("started")
            saved, draft = load_idea(project), _idea_defaults(d["idea"])
            info["changes"] = idea_changes(saved, draft)
            info["marks"] = idea_draft_marks(saved, draft)
            info["active"] = True
        except (ValueError, OSError, KeyError, TypeError):
            pass
    return info


def save_idea_draft(project, idea):
    """Write the draft. A draft equal to the saved idea is dropped (nothing to save or revert)."""
    _normalise_idea(idea)
    saved = load_idea(project)
    path = idea_draft_path(project)
    if idea_changes(saved, idea) == 0 and all(idea.get(k) == saved.get(k) for k in ("goal_status", "goal_by")):
        revert_idea_draft(project)
        return idea
    started = now()
    if path.is_file():
        try:
            started = json.loads(safeio.read_text(path)).get("started") or started
        except (ValueError, OSError):
            pass
    _atomic_write_json(path, {"started": started, "updated": now(), "idea": idea})
    return idea


def revert_idea_draft(project):
    """Throw the draft away; the saved idea is what is left. Returns True when there was a draft."""
    path = idea_draft_path(project)
    if path.is_file():
        path.unlink()
        return True
    return False


def idea_versions(project):
    path = idea_versions_path(project)
    if not path.is_file():
        return []
    try:
        data = json.loads(safeio.read_text(path))
        return data if isinstance(data, list) else []
    except (ValueError, OSError):
        return []


def _push_idea_version(project, idea, by, summary):
    with project_guard.locked(project):             # read the list, add one, write it: one step
        versions = idea_versions(project)
        n = (versions[-1]["n"] + 1) if versions else 1
        versions.append({"n": n, "ts": now(), "by": by, "summary": summary, "idea": copy.deepcopy(idea)})
        _atomic_write_json(idea_versions_path(project), versions[-IDEA_VERSIONS_KEEP:])
    return n


def save_idea_from_draft(project, by="student"):
    """Save: the draft becomes the idea (one version-history entry, which is also the log entry).
    Returns the saved idea. Without a draft there is nothing to do and the saved idea is returned."""
    path = idea_draft_path(project)
    if not path.is_file():
        return load_idea(project)
    saved = load_idea(project)
    draft = load_idea_working(project)
    changes = idea_changes(saved, draft)
    if not idea_versions(project) and idea_exists(project):
        _push_idea_version(project, saved, "before first save", "the idea as it was before drafts")
    keep = {k: saved[k] for k in ("confirmed", "confirmed_at", "changed_since_confirm") if k in saved}
    draft.update(keep)
    if saved.get("confirmed") and _agreed_sig(saved) != _agreed_sig(draft):
        draft["changed_since_confirm"] = True       # W5(b): an agreed item changed after confirmed_at; a no-op save leaves it alone
    import constraints            # noqa: PLC0415
    constraints.confirm_all(draft)          # the Save is the one confirmation of what the agent proposed
    board_from_text(draft, saved=True)
    sync_layers_from_idea(project, draft)
    save_idea(project, draft)
    _push_idea_version(project, draft, by, f"{changes} change{'s' if changes != 1 else ''} saved")
    revert_idea_draft(project)
    return draft


def idea_exists(project):
    return (pdir(project) / "idea.json").is_file()


def restore_idea_version(project, n):
    """Put saved version n into the draft (non-destructive: the student can Save it or Revert)."""
    v = next((x for x in idea_versions(project) if x.get("n") == n), None)
    if v is None:
        raise KeyError(f"no saved version {n}")
    saved = load_idea(project)
    idea = copy.deepcopy(v["idea"])
    for k in ("confirmed", "confirmed_at"):
        idea.pop(k, None)
        if k in saved:
            idea[k] = saved[k]
    idea = _idea_defaults(idea)
    save_idea_draft(project, idea)
    return load_idea_working(project)


_ASSUMED_RX = re.compile(r"\(\s*assumed\s*\)|\[\s*assumed\s*\]|\bassum(?:e[sd]?|ing|ption|ptions)\b", re.I)


def is_assumed(item):
    """An agreed item the agent marked as an assumption (the `assumed` field, status "assumed", or the "(assumed)" marker in its text).
    Such an item is confirmed only by the student acting on that item (confirm_idea_item), never by a bulk Accept, Save or Confirm."""
    return bool(item.get("assumed")) or item.get("status") == "assumed" or bool(_ASSUMED_RX.search(str(item.get("text") or "")))


_ASSUMED_TAIL_RX = re.compile(r"[ \t]*[(\[]\s*assumed\s*[)\]]", re.I)           # the mark anywhere in the text, not only at its end


def clear_assumed(item):
    """The student edited or explicitly confirmed this item: it is no longer the agent's assumption (the field and the trailing
    "(assumed)" mark go). A bulk Accept never calls this: it keeps the mark."""
    item["assumed"] = False
    if isinstance(item.get("text"), str):
        item["text"] = re.sub(r"[ \t]{2,}", " ", _ASSUMED_TAIL_RX.sub("", item["text"])).strip()
    return item


def _agreed_sig(idea):
    return {(i.get("topic"), i.get("text")) for i in (idea or {}).get("agreed", [])}


def accept_all_proposed(project, accept=True, include_assumed=False):
    """Accept (or dismiss) every proposed requirement, description and constraint in the working idea. An assumption is accepted only when
    the caller says so (the UI's Accept all button does: one explicit click on the whole list); the default stays fail closed."""
    idea = load_idea_working(project)
    kept = []
    for it in idea.get("agreed", []):
        if it.get("status") == "proposed":
            if not accept:
                if it.get("prev_text"):
                    it["text"] = it.pop("prev_text")
                    it["status"] = "confirmed"
                else:
                    continue
            elif include_assumed or not is_assumed(it):          # an assumption waits for the student's click unless the bulk Accept names it
                if is_assumed(it):
                    it["assumed"] = True                         # accepted, still the agent's guess: it stays marked until the student edits or confirms it
                it["status"] = "confirmed"
                it["ts"] = now_ms()
        kept.append(it)
    idea["agreed"] = kept
    if idea.get("goal_status") == "proposed":
        prev = idea.pop("goal_prev", None) or {}
        if not accept:
            idea["goal"] = prev.get("text", "")
            idea["goal_by"] = prev.get("by", "student")
        idea["goal_status"] = "confirmed"
        idea["goal_ts"] = now()
    if accept:
        import constraints            # noqa: PLC0415  (constraints imports store)
        constraints.confirm_all(idea)
    save_idea_draft(project, idea)
    return idea


GOAL_MAX = 3000


def check_idea_goal(text):
    """Raise ValueError unless text is an acceptable description (checked before anything is saved)."""
    if not isinstance(text, str) or len(text.strip()) > GOAL_MAX:
        raise ValueError(f"description must be text of at most {GOAL_MAX} chars")


def set_idea_goal(project, text, by="student", keep_status=False):
    """The description: the board in plain words (what it is, what it is for, the diagram told as text).
    Both go into the live draft at once; the student's Save (or Revert) is the only gate."""
    check_idea_goal(text)
    text = text.strip()
    idea = load_idea_working(project)
    if by == "agent" and not text:
        raise ValueError("description is empty")
    if keep_status and idea.get("goal_status") == "proposed":          # B12: a part-name fix inside a description the student has not accepted yet is not an Accept
        idea["goal"] = text
        return save_idea_draft(project, idea)
    if by == "agent":                       # the agent's description waits for the student's Accept: never shown as accepted before
        if idea.get("goal_status") != "proposed":
            idea["goal_prev"] = {"text": idea.get("goal", ""), "by": idea.get("goal_by", "student")}
        idea.update(goal=text, goal_by="agent", goal_status="proposed")
        idea["goal_ts"] = now()
        return save_idea_draft(project, idea)
    idea.pop("goal_prev", None)
    idea.update(goal=text, goal_by="student", goal_status="confirmed")
    idea["goal_ts"] = now()
    return save_idea_draft(project, idea)


def decide_idea_goal(project, accept):
    """Accept the agent's description, or dismiss it and put back the text it replaced."""
    idea = load_idea_working(project)
    if idea.get("goal_status") != "proposed":
        raise KeyError("no proposed description")
    prev = idea.pop("goal_prev", None) or {}
    if not accept:
        idea["goal"] = prev.get("text", "")
        idea["goal_by"] = prev.get("by", "student")
    idea["goal_status"] = "confirmed"
    idea["goal_ts"] = now()
    return save_idea_draft(project, idea)


def validate_idea_item(topic, text):
    if not topic or not isinstance(topic, str) or not topic.strip() or len(topic.strip()) > 60:
        raise ValueError("topic must be 1-60 chars")
    if not text or not isinstance(text, str) or not text.strip() or len(text.strip()) > 1000:
        raise ValueError("text must be 1-1000 chars")
    return topic.strip(), text.strip()


def sync_layers_from_idea(project, idea):
    """The Save / Confirm of the Idea sets `board.layers` in project.json from the requirements (so what the Idea says and what the
    stack-up, router and outputs build cannot differ, E9): the newest requirement that states an "N-layer board / PCB" or is about
    the board and says "N layers" (board_layers.from_text). Only 2 or 4 is stored; another count, or no count, changes nothing.
    Never raises. Returns the count stored or None."""
    best, best_ts = None, ""
    for it in (idea or {}).get("agreed", []):
        n = board_layers.from_text(it.get("topic"), it.get("text"))
        if n in board_layers.LAYER_CHOICES and str(it.get("ts") or "") >= best_ts:
            best, best_ts = n, str(it.get("ts") or "")
    if best is None:
        return None
    try:
        import project as project_mod
        return project_mod.set_layers(project, best)
    except (ValueError, OSError):
        return None


def _plain_requirement(text):
    """A requirement's text for comparing: case, spaces, the "(assumed)" mark and closing punctuation do not count."""
    s = re.sub(r"\(assumed\)", " ", str(text or ""), flags=re.I).casefold()
    return re.sub(r"\s+([.,;:])", r"\1", " ".join(s.split())).strip(" .;,")


def _extends(new, old):
    """True when `new` still says all of `old`: the old text stands in it as whole clauses ("old, plus more"), not as
    words inside another sentence ("no <old>" is the opposite of old)."""
    new, old = _plain_requirement(new), _plain_requirement(old)
    return bool(old) and re.search(r"(?:^|[.;]\s+)" + re.escape(old) + r"(?=$|[;,+]|\.(?:\s|$)|\s[(+])", new) is not None


def propose_idea(project, topic, text, by="agent", replace=False, assumed=False, cites=None):
    """A requirement, written into the live draft at once (the student's Save is the gate). 'proposed' only
    survives in projects made before the draft existed; Accept all / Dismiss all clear those.

    The agent never loses a requirement: under a topic that exists it changes that row only when the new text still
    says all of the old one, or with `replace` (the student asked for the change); else the new text gets a row of its
    own, "<topic> (2)", right after the topic's rows. A text a row of the topic already says changes nothing."""
    topic, text = validate_idea_item(topic, text)
    idea = load_idea_working(project)
    items = idea["agreed"]
    item = next((i for i in items if i["topic"] == topic), None)
    kept_cites, cite_problems = (None, [])
    if cites not in (None, "", []):                       # R3 / W4: a cite (file, page, quote) the checker found on that page is stored with the item
        import idea_cites
        kept_cites, cite_problems = idea_cites.validate(project, cites)
    # R2/W5: what the agent only assumed is a proposal until the student acts on that item; it carries the `assumed` field so every reader sees it
    # R2/W5: whatever the agent writes is a proposal until the student confirms it; only the student's own entry is a confirmed requirement
    assumed = by != "student" and (bool(assumed) or bool(_ASSUMED_RX.search(text)))
    # (a replace is the student's own change, quoted from what they wrote: it stays confirmed unless the text says it is an assumption)
    status = "proposed" if assumed or (by != "student" and not replace) else "confirmed"
    if by == "agent" and item and not replace:
        base = re.sub(r" \(\d+\)$", "", topic)
        row = re.compile(re.escape(base) + r"(?: \(\d+\))?")
        family = [i for i in items if row.fullmatch(str(i.get("topic") or ""))]
        same = next((i for i in family if _plain_requirement(i.get("text")) == _plain_requirement(text)), None)
        grown = next((i for i in family if _extends(text, i.get("text"))), None)
        if same:
            # only dropping the "(assumed)" mark is a change worth writing
            if "(assumed)" in text.casefold() or "(assumed)" not in str(same.get("text")).casefold():
                return idea
            item, topic = same, same["topic"]
        elif grown:
            item, topic = grown, grown["topic"]
        elif item.get("text"):
            taken = {i.get("topic") for i in items}
            n = 2
            while (new_topic := f"{base[:60 - len(f' ({n})')].rstrip()} ({n})") in taken:
                n += 1
            items.insert(items.index(family[-1]) + 1,
                         _with_cites({"topic": new_topic, "text": text, "by": by, "status": status, "assumed": assumed, "ts": now_ms()}, kept_cites, cite_problems))
            return save_idea_draft(project, idea)
    if item:
        if by == "agent" and item.get("text") and item["text"] != text:
            item["prev_text"] = item["text"]
        item.update(text=text, by=by, status=status, assumed=assumed, ts=now_ms())
        _with_cites(item, kept_cites, cite_problems)
    else:
        idea["agreed"].append(_with_cites({"topic": topic, "text": text, "by": by, "status": status, "assumed": assumed, "ts": now_ms()}, kept_cites, cite_problems))
    return save_idea_draft(project, idea)


def _with_cites(item, kept, problems):
    """The item with its cites: the kept ones replace the earlier ones; a cite that was not found is not stored and `cite_problems` says why."""
    if kept is not None:
        item["cites"] = kept
        if problems:
            item["cite_problems"] = problems
        else:
            item.pop("cite_problems", None)
    return item


def update_idea_item(project, index=None, old_topic=None, topic=None, text=None):
    """Student updates/renames a requirement row. Sets by='student' and status='confirmed'."""
    topic, text = validate_idea_item(topic, text)
    idea = load_idea_working(project)
    agreed = idea.get("agreed", [])
    item_idx = None
    if index is not None and isinstance(index, int) and 0 <= index < len(agreed):
        item_idx = index
    elif old_topic:
        item_idx = next((i for i, it in enumerate(agreed) if it["topic"] == old_topic), None)
    if item_idx is None:
        raise KeyError("requirement not found")

    for i, it in enumerate(agreed):
        if i != item_idx and it.get("topic") == topic:
            raise ValueError("topic exists")

    item = agreed[item_idx]
    item["topic"] = topic
    item["text"] = text
    item["by"] = "student"
    item["status"] = "confirmed"
    clear_assumed(item)                  # the student wrote or changed it: it is theirs now
    item["ts"] = now_ms()
    save_idea_draft(project, idea)
    return idea


def delete_idea_item(project, index=None, topic=None):
    """Delete a requirement row."""
    idea = load_idea_working(project)
    agreed = idea.get("agreed", [])
    item_idx = None
    if index is not None and isinstance(index, int) and 0 <= index < len(agreed):
        item_idx = index
    elif topic:
        item_idx = next((i for i, it in enumerate(agreed) if it.get("topic") == topic), None)
    if item_idx is None:
        raise KeyError("requirement not found")
    deleted = agreed.pop(item_idx)
    save_idea_draft(project, idea)
    return deleted


def _drop_swap_flag(item):
    """"Still true": the student checked it, so what flagged it is forgotten."""
    for k in ("unverified_reason", "swap_causes", "swap_cleared"):
        item.pop(k, None)


class IdeaItemChanged(ValueError):
    """The requirement is no longer the one the student saw where they clicked (C14): nothing was confirmed."""


def confirm_idea_item(project, index=None, topic=None, seen=None):
    """Confirm a specific requirement item (or all if none specified).
    seen: the chat's Still true (C14): the requirement's text as the note showed it. It confirms only that topic, only while it waits for a
    re-check and still says exactly that; else IdeaItemChanged and nothing changes."""
    idea = load_idea_working(project)
    agreed = idea.get("agreed", [])
    target = (agreed[index] if isinstance(index, int) and 0 <= index < len(agreed) else
              next((it for it in agreed if topic and it.get("topic") == topic), None))
    recheck = dict(target) if target and target.get("status") == "unverified" else None
    if seen is not None:
        item = next((it for it in agreed if topic and it.get("topic") == topic), None)
        if item is None or item.get("status") != "unverified" or str(item.get("text") or "") != str(seen):
            raise IdeaItemChanged("This requirement changed since the note, or was checked already. Open Idea to see it as it is now.")
        index = None
    if index is not None and isinstance(index, int) and 0 <= index < len(agreed):
        if agreed[index].get("by") != "student":
            agreed[index]["agent_origin"] = True            # R3 / W4: the student's Accept does not make the agent's claim the student's own
        agreed[index]["status"] = "confirmed"
        agreed[index]["by"] = "student"
        clear_assumed(agreed[index])              # the student's own click on this item is the explicit confirmation
        _drop_swap_flag(agreed[index])
        agreed[index]["ts"] = now_ms()
    elif topic:
        item = next((it for it in agreed if it.get("topic") == topic), None)
        if not item:
            raise KeyError(f"no requirement with topic {topic!r}")
        if item.get("by") != "student":
            item["agent_origin"] = True
        item["status"] = "confirmed"
        item["by"] = "student"
        clear_assumed(item)
        _drop_swap_flag(item)
        item["ts"] = now_ms()
    else:
        for it in agreed:
            if it.get("status") == "proposed" and not is_assumed(it):
                it["status"] = "confirmed"
                it["ts"] = now_ms()
    if recheck:
        _recheck_in_saved(project, recheck)
    save_idea_draft(project, idea)
    return idea


def _recheck_in_saved(project, was):
    """E2E 20/12 #3: "Still true" on a requirement a part change flagged is no edit of the idea: the SAVED idea (where idea_cites put the flag)
    gets the same item back as confirmed, so a confirmed idea stays confirmed and no draft is left to "Confirm again". Only the very item the
    student saw (same topic and text, still unverified there)."""
    if not idea_exists(project):
        return
    saved = load_idea(project)
    it = next((i for i in saved.get("agreed", []) if i.get("topic") == was.get("topic") and i.get("text") == was.get("text")
               and i.get("status") == "unverified"), None)
    if it is None:
        return
    if it.get("by") != "student":
        it["agent_origin"] = True
    it["status"] = "confirmed"
    it["by"] = "student"
    clear_assumed(it)
    _drop_swap_flag(it)
    it["ts"] = now_ms()
    save_idea(project, saved)


def move_idea_item(project, from_index, to_index):
    """Reorder requirements list by moving an item from from_index to to_index."""
    idea = load_idea_working(project)
    agreed = idea.get("agreed", [])
    if not isinstance(from_index, int) or not isinstance(to_index, int):
        raise ValueError("from and to must be integers")
    if not (0 <= from_index < len(agreed)) or not (0 <= to_index < len(agreed)):
        raise ValueError("indices out of range")
    item = agreed.pop(from_index)
    agreed.insert(to_index, item)
    save_idea_draft(project, idea)
    return idea


def set_board_size(project, width, height, unit="mm"):
    """The board size the student types in directly (no "Confirm idea" first): idea["board"] = {"width_mm", "height_mm"}, in the saved
    idea (what placement reads) and in the draft when there is one (so a later Save keeps it). Both positive numbers, unit mm or cm,
    each side 10..500 mm like the sizes read from the requirement text. width and height both None/"" clears it. ValueError otherwise."""
    if width in (None, "") and height in (None, ""):
        size = None
    else:
        u = str(unit or "mm").strip().lower()
        if u not in ("mm", "cm"):
            raise ValueError("the unit must be mm or cm")
        try:
            w, h = float(width), float(height)
        except (TypeError, ValueError):
            raise ValueError("the board width and height must be numbers")
        k = 10.0 if u == "cm" else 1.0
        w, h = round(w * k, 3), round(h * k, 3)
        if not (w == w and h == h) or not (10 <= w <= 500 and 10 <= h <= 500):
            raise ValueError("the board width and height must each be between 10 and 500 mm")
        size = {"width_mm": w, "height_mm": h}
    saved = load_idea(project)
    draft = load_idea_working(project) if has_idea_draft(project) else None
    for idea in (saved, draft):
        if idea is None:
            continue
        old = idea.get("board") if isinstance(idea.get("board"), dict) else {}
        if size and (old.get("width_mm"), old.get("height_mm")) == (size["width_mm"], size["height_mm"]) and old.get("source") not in ("assumed", "agent_goal"):
            continue                    # the same numbers: a size read from the idea text stays one (it follows the text)
        if size:
            idea["board"] = dict(size)
        else:
            idea.pop("board", None)
    save_idea(project, saved)
    if draft is not None:
        save_idea_draft(project, draft)
    return size


def set_board_size_following(project, width, height, unit="mm"):
    """set_board_size for the size fields of the Idea page: the size words of the text the system wrote ("about 50x50 mm" in its description
    or requirements) follow in the same step, found by the OLD size, so a phrase that has no "board" word next to it follows too. The
    student's own words stay (their one click, "Update the text"). Returns the new size."""
    import idea_stale
    working = load_idea_working(project)
    before = idea_stale.want_size(working)
    stated = idea_stale.stated_size(working) if working.get("goal_by") == "agent" else None
    olds = [o for o in (before, stated) if o]
    size = set_board_size(project, width, height, unit)
    if size:
        align_size_text(project, owned_only=True, old=(olds if len(olds) > 1 and olds[0] != olds[1] else (olds[0] if olds else None)), fallback=not before)
    return size


def _align_texts(idea, owned_only, old, fallback=False):
    """Rewrite the size words in `idea`'s description and requirement texts (see align_size_text). Returns how many texts changed."""
    import idea_stale
    n = 0
    if idea.get("goal") and (not owned_only or idea.get("goal_by") == "agent"):
        new = idea_stale.rewrite_size(idea["goal"], idea, old, "", fallback)
        if new != idea["goal"]:
            idea["goal"], n = new, n + 1
    for it in idea.get("agreed") or []:
        if isinstance(it, dict) and it.get("text") and (not owned_only or it.get("by") == "agent"):
            new = idea_stale.rewrite_size(str(it["text"]), idea, old, str(it.get("topic") or ""), fallback)
            if new != it["text"]:
                it["text"], n = new, n + 1
    return n


def _olds(old):
    """The old board size(s) as a list of sorted [a, b] mm: one size, several, or none."""
    if not old:
        return []
    return [sorted(o) for o in (old if isinstance(old[0], (list, tuple)) else [old]) if o]


def _student_texts(idea):
    """[(field, text, topic)] of the texts the student wrote: their description, their requirements (field names as idea_stale.marks)."""
    out = []
    if idea.get("goal") and idea.get("goal_by") != "agent":
        out.append(("goal", str(idea["goal"]), ""))
    for i, it in enumerate(idea.get("agreed") or []):
        if isinstance(it, dict) and it.get("text") and it.get("by") != "agent":
            out.append((f"requirement {it.get('topic') or i + 1}", str(it["text"]), str(it.get("topic") or "")))
    return out


def size_text_left(idea, old=None):
    """[{field, said, was}]: a size phrase in the STUDENT's own text that still says the board's old size after a size change, where no
    "board" word tells idea_stale.marks it is the board's (that check knows no old size): "I want about 50x50 mm" after 50 -> 60. Their words
    are never rewritten silently: this list is what the Idea page offers with the same one click (Update the text). Kept while the text still
    says it and the board is not that size again; a phrase marks() already flags is not listed twice."""
    import idea_stale
    want = idea_stale.want_size(idea)
    if not want:
        return []
    olds, prior, out = _olds(old), [p for p in idea.get("size_text_left") or [] if isinstance(p, dict)], []
    for field, text, topic in _student_texts(idea):
        for m in idea_stale.SIZE.finditer(text):
            size = idea_stale._size_mm(m)
            if size == want or idea_stale.about_board(text, m, None, topic):
                continue
            if size in olds or any(p.get("field") == field and p.get("said") == m.group(0) for p in prior):
                entry = {"field": field, "said": m.group(0), "was": size}
                if entry not in out:
                    out.append(entry)
    return out


def _set_size_left(idea, old):
    """Store size_text_left on `idea`; True when it changed."""
    left = size_text_left(idea, old)
    if left == (idea.get("size_text_left") or []):
        return False
    if left:
        idea["size_text_left"] = left
    else:
        idea.pop("size_text_left", None)
    return True


def align_size_text(project, owned_only=False, old=None, fallback=False):
    """Replace only the size words ("60 x 60 mm") that differ from the idea's board size, in the description and the requirement texts.
    owned_only: only text the system wrote (agent's description, agent's requirements); otherwise also the student's own words (their click).
    The system's own text follows the size the same way the size does: in the saved idea AND in the draft (set_board_size writes both), so
    a size typed in the field never leaves a confirmed idea "changes pending" or its saved text at the old size. The student's own words that
    still say the old size are listed (size_text_left) for the Idea page's one click, never rewritten here. The student's click
    (owned_only False) changes the working copy, as an edit does, the listed phrases included.
    old: the board size before the change, sorted [a, b] mm, when known. Returns how many texts changed."""
    if not owned_only:
        idea = load_idea_working(project)
        n = _align_texts(idea, False, old, fallback)
        left = idea.pop("size_text_left", None) or []
        for p in left:                    # the phrases the page listed (the student saw them): the board's size goes in, in that text only
            n += _align_left(idea, p)
        if n or left:
            save_idea_draft(project, idea)
        return n
    saved = load_idea(project)
    n = _align_texts(saved, True, old, fallback)
    if _set_size_left(saved, old) or n:
        save_idea(project, saved)
    if has_idea_draft(project):
        draft = load_idea_working(project)
        if _align_texts(draft, True, old, fallback) | _set_size_left(draft, old):
            save_idea_draft(project, draft)
    return n


# A bare size pair with no unit ("25x20"), as students write it. Only ever rewritten when its numbers are exactly the board's old size.
_BARE_PAIR = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(?:x|×)\s*(\d+(?:[.,]\d+)?)(?![\w.,])(?!\s*(?:mm|cm)\b)", re.I)


def _follow_old_size(text, olds, new_w, new_h):
    """`text` with each size phrase whose numbers are EXACTLY one of the old board sizes replaced by the new size; nothing else changes (no
    other word, no other number pair). "25 x 20 mm" -> "30 x 25 mm", a bare "25x20" -> "30x25" (the student's own format kept)."""
    import idea_stale
    if not text or not olds:
        return text
    olds = [sorted(round(float(v), 1) for v in o) for o in olds]
    out = idea_stale.SIZE.sub(lambda m: f"{new_w:g} x {new_h:g} mm" if idea_stale._size_mm(m) in olds else m.group(0), text)

    def bare(m):
        size = sorted([round(float(m.group(1).replace(",", ".")), 1), round(float(m.group(2).replace(",", ".")), 1)])
        return f"{new_w:g}x{new_h:g}" if size in olds else m.group(0)
    return _BARE_PAIR.sub(bare, out)


def follow_size_click(project, old):
    """The student's own click set the board size (Layout's "Set board to W x H mm", which also sets the idea's size): the size phrases of
    the idea's own text that say the OLD size follow, in the saved idea and in the draft, so the description and the board can no longer
    disagree. Only a phrase whose numbers are exactly an old size is rewritten, never another word or number of the text. Returns how
    many texts changed."""
    import idea_stale
    olds = _olds(old)
    n = 0
    saved = load_idea(project)
    draft = load_idea_working(project) if has_idea_draft(project) else None
    for idea in (saved, draft):
        if idea is None:
            continue
        want = idea_stale.want_size(idea)
        b = idea.get("board") if isinstance(idea.get("board"), dict) else None
        if not want or not b:
            continue
        olds_here = [o for o in olds if o != want]
        changed = 0
        if idea.get("goal"):
            new = _follow_old_size(str(idea["goal"]), olds_here, float(b["width_mm"]), float(b["height_mm"]))
            if new != idea["goal"]:
                idea["goal"], changed = new, changed + 1
        for it in idea.get("agreed") or []:
            if isinstance(it, dict) and it.get("text"):
                new = _follow_old_size(str(it["text"]), olds_here, float(b["width_mm"]), float(b["height_mm"]))
                if new != it["text"]:
                    it["text"], changed = new, changed + 1
        left = _set_size_left(idea, old)
        if changed or left:
            if idea is saved:
                save_idea(project, saved)
                n += changed
            else:
                save_idea_draft(project, draft)
    return n


def _align_left(idea, entry):
    """Put the board's size in place of one listed phrase (size_text_left) of the student's text. 1 when the text changed."""
    import idea_stale
    want = idea_stale.want_size(idea)
    if not want or not isinstance(entry, dict) or not entry.get("said"):
        return 0
    b = idea["board"]
    new = f"{b['width_mm']:g} x {b['height_mm']:g} mm"
    field = str(entry.get("field") or "")
    if field == "goal" and idea.get("goal") and entry["said"] in idea["goal"]:
        idea["goal"] = idea["goal"].replace(entry["said"], new)
        return 1
    for i, it in enumerate(idea.get("agreed") or []):
        if isinstance(it, dict) and f"requirement {it.get('topic') or i + 1}" == field and entry["said"] in str(it.get("text") or ""):
            it["text"] = str(it["text"]).replace(entry["said"], new)
            return 1
    return 0


def confirm_idea(project):
    """Confirm the idea: the draft (if any) is saved first, then the saved idea is marked confirmed."""
    idea = load_idea_working(project)
    for i in idea["agreed"]:
        if i["status"] == "proposed" and not is_assumed(i):
            i["status"] = "confirmed"
    if idea.get("goal_status") == "proposed":
        idea["goal_status"] = "confirmed"
        idea.pop("goal_prev", None)
    if has_idea_draft(project):
        save_idea_draft(project, idea)
        save_idea_from_draft(project, by="confirm")
        idea = load_idea(project)
    idea["confirmed"] = True
    idea["confirmed_at"] = now()
    idea.pop("changed_since_confirm", None)          # confirmed again: the agreed items are the ones the student confirmed
    board_from_text(idea, saved=True)
    sync_layers_from_idea(project, idea)
    return save_idea(project, idea)


def board_from_text(idea, saved=False):
    """Store in idea["board"] the board size the idea's own text states ("board 30x25", "לוח 3x2 ס"מ"; altium.layout.board_size), so
    the Board size fields and placement read one stored value. Marked "source": "text" and read again on every save/confirm, so an
    edited requirement moves it; "agent_goal" = only the description the agent wrote states it; a size the student typed (set_board_size, no source) is never replaced. No size in the text: a size
    read from the text earlier is dropped, nothing is guessed."""
    b = idea.get("board")
    if isinstance(b, dict) and b.get("width_mm") and b.get("height_mm") and b.get("source") not in ("text", "assumed", "agent_goal"):
        return idea
    from altium import layout
    rest = {k: v for k, v in idea.items() if k != "board"}
    # a size only the agent's proposals or assumptions state is the agent's guess, never "from the idea text"
    own = dict(rest, agreed=[i for i in idea.get("agreed", []) if i.get("status") == "confirmed" and not (i.get("assumed") or _ASSUMED_TAIL_RX.search(str(i.get("text") or "")))])
    agent_goal = idea.get("goal_by") == "agent" and not saved      # once the student has saved / confirmed the idea, its description is part of the idea text
    if idea.get("goal_status") == "proposed" or agent_goal:
        own.pop("goal", None)                       # a description the agent wrote and the student has not saved yet gets its own label below
    size, src = layout.board_size(own), "text"
    if not size and agent_goal and idea.get("goal_status") != "proposed":
        size, src = layout.board_size(dict(own, goal=idea.get("goal"))), "agent_goal"
    if not size:
        size, src = layout.board_size(rest), "assumed"
    if size:
        idea["board"] = {"width_mm": size[0], "height_mm": size[1], "source": src}
    elif isinstance(b, dict) and b.get("source") in ("text", "assumed", "agent_goal"):
        idea.pop("board", None)
    return idea


# ---------------------------------------------------------------- diagram history & edit

def diagram_history_path(project):
    return pdir(project) / "idea-diagram-history.json"


def diagram_history(project):
    """Return the list of diagram history snapshots."""
    path = diagram_history_path(project)
    if not path.is_file():
        return []
    try:
        data = json.loads(safeio.read_text(path))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save_diagram_snapshot(project, diagram):
    """Keep last 20 diagram snapshots in idea-diagram-history.json."""
    with project_guard.locked(project):             # read the list, add one, write it: one step
        return _save_diagram_snapshot(project, diagram)


def _save_diagram_snapshot(project, diagram):
    path = diagram_history_path(project)
    history = []
    if path.is_file():
        try:
            history = json.loads(safeio.read_text(path))
            if not isinstance(history, list):
                history = []
        except Exception:
            history = []
    history.append({"ts": now_ms(), "diagram": copy.deepcopy(diagram)})
    history = history[-20:]
    safeio.atomic_write_text(path, json.dumps(history, ensure_ascii=False, indent=2))
    return history


def undo_diagram(project):
    """Restore the previous snapshot from idea-diagram-history.json."""
    with project_guard.locked(project):             # read the history, pop, write: one step, like save_diagram_snapshot
        return _undo_diagram(project)


def _undo_diagram(project):
    path = diagram_history_path(project)
    if not path.is_file():
        raise ValueError("no undo history")
    try:
        history = json.loads(safeio.read_text(path))
        if not isinstance(history, list) or not history:
            raise ValueError("no undo history")
    except Exception as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError("no undo history")

    last = history.pop()
    safeio.atomic_write_text(path, json.dumps(history, ensure_ascii=False, indent=2))
    idea = load_idea_working(project)
    valid_diag = validate_diagram(last.get("diagram", {}))
    idea["diagram"] = valid_diag
    save_idea_draft(project, idea)
    return valid_diag


def _auto_layout(shapes, connectors, frames, report=None):
    """Columns by link depth: sources on the left, the hub in the middle, what it drives on the right.
    Moves the shapes and frames in place; returns the ids it moved.

    The arrangement is checked as a post-condition with the same router the browser draws with
    (diagram_route.route_problems: no link through a non-endpoint block, no two links on one line, no label on a
    block). Several arrangements are tried (insertion order, then barycenter order inside each column, then wider
    gaps) and the first clean one is kept; when none is clean the least bad one is kept and its problems are
    appended to `report` (a list) so the caller can tell the agent, never silently."""
    touched = set()
    frame_members = {}
    for f in frames:
        f_mems = []
        fx, fy, fw, fh = f["x"], f["y"], f["w"], f["h"]
        for s in shapes:
            cx = s["x"] + s["w"] / 2
            cy = s["y"] + s["h"] / 2
            if fx <= cx <= fx + fw and fy <= cy <= fy + fh:
                f_mems.append(s["id"])
        frame_members[f["id"]] = f_mems

    adj = defaultdict(list)
    radj = defaultdict(list)
    in_deg = {s["id"]: 0 for s in shapes}
    for c in connectors:
        f_id = c["from"]["shape"] if isinstance(c["from"], dict) else c["from"]
        t_id = c["to"]["shape"] if isinstance(c["to"], dict) else c["to"]
        if f_id in in_deg and t_id in in_deg and f_id != t_id:
            adj[f_id].append(t_id)
            radj[t_id].append(f_id)
            in_deg[t_id] += 1

    # longest path from a source, in topological order (a link added late must still push its target right);
    # a cycle is broken at the first block not yet placed
    ranks = {s["id"]: 0 for s in shapes}
    left = dict(in_deg)
    ready = [sid for sid, d in in_deg.items() if d == 0]
    done = set()
    while len(done) < len(shapes):
        if not ready:
            ready = [next(s["id"] for s in shapes if s["id"] not in done)]
        u = ready.pop(0)
        if u in done:
            continue
        done.add(u)
        for v in adj[u]:
            if v in done:
                continue
            ranks[v] = max(ranks[v], ranks[u] + 1)
            left[v] -= 1
            if left[v] <= 0:
                ready.append(v)

    by_rank = defaultdict(list)
    for s in shapes:
        by_rank[ranks[s["id"]]].append(s)

    start_x = 80.0
    start_y = 80.0
    # room for the widest link label between two columns (the label sits on the link, not on a block)
    label_w = max((diagram_route.label_width(c["label"]) for c in connectors if c.get("label")), default=0.0)
    base_gap_x = min(max(80.0, label_w + 40.0), 220.0)

    def arrange(bary, gap_x, gap_y):
        pos, row_of = {}, {}
        x = start_x
        for r in sorted(by_rank.keys()):
            group = list(by_rank[r])
            if bary:
                orig = {s["id"]: i for i, s in enumerate(group)}

                def key(s, orig=orig):
                    nb = [row_of[n] for n in radj[s["id"]] if n in row_of]
                    return sum(nb) / len(nb) if nb else orig[s["id"]]
                group.sort(key=key)
            for i, s in enumerate(group):
                pos[s["id"]] = (x, start_y + i * (s["h"] + gap_y))
                row_of[s["id"]] = i
            x += max(s["w"] for s in group) + gap_x
        return pos

    variants = [(False, base_gap_x, 56.0), (True, base_gap_x, 56.0),
                (True, base_gap_x + 60.0, 80.0), (False, base_gap_x + 60.0, 80.0)]
    best = None
    for bary, gx, gy in variants:
        pos = arrange(bary, gx, gy)
        for s in shapes:
            s["x"], s["y"] = pos[s["id"]]
        problems = diagram_route.route_problems(shapes, connectors)
        if best is None or len(problems) < len(best[1]):
            best = (pos, problems)
        if not problems:
            break
    for s in shapes:
        s["x"], s["y"] = best[0][s["id"]]
        touched.add(s["id"])
    if best[1] and report is not None:
        report.extend(best[1])

    for f in frames:
        mems = [s for s in shapes if s["id"] in frame_members.get(f["id"], [])]
        if mems:
            pad = 24.0
            f["x"] = min(s["x"] for s in mems) - pad
            f["y"] = min(s["y"] for s in mems) - pad
            f["w"] = (max(s["x"] + s["w"] for s in mems) - min(s["x"] for s in mems)) + 2 * pad
            f["h"] = (max(s["y"] + s["h"] for s in mems) - min(s["y"] for s in mems)) + 2 * pad
            touched.add(f["id"])
    return touched


def _hidden_links(shapes, connectors):
    """Links drawn straight through another block: every block in one row with a hub in it shows a hub as
    a chain (MCU - sensor - buzzer), though each one is wired to the MCU. Both Sonnet and Flash drew that."""
    box = {sh["id"]: sh for sh in shapes}
    for c in connectors:
        ends = [c[k]["shape"] if isinstance(c[k], dict) else c[k] for k in ("from", "to")]
        if not all(e in box for e in ends):
            continue
        a, b = (box[e] for e in ends)
        ya, yb = a["y"] + a["h"] / 2, b["y"] + b["h"] / 2
        if abs(ya - yb) > min(a["h"], b["h"]) / 2:
            continue
        lo, hi = sorted((a["x"] + a["w"] / 2, b["x"] + b["w"] / 2))
        for o in shapes:
            if o is a or o is b:
                continue
            if lo < o["x"] + o["w"] / 2 < hi and o["y"] <= (ya + yb) / 2 <= o["y"] + o["h"]:
                return True
    return False


def apply_diagram_edit(project, ops):
    """Apply a batch of diagram edit operations directly.
    Cap 100 ops. Validated with validate_diagram; any invalid op raises and leaves diagram unchanged.
    Before applying, keeps a snapshot in idea-diagram-history.json.
    """
    if not isinstance(ops, list):
        raise ValueError("ops must be a list")
    if len(ops) > 100:
        raise ValueError("too many ops (max 100)")

    idea = load_idea_working(project)
    cur_diag = idea.get("diagram", {"shapes": [], "connectors": [], "frames": []})
    shapes = [copy.deepcopy(s) for s in cur_diag.get("shapes", [])]
    connectors = [copy.deepcopy(c) for c in cur_diag.get("connectors", [])]
    frames = [copy.deepcopy(f) for f in cur_diag.get("frames", [])]

    touched_ids = set()
    layout_problems = []

    for op in ops:
        if not isinstance(op, dict):
            raise ValueError("op must be an object")
        op_name = op.get("op") or op.get("type")
        if not op_name:
            raise ValueError("op requires op or type field")
        # Sonnet wrote remove_connector; the verb is not worth refusing the whole edit over
        verb, _, noun = str(op_name).partition("_")
        verb = {"remove": "delete", "del": "delete", "edit": "update", "modify": "update", "move": "update",
                "create": "add", "new": "add"}.get(verb, verb)
        op_name = f"{verb}_{noun}" if noun else op_name
        # a model often escapes the line break twice: "Coin cell\\nCR2032" would show the backslash
        for part in (op, *(v for v in op.values() if isinstance(v, dict))):
            for k in ("text", "label"):
                if isinstance(part.get(k), str):
                    part[k] = part[k].replace("\\n", "\n")
        # a frame is addressed by its id like a shape: update_shape / delete_shape on a frame's id is the frame op (text is its title)
        if op_name in ("update_shape", "delete_shape") and op.get("id") \
                and not any(x["id"] == op["id"] for x in shapes) and any(f["id"] == op["id"] for f in frames):
            op_name = op_name.replace("_shape", "_frame")
            op = dict(op)
            if "title" not in op:
                for k in ("text", "label"):
                    if isinstance(op.get(k), str):
                        op["title"] = op[k]
                        break

        if op_name == "add_shape":
            sid = op.get("id")
            if sid:
                if not isinstance(sid, str) or not ID_RE.match(sid):
                    raise ValueError(f"invalid shape id: {sid!r}")
                if any(s["id"] == sid for s in shapes):
                    raise ValueError(f"shape {sid} already exists")
            else:
                idx = 1
                existing_sids = {s["id"] for s in shapes}
                while f"shape_{idx}" in existing_sids:
                    idx += 1
                sid = f"shape_{idx}"

            stype = op.get("type", "block")
            if stype not in VALID_SHAPE_TYPES:
                raise ValueError(f"unknown shape type: {stype!r}")

            w = float(op.get("w", 160.0))
            h = float(op.get("h", 68.0))
            if not math.isfinite(w) or not math.isfinite(h) or w <= 0 or h <= 0 or w > 20000 or h > 20000:
                raise ValueError("shape dimensions out of range")

            if "x" in op and "y" in op and op["x"] is not None and op["y"] is not None:
                x = float(op["x"])
                y = float(op["y"])
                if not math.isfinite(x) or not math.isfinite(y):
                    raise ValueError("shape coordinates must be finite")
            else:
                near_id = op.get("near")
                if not near_id:
                    for c in connectors:
                        f_sh = c.get("from", {}).get("shape") if isinstance(c.get("from"), dict) else c.get("from")
                        t_sh = c.get("to", {}).get("shape") if isinstance(c.get("to"), dict) else c.get("to")
                        if f_sh == sid and t_sh and any(s["id"] == t_sh for s in shapes):
                            near_id = t_sh
                            break
                        elif t_sh == sid and f_sh and any(s["id"] == f_sh for s in shapes):
                            near_id = f_sh
                            break
                rel_shape = next((s for s in shapes if s["id"] == near_id), None) if near_id else None
                if rel_shape:
                    cand_x = rel_shape["x"] + rel_shape["w"] + 40.0
                    cand_y = rel_shape["y"]
                elif shapes:
                    cand_x = max(s["x"] + s["w"] for s in shapes) + 40.0
                    cand_y = shapes[0]["y"]
                else:
                    cand_x = 100.0
                    cand_y = 100.0

                def overlaps(cx, cy, cw, ch):
                    for s in shapes:
                        if not (cx + cw <= s["x"] or cx >= s["x"] + s["w"] or cy + ch <= s["y"] or cy >= s["y"] + s["h"]):
                            return True
                    return False

                while overlaps(cand_x, cand_y, w, h):
                    cand_y += 80.0
                    if cand_y > 1000.0:
                        cand_x += 200.0
                        cand_y = 100.0
                x, y = cand_x, cand_y

            text = str(op.get("text", ""))
            if len(text) > 2000:
                raise ValueError("text must be <= 2000 chars")

            dom = _domain(op.get("domain"))
            dom_colors = DOMAIN_COLORS.get(dom, {"fill": "#ffffff", "stroke": "#1e293b"})

            fill = op.get("fill") or dom_colors["fill"]
            stroke = op.get("stroke") or dom_colors["stroke"]
            if not COLOR_RE.match(fill):
                raise ValueError(f"invalid fill: {fill!r}")
            if not COLOR_RE.match(stroke):
                raise ValueError(f"invalid stroke: {stroke!r}")

            stroke_style = op.get("strokeStyle", "solid")
            if stroke_style not in VALID_STROKE_STYLES:
                raise ValueError(f"invalid strokeStyle: {stroke_style!r}")

            stroke_width = float(op.get("strokeWidth", 2.0))
            if not math.isfinite(stroke_width) or stroke_width < 0 or stroke_width > 50:
                raise ValueError("invalid strokeWidth")

            font_size = op.get("fontSize", "M")
            if isinstance(font_size, (int, float)):
                if not math.isfinite(font_size) or font_size < 4 or font_size > 120:
                    raise ValueError("invalid fontSize")
            elif font_size not in VALID_FONT_SIZES:
                raise ValueError(f"invalid fontSize: {font_size}")

            bold = bool(op.get("bold", True))
            align = op.get("align", "center")
            if align not in VALID_ALIGN:
                raise ValueError(f"invalid align: {align}")

            z = float(op.get("z", len(shapes) + 1))
            locked = bool(op.get("locked", False))

            new_s = {
                "id": sid, "type": stype, "x": x, "y": y, "w": w, "h": h,
                "text": text, "fill": fill, "stroke": stroke, "strokeStyle": stroke_style,
                "strokeWidth": stroke_width, "fontSize": font_size, "bold": bold,
                "align": align, "z": z, "locked": locked,
            }
            if dom:
                new_s["domain"] = dom
            if "role" in op and isinstance(op["role"], str):
                new_s["role"] = op["role"][:200]
            shapes.append(new_s)
            touched_ids.add(sid)

        elif op_name == "update_shape":
            sid = op.get("id")
            if not sid:
                raise ValueError("update_shape requires id")
            shape = next((s for s in shapes if s["id"] == sid), None)
            if not shape:
                raise ValueError(f"shape {sid} not found")

            if "type" in op:
                if op["type"] not in VALID_SHAPE_TYPES:
                    raise ValueError(f"unknown shape type: {op['type']!r}")
                shape["type"] = op["type"]
            for num_f in ("x", "y", "w", "h"):
                if num_f in op:
                    v = float(op[num_f])
                    if not math.isfinite(v):
                        raise ValueError(f"field {num_f} must be finite")
                    if num_f in ("w", "h") and (v <= 0 or v > 20000):
                        raise ValueError(f"field {num_f} out of range")
                    shape[num_f] = v
            if "text" in op:
                t = str(op["text"])
                if len(t) > 2000:
                    raise ValueError("text <= 2000 chars")
                shape["text"] = t
            if "domain" in op:
                dom = _domain(op["domain"])
                shape["domain"] = dom
                if "fill" not in op and dom in DOMAIN_COLORS:
                    shape["fill"] = DOMAIN_COLORS[dom]["fill"]
                if "stroke" not in op and dom in DOMAIN_COLORS:
                    shape["stroke"] = DOMAIN_COLORS[dom]["stroke"]
            if "fill" in op:
                if not COLOR_RE.match(op["fill"]):
                    raise ValueError("invalid fill")
                shape["fill"] = op["fill"]
            if "stroke" in op:
                if not COLOR_RE.match(op["stroke"]):
                    raise ValueError("invalid stroke")
                shape["stroke"] = op["stroke"]
            if "strokeStyle" in op:
                if op["strokeStyle"] not in VALID_STROKE_STYLES:
                    raise ValueError("invalid strokeStyle")
                shape["strokeStyle"] = op["strokeStyle"]
            if "strokeWidth" in op:
                sw = float(op["strokeWidth"])
                if not math.isfinite(sw) or sw < 0 or sw > 50:
                    raise ValueError("invalid strokeWidth")
                shape["strokeWidth"] = sw
            if "fontSize" in op:
                fs = op["fontSize"]
                if isinstance(fs, (int, float)):
                    if not math.isfinite(fs) or fs < 4 or fs > 120:
                        raise ValueError("invalid fontSize")
                elif fs not in VALID_FONT_SIZES:
                    raise ValueError("invalid fontSize")
                shape["fontSize"] = fs
            if "bold" in op:
                shape["bold"] = bool(op["bold"])
            if "align" in op:
                if op["align"] not in VALID_ALIGN:
                    raise ValueError("invalid align")
                shape["align"] = op["align"]
            if "z" in op:
                z = float(op["z"])
                if not math.isfinite(z):
                    raise ValueError("z must be finite")
                shape["z"] = z
            if "locked" in op:
                shape["locked"] = bool(op["locked"])
            if "role" in op:
                shape["role"] = str(op["role"])[:200]
            touched_ids.add(sid)

        elif op_name == "delete_shape":
            sid = op.get("id")
            if not sid:
                raise ValueError("delete_shape requires id")
            if not any(s["id"] == sid for s in shapes):
                raise ValueError(f"shape {sid} not found")
            shapes = [s for s in shapes if s["id"] != sid]
            connectors = [c for c in connectors if not (
                (isinstance(c.get("from"), dict) and c["from"].get("shape") == sid) or
                (isinstance(c.get("to"), dict) and c["to"].get("shape") == sid) or
                c.get("from") == sid or c.get("to") == sid
            )]
            touched_ids.add(sid)

        elif op_name == "add_connector":
            cid = op.get("id")
            if cid:
                if not isinstance(cid, str) or not ID_RE.match(cid):
                    raise ValueError(f"invalid connector id: {cid!r}")
                if any(c["id"] == cid for c in connectors):
                    raise ValueError(f"connector {cid} already exists")
            else:
                idx = 1
                existing_cids = {c["id"] for c in connectors}
                while f"conn_{idx}" in existing_cids:
                    idx += 1
                cid = f"conn_{idx}"

            def parse_ep(raw, def_side, name):
                if isinstance(raw, dict):
                    if "shape" in raw:
                        sh = raw["shape"]
                        if not any(s["id"] == sh for s in shapes):
                            raise ValueError(f"connector {cid} {name} shape {sh!r} not found")
                        if "point" in raw:
                            if raw["point"] not in VALID_ENDPOINT_POINTS:
                                raise ValueError(f"invalid point: {raw['point']!r}")
                            return {"shape": sh, "point": raw["point"]}
                        side = raw.get("side", def_side)
                        if side not in VALID_ENDPOINT_SIDES:
                            raise ValueError(f"invalid side: {side}")
                        return {"shape": sh, "side": side}
                    elif "x" in raw and "y" in raw:
                        x, y = float(raw["x"]), float(raw["y"])
                        if not math.isfinite(x) or not math.isfinite(y):
                            raise ValueError(f"connector {cid} {name} coordinates must be finite")
                        return {"x": x, "y": y}
                    raise ValueError(f"connector {cid} {name} must have shape or coordinates")
                elif isinstance(raw, str):
                    if not any(s["id"] == raw for s in shapes):
                        raise ValueError(f"connector {cid} {name} shape {raw!r} not found")
                    side = op.get(f"{name}_side", def_side)
                    if side not in VALID_ENDPOINT_SIDES:
                        side = def_side
                    return {"shape": raw, "side": side}
                raise ValueError(f"connector {cid} {name} required")

            ep_f_raw = op.get("from") or op.get("from_id") or op.get("source")
            ep_t_raw = op.get("to") or op.get("to_id") or op.get("target")
            ep_f = parse_ep(ep_f_raw, "right", "from")
            ep_t = parse_ep(ep_t_raw, "left", "to")

            label = str(op.get("label", ""))[:500]
            style = op.get("style", "solid")
            if style not in VALID_STROKE_STYLES:
                raise ValueError(f"invalid style: {style}")
            arrows = op.get("arrows", "end")
            if arrows not in VALID_CONNECT_ARROWS:
                raise ValueError(f"invalid arrows: {arrows}")
            route = op.get("route", "elbow")
            if route not in VALID_CONNECT_ROUTES:
                raise ValueError(f"invalid route: {route}")
            stroke = op.get("stroke", "#dc2626" if "safety" in label.lower() else "#64748b")
            if not COLOR_RE.match(stroke):
                raise ValueError(f"invalid stroke: {stroke}")

            connectors.append({
                "id": cid, "from": ep_f, "to": ep_t, "label": label,
                "stroke": stroke, "style": style, "arrows": arrows, "route": route,
            })
            touched_ids.add(cid)
            if "shape" in ep_f:
                touched_ids.add(ep_f["shape"])
            if "shape" in ep_t:
                touched_ids.add(ep_t["shape"])

        elif op_name == "update_connector":
            cid = op.get("id")
            if not cid:
                raise ValueError("update_connector requires id")
            conn = next((c for c in connectors if c["id"] == cid), None)
            if not conn:
                raise ValueError(f"connector {cid} not found")
            if "from" in op:
                conn["from"] = parse_ep(op["from"], "right", "from")
            if "to" in op:
                conn["to"] = parse_ep(op["to"], "left", "to")
            if "label" in op:
                conn["label"] = str(op["label"])[:500]
            if "style" in op:
                if op["style"] not in VALID_STROKE_STYLES:
                    raise ValueError("invalid style")
                conn["style"] = op["style"]
            if "arrows" in op:
                if op["arrows"] not in VALID_CONNECT_ARROWS:
                    raise ValueError("invalid arrows")
                conn["arrows"] = op["arrows"]
            if "route" in op:
                if op["route"] not in VALID_CONNECT_ROUTES:
                    raise ValueError("invalid route")
                conn["route"] = op["route"]
            if "stroke" in op:
                if not COLOR_RE.match(op["stroke"]):
                    raise ValueError("invalid stroke")
                conn["stroke"] = op["stroke"]
            touched_ids.add(cid)

        elif op_name == "delete_connector":
            cid = op.get("id")
            if not cid:
                raise ValueError("delete_connector requires id")
            if not any(c["id"] == cid for c in connectors):
                raise ValueError(f"connector {cid} not found")
            connectors = [c for c in connectors if c["id"] != cid]
            touched_ids.add(cid)

        elif op_name == "add_frame":
            fid = op.get("id")
            if fid:
                if not isinstance(fid, str) or not ID_RE.match(fid):
                    raise ValueError(f"invalid frame id: {fid!r}")
                if any(f["id"] == fid for f in frames):
                    raise ValueError(f"frame {fid} already exists")
            else:
                idx = 1
                existing_fids = {f["id"] for f in frames}
                while f"frame_{idx}" in existing_fids:
                    idx += 1
                fid = f"frame_{idx}"

            title = str(op.get("title", ""))[:500]
            stroke = op.get("stroke", "#94a3b8")
            if not COLOR_RE.match(stroke):
                raise ValueError("invalid stroke")

            if "around" in op:
                around = op["around"]
                if not isinstance(around, list) or not around:
                    raise ValueError("around must be a non-empty list of shape ids")
                for sh_id in around:
                    if not any(s["id"] == sh_id for s in shapes):
                        raise ValueError(f"frame {fid} around shape {sh_id!r} not found")
                member_shapes = [s for s in shapes if s["id"] in around]
                pad = float(op.get("padding", 24.0))
                min_x = min(s["x"] for s in member_shapes)
                min_y = min(s["y"] for s in member_shapes)
                max_x = max(s["x"] + s["w"] for s in member_shapes)
                max_y = max(s["y"] + s["h"] for s in member_shapes)
                x = min_x - pad
                y = min_y - pad
                w = (max_x - min_x) + 2 * pad
                h = (max_y - min_y) + 2 * pad
            else:
                x = float(op.get("x", 50.0))
                y = float(op.get("y", 50.0))
                w = float(op.get("w", 400.0))
                h = float(op.get("h", 300.0))
                if not math.isfinite(x) or not math.isfinite(y) or not math.isfinite(w) or not math.isfinite(h) or w < 0 or h < 0:
                    raise ValueError("frame coordinates/dimensions out of range")

            frames.append({
                "id": fid, "x": x, "y": y, "w": w, "h": h,
                "title": title, "stroke": stroke,
            })
            touched_ids.add(fid)

        elif op_name == "update_frame":
            fid = op.get("id")
            if not fid:
                raise ValueError("update_frame requires id")
            frame = next((f for f in frames if f["id"] == fid), None)
            if not frame:
                raise ValueError(f"frame {fid} not found")
            if "around" in op:
                around = op["around"]
                if not isinstance(around, list) or not around:
                    raise ValueError("around must be a non-empty list of shape ids")
                for sh_id in around:
                    if not any(s["id"] == sh_id for s in shapes):
                        raise ValueError(f"frame {fid} around shape {sh_id!r} not found")
                member_shapes = [s for s in shapes if s["id"] in around]
                pad = float(op.get("padding", 24.0))
                min_x = min(s["x"] for s in member_shapes)
                min_y = min(s["y"] for s in member_shapes)
                max_x = max(s["x"] + s["w"] for s in member_shapes)
                max_y = max(s["y"] + s["h"] for s in member_shapes)
                frame["x"] = min_x - pad
                frame["y"] = min_y - pad
                frame["w"] = (max_x - min_x) + 2 * pad
                frame["h"] = (max_y - min_y) + 2 * pad
            else:
                for num_f in ("x", "y", "w", "h"):
                    if num_f in op:
                        v = float(op[num_f])
                        if not math.isfinite(v) or (num_f in ("w", "h") and v < 0):
                            raise ValueError(f"frame {num_f} invalid")
                        frame[num_f] = v
            if "title" in op:
                frame["title"] = str(op["title"])[:500]
            if "stroke" in op:
                if not COLOR_RE.match(op["stroke"]):
                    raise ValueError("invalid stroke")
                frame["stroke"] = op["stroke"]
            touched_ids.add(fid)

        elif op_name == "delete_frame":
            fid = op.get("id")
            if not fid:
                raise ValueError("delete_frame requires id")
            if not any(f["id"] == fid for f in frames):
                raise ValueError(f"frame {fid} not found")
            frames = [f for f in frames if f["id"] != fid]
            touched_ids.add(fid)

        elif op_name == "auto_layout":
            touched_ids |= _auto_layout(shapes, connectors, frames, layout_problems)
        else:
            raise ValueError(f"unknown op: {op_name} (ops: add_, update_, delete_ + shape, connector or frame; auto_layout)")

    # the agent's own new blocks are laid out again when a link would pass through another block; a block the
    # student placed is never moved by this
    added = {op.get("id") for op in ops if isinstance(op, dict) and (op.get("op") or op.get("type")) == "add_shape"}
    if added and not any(o.get("op") == "auto_layout" for o in ops if isinstance(o, dict))             and all(sh["id"] in added for sh in shapes)             and (_hidden_links(shapes, connectors) or diagram_route.route_problems(shapes, connectors)):
        touched_ids |= _auto_layout(shapes, connectors, frames, layout_problems)

    valid_diag = validate_diagram({"shapes": shapes, "connectors": connectors, "frames": frames})
    save_diagram_snapshot(project, cur_diag)
    idea["diagram"] = valid_diag
    save_idea_draft(project, idea)
    res = {"ok": True, "diagram": valid_diag, "touched": list(touched_ids)}
    if layout_problems:
        res["layout_warning"] = "layout could not be made clean: " + "; ".join(layout_problems[:4])
    return res


# ---------------------------------------------------------------- netlist

def netlist_dir(project):
    return pdir(project) / "netlist"


def sheet_ids(project):
    d = netlist_dir(project)
    return sorted(f.stem for f in d.glob("*.json")) if d.exists() else []


def load_sheet(project, sheet):
    path = netlist_dir(project) / f"{workspace.safe_name(sheet)}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(safeio.read_text(path))
    except ValueError:
        return {}


def check_sheet(sheet, bom_refs, pending_refs=()):
    """(errors, warnings) for one sheet. Never block, verify later: only a sheet that cannot be drawn at all is an
    error (not a dict, no parts list, a part without ref or pins, a duplicate ref). A ref not in the BOM yet, a pin
    without a net and an undefined section are warnings: the sheet is still written and shows the gap."""
    errors, warnings = [], []
    if not isinstance(sheet, dict) or not isinstance(sheet.get("parts"), list):
        return ["a sheet needs a 'parts' list"], warnings
    sections = {s.get("id") for s in sheet.get("sections", []) if isinstance(s, dict)}
    seen = set()
    for part in sheet["parts"]:
        if not isinstance(part, dict):
            errors.append("a part is not an object")
            continue
        ref = part.get("ref")
        if not ref:
            errors.append("a part has no ref")
            continue
        if ref in seen:
            errors.append(f"{ref}: appears twice")
        seen.add(ref)
        pins = part.get("pins")
        if not isinstance(pins, list) or not pins:
            errors.append(f"{ref}: no pins")
            pins = []
        elif not all(isinstance(pin, dict) for pin in pins):
            errors.append(f"{ref}: a pin is not an object")
            pins = []
        if ref not in bom_refs:
            warnings.append(f"{ref}: waits for approval" if ref in pending_refs else f"{ref}: not in the BOM yet")
        if sections and part.get("section") not in sections:
            warnings.append(f"{ref}: section {part.get('section')!r} is not defined (drawn in the first section)")
        for pin in pins:
            if not (pin.get("net") or "").strip():
                warnings.append(f"{ref}.{pin.get('name') or pin.get('num')}: open pin (no net yet)")
    return errors, warnings


def validate_sheet(sheet, bom_refs):
    """Every problem with one sheet, errors first then warnings (list of strings; empty = fine)."""
    errors, warnings = check_sheet(sheet, bom_refs)
    return errors + warnings


def pending_bom_refs(project):
    """Refs a pending BOM proposal would add: those parts may be drawn before the student approves."""
    refs = set()
    for p in proposals(project):
        if p.get("kind") == "bom" and p.get("status") == "pending":
            ch = p.get("changes") or {}
            refs.update(ch.get("refs") or ([p["line"]] if re.fullmatch(r"[A-Za-z]+\d+", p.get("line") or "") else []))
    return refs


def bom_status_of(ref, bom_refs, pending_refs):
    """'' (in the BOM), 'pending' (a proposal waits for the student) or 'missing'. Always computed from the current
    BOM and proposals, so approving or rejecting a proposal changes it with nothing to refresh."""
    return "" if ref in bom_refs else "pending" if ref in pending_refs else "missing"


def mark_bom_status(project, parts):
    bom_refs = {r for l in bom_lines(project) for r in l.get("refs") or []}
    pending = pending_bom_refs(project)
    out = []
    for part in parts:
        part = dict(part)
        st = bom_status_of(part.get("ref"), bom_refs, pending)
        if st:
            part["bom_status"] = st
        else:
            part.pop("bom_status", None)
        out.append(part)
    return out


def _ref_sort(refs):
    return sorted(refs, key=lambda r: (re.sub(r"\d+$", "", r), int(m.group(0)) if (m := re.search(r"\d+$", r)) else 0, r))


def bom_design_count(project):
    """The BOM's part count against the parts of the design (the schematic netlist sheets the server holds), by designator.
    None when either side is unknown (no netlist parts, no BOM lines, or a BOM line without references: its parts cannot be counted)
    or when they agree. Otherwise {bom_parts, design_parts, only_in_design, only_in_bom, message}: never a guess, never a false warning."""
    lines = bom_lines(project)
    design = set()
    for sh in sheet_ids(project):
        for part in load_sheet(project, sh).get("parts", []) or []:
            if isinstance(part, dict) and part.get("ref"):
                design.add(str(part["ref"]))
    if not lines or not design or any(not l.get("refs") for l in lines):
        return None
    bom = {str(r) for l in lines for r in l["refs"]}
    n_bom = sum(len(l["refs"]) for l in lines)           # a ref held by two lines counts twice, like the part count of the BOM header
    only_design, only_bom = _ref_sort(design - bom), _ref_sort(bom - design)
    if n_bom == len(design) and not only_design and not only_bom:
        return None
    def _verb(refs, where, other):
        return f"{', '.join(refs[:8])}{' and ' + str(len(refs) - 8) + ' more' if len(refs) > 8 else ''} {'is' if len(refs) == 1 else 'are'} in the {where} but not in the {other}"
    said = [_verb(only_design, "schematic", "BOM")] if only_design else []
    if only_bom:
        said.append(_verb(only_bom, "BOM", "schematic"))
    if not said:
        said.append("A designator is listed more than once in the BOM")
    # the difference first and short (the notice's words); the counts, and what the BOM count includes, are the detail under it
    return {"bom_parts": n_bom, "design_parts": len(design), "only_in_design": only_design, "only_in_bom": only_bom,
            "message": "; ".join(said),
            "detail": f"The BOM lists {n_bom} designators (DNP and test points included), the schematic {len(design)}."}


def sheet_gaps(project):
    """What a partial sheet still lacks: open pins and parts not in the BOM (or waiting for approval)."""
    open_pins, parts = [], []
    for sh in sheet_ids(project):
        marked = mark_bom_status(project, load_sheet(project, sh).get("parts", []))
        for part in marked:
            if part.get("bom_status"):
                parts.append({"sheet": sh, "ref": part["ref"], "status": part["bom_status"]})
            for pin in part.get("pins", []):
                if not (pin.get("net") or "").strip():
                    open_pins.append({"sheet": sh, "ref": part["ref"], "pin": pin.get("name") or pin.get("num") or ""})
    return {"open_pins": open_pins, "parts": parts}


def write_sheet(project, sheet_id, sheet):
    """Write a sheet, partial or not. Refuses only a sheet that cannot be drawn; the rest comes back as warnings."""
    refs = set()
    for l in bom_lines(project):
        refs.update(l.get("refs") or [])
    errors, warnings = check_sheet(sheet, refs, pending_bom_refs(project))
    if errors:
        return {"ok": False, "errors": errors}
    sheet = {**sheet, "id": workspace.safe_name(sheet_id)}
    parts = []
    for part in sheet["parts"]:
        part = dict(part)
        part["pins"] = [{**pin, "net": (pin.get("net") or "").strip()} for pin in part["pins"]]
        parts.append(part)
    before = {p.get("ref"): p.get("pins") for p in load_sheet(project, sheet["id"]).get("parts", [])}
    sheet["parts"] = mark_bom_status(project, _mark_pins_source(project, parts))
    guess = [p["ref"] for p in sheet["parts"] if p.get("pins_source") == "agent" and before.get(p["ref"]) != p["pins"]]
    if guess:       # ledger 20: a pinout nobody checked against a datasheet is drawn; it is never a silent fact
        guess_said = _unchecked_pins_warnings(project, sheet, guess)
        warnings = warnings + guess_said
    d = netlist_dir(project)
    d.mkdir(parents=True, exist_ok=True)
    if not (d / f"{sheet['id']}.json").exists():
        _drop_sheet_doc(project, sheet["id"])       # a new sheet with the id of a removed one: the old sheet's file is not its own
    _write_text(d / f"{sheet['id']}.json", json.dumps(sheet, ensure_ascii=False, indent=2))
    return {"ok": True, "sheet": sheet["id"], "warnings": warnings, **({"guess": guess, "guess_said": guess_said} if guess else {})}


def _restate_guess(project, res, sheet):
    """The unchecked-pins warnings of a write, said again from the marks the sheet carries after the pin checks ran."""
    guess, said = res.pop("guess", None), res.pop("guess_said", None) or []
    if not guess:
        return
    still = [p["ref"] for p in sheet.get("parts", []) if p.get("pins_source") == "agent" and p.get("ref") in guess]
    res["warnings"] = [w for w in res.get("warnings", []) if w not in said] + (_unchecked_pins_warnings(project, sheet, still) if still else [])


# ---------------------------------------------------------------- unverified pins
# Verify later, don't block now: the agent places an IC from the well-known pinout of its MPN/package and the
# part is marked pins_source "agent" until a datasheet is dropped in and verify_part passes (or the student accepts
# it as is). Generic parts never need a datasheet. The only gate is the Final checks list.

SIMPLE_PREFIXES = ("R", "C", "L", "D", "LED", "FB", "Y", "X", "XTAL", "J", "P", "H", "TP", "SW", "F", "FID", "MH")


def is_simple_ref(ref):
    """Passives and simple parts (R, C, L, LED, diode, ferrite, crystal, connector, test point): no datasheet needed."""
    prefix = re.match(r"[A-Za-z]+", ref or "")
    return bool(prefix) and prefix.group(0).upper() in SIMPLE_PREFIXES


POLARISED_PREFIXES = ("D", "LED")           # two-pin parts whose pin 1/2 is not interchangeable
CONNECTOR_PREFIXES = ("J", "P")             # pins are named by the agent unless a datasheet is linked
_POLARITY = {"A": "A", "ANODE": "A", "+": "A", "K": "K", "C": "K", "CATHODE": "K", "-": "K"}


def _prefix_of(ref):
    m = re.match(r"[A-Za-z]+", ref or "")
    return m.group(0).upper() if m else ""


def _polarity_note(project, line):
    """Precise wording for an unaccepted diode/LED line: whether its A/K pins agree with a library symbol's pin names, and
    the linked datasheet to compare with (text matching cannot read a polarity mark, so the student accepts)."""
    ref = (line.get("refs") or [""])[0]
    base = f"{ref}: polarity (anode/cathode) was not verified against a datasheet"
    if line.get("datasheet"):          # linked, but text matching cannot read a polarity mark: the student compares
        base = f"{ref}: polarity (anode/cathode) is checked by eye: compare the pins with {line['datasheet']} and accept"
    if not project:
        return base
    try:
        import partlib
        sym = (library_manifest(project).get(line["key"]) or {}).get("symbol")
        spec = partlib._spec_symbols(partlib.library_dir(project) / "build" / "symbols_spec.txt").get(sym) if sym else None
        part = next((p for sh in sheet_ids(project) for p in load_sheet(project, sh).get("parts", []) if p.get("ref") == ref), None)
    except (OSError, KeyError, ValueError, ImportError):
        return base
    if not spec or not part:
        return base
    lib = {str(p["num"]): _POLARITY.get(str(p["name"]).strip().upper()) for p in spec["pins"]}
    net = {str(p.get("num", p.get("number", ""))): _POLARITY.get(str(p.get("name") or "").strip().upper()) for p in part.get("pins", [])}
    if set(lib.values()) == {"A", "K"} and net and all(net[n] and net[n] == lib.get(n) for n in net) and set(net.values()) == {"A", "K"}:
        if line.get("datasheet"):
            return f"{ref}: pins A/K match the library symbol {sym}; compare the polarity with {line['datasheet']} and accept"
        return f"{ref}: pins A/K match the library symbol {sym}, but no datasheet confirms the polarity"
    return base


MODEL_CHECK = True            # the library-model pin check (pin_model.py); False asks about every diode / LED / connector as before (the audit's "before")


def _model_verdict(project, line):
    """pin_model.check for a diode / LED / connector line of a project, or None (switched off, no project, anything unreadable)."""
    if not (MODEL_CHECK and project and line.get("key")):
        return None
    try:
        import pin_model
        return pin_model.check(project, line)
    except (OSError, KeyError, ValueError, ImportError):
        return None


def pins_basis(project, line, entry, status):
    """What a "verified" pin state stands on: "datasheet" (pin-table pass), "agent_read" (the agent looked at the datasheet's pages,
    part_card.py), "library_model" (pin_model), "" when it is not verified."""
    if status != "verified":
        return ""
    note = _agent_note(project, line, entry)
    if note and note["verdict"] == "match" and not (passed_by_table(entry) and entry.get("checked_pins") in (None, sheet_pins_digest(project, line))
                                                    and pins_evidence(project, line, entry)[0]):
        return "agent_read"
    return "datasheet" if passed_by_table(entry) or not all(is_simple_ref(r) for r in line.get("refs") or [""]) else "library_model"


def _decision_view(project, line, entry):
    """The standing pin decision as the BOM line carries it (basis, when, why, evidence): what "Accepted risk" shows."""
    import pin_decisions
    dec = pin_decisions.state(project, line, entry)[0]
    if not dec:
        return None
    # can_cite is read by the UI only for a decision that is not a datasheet page: it is not worked out for the others
    return {**{k: dec.get(k) for k in ("basis", "ts", "reason", "evidence")},
            "can_cite": dec.get("basis") != "datasheet_page" and pin_decisions.can_cite(project, line)}


def pin_wired(pin):
    """A pin on a net that is not a no-connect spelling: the pins a pin decision is about (the same rule as pin_decisions.fingerprint)."""
    net = str(pin.get("net") or "").strip()
    return bool(net) and not pinnames.is_nc_net(net)


def wired_refs(project):
    """The designators with at least one wired pin on a sheet: a part with none has nothing to decide yet."""
    def build():
        return sorted({part.get("ref") for sh in sheet_ids(project) for part in load_sheet(project, sh).get("parts", [])
                       if any(pin_wired(p) for p in part.get("pins", []))})
    return set(memoised(("wired_refs", project), build))


def has_wired_pins(project, line):
    """True when any part of the BOM line has a wired pin on a sheet."""
    return bool(set(line.get("refs") or []) & wired_refs(project))


def pins_status(line, entry, project=None, wired=None, check_wired=True):
    """('', '') for a simple part or one not on a sheet yet; else ('verified'|'accepted'|'unverified'|'mismatch', issues).
    Simple parts (R, C, L ...) are '' too, except a connector (J, P) with no datasheet and a diode/LED (D, LED) whose
    polarity no datasheet confirms: those are 'unverified' (the Unverified list), with the reason in issues.
    "accepted" is the student's pin decision (scripts/pin_decisions.py) while it stands; one made against pins that have
    changed since is no decision: the part is unverified again and the reason says so.
    A part with no wired pin on any sheet (placed but not connected yet, or no pins drawn) is '' too: there is nothing to decide, so it
    is never asked about, never blocks, and no decision can be made about it; the moment a pin is wired it is asked like any other.
    `wired`: the designators with a wired pin, when the caller has them already (the BOM build); `check_wired=False` leaves the rule
    to the caller (the sheet marking, which has the parts being saved in hand while the disk still has the old ones)."""
    import pin_decisions
    if check_wired and project and line.get("refs") and not (set(line["refs"]) & (wired_refs(project) if wired is None else wired)):
        return _silent_pins(line, unwired=True)
    st, why = _status_without_agent(project, line, entry, pin_decisions)
    note = _agent_note(project, line, entry) if st in ("unverified", "mismatch", "not_checked", "verified") else None
    if not note or str((entry or {}).get("issues") or "").startswith("you marked pin"):
        return st, why
    ev = note["evidence"]
    if st == "verified" and not (_model_basis(line, entry) and note["verdict"] == "conflict"):
        return st, why                # the pin table itself says so, or the reading agrees with the library model
    if note["verdict"] == "match":    # against a conflict of the text check it takes two readings
        return ("verified", "") if st != "mismatch" or note.get("readings", 1) > 1 else (st, why)
    if note["verdict"] == "conflict":
        return "mismatch", f"the agent read {ev['doc']} twice: {note['issues']}"
    return (st, why) if st == "mismatch" else ("unverified", f"the agent read {ev['doc']}: {note['issues']}")


def _agent_note(project, line, entry):
    """The agent's reading of the datasheet while it still speaks of these pins and this file (part_card.standing), or None."""
    if not project or not (entry or {}).get("agent_read"):
        return None
    import part_card
    return part_card.standing(project, line, entry)


def _status_without_agent(project, line, entry, pin_decisions):
    acc, note = pin_decisions.state(project, line, entry)
    st, why = _pins_status(line, entry, project, bool(acc))
    if note and st in ("unverified", "mismatch"):
        why = f"{note}: {why}" if why else note
    if not st:
        return _silent_pins(line)
    if st == "verified" and project and passed_by_table(entry) and entry.get("checked_pins") not in (None, sheet_pins_digest(project, line)):
        return "unverified", "the pins on the sheet changed since they were checked against the datasheet: press Re-check datasheets"
    if st == "verified" and not _model_basis(line, entry):
        # green needs a read-back (A10/A11): the datasheet file as it is on disk now, the page, and every pin of the symbol compared
        ev, why_ev = pins_evidence(project, line, entry)
        if ev is None:
            return "unverified", why_ev
    return st, why


_PASSIVE_PREFIXES = ("R", "C", "L", "FB")
_NO_SIGNAL_PREFIXES = ("TP", "MH", "FID", "H")
_POLARISED_WORDS = re.compile(r"electrolytic|tantalum|polari[sz]ed|\bE-?cap\b", re.I)


def _silent_pins(line, unwired=False):
    """What used to be the empty status: never an empty string. 'not_applicable' only for an unpolarised two-terminal passive or a
    part with no signal pin (test point, fiducial, mounting hole); everything else is 'not_checked', with the reason."""
    refs = line.get("refs") or []
    prefixes = {_prefix_of(r) for r in refs}
    text = " ".join(str(line.get(k) or "") for k in ("value", "mpn", "description", "role", "footprint", "package"))
    if refs and prefixes <= set(_NO_SIGNAL_PREFIXES):
        return "not_applicable", ""
    if refs and prefixes <= set(_PASSIVE_PREFIXES) and not _POLARISED_WORDS.search(text):
        return "not_applicable", ""
    if not refs:
        return "not_checked", "this line has no designator, so no pins can be checked"
    if unwired:
        return "not_checked", "no pin of this part is wired on a sheet yet: its pins were not checked"
    if prefixes <= set(_PASSIVE_PREFIXES):
        return "not_checked", "a polarised part: its orientation was not checked against a datasheet"
    return "not_checked", "no datasheet pin check exists for this kind of part: confirm its pins yourself or accept them"


def _model_basis(line, entry):
    """True when a 'verified' stands on the library model only (pin_model), not on a datasheet pin table."""
    return all(is_simple_ref(r) for r in line.get("refs") or [""]) and not passed_by_table(entry)


def _datasheet_file(project, name):
    import sources
    return sources.document_path(project, name) if project and name else None


def pins_evidence(project, line, entry):
    """(record, why). The record {doc, sha256, page, pins_compared, symbol_pins, checked_at} that verify_part wrote with a pin-table
    pass, re-read against the datasheet as it is on disk NOW. None, with the reason, when it is missing (a check from before records
    existed), when the file changed or went missing since, or when fewer pins were compared than the symbol has."""
    rec = (entry or {}).get("pins_evidence")
    if not isinstance(rec, dict):
        return None, "checked before evidence records existed: press Re-check datasheets to verify the pins again"
    f = _datasheet_file(project, rec.get("doc"))
    if f is None:
        return None, f"the datasheet {rec.get('doc') or ''} the pins were checked against is no longer in the project: verify them again"
    import sources
    if sources.file_sha256(f) != rec.get("sha256"):
        return None, f"{rec.get('doc')} changed since the pins were checked against it: verify them again"
    n, sym = rec.get("pins_compared"), rec.get("symbol_pins")
    if not isinstance(rec.get("page"), int) or not isinstance(n, int) or n != sym or n < 1:
        if isinstance(n, int) and isinstance(sym, int) and n < sym:
            # checking again cannot change this: the other pins have no row in the datasheet's table (no-connect, not listed); the student decides
            return None, (f"{n} of {sym} pins matched a row of the datasheet's pin table; the other {sym - n} have no row to compare with "
                          "(a no-connect or unlisted pin), so checking again will not change it: look at them and accept the part, or fix the symbol")
        return None, "the evidence record is incomplete: press Re-check datasheets to write it again"
    return rec, ""


def _pins_status(line, entry, project, acc):
    """('', '') for a simple part or one not on a sheet yet; else ('verified'|'accepted'|'unverified'|'mismatch', issues).
    Simple parts (R, C, L ...) are '' too, except a connector (J, P) with no datasheet and a diode/LED (D, LED) whose
    polarity no datasheet confirms: those are 'unverified' (the Unverified list), with the reason in issues."""
    refs = line.get("refs") or []
    if not refs:
        return "", ""
    entry = entry or {}
    if all(is_simple_ref(r) for r in refs):
        kinds = {_prefix_of(r) for r in refs}
        conn, pol = kinds & set(CONNECTOR_PREFIXES), kinds & set(POLARISED_PREFIXES)
        if not (conn or pol):
            # a crystal, fuse, switch ... has no datasheet check (not_checked): the student's decision is the only way to settle it
            return ("accepted", "") if acc and _silent_pins(line)[0] == "not_checked" else ("", "")
        if passed_by_table(entry):
            return "verified", ""
        if entry.get("accepted") and entry.get("verify") == "pass":
            return "accepted", ""
        if acc:                      # the student's decision stands on no datasheet table: an accepted risk, never "verified"
            return "accepted", ""
        if entry.get("verify") == "mismatch":
            return "mismatch", entry.get("issues", "")
        chk = _model_verdict(project, line)          # a part whose sheet pins agree with its library model (pin_model.py) is not asked about
        if chk and chk["result"] == "agree":
            return "verified", ""
        if chk and chk["result"] == "disagree":
            return "mismatch", chk["reason"]
        if conn:
            if line.get("datasheet") and entry.get("verify") == "unchecked" and entry.get("issues"):
                return "unverified", _unchecked_reason(line, entry)
            if line.get("datasheet"):
                return "unverified", f"{refs[0]}: {line['datasheet']} is linked, but the pin numbers and names are not verified yet"
            return "unverified", f"{refs[0]}: no datasheet linked, the pin numbers and names were never verified"
        return "unverified", _polarity_note(project, line)
    if passed_by_table(entry):
        return "verified", ""
    if entry.get("verify") == "pass":            # a pass without the pin-table method (older text matching): not a verification
        if acc or entry.get("accepted"):
            return "accepted", ""
        return "unverified", "an earlier check passed this part by text matching; verify it again against the datasheet's pin table"
    if entry.get("verify") == "mismatch":
        return ("accepted" if acc else "mismatch"), entry.get("issues", "")
    if acc:
        return "accepted", ""
    if entry.get("verify") == "unchecked" and entry.get("issues"):
        if not line.get("datasheet") and str(entry["issues"]).startswith(NO_DATASHEET_HEAD):
            return "unverified", no_datasheet_reason(project, line)      # a stored sentence (detach; older projects) never outlives the facts
        return "unverified", _unchecked_reason(line, entry)
    if line.get("datasheet"):
        return "unverified", f"{line['datasheet']} is linked, but the pins are not checked against it yet: press Re-check datasheets"
    return "unverified", no_datasheet_reason(project, line)


NO_DATASHEET_HEAD = "no datasheet linked yet:"


def _no_datasheet(origin):
    return f"{NO_DATASHEET_HEAD} {origin_text(origin)}, until the datasheet is fetched and checked, or you confirm them"


def no_datasheet_reason(project, line):
    return _no_datasheet(pins_origin(project, line))


def origin_text(origin):
    """THE wording of where a part's unchecked pins come from (the DFM / BOM reason and the sheet-write warning both use it)."""
    if origin["kind"] == "symbol":
        return f"the pin numbers match the library symbol {origin['symbol']} (from {origin['from']}), which is not a datasheet check"
    return "the agent wrote the pins from the part's known pinout, not from a datasheet"


NO_DATASHEET = _no_datasheet({"kind": "agent"})          # the reason when nothing ties the pins to a library symbol


_ORIGINS = {}      # (project, line key, refs, mpn, lcsc) -> (signature of the files it was read from, origin): the BOM is read on every page view


def _origin_signature(project):
    import partlib
    lib = partlib.library_dir(project)
    paths = [lib / "manifest.json", lib / "build" / "symbols_spec.txt", *sorted(netlist_dir(project).glob("*.json"))]
    sig = []
    for f in paths:
        try:
            st = f.stat()
            sig.append((str(f), st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append((str(f), None, None))
    return tuple(sig)


def pins_origin(project, line, sheets=None):
    """{"kind": "symbol", "symbol", "from"} when every pin of every part of the BOM line agrees with a library symbol that the
    library build took from EasyEDA or a vendor (not generated from this netlist: that would be circular), made for this MPN and
    LCSC code (a field is compared only when both the line and the build have it: the build may have found the code in the stock
    check), and found in symbols_spec.txt; else {"kind": "agent"} (no library built yet, a symbol made from the agent's own pins, a
    stale symbol, pins that differ). `sheets` {sheet id: parts of that sheet} replaces the sheet on disk (a sheet being written).
    Kept until the manifest, the built symbols or a sheet file changes; never kept for a sheet being written."""
    if sheets is not None or not (project and line.get("key") and line.get("refs")):
        return _pins_origin(project, line, sheets)
    key = (project, line["key"], tuple(line["refs"]), line.get("mpn"), line.get("lcsc"))
    sig = _origin_signature(project)
    hit = _ORIGINS.get(key)
    if hit and hit[0] == sig:
        return dict(hit[1])
    res = _pins_origin(project, line, None)
    _ORIGINS[key] = (sig, res)
    return dict(res)


def _pins_origin(project, line, sheets):
    agent = {"kind": "agent"}
    if not (project and line.get("key") and line.get("refs")):
        return agent
    try:
        import partlib
        from altium import draw
        entry = library_manifest(project).get(line["key"]) or {}
        src = {"easyeda": "EasyEDA", "vendor": "the vendor"}.get(entry.get("source"))
        if not src or partlib.symbol_from_netlist(entry) or not entry.get("symbol"):
            return agent
        for f in ("mpn", "lcsc"):
            if entry.get(f) and line.get(f) and str(entry[f]).strip().upper() != str(line[f]).strip().upper():
                return agent
        spec = partlib._spec_symbols(partlib.library_dir(project) / "build" / "symbols_spec.txt").get(entry["symbol"])
        if not spec:
            return agent
        symbol = {**spec, "name": entry["symbol"], "pins": [{**q, "number": q["num"]} for q in spec["pins"]]}
        found = set()
        for sh in dict.fromkeys([*sheet_ids(project), *(sheets or {})]):
            for part in sheets[sh] if sheets and sh in sheets else load_sheet(project, sh).get("parts", []):
                if part.get("ref") in line["refs"]:
                    found.add(part["ref"])
                    if draw.pin_nets(part, symbol)[2] or _pins_differ(part, spec, draw.same_name):
                        return agent
        if found != set(line["refs"]):
            return agent
        return {"kind": "symbol", "symbol": entry["symbol"], "from": src}
    except (OSError, KeyError, ValueError, ImportError, TypeError):
        return agent


def _pins_differ(part, spec, same_name):
    """True when a pin of the sheet part has no number in the symbol, or carries a name the symbol does not give that number."""
    by_num = {str(q["num"]): q.get("name") for q in spec["pins"]}
    for p in part.get("pins", []):
        num = str(p.get("num", p.get("number", "")) or "").strip()
        name = str(p.get("name") or "").strip()
        if num not in by_num or (name and name != num and not same_name(name, by_num[num])):
            return True
    return False


def _unchecked_pins_warnings(project, sheet, refs):
    """One warning per way the pins of `refs` (parts of `sheet`, just written) are unchecked, said as the reason on the DFM page says it."""
    by_ref = {r: l for l in bom_lines(project) for r in l.get("refs") or []}
    groups = {}
    for r in refs:
        l = by_ref.get(r)
        origin = pins_origin(project, l, {sheet["id"]: sheet["parts"]}) if l else {"kind": "agent"}
        groups.setdefault(origin_text(origin), []).append(r)
    return [f"{names_list(rs, 8)}: {text}; check them against the datasheet page "
            "(DFM > Unverified parts > Confirm pins)" for text, rs in groups.items()]


def _unchecked_reason(line, entry):
    """Why a part whose datasheet check could not decide stays unverified: the check's own reason (library entry `issues`), said
    the same way on every page (DFM Unverified parts, the BOM tag, the datasheet-link toast)."""
    ds = line.get("datasheet")
    if entry["issues"] == NO_SHEET_PINS:      # said only of a part that is wired on a sheet by now: the old reason is not true any more
        return (f"{ds}: " if ds else "") + STALE_CHECK
    return (f"{ds} is linked, but its pins could not be checked against it: " if ds else "") + str(entry["issues"])


def _mark_pins_source(project, parts):
    lib = library_parts(project)
    by_ref = {}
    for l in bom_lines(project):
        for r in l.get("refs") or []:
            by_ref[r] = l
    out = []
    for part in parts:
        part = dict(part)
        ref = part.get("ref")
        if is_simple_ref(ref) and _prefix_of(ref) not in CONNECTOR_PREFIXES + POLARISED_PREFIXES:
            part.pop("pins_source", None)
        elif not any(pin_wired(p) for p in part.get("pins", [])):
            part.pop("pins_source", None)          # nothing wired, nothing to mark: the mark comes with the first wired pin
        else:
            ln = by_ref.get(ref)
            st = pins_status(ln, lib.get(ln["key"]), project, check_wired=False)[0] if ln else "unverified"
            if not st and ln:
                st = "verified"          # a connector / diode the checker passed without a decision: nothing to mark
            if st in ("verified", "accepted"):
                if st == "verified":
                    part["pins_source"] = "library" if pins_basis(project, ln, lib.get(ln["key"]), st) == "library_model" else "datasheet"
                else:               # the student's decision: "student_page" when they compared with a datasheet page, "student" on their word
                    dec = _decision_view(project, ln, lib.get(ln["key"]))
                    part["pins_source"] = "student_page" if (dec or {}).get("basis") == "datasheet_page" else "student"
            else:
                part["pins_source"] = "agent"
        out.append(part)
    return out


NO_SHEET_PINS = "no pins of this part on a sheet to check"      # verify_part's reason; events.skipped_reason reads it too
STALE_CHECK = "the pins were not checked against it since the sheet was written: press Re-check datasheets"


# ---------------------------------------------------------------- the pin note a drawn sheet carries

_NOTED_MARKS = ("agent", "student", "student_page")     # the marks altium.draw writes in a sheet's title note


def pin_note_marks(project, sid):
    """[[ref, mark]] of the sheet's parts that its drawn title note names, from the netlist as it is now."""
    return sorted([str(p.get("ref")), p["pins_source"]] for p in load_sheet(project, sid).get("parts", []) if p.get("pins_source") in _NOTED_MARKS)


def _drawn_notes(project):
    try:
        got = json.loads((pdir(project) / "drawn-pin-notes.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def record_pin_notes(project, marks):
    """Keep what the sheets just drawn say about pins: {sheet id: pin_note_marks as they were when it was drawn}."""
    if marks:
        _write_text(pdir(project) / "drawn-pin-notes.json", json.dumps({**_drawn_notes(project), **marks}, indent=2))


def redraw_needed(project):
    """The drawn sheets whose title note about pins no longer matches the data. A sheet drawn before notes were recorded is not listed."""
    drawn, docs = _drawn_notes(project), sheet_docs(project)
    return [s for s in sheet_ids(project) if s in docs and s in drawn and drawn[s] != pin_note_marks(project, s)]


def sheet_pins_digest(project, line):
    """What a datasheet pin check judges: every (ref, pin numbers and names) of the line's parts on the sheets, nets left out."""
    import lineage
    refs = set(line.get("refs") or [])
    rows = [[p.get("ref"), sorted([str(x.get("num") or "").strip(), str(x.get("name") or "").strip()] for x in p.get("pins", []))]
            for sh in sheet_ids(project) for p in load_sheet(project, sh).get("parts", []) if p.get("ref") in refs]
    return lineage._digest(sorted(rows))


def recheck_stale_pins(project):
    """After sheets are written or drawn: verify again every line on a sheet whose datasheet check was made for other pins (or never).
    Local files only, no fetch. A standing student decision, and a pin the student marked wrong, are left alone.
    Returns [{line, refs, verify}]; never raises (a check that cannot run leaves the part unverified)."""
    done = []
    try:
        skills = str(pathlib.Path(__file__).resolve().parent / "skills")
        if skills not in sys.path:
            sys.path.append(skills)
        import pin_decisions
        import sources
        import verify_part
        refresh_pins_source(project)
        lib = library_parts(project)
        for l in bom(project, write=False):
            entry = lib.get(l["key"]) or {}
            if (not l.get("on_sheet") or _polarised_only(l) or l.get("pins_status") not in ("unverified", "mismatch")
                    or str(entry.get("issues") or "").startswith("you marked pin") or pin_decisions.state(project, l, entry)[0]
                    or not (l.get("datasheet") or sources.find_for(project, l.get("mpn")))
                    or entry.get("checked_pins") == sheet_pins_digest(project, l)):
                continue
            try:
                r = verify_part.verify(project, l["key"])
            except (Exception, SystemExit) as exc:        # noqa: BLE001 - one unreadable document must not lose the write
                print(f"(pin check of {l['key']} failed: {exc})")
                continue
            done.append({"line": l["key"], "refs": l.get("refs", []), "verify": r.get("verify")})
        import part_card
        part_card.sweep(project)
    except Exception as exc:            # noqa: BLE001 - the sheet is written; the parts stay unverified
        print(f"(pin re-check failed: {exc})")
    return done


def refresh_pins_source(project):
    """Re-mark the parts of every sheet after a verify or an accept."""
    for sh in sheet_ids(project):
        sheet = load_sheet(project, sh)
        marked = _mark_pins_source(project, sheet.get("parts", []))
        if marked != sheet.get("parts"):
            _write_text(netlist_dir(project) / f"{sh}.json",
                        json.dumps({**sheet, "parts": marked}, ensure_ascii=False, indent=2))


def _polarised_only(line):
    refs = line.get("refs") or []
    return bool(refs) and all(_prefix_of(r) in POLARISED_PREFIXES for r in refs)


def pins_waiting_lines(project, lines=None):
    """THE definition of a part waiting on its pins: the BOM tag, the Unverified list, its count, Confirm all and the gate's pin item
    read this. Every BOM line with designators that has no student decision (accepted) and no datasheet evidence record (verified on a
    pin table: sha256, page, every pin compared; ACCEPTANCE W14) and is not an unpolarised passive or a part with no signal pin
    (not_applicable). No exception: a line off every sheet, or with nothing wired, is in it too, and says so in its issue."""
    out = []
    for l in (bom(project, write=False) if lines is None else lines):
        if not l.get("refs"):
            continue
        st = l.get("pins_status")
        if st in ("accepted", "not_applicable"):
            continue
        if st == "verified" and l.get("pins_basis") in ("datasheet", "agent_read") and l.get("pins_evidence"):
            continue
        out.append(l)
    return out


def _waiting_issue(l):
    """Why a waiting line is waiting, in plain words (its own pins_issues first)."""
    why = l.get("pins_issues", "")
    if l.get("pins_status") == "verified":
        return LIBRARY_MODEL_ONLY
    if not l.get("on_sheet"):
        return ("not on a sheet yet: " + why) if why else "not on a sheet yet: its pins cannot be checked until it is drawn"
    return why


LIBRARY_MODEL_ONLY = ("the pins agree with the library model of the LCSC part, but no datasheet pin table was compared with them: "
                      "check them yourself or accept them")


def unverified_parts(project, verify_new=True, checked=None):
    """Every BOM line on a sheet whose pins are not verified or accepted. With verify_new, a datasheet that has
    appeared since is used first (verify_part), which clears the mark or raises the conflicting pins. `checked`, a list,
    receives one {line, refs, datasheet} per part checked again (what Re-check datasheets tells the student)."""
    if verify_new:
        auto_attach(project)           # a document that arrived by hand is matched to its part first
    lines = pins_waiting_lines(project)
    if verify_new:
        import sources
        import verify_part
        ran = False
        for l in lines:
            if _polarised_only(l):         # a regex over a datasheet cannot tell anode from cathode: only the student's accept clears it
                continue
            if l["pins_status"] == "unverified" and (l.get("datasheet") or sources.find_for(project, l.get("mpn"))):
                verify_part.verify(project, l["key"])
                ran = True
                if checked is not None:
                    checked.append({"line": l["key"], "refs": l.get("refs", []),
                                    "datasheet": l.get("datasheet") or sources.find_for(project, l.get("mpn")) or ""})
        if ran:
            refresh_pins_source(project)
            lines = pins_waiting_lines(project)
    wired = wired_refs(project)
    return [{"line": l["key"], "refs": l.get("refs", []), "mpn": l.get("mpn"),
             "status": l["pins_status"] if l.get("pins_status") in ("unverified", "mismatch", "not_checked") else "unverified",
             # can the student decide it now: it is on a sheet and a pin is wired. The rest is listed (the gate counts it), never asked.
             "decidable": bool(l.get("on_sheet")) and bool(set(l.get("refs") or []) & wired),
             "issues": _waiting_issue(l)} for l in lines]


def pins_to_resolve(project, verify_new=False, checked=None):
    """The DFM page's Unverified parts list and the manufacturing gate's: unverified_parts without DNP / do-not-buy lines."""
    skip = {l["key"] for l in bom(project, write=False) if l.get("dnp") or l.get("nobuy")}
    rows = unverified_parts(project, verify_new=verify_new, **({"checked": checked} if checked is not None else {}))
    return [r for r in rows if r["line"] not in skip]



def pin_counts(rows):
    """THE count of parts waiting on their pins, from pins_to_resolve rows: every page, the Accept all button, its dialog, the DFM
    heading, the Outputs banner and the agent's context read these numbers, never their own. `parts` counts what the list shows and the
    gate counts: BOM lines (one decision each; ACCEPTANCE F-B), the ones that cannot be decided yet included. `designators` says how many
    designators those lines hold (SW1 and SW2 are one line). Only the rows that can be decided now are ASKED about: `to_confirm` (no
    conflict: what Accept all settles) and `conflicts` count those; `not_yet` is the rest (off every sheet, or nothing wired).
    {parts (= lines), to_confirm, conflicts, not_yet, lines, designators}."""
    refs = lambda rs: [ref for r in rs for ref in (r.get("refs") or [r.get("line")])]
    now = [r for r in rows if r.get("decidable", True)]
    ok = [r for r in now if r.get("status") != "mismatch"]
    bad = [r for r in now if r.get("status") == "mismatch"]
    return {"parts": len(rows), "to_confirm": len(ok), "conflicts": len(bad), "not_yet": len(rows) - len(now), "lines": len(rows),
            "designators": len(refs(rows))}

def _checked_outcome(line, entry):
    """(status, words) of a part just checked again, from its own library entry and pins_status: verified only on a pin-table pass."""
    st = line.get("pins_status") or ""
    if passed_by_table(entry):
        out = ("verified", "pins verified")
    elif st == "verified" and line.get("pins_basis") == "agent_read":
        out = ("verified", "pins checked by the agent on the datasheet's pages")
    elif entry.get("verify") == "mismatch":
        out = ("accepted", "conflicts with the datasheet, your accept stands") if st == "accepted" else ("mismatch", "pins conflict")
    elif st == "accepted" or entry.get("accepted"):
        out = ("accepted", "not verified by the datasheet, your accept stands")
    else:
        out = ("unverified", "still unverified")
    if not line.get("on_sheet"):
        out = (out[0], out[1] + " (not on a sheet yet)")
    return out


def fetch_datasheets(project, getter=None):
    """The system gets the datasheet itself (agent rule 11), the student never has to: every unverified IC / transistor with no
    datasheet linked and a datasheet link from the supplier (the LCSC page's `datasheet_url`) is downloaded into the project's sources/
    as <MPN>.pdf and linked and checked at once. A download that fails (a bot page, no network, another file under that name) is
    reported, never raised, and the part stays as it was. Network: called from Re-check datasheets only, never from the model or a poll.
    `getter(project, url, name)` is sources.get unless a test gives another. {fetched: [{line, refs, name, status}], failed: [{line, refs, why}]}"""
    import sources
    getter = getter or sources.get
    out = {"fetched": [], "failed": []}
    skip = {l["key"] for l in bom(project, write=False) if l.get("dnp") or l.get("nobuy")}
    for l in bom(project, write=False):
        refs = l.get("refs") or []
        url = str(l.get("datasheet_url") or "")
        if (not refs or l["key"] in skip or l.get("datasheet") or not l.get("on_sheet") or l.get("pins_status") != "unverified"
                or all(is_simple_ref(r) for r in refs) or not re.match(r"https?://", url)):
            continue
        mpn = re.sub(r"[^A-Za-z0-9._-]+", "_", str(l.get("mpn") or l["key"])).strip("_") or l["key"]
        name = f"{mpn}.pdf"
        try:
            meta = getter(project, url, name)
            res = attach_datasheet(project, l["key"], meta.get("name") or name, by="auto")
            out["fetched"].append({"line": l["key"], "refs": refs, "name": res["name"], "status": res["status"]})
        except Exception as exc:       # noqa: BLE001 - SourceError, ValueError, OSError: the reason goes to the student, the part waits
            out["failed"].append({"line": l["key"], "refs": refs, "why": str(exc)[:200]})
    return out


def recheck_pins(project):
    """Re-check datasheets: a document that arrived is linked, and every part a datasheet is there for is verified again.
    {unverified: the Unverified parts list (pins_to_resolve), checked: [{line, refs, datasheet, status: verified|accepted|unverified|
    mismatch, issues, said}], message}: what was checked and what came of it, in one sentence for the toast."""
    got = fetch_datasheets(project)                              # a datasheet the system can fetch itself is fetched, linked and checked first
    ran = [{"line": m["line"], "refs": (_line_of(project, m["line"]).get("refs") or [m["ref"]]), "datasheet": m["name"]}
           for m in auto_attach(project)["matched"]]           # a document that arrived by hand: linked and checked first
    rows = pins_to_resolve(project, verify_new=True, checked=ran)
    import part_card
    part_card.sweep(project)
    ran = list({c["line"]: c for c in ran}.values())          # a part linked just now and checked again in the loop: once
    fresh = {l["key"]: l for l in bom(project, write=False)}
    lib = library_parts(project)
    checked = []
    for c in ran:
        line = fresh.get(c["line"]) or {}
        status, said = _checked_outcome(line, lib.get(c["line"]) or {})
        checked.append({**c, "status": status, "issues": line.get("pins_issues", ""), "said": said})
    still = f"{len(rows)} {'part stays' if len(rows) == 1 else 'parts stay'} in the list"
    if not checked:
        msg = (f"Nothing new to check against a datasheet: {still}, each with its reason" if rows
               else "Every part's pins are verified or accepted")
    else:
        said = [", ".join(c["refs"] or [c["line"]]) + " " + c["said"] for c in checked]
        msg = (f"Checked {len(checked)} against {'its datasheet' if len(checked) == 1 else 'their datasheets'}: " + "; ".join(said)
               + (f". {still}, each with its reason" if rows else ""))
    if got["fetched"]:
        msg = f"Fetched {len(got['fetched'])} {'datasheet' if len(got['fetched']) == 1 else 'datasheets'} itself. " + msg
    if got["failed"]:
        msg += f". No datasheet could be fetched for {', '.join(r for f in got['failed'] for r in f['refs'])}: {got['failed'][0]['why']}"
    return {"unverified": rows, "checked": checked, "message": msg, "fetched": got["fetched"], "fetch_failed": got["failed"]}


_SPEC_MEMO = {}      # symbols_spec.txt path -> (size, mtime_ns, {symbol: {"pins": [...]}}): the gate is asked on every poll


def _built_symbols(project):
    """{symbol name: {"pins": [{num, name}]}} of the project's built library (symbols_spec.txt), {} when none is built."""
    import partlib
    path = partlib.library_dir(project) / "build" / "symbols_spec.txt"
    try:
        st = path.stat()
    except OSError:
        return {}
    hit = _SPEC_MEMO.get(str(path))
    if not hit or hit[:2] != (st.st_size, st.st_mtime_ns):
        hit = _SPEC_MEMO[str(path)] = (st.st_size, st.st_mtime_ns, partlib._spec_symbols(path))
    return hit[2]


def _pin_num(pin):
    return str(pin.get("num", pin.get("number", "")) or "").strip()


def pad_key(ref, num):
    """The identity of one pin or pad: "ep" in the netlist and "EP" in the symbol or footprint are the same one."""
    return (str(ref), str(num).casefold())


def pin_gaps(project):
    """Pins of the drawn design nobody decided, {"open": [...], "unlisted": [...]} (see _pin_gaps); computed once per build_scope."""
    return memoised(("pin_gaps", project), lambda: _pin_gaps(project))


def _pin_gaps(project):
    """Pins of the drawn design that nobody decided: {"open": [{sheet, ref, num, name}], "unlisted": [{sheet, ref, num, name}]}.
    open: the netlist lists the pin with no net and not NC. unlisted: the part's built library symbol has the pin, the netlist does
    not list it at all (a symbol the build made from an older MPN / LCSC of the line is not compared). DNP and do-not-buy lines are
    skipped, like the Unverified parts list. NC (net "NC") is the decision that clears either one."""
    skip = {r for l in bom_lines(project) if l.get("dnp") or l.get("nobuy") for r in (l.get("refs") or [])}
    lines = {r: l for l in bom_lines(project) for r in (l.get("refs") or [l["key"]])}
    man, spec = library_manifest(project), _built_symbols(project)
    out = {"open": [], "unlisted": []}
    sheets = {sh: load_sheet(project, sh).get("parts", []) for sh in sheet_ids(project)}
    listed_all, decided = {}, {}              # per ref across every sheet it is drawn on: pins listed, pins with a net (or NC)
    for parts in sheets.values():
        for part in parts:
            ref = part.get("ref")
            for pin in part.get("pins", []):
                listed_all.setdefault(ref, set()).add(_pin_num(pin).casefold())
                if (pin.get("net") or "").strip():
                    decided.setdefault(ref, set()).add(_pin_num(pin).casefold())
    seen_unlisted = set()
    for sh, parts in sheets.items():
        for part in parts:
            ref = part.get("ref")
            if not ref or ref in skip:
                continue
            for pin in part.get("pins", []):
                num = _pin_num(pin)
                if not (pin.get("net") or "").strip() and num.casefold() not in decided.get(ref, ()):
                    out["open"].append({"sheet": sh, "ref": ref, "num": num, "name": str(pin.get("name") or "")})
            if ref in seen_unlisted:
                continue
            seen_unlisted.add(ref)
            listed = listed_all.get(ref, set())
            line = lines.get(ref) or {}
            entry = man.get(line.get("key")) or {}
            sym = spec.get(entry.get("symbol") or "")
            if not sym or any(entry.get(f) and line.get(f) and str(entry[f]).strip().lower() != str(line[f]).strip().lower() for f in ("mpn", "lcsc")):
                continue
            for pin in sym["pins"]:
                if str(pin["num"]).strip().casefold() not in listed:
                    out["unlisted"].append({"sheet": sh, "ref": ref, "num": str(pin["num"]).strip(), "name": pinnames.shown(pin.get("name", ""))})
    return out


def _pin_list(items, limit=30):
    """"U1 pin 4 (EN), U1 pin 5 ..." for the gate message: every item, cut after `limit` with the count of the rest."""
    said = [f"{i['ref']} pin {i['num'] or i['name']}" + (f" ({i['name']})" if i.get("name") and i.get("num") and i["name"] != i["num"] else "") for i in items]
    return ", ".join(said[:limit]) + (f" and {len(said) - limit} more" if len(said) > limit else "")


def pin_gap_text(gaps):
    """The gate's sentence for pin_gaps, "" when there is none: everything at once and the one action that fixes the lot."""
    said = []
    if gaps["open"]:
        said.append(f"{len(gaps['open'])} {'pin has' if len(gaps['open']) == 1 else 'pins have'} no net and no NC mark: {_pin_list(gaps['open'])}")
    if gaps["unlisted"]:
        said.append(f"{len(gaps['unlisted'])} {'pin of the built symbol is' if len(gaps['unlisted']) == 1 else 'pins of the built symbols are'} missing from the netlist: {_pin_list(gaps['unlisted'])}")
    return "; ".join(said)


def pad_gaps(project):
    """The footprint pads the netlist does not answer for (pin_model.pad_report), minus what pin_gaps already lists:
    {"pads": [{sheet, ref, num, name, kind, net, listed, wirable, footprint}], "nopad": [{sheet, ref, num, name, net, footprint, pads}]}.
    pads: a pad of the built footprint with no net and no NC (a symbol generated from the netlist never shows it). nopad: a netlist pin
    that names a pad the footprint does not have (S1 for pads 1-4)."""
    import pin_model
    rep = pin_model.pad_report(project)
    return {"pads": [r for r in rep["unnetted"] if not r["covered"]], "nopad": rep["nopad"]}


def pad_kinds(project):
    """{pad_key: the pad_report row} of EVERY unnetted pad (also those pin_gaps lists): the kind decides what one click may do."""
    import pin_model
    return {pad_key(r["ref"], r["num"]): r for r in pin_model.pad_report(project)["unnetted"]}


def _gap_todo(project):
    """[(kind, item)] of every pin a net or NC can settle: open and unlisted (pin_gaps) and the footprint pads (pad_gaps)."""
    gaps, pads = pin_gaps(project), pad_gaps(project)
    return [("open", i) for i in gaps["open"]] + [("unlisted", i) for i in gaps["unlisted"]] + [("pad", i) for i in pads["pads"]]


def _net_known(project, net):
    """True when a pin of some sheet is on `net` (GND too: a design without a ground net has nothing to connect a pad to)."""
    return any(p.get("net") == net for sh in sheet_ids(project) for part in load_sheet(project, sh).get("parts", []) for p in part.get("pins", []))


def held_supply(project):
    """({designator}, {designator: {LCSC codes}}) the BOM lines and the cards waiting hold."""
    held, codes = set(), {}
    rows = [(l.get("key"), l.get("refs") or [], l.get("lcsc"), l.get("mpn")) for l in bom_lines(project)]
    rows += [(p.get("line"), (p.get("changes") or {}).get("refs") or [], (p.get("changes") or {}).get("lcsc"), (p.get("changes") or {}).get("mpn"))
             for p in proposals(project) if p.get("kind") == "bom" and p.get("status") == "pending"]
    for key, refs, lcsc, mpn in rows:
        for r in [key, *refs]:
            if r:
                held.add(r)
                codes.setdefault(r, set()).update(str(x).strip().upper() for x in (lcsc, mpn) if x)
    return held, codes


# B (live 16/12): "Mark all as NC" swept the SPI pins of a flash and an IMU, and the JLC zip was made with nets of one pin. A pin whose
# NAME says it has a function, or a general I/O pin while a net of the design still waits for its other end, is never swept up: it stays
# a question for the student or the agent. Told by generic pin-name classes and by the netlist's structure, never by a part or net name.
_FUNCTION_TOKEN = re.compile(r"^(?:[ADP]?V(?:DD|CC|BAT|IN|REF|CAP|IO|BUS)\w*|V\+|[ADP]?GND\w*|VSS\w*|N?RST\w*|N?RESET\w*|MCLR\w*|BOOT\d*|N?EN|ENABLE"
                            r"|N?CE|N?CS\d*|N?SS\d*|CSB|SCK|SCLK|SPC|MOSI|MISO|SDI|SDO|SDA|SCL|SI|SO|DIN|DOUT|TXD?\d*|RXD?\d*|INT\d*|IRQ\w*"
                            r"|DRDY|CLK\w*|XTAL\w*|OSC\w*|WP|HOLD|SWDIO|SWCLK|SWO|J?TDI|J?TDO|J?TMS|J?TCK|N?TRST|D[PM]|PWR\w*)$", re.I)
_GPIO_TOKEN = re.compile(r"^(?:P[A-Z]\d{1,2}|PIO\d+|GPIO\d+|IO\d+|P\d{1,2}[._]?\d{1,2})$", re.I)


def single_pin_nets(project):
    """{net: "REF-NUM"} of the nets of the system's netlist (every sheet) that have exactly one pin: a connection that waits for its other
    end. NC is no net."""
    pins = {}
    for sh in sheet_ids(project):
        for part in load_sheet(project, sh).get("parts", []):
            for pin in part.get("pins", []):
                net = str(pin.get("net") or "").strip()
                if net and net.upper() not in ("NC", "N/C"):
                    pins.setdefault(net, set()).add(f"{part.get('ref')}-{_pin_num(pin)}")
    return {n: sorted(p)[0] for n, p in sorted(pins.items()) if len(p) == 1}


def nc_keep_reason(name, single=None):
    """Why a bulk NC must not sweep the pin called `name` ("" when it may): its name says it has a function (supply, ground, reset, boot,
    enable, a bus or clock signal), or it is a general I/O pin while a net of the design (`single`: single_pin_nets) has only one pin."""
    tokens = [t for t in re.split(r"[^A-Za-z0-9+]+", str(name or "")) if t]
    if any(_FUNCTION_TOKEN.match(t) for t in tokens):
        return f"its name ({name}) says it has a function"
    if single and any(_GPIO_TOKEN.match(t) for t in tokens):
        nets = list(single)
        return (f"{names_list(nets, 3)} {'has' if len(nets) == 1 else 'have'} only one connected pin; "
                f"this I/O pin may be the other end")
    return ""


def mark_pins_nc(project, items=None, net="NC", bulk=False):
    """Mark pins no-connect (net "NC", the netlist's own NC: the drawing puts a No ERC cross on it): every open and unlisted pin when
    items is None, else only the {sheet, ref, num} given. An unlisted pin, or a footprint pad the netlist never named, is added to the
    part's pins with net NC. Without items a footprint pad the symbol has no pin for, and a shell / thermal / duplicate pad, is never marked
    (pin_model.RISKY_KINDS: each is its own decision). With items and another `net` (a net the netlist already has, or GND) the same pins get that net instead of NC.
    Returns {"marked": n, "sheets": [...]}. Nothing else in a sheet changes."""
    import pin_model
    todo = _gap_todo(project)
    if net != "NC" and (items is None or not _net_known(project, net)):
        raise ValueError(f"a net other than NC needs the pins listed and a net the design has ({net!r} is on no pin of any sheet)")
    kinds = pad_kinds(project)
    have = {pad_key(*m) for m in pin_model.pad_report(project)["matched"]}
    todo = [(k, i) for k, i in todo if k == "open" or pad_key(i["ref"], i["num"]) not in have]     # a pin listed by name only already has the pad
    if items is not None:
        want = {_nc_key(i) for i in items}
        todo = [(k, i) for k, i in todo if _nc_key(i) in want]
        stuck = [i for _, i in todo if net != "NC" and (kinds.get(pad_key(i["ref"], i["num"])) or {}).get("wirable") is False]
        if stuck:       # the library symbol has no pin for it: the draw would refuse the net, so it is refused here
            raise ValueError(f"{stuck[0]['ref']} pad {stuck[0]['num']} cannot be put on {net}: the library symbol has no pin for it (pick another LCSC code, or mark it NC)")
    else:               # a shell, exposed or duplicate pad is its own decision; a plain footprint-only pad of a generated symbol is not
        todo = [(k, i) for k, i in todo if (kinds.get(pad_key(i["ref"], i["num"])) or {}).get("kind") not in pin_model.RISKY_KINDS]
    kept = []
    if net == "NC" and (bulk or items is None):        # a sweep never takes a pin that has a function or may be a net's other end
        single = single_pin_nets(project)
        kept = [i for _, i in todo if nc_keep_reason(i.get("name"), single)]
        todo = [(k, i) for k, i in todo if not nc_keep_reason(i.get("name"), single)]
    by_sheet = {}
    for kind, i in todo:
        by_sheet.setdefault(i["sheet"], []).append((kind, i))
    marked = 0
    for sh, rows in by_sheet.items():
        sheet = load_sheet(project, sh)
        for kind, i in rows:
            part = next((p for p in sheet.get("parts", []) if p.get("ref") == i["ref"]), None)
            if part is None:
                continue
            pin = next((p for p in part.get("pins", []) if _pin_num(p).casefold() == i["num"].casefold() and not (p.get("net") or "").strip()), None)
            via = (kinds.get(pad_key(i["ref"], i["num"])) or {}).get("via_name")
            if pin is None and kind != "open" and via:       # listed by name only: that pin takes the pad number, no second pin is added
                pin = next((p for p in part.get("pins", []) if not _pin_num(p) and str(p.get("name") or "").strip() == via
                            and not (p.get("net") or "").strip()), None)
                if pin is not None:
                    pin["num"] = i["num"]
            if pin is not None:
                pin["net"] = net
            elif kind == "open":
                continue
            else:
                part.setdefault("pins", []).append({"num": i["num"], "name": i.get("name") or i["num"], "net": net})
            marked += 1
        res = write_sheet(project, sh, sheet)
        if not res.get("ok"):
            raise ValueError("; ".join(res.get("errors") or ["the sheet could not be written"]))
    recheck_stale_pins(project)             # the added pins are checked too
    return {"marked": marked, "sheets": sorted(by_sheet),
            "kept": [{"ref": i["ref"], "num": i["num"], "name": i.get("name") or "", "why": nc_keep_reason(i.get("name"), single_pin_nets(project))}
                     for i in kept]}


# ---- the agent's NC proposal: an open / unlisted pin of the CURRENT netlist the agent turned into NC is not applied silently
# (that would clear the open-pin gate without the student): it waits as one list the student approves with one click.

def _nc_key(i):
    return (str(i.get("sheet")), *pad_key(i.get("ref"), i.get("num")))


def hold_nc_marks(project, sheet_id, data):
    """(data', held): `data` is a sheet the agent is about to write. Every pin it marks NC that is, in the sheet as it stands, an open pin
    (listed with no net) or an unlisted pin (in the built symbol, not in the netlist) is put back as it was (open / not listed) and
    returned in `held` as [{sheet, ref, num, name, kind}]. NC on a new part or on a pin that already had a net is not touched."""
    sid = workspace.safe_name(sheet_id)
    want = {pad_key(i["ref"], i["num"]): (k, i) for k, i in _gap_todo(project) if i["sheet"] == sid}      # a footprint pad no net answers for too
    if not want or not isinstance(data.get("parts"), list):
        return data, []
    held, parts = [], []
    for part in data["parts"]:
        pins = part.get("pins") if isinstance(part, dict) else None
        if not isinstance(pins, list):
            parts.append(part)
            continue
        keep = []
        for pin in pins:
            hit = want.get(pad_key(part.get("ref"), _pin_num(pin))) if isinstance(pin, dict) else None
            if hit and pinnames.is_nc_net(pin.get("net")):
                held.append({"sheet": sid, "ref": part["ref"], "num": hit[1]["num"], "name": hit[1].get("name", ""), "kind": hit[0]})
                if hit[0] == "open" or (hit[0] == "pad" and hit[1].get("listed")):
                    keep.append({**pin, "net": ""})
                continue                    # an unlisted pin the agent adds as NC: not added
            keep.append(pin)
        parts.append({**part, "pins": keep})
    return {**data, "parts": parts}, held


def _nc_path(project):
    return pdir(project) / "nc-proposal.json"


def _nc_stored(project):
    try:
        doc = json.loads(safeio.read_text(_nc_path(project), "utf-8"))
        return [i for i in doc.get("items", []) if isinstance(i, dict)]
    except (OSError, ValueError):
        return []


def propose_nc(project, items):
    """Add `items` to the pending NC proposal (one list, no duplicates). The student's approval is /api/nc/approve."""
    have = {_nc_key(i): i for i in _nc_stored(project)}
    for i in items:
        have[_nc_key(i)] = i
    _write_text(_nc_path(project), json.dumps({"ts": now(), "items": list(have.values())}, ensure_ascii=False, indent=2))
    return len(have)


def nc_proposal(project):
    """The pending NC proposal, [{sheet, ref, num, name, kind}], only the pins that are still open / unlisted ([] when none)."""
    stored = _nc_stored(project)
    if not stored:
        return []
    now_open = {_nc_key(i) for _, i in _gap_todo(project)}
    return [i for i in stored if _nc_key(i) in now_open]


def clear_nc_proposal(project):
    try:
        _nc_path(project).unlink()
    except OSError:
        pass


def approve_nc(project, items=None):
    """The student's one click: mark the proposed pins NC (all of them, or only the `items` kept ticked) and drop the proposal."""
    prop = nc_proposal(project)
    if items is not None:
        keep = {_nc_key(i) for i in items}
        prop = [i for i in prop if _nc_key(i) in keep]
    res = mark_pins_nc(project, prop) if prop else {"marked": 0, "sheets": []}
    clear_nc_proposal(project)
    return res


def footprint_errors(project):
    """{footprint name: [what is wrong]} of the built library whose converter could not keep the source's copper truthfully (parts.json of the
    last library prepare). Such a footprint is never written to the spec the library, the drawing and the placement are built from."""
    try:
        parts = json.loads(safeio.read_text(pdir(project) / "library" / "build" / "parts.json", "utf-8"))
    except (OSError, ValueError):
        return {}
    fps = parts.get("footprints") if isinstance(parts, dict) else None
    return {n: list(i["errors"]) for n, i in (fps or {}).items() if isinstance(i, dict) and i.get("errors")}


def footprint_error_parts(project, refs=None, buyable=False):
    """[{line, refs, footprint, errors}] of the BOM lines whose library footprint is in error (footprint_errors). `refs` limits it to lines
    holding one of those designators; buyable drops DNP / do-not-buy lines."""
    bad = footprint_errors(project)
    if not bad:
        return []
    man = library_manifest(project)
    out = []
    for l in bom_lines(project):
        fp = (man.get(l["key"]) or {}).get("footprint")
        if fp not in bad or (buyable and qty(l) == 0):
            continue
        mine = [r for r in (l.get("refs") or [l["key"]]) if refs is None or r in refs]
        if mine:
            out.append({"line": l["key"], "refs": mine, "footprint": fp, "errors": bad[fp]})
    return out


def footprint_error_text(items, what):
    """One message naming every part whose footprint is in error, what is wrong and how to fix it; "" when there is none."""
    if not items:
        return ""
    names = [r for i in items for r in i["refs"]]
    detail = names_list([f"{names_list(i['refs'], 4)} ({i['footprint']}: {' / '.join(i['errors'][:2])})" for i in items], 8, "; ")
    return (f"{what}: {len(names)} {'part has' if len(names) == 1 else 'parts have'} a footprint with errors: {detail}. "
            "Fix: pick another LCSC code for the part, or clear the LCSC code so the tool generates the footprint from the package, "
            "then build the library again.")


def draft_parts(project):
    """[{sheet, ref, why, detail}] of the parts the schematic as last drawn holds as PLACEHOLDERS (a rectangle with the netlist's pins, no
    library symbol behind it: altium.draw.placeholder). Replayed from the draw records of altium-log.jsonl ("draw-schematic" with
    "draft": {sheet id: [...]}): each draw of a sheet replaces what an earlier draw of it said (a record without "draft", from before
    the draft draw existed, says none; a record of a draw that failed or was restored says nothing at all), a sheet or part the design
    no longer has is dropped. The next draw, with the real symbol, is what clears a part. So does a hand change: when the SchDoc was
    saved after that draw (the student drew the part by hand, or put an .advisor-backup back), it is read and a part that is no longer
    a PH_ symbol is dropped; a SchDoc that cannot be read leaves the list as it was (fail closed)."""
    def build():
        state = {}
        for e in read_jsonl(pdir(project) / "altium-log.jsonl"):
            if e.get("op") != "draw-schematic" or e.get("error") or e.get("restored") or e.get("failed"):
                continue
            draft = e.get("draft") if isinstance(e.get("draft"), dict) else {}
            for sid in e.get("sheet_docs") or {}:
                state[str(sid)] = ([x for x in (draft.get(str(sid)) or []) if isinstance(x, dict) and x.get("ref")], str(e.get("ts") or ""))
        docs = sheet_docs(project)
        out = []
        for sid in sheet_ids(project):
            refs = {p.get("ref") for p in load_sheet(project, sid).get("parts", []) if isinstance(p, dict)}
            items, ts = state.get(sid, ([], ""))
            items = [x for x in items if x["ref"] in refs]
            if items:
                items = _still_placeholders(project, docs.get(sid), ts, items)
            out += [{"sheet": sid, "ref": x["ref"], "why": str(x.get("why") or ""), "detail": str(x.get("detail") or "")} for x in items]
        return out
    return memoised(("draft_parts", project), build)


def _still_placeholders(project, doc_name, ts, items):
    """`items` minus the parts a SchDoc saved after the draw (record time `ts`) no longer holds as a PH_ symbol. Nothing is read unless the
    file is newer than the draw (a few seconds' grace for the clocks); an unreadable file or a missing link keeps every item."""
    try:
        import project as project_mod
        link = pathlib.Path(project_mod.altium_link(project)["project_file"])
        path = link.parent / doc_name
        if not doc_name or not link.name or not path.is_file():
            return items
        if path.stat().st_mtime <= dt.datetime.fromisoformat(ts).timestamp() + 5:
            return items
        from altium.schdoc import read_schdoc
        holding = {c.get("ref"): str(c.get("lib_ref") or "") for c in read_schdoc(path).get("components", [])}
    except Exception:                     # noqa: BLE001  fail closed: what cannot be checked stays a placeholder
        return items
    return [x for x in items if holding.get(x["ref"], "").startswith("PH_")]


def draft_text(items, cut=12):
    """The one line that says a drawn schematic is a draft: how many parts are placeholders and which ("" when none)."""
    refs = [x["ref"] for x in items]
    if not refs:
        return ""
    return (f"the schematic is a draft: {len(refs)} {'part is a placeholder' if len(refs) == 1 else 'parts are placeholders'} "
            f"(no real library symbol yet): {names_list(refs, cut)}")


def _ref_list(rows, cut=12):
    names = [ref for r in rows for ref in (r.get("refs") or [r["line"]])]
    return names, f"{names_list(names, cut)}"


def manufacturing_warning(project):
    """"" when nothing in the design itself stops the manufacturing outputs (Altium OutJob, Gerber zip); else the refusal. It names
    the parts whose library footprint is in error (footprint_errors, first), the open pins (no net, not NC) and the pins of a built
    symbol the netlist does not list, and a drawn schematic that is still a DRAFT (draft_parts: a placeholder part is not the library
    symbol, so the board it would give is not the board that is ordered). A pin is resolved by a net or by NC (mark_pins_nc).
    Unverified or conflicting pins are NOT here (owner decision, 16/11 and 24/11/2026): they are a warning only, pins_warning.
    The board itself (unrouted nets) is route_block; manufacturing_block is the whole gate."""
    import pin_model
    fp_msg = footprint_error_text(footprint_error_parts(project, buyable=True), "Not made yet")
    gaps = "; ".join(x for x in (pin_gap_text(pin_gaps(project)), pin_model.pad_text(pin_model.pad_report(project))) if x)
    draft = draft_parts(project)
    if not gaps and not draft:
        return fp_msg
    said, tail = [], []
    if gaps:
        said.append(gaps)
        tail.append("Open Schematic: connect each pin or mark them all NC in one click; a shell, exposed or duplicate pad is decided one by one.")
    if draft:
        said.append(draft_text(draft))
        tail.append("Build the library so each placeholder part gets its real symbol, then draw the schematic again (Schematic page).")
    return (fp_msg + " Also: " if fp_msg else "Not made yet: ") + "; ".join(said) + ". " + " ".join(tail)


def pins_warning(project, rows=None):
    """"" or the warning (never a block) that names the parts whose pins nobody checked against a datasheet and the parts whose pins
    differ from it (pins_to_resolve: DNP / do-not-buy lines left out). Shown on the Outputs page, in the outputs result and in the
    order manifest, so a student orders knowing which parts rest on unchecked pins."""
    rows = [r for r in (pins_to_resolve(project) if rows is None else rows) if r.get("decidable", True)]      # only what can be decided now is asked
    if not rows:
        return ""
    bad = [r for r in rows if r.get("status") == "mismatch"]
    unv = [r for r in rows if r.get("status") != "mismatch"]
    said = []
    for rs, what in ((unv, "pins nobody checked against a datasheet"), (bad, "pins that differ from the datasheet")):
        if rs:
            names, text = _ref_list(rs)
            n = len(rs)       # lines, as the list and the gate count; the designators follow in words when they differ
            more = f" ({len(names)} designators)" if len(names) != n else ""
            said.append(f"{n} {'part has' if n == 1 else 'parts have'}{more} {what}: {text}")
    return ("Warning (the outputs are still made): " + "; ".join(said)
            + ". Check them in DFM > Unverified parts before you order: verify, fix or accept each.")


ROUTE_NEXT = "Next: press Route board, or route by hand in Altium and press Check board."


def route_state(project):
    """What the board log says about the copper of the linked PcbDoc: {"ready": bool, "why": str, "unrouted": n|None,
    "open_nets": [net]}. Read from board_results (the route and design rule check records of board-log.jsonl), never guessed:
    a board never routed or never checked is not ready, and neither is one whose PcbDoc changed since its last check, one whose last
    check was not read in full, one whose DRC counts an Un-Routed Net, or one whose last route left nets open."""
    import board_results
    try:
        lt = board_results.latest(project)
    except Exception:       # noqa: BLE001 - no log is no check
        lt = {}
    chk = lt.get("board_check")
    route = lt.get("route")
    out = {"ready": False, "why": "", "unrouted": None, "open_nets": []}
    newer_check = bool(chk and route and chk is not route and (chk.get("drc") or {}).get("complete") is not False
                       and (chk.get("ts") or 0) > (route.get("ts") or 0))
    if route and route.get("ok") and not route.get("stale") and not newer_check:     # a complete check newer than the route: its count and nets only
        out["open_nets"] = [str(n) for n in ((route.get("summary") or {}).get("open_nets") or [])]
    if not chk:
        out["why"] = ("the board was never checked: no route or design rule check of the PcbDoc is on record" if not route
                      else "the board was routed but never checked: no design rule check of the PcbDoc is on record")
        return out
    d = chk.get("drc") or {}
    out["unrouted"] = int(d.get("unrouted") or 0)
    if not out["open_nets"]:
        import violation_pairs
        out["open_nets"] = [n for n, _ in violation_pairs.unrouted(d.get("violations") or [])]
    if chk.get("stale"):
        out["why"] = "the board changed since its last check, so it is not known whether every connection is routed"
        return out
    if d.get("complete") is False:
        out["why"] = "the last design rule check was not read in full, so the unrouted nets are not known"
        out["unchecked"] = "not_read_in_full"     # Make anyway may pass it: the order then says "not checked", never "passed"
        return out
    rules = d.get("rules")
    if isinstance(rules, dict) and rules and not any(str(k).startswith("Un-Routed Net") for k in rules):
        # a DRC without the Un-Routed Net rule (disabled, or not in the batch) says nothing about the copper: a board with no
        # tracks would read as complete (review 24/11/2026)
        out["why"] = "the last design rule check did not run the Un-Routed Net rule, so it cannot tell whether every net is routed"
        out["unchecked"] = "rule_not_run"
        return out
    if out["unrouted"] or out["open_nets"]:
        nets = out["open_nets"]
        shown = f"; open nets: {names_list(nets, 6)}" if nets else ""
        out["why"] = (f"the board has unrouted nets (DRC Un-Routed {out['unrouted']}" + (f", {len(nets)} open" if nets else "") + ")" + shown)
        out["unrouted_only"] = True            # the one refusal Make anyway may pass: a complete, current check that counts unrouted nets
        return out
    out["ready"] = True
    return out


def route_block(project):
    """"" when the board on record has no unrouted net; else the refusal (why, the open nets, the DRC Un-Routed count, one next step)."""
    st = route_state(project)
    return "" if st["ready"] else f"Not made yet: {st['why']}. {ROUTE_NEXT}"


def manufacturing_block(project):
    """The one gate of Generate outputs, the OutJob run and the Gerber zip (and the Outputs stage, banner and agent context): the
    design's own refusal (manufacturing_warning) and the board's (route_block), in one text; "" when both are clear. Pins are a
    warning only (pins_warning), never a block."""
    design, board = manufacturing_warning(project), route_block(project)
    try:
        import readiness
        if (board and route_state(project).get("unrouted_only") and readiness.override_current(project)
                and not readiness.drc_open(project).get("not_routed")):       # no copper at all: Make anyway names the other rejects, never the unrouted nets
            board = ""             # Make anyway was pressed for exactly this check (this PcbDoc, this count): unrouted nets are among the rejects it names
        elif board and route_state(project).get("unchecked") and readiness.unchecked_override_current(project):
            board = ""             # Make anyway was pressed for this very unchecked state (this PcbDoc): the files are made, and every record says "not checked"
        if not board:
            board = readiness.reject_block(project)      # a JLC-reject DRC item open on this very PcbDoc: refused unless Make anyway was pressed for it
        elif route_state(project).get("unchecked"):
            rb = readiness.reject_block(project)         # a report not read in full may already list rejects: they are named too, never hidden behind "not read"
            if rb:
                board += " Also: " + rb[len("Not made yet: "):]
    except Exception:       # noqa: BLE001 - a gate that cannot be worked out never invents a refusal
        pass
    if design and board:
        return design + " Also: " + board[len("Not made yet: "):]
    return design or board


def accept_pins(project, key, reason=""):
    """The student accepts the agent's pins as is: a pin decision with no datasheet page (basis polarity / blind), idempotent."""
    import pin_decisions
    pin_decisions.accept(project, key, reason=reason)


# ---------------------------------------------------------------- datasheet link
# A BOM line's `datasheet` names a document of the project's sources/ (or the shared library). Set by the student
# in the UI, by the agent (part.attach_datasheet) or by the matcher when a file arrives; each link is verified at once.

def _line_of(project, line_or_ref):
    for l in bom_lines(project):
        if l["key"] == line_or_ref or line_or_ref in (l.get("refs") or []):
            return l
    raise KeyError(f"no BOM line or part {line_or_ref!r}")


def _verify_line(project, key):
    import verify_part
    r = verify_part.verify(project, key)
    return {"status": {"pass": "verified"}.get(r["verify"], r["verify"]), "issues": r.get("issues", "")}


def attach_datasheet(project, line_or_ref, doc_name, by="student"):
    """Link a document to a BOM line (a line key or a designator) and verify the part's pins against it.
    Returns {ok, line, refs, name, status: verified|mismatch|unchecked, issues}."""
    import sources
    line = _line_of(project, line_or_ref)
    sources.adopt(project)
    name = pathlib.Path(doc_name or "").name
    if not name or not ((sources.folder_of(project) / name).is_file() or (sources.cache() / name).is_file()):
        raise ValueError(f"no document {doc_name!r} in this project's sources or the shared library")
    if line.get("datasheet") != name:
        append(project, "bom-log.jsonl", {"ts": now_ms(), "by": by, "line": line["key"], "changes": {"datasheet": name},
                                          "before": {"datasheet": line.get("datasheet")}})
    res = {"ok": True, "line": line["key"], "refs": line.get("refs", []), "name": name, **_verify_line(project, line["key"])}
    import part_card
    part_card.sweep(project)                 # a new datasheet: the agent looks at its pages too
    if res["status"] != "verified":           # the reason as pins_status says it, so the toast and the DFM list read the same
        fresh = _line_of(project, line["key"])
        st2, why = pins_status(fresh, library_parts(project).get(fresh["key"]), project)
        if not (res["status"] == "mismatch" and st2 != "mismatch"):      # a conflict the datasheet check found is never replaced by "no check exists"
            res["issues"] = why or res["issues"]
    return res


def detach_datasheet(project, line_or_ref, by="student"):
    """Take the link away: the part goes back to unverified until a datasheet is linked again."""
    line = _line_of(project, line_or_ref)
    if line.get("datasheet"):
        append(project, "bom-log.jsonl", {"ts": now_ms(), "by": by, "line": line["key"], "changes": {"datasheet": ""},
                                          "before": {"datasheet": line.get("datasheet")}})
    add_library(project, line["key"], {"verify": "unchecked", "issues": NO_DATASHEET, "verified_at": now()}, by=by)
    refresh_pins_source(project)
    return {"ok": True, "line": line["key"], "refs": line.get("refs", [])}


def auto_attach(project):
    """Match the project's documents to the ICs that have no datasheet yet, link the unambiguous ones and verify
    them. Returns {matched: [{name, line, ref, how, status, issues}], unmatched: [names nobody claims]}."""
    import sources
    sources.adopt(project)
    todo = [(l["key"], l.get("mpn")) for l in bom_lines(project)
            if not l.get("datasheet") and l.get("mpn") not in (None, "", "—", "-")
            and l.get("refs") and not all(is_simple_ref(r) for r in l["refs"])]
    found, free = sources.match_documents(project, todo)
    matched = []
    for key, m in found.items():
        r = attach_datasheet(project, key, m["name"], by="auto")
        matched.append({"name": m["name"], "line": key, "ref": (r["refs"] or [key])[0], "how": m["how"],
                        "status": r["status"], "issues": r["issues"]})
    linked = {l.get("datasheet") for l in bom_lines(project)}
    return {"matched": matched, "unmatched": [n for n in free if n not in linked]}


def net_names(project):
    """The distinct net names written on the pins of every sheet of the netlist (a no-connect marker such as NC is one of them: it is
    a name the netlist holds). Empty when there is no netlist."""
    nets = set()
    for sh in sheet_ids(project):
        for part in load_sheet(project, sh).get("parts", []):
            for p in part.get("pins", []):
                n = str(p.get("net") or "").strip()
                if n:
                    nets.add(n)
    return nets


def net_count(project):
    """How many nets the netlist holds: the number of distinct net names of net_names. None when there is no netlist, so the page shows
    nothing, never a 0."""
    return len(net_names(project)) or None


def nets_of(project, ref):
    nets = []
    for sh in sheet_ids(project):
        for part in load_sheet(project, sh).get("parts", []):
            if part.get("ref") == ref:
                for p in part.get("pins", []):
                    n = p.get("net")
                    if n and n != "NC" and n not in nets:
                        nets.append(n)
    return nets


# ---------------------------------------------------------------- library view

def _paste_row(project, m):
    """The line's exposed-pad paste with what the built PcbLib actually holds ("not read" when it cannot be read)."""
    import partlib_land
    path = None
    if m.get("built"):
        try:
            from altium import bridge
            path = bridge.library_paths(project)["pcblib"]
        except Exception:        # noqa: BLE001 - no linked project: said as not read
            path = None
    return {**m["paste"], "text": partlib_land.paste_text(m["paste"], path, m.get("footprint"))}


_OFFSET_WORDS = {"origin_to_pad_centre": "pad centre offset", "body_to_pad_centre": "3D model offset",
                 "origin_to_body_centre": "3D model offset"}


def _short_note(text, n=60):
    """The first clause of a note (up to "; ") as it is written, cut at a word with "…" when it is longer than n characters: the words
    say what is wrong, so nothing is split at a colon or a dot (a file name has dots, "EasyEDA C1: not downloaded" has its subject)."""
    t = " ".join(str(text).split()).split("; ", 1)[0].rstrip(" .")
    if len(t) <= n:
        return t
    cut = t[:n].rsplit(" ", 1)[0] if " " in t[:n] else t[:n]
    return cut.rstrip(" ,:;(") + "…"


_NO_FOOTPRINT = "no footprint could be made from the supplier's data"


def plain_library_issue(text, built=False):
    """A library-build note in plain words when it is a raw tool failure (the downloader's "[ERROR]" text, "is not one the tool generates",
    "no package"): the student reads "no footprint could be made from the supplier's data", the raw text stays in the part's details. Else the text itself."""
    t = " ".join(str(text).split())
    low = t.lower()
    if built:        # the build went on after a failed download (vendor zip / generated): the note is a side remark, not "no footprint"
        return t
    if ("is not one the tool generates" in low or "has no package" in low or "could not run easyeda2kicad" in low
            or (re.match(r"easyeda \S+: ", low) and re.search(r"error|failed|not found|exit code", low))):
        return _NO_FOOTPRINT
    return t


def library_issue_labels(m):
    """A manifest entry's notes as short words for the BOM ("3D model offset", else the start of the note): what a status or a banner
    says in a few words; the full text stays in the part panel. [] when the entry has no issue."""
    found = {f.get("text"): f for f in m.get("findings") or []}
    out = []
    for t in list(m.get("issues") or []) + list(m.get("built_issues") or []):
        f = found.get(t)
        w = _OFFSET_WORDS.get((f or {}).get("code"), "") if f else ""
        # only offset findings exist today; a finding of another kind reads "check placement" until it has its own words
        w = w or (_short_note(plain_library_issue(t, bool(m.get("built")))) if not f else "check placement")
        if w and w not in out:
            out.append(w)
    return out


def library_issue_groups(project):
    """The lines of the part library that carry an issue, grouped by what it is: [{"refs": ["J1", "J2"], "what": "3D model offset"}], in
    BOM order. A line with two kinds of issue is in two groups."""
    man, groups = library_manifest(project), {}
    for l in bom_lines(project):
        for what in library_issue_labels(man.get(l["key"]) or {}):
            groups.setdefault(what, []).extend(l.get("refs") or [l["key"]])
    return [{"refs": refs, "what": what} for what, refs in groups.items()]


def _ds_unreadable(project, line, entry):
    """T10: the "unreadable" mark, never shown beside "Text extracted": a bound document whose text reads fine is not unreadable."""
    if not entry.get("datasheet_unreadable"):
        return False
    ds = line.get("datasheet")
    try:
        import sources
        p = pdir(project) / "sources" / sources._safe(ds) if ds else None
        if p is not None and p.is_file() and sources.text_state(p) == "good":
            return False
    except Exception:           # noqa: BLE001  the mark stays when the state cannot be told
        pass
    return True


def library_view(project):
    """The Altium library page: with a build manifest, every BOM line and what the build made of it; before one, the
    non-standard parts only."""
    man = library_manifest(project)
    rows = []
    for l in bom(project, write=False):
        if l["library"] == "std" and not man:
            continue
        e = l.get("library_entry") or {}
        m = man.get(l["key"]) or {}
        issues = m.get("issues") or []
        if m.get("built_issues"):
            issues = issues + list(m["built_issues"])
        extra = {}
        if m.get("findings"):                    # production (CPL / DFM) findings of the footprint (partlib_land)
            extra["findings"] = m["findings"]
        if m.get("paste"):
            extra["paste"] = _paste_row(project, m)
        if m.get("model3d"):                     # the 3D model against the footprint's holes (partlib_land.align_model)
            extra["model3d"] = m["model3d"]
        rows.append({**extra, "line": l["key"], "refs": l.get("refs", []), "mpn": l.get("mpn"),
                     "symbol": bool(m.get("symbol") or e.get("symbol")), "footprint": bool(m.get("footprint") or e.get("footprint")),
                     "step": bool(m.get("step") or e.get("step")), "model_source": e.get("model_source", ""),
                     "verify": e.get("verify", "unchecked"), "accepted": bool(e.get("accepted")),
                     "issues": "; ".join(issues) if m else e.get("issues", ""), "status": l["library"],
                     "ds_unreadable": _ds_unreadable(project, l, e),
                     "issue_list": issues, "issue_what": library_issue_labels(m), "source": m.get("source", ""), "build_status": m.get("status", ""), "built": bool(m.get("built")),
                     "vendor_zip": m.get("vendor_zip", ""), "package": l.get("package", ""),
                     "issue_plain": [plain_library_issue(t, bool(m.get("built"))) for t in issues]})
    return rows


if __name__ == "__main__":
    import oscompat
    oscompat.utf8_stdio()
    proj = sys.argv[1] if len(sys.argv) > 1 else workspace.default_project()
    lines = bom(proj)
    print(json.dumps({"totals": totals(lines), "lines": len(lines)}, indent=2))
