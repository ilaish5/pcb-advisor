"""Background checks: work the student must never wait for.

One daemon worker thread per lane runs a FIFO queue of small jobs (lane "checks"; the slow datasheet readings have their own, part_card.LANES). A job has a key; a key that is already queued
or running is not added again (a stock check for a line that is still running asks for ONE more run afterwards, so
an MPN edited during a check is not lost). A job never raises out of the worker: the traceback is printed and the
worker goes on. Results are written into the project's files atomically (store._atomic_write_json).

Two kinds of job:
- citations: after an agent reply is stored, every `{{src:file|locator}}` in it is checked against the file. The
  result sits beside the chat, in `chats/<session>.cites.json`, keyed by the record's `ts`:
      {"<ts>": {"state": "done", "at": ISO, "items": {"<file>|<locator>": {"status": "ok" | "file_only" | "not_found" |
                                                                        "missing_file" | "unreadable", "reason": "...",
                                                                        "page": bool, "found_page": N, "cited_page": M}}}}
      found_page/cited_page appear only on a "file_only" whose quote is on another page than the cited one.
  model.build() attaches it to the chat record as `cites`; while the job is queued or running `cites` is
  {"state": "checking"}. The chat UI redraws its chips from that (a normal state poll carries it).
- stock: a BOM line added, or its MPN/LCSC changed -> check_availability for that line (key stock:<project>:<line>).
  The jobs run one after another and `STOCK_GAP` seconds apart; check_availability and jlc.py keep their own cache.

Windows: only threads and os.replace (retried by store._atomic_write_json); no signals, no subprocess.
"""
import collections
import datetime as dt
import pathlib
import re
import sys
import threading
import time
import traceback

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "skills"))

CITE = re.compile(r"\{\{src:([^|}]+)(?:\|([^}]*))?\}\}")
QUOTED = re.compile(r'"([^"]{3,})"|“([^”]{3,})”|«([^»]{3,})»')
NOT_A_FILE = re.compile(r"^\s*(jlc|lcsc|check_availability)\b", re.I)   # a script run, cited by its query and time
STOCK_GAP = 1.0                  # seconds between two stock checks: the JLC endpoint is not ours to hammer
RETRY_AFTER = 3600               # a line JLC could not answer for is not asked again for an hour (unless it changed)
STALE_HOURS = 24

_cv = threading.Condition()


class _Lane:
    """One worker thread and its queue. Lanes do not wait for each other: a stock check never stands behind a two-minute datasheet reading."""

    def __init__(self):
        self.queue, self.queued, self.dirty = collections.deque(), set(), set()      # (key, fn); keys waiting; keys submitted again while running: run once more after
        self.running = self.thread = None


_lanes = {}                      # name -> _Lane ("checks" unless a job says otherwise)
_tried = {}                      # (project, line, mpn, lcsc) -> time of the last attempt


# ---------------------------------------------------------------- the queue

def submit(key, fn, rerun=False, lane="checks"):
    """Queue fn under key. False when the key is already queued or running (rerun=True: once more after the
    running one finishes). Never blocks."""
    with _cv:
        ln = _lanes.setdefault(lane, _Lane())
        if key in ln.queued:
            return False
        if ln.running == key:
            if rerun:
                ln.dirty.add(key)
            return False
        ln.queued.add(key)
        ln.queue.append((key, fn))
        if ln.thread is None or not ln.thread.is_alive():
            ln.thread = threading.Thread(target=_worker, args=(ln,), name=f"background-{lane}", daemon=True)
            ln.thread.start()
        _cv.notify_all()
        return True


def _worker(ln):
    while True:
        with _cv:
            while not ln.queue:
                _cv.wait()
            key, fn = ln.queue.popleft()
            ln.queued.discard(key)
            ln.running = key
        try:
            fn()
        except BaseException:                       # a check must never take the worker (or the server) down
            print(f"(background job {key} failed)")
            traceback.print_exc()
        with _cv:
            ln.running = None
            if key in ln.dirty:
                ln.dirty.discard(key)
                ln.queued.add(key)
                ln.queue.append((key, fn))
            _cv.notify_all()


