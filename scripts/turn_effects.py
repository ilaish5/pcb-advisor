"""W11: what a chat turn did to the project, said item by item at its end, and which actions a review turn may run.

A turn that came from a review chip (a suggestion the page offers: "What is wrong in ... and how do I fix it?") only answers or
proposes. `review_refusal` is the one place that decides it, so the chat path and the follow-up rounds read the same rule.
"""
import re

# what a review turn may do: say something, ask a question, add a step to the student's list. A proposal (a card the student decides on)
# is allowed too, but never applied by itself (the caller turns auto-apply off).
ANSWER_ONLY = {"chat.ask", "ledger.track", "idea.ready"}
PROPOSE_ONLY = {"bom.propose", "bom.delete", "net.set_current", "idea.diagram"}

# a typed question that asks nothing to be done. "Can you route the board?" is a request; "how do I fix it?" and "How do I move C3?" are questions:
# a question word or a trailing "?" makes it a review turn, unless it also orders (a polite request, "do it", or an order verb that starts the
# message or a later clause).
_ASKS = re.compile(r"\?\s*$|^\s*(?:what|why|how|which|where|when|who|should|is|are|does|do|explain|show me|tell me|list)\b|"
                   r"^\s*(?:איך|למה|מה|איזה|איזו|איפה|מתי|מי|כמה|האם|מדוע|הסבר)(?!\w)", re.I)
_ORDER_EN = (r"build|draw|place|route|create|make|add|run|generate|apply|import|replace|delete|remove|write|confirm|approve|start|send|order|export|"
             r"rebuild|redraw|re-?do|re-?route|re-?place|wipe|overwrite|move|swap|rotate|tidy|finish|update|change|fix|connect|rename")
_ORDER_HE = r"בנה|צייר|מקם|נתב|צור|הוסף|הרץ|מחק|הסר|אשר|שלח|תקן|החלף|הזז|שנה|סדר|חבר|ת(?:נתב|מקם|צייר|בנה|חליף|זיז|מחק|וסיף|ריץ|שנה|סדר|חבר|שלח|צור)"
_DOES = re.compile(r"\b(?:please|go ahead|do it|just do|(?:can|could|would|will) you|why don'?t you|you (?:fix|do|route|place|build)|"
                   r"(?:do|run|route|place|build|make|draw|fix|redo) (?:it|this|that|them) (?:for me|now)|fix (?:it|this|them) now)\b|"
                   r"(?:^|[.!;,\n]|\bthen\b|\band\b)\s*(?:" + _ORDER_EN + r")\b|"
                   r"בבקשה|תוכל|אתה יכול|את יכולה|למה שלא|"
                   r"(?:^|\s|[.!;,])(?:ואז |ו)?(?:" + _ORDER_HE + r")(?!\w)", re.I)


# The "Propose parts from the idea" button writes this text (ui/js/views/bom.js). The rule for the parts a board cannot work or be safe
# without sits deep in the long rules; live runs left parts out (A18). This note puts the same list next to the request for that turn.
PROPOSE_PARTS_TEXT = "Propose the parts for the confirmed idea."
PARTS_TURN_NOTE = (
    "[first parts turn. Before you send, go through this list for THIS idea. Each item that applies is a value-only card with role "
    "\"needed: ...\" and one line of why, in the same turn as the core parts: a programming header (an MCU that does not load firmware over "
    "USB on this board); for a rechargeable cell a charger with its charge input connector (not when an answer or the idea says it is "
    "charged outside) AND cell protection (needed even when it is charged outside); reverse-polarity protection as a P-FET on a cell or "
    "low-voltage rail; the input AND the output cap of each regulator on this board, one card each, value from its datasheet or "
    "\"(assumed)\". Cell protection is always TWO value-only cards, each with its own ref and a \"needed:\" role: the protection IC "
    "(DW01A-type) and its MOSFET (dual N-MOSFET, 8205A-type); the why line of both says the student can reject the MOSFET card if they "
    "later pick an IC with built-in FETs, or a pack that already has protection. Also the passives each IC's datasheet makes mandatory, as "
    "value lines with refs for the full count: decoupling caps per supply pin and the bulk cap; for each crystal its two load caps (value from "
    "the crystal's load capacitance and the datasheet formula, \"(assumed)\" if not read); the boot / reset strap resistors the datasheet or "
    "reference design requires (a BOOT0 pull-down, the NRST cap, and the like). Before you send, check the BOM against the idea: every "
    "requirement and diagram block has its parts and each count matches its role. In the reply say, in a few words, which of these you left out "
    "and why it does not apply.]\n\n")


