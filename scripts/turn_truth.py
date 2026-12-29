"""
The closing text of a reply checked against what the server really did (W3, ledger rows 31 and 39).

The agent writes its text BEFORE its actions run, so the text can say a number or a promise the server then contradicts. The server's
applied / refused records are the truth; this module appends short correction lines to the stored text, and rewrites only the number in the
first sentence that counts cards (when that is unambiguous):
  - a count of BOM cards / lines that differs from the cards this turn really created (row 39);
  - a promise of work "in the next reply" (or "I will now ...") when nothing ran: the student is told that nothing ran and why (row 31),
    in neutral words ("Stopped" is said only when the student pressed Stop); a reply that already says so gets no line.
"""
import re

from names_text import names_list

_SENT = re.compile(r"[^.!?\n]+[.!?]?")
_CARD_NOUN = r"(?:cards?|proposals?|כרטיסים|כרטיס|הצעות)"
_LINE_NOUN = r"(?:lines?|rows?|שורות|שורה)"
_CLAIM = re.compile(rf"(?<![\w.])(\d{{1,3}})\s+(?:new\s+|BOM\s+|more\s+)*({_CARD_NOUN}|{_LINE_NOUN})(?!\w)", re.I)
# verb forms only, on word boundaries: "You have 3 proposals waiting" / "3 updates" are nouns, not a claim of work done
_VERB = re.compile(r"\b(?:propos(?:e|ed|es|ing)|picked|chose|selected|listed|suggested|add(?:ed|ing|s)?|creat(?:e|ed|es|ing)|queue[ds]?|queuing|sent|wrote|put|updat(?:e|ed|ing))\b"
                   r"|הצעתי|בחרתי|הוספתי|יצרתי|שלחתי|עדכנתי", re.I)
_LINE_CTX = re.compile(r"\bBOM\b|propos|cards?|כרטיס|הצע", re.I)

# a deferral the agent cannot keep (its next turn only happens when the student writes again) ...
_DEFER = re.compile(r"\b(?:next|following)\s+(?:reply|message|turn|answer)\b|\bin\s+my\s+next\b|\bonce\s+you\s+(?:write|say|reply)\b"
                    r"|בתשובה הבאה|בהודעה הבאה|בתור הבא|בתגובה הבאה", re.I)
# ... or work announced as under way / about to start
_NOW = re.compile(r"\bI(?:'ll|\s+will|\s+am\s+going\s+to)\s+(?:now\s+)?(?:draw|place|route|build|write|send|run|create|generate|import)\b"
                  r"|\bI(?:'m|\s+am)\s+(?:now\s+)?(?:re-?)?(?:drawing|placing|routing|building|writing|sending|running|creating|generating|importing)\b"
                  r"|\bnow\s+(?:drawing|placing|routing|building)\b|\b(?:drawing|placing|routing)\b[^.!?\n]{0,40}\bnow\b"
                  # E2E 20/12 #8: "routing it again", "re-routing now", "re-placing the parts": an action under way, said without "I'm"
                  # (only as the sentence's own statement: its start, or after "OK," / "so" / "now"; "press Draw to start drawing it again" is an instruction)
                  r"|(?:^\s*|[,;:]\s*|\b(?:ok(?:ay)?|so|now|then|alright)\s+)(?:re-?)?(?:drawing|placing|routing)\b(?:\s+(?:it|them|the\s+\w+|all|everything))?\s+(?:again|now)\b"
                  r"|מצייר עכשיו|אצייר עכשיו|אשלח עכשיו|אבנה עכשיו|אמקם עכשיו|אנתב עכשיו", re.I)


def n_cards(applied, proposals, live=None):
    """How many BOM cards the turn really created: bom.propose records, else all proposals. `live` (when the server knows it) is how many of
    those cards the BOM page still shows: a card the agent replaced in the same turn has a record but is gone from the page, and the page is the truth."""
    n = sum(1 for x in applied or [] if str(x).startswith("bom.propose:"))
    if n and live is not None:
        return live
    return n or len(proposals or [])


def _card_claims(reply, real):
    """[(sentence_offset, m)] for each sentence of the reply that states a count of cards created this turn."""
    out = []
    text = str(reply or "")
    for sm in _SENT.finditer(text):
        sent = sm.group(0)
        if not _VERB.search(sent):
            continue
        found = []
        for m in _CLAIM.finditer(sent):
            noun = m.group(2).lower()
            is_card = re.fullmatch(_CARD_NOUN, noun, re.I) is not None
            about_cards = bool(real) and re.search(r"\ball\s+$", sent[:m.start()], re.I) is not None
            if not is_card and not _LINE_CTX.search(sent) and not about_cards:
                continue                    # "40 lines of text", "the 12 rows": not about this turn's cards
            found.append(m)
        if found:
            out.append((sm.start(), sent, found))
    return out


_TOTAL = re.compile(r"\b(?:in total|altogether|so far|overall|in all|total|remaining|rest of|other|another|further|additional|extra)\b|בסך הכול|עד כה", re.I)


_SIZE_SAID = re.compile(r"\b(about|around|roughly|approximately|~)\s*(\d+(?:\.\d+)?)\s*(?:x|\u00d7)\s*(\d+(?:\.\d+)?)\s*mm", re.I)


def fix_board_size(reply, recommended):
    """E2E 21/12 (c): a size the agent says ("about 55 x 45 mm") is the server's number (board_size_advice.recommended_mm, the one the Layout
    page's button sets), never its own: a different "about W x H mm" in the reply is replaced by it. No server number: the reply stays."""
    if not reply or not recommended or len(recommended) != 2:
        return reply
    w, h = float(recommended[0]), float(recommended[1])

    def one(m):
        before = m.string[max(0, m.start() - 60):m.start()].lower()
        if not re.search(r"board|outline|pcb|\u05dc\u05d5\u05d7", before):      # only a size said of the board: "the module is about 18 x 10 mm" stays
            return m.group(0)
        a, b = float(m.group(2)), float(m.group(3))
        if (abs(a - w) < 0.5 and abs(b - h) < 0.5) or (abs(a - h) < 0.5 and abs(b - w) < 0.5):
            return m.group(0)
        return f"{m.group(1)} {w:g} x {h:g} mm"
    return _SIZE_SAID.sub(one, reply)


def fix_card_counts(reply, applied, proposals, live=None):
    """The reply with its card count replaced by the number of cards the turn really created (the text was written before the actions ran).
    Only when it is unambiguous: exactly ONE sentence of the reply counts cards (a breakdown with a total later is left alone), it has one count,
    names no total ("in total", "so far") and promises no later work.
    Anything else is left alone and gets the correction line. Unchanged when no card was created."""
    real = n_cards(applied, proposals, live)
    text = str(reply or "")
    claims = _card_claims(text, real)
    if not real or len(claims) != 1:
        return text
    o, sent, found = claims[0]
    if len(found) != 1 or _TOTAL.search(sent) or _DEFER.search(sent) or _NOW.search(sent):
        return text
    m = found[0]
    if int(m.group(1)) == real:
        return text
    a, b = o + m.start(1), o + m.end(1)
    na, nb = o + m.start(2), o + m.end(2)
    noun = m.group(2)
    if real == 1 and noun.lower() in _SINGULAR:
        noun = _SINGULAR[noun.lower()]
    elif real != 1 and noun.lower() in _PLURAL:
        noun = _PLURAL[noun.lower()]
    return text[:a] + str(real) + text[b:na] + noun + text[nb:]


