"""What the tool cannot do (F-LIM): one frozen list of 15 limits (REPORT.md, "Tool limits"), each either WORKING (and checkable) or REFUSED
at the control on its page with an open ledger item once the student meets it. A limit that exists only in chat text is a defect: when
the agent or a refusal says one in chat, `track_text` opens the item and the chat shows its id.

  status "works"    the tool does it; `evidence` names the code path that proves it (the old claim that it cannot is false).
  status "refused"  the page shows `says` + `instead` at the control; `hit` / `track_text` open the ledger item (kind "limit").
"""
import re
import sys

import ext

MAX_AUTO_SHEETS = 6      # a design that needs more sheets than this is not split by the tool: that is the student's call

LIMITS = [
    {"id": "L01", "title": "A document at a web address that cannot be fetched", "page": "sources", "control": "addurl", "status": "refused",
     "says": "The server could not download the document (the site may block automatic downloads, ask for a sign-in, or be unreachable).",
     "instead": "Save the PDF from your browser and add the file with Add file.",
     "match": r"could not fetch|fetch(?:ing)? (?:of )?(?:the )?(?:url|document|page)[^.\n]{0,40}(?:fail|cannot|can.t)"},
    {"id": "L02", "title": "Plane clearance rules in Altium", "page": "rules", "control": "add-extra-rule", "status": "refused",
     "says": "A plane clearance rule goes into the downloaded .RUL file, but 'Apply rules in Altium' cannot write it to the board yet. (A differential pair rule can be applied: it changes the board's own differential pair rule. Which net is the plane on an inner layer is set by the agent, from chat.)",
     "instead": "Import the downloaded .RUL in Altium (Design > Rules > Import Rules), or add the rule there by hand.",
     "match": r"plane ?clearance|kind of rule cannot be written"},
    {"id": "L03", "title": "JLC's own DFM verdict", "page": "checks", "control": "dfm-report", "status": "refused",
     "says": "JLC shows its DFM verdict only after you sign in on their site, so the tool cannot fetch it.",
     "instead": "Upload the Gerbers on JLC's page, save the JLCDFM report as a PDF, and add that PDF here.",
     "match": r"JLC(?:PCB)?'?s? (?:DFM|gerber viewer)[^.\n]{0,60}(?:sign[- ]?in|log[- ]?in)|(?:sign[- ]?in|log[- ]?in)[^.\n]{0,60}JLC"},
    {"id": "L04", "title": "Changing the layer stack", "page": "pcb", "control": "board-layers", "status": "works",
     "says": "The tool sets a 4-layer stack-up itself when the board is made for 4 layers (it adds the two inner layers).",
     "instead": "Choose the layer count in the Idea; Place and Route add the inner layers.",
     "evidence": "scripts/altium/bridge.py ensure_stack",
     "match": r"(?:cannot|can.t|unable to|not able to)\s+(?:change|add|set|modify|edit)\s+(?:the )?(?:number of |count of )?(?:layers?|layer count|stack)"},
    {"id": "L05", "title": "Reading some chips' pin tables (for example STM32)", "page": "bom", "control": "pins-confirm", "status": "refused",
     "says": "The pin checker cannot read this datasheet's pin table, so these pins stay 'not checked' until you confirm them.",
     "instead": "Open the datasheet page it shows and confirm the pins yourself.",
     "match": r"cannot parse (?:the )?pin table|pin table[^.\n]{0,40}(?:cannot|can.t|not) (?:be )?(?:read|parsed)"},
    {"id": "L06", "title": "Fixing footprints (thermal vias, courtyard, origin, 3D offset, hand-set paste windows)", "page": "bom", "control": "library-build",
     "status": "refused",
     "says": "The build already reduces the paste opening of an exposed pad to about 65 % in one opening (shown in the footprint preview). The tool does not edit a footprint after the library is built (thermal vias, courtyard, origin, 3D offset, or a paste split into windows), and a rebuild overwrites a hand fix.",
     "instead": "Fix it in the PcbLib in Altium after the last build, and keep that file.",
     "match": r"(?:cannot|can.t|does not|doesn.t) (?:edit|fix|change) (?:the )?(?:footprint|courtyard|paste|3D|origin)"},
    {"id": "L07", "title": "Placing a part next to a pin, or moving one part", "page": "pcb", "control": "place", "status": "refused",
     "says": "The placer places the whole board; it cannot put one part next to one pin or move a single part.",
     "instead": "Move the part in Altium, then press Check board.",
     "match": r"(?:cannot|can.t|no way to) (?:move|place) (?:a )?(?:single|one|individual) (?:part|component)|near[- ]a[- ]pin placement"},
    {"id": "L08", "title": "Tenting vias the tool did not draw, editing pads or mask, moving silk, deleting rules", "page": "pcb", "control": "route", "status": "refused",
     "says": "The tool tents the vias it draws, on both sides. Vias from an earlier route or drawn by hand, or changed afterwards, can stay open (the route says how many). It cannot edit a pad or its mask opening, move silkscreen, or delete a rule in Altium.",
     "instead": "If the saved board still has open vias, route again, or tent them in Altium: select one via, Find Similar Objects, then tick Tented on top and bottom in Properties. Do the other edits in Altium too, then press Check board.",
     "match": r"(?:cannot|can.t) (?:tent|edit (?:a )?pads?|move (?:the )?silk|delete (?:a )?rules?)"},
    {"id": "L09", "title": "90 ohm / differential pair routing", "page": "pcb", "control": "route", "status": "refused",
     "says": "The router tries to route the USB D+/D- pair coupled (same width, the gap kept on at least 70 % of the length, lengths kept close); if it does not fit, it routes them as two nets and says why. Other pairs named like X+/X-, X_P/X_N or XP/XN get the same try. After a route each pair is reported as routed as a pair (measured: same layer, gap kept, vias matched) or as NOT routed as a pair, with the reason. It does not control 90 ohm impedance.",
     "instead": "For a controlled impedance or another pair, route it by hand in Altium with an impedance profile, then press Check board.",
     "match": r"90 ?ohm|differential[- ]pair routing|controlled impedance"},
    {"id": "L10", "title": "Ports and nets that cross sheets", "page": "sch", "control": "draw", "status": "refused",
     "says": f"A design that needs up to {MAX_AUTO_SHEETS} sheets is split by section and drawn on several sheets; a net that runs between sheets keeps its name as a net label on each sheet, and Altium joins them by name. The drawer does not draw sheet symbols, ports or wires between sheets; a design that needs more than {MAX_AUTO_SHEETS} sheets, or a single section too big for one sheet, is refused with a plan.",
     "instead": "Draw that part by hand in Altium, or split the design as the plan says.",
     "match": r"cross[- ]sheet|(?:cannot|can.t) draw (?:a )?ports?|needs about \d+ sheets"},
    {"id": "L11", "title": "Compile and ERC in Altium", "page": "sch", "control": "draw", "status": "refused",
     "says": "The tool runs Altium's electrical rules check (ERC) on the drawn schematic and shows its result on the Schematic page; it cannot prove more than Altium's own ERC reports, and a Compile with the full Messages list is still done in Altium.",
     "instead": "Read the ERC result on the Schematic page; for the full list run Project > Compile in Altium and read the Messages panel.",
     "match": r"no (?:altium )?(?:compile|ERC)|(?:cannot|can.t) (?:run|do) (?:an? )?(?:compile|ERC)"},
    {"id": "L12", "title": "README file (the order note is generated)", "page": "outputs", "control": "outputs", "status": "refused",
     "says": "The tool cannot make a README: the outputs do not include one. The order note IS generated: exports/<project>_order-note.md, beside the Gerber zip, listing the layer count, via mask state read from the Gerbers, every finding, accepted risk, requirement and open DRC item by id.",
     "instead": "Use the generated order note; a README you write yourself.",
     "match": r"no (?:README|order[- ]note)|(?:cannot|can.t) (?:write|make) (?:a )?(?:README|order note)"},
    {"id": "L13", "title": "Keep-outs in the PcbLib", "page": "bom", "control": "library-build", "status": "refused",
     "says": "Keep-out areas are not stored in the PcbLib the tool builds, so they do not follow the footprint.",
     "instead": "Draw the keep-out on the board in Altium.",
     "match": r"keep-?outs? (?:are )?not (?:kept|stored|in the PcbLib)"},
    {"id": "L14", "title": "Updating one part of a drawn schematic", "page": "sch", "control": "draw", "status": "refused",
     "says": "There is no incremental update: changing one part means redrawing the sheet, which replaces what is drawn.",
     "instead": "Edit the one part in Altium by hand, or accept the redraw.",
     "match": r"no incremental|replace(?:s)? (?:the )?(?:main|sheet)[^.\n]{0,30}wipe"},
    {"id": "L15", "title": "JLC's assembly (PCBA) preview", "page": "outputs", "control": "jlc-order", "status": "refused",
     "says": "JLC's PCBA preview needs the board in a JLC cart, which only you can create on their site.",
     "instead": "Upload the Gerbers and the BOM/CPL on JLC's site and continue there.",
     "match": r"PCBA preview|JLC cart|in (?:a|the) (?:JLC )?cart"},
]
BY_ID = {x["id"]: x for x in LIMITS}
_NEG = re.compile(r"\b(?:cannot|can.t|can not|no|not|n.t|unable|without|does not|doesn.t|never|needs?|refused|could not)\b", re.I)
for _l in LIMITS:
    _l["rx"] = re.compile(_l["match"], re.I)