def parts_turn_ask(text, generated, ask):
    """`ask` for the agent: with the needed-parts list in front when the button asked for the parts (its generated text, nothing typed)."""
    if generated and str(text or "").strip() == PROPOSE_PARTS_TEXT:
        return PARTS_TURN_NOTE + ask
    return ask


def is_review(text, chip=False, answer=False):
    """True for a message that asks and orders nothing: every suggestion chip, and a typed question with no order in it.
    An answer the student gave with a button to a question the agent asked (its question card, its Yes / No buttons) is their decision,
    never a question: the card's text repeats the agent's question mark ("<question>? <answer>")."""
    if answer:
        return False
    if chip:
        return True
    t = str(text or "").strip()
    return bool(_ASKS.search(t)) and not _DOES.search(t)


def review_refusal(kind):
    """None when a review turn may run this action, else the sentence for the refusal (it names the action)."""
    if kind in ANSWER_ONLY or kind in PROPOSE_ONLY:
        return None
    return f"{kind}: not run. You asked a question, so nothing was changed; say what you want done and it will be done then"


_WORDS = {
    "library.build": "built the library", "altium.create_project": "created the Altium project", "altium.skeleton": "drew the sheet frames",
    "altium.add_sheet": "added a sheet", "altium.add_pcb": "added the PcbDoc", "netlist.write": "wrote the netlist",
    "altium.draw_schematic": "drew the schematic", "altium.place_pcb": "placed the parts", "altium.route_pcb": "routed the board",
    "altium.import_rules": "imported the rules", "altium.run_outjob": "generated the outputs", "altium.run_drc": "checked the board",
    "idea.propose": "added a requirement", "idea.describe": "changed the description", "idea.confirm": "confirmed the idea",
    "bom.propose": "proposed a BOM change", "net.set_current": "proposed a net current", "idea.diagram": "proposed a diagram change",
    "idea.diagram.edit": "edited the diagram", "outjob.generate": "added the OutJob", "ledger.track": "added a step to your list",
    "idea.constrain": "proposed a constraint", "notes.write": "wrote in notes.md",
}
_WORDS_HE = {
    "library.build": "נבנתה הספרייה", "altium.create_project": "נוצר פרויקט Altium", "altium.skeleton": "נשרטטו מסגרות הדפים",
    "altium.add_sheet": "נוסף דף", "altium.add_pcb": "נוסף קובץ הלוח", "netlist.write": "נכתבה רשימת החיבורים",
    "altium.draw_schematic": "נשרטטה הסכמה", "altium.place_pcb": "מוקמו החלקים", "altium.route_pcb": "נותב הלוח",
    "altium.import_rules": "יובאו הכללים", "altium.run_outjob": "הופקו קבצי הפלט", "altium.run_drc": "נבדק הלוח",
    "idea.propose": "נוספה דרישה", "idea.describe": "שונה התיאור", "idea.confirm": "הרעיון אושר",
    "bom.propose": "הוצע שינוי ב-BOM", "net.set_current": "הוצע זרם לרשת", "idea.diagram": "הוצע שינוי בדיאגרמה",
    "idea.diagram.edit": "הדיאגרמה נערכה", "outjob.generate": "נוסף ה-OutJob", "ledger.track": "נוסף צעד לרשימה שלך",
    "idea.constrain": "הוצע אילוץ", "notes.write": "נכתב ב-notes.md",
}