_SINGULAR = {"cards": "card", "proposals": "proposal", "lines": "line", "rows": "row", "כרטיסים": "כרטיס", "שורות": "שורה"}
_PLURAL = {v: k for k, v in _SINGULAR.items()}


def card_correction(reply, applied, proposals, lang="en", live=None):
    """'' or one line when the reply says it created N cards / BOM lines and the server created another number."""
    real = n_cards(applied, proposals, live)
    for sent in _SENT.findall(str(reply or "")):
        if not _VERB.search(sent):
            continue
        for m in _CLAIM.finditer(sent):
            noun = m.group(2).lower()
            is_card = re.fullmatch(_CARD_NOUN, noun, re.I) is not None
            # "I picked all 11 lines" in a turn that made BOM cards: "all N lines" is about those cards even without the word BOM
            about_cards = bool(real) and re.search(r"\ball\s+$", sent[:m.start()], re.I) is not None
            if not is_card and not _LINE_CTX.search(sent) and not about_cards:
                continue                    # "40 lines of text", "the 12 rows": not about this turn's cards
            if int(m.group(1)) != real:
                return (msg("fix_n", lang, real=real, s="s" if real != 1 else "", said=m.group(1)) if real
                        else msg("fix_0", lang, said=m.group(1)))
    return ""


# W8: a number the reply states about the BOM itself ("The BOM now has 51 parts") is compared with the BOM as it reads now. Only a sentence about the
# BOM TOTAL is checked: it names the BOM (the word BOM or bill of materials), a clause with no verb of this turn's work states the count of parts or
# lines, and the count is not about a subset ("2 parts without a datasheet", "3 lines that need a code").
_STATE_BOM = re.compile(r"\bBOM\b|bill of materials|ה-?BOM|רשימת (?:ה)?חלקים|\byou(?:'ve|\s+now|\s+currently|\s+already)?\s+have\s+\d", re.I)
_STATE_VERB = re.compile(r"\b(?:has|have|had|holds?|contains?|totals?|totalling|lists?|now|currently|altogether|in total|consists? of|comes? to|is|are)\b"
                         r"|יש|כולל|מכיל|עומד|כעת|עכשיו", re.I)
_NOUN_PARTS = r"(?:parts?|components?|pieces?|items?|חלקים|רכיבים|פריטים)"
_NOUN_LINES = r"(?:BOM\s+)?(?:lines?|rows?|שורות|שורה)"
_STATE_PARTS = re.compile(r"(?<![\w.])(\d{1,4})\s+(?:different\s+|distinct\s+|physical\s+|total\s+)?" + _NOUN_PARTS + r"(?!\w)", re.I)
_STATE_LINES = re.compile(r"(?<![\w.])(\d{1,4})\s+" + _NOUN_LINES + r"(?!\w)", re.I)
# "Total parts in the BOM: 51." / "Number of lines: 28": the noun first, the number after
_STATE_TOTAL = re.compile(r"\b(?:total|count|number)\s+(?:of\s+)?(" + _NOUN_PARTS + "|" + _NOUN_LINES + r")\b[^.!?\n\d]{0,30}?:?\s*(?<![\w.])(\d{1,4})(?!\w|\.\d|\s*(?:%|mm|mil|v|k|m|uf|nf|pf)\b)", re.I)
# a count about a SUBSET of the BOM, said right after the noun or before the number
_SUBSET_AFTER = re.compile(r"^\s*(?:(?:that|which|who|still|not|without|with|missing|lacking|need|needs|waiting|pending|marked|flagged|have no|has no|"
                           r"of which|from|on|in stock|out of stock|unmatched|unchecked|dnp|nobuy|per|for|where|whose|have|has|to|left|ready|placed|approved|(?:are|is|were)\s+(?:missing|without|not|still|waiting|pending|unmatched|out))\b|\()", re.I)
_SUBSET_BEFORE = re.compile(r"\b(?:only|just|about|of the|of which|another|more|extra|new|additional|other|remaining|missing|unmatched|unchecked)\s+$", re.I)

# what the BOM would have after an approval, and what is only proposed, is not a count of the BOM now. Read in the clause that holds the count:
# "the cards are below, and the BOM now has 51 parts" still states a total
_NOT_NOW = re.compile(r"\b(?:will|would|(?:after|once|when|if)\b[^.!?\n]{0,40}\bapprov\w*|propos\w*|suggest\w*|cards?|(?:wait|waits|waiting|pending)\b[^.!?\n]{0,20}\bapprov\w*|for (?:you|your) (?:to )?approv\w*)\b"
                      r"|יהי(?:ה|ו)|אחרי ה?אישור|לאחר ה?אישור|אם תאשר|כשתאשר|לאישור|מוצע|הצע|כרטיס", re.I)
# ... and a condition said in the clause before it ("When you approve the cards, the BOM has 21 parts"); "after you approved" is the past
_IF_APPROVED = re.compile(r"\b(?:after|once|when|if)\b[^.!?\n]{0,40}\bapprove\b|\b(?:once|when|if)\b[^.!?\n]{0,40}\bapproved\b|\bafter\b[^.!?\n]{0,40}\b(?:approval|approving)\b"
                          r"|אחרי ה?אישור|לאחר ה?אישור|אם תאשר|כשתאשר", re.I)
_PRESENT = re.compile(r"\b(?:now|currently|already)\b|כעת|עכשיו", re.I)


# A count that is only the OBJECT of its clause states no total, although the sentence around it can sound like one ("Next: approve the cards, and
# check the 4 parts' pins on the BOM page"): the owner of something else ("the 4 parts' pins"), or what an instruction to the student is about
# ("check the pins of the 4 parts in the BOM"). Only while nothing before the number states anything: "check the BOM: it now has 4 parts" and
# "review all 51 parts" are still totals.
_OWNER_AFTER = re.compile(r"^['\u2019]s?\s+\w", re.I)
_ASKS = re.compile(r"^[\s*_>-]*(?:[^:;.!?]{0,24}:[\s*_]*)?(?:(?:please|now|then|also|first|finally|next)\s+)*(?:check|verify|confirm|review|approve|"
                   r"accept|compare|look\s+(?:at|over)|read|open|decide|answer|fix)\b", re.I)


def _only_object(clause, m):
    """Whether the count `m` of the clause is what something else is said about, not a statement of how many the BOM has."""
    before = clause[:m.start()]
    asks = _ASKS.match(before)
    said = before[asks.end():] if asks else before
    if _STATE_VERB.search(said):
        return False
    if _OWNER_AFTER.match(clause[m.end():]):
        return True
    return bool(asks) and ":" not in said and not _STATE_BOM.search(said) and not re.search(r"\b(?:all|every)\b", said, re.I)


