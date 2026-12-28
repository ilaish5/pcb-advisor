"""Does a BOM line hold as many parts as its role names? "CC1/CC2 pull-downs" on R1 alone orders one resistor of two.

The rule is deliberately narrow (a false alarm costs trust). It never edits the BOM; it only returns the finding.
It looks at R, C, L and FB lines only (a connector, an IC or an ESD array serves several signals with one part) and
needs one of:
  - an explicit count: "2x", "x2", "pair of", "caps pair", "two resistors", "both" with a plural noun;
  - two or more DIFFERENT nets named next to a passive noun: the same name with another number or sign (CC1/CC2, D+/D-)
    or a known signal group (SDA/SCL, TX/RX, input/output ...). Two names of one net or bus ("I2C/SMBus") are neither.
    The noun must be plural, or a pull-up / pull-down (one pull resistor cannot serve two nets; one termination
    resistor or capacitor can, so those need the plural). "between" / "across" means one part bridges the two.
Lines with the same role are counted together (the parts may be split over lines with different values)."""
import re

PASSIVE = re.compile(r"(?:R|C|L|FB)\d+", re.I)
_PLURAL = r"(?:resistors|caps|capacitors|inductors|ferrites|beads|pull[- ]?ups|pull[- ]?downs)"
_NOUN = re.compile(rf"\b(?:{_PLURAL}|pull[- ]?up|pull[- ]?down)\b", re.I)
_PLURAL_RE = re.compile(rf"\b{_PLURAL}\b", re.I)
_BRIDGES = re.compile(r"\b(?:between|across)\b", re.I)

# "2x VDD" counts parts; "2x gain" does not
# "100nF x2" counts only after a value ("X2" alone is the safety-capacitor class or a crystal's pin 2)
_TIMES = (re.compile(r"(?<![\w.])([2-9]|1\d)\s*[x×]\s+(?=[A-Za-z0-9])", re.I),
          re.compile(r"(?<![\w.])\d[\w.µΩ%]*\s+[x×]\s?([2-9]|1\d)(?![\w.])", re.I))
_RATIO = re.compile(r"gain|attenuat|oversampl|multipli|\bAAA?\b|safety|mains|class\s*[XY]", re.I)
_DESIGNATOR = re.compile(r"(?:R|C|L|FB)\d+", re.I)
_PAIR = re.compile(r"(?<!differential )(?<!diff )(?<!twisted )\bpair of\b|\b(?:caps?|capacitors?|resistors?|pull[- ]?(?:up|down)s?) pair\b", re.I)
_WORDS = {"two": 2, "three": 3, "four": 4}
_WORD_COUNT = re.compile(rf"\b(two|three|four)\s+(?:[\w-]+\s+){{0,2}}?{_PLURAL}\b", re.I)

_ITEM = r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z0-9_]*(?:[+](?![A-Za-z0-9])|-(?![A-Za-z0-9]))?"
_RUN = re.compile(rf"{_ITEM}(?:\s*(?:/|,|&|\band\b)\s*{_ITEM})+")
_GROUPS = ({"sda", "scl"}, {"tx", "rx"}, {"txd", "rxd"}, {"input", "output"}, {"in", "out"}, {"vin", "vout"}, {"dp", "dm"},
           {"canh", "canl"}, {"mosi", "miso", "sck", "sclk", "cs", "nss"}, {"sdi", "sdo"}, {"swdio", "swclk"}, {"rts", "cts"},
           {"tms", "tck", "tdi", "tdo"}, {"xin", "xout"})
_NUMBERED = re.compile(r"([a-z_]*[a-z_])(\d{1,2}|[+-])")


def _different_nets(a, b):
    a, b = a.lower(), b.lower()
    if a == b:
        return False
    head = a[:a.rfind("_") + 1]
    if head and b.startswith(head):          # USB_DP / USB_DM, UART_TX / UART_RX
        a, b = a[len(head):], b[len(head):]
    if any(a in g and b in g for g in _GROUPS):
        return True
    ma, mb = _NUMBERED.fullmatch(a), _NUMBERED.fullmatch(b)
    return bool(ma and mb and ma.group(1) == mb.group(1) and ma.group(2) != mb.group(2))