# What did NOT run is named as the thing, never as the done verb ("routed the board" would read as if it had happened).
_NOT_RUN = {"altium.route_pcb": "routing the board", "altium.place_pcb": "placing the parts", "altium.draw_schematic": "drawing the schematic",
            "altium.run_outjob": "generating the outputs", "altium.run_drc": "checking the board", "library.build": "building the library",
            "altium.create_project": "creating the Altium project", "altium.skeleton": "drawing the sheet frames", "altium.add_sheet": "adding a sheet",
            "altium.add_pcb": "adding the PcbDoc", "netlist.write": "writing the netlist", "altium.import_rules": "importing the rules",
            "idea.propose": "adding a requirement", "idea.describe": "changing the description", "idea.confirm": "confirming the idea",
            "bom.propose": "proposing a BOM change", "net.set_current": "proposing a net current", "idea.diagram": "proposing a diagram change",
            "idea.diagram.edit": "editing the diagram", "outjob.generate": "adding the OutJob", "ledger.track": "adding a step to your list",
            "idea.constrain": "proposing a constraint", "notes.write": "writing in notes.md"}


_NOT_RUN_HE = {"altium.route_pcb": "ניתוב הלוח", "altium.place_pcb": "מיקום החלקים", "altium.draw_schematic": "שרטוט הסכמה",
               "altium.run_outjob": "הפקת קבצי הפלט", "altium.run_drc": "בדיקת הלוח", "library.build": "בניית הספרייה",
               "altium.create_project": "יצירת פרויקט Altium", "altium.skeleton": "שרטוט מסגרות הדפים", "altium.add_sheet": "הוספת דף",
               "altium.add_pcb": "הוספת קובץ הלוח", "netlist.write": "כתיבת רשימת החיבורים", "altium.import_rules": "ייבוא הכללים",
               "idea.propose": "הוספת דרישה", "idea.describe": "שינוי התיאור", "idea.confirm": "אישור הרעיון", "bom.propose": "הצעת שינוי ב-BOM",
               "net.set_current": "הצעת זרם לרשת", "idea.diagram": "הצעת שינוי בדיאגרמה", "idea.diagram.edit": "עריכת הדיאגרמה",
               "outjob.generate": "הוספת ה-OutJob", "ledger.track": "הוספת צעד לרשימה שלך", "idea.constrain": "הצעת אילוץ",
               "notes.write": "כתיבה ב-notes.md"}


def _not_run(kind, lang):
    """The name of what did not run: the thing itself ("routing the board" / "ניתוב הלוח"), never the done verb."""
    return (_NOT_RUN_HE.get(kind) if lang == "he" else _NOT_RUN.get(kind)) or _label(kind, lang)


def _iso(t):
    """Text of another language inside a Hebrew line is wrapped in a bidi isolate, so the line does not reorder around it."""
    return "\u2068" + t + "\u2069"


def _why(rest):
    """The reason of a refusal, in the student's words: "not run." is dropped (the line already says it), the rest is kept up to a word
    boundary, never cut to nothing."""
    r = re.sub(r"^\s*not run\.?\s*", "", str(rest or "").strip(), flags=re.I).replace("\n", " ")
    if len(r) > 220:
        r = r[:220].rsplit(" ", 1)[0] + " ..."
    return r.rstrip(". ") or "not run"


def _refused_item(r, lang):
    """One "did not run" item. In Hebrew a "<sheet> refused: <reason>" reason shows the sheet as "(דף <sheet>)", as the red box does."""
    kind, _, rest = str(r).partition(":")
    why = _why(rest)
    if lang != "he":
        return _not_run(kind.strip(), lang) + " (" + why + ")"
    sh = re.match(r"([\w.\-]+) refused:\s*(.*)$", why, re.I | re.S)
    sheet, why = (" (דף " + _iso(sh.group(1)) + ")", sh.group(2)) if sh else ("", why)
    return _not_run(kind.strip(), lang) + sheet + " (" + _iso(why) + ")"


def _label(kind, lang):
    if lang == "he" and kind in _WORDS_HE:
        return _WORDS_HE[kind]
    return _WORDS.get(kind) or re.sub(r"[._]+", " ", str(kind)).strip()      # an unknown kind is its name in words, never "idea.constrain"