def _sentences(text):
    return [x for x in re.split(r"(?<=[.!?])\s+|\n+", str(text or "")) if x.strip()]


def bom_state_correction(reply, facts, lang="en"):
    """'' or one line: the reply states a part / line count of the BOM that differs from the BOM now. facts = {"parts": n, "lines": m}."""
    if not facts or "parts" not in facts:
        return ""
    for sent in _sentences(reply):
        if not _STATE_BOM.search(sent):
            continue
        stateful = bool(_STATE_VERB.search(sent)) or ":" in sent or bool(re.search(r"\btotal\b", sent, re.I))
        before = ""
        for clause in re.split(r";|,|\bso\b|\bbut\b|\band\b|\bthen\b", sent, flags=re.I):      # work done in one clause never hides a count in the next
            future = _NOT_NOW.search(clause) or (_IF_APPROVED.search(before) and not _PRESENT.search(clause))
            before = clause
            if _VERB.search(clause) or future:
                continue
            if not stateful:
                continue
            found = []
            for pat, key in ((_STATE_PARTS, "parts"), (_STATE_LINES, "lines")):
                for m in pat.finditer(clause):
                    if _SUBSET_AFTER.match(clause[m.end():]) or _SUBSET_BEFORE.search(clause[:m.start()]) or _only_object(clause, m):
                        continue
                    found.append((key, int(m.group(1))))
            for m in _STATE_TOTAL.finditer(clause):
                key = "parts" if re.match(_NOUN_PARTS, m.group(1), re.I) else "lines"
                found.append((key, int(m.group(2))))
            for key, said in found:
                if key in facts and said != facts[key]:
                    return msg("fix_state", lang, parts=facts["parts"], lines=facts["lines"], said=said, what=key)
    return ""


# UX 16: "the BOM covers every block" / "nothing is missing": no check proves a BOM complete, so the reply's claim gets one line saying so.
_COMPLETE = re.compile(r"\bBOM\b[^.!?\n]{0,40}?\b(?:covers?\s+(?:every|all|each)\b|is\s+(?:now\s+)?complete\b)|\bcovers?\s+(?:every|all|each)\s+(?:of\s+the\s+)?blocks?\b"
                       r"|\bnothing\s+(?:else\s+)?(?:is\s+)?missing\b|מכס(?:ה|ים) את כל ה?(?:בלוקים|בלוק)|לא חסר (?:כלום|שום דבר)", re.I)
_SCOPE = re.compile(r"\bBOM\b|bill of materials|\b(?:parts?|components?|blocks?)\b|חלק|רכיב|בלוק", re.I)      # "nothing is missing from the outputs" is not about the BOM
_DOUBT = re.compile(r"\?|\b(?:not|cannot|whether|if|once|when|until|before)\b|n't\b|האם|אם ", re.I)


def complete_correction(reply, facts, lang="en"):
    """'' or one line: the reply says the BOM is complete. facts = the BOM's (no BOM, no line)."""
    if not (facts or {}).get("lines"):
        return ""
    return msg("fix_complete", lang) if any(_COMPLETE.search(s) and _SCOPE.search(s) and not _DOUBT.search(s) for s in _sentences(reply)) else ""


# UX 25: "I read the IC pins against their datasheets": only the pin check says which pins were checked, so the claim is answered with it.
_PINS_CLAIM = re.compile(r"\bI(?:'ve| have)?\s+(?:also\s+|already\s+)?(?:read|checked|verified|compared|confirmed|matched|took|taken)\b"
                         r"|\bpin(?:s|outs?| numbers?| names?)\b[^.!?\n]{0,60}?\b(?:are|were|have been|was|is)\s+(?:all\s+)?(?:read|checked|verified|compared|confirmed|taken)\b"
                         r"|\bpin(?:s|outs?)\b[^.!?\n]{0,40}?\bmatch(?:es)?\b|(?:קראתי|בדקתי|אימתתי|השוויתי)", re.I)
_PINS_WORD = re.compile(r"\bpin(?:s|outs?)?\b|פינ|רגל", re.I)
_SHEET_DOC = re.compile(r"data\s?sheets?|דפי? ה?נתונים|דף ה?נתונים", re.I)


def pins_claim_correction(reply, facts, lang="en"):
    """'' or one line: the reply says pins were read / checked against datasheets while facts["pins_unchecked"] (refs the pin check has
    not confirmed) is not empty. A sentence that names designators is held to those; one that names none, to all of them."""
    unchecked = (facts or {}).get("pins_unchecked") or []
    if not unchecked:
        return ""
    for sent in _sentences(reply):
        if not (_PINS_CLAIM.search(sent) and _PINS_WORD.search(sent) and _SHEET_DOC.search(sent)) or _DOUBT.search(sent):
            continue
        named = set(re.findall(r"\b[A-Z]{1,3}\d+\b", sent))
        for a, lo, b, hi in re.findall(r"\b([A-Z]{1,3})(\d+)\s*-\s*([A-Z]{1,3})?(\d+)\b", sent):       # U1-U6
            if not lo or (b and b != a) or int(hi) - int(lo) > 200:
                continue
            named |= {f"{a}{n}" for n in range(int(lo), int(hi) + 1)}
        refs = [r for r in unchecked if r in named] if named else list(unchecked)
        if refs:
            return msg("fix_pins", lang, refs=names_list(refs, 12))
    return ""


# F-D: a price the reply ties to a quantity ("at 5 boards it is $0.41") is the unit price of the break the supply log recorded for it.
_PRICE = re.compile(r"\$\s?(\d+(?:\.\d+)?)")
_AT_QTY = re.compile(r"\b(?:at|for|per|x)\s+(\d{1,6})\s*(?:boards?|pcs|pieces?|units?|parts?|pc|sets?|qty)\b|\bqty\s*(?:of\s*)?(\d{1,6})\b|\b(\d{1,6})\s*(?:boards?|pcs|pieces?|units?)\s*(?:price|break)", re.I)


def price_break_correction(reply, facts, lang="en"):
    """'' or one line: the reply gives a price for N units, but the supply log's matching price was quoted for another break.
    facts["prices"] = [{"unit_price", "qty_break", "mpn"}]."""
    prices = (facts or {}).get("prices") or []
    if not prices:
        return ""
    for sent in re.split(r"(?<=[.!?])\s+|\n+", str(reply or "")):        # a decimal point does not end the sentence
        q = _AT_QTY.search(sent)
        if not q:
            continue
        asked = int(next(g for g in q.groups() if g))
        for m in _PRICE.finditer(sent):
            val = float(m.group(1))
            for p in prices:
                try:
                    same = abs(float(p["unit_price"]) - val) < 0.00051
                except (TypeError, ValueError):
                    continue
                if same and p.get("qty_break") not in (None, asked):
                    return msg("fix_break", lang, price=m.group(0).replace(" ", ""), asked=asked, mpn=p.get("mpn") or "the part", got=p["qty_break"])
    return ""