def drop(prefix, lane):
    """Take the waiting jobs whose key starts so out of a lane (the running one goes on until it ends)."""
    with _cv:
        ln = _lanes.get(lane)
        if ln:
            ln.queue = collections.deque(j for j in ln.queue if not j[0].startswith(prefix))
            ln.queued = {k for k in ln.queued if not k.startswith(prefix)}
            ln.dirty = {k for k in ln.dirty if not k.startswith(prefix)}


def waiting(lane):
    """How many jobs a lane holds, the running one included."""
    with _cv:
        ln = _lanes.get(lane)
        return len(ln.queue) + (ln.running is not None) if ln else 0


def is_active(key):
    with _cv:
        return any(key in ln.queued or ln.running == key for ln in _lanes.values())


def project_active(project):
    """True while a queued or running job (stock check, citation check, datasheet reading) belongs to this project folder (keys are "kind:project:...")."""
    def mine(key):
        parts = str(key).split(":", 2)
        return len(parts) > 1 and parts[1].casefold() == str(project).casefold()
    with _cv:
        return any(mine(k) for ln in _lanes.values() for k in [*ln.queued, *([ln.running] if ln.running is not None else [])])


def wait_idle(timeout=10.0):
    """Block until nothing is queued or running (tests). True if it got idle in time."""
    end = time.time() + timeout
    with _cv:
        while any(ln.queue or ln.running is not None for ln in _lanes.values()):
            left = end - time.time()
            if left <= 0:
                return False
            _cv.wait(left)
    return True


# ---------------------------------------------------------------- citations

def cites_path(project, session):
    import session as session_mod
    return session_mod.chats_dir(project) / f"{session_mod._safe(session)}.cites.json"


def read_cites(project, session):
    import json
    path = cites_path(project, session)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def cite_key(project, session, ts):
    return f"cite:{project}:{session}:{ts}"


def citations_in(text):
    """[(file, locator)] in the order written, without duplicates; script runs are not files and are left out."""
    out, seen = [], set()
    for name, loc in CITE.findall(text or ""):
        name, loc = name.strip(), (loc or "").strip()
        if not name or NOT_A_FILE.match(name) or (name, loc) in seen:
            continue
        seen.add((name, loc))
        out.append((name, loc))
    return out


_ROMAN = re.compile(r"(?<![\w])[IVXLCDM]{2,}(?![\w])")


def has_locator_mark(locator):
    """True when the locator outside its quotation marks holds a digit or a roman numeral: it points somewhere (a page in a form the server does not
    know, a leaf, a folio, "2nd page"). Such a cite is never shown as read unless the page was positively verified (fail closed)."""
    if not QUOTED.search(str(locator or "")):
        return False                                # an unquoted locator is the sentence itself ("100 uF ..."), not a place
    loc = QUOTED.sub(" ", str(locator or ""))
    return bool(re.search(r"\d", loc) or _ROMAN.search(loc))


def check_one(project, name, locator):
    """_check_one plus `page`: True when the locator names a page in ANY form (known or not). The chip never shows a page as read unless the
    server says ok; the UI runs no page regex of its own (W16)."""
    res = dict(_check_one(project, name, locator))
    res["page"] = page_like(locator) or has_locator_mark(locator)
    if res["page"] and not cited_pages(locator) and res.get("status") == "ok":
        res = {"status": "file_only", "reason": "the page reference is in a form the checker does not know, so the page was not read; the file exists", "page": True}
    return res


