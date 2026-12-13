"""R3 / W4: an agreed item the agent wrote carries a cite (file, page, quote) that can be re-checked, and a part change unverifies the items it leaves
without support.

  - `validate(project, cites)`: the cites whose quote is found on that page of sources/<file>.txt (pages are separated by form feeds), and the
    reasons for those that are not. Nothing is guessed: a cite that cannot be read is dropped and said so.
  - `part_changed(project, old, new, refs)`: when the MPN of a BOM line changes, each confirmed item that depends on the old part (its text, or a
    cite's file or quote, names the old part or one of the line's refs) and whose cites do not mention the new part becomes "unverified" with a
    reason, in the same write. An item that does not touch the part is left alone. The student's one click "Still true" (Accept) confirms it again.
  - `reconcile(project)`: the item keeps what caused the flag (`swap_causes`); when that change is undone, swapped back or the line is gone from the
    BOM, the item is "confirmed" again, and "unverified" again if the change comes back.
Informs only: nothing here refuses a part change."""
import re


def _alnum(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").casefold())


def _norm(s):
    return " ".join(str(s or "").split()).casefold()


def _sep_regex(s, flexible=True):
    """A regex for the characters of `s` (letters and digits), with an optional separator between characters when flexible ("ESP32S3" finds "ESP32-S3")."""
    chars = [c for c in str(s) if c.isalnum()]
    return r"[-_ .]?".join(re.escape(c) for c in chars)


def mentions(text, mpn):
    """Does `text` name exactly this part: the whole MPN as a token (ATMEGA328P is not found in ATMEGA328PB, and the other way round)."""
    if len(_alnum(mpn)) < 3:
        return False
    return bool(re.search(r"(?<![A-Za-z0-9])" + _sep_regex(mpn, False) + r"(?![A-Za-z0-9])", str(text or ""), re.I))


def stems(mpn):
    """The series names a part is also called by: its leading 7 or more characters ("STM32L4", "STM32L47", "STM32L476") and its core
    (a letter and 3 or more digits: "L476"). A text that names any of them as the start of a token is about this part or its series."""
    a = _alnum(mpn).upper()
    out = {a[:k] for k in range(7, len(a))}
    out |= set(re.findall(r"[A-Z]\d{3,}", a))
    return out


def names_series(text, mpn):
    """The text names the part or its series: the whole MPN or a stem as the start of a token (L476 finds "L476RG" and "L47xxx" is read as L47)."""
    body = str(text or "")
    if mentions(body, mpn):
        return True
    for st in stems(mpn):
        if re.search(r"(?<![A-Za-z0-9])" + _sep_regex(st, True), body, re.I):
            return True
    a = _alnum(mpn).upper()
    for m in re.finditer(r"([A-Z]+\d+[A-Z]?\d*)(?=X{2,}|X\b)", body, re.I):           # "STM32L47xxx": the digits before the x run
        if a.startswith(_alnum(m.group(1)).upper()) and len(_alnum(m.group(1))) >= 5:
            return True
    return False


_KIND_WORDS = re.compile(r"\b(?:mcu|microcontroller|processor|soc|ldo|regulator|crystal|oscillator|flash|eeprom|sensor|accelerometer|gyro|imu|codec|"
                         r"amplifier|transceiver|phy|charger|pmic|memory|radio)\b", re.I)
# What an agent item says about a microcontroller or a regulator without naming it: no cite, so nothing says which part it was true for.
# Only words that describe what the chip itself decides. Words every board uses for other things (usb connector, reset button, "can", flash chip,
# clock, pins, load, current, input, output) are NOT here: they mark requirements that do not depend on the swapped part.
_VOCAB = {"mcu": re.compile(r"\b(?:boot\w*|dfu|swd|jtag|hs[ei]|ls[ei]|dma|rtc|bootsel|strap\w*|sram|peripherals?|firmware)\b", re.I),
          "reg": re.compile(r"\b(?:dropout|quiescent|ripple|headroom|dissipat\w*|vin|vout)\b", re.I)}


def _kind(role):
    r = str(role or "")
    if re.search(r"\b(?:mcu|microcontroller|processor|soc|module)\b", r, re.I):
        return "mcu"
    if re.search(r"\b(?:ldo|regulator|buck|boost|dc-?dc|pmic)\b", r, re.I):
        return "reg"
    return ""


def _pages(project, name):
    import store
    base = store.pdir(project) / "sources"
    for n in (f"{name}.txt", f"{name}.pdf.txt"):
        p = base / n
        if p.is_file():
            try:
                return p.read_text(encoding="utf-8", errors="replace").split("\f")
            except OSError:
                return None
    return None


def validate(project, cites):
    """([kept cites], [problems]): a cite is {file, page (1-based int), quote}; kept only when the quote is on that page of that file."""
    kept, problems = [], []
    for c in cites if isinstance(cites, list) else ([] if cites in (None, "") else [cites]):
        if not isinstance(c, dict):
            problems.append("a cite is not {file, page, quote}")
            continue
        f, page, quote = str(c.get("file") or "").strip(), c.get("page"), str(c.get("quote") or "").strip()
        pages = _pages(project, f) if f else None
        if pages is None:
            problems.append(f"{f or '(no file)'}: not in Sources, so the cite was not kept")
        elif isinstance(page, bool) or not isinstance(page, int) or not 1 <= page <= len(pages):
            problems.append(f"{f}: page {page!r} is not a page of the file ({len(pages)} page(s)): not read")
        elif not quote or _norm(quote) not in _norm(pages[page - 1]):
            problems.append(f"{f} p.{page}: the quote is not on that page: not kept")
        else:
            kept.append({"file": f, "page": page, "quote": quote})
    return kept, problems


def _item_text(item):
    return " ".join([str(item.get("topic") or ""), str(item.get("text") or "")] +
                    [f"{c.get('file', '')} {c.get('quote', '')}" for c in item.get("cites") or [] if isinstance(c, dict)])


def _cited(item):
    return " ".join(f"{c.get('file', '')} {c.get('quote', '')}" for c in item.get("cites") or [] if isinstance(c, dict))


def _unverify(idea, old, new, refs, role, line=""):
    """Mark in `idea` (a dict, changed in place) the confirmed agent items the swap leaves without support; returns their topics."""
    import store
    kind = _kind(role)
    role_words = {w.lower() for w in _KIND_WORDS.findall(str(role or ""))}
    hit = []
    for it in idea.get("agreed", []):
        flagged = it.get("status") == "unverified" and bool(it.get("swap_causes"))     # an earlier swap flagged it: this one adds its own cause
        if it.get("status") != "confirmed" and not flagged:
            continue
        if it.get("by") == "student" and not it.get("cites") and not it.get("agent_origin"):
            continue                                      # the student's own words are not a claim the agent has to source
        prior = next((c for c in it.get("swap_causes") or [] if line and c.get("line") == line), None) if flagged else None
        if prior:                                         # the same line again: its `old` stays the part the item was confirmed against
            if _alnum(prior.get("old")) != _alnum(new):   # (taken back to that part: reconcile() settles it)
                it["swap_causes"] = [{**prior, "new": new, "refs": [str(r) for r in refs or []]} if c is prior else c for c in it["swap_causes"]]
                was = it.get("unverified_reason") or ""
                it["unverified_reason"] = (re.sub(r"^(.*? was replaced by )[^;:]+", lambda m: m[1] + str(new), was) if was else
                                           f"{prior.get('old')} was replaced by {new}: check it against the new part, then Still true")
                it["ts"] = store.now_ms()
                hit.append(it.get("topic"))
            continue
        body = _item_text(it)
        names_old = names_series(body, old)
        ref_hit = next((str(r) for r in refs or [] if re.search(rf"(?<![A-Za-z0-9]){re.escape(str(r))}(?![A-Za-z0-9])", body)), "")
        names_role = bool(kind) and any(w in {x.lower() for x in _KIND_WORDS.findall(body)} for w in role_words)   # "the MCU ..." (only where one such part is usual)
        no_source = not it.get("cites")
        vocab_hit = _VOCAB[kind].search(body) if (no_source and kind) else None        # says what only the part decides, and gives no source for it
        if names_old and not names_series(f"{it.get('topic') or ''} {it.get('text') or ''}", old):
            cause = f"its source is the datasheet of {old}"        # the words name nothing of the part, the cite does
        elif names_old:
            cause = f"it names {old}"
        elif ref_hit:
            cause = f"it names {ref_hit}, the line that changed"
        elif names_role:
            cause = f"it is about the {role}"
        elif vocab_hit:
            cause = f"it speaks of \"{vocab_hit.group(0)}\", which the {role or 'part'} decides"
        else:
            continue                                      # an untouched twin stays confirmed
        cited = _cited(it)
        if mentions(cited, new):
            continue                                      # its cite is about the new part
        it["status"] = "unverified"
        it["swap_causes"] = [c for c in it.get("swap_causes") or [] if c.get("line") != line] + [
            {"line": line, "old": old, "new": new, "refs": [str(r) for r in refs or []], "text": it.get("text")}]
        it.pop("swap_cleared", None)
        it["unverified_reason"] = (f"{old} was replaced by {new}; {cause}, and " +
                                   ("its cite does not mention the new part" if not no_source else "it has no source (no cite to the new part's datasheet)") +
                                   ": check it against the new part, then Still true")
        it["ts"] = store.now_ms()
        hit.append(it.get("topic"))
    return hit


def _apply(project, change, summary):
    """Run `change(idea) -> topics` on the SAVED idea (what the later stages read) and on the draft when there is one, so that Revert
    draft cannot undo it. Returns the topics changed."""
    import store
    hit = []
    if store.idea_exists(project):
        saved = store.load_idea(project)
        got = change(saved)
        if got:
            store.save_idea(project, saved)
            try:
                store._push_idea_version(project, saved, "system", summary(len(got)))
            except Exception:       # noqa: BLE001 - the version entry is history, the saved idea is already written
                pass
            hit += got
    if store.has_idea_draft(project):
        draft = store.load_idea_working(project)
        got = change(draft)
        if got:
            store.save_idea_draft(project, draft)
            hit += [t for t in got if t not in hit]
    return hit


def part_changed(project, old, new, refs=(), role="", line=""):
    """Unverify what the change leaves unsupported, in the SAVED idea (what the later stages read) and in the draft when there is one, so that Revert
    draft cannot bring "confirmed" back. Returns [topics] of the items that became "unverified". Informs only."""
    if not old or not new or _alnum(old) == _alnum(new):
        return []
    return _apply(project, lambda idea: _unverify(idea, old, new, refs, role, line), lambda n: f"{n} item(s) unverified: {old} replaced by {new}")


def _reconcile(idea, lines):
    """Make the swap flags in `idea` (changed in place) follow the BOM `lines`; returns the topics whose status changed."""
    import store
    by_key = {l["key"]: l for l in lines}
    by_ref = {str(r): l for l in lines for r in l.get("refs") or []}

    def live(c):
        """The line that still carries the change (the line, or the one that now holds one of its refs) with another MPN than the one the item was
        confirmed against, else None."""
        for l in [by_key.get(c.get("line"))] + [by_ref.get(r) for r in c.get("refs") or []]:
            if l is not None and _alnum(l.get("mpn")) != _alnum(c.get("old")):
                return l
        return None

    def reason(c, l, text):
        """The flag's own words, naming the part the line holds now (the cause's `new` is the one the flag was written for)."""
        mpn = l.get("mpn") or c.get("new")
        if _alnum(mpn) == _alnum(c.get("new")) and text:
            return text
        return re.sub(r"^(.*? was replaced by )[^;:]+", lambda m: m[1] + str(mpn), text) if text else \
            f"{c.get('old')} was replaced by {mpn}: check it against the new part, then Still true"

    changed = []
    for it in idea.get("agreed", []):
        causes = it.get("swap_causes") or []
        if not causes:
            continue
        now = [(c, l) for c in causes for l in [live(c)] if l is not None]
        if it.get("status") == "unverified" and now:
            new_reason = reason(*now[0], it.get("unverified_reason"))
            if new_reason == it.get("unverified_reason"):
                continue
            it["unverified_reason"] = new_reason               # the line now holds another part than the one the flag named
        elif it.get("status") == "unverified":
            it["status"] = "confirmed"
            it["swap_cleared"] = True                       # an undone delete can bring the change back
            it.pop("unverified_reason", None)
        elif it.get("status") == "confirmed" and it.get("swap_cleared") and now:
            it.pop("swap_cleared")
            it["status"] = "unverified"
            it["unverified_reason"] = reason(*now[0], "")
        else:
            continue
        it["ts"] = store.now_ms()
        changed.append(it.get("topic"))
    return changed


def reconcile(project):
    """After any BOM change: a flag whose change was undone (or whose line is gone) is cleared, one that came back is set again."""
    import store
    lines = store.bom_lines(project)
    return _apply(project, lambda idea: _reconcile(idea, lines), lambda n: f"{n} item(s) re-checked against the BOM")