# W2: "Updated the description / the idea" while that text still names a value the project no longer has.
_UPDATED = re.compile(r"\b(?:updated?|refreshed?|synced?|synchroni[sz]ed|revised|corrected|fixed|swapped|replaced|changed)\b|עודכנ|עדכנתי|תוקנ|תיקנתי", re.I)
_UPDATED_WHAT = re.compile(r"\b(?:description|goal|idea|diagram|block diagram|draft|text|everywhere|all (?:the )?places|all your fixes|everything)\b|תיאור|דיאגרמה|רעיון|טיוטה", re.I)


def stale_correction(reply, facts, lang="en"):
    """'' or one line: the reply says the description / diagram is updated while facts["stale"] (idea_stale.marks) still lists values it names
    that differ from the project now."""
    marks = (facts or {}).get("stale") or []
    if not marks:
        return ""
    for sent in _SENT.findall(str(reply or "")):
        if _UPDATED.search(sent) and _UPDATED_WHAT.search(sent):
            what = "; ".join(f"{m['field']}: {m['said']} (now {m['now']})" for m in marks[:5])
            ev = (facts or {}).get("stale_evidence") or {}          # the A10 record of the check (idea_stale.evidence): what was read
            if ev.get("texts"):
                what += f" [checked {len(ev['texts'])} text(s) against the BOM {str(ev.get('bom_sha256') or '')[:8]}]"
            return msg("fix_stale", lang, n=len(marks), what=what)
    return ""


def diagram_claim_correction(reply, applied, refused, lang="en"):
    """'' or one line: the reply says the diagram is updated while its edit was refused and no edit ran."""
    if not any(_DIAG_REFUSAL.match(str(r).strip()) for r in refused or []):
        return ""
    if any(str(a).startswith(("idea.diagram.edit", "idea.diagram")) for a in applied or []):
        return ""
    for sent in _SENT.findall(str(reply or "")):
        if _UPDATED.search(sent) and _UPDATED_WHAT.search(sent) and not _NOT_DONE.search(sent):
            return msg("fix_diagram", lang)
    return ""


def promises_work(reply, applied, proposals):
    """True when the reply promises work it did not do: a deferral to a later reply (always), or "I will now / I'm drawing" with
    nothing applied this turn. A negated sentence ("I'm not drawing anything now") promises nothing."""
    text = str(reply or "")
    if _DEFER.search(text):
        return True
    return any(_NOW.search(sn) and not _NEGATED.search(sn) for sn in _SENT_SPLIT.split(text)) and not (applied or proposals)


# 20/12: the reply itself says that nothing was done / started / run this turn (or that it could not do it): a line that says it again adds nothing
_HE_NOT = "(?<![\u05d0-\u05ea])(?:\u05dc\u05d0|\u05d0\u05d9\u05df|\u05e9\u05d5\u05dd)(?![\u05d0-\u05ea])"          # lo / ein / shum
_NEGATED = re.compile(r"\b(?:not|never|no|nothing|cannot|unable)\b|n't\b|" + _HE_NOT, re.I)
_HE_DID = ("\u05d4\u05ea\u05d7\u05dc\u05ea\u05d9|\u05e6\u05d9\u05d9\u05e8\u05ea\u05d9|\u05d4\u05e8\u05e6\u05ea\u05d9|\u05d9\u05db\u05d5\u05dc|\u05d9\u05db\u05d5\u05dc\u05d4|"
           "\u05d9\u05db\u05dc\u05ea\u05d9|\u05e8\u05e5|\u05d1\u05d5\u05e6\u05e2|\u05e6\u05d5\u05d9\u05e8|\u05d4\u05ea\u05d7\u05d9\u05dc|\u05e7\u05e8\u05d4")      # started, drew, ran, can, could, ran, done, drawn, began, happened
_SAYS_NOTHING_RAN = re.compile(
    r"\b(?:nothing|no\s+(?:action|change|step|command|tool)s?)\b[^.!?\n]{0,60}?\b(?:ran|run|running|started|done|drawn|placed|routed|changed|sent|happened|applied|executed|built|created)\b|"
    r"\b(?:I|we)(?:\s+have\s+not|\s+haven't|'ve\s+not|\s+did\s+not|\s+didn't|\s+could\s+not|\s+couldn't|\s+cannot|\s+can't|\s+can\s+not|\s+was\s+unable\s+to|\s+am\s+unable\s+to|"
    r"\s+am\s+not\s+able\s+to|'m\s+not\s+able\s+to|\s+was\s+not\s+able\s+to)\s+(?:\w+\s+){0,2}?(?:start|draw|place|route|run|do|build|send|make|change|create|generate|import|write|apply|execute)\w*\b|"
    r"\bnot\s+(?:been\s+)?(?:started|drawn|placed|routed|run|done|sent|applied|built|created)\b|"
    "(?<![\u05d0-\u05ea])(?:\u05dc\u05d0|\u05e9\u05d5\u05dd \u05d3\u05d1\u05e8 \u05dc\u05d0)\\s+(?:" + _HE_DID + ")(?![\u05d0-\u05ea])", re.I)


def says_nothing_ran(reply):
    """True when the reply already tells the student that nothing was done this turn (or that it could not do it)."""
    return bool(_SAYS_NOTHING_RAN.search(str(reply or "")))


# 20/12: a reply that says an Altium draw / place / route happened or is happening, checked against THIS turn's own records (applied / refused):
# the claim's verb is the one the promise check already reads (_PROMISE_VERB), the truth is whether that action's record is in `applied`.
_ALTIUM_KIND = {"draw": "altium.draw_schematic", "plac": "altium.place_pcb", "rout": "altium.route_pcb"}


def _claimed_kinds(reply):
    """The Altium action kinds the reply states as done or under way (a sentence with "I'm drawing", "now routing", "I placed the parts" ...)."""
    out = []
    done = set(done_sentences(reply))
    for sent in _SENT_SPLIT.split(str(reply or "")):
        if not sent.strip() or not ((_NOW.search(sent) and not _NEGATED.search(sent)) or sent in done):       # "I'm not drawing now" claims nothing
            continue
        for m in _PROMISE_VERB.finditer(sent):
            word = m.group(0).lower()
            key = _HE_VERB.get(word) or next((k for k in _PROMISE_WORDS if word.startswith(k)), None)
            if key in _ALTIUM_KIND and _ALTIUM_KIND[key] not in out:
                out.append(_ALTIUM_KIND[key])
    return out