def _check_one(project, name, locator):
    """One citation: the file must exist; a quoted sentence in the locator must be in it. A locator without a
    quote ("p. 2, Pin configuration") names a place: the file existing is all that can be checked."""
    import sources
    try:
        sources.text_of(name, folder=sources.folder_of(project))
    except FileNotFoundError:
        return {"status": "missing_file", "reason": f"{name} is not in Sources"}
    except Exception as exc:                        # an unreadable file is not a fabricated quote, but it is not confirmed
        return {"status": "unreadable", "reason": f"could not read {name}: {exc}"}
    quotes = [next(g for g in m if g) for m in QUOTED.findall(locator or "")]
    pages = cited_pages(locator)
    if pages:
        return _check_page(project, name, locator, quotes, pages)
    long_found = False
    for q in quotes:
        res = sources.verify(name, q, project)
        if not res.get("ok"):
            return {"status": "not_found", "reason": res.get("reason") or "quote not found in file"}
        long_found = long_found or _long_enough(q)
    if quotes:
        if not long_found:      # a few words found somewhere in a datasheet say nothing about the claim
            return {"status": "file_only", "reason": f"the quote is too short to confirm the claim (needs {MIN_QUOTE_CHARS}+ characters, {MIN_QUOTE_WORDS}+ words); the file exists"}
        return {"status": "ok", "reason": "quote found in file"}
    if _reads_as_sentence(locator) and _long_enough(locator) and sources.verify(name, locator.strip(), project).get("ok"):
        return {"status": "ok", "reason": "quote found in file"}       # a quote written without quotation marks
    return {"status": "file_only", "reason": "file found; no quote given, so the claim was not compared to the file"}


MIN_QUOTE_CHARS, MIN_QUOTE_WORDS, MIN_QUOTE_CJK = 20, 4, 12
_PAGE = re.compile(r"(?<![\w])(?:pp?\.?|pages?|עמ(?:וד|['\u05f3]|\.)?)\s*(\d{1,4})(?:\s*[-\u2013]\s*(\d{1,4}))?", re.I)


_NUMWORD = r"(?:one|two|three|four|five|six|seven|eight|nine|ten)"
_PAGE_LIKE = re.compile(r"(?<![\w])(?:pg|pag|pagina|pages?|sheet|sh|seite|s|pp?|\u05e2\u05de\S{0,4})\.?\s*#?\s*(?:\d|" + _NUMWORD + r"\b)|#page=\d|[?&]page=\d", re.I)


def page_like(locator):
    """True when the locator (outside its quotation marks) looks like a page reference in any form: p. 2, pg. 2, S. 2, #page=2, pag. 2, sheet 2,
    Hebrew forms, "page two". Whether the server can read the form is cited_pages(); a form it cannot read is never shown as a read page."""
    loc = QUOTED.sub(" ", str(locator or ""))
    return bool(_PAGE_LIKE.search(loc) or _PAGE.search(loc))


def cited_pages(locator):
    """[page numbers] a locator names ("p. 2", "pp. 3-4", "page 7"), 1-based; [] when it names none."""
    out = []
    for m in _PAGE.finditer(locator or ""):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        if a <= b <= a + 20:
            out.extend(range(a, b + 1))
    return out


def _check_page(project, name, locator, quotes, pages):
    """W16: a citation with a page is a source only when its quote is on that page of the file's text (whitespace normalised, a page break is
    the \\f the extractor keeps). A page the extractor could not read (blank or scanned), a page past the end, a file whose text has no page
    breaks, or no quote at all leaves it "file_only": the file exists, the page was not read, and the chat shows it as such."""
    import sources
    text = sources.text_of(name, folder=sources.folder_of(project))
    if "\f" not in text:
        return {"status": "file_only", "reason": f"file found, but its text has no page breaks, so page {pages[0]} was not read"}
    chunks = text.split("\f")
    cited = _pages_label(pages)
    blank = [p for p in pages if p > len(chunks) or not chunks[p - 1].strip()]
    unread = f"page {blank[0]} has no readable text (a scan, or beyond the end of the file); the page was not read" if blank else ""
    if not quotes:
        return {"status": "file_only", "reason": unread or f"file found; page {pages[0]} was not compared to a quote"}
    normed = [sources._norm(c) for c in chunks]
    body = sources._norm(" ".join(chunks[p - 1] for p in pages if p <= len(chunks)))
    short_where, moved, on_page = None, [], 0
    for q in quotes:
        nq = sources._norm(q)
        if nq and nq in body:
            on_page += 1 if _long_enough(q) else 0
            continue
        # not on the cited page. A printed page number is not the PDF page index, so look in the rest of the file. Only a long quote counts
        # there: a short or generic one ("3.3 V") is on many pages and proves nothing about the cited one.
        where = [i + 1 for i, c in enumerate(normed) if nq and nq in c]
        if not where:
            if nq and nq in sources._norm(" ".join(chunks)):
                return {"status": "file_only", "reason": f"the quote runs across a page break and is not on cited page {cited}; the page was not confirmed"}
            if blank:                   # the cited page could not be read, so it may hold the quote: not a verdict
                return {"status": "file_only", "reason": unread}
            return {"status": "not_found", "reason": f"the quote is not in the readable text of {name} (cited page {cited}; the whole file was searched)"}
        if _long_enough(q):
            moved.append(where)
        elif short_where is None:
            short_where = where
    if short_where:
        return {"status": "file_only", "reason": f"the quote is too short to confirm the claim (needs {MIN_QUOTE_CHARS}+ characters, {MIN_QUOTE_WORDS}+ words); it is on {_pages_label(short_where, 'page')}, not on cited page {cited}"}
    if moved:
        # the frozen rule (ACCEPTANCE W16): a page cite is a source only when its quote is on THAT page. A quote on another page is true and
        # precise ("in the file on page 3"), but the cited page was not confirmed, so it is file_only, never ok.
        w = sorted({p for ws in moved for p in ws})
        return {"status": "file_only", "found_page": w[0], "cited_page": pages[0],
                "reason": f"the quote is in the file on {_pages_label(w, 'page')}, not on the cited page {cited}; the cited page was not confirmed"}
    if blank:
        return {"status": "file_only", "reason": unread}
    if not on_page:
        return {"status": "file_only", "reason": f"the quote is too short to confirm the claim (needs {MIN_QUOTE_CHARS}+ characters, {MIN_QUOTE_WORDS}+ words)"}
    return {"status": "ok", "reason": f"quote found on page {pages[0]}"}