# C44: "MCU VDDA HF decoupling and IMU VDDIO decoupling": two clauses, each led by a different upper-case chip name and ending in the same passive job, serve two chips: two parts
_JOB = r"(?:decoupling|bypass(?:ing)?|pull[- ]?ups?|pull[- ]?downs?|termination|filter(?:ing)?)"
_CHIP = r"([A-Z][A-Z0-9]{1,})"
_TWO_CHIPS = re.compile(rf"^\s*{_CHIP}[^,;/]*?{_JOB}\s+(?:and|&|\+)\s+{_CHIP}[^,;/]*?{_JOB}\s*$")


def _two_chip_clauses(role):
    m = _TWO_CHIPS.match(str(role or ""))
    return 2 if m and not m.group(1).startswith(m.group(2)) and not m.group(2).startswith(m.group(1)) else 0   # VDD / VDDIO: rails of one chip


def parts_named(role):
    """How many parts the role says there are; 0 when it does not say (see the module's rule)."""
    role = str(role or "")
    counts = [0, _two_chip_clauses(role)]
    if not _RATIO.search(role):
        counts += [int(m.group(1)) for rx in _TIMES for m in rx.finditer(role)]
    if _PAIR.search(role) or (re.search(r"\bboth\b", role, re.I) and _PLURAL_RE.search(role) and not _BRIDGES.search(role)):
        counts.append(2)
    counts += [_WORDS[m.group(1).lower()] for m in _WORD_COUNT.finditer(role)]
    if _NOUN.search(role) and not _BRIDGES.search(role):
        for run in _RUN.finditer(role):
            items = re.findall(_ITEM, run.group(0))
            nets = {x.lower() for x in items if any(_different_nets(x, y) for y in items)}
            counts.append(len(nets))
    return max(counts)


def designators(role):
    """The designators ("R1/R2") an enumeration of the role names: the parts are named, so they count wherever they are."""
    out = set()
    for run in _RUN.finditer(str(role or "")):
        items = re.findall(_ITEM, run.group(0))
        out |= {x.upper() for x in items if _DESIGNATOR.fullmatch(x)}
    return out


def _key(role):
    return " ".join(str(role or "").split()).casefold()


def _short(line, lines=()):
    """(parts the role names, parts held) when the line holds fewer than its role names, else None. The ONE rule behind the
    finding's words and the missing count."""
    role, refs = str(line.get("role") or "").strip(), list(line.get("refs") or [])
    if not refs or not all(PASSIVE.fullmatch(str(r)) for r in refs):
        return None
    want = parts_named(role)
    # a role that names designators (R1/R2 on R1, "(top)" / "(bottom)"): one held by another line of the BOM is not missing
    elsewhere = {str(r).upper() for o in lines for r in (o.get("refs") or []) if o.get("key") != line.get("key")}
    want -= len(designators(role) & elsewhere - {str(r).upper() for r in refs})
    if len(refs) >= want:
        return None
    held = len(refs) + sum(len(o.get("refs") or []) for o in lines
                           if o.get("key") != line.get("key") and _key(o.get("role")) == _key(role))
    return None if held >= want else (want, held)


def missing_count(line, lines=()):
    """How many parts the line lacks of what its role names; 0 when there is no finding (or the role gives no count)."""
    s = _short(line, lines)
    return s[0] - s[1] if s else 0


def finding(line, lines=()):
    """The finding for BOM line `line` ({"key", "role", "refs"}), or "". `lines`: the other lines of the BOM, to count
    those that carry the same role."""
    s = _short(line, lines)
    if not s:
        return ""
    want, held = s
    role, refs = str(line.get("role") or "").strip(), list(line.get("refs") or [])
    return (f'{line.get("key")}: the role "{role}" names {want} parts but there {"is" if held == 1 else "are"} {held} '
            f'({", ".join(map(str, refs))}): add the missing refs or change the role')