def altium_claim_correction(reply, applied, refused, lang="en"):
    """'' or one line per claimed Altium action that this turn did not do: the reply says it draws / placed / routes in Altium, and no record
    of that action is in `applied` (it was refused, or never sent). The reason is the server's own refusal of that action when there is one."""
    ran = {str(a).split(":", 1)[0].strip() for a in applied or []}
    out = []
    for kind in _claimed_kinds(reply):
        if kind in ran:
            continue
        why = next((str(r).split(":", 1)[1] for r in refused or [] if str(r).split(":", 1)[0].strip() == kind and ":" in str(r)), "")
        why = re.sub(r"^\s*not run\.?\s*", "", why.strip(), flags=re.I).replace("\n", " ")
        if len(why) > 200:
            why = why[:200].rsplit(" ", 1)[0] + " ..."
        what = _ALTIUM_WORDS[kind][1 if lang == "he" else 0]
        out.append(msg("fix_altium_why" if why else "fix_altium", lang, what=what, why=why.rstrip(". ")))
    return " ".join(out)


_ALTIUM_WORDS = {"altium.draw_schematic": ("the schematic was not drawn", "הסכמה לא צוירה"), "altium.place_pcb": ("the parts were not placed", "החלקים לא מוקמו"),
                 "altium.route_pcb": ("the board was not routed", "הלוח לא נותב")}


# the server's own lines, in the student's language (one small table: key -> {lang: text})
MSG = {
    "external_chat": {"en": "Nothing in this tool answers chat while Settings > Engine is set to External agent. Your message is saved for an agent outside the tool that works in the project folder. To chat here, open Settings, then Engine, and pick an engine that can run.",
                      "he": "כשהמנוע ב-Settings > Engine מוגדר כ-External agent, שום דבר בכלי הזה לא עונה בצ'אט. ההודעה שלך נשמרה עבור סוכן מחוץ לכלי שעובד בתיקיית הפרויקט. כדי לשוחח כאן, פתח/י Settings, אחר כך Engine, ובחר/י מנוע שיכול לרוץ."},
    "fix_n": {"en": "(Correction: this turn created {real} BOM card{s}, not {said}; the cards below are the truth)",
              "he": "(תיקון: בתור הזה נוצרו {real} כרטיסי BOM, לא {said}; הכרטיסים למטה הם האמת)"},
    "fix_0": {"en": "(Correction: this turn created no BOM cards, not {said})",
              "he": "(תיקון: בתור הזה לא נוצרו כרטיסי BOM, לא {said})"},
    "fix_state": {"en": "(Correction: the BOM now has {parts} parts on {lines} lines, not {said} {what}; the BOM page is the truth)",
                  "he": "(תיקון: ב-BOM יש עכשיו {parts} חלקים ב-{lines} שורות, לא {said}; עמוד ה-BOM הוא האמת)"},
    "fix_complete": {"en": "(Note: no check proves the BOM is complete; a part's support parts are confirmed only where its datasheet was read)",
                     "he": "(הערה: שום בדיקה לא מוכיחה שה-BOM שלם; רכיבי העזר של חלק מאומתים רק כשדף הנתונים שלו נקרא)"},
    "fix_pins": {"en": "(Correction: the pin check has not confirmed the pins of {refs} against a datasheet; treat them as unchecked)",
                 "he": "(תיקון: בדיקת הפינים לא אישרה את הפינים של {refs} מול דף נתונים; יש להתייחס אליהם כלא בדוקים)"},
    "fix_stale": {"en": "(Correction: not everything is updated; {n} value(s) in the description or diagram are out of date: {what}; the Idea page marks them)",
                  "he": "(תיקון: לא הכול עודכן; {n} ערכים בתיאור או בדיאגרמה לא מעודכנים: {what}; עמוד הרעיון מסמן אותם)"},
    "fix_break": {"en": "(Correction: {price} for {mpn} is the price at a break of {got} pieces in the supply log, not at {asked}; the price at {asked} was not checked)",
                  "he": "(תיקון: {price} עבור {mpn} הוא המחיר במדרגה של {got} יחידות ביומן הספקים, לא ב-{asked}; המחיר ב-{asked} לא נבדק)"},
    "nothing": {"en": "no action was sent with this reply, so nothing ran; write again or press the button",
                "he": "לא נשלחה פעולה עם התשובה הזו, אז שום דבר לא רץ; כתוב שוב או לחץ על הכפתור"},
    "cards_done": {"en": "{n} BOM cards proposed", "he": "{n} כרטיסי BOM הוצעו"},
    "card_done_1": {"en": "1 BOM card proposed", "he": "כרטיס BOM אחד הוצע"},
    "stopped": {"en": "(Note: {why})", "he": "(הערה: {why})"},          # 20/12: nothing ran; neutral words, "Stopped" is said only for a real Stop (chat.js)
    "partial": {"en": "(Done: {done}. Not done: {todo}; {hint})", "he": "(בוצע: {done}. לא בוצע: {todo}; {hint})"},
    "hint_verb": {"en": "say '{verb} it'", "he": "כתוב לי להמשיך"},
    "hint": {"en": "say 'go on'", "he": "כתוב לי להמשיך"},
    "todo_any": {"en": "what the reply promised next", "he": "מה שהתשובה הבטיחה לאחר מכן"},
    "diagram_refused": {"en": "The diagram was not changed: one edit named something that is not on the diagram, so none of that batch was applied. Ask again and I will redo the whole edit",
                        "he": "הדיאגרמה לא שונתה: אחת העריכות התייחסה למשהו שאינו בדיאגרמה, ולכן שום חלק מהקבוצה לא הוחל. בקש/י שוב ואבצע את כל העריכה מחדש"},
    "diagram_invalid": {"en": "The diagram was not changed: one edit was not valid, so none of that batch was applied. Ask again and I will redo the whole edit",
                         "he": "הדיאגרמה לא שונתה: אחת העריכות לא תקינה, ולכן שום חלק מהקבוצה לא הוחל. בקש/י שוב ואבצע את כל העריכה מחדש"},
    "fix_diagram": {"en": "(Correction: the diagram was not changed this turn; the edit was refused)",
                    "he": "(תיקון: הדיאגרמה לא שונתה בתור הזה; העריכה נדחתה)"},
    "fix_altium": {"en": "(Correction: {what} in Altium this turn; no such action ran)",
                   "he": "(תיקון: {what} באלטיום בתור הזה; פעולה כזו לא רצה)"},
    "fix_altium_why": {"en": "(Correction: {what} in Altium this turn; it was refused: {why})",
                       "he": "(תיקון: {what} באלטיום בתור הזה; הפעולה נדחתה: {why})"},
    "not_applied": {"en": "(Not applied: {what})", "he": "(לא הוחל: {what})"},
    "not_run": {"en": "(Not run: {what})", "he": "(לא הורץ: {what})"},
    "followup_no_actions": {"en": "this reply could not make changes ({what}); write again or press the button",
                            "he": "התשובה הזו לא יכלה לבצע שינויים ({what}); כתוב שוב או לחץ על הכפתור"},
    "followup_not_run": {"en": "this was the agent's short answer to a refusal, and such an answer can only explain, never start a step, so nothing it describes was done ({what}). {how}",
                         "he": "זו הייתה תשובה קצרה של הסוכן לסירוב, ותשובה כזו רק מסבירה ולא מפעילה שלב, ולכן שום דבר שהיא מתארת לא בוצע ({what}). {how}"},
    "followup_press": {"en": "To do it now, press {buttons}, or write again and ask for it", "he": "כדי לעשות את זה עכשיו, לחץ על {buttons}, או כתוב שוב ובקש"},
    "followup_write": {"en": "To do it now, write again and ask for it", "he": "כדי לעשות את זה עכשיו, כתוב שוב ובקש"},
    "denied_not_rerun": {"en": "the denied command was not run again; no script ran in this reply",
                         "he": "הפקודה שנדחתה לא הורצה שוב; אף סקריפט לא רץ בתשובה הזו"},
    "schematic_ask": {"en": "Parts chosen. Draw an example schematic?", "he": "הרכיבים נבחרו. לצייר סכמה לדוגמה?"},
    "schematic_nopn": {"en": "{n} BOM line(s) have no part number yet: {refs}.",
                       "he": "ל-{n} שורות ב-BOM אין עדיין מספר חלק: {refs}."},
    "schematic_nopn_ph": {"en": " If we draw now, the ones with no package either are drawn as placeholders, without a real symbol: {prefs}.",
                          "he": " אם נצייר עכשיו, השורות שגם בלי חבילה (package) יצוירו כרכיבים זמניים (placeholder) בלי סימבול אמיתי: {prefs}."},
    "schematic_short_row": {"en": "{line}: the role says {n} parts, the lines with this role hold {have}.", "he": "{line}: התפקיד מדבר על {n} חלקים, בשורות עם התפקיד הזה יש {have}."},
    "schematic_short_tail": {"en": "Add the missing parts and I'll ask about the drawing.", "he": "צריך להוסיף את החלקים החסרים, ואז אשאל על הציור."},
    "nopn_ask": {"en": "I can search JLC for them before we draw. Find the missing part numbers first?",
                 "he": "אפשר לחפש אותם ב-JLC לפני הציור. למצוא קודם את מספרי החלק החסרים?"},
    "nopn_ask_q": {"en": "Find the missing part numbers first?", "he": "למצוא קודם את מספרי החלק החסרים?"},
    "nopn_ask_yes": {"en": "Find the missing part numbers ({n})", "he": "חיפוש מספרי החלק החסרים ({n})"},
    "nopn_ask_no": {"en": "Draw the schematic anyway", "he": "לצייר את הסכמה בכל זאת"},
    "schematic_ask_q": {"en": "Draw an example schematic?", "he": "לצייר סכמה לדוגמה?"},
    "schematic_ask_yes": {"en": "Yes, draw it", "he": "כן, תצייר"},
    "schematic_ask_no": {"en": "Not yet", "he": "עוד לא"},
    "acts_none": {"en": "No action ran in this reply", "he": "לא רצה שום פעולה בתשובה הזו"},
    "fix_constraint": {"en": "(Note: a constraint change is only proposed. Place and the checks read the saved idea until you press Confirm idea on the Idea page)",
                       "he": "(הערה: שינוי באילוץ רק הוצע. Place והבדיקות קוראים את הרעיון השמור עד שתלחץ Save בדף הרעיון)"},
    "fix_button_off": {"en": "(Note: \"{label}\" is greyed out on the page right now, so it cannot be pressed yet. {why}.)",
                       "he": "(הערה: הכפתור \"{label}\" אפור בדף כרגע ואי אפשר ללחוץ עליו עדיין. {why}.)"},
    "no_followup": {"en": "the follow-up that was to fix this could not start", "he": "תשובת ההמשך שהייתה אמורה לתקן את זה לא יכלה להתחיל"},
}
# what an applied record means in words, by its kind (the part before ":")
_DONE = {
    "library.build": ("library built", "הספרייה נבנתה"), "netlist.write": ("sheet {n} written", "גיליון {n} נכתב"),
    "altium.create_project": ("project created", "הפרויקט נוצר"), "altium.import_rules": ("rules imported", "הכללים יובאו"),
    "altium.draw_schematic": ("sheet drawn", "הגיליון צויר"), "altium.place_pcb": ("parts placed", "החלקים הונחו"),
    "altium.route_pcb": ("routed", "הניתוב בוצע"), "altium.run_outjob": ("outputs generated", "הפלטים נוצרו"),
    "altium.run_drc": ("DRC run", "ה-DRC רץ"),
    "altium.run_erc": ("schematic checked in Altium", "הסכמה נבדקה באלטיום"),
}
# what a dropped follow-up action would have done, in plain words (English, Hebrew); an unknown kind is "a change"
_DROPPED = {"bom.propose": ("BOM cards", "כרטיסי BOM"), "bom.delete": ("BOM cards", "כרטיסי BOM"), "library.build": ("building the library", "בניית הספרייה"),
            "netlist.write": ("writing the sheet", "כתיבת הגיליון"), "altium.create_project": ("creating the project", "יצירת הפרויקט"),
            "altium.import_rules": ("importing the rules", "ייבוא הכללים"), "altium.draw_schematic": ("drawing the sheet", "ציור הגיליון"),
            "altium.place_pcb": ("placing the parts", "מיקום החלקים"), "altium.route_pcb": ("routing", "ניתוב"),
            "altium.run_outjob": ("generating the outputs", "יצירת הפלטים"), "altium.run_drc": ("running DRC", "הרצת DRC"),
            "altium.run_erc": ("checking the schematic", "בדיקת הסכמה")}