def _pages_label(pages, word=""):
    """[3] -> "3", [3, 4] -> "3-4" (a cited range); with a word: [71, 120] -> "pages 71, 120"."""
    ps = list(pages)
    if word:
        return f"{word}{'s' if len(ps) > 1 else ''} " + ", ".join(str(p) for p in ps)
    return str(ps[0]) if len(ps) == 1 else f"{ps[0]}-{ps[-1]}"


def _long_enough(quote):
    """A verbatim match only counts as a check when the quote is long enough to carry the claim."""
    q = " ".join((quote or "").split())
    cjk = len(re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]", q))     # no spaces between words in Chinese/Japanese/Korean
    return len(q) >= MIN_QUOTE_CHARS and (len(q.split()) >= MIN_QUOTE_WORDS or cjk >= MIN_QUOTE_CJK)


def _reads_as_sentence(locator):
    """Agents sometimes put the quote itself where the place goes. A miss proves nothing (it may be a long
    heading), so this can only upgrade "file found" to "quote found", never mark a citation wrong."""
    text = (locator or "").strip()
    return len(text.split()) >= 6 and not re.match(r"(p\.|pp\.|page|§|\d)", text, re.I)


def verify_record(project, session, ts):
    """The job: check every citation of the agent record `ts` and store the result beside the chat."""
    import session as session_mod
    import store
    rec = next((m for m in session_mod.load_chat(project, session) if m.get("ts") == ts and m.get("role") == "agent"), None)
    if not rec:
        return None
    items = {}
    for name, loc in citations_in(rec.get("text", "")):
        items[f"{name}|{loc}"] = check_one(project, name, loc)
    if not items:
        return None
    data = read_cites(project, session)
    data[ts] = {"state": "done", "at": dt.datetime.now().isoformat(timespec="seconds"), "items": items}
    store._atomic_write_json(cites_path(project, session), data)
    return data[ts]


def verify_record_async(project, session, ts, text=None):
    """Called after an agent record is stored. Queues one check; returns False when there is nothing to check."""
    if text is not None and not citations_in(text):
        return False
    return submit(cite_key(project, session, ts), lambda: verify_record(project, session, ts))


def cites_for(project, session, record):
    """What model.build() puts on a chat record as `cites`: {"state": "checking"} while the job is queued or
    running, the stored result when done, None when never checked (an older record: its chips stay plain)."""
    if record.get("role") != "agent" or "{{src:" not in (record.get("text") or ""):
        return None
    ts = record.get("ts")
    if is_active(cite_key(project, session, ts)):
        return {"state": "checking"}
    return read_cites(project, session).get(ts)