def items(applied):
    """[(kind, detail)] of what the applied list records, in order: the server's own records, not the agent's text."""
    out = []
    for x in applied or []:
        kind, _, rest = str(x).partition(":")
        kind = kind.strip()
        if not kind or kind in ("bom.check", "chat.ask", "idea.ready"):
            continue
        out.append((kind, rest.strip()))
    return out


def _grouped(did, lang):
    """One phrase per distinct change: the same change 13 times is "added a requirement (x13)", never 13 copies of the phrase."""
    order, count = [], {}
    cards = sum(1 for k, _ in did if k.startswith("bom.propose"))
    for k, d in did:
        if k.startswith("bom.propose") and cards > 1:      # C13: 27 cards are one phrase with the count, never 27 copies naming each part
            ph = f"proposed {cards} BOM changes" if lang != "he" else f"הוצעו {cards} שינויים ב-BOM"
            if ph not in count:
                order.append(ph)
                count[ph] = 1
            continue
        ph = _label(k, lang) + (f" ({d.split(chr(10))[0][:60]})" if d and k.startswith("bom.propose") else "")
        if k == "netlist.write" and d:           # N7: the sheet the netlist was written for, from the record ("netlist.write:<sheet>[, notes]")
            sheet = re.split(r"[,\s(]", d.strip(), maxsplit=1)[0]
            if sheet:
                ph += f" (sheet {sheet})" if lang != "he" else f" (דף {_iso(sheet)})"
        if ph not in count:
            order.append(ph)
        count[ph] = count.get(ph, 0) + 1
    return [ph + (f" (x{count[ph]})" if count[ph] > 1 else "") for ph in order]


def text(applied, refused, lang="en", stopped=False, review=False, tracked=None):
    """The end line of a turn: every change by name, every action that did not run by name and reason. "" when nothing was done and
    nothing refused (a plain answer needs no such line)."""
    did = items(applied)
    parts = []
    refused = [r for r in refused or [] if not re.match(r"\s*(?:Other files changed while the agent worked|changed while the agent worked)", str(r), re.I)]      # a notice about other files is not a step that failed (H8)
    if did:
        names = "; ".join(_grouped(did, lang))
        parts.append(("Changed in this turn: " if lang != "he" else "השתנה בתור הזה: ") + names + ".")
    elif tracked:
        pass       # the reply already says "Tracked on your Findings list: ..." : a finding was written, so never "nothing was changed"
    elif stopped or review or refused:
        parts.append("Nothing was changed in this turn." if lang != "he" else "לא השתנה דבר בתור הזה.")
    if refused:
        nm = "; ".join(_refused_item(r, lang) for r in refused[:12])
        parts.append(("Did not run: " if lang != "he" else "לא רץ: ") + nm + ("" if len(refused) <= 12 else (f" and {len(refused) - 12} more" if lang != "he" else f" ועוד {len(refused) - 12}")) + ".")
    if stopped:
        parts.append("You pressed Stop: nothing started after it." if lang != "he" else "לחצת עצור: שום דבר לא התחיל אחרי זה.")
    return " ".join(parts)


# ---- F1: the turn contract. Small deterministic checks on the agent's turn BEFORE its actions are applied. A failed check sends the turn back
# to the agent once, with the exact finding; the student sees only the repaired turn. It never loops and never blocks: when the second turn
# fails as well (or does not come), the turn shows with one quiet line. A new "the agent should have..." is one more check function here.
_TALK_ONLY = {"ledger.track"}
_INVITES_REPLY = re.compile(r"\bor tell me\b|\bsay so\b|\btell me (?:exactly )?what\b", re.I)    # a button text that allows a reply in words       # a step on the student's list is not the action the button asked for


def _action_kinds(res):
    return [str(a.get("type") or "") for a in (res or {}).get("actions") or [] if isinstance(a, dict)]