# ---- W7: the count a card's role or reason IMPLIES, for any kind of part. A card whose refs differ from it is refused when it is proposed.
_RANGE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{1,2})(\d{1,3})\s*(?:-|–|\.\.|\bto\b|\bthrough\b)\s*(?:\1)?(\d{1,3})(?![A-Za-z0-9])")
_MULT = (re.compile(r"(?<![\w.])(\d{1,2})\s*[x×]\s*\("), re.compile(r"\(\s*[x×]\s*(\d{1,2})\s*\)"),
         re.compile(r"(?<![\w.])[x×]\s?(\d{1,2})(?![\w.])(?=\s*(?:\)|,|;|$|\s(?:for|per|each|on|with)\b))"),
         re.compile(r"(?<![\w.\-])(\d{1,2})\s*[x×]\s+(?=(?:[A-Za-z]{2,}\s*){1,3}(?:resistors?|caps?|capacitors?|leds?|diodes?|buttons?|switches|"
                    r"pull[- ]?(?:up|down)s?|inductors?|ferrites?|connectors?|headers?|fuses?|test ?points?|transistors?|mosfets?))"))
_SLASH_LIST = re.compile(r"((?:[A-Za-z][A-Za-z0-9_+]*)(?:\s*/\s*[A-Za-z][A-Za-z0-9_+]*)+)\s+(?:pull-?ups?|pull-?downs?|resistors?|caps?|capacitors?|buttons?|leds?|diodes?)\b", re.I)
_NUMWORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
_PER = re.compile(r"\bper\s+(?:each\s+|every\s+)?([A-Za-z][A-Za-z-]+?)s?\b(?![A-Za-z])", re.I)


def _per_count(text):
    """"series resistor per LED" with "4 LEDs" / "LEDs x4" / "four LEDs" in the same text: 4. None when the number of the noun is not stated."""
    out = set()
    for m in _PER.finditer(text):
        noun = m.group(1)
        pl = re.escape(noun)
        for rx in (rf"(?<![\w.])(\d{{1,2}})\s*(?:x\s*)?{pl}s?\b", rf"\b{pl}s?\s*[x×]\s*(\d{{1,2}})\b", rf"\b(two|three|four|five|six|seven|eight|nine|ten|twelve)\s+{pl}s?\b"):
            for g in re.finditer(rx, text, re.I):
                v = g.group(1)
                out.add(int(v) if v.isdigit() else _NUMWORDS[v.lower()])
    return out


_NOUNS = r"(?:resistors?|caps?|capacitors?|leds?|diodes?|buttons?|switches|inductors?|ferrites?|connectors?|headers?|fuses?|test ?points?|transistors?|mosfets?)"
_COUNT_NOUN = re.compile(rf"(?<![\w.])(\d{{1,2}}|two|three|four|five|six|seven|eight|nine|ten|twelve)\s+(?:[\w.\-]+\s+){{0,2}}?{_NOUNS}\b"
                         rf"(?=[^.;]{{0,30}}(?:\(|\beach\b|\bper\b|\bone\b))", re.I)


def _noun_counts(text):
    """"three resistors (R, G, B)", "two buttons, one cap each", "four 100 nF caps, one per VDD pin": the number before a part noun that the text then
    spreads over something (a bracket, each, per, one ...)."""
    out = set()
    for m in _COUNT_NOUN.finditer(text):
        v = m.group(1).lower()
        n = int(v) if v.isdigit() else _NUMWORDS.get(v)
        if n and n > 1:
            out.add(n)
    return out


def implied_count(role, reason=""):
    """How many parts the role/reason text says a card holds ("2 x (", "(x2)", "pull-ups CC1/CC2", "C1-C4", "R1/R2", "per LED" with the LED count
    stated), or None when no form applies or the forms disagree: an unclear text never refuses a card."""
    found = set()
    for text in (str(role or ""), str(reason or "")):
        for rx in _MULT:
            for m in rx.finditer(text):
                n = int(m.group(1))
                if n > 1 and not _RATIO.search(text):
                    found.add(n)
        for m in _SLASH_LIST.finditer(text):
            items = re.split(r"\s*/\s*", m.group(1))
            n = 0
            for it in items:
                rm = re.fullmatch(r"([A-Za-z]+)(\d+)-\1?(\d+)", it.strip())
                n += (int(rm.group(3)) - int(rm.group(2)) + 1) if rm else 1
            if n > 1 and any(_different_nets(a, b) for a in items for b in items):
                found.add(n)
        for m in _RANGE.finditer(text):
            a, b = int(m.group(2)), int(m.group(3))
            if 1 < b - a + 1 <= 60 and b > a:
                found.add(b - a + 1)
    found |= _noun_counts(f"{role}. {reason}")
    found |= {n for n in _per_count(f"{role}. {reason}") if n > 1}          # "per LED" in the role, "4 LEDs" in the reason
    n = parts_named(role)
    if n > 1:
        found.add(n)
    return found.pop() if len(found) == 1 else None