# E2E 20/12 #8: the button on the page that does what a dropped follow-up action would have done: (button label, page) as the page says them
_DROPPED_BUTTON = {"altium.route_pcb": ("Route board", "Layout"), "altium.place_pcb": ("Place parts", "Layout"),
                   "altium.draw_schematic": ("Draw in Altium", "Schematic"), "altium.run_outjob": ("Generate outputs in Altium", "Outputs"),
                   "altium.run_drc": ("Check board", "Layout"), "altium.run_erc": ("Check in Altium", "Schematic"),
                   "altium.import_rules": ("Apply rules in Altium", "Rules"), "library.build": ("Build library", "BOM")}
_ON_PAGE = {"he": "{b} בעמוד {p}", "en": "{b} on the {p} page"}


def dropped_not_run(kinds, lang="en"):
    """The plain reason for the "(Not run: ...)" line of a text-only follow-up whose actions were dropped: why it could not run (a follow-up
    note explains only) and what to press, by the page's own button labels; a kind with no button says to write again. No internal ids, and
    never the bare "a change" of an unknown kind when a known one is there."""
    he = lang == "he"
    known = [k for k in kinds or [] if str(k) in _DROPPED]
    words = dropped_words(known, lang) if known else ("השינוי שהוא תיאר" if he else "the change it described")
    buttons = []
    for k in known:
        b = _DROPPED_BUTTON.get(str(k))
        if b and (one := _ON_PAGE["he" if he else "en"].format(b=f'"{b[0]}"', p=b[1])) not in buttons:
            buttons.append(one)
    how = msg("followup_press", lang, buttons=(" או " if he else " or ").join(buttons)) if buttons else msg("followup_write", lang)
    return msg("followup_not_run", lang, what=words, how=how)