def check_only_talked(text, generated, review, res):
    """A button asked the agent to act (its generated text, not a question) and the turn carries no action, or only ledger.track."""
    if not generated or review or is_review(text) or _INVITES_REPLY.search(str(text or "")):
        return []
    if set(_action_kinds(res)) - _TALK_ONLY:
        return []
    return ["the student pressed a button that asks you to act, and your turn has no action" + (" except ledger.track" if _action_kinds(res) else "")
            + ": send the action that does what the message asks (a proposal card, the netlist, the drawing, ...), or chat.ask when you need "
              "the student's decision. Only when no action can do it, say why in one sentence"]


def _card_counted(ch, line, row=None):
    """(role, refs) a card stands for once the store has taken it (store.propose_bom): the line's own role and refs when the card does not
    change them, a new line keyed by a designator ("R1") is that one part, and a qty adds parts to it (live 16/12 C14: R1, C3, D2 ... sent
    with a role and no refs were never judged, and their cards came out with "check the quantity")."""
    role = ch.get("role") if "role" in ch else (row or (None, None))[0]
    refs = ch.get("refs") if isinstance(ch.get("refs"), list) and ch.get("refs") else list((row or (None, None))[1] or [])
    if not refs and re.fullmatch(r"[A-Za-z]+\d+", line):
        refs = [line]
    want = ch.get("qty")
    want = int(want) if isinstance(want, str) and want.strip().isdigit() else want
    if isinstance(want, int) and not isinstance(want, bool) and want > len(refs) and refs:
        prefix = re.match(r"[A-Za-z]*", str(refs[0])).group(0)
        refs = refs + [f"{prefix}#{i}" for i in range(want - len(refs))]      # numbered by the store; only how many counts here
    return role, refs


def check_counts(res, rows=()):
    """A bom.propose card whose quantity (its refs) disagrees with its own role / reason / note. Only a card that carries both its role and
    its refs is judged: a missed finding costs less than a wrong re-run. `rows`: (key, role, refs) of the BOM lines, for parts another line holds."""
    import qty_text
    import role_refs
    cards = [a for a in (res or {}).get("actions") or [] if isinstance(a, dict) and a.get("type") == "bom.propose" and isinstance(a.get("changes"), dict)]
    out = []
    have = {k: (r, f) for k, r, f in rows or []}
    for a in cards:
        ch, line = a["changes"], str(a.get("line") or "")
        role, refs = _card_counted(ch, line, have.get(line))
        if not (isinstance(role, str) and role.strip() and isinstance(refs, list) and refs):
            continue
        others = {k: (r, f) for k, r, f in rows or [] if k != line}
        for b in cards:
            if b is not a and b.get("line") and b.get("line") != line:
                old = others.get(b["line"], (None, None))
                others[b["line"]] = (b["changes"].get("role", old[0]), b["changes"].get("refs", old[1]))
        reason = str(a.get("reason") or "")
        try:
            note = role_refs.count_warning(line, role, reason, refs, list(others.values())) or \
                qty_text.warning(role, " ".join(str(x) for x in (reason, ch.get("note")) if x), refs)
        except Exception:          # noqa: BLE001 - a check that cannot run says nothing
            note = ""
        if note:
            out.append(f"card for line {line}: {note}. Send the card with every ref the text counts, or correct the text")
    return out


def _cards(res):
    """The turn's BOM cards: every bom.propose with changes, and every bom.delete (a delete changes the BOM as much as a card does)."""
    import role_refs
    return [a for a in (res or {}).get("actions") or [] if isinstance(a, dict) and (
        (a.get("type") == "bom.propose" and isinstance(a.get("changes"), dict)) or (a.get("type") == "bom.delete" and role_refs.delete_of(a)))]


