"""The count a proposal card's own words state, read for ANY part: "pair", "both", "two", "x2" / "2 x", "one per <X>" / "each <X>" where the
number of <X> is stated on the card ("2 supply pins", "pins 3 and 7", "supply pins (VDD1, VDD2)").
One number or None: a text with no readable count, or with forms that disagree, says nothing ("not checked" beats a false claim).
A value ("2.2k", "0.1uF"), "per datasheet" or "per JLC" is never a count."""
import re

_W = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
_N = r"(?:\d{1,2}|" + "|".join(_W) + r")"
_VALUE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?:[kKMuµnpR]\d*|[kKMuµnpm]?[FHΩ]|\s?ohms?|\s?%|\s?[mk]?[VAW]|\s?[kM]?Hz)(?![A-Za-z])|(?<![\w.])\d+[kKMuµnpR]\d+", re.I)
_RATIO = re.compile(r"gain|attenuat|oversampl|multipli|safety|mains|class\s*[XY]", re.I)
_NOUN = (r"(?:resistors?|caps?|capacitors?|leds?|diodes?|buttons?|switches|inductors?|ferrites?|beads?|"
         r"pull[- ]?(?:up|down)s?|crystals?|fuses?)")
# "pair" / "both" count only when tied to a part noun: "pair of resistors", "pull-downs pair", "both caps"; "a USB data pair" or "both channels" are not
_PAIR = re.compile(rf"(?<!differential )(?<!diff )(?<!twisted )\bpair of\s+(?:[\w-]+\s+){{0,2}}?{_NOUN}\b|\b{_NOUN}\s+pair\b|\bboth\s+(?:[\w-]+\s+){{0,2}}?{_NOUN}\b", re.I)
_TIMES = (re.compile(r"(?<![\w.])(" + _N + r")\s*[x×]\s+(?=[A-Za-z])", re.I),
          re.compile(r"(?<![\w.])[x×]\s?(\d{1,2})(?![\w.])"))
_TWO = re.compile(r"(?<![\w.])(?<!\bfor )(?<!\bper )(?<!\beach )(?<!\bof )(?<!\bwith )(?<!\bon )(?<!\bacross )(?<!\bfrom )(?<!\bto )(\d{1,2}|two|three|four|five|six)\s+(?:(?!(?:pins?|mm|way|ways|pos|positions?|rows?|wires?|layers?|bits?|leads?|pads?|contacts?|channels?|ports?|v|volts?|amps?)\b)[\w.\-]+\s+){0,2}?(?:resistors?|caps?|capacitors?|leds?|diodes?|buttons?|switches|inductors?|"
                  r"ferrites?|beads?|parts|pieces|pull[- ]?(?:up|down)s?|crystals?|chips?|connectors?|fuses?)\b", re.I)
# "CC1/CC2 pull-downs", "pull-ups on SDA+SCL", "SDA+SCL": signal names joined by / + & or "and": one part per name. A name has a digit or is 3+ capitals;
# a rail (GND, 3V3, 5V) is no signal to count, and "D+/D-" never matches (a pair of a bus, not two parts).
_SIG = r"(?:[A-Z][A-Za-z]*\d[A-Za-z0-9_]*|[A-Z]{3,}[A-Z0-9_]*)"
_LIST = re.compile(rf"(?<![\w.+/-])({_SIG}(?:\s*(?:[/+&]|\band\b)\s*{_SIG})+)(?![\w.+/-])")
_RAIL = re.compile(r"^(?:[ADP]?GND|\d+V\d*|VSS|VCC|VDD|VBUS|VIN|VOUT|VREF|VBAT|\d+V)$", re.I)
_LIST_NOUN = re.compile(rf"^\s*(?:{_NOUN}|parts|pieces)\b", re.I)
_LIST_PREP = re.compile(r"\b[A-Za-z]{2,}s\s+(?:on|for|to|between)\s+$", re.I)       # "pull-ups on SDA/SCL" counts; "a cap for U1/U2" names one part's targets