def dropped_words(kinds, lang="en"):
    """Plain words for the action kinds a text-only follow-up dropped (no internal ids), deduplicated, in order."""
    out = []
    for k in kinds or []:
        w = _DROPPED.get(str(k), ("a change", "שינוי"))[1 if lang == "he" else 0]
        if w not in out:
            out.append(w)
    return ", ".join(out)


# a promised verb -> (gerund, imperative, Hebrew gerund)
_PROMISE_VERB = re.compile(r"\b(draw|plac|rout(?:e|ing)|build|writ|send|run|creat|generat|import)\w*|(?:מצייר|אצייר)|(?:אשלח)|(?:אבנה)|(?:אמקם)|(?:אנתב)", re.I)
_PROMISE_WORDS = {"draw": ("drawing", "draw", "ציור"), "plac": ("placing", "place", "מיקום"), "rout": ("routing", "route", "ניתוב"),
                  "build": ("building", "build", "בנייה"), "writ": ("writing", "write", "כתיבה"), "send": ("sending", "send", "שליחה"),
                  "run": ("running", "run", "הרצה"), "creat": ("creating", "create", "יצירה"),
                  "generat": ("generating", "generate", "יצירה"), "import": ("importing", "import", "ייבוא")}
_HE_VERB = {"מצייר": "draw", "אצייר": "draw", "אשלח": "send", "אבנה": "build", "אמקם": "plac", "אנתב": "rout"}


def msg(key, lang="en", **kw):
    row = MSG[key]
    return row.get(lang if lang in row else "en").format(**kw)


def _ran(applied, lang):
    """Short labels of what really ran this turn (dedup, in order); pending proposals and checks do not count."""
    out = []
    for x in applied or []:
        x = str(x)
        kind, _, rest = x.partition(":")
        kind = kind.strip()
        if kind in ("bom.check", "bom.propose") or not kind:
            continue
        en, he = _DONE.get(kind, (kind, kind))
        label = (he if lang == "he" else en).replace("{n}", (rest.strip().split()[0] if rest.strip() else "?"))
        if label not in out:
            out.append(label)
    return out


def _promised(reply):
    m = None
    for sent in _SENT.findall(str(reply or "")):
        if _DEFER.search(sent) or _NOW.search(sent):          # the verb of the promise, not of what was already done
            m = _PROMISE_VERB.search(sent)
            if m:
                break
    if not m:
        return None
    word = m.group(0).lower()
    key = _HE_VERB.get(word) or next((k for k in _PROMISE_WORDS if word.startswith(k)), None)
    return key


# a reply that names a stage artifact gets the line of fact below; a wrong trigger only adds a true sentence (it judges no wording of a claim)
_HE_PRE = "(?<![\u05d0-\u05ea])[\u05d4\u05d5\u05d1\u05dc\u05db\u05e9]{0,2}"
_STAGE = re.compile(r"\b(?:schematics?|sheets?|placement|placed|routing|routed|DRC|ERC|librar(?:y|ies)|gerbers?|outjob|(?:output|fabrication|production) files?)\b|"
                    + _HE_PRE + "(?:\u05e1\u05db\u05de\u05d4|\u05e1\u05db\u05de\u05d8\u05d9\\w*|\u05d2\u05d9\u05dc\u05d9\u05d5\u05df|\u05d2\u05d9\u05dc\u05d9\u05d5\u05e0\u05d5\u05ea|"
                    "\u05e0\u05d9\u05ea\u05d5\u05d1|\u05e0\u05d5\u05ea\u05d1\\w*|\u05de\u05e0\u05d5\u05ea\u05d1\\w*|\u05d4\u05d5\u05e0\u05d7\u05d5|\u05de\u05d9\u05e7\u05d5\u05dd \u05d4\u05d7\u05dc\u05e7\u05d9\u05dd|"
                    "\u05e1\u05e4\u05e8\u05d9\u05d9\u05d4|\u05e1\u05e4\u05e8\u05d9\u05d5\u05ea|\u05d2\u05e8\u05d1\u05e8|\u05e7\u05d1\u05e6\u05d9 (?:\u05e4\u05dc\u05d8|\u05d9\u05d9\u05e6\u05d5\u05e8))(?![\u05d0-\u05ea])", re.I)
_EN_ACT = r"(?:drew|drawn|placed|routed|updated|ran|generated|built|exported|wrote|written|added|created|checked|finished|completed|saved|rebuilt|redrew|re-?routed)"
_DONE_EN = re.compile(r"\b(?:I|we)(?:'ve|'ve| have)?\s+(?:\w+\s+)?" + _EN_ACT + r"\b|"
                      r"\b(?:is|are|was|were|has been|have been|now)\s+(?:now\s+|all\s+)?(?:" + _EN_ACT + r"|done|complete|clean|green)\b|"
                      r"\b(?:DRC|ERC)\b[^.!?\n]{0,20}\b(?:passes|passed|clean|green|ran|done)\b|\b(?:exported|generated|rebuilt)\b", re.I)
_DONE_HE = re.compile(_HE_PRE + "(?:\u05e6\u05d9\u05d9\u05e8\u05ea\u05d9|\u05d4\u05e0\u05d7\u05ea\u05d9|\u05e0\u05d9\u05ea\u05d1\u05ea\u05d9|\u05e2\u05d3\u05db\u05e0\u05ea\u05d9|\u05d4\u05e8\u05e6\u05ea\u05d9|\u05d1\u05e0\u05d9\u05ea\u05d9|\u05d9\u05e6\u05e8\u05ea\u05d9|"
                      "\u05d9\u05d9\u05e6\u05d0\u05ea\u05d9|\u05e6\u05d5\u05d9\u05e8\\w*|\u05e0\u05d5\u05ea\u05d1\\w*|\u05d4\u05d5\u05e0\u05d7\\w*|\u05e2\u05d5\u05d3\u05db\u05e0\\w*|\u05e0\u05d1\u05e0\u05ea\u05d4|\u05e0\u05d1\u05e0\u05d4|"
                      "\u05e0\u05d5\u05e6\u05e8\\w*|\u05e0\u05e7\u05d9|\u05e2\u05d1\u05e8|\u05d1\u05d5\u05e6\u05e2\\w*)(?![\u05d0-\u05ea])")
