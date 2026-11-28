"""R3 / W4: an agreed item the agent wrote carries a cite (file, page, quote) that can be re-checked, and a part change unverifies the items it leaves
without support.

  - `validate(project, cites)`: the cites whose quote is found on that page of sources/<file>.txt (pages are separated by form feeds), and the
    reasons for those that are not. Nothing is guessed: a cite that cannot be read is dropped and said so.
  - `part_changed(project, old, new, refs)`: when the MPN of a BOM line changes, each confirmed item that depends on the old part (its text, or a
    cite's file or quote, names the old part or one of the line's refs) and whose cites do not mention the new part becomes "unverified" with a
    reason, in the same write. An item that does not touch the part is left alone. The student's one click "Still true" (Accept) confirms it again.
Informs only: nothing here refuses a part change."""
import re


def _alnum(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").casefold())


def _norm(s):
    return " ".join(str(s or "").split()).casefold()


def mentions(text, mpn):
    """Does `text` name the part: its family (the leading 9 letters and digits of the MPN, the whole MPN when shorter) is in the text."""
    fam = _alnum(mpn)
    fam = fam[:9] if len(fam) > 9 else fam
    return len(fam) >= 4 and fam in _alnum(text)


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


def part_changed(project, old, new, refs=()):
    """Unverify what the change leaves unsupported. Returns [topics] of the items that became "unverified" (empty when nothing depended on the part)."""
    import store
    if not old or not new or _alnum(old) == _alnum(new):
        return []
    idea = store.load_idea_working(project)
    hit = []
    for it in idea.get("agreed", []):
        if it.get("status") != "confirmed":
            continue
        if it.get("by") == "student" and not it.get("cites") and not it.get("agent_origin"):
            continue                                      # the student's own words are not a claim the agent has to source
        body = _item_text(it)
        names_old = mentions(body, old)
        names_ref = any(re.search(rf"(?<![A-Za-z0-9]){re.escape(str(r))}(?![A-Za-z0-9])", body) for r in refs or [])
        if not (names_old or names_ref):
            continue                                      # an untouched twin stays confirmed
        cited = " ".join(f"{c.get('file', '')} {c.get('quote', '')}" for c in it.get("cites") or [] if isinstance(c, dict))
        if mentions(cited, new):
            continue                                      # its cite is about the new part
        it["status"] = "unverified"
        it["unverified_reason"] = (f"{old} was replaced by {new}; " +
                                   ("its cite does not mention the new part" if cited.strip() else "it has no cite to the new part's datasheet") +
                                   ": check it against the new part, then Accept")
        it["ts"] = store.now_ms()
        hit.append(it.get("topic"))
    if hit:
        store.save_idea_draft(project, idea)
    return hit