# the student's own words ask for a removal: "delete C5", "remove the load caps", "I don't need the LED"; Hebrew: delete / remove / take off /
# without / not needed, whole words only (a word that only holds those letters, as "cables" or "research", is not one)
_ASKS_DELETE = re.compile(r"\b(?:delete|deleting|remove|removing|drop|get rid of|take (?:out|off)|without|no need for|(?:do not|don[’']?t) need)\b"
                          "|\\b(?:\u05de\u05d7\u05e7|\u05dc\u05de\u05d7\u05d5\u05e7|\u05ea\u05de\u05d7\u05e7|\u05ea\u05de\u05d7\u05e7\u05d9|\u05ea\u05de\u05d7\u05e7\u05d5|\u05de\u05d7\u05e7\u05d5|\u05e0\u05de\u05d7\u05e7|\u05d4\u05e1\u05e8|\u05dc\u05d4\u05e1\u05d9\u05e8|\u05ea\u05e1\u05d9\u05e8|\u05ea\u05e1\u05d9\u05e8\u05d9|\u05ea\u05e1\u05d9\u05e8\u05d5|\u05d4\u05e1\u05d9\u05e8\u05d5|\u05d4\u05d5\u05e8\u05d3|\u05dc\u05d4\u05d5\u05e8\u05d9\u05d3|\u05ea\u05d5\u05e8\u05d9\u05d3|\u05ea\u05d5\u05e8\u05d9\u05d3\u05d9|\u05ea\u05d5\u05e8\u05d9\u05d3\u05d5|\u05d4\u05d5\u05e8\u05d9\u05d3\u05d5|\u05d1\u05dc\u05d9|\u05dc\u05d0 \u05e6\u05e8\u05d9\u05da|\u05dc\u05d0 \u05e6\u05e8\u05d9\u05db\u05d4|\u05dc\u05d0 \u05e6\u05e8\u05d9\u05db\u05d9\u05dd)\\b", re.I)
_KEEP_ASKED = re.compile(r"\b(?:do not|don[’']?t|never|keep)\s+(?:\w+\s+)?(?:delete|remove|drop)\b"
                         "|\\b(?:\u05d0\u05dc \u05ea\u05de\u05d7\u05e7|\u05d0\u05dc \u05ea\u05de\u05d7\u05e7\u05d9|\u05d0\u05dc \u05ea\u05e1\u05d9\u05e8|\u05d0\u05dc \u05ea\u05e1\u05d9\u05e8\u05d9|\u05d0\u05dc \u05ea\u05d5\u05e8\u05d9\u05d3|\u05d0\u05dc \u05ea\u05d5\u05e8\u05d9\u05d3\u05d9|\u05dc\u05d0 \u05dc\u05de\u05d7\u05d5\u05e7|\u05dc\u05d0 \u05dc\u05d4\u05e1\u05d9\u05e8|\u05dc\u05d0 \u05dc\u05d4\u05d5\u05e8\u05d9\u05d3|\u05ea\u05e9\u05d0\u05d9\u05e8|\u05ea\u05e9\u05d0\u05d9\u05e8\u05d9|\u05dc\u05d4\u05e9\u05d0\u05d9\u05e8)\\b", re.I)


def asks_delete(text, generated=False):
    """True when the student's own typed words ask to delete or remove something: a delete in that turn is theirs and is never fought.
    A button's text (generated) is not the student's words; "don't delete" / "keep" is not a request to delete."""
    t = str(text or "")
    return not generated and bool(_ASKS_DELETE.search(t)) and not _KEEP_ASKED.search(t)