def _list_counts(text):
    out = set()
    for m in _LIST.finditer(text):
        items = [i for i in re.split(r"\s*(?:[/+&]|\band\b)\s*", m.group(1)) if i]
        if len(items) < 2 or len(set(i.upper() for i in items)) != len(items) or any(_RAIL.match(i) for i in items):
            continue
        before, after = text[:m.start()], text[m.end():]
        if _LIST_NOUN.match(after) or _LIST_PREP.search(before) or not (before.strip() or after.strip()):
            out.add(len(items))
    return out


_PER = re.compile(r"\b(?:per|each|every)\s+((?:[A-Za-z][\w-]*\s*){1,3})", re.I)
_NOT_COUNTED = {"datasheet", "jlc", "jlcpcb", "lcsc", "spec", "specification", "design", "request", "requirement", "recommendation", "reference",
                "note", "standard", "default", "manufacturer", "vendor", "rule", "guide", "guideline", "application", "student", "agent", "unit",
                "board", "sheet", "page", "cent", "second", "minute", "hour", "day", "week", "cycle", "bit", "byte", "channel", "volt"}


def _num(v):
    v = v.lower()
    return int(v) if v.isdigit() else _W.get(v)


def _stated(noun, text):
    """How many of `noun` the text states: "2 supply pins", "supply pins x2", "two pins", "pins (VDD1, VDD2)"; a set of numbers above 1."""
    out = set()
    pl = re.escape(noun)
    for rx in (rf"(?<![\w.])({_N})\s+(?:[\w-]+\s+){{0,2}}?{pl}s?\b", rf"\b{pl}s?\s*[x×]\s*(\d{{1,2}})\b"):
        for m in re.finditer(rx, text, re.I):
            n = _num(m.group(1))
            if n and n > 1:
                out.add(n)
    for m in re.finditer(rf"\b{pl}s?\s*\(?\s*((?:[\w+\-]+)(?:\s*(?:,|/|&|\band\b)\s*[\w+\-]+)+)\s*\)?", text, re.I):
        items = [i for i in re.split(r"\s*(?:,|/|&|\band\b)\s*", m.group(1)) if i]
        if len(items) > 1 and all(re.search(r"\d", i) or i.isupper() for i in items):
            out.add(len(items))
    return out


def text_count(*texts):
    """The one count the texts state, or None."""
    text = ". ".join(str(t) for t in texts if t)
    if not text or _RATIO.search(text):
        return None
    clean = _VALUE.sub(" ", text)
    found = set()
    for rx in _TIMES:
        found |= {_num(m.group(1)) for m in rx.finditer(clean)}
    if _PAIR.search(clean):
        found.add(2)
    found |= {_num(m.group(1)) for m in _TWO.finditer(clean)}
    found |= _list_counts(clean)
    for m in _PER.finditer(clean):
        words = [w.lower() for w in m.group(1).split()]
        if words[0].rstrip("s") in _NOT_COUNTED:
            continue
        for w in words:                                     # "per supply pin": the thing counted is the last noun, "per LED" the first
            found |= _stated(w[:-1] if w.endswith("s") and len(w) > 3 else w, clean)
    found.discard(None)
    found = {n for n in found if n > 1}
    return found.pop() if len(found) == 1 else None


def simple(*texts):
    """True when the texts are one plain statement (no list or bracket that could carry a sub-count beside the total)."""
    return not re.search(r"[;(]|,\s", " ".join(str(t) for t in texts if t))


def warning(role, reason, refs):
    """"" or the card's warning: the text states N parts and the card holds another number. A smaller N than the refs is said only for a plain
    one-clause text (a list such as "3x VDD ... and NRST cap" carries sub-counts, not a total)."""
    n = text_count(role, reason)
    have = len(refs or [])
    if not n or not have or n == have:
        return ""
    if have > n and not simple(role, reason):
        return ""
    return f"the card's text says {n} parts, but the quantity is {have}: check the quantity; the card is not blocked"