# ---------------------------------------------------------------- stock

def stock_key(project, line):
    return f"stock:{project}:{line}"


def _check(project, keys):
    import check_availability
    return check_availability.check(project, keys)


def _line_wants_stock(line):
    import store
    mpn = (line.get("mpn") or "").strip()
    declared = (line.get("lcsc") or "").strip()
    return bool(store.qty(line)) and (mpn not in ("", "—", "-") or bool(declared))


def stock_job(project, line, force=False):
    import store
    row = next((l for l in store.bom_lines(project) if l["key"] == line), None)
    if not row or not _line_wants_stock(row):
        return None
    tried = (project, line, (row.get("mpn") or "").strip(), (row.get("lcsc") or "").strip())
    _tried[tried] = time.time()
    out = _check(project, {line})
    if STOCK_GAP:
        time.sleep(STOCK_GAP)
    return out


def stock_line_async(project, line, force=True):
    """A line was added or its MPN/LCSC changed: check it in the background (once; once more if one is running)."""
    return submit(stock_key(project, line), lambda: stock_job(project, line, force), rerun=force)


def _wants_lcsc(prop):
    ch = prop.get("changes") or {}
    return ((prop.get("kind") or "bom") == "bom" and prop.get("status") == "pending" and not prop.get("lcsc_match")
            and str(ch.get("mpn") or "").strip() not in ("", "—", "-") and not ch.get("lcsc"))


def proposal_lcsc_job(project, pid):
    """The LCSC code of a pending proposal's MPN, for its card. Only a part whose model IS that MPN is recorded; a miss or a supplier
    that is down leaves the card as it is."""
    import check_availability
    import store
    prop = next((p for p in store.proposals(project) if p["id"] == pid), None)
    if not prop or not _wants_lcsc(prop):
        return None
    mpn = str(prop["changes"]["mpn"]).strip()
    _tried[(project, "lcsc", pid)] = time.time()
    try:
        found = check_availability.lcsc_by_mpn(mpn)
    except Exception as exc:        # noqa: BLE001
        print(f"(LCSC lookup for {mpn} failed: {exc})")
        return None
    if STOCK_GAP:
        time.sleep(STOCK_GAP)
    if not (found and found.get("exact") and found.get("code") and check_availability.mpn_matches(mpn, found.get("model"))):
        return None
    return store.append(project, "proposals.jsonl", {"id": pid, "ts": store.now_ms(), "lcsc_match": found["code"]})


def proposal_lcsc_async(project, retry_after=RETRY_AFTER):
    """Queue the lookup for every pending proposal that names an MPN and no LCSC code."""
    import store
    for p in store.proposals(project):
        t = _tried.get((project, "lcsc", p["id"]))
        if _wants_lcsc(p) and not (t and time.time() - t < retry_after):
            submit(f"lcsc:{project}:{p['id']}", lambda pid=p["id"]: proposal_lcsc_job(project, pid))


def lines_missing_stock(project, retry_after=RETRY_AFTER):
    """BOM lines that want a stock check and have none for their current MPN (a changed MPN drops the old answer),
    minus the ones asked for recently with no answer: JLC does not know them, asking again each turn is noise."""
    import store
    have = store.supply_for(project)
    out = []
    for l in store.bom_lines(project):
        if not _line_wants_stock(l) or have.get(l["key"]):
            continue
        t = _tried.get((project, l["key"], (l.get("mpn") or "").strip(), (l.get("lcsc") or "").strip()))
        if t and time.time() - t < retry_after:
            continue
        out.append(l["key"])
    return out


def stock_state(project, line_key, supply, now=None):
    """What the agent is told about one line's stock: `checking` | `missing` | `stale` | `fresh`, and when."""
    if is_active(stock_key(project, line_key)):
        return {"state": "checking"}
    if not supply:
        return {"state": "missing"}
    at = max((v.get("checked_at") or "" for v in supply.values()), default="")
    try:
        age = ((now or dt.datetime.now()) - dt.datetime.fromisoformat(at)).total_seconds() / 3600
    except ValueError:
        return {"state": "missing"}
    return {"state": "stale" if age > STALE_HOURS else "fresh", "checked_at": at}