_NAMED = re.compile(r"(?<![A-Za-z0-9_])([A-Z]{1,3})(\d+)(?![A-Za-z0-9_.])")


def named_parts(role, reason, refs):
    """U14: designators the role or reason names ("RESET (SW1) and BOOT0 (SW2)", "C7-C10 ... (C17)") that have the prefix of the card's own refs
    and that neither this card nor another line holds. Counted from the names, so it holds when the count forms disagree."""
    mine = {str(r).upper() for r in refs or []}
    prefixes = {re.match(r"[A-Za-z]+", r).group(0) for r in mine if re.match(r"[A-Za-z]+", r)}
    named = set()
    for text in (str(role or ""), str(reason or "")):
        named |= {m.group(0) for m in _NAMED.finditer(text) if m.group(1) in prefixes}
        for m in _RANGE.finditer(text):                    # "C7-C10" names C8 and C9 too
            a, b = int(m.group(2)), int(m.group(3))
            if m.group(1) in prefixes and a < b <= a + 60:
                named |= {f"{m.group(1)}{i}" for i in range(a, b + 1)}
    return named


def named_missing(role, reason, refs, others=()):
    """Named parts (named_parts) that neither this card nor another line holds."""
    held = {str(r).upper() for r in refs or []} | {str(r).upper() for _, rs in others for r in rs or []}
    return sorted(named_parts(role, reason, refs) - held)


def shortfall(role, reason, refs, others=()):
    """(parts the text says, parts held) when the role or reason suggests N parts and the line holds fewer, else None.
    `others`: [(role, refs)] of the other lines. Only a shortfall counts; an unclear text says nothing."""
    n = implied_count(role, reason)
    missing = named_missing(role, reason, refs, others)
    if (not n or n < 2) and not missing:
        return None
    same = _key(role)
    held_elsewhere = {str(r).upper() for _, rs in others for r in rs or []}
    n = (n or 0) - len((designators(role) | designators(reason)) & held_elsewhere - {str(r).upper() for r in refs or []})
    have = len(refs or []) + sum(len(rs or []) for ro, rs in others if _key(ro) == same and same)
    # the names themselves say how many too (a range in the text, a count form that disagrees): the larger count wins
    n = max(n, len(missing) + len(named_parts(role, reason, refs) & {str(r).upper() for r in refs or []}))
    if n < 2 or have >= n:
        return None
    return n, have


def count_warning(line, role, reason, refs, others=()):
    """"" or a WARNING for a card: the role or reason suggests N parts and the card carries fewer. Only a shortfall is said: more refs than the text
    suggests is a sub-count ("3x VDD" among other caps), not a total, and an unclear text says nothing. A warning never refuses the card."""
    short = shortfall(role, reason, refs, others)
    if not short:
        return ""
    n, have = short
    return f"role suggests {n} parts, card has {have} ref(s) ({', '.join(map(str, refs or [])) or 'none'}): check the refs; the card is not blocked"


def refusal(line, role, reason, refs, others=()):
    """"" or the sentence that refuses a card: its role/reason implies N parts and the card carries a different number, counting the parts of the same
    role that other lines of the BOM, the cards waiting and the rest of this turn already hold (`others`: [(role, refs)]), and the designators the
    role names that another line holds. Nothing is refused when the text implies no single number."""
    n = implied_count(role, reason)
    if not n or n < 2:
        return ""
    same = _key(role)
    held_elsewhere = {str(r).upper() for _, rs in others for r in rs or []}
    n -= len((designators(role) | designators(reason)) & held_elsewhere - {str(r).upper() for r in refs or []})
    have = len(refs or []) + sum(len(rs or []) for ro, rs in others if _key(ro) == same and same)
    if n < 2 and have >= 1:
        return ""
    if have == n:
        return ""
    return (f'No card: {line}: the {"role" if implied_count(role, "") else "reason"} says {n} parts but the card carries {have} ref(s) '
            f'({", ".join(map(str, refs or [])) or "none"}). Send it again with all {n} refs (changes.refs, or qty {n}); no card was created')