# not stated as done: a negation, a future or an instruction, a condition, a question
_NOT_DONE = re.compile(r"\b(?:not|no|never|yet|without|isn't|hasn't|haven't|doesn't|didn't|don't|can't|cannot|will|shall|should|can|could|would|may|next|if|when|once|before|ask me|tell me|"
                       r"press|click|want|need|wipes?|overwrit\w+|replaces?|deletes?|removes?|to (?:draw|place|route|update|run|build|generate)|you|your choice|let me|let's)\b|\?|"
                       + _HE_PRE + "(?:\u05dc\u05d0|\u05e2\u05d3\u05d9\u05d9\u05df|\u05d0\u05d9\u05df|\u05d1\u05dc\u05d9|\u05d0\u05e4\u05e9\u05e8|\u05dc\u05d7\u05e5|\u05d4\u05d1\u05d0|\u05d0\u05dd|\u05e8\u05d5\u05e6\u05d4|\u05d0\u05e6\u05d9\u05d9\u05e8|\u05d0\u05e2\u05d3\u05db\u05df|\u05d0\u05e0\u05ea\u05d1|\u05d0\u05d1\u05e0\u05d4)(?![\u05d0-\u05ea])", re.I)
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def done_sentences(reply):
    """The sentences that state stage work AS DONE: one sentence holds a stage artifact word and a completion form (I drew, is routed,
    DRC is clean, ציירתי, צוירה), and no negation, future, instruction, condition or question."""
    return [sn for sn in _SENT_SPLIT.split(str(reply or "")) if sn.strip()
            and _STAGE.search(sn) and (_DONE_EN.search(sn) or _DONE_HE.search(sn)) and not _NOT_DONE.search(sn)]


def names_stage(reply):
    return bool(done_sentences(reply))


def actions_line(reply, applied, lang="en"):
    """A fact built only from the turn's records: "No action ran in this reply" when the reply names a stage artifact and nothing was applied.
    "" otherwise: when actions did run, the chips under the message already list them."""
    if not names_stage(reply) or any(str(a).strip() for a in applied or []):
        return ""
    return msg("acts_none", lang)


_FILE_NOTICE = re.compile(r"^(?:Other files changed while the agent worked|changed while the agent worked)", re.I)


def real_refusals(refused):
    """The refusals that mean something failed: a note that other files changed while the agent worked is a notice, not a failure (H8)."""
    return [r for r in refused or [] if not _FILE_NOTICE.match(str(r).strip())]


_DIAG_REFUSAL = re.compile(r"^idea\.diagram\.edit\s*:", re.I)
_NOT_FOUND = re.compile(r"\b(?:shape|frame|connector) \S+ not found\b", re.I)


def plain_refusal(r, lang="en"):
    """A refusal as a sentence for the student: the internal "idea.diagram.edit: shape x not found" never reaches the chat."""
    r = str(r).strip()
    if _DIAG_REFUSAL.match(r):
        return msg("diagram_refused" if _NOT_FOUND.search(r) else "diagram_invalid", lang)
    return r


def not_applied_text(lang, refused):
    """The "(Not applied: ...)" paragraph for the real refusals, '' when there are none."""
    real = [plain_refusal(r, lang) for r in real_refusals(refused)]
    return msg("not_applied", lang, what="; ".join(real)) if real else ""


def stopped_line(refused, applied=None, reply="", lang="en", proposals=None, live=None):
    """The one line that replaces a promise nothing keeps. Nothing ran: why the turn stopped, from the server's own refusal.
    Something ran: what did (Done) and what did not (Not done), so 'nothing ran' is never claimed falsely."""
    refused = real_refusals(refused)
    done = _ran(applied, lang)
    n = n_cards(applied, [], live)                  # bom.propose records only: `proposals` also holds net / diagram proposals, no cards
    if n:                                           # cards waiting on the BOM page are work that ran: never "nothing ran" under them
        done.insert(0, msg("cards_done" if n != 1 else "card_done_1", lang, n=n))
    if done:
        key = _promised(reply)
        words = _PROMISE_WORDS.get(key)
        todo = words[2 if lang == "he" else 0] if words else msg("todo_any", lang)
        hint = msg("hint_verb", lang, verb=words[1]) if words else msg("hint", lang)
        return msg("partial", lang, done=", ".join(done), todo=todo, hint=hint)
    why = plain_refusal(refused[0], lang) if refused else msg("nothing", lang)
    return msg("stopped", lang, why=why[:200].rstrip())


def disabled_button_correction(reply, facts, lang="en"):
    """UX 18/12: a reply that names a page button which is greyed out right now (facts["buttons"], read after the turn's actions) gets one
    line with the page's own reason, which names the step that unlocks it. The labels come from the state, not from a word list; a wrong
    trigger only adds a true sentence."""
    low = str(reply or "").lower()
    off = [b for b in (facts or {}).get("buttons") or [] if b.get("disabled") and b.get("shown", True) and b.get("label") and b["label"].lower() in low]
    if not off:
        return ""
    return " ".join(msg("fix_button_off", lang, label=b["label"], why=str(b.get("why") or "").rstrip(".")) for b in off)


def fact_lines(reply, facts, lang="en"):
    """The corrections of what a reply states about the project's own records (BOM totals, prices by break, a stale description): [] when it agrees.
    A text-only follow-up reply gets these too; cards and promises are about a turn's actions and are not checked there."""
    out = []
    for fix in (bom_state_correction(reply, facts, lang), price_break_correction(reply, facts, lang), stale_correction(reply, facts, lang),
                complete_correction(reply, facts, lang), pins_claim_correction(reply, facts, lang), disabled_button_correction(reply, facts, lang)):
        if fix:
            out.append(fix)
    return out


def constraint_note(applied, lang="en"):
    """One line when the turn applied any idea.constrain: it went into the draft, which the placer does not read. Said whatever the reply
    said (the reply is written before the actions run, and a model that ignores the rule would send the student to Place too early)."""
    if any(str(x).startswith("idea.constrain:") for x in applied or []):
        return msg("fix_constraint", lang)
    return ""


def closing_lines(reply, applied, proposals, refused, retry_follows=False, lang="en", facts=None, first_reply=False, live=None):
    """The correction lines to append to a stored reply ([] when the text and the records agree). A promise is left alone while a
    retry round is about to do the work (its own record tells the outcome)."""
    out = []
    refused = real_refusals(refused)
    fix = card_correction(reply, applied, proposals, lang, live)
    if fix:
        out.append(fix)
    out += fact_lines(reply, facts, lang)
    dfix = diagram_claim_correction(reply, applied, refused, lang)
    if dfix:
        out.append(dfix)
    note = constraint_note(applied, lang)
    if note and not retry_follows:
        out.append(note)
    if not retry_follows and promises_work(reply, applied, proposals):
        if not (says_nothing_ran(reply) and not _ran(applied, lang) and not n_cards(applied, [], live)):       # 20/12: a reply that already says nothing was done gets no line (a refusal is in its "(Not applied: ...)")
            out.append(stopped_line(refused, applied, reply, lang, proposals, live))      # names what ran and what did not (a promised draw too)
    elif first_reply and not retry_follows:       # only the first reply to a user message: a retry round or follow-up shares its exchange's actions
        line = actions_line(reply, applied, lang) or altium_claim_correction(reply, applied, refused, lang)       # nothing ran / a claimed Altium step that did not
        if line:
            out.append(line)
    return out