def check_complete(res, lines=(), decap=None, asked_delete=False):
    """After BOM cards (bom.propose / bom.delete): a gap the cards leave in the BOM that it did not have before: an IC supply pin the datasheet
    says needs decoupling with no fitting cap (`decap(lines)` -> [(key, text[, n missing])] or [text], fails closed), a crystal without its two
    load caps. Gaps are compared by KEY (the ref), not by text: a turn that narrows a gap is progress, not a new gap. A delete of the agent's
    that takes a needed part off counts as well, also when the gap was there before and the delete widens it (more missing for that IC, fewer
    load caps). `asked_delete`: the student asked for a delete in plain words: the turn's deletes are the baseline, never fought; the other
    cards are still judged. Strap resistors are judged by the placer / schematic review: whether a strap pin needs a resistor at all (or is
    tied straight to a rail, or driven by another part) is in the netlist, not the BOM. Only NEW gaps count; a gap the BOM already had is not
    the turn's."""
    import role_refs
    cards = _cards(res)
    if not cards:
        return []
    dels = [a for a in cards if role_refs.delete_of(a)]
    before = role_refs.apply_cards(lines, dels) if asked_delete and dels else list(lines or [])
    after = role_refs.apply_cards(lines, cards)
    widen = bool(dels) and not asked_delete           # the agent's own delete: a gap it widens is the turn's
    tail = ". Add the missing parts in this same turn as value-only cards with role \"needed: ...\"" + (
        ", or do not delete a part the BOM still needs (delete only what the student asked for)" if widen else "")
    out = []
    try:                           # a crystal gap is new when there was none, or the load caps did not grow
        xb, cb = role_refs.crystal_counts(before)
        xa, ca = role_refs.crystal_counts(after)
        was_gap = bool(xb) and cb < 2 * xb
        grew = xa > xb and ca - cb < 2 * (xa - xb)         # crystals were added without their caps
        if xa and ca < 2 * xa and (not was_gap or grew or (widen and ca < cb)):
            out.append(f"incomplete BOM: the BOM has {xa} crystal(s) and {ca} load capacitor(s): each crystal needs two" + tail)
    except Exception:              # noqa: BLE001 - a check that cannot run says nothing
        pass
    try:
        def keyed(gs):
            return [(g + (None,))[:3] if isinstance(g, tuple) else (g, g, None) for g in gs]
        old = {k: n for k, _t, n in keyed((decap or (lambda _l: []))(before))}
        for k, t, n in keyed(decap(after) if decap else []):
            if k not in old or (widen and n is not None and old[k] is not None and n > old[k]):
                out.append(f"incomplete BOM: {t}" + tail)
    except Exception:              # noqa: BLE001
        pass
    return out


def contract_findings(text, generated, review, res, rows=(), second=False, lines=(), decap=None):
    """Every finding of the contract for this turn ([] = the turn may be shown). Never raises. `second`: the repair turn, which is not
    judged on whether it acted."""
    out = []
    checks = [lambda: check_counts(res, rows), lambda: check_complete(res, lines, decap, asks_delete(text, generated))]
    if not second:
        checks.insert(0, lambda: check_only_talked(text, generated, review, res))
    for check in checks:
        try:
            out.extend(check())
        except Exception:          # noqa: BLE001 - a broken check never costs the turn
            pass
    return out


def repair_note(findings):
    """The short note in front of the same request for the one repair turn."""
    return ("[the server checked your answer to the message below and did NOT show it or apply it. Findings:\n"
            + "\n".join(f"- {f}" for f in findings[:8])
            + "\nAnswer the message again, complete and corrected: the full reply and ALL the actions (nothing of the first answer was kept). "
              "Do not mention this note.]\n\n")


def run_contract(res, check, rerun, check2=None):
    """(res to show, findings still open, reran). `check(res)` -> findings; `rerun(note)` -> the second result. At most one re-run; a
    re-run that raises, errors or is cut short keeps the first turn. A turn the engine did not finish cleanly is not judged at all."""
    if not isinstance(res, dict) or res.get("error") or res.get("partial") or res.get("parse_refused") or res.get("denied"):
        return res, [], False
    found = check(res)
    if not found:
        return res, [], False
    try:
        res2 = rerun(repair_note(found))
    except Exception:              # noqa: BLE001 - the student still gets the first turn
        return res, found, True
    if not isinstance(res2, dict) or res2.get("error") or res2.get("partial"):
        return res, found, True
    try:                           # the turn's time is both runs
        res2["seconds"] = round(float(res.get("seconds") or 0) + float(res2.get("seconds") or 0), 1)
    except (TypeError, ValueError):
        pass
    return res2, (check2 or check)(res2), True


def contract_line(lang="en"):
    """The one quiet line under a turn that still fails its own check after the repair turn."""
    if lang == "he":
        return "הערה: בדיקה אוטומטית של התשובה הזו לא עברה גם אחרי ניסיון תיקון אחד. כדאי לבדוק אותה לפני שממשיכים."
    return "Note: an automatic check of this answer still did not pass after one repair try. Look it over before you go on."