# ---- F1 completeness: the BOM as it will stand after a turn's cards, and the gaps in it (pure; the data comes from the caller)
_LOAD_ROLE = re.compile(r"\bload\b|\bxtal\b|\u05e2\u05d5\u05de\u05e1", re.I)      # "load", "XTAL caps", Hebrew "load"
_ACTIVE_OSC = re.compile(r"\b(?:oscillator|tcxo|vcxo|ocxo|mems|resonator)\b", re.I)


def _is_crystal_line(line):
    refs = line.get("refs") or []
    text = " ".join(str(line.get(k) or "") for k in ("role", "value", "description", "kind"))
    if not refs or _ACTIVE_OSC.search(text):
        return False
    return str(line.get("kind") or "") == "crystal" or all(re.match(r"^(?:Y|X)\d", str(r), re.I) for r in refs)


def _ref_list(refs):
    """A card's refs as a list: a list, or one string of designators split at commas / spaces; [] for none."""
    if isinstance(refs, str):
        refs = re.split(r"[\s,;]+", refs)
    return [str(r).strip() for r in refs or [] if str(r).strip()] if isinstance(refs, (list, tuple)) else []


def delete_of(card):
    """(line key, refs it takes off, [] = the whole line) when `card` deletes: a bom.delete, or a bom.propose with changes.deleted /
    changes.remove (store.propose_bom's own reading); None otherwise."""
    a = card if isinstance(card, dict) else {}
    key, ch = str(a.get("line") or ""), a.get("changes") if isinstance(a.get("changes"), dict) else {}
    if not key:
        return None
    if a.get("type") == "bom.delete":
        return key, _ref_list(a.get("refs"))
    if a.get("type", "bom.propose") == "bom.propose" and (ch.get("deleted") or ch.get("remove")):
        return key, [] if ch.get("deleted") else _ref_list(ch.get("remove"))
    return None


def apply_cards(lines, cards):
    """The BOM lines as they will stand once the bom.propose / bom.delete `cards` are applied: [{key, role, refs, ...}]. A card for an unknown
    line adds one, a card for a known line overrides the fields it sets, a delete takes the line (or only its refs) off. Never changes the input."""
    out = {str(l.get("key")): dict(l) for l in lines or [] if isinstance(l, dict) and l.get("key")}
    for a in cards or []:
        gone = delete_of(a)
        if gone:
            key, refs = gone
            if key in out:
                keep = [r for r in out[key].get("refs") or [] if r not in refs] if refs else []
                if keep:
                    out[key] = {**out[key], "refs": keep}
                else:
                    out.pop(key)
            continue
        key, ch = str((a or {}).get("line") or ""), (a or {}).get("changes")
        if key and isinstance(ch, dict):
            line = {**out.get(key, {"key": key}), **ch}
            if not (isinstance(ch.get("refs"), list) and ch["refs"]) and str(ch.get("qty")).isdigit() and int(ch["qty"]) > 0:
                n = int(ch["qty"])         # refs from qty, as serve._batch_row does
                if len(line.get("refs") or []) != n:
                    line["refs"] = [key] + [f"{key}+{i}" for i in range(1, n)]
                    line["_refs_from_qty"] = True
            elif isinstance(ch.get("refs"), list) and ch["refs"]:
                line.pop("_refs_from_qty", None)
            out[key] = line
    return list(out.values())


def crystal_counts(lines):
    """(crystals, load capacitors) of a BOM; load caps are the lines whose role says "load" / "XTAL"."""
    xt = sum(len(l.get("refs") or []) for l in lines or [] if _is_crystal_line(l))
    caps = sum(len(l.get("refs") or []) for l in lines or [] if isinstance(l, dict) and not _is_crystal_line(l)
               and _LOAD_ROLE.search(str(l.get("role") or "")) and (l.get("_refs_from_qty") or all(str(r)[:1].upper() == "C" for r in l.get("refs") or ["C"])))
    return xt, caps


def crystal_load_gaps(lines):
    """['<n> crystal(s) ... load cap(s)']: a BOM with crystals needs two load caps per crystal."""
    xt, caps = crystal_counts(lines)
    return [f"the BOM has {xt} crystal(s) and {caps} load capacitor(s): each crystal needs two"] if xt and caps < 2 * xt else []