def public():
    return [{k: v for k, v in l.items() if k not in ("rx", "match")} for l in LIMITS]


def for_page(page):
    return [x for x in public() if x["page"] == page]


def key(limit_id):
    return f"limit:{limit_id}"


def hit(project, limit_id, context=""):
    """The student met this limit (a refused control, a failed fetch, a refused action): its ledger item is open. A limit that WORKS
    opens nothing. Returns the item or None."""
    import ledger
    lim = BY_ID[limit_id]
    if lim["status"] != "refused":
        return None
    detail = f"{lim['says']} {lim['instead']}" + (f" ({context})" if context else "")
    return ledger.add(project, key(limit_id), "limit", lim["title"], detail, page=lim["page"], source="tool limit",
                      severity="info", extra={"limit": limit_id})


def false_claims(text):
    """Limit ids whose WORKING status the text denies (the W26 case: 'cannot change layers'): the caller shows a correction."""
    return [l["id"] for l in LIMITS if l["status"] == "works" and l["rx"].search(str(text or ""))]


def track_text(project, text):
    """Limits that a text (an agent reply, a refusal) states: each one gets its item. Returns [item]. Never raises."""
    out = []
    try:
        sents = [x for x in re.split(r"(?<=[.!?])\s+|\n+", str(text or "")) if _NEG.search(x)]
        for l in LIMITS:
            if l["status"] == "refused" and any(l["rx"].search(x) for x in sents):
                it = hit(project, l["id"], "")
                if it:
                    out.append(it)
    except Exception as exc:       # noqa: BLE001
        print(f"(limits: not tracked: {type(exc).__name__}: {exc})", file=sys.stderr)
    return out


def correction(ids, lang="en"):
    """The line that corrects a false 'cannot' claim."""
    lines = [f"Correction: {BY_ID[i]['says']}" for i in ids if i in BY_ID]
    return " ".join(lines)


@ext.register("get")
def _get(handler, path, q):
    if path == "/api/limits":
        import ledger
        doc = ledger.view(handler.project())
        tracked = {i.get("limit"): i for i in doc["items"] if i.get("limit")}
        out = []
        for l in public():
            it = tracked.get(l["id"])
            out.append({**l, "item": ({"id": it["id"], "state": it["state"]} if it else None)})
        return {"limits": out}
    return None


@ext.register("post")
def _post(handler, path, body):
    if path != "/api/limits/hit":
        return None
    lid = str(body.get("id") or "")
    if lid not in BY_ID:
        raise ext.HTTPError(404, f"no limit {lid!r}")
    it = hit(handler.project(), lid, str(body.get("context") or "")[:200])
    return {"limit": lid, "item": ({"id": it["id"], "state": it["state"]} if it else None)}
