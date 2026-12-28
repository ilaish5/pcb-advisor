"""The findings ledger (root cause R5: a finding has a lifecycle; chat text is not the control surface).

projects/<p>/ledger.json:  {"seq": n, "items": [item]}.  One item per finding the tool cannot fix itself (a design rule check class, a
step the student must do by hand in Altium, a tool limit):

    open -> student_fixed -> closed          the student says "done"; ONLY a check on the file as it is now closes it
    open -> accepted (a non-empty reason)     the student accepts the risk; a change of the file afterwards re-opens it
    student_fixed -> open                     the check ran and the finding is still there

An item carries the check that can close it (`check`) and the evidence of the last run ({sha256 of the file, items looked at, result}).
A check that cannot run (no Altium, no report on this file) answers not_checked: the item stays where it is and says why. Nothing here
calls Altium: a check that needs it is passed in as `runner` by the caller.

Everything the student can do is a function here and a route in the ext registry at the bottom (GET /api/ledger, POST /api/ledger/...).
"""
import hashlib
import json
import os
import pathlib
import re
import sys
import threading
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ext  # noqa: E402
import store  # noqa: E402

STATES = ("open", "student_fixed", "closed", "accepted")
OPEN_STATES = ("open", "student_fixed")
KINDS = ("drc", "hand_step", "limit", "placement")
_LOCK = threading.RLock()
FILE = "ledger.json"
REASON_CAP = 4000              # the student reason is kept whole up to this; a longer one is flagged (reason_cut), never cut silently
ERC_DEFAULT_REASON = "Accepted ERC result"       # the one-click accept of an ERC finding needs no typed reason
PLACEMENT_DEFAULT_REASON = "Accepted as designed (placement practice not met)"     # the one-click accept of a placement warning: no typed reason
# One-click reasons, defined once per finding kind (the UI shows exactly these; typing is never needed). Every text is a readable sentence for the
# outputs/order note and passes MIN_REASON. Key = reason_kind(item).
REASON_PRESETS = {
    "placement": [PLACEMENT_DEFAULT_REASON],       # one entry: the button accepts at once, no dialog
    "erc": [ERC_DEFAULT_REASON],
    "drc": ["Checked on the board: it is fine", "The fab accepts this", "Will be handled on the assembled board", "Accept the risk: not critical"],
    "hand_step": ["I did it by hand in Altium", "I checked it against the datasheet or a standard", "I checked it on the board and it is fine",
                  "It is not needed for this board", "Accepted on the agent's word, still to verify by hand"],
    "limit": ["I did it by hand in Altium", "It is not needed for this board"],
}


def reason_kind(it):
    """Which preset list a finding takes: placement, erc (a drc-kind item whose check is the ERC run), drc, hand_step or limit."""
    if it.get("kind") == "drc" and (it.get("check") or {}).get("type") == "erc":
        return "erc"
    return it.get("kind") if it.get("kind") in REASON_PRESETS else "hand_step"


def reason_presets(it):
    return list(REASON_PRESETS[reason_kind(it)])


MIN_REASON = 8                 # a reason is words, not a letter: "ok" is not a reason

# Rules the system keeps for itself. Advice that breaks one is refused as advice (the item says so), whatever wrote it.
SYSTEM_RULES = [
    {"id": "via_in_pad_never",
     "pattern": re.compile(r"\bvias?\b[^.\n]{0,60}\b(?:in|under|inside|into|within|beneath)\b[^.\n]{0,40}\b(?:pads?|exposed pad|EP|thermal pad|paddle)\b|"
                           r"\b(?:thermal|stitch\w*)\s+vias?\b[^.\n]{0,40}\b(?:in|under|inside|into|within|beneath|through)\s+(?:the\s+)?(?:exposed pad|EP|thermal pad|paddle|U\d+\b)|via[- ]in[- ]pad", re.I),
     "negation": re.compile(r"\b(?:never|not|no|don[’']?t|do not|avoid|without|instead of|forbidden|not allowed|next to|beside|around|near|outside|adjacent|alongside)\b", re.I),
     "rule": "No via in an SMD pad (ViasUnderSMD is Not allowed)",
     "why": "JLC makes via-in-pad only as filled and plated-over vias, which cost extra, and an open via in a pad wicks solder away. "
            "Put the thermal vias next to the pad instead, outside the paste window, or leave the pad to the top copper."},
]


def _path(project):
    return store.pdir(project) / FILE


def _now():
    return store.now()


def _empty():
    return {"seq": 0, "items": []}


class LedgerCorrupt(Exception):
    """ledger.json exists but cannot be read: the student is told, the file is left as it is, and nothing is written over it."""


def load(project):
    p = _path(project)
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _empty()
    except OSError as exc:
        raise LedgerCorrupt(f"The Findings list ({p.name}) cannot be read: {exc}. It was left as it is.") from exc
    try:
        d = json.loads(raw)
    except ValueError as exc:
        raise LedgerCorrupt(f"The Findings list ({p.name}) is damaged ({exc}). It was left as it is; copy the file somewhere safe and "
                            "ask for help before adding anything, so no item is lost.") from exc
    if isinstance(d, dict) and isinstance(d.get("items"), list):
        d.setdefault("seq", len(d["items"]))
        return d
    raise LedgerCorrupt(f"The Findings list ({p.name}) does not have the expected shape. It was left as it is.")


def _save(project, doc):
    p = _path(project)
    p.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=1)
    try:
        if p.read_text(encoding="utf-8") == text:       # the model is built on every poll: an unchanged ledger writes nothing
            return
    except OSError:
        pass
    tmp = store.safeio.long_path(p).with_name(f"{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")          # written whole beside the file, then swapped in: a crash leaves the old file or the new one
    store._write_text(tmp, text)
    try:
        for attempt in range(10):
            try:
                os.replace(tmp, p)
                break
            except PermissionError:           # Windows refuses the swap while a reader holds the file open: wait and retry, as store does
                if attempt == 9:
                    raise
                time.sleep(0.05)
    finally:
        tmp.unlink(missing_ok=True)


def _pcb_sha(project):
    try:
        import lineage
        pcb = lineage.linked_pcb(project)
        return lineage.sha256_file(pcb) if pcb else ""
    except Exception:       # noqa: BLE001 - no file is "no sha", never a crash
        return ""


def _hist(item, state, note):
    item.setdefault("history", []).append({"ts": _now(), "state": state, "note": str(note)[:400]})
    item["state"] = state


def _find(doc, item_id):
    for it in doc["items"]:
        if it["id"] == item_id:
            return it
    raise KeyError(f"no finding {item_id!r}")


def _norm(text):
    return re.sub(r"[\W_]+", " ", str(text).lower()).strip()        # every letter of every language counts: Hebrew titles do not collapse into one key


def key_of(text):
    return "adv:" + hashlib.sha256(_norm(text).encode("utf-8")).hexdigest()[:12]


_TOPICS = (("clearance", r"clearance|too close|spacing"), ("short", r"short[- ]?circuit|\bshort(?:s|ed)?\b"), ("unrouted", r"un-?routed|not routed"),
           ("sliver", r"sliver|solder ?mask"), ("silk", r"\bsilk"), ("hole", r"hole size|drill"), ("courtyard", r"courtyard"),
           ("erc", r"\bERC\b|electrical rule"), ("netlist", r"netlist"))


def stable_key(kind, title, detail=""):
    """A key for the DEFECT, not for the words that describe it: kind + the parts named + the rule/topic. The same defect worded twice
    (or checked twice) is one finding. "" when the text names no part and no topic (the caller then falls back to the title)."""
    text = f"{title} {detail}"
    refs = sorted(set(_REFS.findall(text)))
    topic = next((t for t, rx in _TOPICS if re.search(rx, text, re.I)), "")
    if not refs or not topic:
        return ""
    return f"sk:{kind}:{topic}:{','.join(refs)}"


# ---------------------------------------------------------------- adding

def _subject(it):
    """What a finding is about, for deciding whether an earlier reason still describes it: a DRC finding by its count and the objects the
    report names, any other by the parts its text names."""
    if it.get("kind") == "drc":
        return ["drc", it.get("count"), sorted([str(o.get("a")), str(o.get("b"))] for o in it.get("objects") or [] if isinstance(o, dict))]
    return ["refs", sorted(set(_REFS.findall(f"{it.get('title', '')} {it.get('detail', '')}")))]


def _expire_reason(it):
    """W12: the reason of an earlier acceptance goes on describing what was accepted. When the finding is open again and its subject is not the
    one that was accepted (other objects, other count, or no record of what it was), the reason is dropped from the finding; the history
    keeps it (it was written there when it was accepted)."""
    if it.get("state") not in OPEN_STATES or not it.get("reason"):
        return
    if it.get("accepted_subject") == _subject(it) and it.get("accepted_subject") is not None:
        return
    _hist(it, it["state"], "the earlier reason is no longer shown: it was written for other findings than these")
    it["reason"] = ""
    it.pop("reason_cut", None)
    it.pop("accepted_anyway", None)
    it.pop("accepted_subject", None)


def add(project, key, kind, title, detail="", page="", check=None, source="", severity="warn", extra=None, reopen_closed=True):
    """The item for `key`; created open, or returned as it is when it is already open / waiting. A closed item whose finding is back is
    re-opened (its history says so). An accepted item stays accepted until the file changes (see view)."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    title, detail = plain(title), _unmark(detail)        # stored as the student reads them, never raw markdown (live 21/12: "IC pins:**")
    with _LOCK:
        doc = load(project)
        sk = (extra or {}).get("skey")
        for it in doc["items"]:
            if it["key"] == key or (sk and it.get("skey") == sk and it["kind"] == kind):
                if it["state"] == "closed" and reopen_closed:
                    _hist(it, "open", "the finding is back")
                if title and it["state"] in OPEN_STATES:
                    same_class = (it.get("wording_class") or "") == ((extra or {}).get("wording_class") or "")
                    if it["title"] != str(title)[:200] and same_class:       # W14: the earlier wording is kept only while it describes the same thing
                        _hist(it, it["state"], f"earlier wording: {it['title']}")       # a reworded repeat never erases the first wording
                    it["title"] = str(title)[:200]
                    if detail:
                        it["detail"] = str(detail)[:2000]
                    if extra:
                        it.update(extra)
                _expire_reason(it)
                _save(project, doc)
                return it
        doc["seq"] += 1
        sha = _pcb_sha(project)
        conflict = (advice_conflict(f"{title}. {detail}") or rule_conflict(project, f"{title}. {detail}")) if kind == "hand_step" else None
        it = {"id": f"F-{doc['seq']:03d}", "key": key, "kind": kind, "title": str(title)[:200], "detail": str(detail)[:2000], "page": page,
              "state": "open", "severity": severity, "source": source, "check": check or {"type": "manual"},
              "opened_sha256": sha, "last_check": None, "reason": "", "history": [], "created": _now()}
        if conflict:
            it["conflict"] = conflict
        if extra:
            it.update(extra)
        _hist(it, "open", f"opened by {source or kind}")
        doc["items"].append(it)
        _save(project, doc)
        return it


def advice_conflict(text):
    """The system rule that advice text breaks, or None: {"id", "rule", "why"}. A sentence that says "never ..." is not advice to do it."""
    for sent in re.split(r"(?<=[.!?])\s+|\n+", str(text)):
        for r in SYSTEM_RULES:
            if r["pattern"].search(sent) and not r["negation"].search(sent):
                return {"id": r["id"], "rule": r["rule"], "why": r["why"]}
    return None


# W30: advice that fixes DRC violations by changing a rule that has none. The count comes from the DRC record of THIS board file.
_CHANGE = re.compile(r"\b(?:disable|disabling|change|changing|reduce|reducing|lower|lowering|relax|relaxing|remove|removing|delete|deleting|widen|"
                     r"increase|decrease|set|edit|editing|turn off|switch off|loosen)\b", re.I)
_FIXING = re.compile(r"\b(?:clear|fix|fixing|resolve|resolving|get rid|violations?|errors?|DRC)\b", re.I)
_NEG = re.compile(r"\b(?:never|not|don[’']?t|do not|avoid|instead of|no need)\b", re.I)


def _norm_rule(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


_PARAM = re.compile(r"\(\s*[A-Za-z][\w ]*=\s*(\d+(?:\.\d+)?)\s*(mm|mil)\s*\)", re.I)
_VALUE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(mm|mils?)\b", re.I)


def _mm(v, unit):
    return float(v) * (0.0254 if unit.lower().startswith("mil") else 1.0)


def _key_values(key):
    return [round(_mm(v, u), 4) for v, u in _PARAM.findall(str(key))]


def zero_rule_conflict(text, counts):
    """None, or {"id": "drc_zero_rule", "rule", "why"}: a sentence that tells the student to change a design rule in order to clear violations,
    where that rule is identified reliably and has 0 violations. counts: the DRC record's {Altium rule description: n}, e.g.
    "Silk To Solder Mask (Clearance=0.1524mm) (IsPad),(All)". The rule KIND is the description before its first "(" (as the DRC report names it);
    the advice names it in words ("SilkToSolderMaskClearance", "silk to solder mask"). When the kind has several rules (different parameters) the
    advice must also state a value (mil or mm) that equals the parameter of exactly one of them. If the rule cannot be identified this way, nothing
    is claimed and nothing is refused (None): a count is never stated for a rule that was not matched."""
    counts = dict(counts or {})
    hot = sorted((k for k, v in counts.items() if v > 0), key=lambda k: -counts[k])
    if not hot:
        return None
    for sent in re.split(r"(?<=[.!?])\s+|\n+", str(text)):
        if not _CHANGE.search(sent) or not _FIXING.search(sent) or _NEG.search(sent):
            continue
        low = _norm_rule(sent)
        stated = {round(_mm(v, u), 4) for v, u in _VALUE.findall(sent)}
        kinds = {}
        for k in counts:
            kind = _short(k)
            if len(_norm_rule(kind)) >= 5 and _norm_rule(kind) in low:
                kinds.setdefault(kind, []).append(k)
        span = {k: (low.find(_norm_rule(k)), low.find(_norm_rule(k)) + len(_norm_rule(k))) for k in kinds}
        kinds = {k: v for k, v in kinds.items() if not any(o != k and (span[o][0] <= span[k][0] and span[k][1] <= span[o][1]) or ((span[k][0] == span[o][1] or span[k][1] == span[o][0]) and len(_norm_rule(k)) < len(_norm_rule(o))) for o in kinds)}    # "Clearance" inside "...MaskClearance"
        if len(kinds) != 1:
            continue                                   # no rule kind named, or two: cannot be mapped reliably
        keys = next(iter(kinds.values()))
        if len(keys) > 1:
            keys = [k for k in keys if any(abs(a - b) <= 0.002 for a in _key_values(k) for b in stated)]
            if len(keys) != 1:
                continue                               # the value does not pick exactly one rule
        key = keys[0]
        if counts[key] == 0:
            return {"id": "drc_zero_rule", "rule": f"{key}: 0 violations in the last design rule check of this board file",
                    "why": "Changing a rule that has no violations clears nothing. The violations are in: "
                           + ", ".join(f"{k} ({counts[k]})" for k in hot[:4]) + "."}
    return None


def rule_conflict(project, text):
    """zero_rule_conflict with the DRC counts of the file as it is now (None when the check is missing, partial or made on another version of the file)."""
    try:
        rec = _drc_record(project)
        if not rec or not (rec.get("drc") or {}).get("complete") or rec.get("pcb_sha256") != _pcb_sha(project):
            return None
        return zero_rule_conflict(text, (rec.get("drc") or {}).get("rules"))
    except Exception:       # noqa: BLE001
        return None


_HAND = re.compile(
    r"\b(?:by hand|manually|yourself)\b[^.\n]{0,40}\bAltium\b|\bAltium\b[^.\n]{0,40}\b(?:by hand|manually|yourself)\b|"
    r"\b(?:in|inside|with) Altium\b[^.\n]{0,60}\b(?:Tools|Place|Design|Edit|View|File|Reports|Project)\s*>|"
    r"\b(?:Tools|Place|Design|Edit|Reports)\s*>\s*[A-Z][^.\n]{0,40}\bin Altium\b|"
    r"\b(?:you (?:need|have|must|should|can) (?:to )?|please |then |next,? |now )?(?:open|move|edit|fix|add|widen|repour|re-?pour|delete|change|set|draw|route|run|place|rotate|select|replace|swap)\b"
    r"[^.\n]{0,80}\b(?:in|inside|with) Altium\b", re.I)
_TOOL_SIDE = re.compile(r"\b(?:the tool|this tool|the app|the system|pcb advisor|the server|the agent|I(?:'ve| have| did)?)\b[^.\n]{0,30}\b(?:ran|runs|drew|draws|placed|places|routed|routes|did|does|will do|has done)\b", re.I)


# Not a step for the student: the agent doing it, an offer or a question, or a sentence that says nothing needs doing by hand.
_NOT_STEP = re.compile(
    r"\b(?:I(?:'ll|’ll| will| can| could| would| am going to|'m going to|’m going to)|let me|shall I|should I|do you want me|want me to|tell me to|ask me to"
    r"|or tell me|no need|(?:do not|don't|don’t|doesn't|doesn’t|does not|did not|didn't) (?:need|have) to|not need to|nothing to do|never need|"
    r"without having to|(?:you )?(?:need|have) not)\b", re.I)
_WIDE = re.compile(r"\bin Altium\b[^.\n]{0,80}\b(?:move|set|change|edit|tent|fix|delete|add|run|open|drag|disable)\b|\b(?:by hand|manually|yourself)\b", re.I)
_REFS = re.compile(r"\b[A-Z]{1,3}\d{1,3}\b")
_ANNOTATION = re.compile(r"\n\n(?:Do not follow the (?:step in F-\d+|advice in this reply)|Tracked on your Findings list(?::| \()|Nothing in this reply was added to your Findings list|A limit of this tool:|Correction:|Not done:).*\Z", re.S)


def original(text):
    """The agent's own text: what annotate_reply appended (the Tracked line, a refusal, a correction) is taken off, so a reply has ONE identity
    whether it is looked at when it is written or read back from the stored chat."""
    return _ANNOTATION.sub("", str(text or "")).strip()


def _sentences(text):
    for sent in re.split(r"(?<=[.!?])\s+|\n+", str(text or "")):
        s_ = sent.strip(" \t-*•>#")
        if len(s_) >= 12:
            yield s_


_CLAUSES = re.compile(r"[,;:]|\s(?:so|but|and then|then|yet)\s", re.I)


def _flat(text):
    """The text with the point of a decimal number taken out ("0.5 mm" is "05 mm"): the step patterns stop at a sentence end, not at a number."""
    return re.sub(r"(?<=\d)\.(?=\d)", "", text)


def _is_step(sent):
    """A hand step is asked of the student: the clauses where the agent does it, offers it, or says nothing is needed are set aside, and what
    is left must still read as a hand step. "I can't move parts for you, so move C3 by hand in Altium" keeps its second half."""
    if sent.rstrip().endswith("?"):
        return False
    rest = _flat(" ".join(c for c in _CLAUSES.split(sent) if c and not (_TOOL_SIDE.match(c.strip()) or _NOT_STEP.search(c))))
    return bool(_HAND.search(rest) or _WIDE.search(rest))


def hand_steps(text):
    """The sentences of a text that tell the student to do something by hand in Altium (what the ledger must hold)."""
    return [s_[:400] for s_ in _sentences(text) if (_HAND.search(_flat(s_)) or _WIDE.search(_flat(s_))) and _is_step(s_)]


_META = re.compile(r"[^,;:]*\bFindings list\b.*$|(?:[,;:]\s*)?(?:(?:and|then|so)\s+)?(?:press|click|hit)\s+Done\b.*$", re.I)       # the clause about the list, not the step
_MARK = re.compile(r"\{\{src:[^}]*\}\}|\{\{ref:([^}]*)\}\}|\*\*|__|`|\[([^\]]*)\]\([^)]*\)")


def plain(text):
    """The text without chat markup: **bold**, `code`, [link](url) keep their words, {{ref:X}} becomes X, {{src:...}} goes."""
    return re.sub(r"\s+", " ", _MARK.sub(lambda m: m.group(1) or m.group(2) or "", str(text or ""))).strip(" \t-*•>#")


def _unmark(text):
    """The text without chat markup, its line breaks kept (plain() folds them into spaces)."""
    return "\n".join(_MARK.sub(lambda m: m.group(1) or m.group(2) or "", ln) for ln in str(text or "").split("\n"))


def _cut(text, n):
    text = plain(text)
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(" ,;:(") + "..."


def _strip_meta(sent):
    """The step without its clause about the Findings list or the Done button ("..., then press Done")."""
    return plain(_META.sub("", sent)).rstrip(" ,;:.")


def step_title(steps, text, suffix=""):
    """A short title for the reply's steps: the first step that is still a step once its clause about the Findings list or the Done button is
    taken off (then the next sentence of the reply), without the "Next:" lead-in or markup, cut at a word, never in the middle of one.
    `suffix` (the parts, " (C3, U1)") is kept whole inside the 90 characters."""
    cand = [x for x in map(_strip_meta, steps) if len(x) >= 12 and (_HAND.search(_flat(x)) or _WIDE.search(_flat(x))) and _is_step(x)]
    if not cand:
        cand = [x for x in map(_strip_meta, _sentences(text)) if len(x) >= 12][:1] or [_strip_meta(steps[0]) or plain(steps[0])]
    t = re.sub(r"^(?:Next|Then|Now|Instead)\s*[,:]\s*", "", cand[0], flags=re.I)
    return _cut(t[:1].upper() + t[1:], 90 - len(suffix)) + suffix


def _known_refs(project, refs):
    """(refs, filtered): the designators of `refs` that are parts of this project (not MCU pin names like PA10, nor file names like S4-08),
    and whether that could be told. With no parts known yet nothing can be told apart, so all are kept and filtered is False."""
    try:
        have = {r for l in store.bom_lines(project) for r in l.get("refs") or []} | set(store.pending_bom_refs(project))
    except Exception:       # noqa: BLE001
        return refs, False
    return ([r for r in refs if r in have], True) if have else (refs, False)


def _same_title(project, title, refs, live):
    """The hand-step item of the same title and parts, in ANY state: the same advice that reached the list by another road (live, then read
    back from the chat). Open, waiting or accepted: as it is. Closed: a live reply means the finding is back (as add() does for its own key);
    a reply read back from the chat leaves it closed, so a finding the student closed never comes back by itself."""
    n = _norm(title)
    with _LOCK:
        doc = load(project)
        for it in doc["items"]:
            if it["kind"] == "hand_step" and _norm(it["title"]) == n and sorted(it.get("refs") or []) == sorted(refs):
                if it["state"] == "closed" and live:
                    _hist(it, "open", "the finding is back")
                    _save(project, doc)
                return it
    return None


def track_message(project, text, ts="", source="agent", page="", live=True):
    """ONE item per reply: the hand steps it holds (title: a short line made from the first, detail: all of them and the reply) naming every
    part of this project the reply mentions. The key is the hash of the agent's own text, so the same reply never makes a second item, however
    it comes back (live, annotated, read from the stored chat); the same title and parts as an item in any state are that item. A closed or
    accepted item is left as it is. Returns the item or None. Never raises."""
    try:
        text = original(text)
        steps = hand_steps(text)
        if not steps:
            return None
        if any(_is_join_check(x) for x in steps):         # a reply that asks for the joins (alone or among other steps) is the one sheets:joins item, never a msg: item with the agent's partial list
            full = sync_sheets(project)
            if full:
                return full
            steps = [x for x in steps if not _is_join_check(x)] or steps
        refs, filtered = _known_refs(project, sorted(set(_REFS.findall(plain(text)))))
        key = "msg:" + hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:14]
        base = step_title(steps, text)
        in_steps, _ = _known_refs(project, sorted(set(_REFS.findall(plain(" ".join(steps))))))       # the title names the parts of the STEPS, not of the whole reply
        shown = [r for r in in_steps if not re.search(r"\b" + re.escape(r) + r"\b", base)][:3]       # the page shows only the title
        label = step_title(steps, text, f" ({', '.join(shown)})" if filtered and shown else "")
        same = _same_title(project, label, refs, live)
        if same:
            return same
        mech = any(re.search(r"\b(?:DRC|design rule|clearance|short|un-?routed)\b", x, re.I) for x in steps)
        return add(project, key, "hand_step", label, "\n".join(plain(x) for x in steps)[:2000] + ("\n\n" + _unmark(text)[:1500] if len(text) > 200 else ""), page=page, source=source,
                   check={"type": "drc_clean"} if mech else {"type": "manual"}, extra={"refs": refs}, reopen_closed=live)
    except LedgerCorrupt:
        raise
    except Exception as exc:       # noqa: BLE001
        print(f"(ledger: message not tracked: {type(exc).__name__}: {exc})", file=sys.stderr)
        return None


# T12: a check the agent says it did not finish ("I have not checked the Y1 drive level yet") must not vanish: it becomes an open item on the list.
_CHECK_WORD = re.compile(r"\b(?:check(?:ed|ing)?|verif(?:y|ied|ying)|confirm(?:ed|ing)?|comput(?:e|ed|ing)|calculat(?:e|ed|ing)|review(?:ed|ing)?|read|looked\s+up|compared)\b", re.I)
_UNFINISHED = re.compile(r"\b(?:not\s+(?:yet\s+)?(?:been\s+)?(?:checked|verified|confirmed|computed|calculated|reviewed|done|finished|read)|"
                         r"(?:have|has|had|did|do|could|can)(?:n['\u2019]?t|\s+not|not)\s+(?:yet\s+)?(?:\w+\s+)?(?:check|verify|confirm|compute|calculate|review|read|finish|complete)|"
                         r"(?:still|yet)\s+(?:to|need(?:s)?\s+to|must)\s+(?:be\s+)?(?:check|verif|confirm|comput|calculat|review|read)|"
                         r"unable\s+to\s+(?:check|verify|confirm|compute|calculate|read)|ran\s+out\s+of\s+(?:time|steps))", re.I)


def unfinished_checks(reply):
    """The sentences of a reply that say a check is not done (a check word and a not-done form in one sentence; a question is not one)."""
    out = []
    for sent in _sentences(original(reply)):
        if sent.rstrip().endswith("?"):
            continue
        if _CHECK_WORD.search(sent) and _UNFINISHED.search(sent):
            out.append(sent[:300])
    return out[:5]


def track_unfinished(project, reply, source="agent"):
    """One open hand_step item per unfinished check the reply names (same sentence, same item). Returns the items. Never raises."""
    items = []
    try:
        for sent in unfinished_checks(reply):
            it = add(project, "chk:" + hashlib.sha256(_norm(sent).encode("utf-8")).hexdigest()[:12], "hand_step", "Not done yet: " + _cut(sent, 150),
                     detail=sent, page="", source=source, check={"type": "manual"}, extra={"unfinished": True}, reopen_closed=False)
            if it:
                items.append(it)
    except LedgerCorrupt:
        raise
    except Exception as exc:       # noqa: BLE001
        print(f"(ledger: unfinished check not tracked: {type(exc).__name__}: {exc})", file=sys.stderr)
    return items


_BACKFILL_SEEN = {}


def backfill(project):
    """Hand-step advice the agent gave before this ledger existed (the stored chats) becomes items too: nothing said stays only in chat.
    The same key as the live path, so a reply already tracked is found, never added again. Reads a chat file again only when it changed."""
    return       # chat sentences are not findings: only structured ledger.track actions add items
    d = store.pdir(project) / "chats"
    try:
        files = sorted(d.glob("*.jsonl"))
    except OSError:
        return
    for f in files:
        try:
            st = f.stat()
            sig = (st.st_mtime_ns, st.st_size)
            if _BACKFILL_SEEN.get((str(project), str(f))) == sig:
                continue
            for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if isinstance(r, dict) and r.get("role") == "agent" and r.get("text") and not r.get("error") and not tracked_ids(r.get("applied")):       # a turn the agent tracked itself is its items, as when live
                    track_message(project, r.get("text"), r.get("ts", ""), source="agent (earlier chat)", live=False)
            _BACKFILL_SEEN[(str(project), str(f))] = sig
        except OSError:
            continue


def track_advice(project, text, source="agent", page=""):
    """The reply's hand steps as ONE ledger item. Returns [{"id", "title", "state", "conflict"?}] (empty when it holds none)."""
    it = track_message(project, text, source=source, page=page)
    if not it:
        return []
    return [{"id": it["id"], "title": it["title"], "state": it["state"], **({"conflict": it["conflict"]} if it.get("conflict") else {})}]


# ---------------------------------------------------------------- checks

def _short(rule):
    try:
        from checks import drc_jlc_map
        return drc_jlc_map.short(rule)
    except Exception:       # noqa: BLE001
        return re.split(r" \(|:", str(rule), maxsplit=1)[0].replace(" Constraint", "").strip()


def _drc_record(project):
    try:
        import board_results
        return (board_results.latest(project) or {}).get("board_check")
    except Exception:       # noqa: BLE001
        return None


def rule_counts(drc):
    out = {}
    for k, v in ((drc or {}).get("rules") or {}).items():
        out[_short(k)] = out.get(_short(k), 0) + int(v or 0)
    return out


def _evidence(project, sha, scope, examined, failed, check, detail=""):
    return {"ts": _now(), "check": check, "sha256": sha, "in_scope": scope, "examined": examined, "failed": failed, "detail": detail}


# E-M6: a finding about the BOM's own data has a condition the tool can read. These checks need no board file and no click: they run again whenever
# the ledger is read (so after every BOM change) and close the finding when the condition is met. A finding without one stays manual.
def _data_part_numbers(project):
    fitted = [l for l in store.bom_lines(project) if store.qty(l)]
    bad = [l for l in fitted if not store.has_part_number(l)]
    if not fitted:
        return None, "there are no fitted BOM lines to check yet", 0, 0
    return not bad, (f"{len(bad)} fitted line(s) still have no part number" if bad else "every fitted line has a supplier part number"), len(fitted), len(bad)


def _data_pins_read(project):
    # the DERIVED BOM and the gate's own count: the raw bom-log lines carry no pin data, so they would call every part "read"
    fitted = [l for l in store.bom(project, write=False) if store.qty(l)]
    if not fitted:
        return None, "there are no fitted BOM lines to check yet", 0, 0
    bad = store.pins_to_resolve(project)
    return not bad, (f"{len(bad)} part(s) have pins nobody has read against a datasheet" if bad else "no part waits for its pins to be read"), len(fitted), len(bad)


DATA_CHECKS = {"bom_part_numbers": _data_part_numbers, "pins_read": _data_pins_read}


def check_item(project, item, runner=None):
    """Run the item's check on the file as it is now. Returns {"status": pass|fail|not_checked, "detail", "evidence"}."""
    cur = _pcb_sha(project)
    typ = (item.get("check") or {}).get("type", "manual")
    if typ in ("drc_rule", "drc_clean"):
        rec = _drc_record(project)
        if (not rec or rec.get("pcb_sha256") != cur) and runner and cur:
            try:
                runner()
            except Exception as exc:       # noqa: BLE001 - a check that could not run is not_checked, with the reason
                return {"status": "not_checked", "detail": f"the design rule check could not run: {exc}", "evidence": None}
            rec = _drc_record(project)
        if not cur:
            return {"status": "not_checked", "detail": "there is no board file linked to check", "evidence": None}
        if not rec or rec.get("pcb_sha256") != cur:
            return {"status": "not_checked", "detail": "no design rule check on the board file as it is now: press Check board", "evidence": None}
        drc = rec.get("drc") or {}
        if not drc.get("complete"):
            return {"status": "not_checked", "detail": "the design rule check report was not read in full", "evidence": None}
        counts = rule_counts(drc)
        if typ == "drc_rule":
            n = counts.get(item["check"]["rule"], 0)
            ev = _evidence(project, cur, drc.get("total"), drc.get("total"), n, "drc_rule", f"{item['check']['rule']}: {n}")
            return {"status": "pass" if n == 0 else "fail", "detail": f"{item['check']['rule']}: {n} left", "evidence": ev, "count": n}
        n = int(drc.get("total") or 0)
        ev = _evidence(project, cur, n, n, n, "drc_clean", f"total {n}")
        return {"status": "pass" if n == 0 else "fail", "detail": f"the board check shows {n} violations", "evidence": ev, "count": n}
    if typ == "placement":
        return _check_placement(project, item, cur)
    if typ in DATA_CHECKS:
        ok, detail, n, bad = DATA_CHECKS[typ](project)
        if ok is None:
            return {"status": "not_checked", "detail": detail, "evidence": None}
        return {"status": "pass" if ok else "fail", "detail": detail, "evidence": _evidence(project, "", n, n, bad, typ, detail), "count": bad}
    return {"status": "not_checked", "detail": "the tool has no automatic check for this step. Accept it with a note of what you did, or leave it open.",
            "evidence": None}


def _placement_now(project):
    """(warnings, refs that have a pad on the saved board): the placement distance warnings measured on the saved PcbDoc, read offline (no Altium)."""
    from altium import bridge, layout
    from altium.pcbdoc import read_pcbdoc
    saved = read_pcbdoc(bridge._project_pcb(project), geometry=True)
    return layout.decap_distance_warnings(saved, bridge._netlist_parts(project)), {p.get("ref") for p in saved.get("pads", []) if isinstance(p, dict)}


def _check_placement(project, item, cur):
    """Re-measure a placement warning on the board file as it is now. Passes only when its part is measurable and the warning is gone."""
    def nc(why):
        return {"status": "not_checked", "detail": why, "evidence": None}
    if not cur:
        return nc("there is no board file linked to check")
    ref = (item.get("refs") or [""])[0]
    if "place:worse:" in item.get("key", ""):
        return nc("a comparison with the previous placement cannot be re-measured: accept it as designed or place again")
    try:
        warns, measured = _placement_now(project)
    except Exception as exc:       # noqa: BLE001 - a check that could not run is not_checked, with the reason
        return nc(f"the saved board could not be read: {type(exc).__name__}")
    now = {}
    for w in warns:
        pk = placement_key(w)
        if pk:
            now.setdefault(pk[0], w)
    ev = _evidence(project, cur, 1, 1, 1 if item["key"] in now else 0, "placement", ref)
    if item["key"] in now:
        return {"status": "fail", "detail": now[item["key"]], "evidence": ev}
    if ref not in measured:
        return nc(f"{ref or 'the part'} has no pad on the saved board, so it could not be measured")
    return {"status": "pass", "detail": f"{ref} is within the practice on the saved board", "evidence": ev}


# ---------------------------------------------------------------- the student's moves

def mark_done(project, item_id, runner=None):
    """"Done, check again": the check runs on the file as it is now. Only a passing check closes the item. Returns the item with
    "check": {"status", "detail"}. An item whose file has not changed since it was last looked at is not closed by saying so."""
    with _LOCK:
        doc = load(project)
        it = _find(doc, item_id)
        if it["state"] not in OPEN_STATES:
            raise ValueError(f"{item_id} is {it['state']}: nothing to check")
        cur = _pcb_sha(project)
        last = (it.get("last_check") or {}).get("sha256") or it.get("opened_sha256")
        needs_file = (it.get("check") or {}).get("type") in ("drc_rule", "drc_clean")
        if needs_file and cur and last and cur == last and (it.get("last_check") or {}).get("status") != "not_checked":
            _hist(it, "open", "marked done, but the board file has not changed since it was last checked")
            it["check_result"] = {"status": "fail", "detail": "the board file has not changed since the last check: nothing to check again"}
            _save(project, doc)
            return it
        _hist(it, "student_fixed", "the student says it is done")
        _save(project, doc)
    res = check_item(project, it, runner)          # outside the lock: it may run a long step
    with _LOCK:
        doc = load(project)
        it = _find(doc, item_id)
        it["check_result"] = {"status": res["status"], "detail": res["detail"]}
        if res["status"] in ("pass", "fail") and (it.get("check") or {}).get("type") == "placement":
            it.pop("stale_measure", None)           # only a placement measurement makes the quoted distance current (a DRC check does not measure it)
        if res.get("evidence"):
            it["last_check"] = {**res["evidence"], "status": res["status"]}
        if res["status"] == "pass":
            _hist(it, "closed", f"re-checked on the file ({it['last_check']['sha256'][:12]}): {res['detail']}")
        elif res["status"] == "fail":
            _hist(it, "open", f"re-checked: still there ({res['detail']})")
            if "count" in res:
                it["count"] = res["count"]
        else:
            it["state"] = "student_fixed"          # waiting for a check; says why
            it["history"].append({"ts": _now(), "state": "student_fixed", "note": f"not re-checked: {res['detail']}"})
        _save(project, doc)
        return it


def accept(project, item_id, reason, make_anyway=False):
    """Accept the finding with a reason (at least MIN_REASON characters of words). A finding the fab may reject also needs make_anyway.
    A placement warning is a decision of the student, not a fab reject: one click, the default reason is recorded."""
    reason = str(reason or "").strip()
    if not reason:
        with _LOCK:
            if (_find(load(project), item_id).get("kind")) == "placement":
                reason = PLACEMENT_DEFAULT_REASON
    if len(reason) < MIN_REASON or not re.search(r"[A-Za-z֐-׿]{3}", reason):
        raise ValueError("a reason is needed to accept a finding: say in a sentence why it is fine")
    with _LOCK:
        doc = load(project)
        it = _find(doc, item_id)
        if it["state"] == "accepted":
            return it
        if it.get("jlc_reject") and not make_anyway:
            raise ValueError("the fab may reject this: to accept it anyway, give the reason and confirm 'make anyway'")
        it["reason"] = reason[:REASON_CAP]
        if len(reason) > REASON_CAP:
            it["reason_cut"] = f"kept the first {REASON_CAP} of {len(reason)} characters"
        else:
            it.pop("reason_cut", None)
        it["accepted_sha256"] = _pcb_sha(project)
        it["accepted_subject"] = _subject(it)
        it["accepted_anyway"] = bool(make_anyway)
        _hist(it, "accepted", f"accepted: {reason[:REASON_CAP]}")
        _save(project, doc)
        return it


def reopen(project, item_id, note="reopened by the student"):
    with _LOCK:
        doc = load(project)
        it = _find(doc, item_id)
        _hist(it, "open", note)
        it.pop("accepted_sha256", None)
        _save(project, doc)
        return it


# ---------------------------------------------------------------- syncing with what Altium said

def _class_rows(rec):
    drc = (rec or {}).get("drc") or {}
    counts = rule_counts(drc)
    lines = drc.get("violations") or []
    try:
        import violation_pairs as vp
    except Exception:       # noqa: BLE001
        vp = None
    by_rule = {}
    for ln in lines:
        by_rule.setdefault(_short(str(ln).partition(":")[0]), []).append(ln)
    rows = []
    for rule, n in counts.items():
        ls = by_rule.get(rule, [])
        pairs = vp.group(ls)[:20] if vp else []
        try:
            from checks import drc_origin
            import readiness
            ll = drc_origin.library_lines(ls)
            lib = {}
            for ref, _ in ll:
                lib[ref] = lib.get(ref, 0) + 1
            classes = [readiness.line_class(ln) for _, ln in ll]
            split = {"within": classes.count("JLC-accept"), "below": classes.count("JLC-reject"),
                     "unread": len(classes) - classes.count("JLC-accept") - classes.count("JLC-reject")}
            fix = sorted({ref for (ref, _), c in zip(ll, classes) if c == "JLC-reject"})       # the footprints whose own copper is below the fab minimum
        except Exception:       # noqa: BLE001
            lib, split, fix = {}, {}, []
        rows.append({"rule": rule, "count": n, "listed": len(ls), "pairs": pairs, "library": lib, "library_split": split, "fix_footprints": fix, "lines": ls[:n],
                     "details": [vp.pair_words(p) for p in pairs[:8]] if vp else [str(x)[:160] for x in ls[:8]]})
    return rows


def _board_context(project):
    """(usual, layers): whether the measured fab limits are for this board, and its layer count. Read once per sync."""
    try:
        import readiness
        import project as projects_mod
        usual = readiness.usual_board(project)
        try:
            layers = projects_mod.layers(project)
        except Exception:       # noqa: BLE001
            layers = None
        return usual, layers
    except Exception:       # noqa: BLE001 - cannot judge: the rule-name answer stands
        return False, None


def _split(row, usual, layers):
    """{reject, accept, cosmetic, unclassified, unlisted} counts of one rule row by the same line classification the Check board banner
    uses, or None when the measured limits are not for this board. A counted violation with no line is `unlisted`, never accept."""
    if not usual:
        return None
    try:
        import readiness
        lines = row.get("lines") or []
        out = {"reject": 0, "accept": 0, "cosmetic": 0, "unclassified": 0, "unlisted": max(0, row["count"] - len(lines))}
        key = {"JLC-reject": "reject", "JLC-accept": "accept", "cosmetic": "cosmetic", "unclassified": "unclassified"}
        for v in lines:
            out[key[readiness.line_class(v, layers)]] += 1
        return out
    except Exception:       # noqa: BLE001
        return None


def _is_reject(split, named):
    """A fab reject when a line measures below the fab minimum; when some violation is unclassified or unlisted nothing is guessed and the
    rule-name answer `named` stands; False only when every counted violation is JLC-accept or cosmetic."""
    if split is None:
        return named
    if split["reject"]:
        return True
    if split["unclassified"] or split["unlisted"]:
        return named
    return False


def _split_words(split, count):
    """The split in plain words for the item title, or "" when no line was judged by size."""
    if not split or not (split["reject"] or split["accept"] or split["cosmetic"]):
        return ""
    if split["accept"] == count:
        return "all within JLC's minimum: your rule is stricter than the fab's"
    parts = []
    if split["reject"]:
        parts.append(f"{split['reject']} below JLC's minimum (the fab rejects these)")
    if split["accept"]:
        parts.append(f"{split['accept']} JLC accepts (below your own rule only: JLC's minimum is lower)")
    if split["cosmetic"]:
        parts.append(f"{split['cosmetic']} cosmetic (printed, not cut)")
    if split["unclassified"]:
        parts.append(f"{split['unclassified']} not judged (no size, or no JLC minimum to compare with)")
    if split["unlisted"]:
        parts.append(f"{split['unlisted']} not listed in the report")
    return ", ".join(parts)


_PLACE_DIST = re.compile(r"^(?:placement error: )?([A-Z]{1,3}\d{1,3}) (?:is [\d.]+ mm from |\(load capacitor of |is nearer to the IC )")
_PLACE_KINDS = (("esd", r"\bESD\b"), ("crystal", r"load capacitor|crystal|oscillator"), ("connector", r"BOM role names it"),
                ("worse", r"this placement is worse"), ("decap", r"."))


def placement_key(text):
    """(key, kind, refs) of a placement-practice warning (a part farther from its pin / crystal / connector than the practice asks), or None for any
    other text. The key is the kind and the parts named, never the distance, so a re-placement that says it again with other numbers is one finding."""
    t = str(text or "").strip()
    m = _PLACE_DIST.match(t)
    if not m:
        return None
    refs = [m.group(1)]           # the subject part only: pin names and the part it is measured to change between placements, the defect does not
    xt = re.match(r"^(?:placement error: )?\S+ \(load capacitor of ([A-Z]{1,3}\d{1,3})\)", t)
    if xt:
        refs.append(xt.group(1))      # a load cap of another crystal is another finding
    kind = next(k for k, rx in _PLACE_KINDS if re.search(rx, t, re.I))
    return f"place:{kind}:{','.join(refs)}", kind, refs


def _first_mm(text):
    m = re.search(r"(\d+(?:\.\d+)?) mm", text)
    return float(m.group(1)) if m else None


def _refresh_accepted_placement(project, key, text):
    """An accepted placement item says what was accepted: when a later placement reports the same part with other words, the item shows the new text
    (the old wording stays in its history). It is re-opened (one click to accept again) when the problem changed or the distance grew; a part that is
    now nearer or the same keeps the acceptance with the new numbers."""
    with _LOCK:
        doc = load(project)
        for it in doc["items"]:
            if it["key"] != key or it.get("kind") != "placement" or it["state"] != "accepted" or it["title"] == str(text)[:200]:
                continue
            old = it["title"]
            # the problem is the subject up to the distance and the advice after the first ':' / ';': the pin and the part it is measured to may change
            shape = lambda t: (t.split(" mm", 1)[0].rsplit(" ", 1)[0], re.sub(r"\d+(?:\.\d+)?", "N", re.split(r"[:;]", t, maxsplit=1)[-1]))
            a, b = _first_mm(old), _first_mm(text)
            grew = shape(old) != shape(text) or a is None or b is None or b > a
            it["history"].append({"ts": _now(), "state": "accepted", "note": f"earlier wording: {old}"})
            it["title"] = str(text)[:200]
            if grew:
                _hist(it, "open", "a later placement reports this part worse or differently: accept it again if it is still fine")
                it.pop("accepted_sha256", None)
            _save(project, doc)
            return


_MEASURE_MM = r"\d+(?:\.\d+)?\s*mm\b"
_DISTANCE_WORD = re.compile(r"\b(?:from|at|away|apart|distance|closer|farther|further|far|nearer|near)\b", re.I)


def _quotes_measurement(project, it):
    """An agent-made step whose text quotes a DISTANCE in mm of one of the parts it names ("C12 at 6.61 mm", "C11 is 8.9 mm from U1"): its evidence is
    a placement measurement. A distance word must stand between the part and the number or right after it, so a track width or a pad size is not one.
    The parts are the item's own, else the ones its text names (a step the agent filed with ledger.track has no refs). Never decided by which part."""
    if it.get("kind") != "hand_step" or not str(it.get("source", "")).startswith("agent"):
        return False
    text = f"{it.get('title', '')}\n{it.get('detail', '')}"
    refs = it.get("refs") or _known_refs(project, sorted(set(_REFS.findall(text))))[0]
    for r in refs:
        for m in re.finditer(r"\b" + re.escape(r) + r"\b[^.;\n]{0,40}?" + _MEASURE_MM, text):
            if _DISTANCE_WORD.search(m.group(0) + text[m.end():m.end() + 12]):
                return True
    return False


def _placement_replaced(project):
    """A new placement replaces the board the earlier checks measured: the result of a placement check ("Checked: within the practice") and the
    measurement an agent step quoted belong to the previous placement. The first is dropped; the second is marked, and the item's own re-check
    ("Done, check again") measures again."""
    with _LOCK:
        doc = load(project)
        changed = False
        for it in doc["items"]:
            if (it.get("check") or {}).get("type") == "placement" and (it.get("check_result") or it.get("last_check")):
                it.pop("check_result", None)
                it["last_check"] = None
                changed = True
                continue
            if (it.get("check") or {}).get("type") in ("drc_clean", "drc_rule") and it["state"] in OPEN_STATES and it.get("check_result"):
                it.pop("check_result", None)          # W15-b: it measured the replaced board; last_check's sha makes the next re-check run on the new one
                changed = True
            if it["state"] in OPEN_STATES and not it.get("stale_measure") and _quotes_measurement(project, it):
                it["stale_measure"] = True
                changed = True
        if changed:
            _save(project, doc)


def sync_placement(project, warnings):
    """The placement warnings of ONE successful placement (decoupling / crystal / ESD / connector distances) become Findings items on the Layout page:
    one per kind+parts, an item already there is updated not duplicated, and an item the placement no longer reports is closed (an accepted one too:
    it no longer applies). Accepting is one click. They are warnings: never blocking, and never a way to say 'I did it' (the tool cannot verify a move)."""
    seen = {}
    for w in warnings or []:
        pk = placement_key(w)
        if pk and pk[0] not in seen:
            seen[pk[0]] = (pk, str(w).removeprefix("placement error: "))
    _placement_replaced(project)
    for key, (pk, text) in seen.items():
        _refresh_accepted_placement(project, key, text)
        add(project, key, "placement", text, "The placer could not meet this placement practice. It is your decision: accept it as designed, or move the part in Altium, "
            "save, and press Check again (the tool re-measures the saved board).", page="pcb", check={"type": "placement"}, source="place", severity="warn", extra={"refs": pk[2]})
    with _LOCK:
        doc = load(project)
        changed = False
        for it in doc["items"]:
            if it.get("kind") == "placement" and it["state"] != "closed" and it["key"] not in seen:
                _hist(it, "closed", "the latest placement no longer reports this")
                changed = True
        if changed:
            _save(project, doc)
    return load(project)


def refresh_placement(project):
    """W15: Check board re-measures the placement practices on the board file as it is now (the same read-back Place uses: layout.decap_distance_warnings),
    so a part moved by hand closes or updates its finding without a 'Check again' per finding. Runs once per board file that has a complete check
    on it. A practice newly found is a finding; a finding whose part is measured and no longer reported is closed; one whose part cannot be measured
    (no pad on the saved board) or that only a comparison with the previous placement can tell ('worse') is left as it is."""
    cur = _pcb_sha(project)
    rec = _drc_record(project)
    if not cur or not rec or rec.get("pcb_sha256") != cur or not (rec.get("drc") or {}).get("complete"):
        return
    with _LOCK:
        if load(project).get("placement_synced") == cur:
            return
    try:
        warns, measured = _placement_now(project)
    except Exception:       # noqa: BLE001 - not measurable: the findings stay as they are, and this file is not read again on every poll
        warns, measured = None, set()
    if _pcb_sha(project) != cur:       # Altium saved while the file was being read: the result belongs to no checked file, so it is dropped
        return
    if warns is None:
        with _LOCK:
            doc = load(project)
            doc["placement_synced"] = cur
            _save(project, doc)
        return
    now = {}
    for w in warns or []:
        pk = placement_key(w)
        if pk and pk[0] not in now:
            now[pk[0]] = (pk, str(w).removeprefix("placement error: "))
    for key, (pk, text) in now.items():
        _refresh_accepted_placement(project, key, text)
        add(project, key, "placement", text, "The placer could not meet this placement practice. It is your decision: accept it as designed, or move the part in Altium, "
            "save, and press Check board (the tool re-measures the saved board).", page="pcb", check={"type": "placement"}, source="place", severity="warn", extra={"refs": pk[2]})
    with _LOCK:
        doc = load(project)
        for it in doc["items"]:
            if it.get("kind") == "placement" and it["state"] != "closed" and it["key"] not in now and "place:worse:" not in it["key"]:
                if (it.get("refs") or [""])[0] in measured:
                    _hist(it, "closed", f"measured on the board file as it is now ({cur[:12]}): within the practice")
        doc["placement_synced"] = cur
        _save(project, doc)


def sync_erc(project):
    """One item per ERC run that found violations (page sch, check type erc, keyed to the run's seq); the item of an older run is closed.
    Accepting it is one click (ERC_DEFAULT_REASON) and is what lets the Schematic stage reach "done". A clean, stale or unreadable run adds nothing."""
    try:
        import erc_results
        pub = erc_results.public(project)
    except Exception:       # noqa: BLE001
        return
    if not pub or pub.get("stale") or pub.get("state") == "unchecked":
        return
    total = (pub.get("counts") or {}).get("total")
    with _LOCK:
        doc = load(project)
        for it in doc["items"]:
            if (it.get("check") or {}).get("type") == "erc" and it["state"] in OPEN_STATES and (it["check"].get("seq") != pub.get("seq") or pub.get("state") == "clean"):
                _hist(it, "closed", "a newer ERC run replaced this one")
        _save(project, doc)
    if pub.get("state") == "violations" and isinstance(total, int) and total > 0:
        add(project, f"erc:{pub.get('seq')}", "drc", f"ERC: {total} violation{'' if total == 1 else 's'} on the schematic", pub.get("line") or "", page="sch",
            check={"type": "erc", "seq": pub.get("seq")}, source="ERC", extra={"count": total}, reopen_closed=False)


def sync_drc(project):
    """Bring the ledger to the newest design rule check: one item per rule class with violations (count and the objects the report
    names), a class that no longer has any on a complete check of THIS file is closed with that evidence. A check made on another
    version of the file changes nothing here: it says nothing about this one."""
    rec = _drc_record(project)
    if not rec or not (rec.get("drc") or {}).get("complete"):
        return load(project)
    cur = _pcb_sha(project)
    if not cur or rec.get("pcb_sha256") != cur:
        return load(project)
    try:
        from checks import drc_jlc_map
    except Exception:       # noqa: BLE001
        drc_jlc_map = None
    rows = _class_rows(rec)
    try:
        from checks import drc_origin as _dro
        all_vias = _dro.via_positions((rec.get("drc") or {}).get("violations"))      # the vias of the whole report, not of one rule
    except Exception:       # noqa: BLE001
        all_vias = None
    usual, layers = _board_context(project)
    try:
        import readiness
        no_copper_ok = readiness.board_routed(project)       # unknown counts as routed: nothing is relabelled on a guess
    except Exception:       # noqa: BLE001
        no_copper_ok = True
    seen = set()
    with _LOCK:
        for r in rows:
            if r["count"] <= 0:
                continue
            seen.add(r["rule"])
            jlc = drc_jlc_map.jlc_item(r["rule"]) if drc_jlc_map else None
            split = _split(r, usual, layers)
            strict = r["rule"] in ("Short-Circuit", "Un-Routed Net") or _is_reject(split, bool(jlc))
            detail = "; ".join(r["details"]) if r["details"] else f"{r['count']} violations; the report lists none of them by object"
            if r["rule"] in ("Minimum Solder Mask Sliver", "Silk To Solder Mask"):       # A47: the share that comes from open vias
                try:
                    from checks import drc_origin
                    share = drc_origin.via_share(r["lines"], all_vias)
                    n_via = share["sliver"] + share["silk"]
                except Exception:       # noqa: BLE001
                    n_via = 0
                if n_via:
                    detail = (f"Open vias: {n_via} of {r['listed']} listed come from vias that have a mask opening (a tented via has none). "
                              "The tool tents the vias it draws, on both sides. Vias still open were drawn by an earlier route or by hand, or were changed "
                              "afterwards: route again, or tent them in Altium (Find Similar Objects on one via, then tick Tented on top and bottom in Properties). " + detail)
            if r.get("library"):       # the note comes first: add() keeps only the first 2000 characters
                lib = sorted(r["library"].items(), key=lambda kv: -kv[1])
                sp = r.get("library_split") or {}
                parts = [f"{sp[k]} {w}" for k, w in (("within", "within the fab minimum (can be accepted)"), ("below", "below the fab minimum (fix these)"),
                                                     ("unread", "with no measured value to judge")) if sp.get(k)]
                detail = (f"Library footprint, not the routing: {sum(r['library'].values())} of {r['listed']} listed are inside the pads of "
                          + ", ".join(f"{ref} ({n})" for ref, n in lib[:4]) + ". The footprint comes with the part. Of these: "
                          + ", ".join(parts) + ". " + detail)
            words = _split_words(split, r["count"])
            sep = ", " if words.startswith("all ") else ": "
            title = f"DRC {r['rule']}: {r['count']} {'violation' if r['count'] == 1 else 'violations'}" + (sep + words if words else "")
            wclass = ""
            try:
                import readiness as _rd
                broken = _rd.broken_words(r["rule"], r["count"])
            except Exception:       # noqa: BLE001
                broken = None
            if broken:       # O8: an open connection or a short is not a fab-minimum problem; it still blocks
                title = f"DRC {r['rule']}: {broken}"
            if r["rule"] == "Un-Routed Net" and not no_copper_ok:
                wclass = "not_routed"          # W14: on a board with no copper yet these are "not routed yet", not a fab reject
                title = f"DRC {r['rule']}: {r['count']} {'violation' if r['count'] == 1 else 'violations'}: not routed yet (the board has no copper: press Route board)"
            it = add(project, f"drc:{r['rule']}", "drc", title, detail, page="pcb", check={"type": "drc_rule", "rule": r["rule"]},
                     source="design rule check", severity="block" if strict else "warn",
                     extra={"wording_class": wclass, "count": r["count"], "jlc_item": jlc, "jlc_reject": strict, "severity": "block" if strict else "warn", "objects": r["pairs"][:20],
                            "fix_footprints": r.get("fix_footprints") or []})
            doc = load(project)
            cur_it = _find(doc, it["id"])
            cur_it["last_check"] = {**_evidence(project, cur, (rec["drc"] or {}).get("total"), (rec["drc"] or {}).get("total"), r["count"], "drc_rule"),
                                    "status": "fail"}
            if cur_it["state"] == "student_fixed":
                _hist(cur_it, "open", f"re-checked: {r['count']} still there")
            _save(project, doc)
        doc = load(project)
        for it in doc["items"]:
            if it["kind"] == "drc" and it["state"] in OPEN_STATES and (it.get("check") or {}).get("type") == "drc_rule" and (it.get("check") or {}).get("rule") not in seen:
                it["last_check"] = {**_evidence(project, cur, (rec["drc"] or {}).get("total"), (rec["drc"] or {}).get("total"), 0, "drc_rule"), "status": "pass"}
                it["count"] = 0
                _hist(it, "closed", f"a design rule check of the board file ({cur[:12]}) shows none left")
        _save(project, doc)
        return doc


def sync_data(project):
    """Close every open finding whose BOM-data condition (DATA_CHECKS) is met now. Nothing is reopened or added here."""
    with _LOCK:
        doc = load(project)
        todo = [it for it in doc["items"] if it["state"] in OPEN_STATES and (it.get("check") or {}).get("type") in DATA_CHECKS]
        if not todo:
            return
        for it in todo:
            res = check_item(project, it)
            if res["status"] == "pass":
                it["last_check"] = {**res["evidence"], "status": "pass"}
                _hist(it, "closed", f"checked automatically after a BOM change: {res['detail']}")
        _save(project, doc)


def view(project):
    """The ledger as the pages and the manifest read it. An accepted item whose board file has changed since is open again."""
    with _LOCK:
        try:
            sync_drc(project)
        except Exception as exc:       # noqa: BLE001
            print(f"(ledger: sync failed: {type(exc).__name__}: {exc})", file=sys.stderr)
        try:
            refresh_placement(project)
        except Exception as exc:       # noqa: BLE001
            print(f"(ledger: placement refresh failed: {type(exc).__name__}: {exc})", file=sys.stderr)
        try:
            sync_erc(project)
        except Exception as exc:       # noqa: BLE001
            print(f"(ledger: ERC sync failed: {type(exc).__name__}: {exc})", file=sys.stderr)
        try:
            sync_data(project)
        except Exception as exc:       # noqa: BLE001
            print(f"(ledger: data checks failed: {type(exc).__name__}: {exc})", file=sys.stderr)
        try:
            backfill(project)
        except Exception as exc:       # noqa: BLE001
            print(f"(ledger: backfill failed: {type(exc).__name__}: {exc})", file=sys.stderr)
        try:
            sync_sheets(project)
        except Exception as exc:       # noqa: BLE001
            print(f"(ledger: sheet nets not listed: {type(exc).__name__}: {exc})", file=sys.stderr)
        doc = load(project)
        cur = _pcb_sha(project)
        changed = False
        for it in doc["items"]:
            if it["state"] == "accepted" and it.get("accepted_sha256") and cur and cur != it["accepted_sha256"] and (it.get("check") or {}).get("type") not in ("erc", "placement"):
                _hist(it, "open", "the board file changed after it was accepted: accepted for the old file only")
                it.pop("accepted_sha256", None)
                _expire_reason(it)
                changed = True
        if changed:
            _save(project, doc)
        return doc


def counts(doc):
    c = {s: 0 for s in STATES}
    for it in doc["items"]:
        c[it["state"]] = c.get(it["state"], 0) + 1
    c["blocking"] = sum(1 for it in doc["items"] if it["state"] in OPEN_STATES and it.get("severity") == "block")
    opn = open_items(doc)
    c["open_total"] = len(opn)       # ONE set for badge, list, rail, Outputs and the order note: open or waiting, no limit, one per key
    c["open_by_page"] = {}
    for it in opn:
        c["open_by_page"][it.get("page") or ""] = c["open_by_page"].get(it.get("page") or "", 0) + 1
    return c


def open_items(doc):
    """The findings that count as open: state open or waiting, not a limit (those are reminders), one per key."""
    seen, out = set(), []
    for it in doc["items"]:
        k = it.get("skey") or it.get("key")
        if it["state"] in OPEN_STATES and it.get("kind") != "limit" and k not in seen:
            seen.add(k)
            out.append(it)
    return out


def accepted_for_manifest(project):
    return [{"id": it["id"], "title": it["title"], "kind": it["kind"], "reason": it["reason"], "accepted_anyway": bool(it.get("accepted_anyway")),
             "sha256": it.get("accepted_sha256", "")} for it in view(project)["items"] if it["state"] == "accepted"]


def public(it):
    keep = ("id", "kind", "title", "detail", "page", "state", "severity", "source", "check", "reason", "history", "count", "jlc_item", "jlc_reject",
            "objects", "conflict", "check_result", "last_check", "accepted_anyway", "limit", "created", "reason_cut", "stale_measure", "fix_footprints")
    out = {k: it[k] for k in keep if k in it}
    out["presets"] = reason_presets(it)
    return out


# ---------------------------------------------------------------- routes

@ext.register("model")
def _model(project, out):
    try:
        doc = view(project)
        passed, no_copper = False, False
        try:
            import readiness
            passed = bool(readiness.override_current(project))       # Make anyway covers the JLC-reject findings of this very check
            no_copper = bool(readiness.drc_open(project).get("not_routed"))
        except Exception:       # noqa: BLE001 - not known is not passed
            pass

        def pub(i):       # unrouted nets on a board with no copper were never part of what Make anyway covered
            unr = no_copper and bool(readiness.unrouted_count({(i.get("check") or {}).get("rule", ""): 1}))
            return {**public(i), **({"passed_by_make_anyway": True} if passed and i.get("jlc_reject") and i["state"] in OPEN_STATES and not unr else {})}
        return {"ledger": {"counts": counts(doc), "items": [pub(i) for i in sorted((i for i in doc["items"] if i["state"] != "closed"), key=lambda i: i["state"] not in OPEN_STATES)][:200]}}       # open ones first: the cap never hides an open finding
    except LedgerCorrupt as exc:
        return {"ledger": {"error": str(exc), "counts": {k: 0 for k in STATES}, "items": []}}
    except Exception:       # noqa: BLE001 - the page loads without a ledger rather than not at all
        return {}


@ext.register("get")
def _get(handler, path, q):
    if path == "/api/ledger":
        try:
            doc = view(handler.project())
        except LedgerCorrupt as exc:
            raise ext.HTTPError(500, str(exc))
        return {"counts": counts(doc), "items": [public(i) for i in doc["items"]]}
    return None


def _drc_runner(handler, proj):
    """The Check board step, run by the page's own machinery (Altium, the step lock and the step note), for a re-check."""
    import sys as _s
    serve = _s.modules[type(handler).__module__]

    def run():
        code, body, _ = serve.run_step_button(proj, handler.session(proj), "drc", {})
        if code != 200 or (isinstance(body, dict) and body.get("error")):
            raise RuntimeError((body or {}).get("error") or "the check did not run")
    return run


@ext.register("post")
def _post(handler, path, body):
    if not path.startswith("/api/ledger/"):
        return None
    proj = handler.project()
    item = body.get("id")
    try:
        if path == "/api/ledger/done":
            return public(mark_done(proj, item, _drc_runner(handler, proj) if body.get("recheck", True) else None))
        if path == "/api/ledger/accept":
            return public(accept(proj, item, body.get("reason"), bool(body.get("make_anyway"))))
        if path == "/api/ledger/reopen":
            return public(reopen(proj, item))
        if path == "/api/ledger/track":
            title = str(body.get("title") or "").strip()
            if not title:
                raise ext.HTTPError(400, "title required")
            kind = "limit" if body.get("limit") else "hand_step"
            sk = stable_key(kind, title, str(body.get("detail") or ""))
            it = add(proj, body.get("key") or sk or key_of(title), kind, title, str(body.get("detail") or ""),
                     page=str(body.get("page") or ""), source="student", extra={"limit": body["limit"]} if body.get("limit") else ({"skey": sk} if sk else None))
            return public(it)
    except KeyError as exc:
        raise ext.HTTPError(404, str(exc.args[0]))
    except ValueError as exc:
        raise ext.HTTPError(400, str(exc))
    return None


@ext.register("action")
def _action(project, a, ctx):
    """The agent's way into the ledger: it adds an item (a step for the student); it can never accept, close or remove one."""
    if a.get("type") != "ledger.track":
        return None
    title = str(a.get("title") or "").strip()
    if not title:
        raise ValueError("ledger.track needs a title")
    full = sync_sheets(project) if _is_join_check(title) else None
    if full:               # the agent's list of crossing nets is never kept beside (or instead of) the complete one
        return f"ledger.track:{full['id']}"
    sk = stable_key("hand_step", title, str(a.get("detail") or ""))
    chk = str(a.get("check") or "")
    it = add(project, sk or key_of(title), "hand_step", title, str(a.get("detail") or ""), page=str(a.get("page") or ""), source="agent",
             check={"type": chk} if chk in DATA_CHECKS else None, extra={"skey": sk} if sk else None)       # an unknown name is no check: the step stays manual
    return f"ledger.track:{it['id']}"


# ---------------------------------------------------------------- nets that cross sheets

# The tool draws no ports: netlist sheets join only through equal net names, which only Altium's compile proves. The list of nets to check is
# made here from EVERY netlist sheet (drawn or not), never typed by the agent (it listed 11 of 22).
SHEETS_KEY = "sheets:joins"
_JOIN_STEP = re.compile(r"\b(?:join|connect|highlight|link)\w*\b[^.\n]{0,40}\b(?:across|between|on both|on every)\b[^.\n]{0,20}\bsheets?\b|"
                        r"\bcross[- ]sheet\b[^.\n]{0,40}\b(?:nets?|joins?|connections?)\b", re.I)


def cross_sheet_nets(project):
    """({signal net: [sheet ids]} for the nets on two or more netlist sheets, [sheet ids that could not be read]).
    Ground and supply nets (power ports) and no-connects are not counted."""
    from altium import draw
    where, names, unread = {}, {}, []
    for sid in store.sheet_ids(project):
        try:
            for part in store.load_sheet(project, sid)["parts"]:
                for pin in part["pins"]:
                    net = str(pin.get("net") or "").strip()
                    if net and not draw.is_nc(net) and draw.net_kind(net) == "label":
                        names.setdefault(net.upper(), net)           # Altium net names ignore case
                        where.setdefault(net.upper(), set()).add(sid)
        except (KeyError, TypeError, AttributeError, OSError, ValueError):
            unread.append(sid)
    return {names[k]: sorted(v) for k, v in sorted(where.items()) if len(v) > 1}, unread


_CHECK_WORD = re.compile(r"\b(?:check|confirm|verify|compile|inspect|make sure)\w*\b|\bAlt\s*\+\s*Click", re.I)


_JOIN_REPLACED_KEYS = ("adv:", "msg:", "sk:hand_step:netlist")      # the ways an older item of the same "check the joins" step was keyed


def _is_join_check(text):
    """A step that only asks to CHECK the joins; "add a port so NRST connects across sheets" is another step and stays."""
    return bool(_JOIN_STEP.search(text) and _CHECK_WORD.search(text))


def sync_sheets(project):
    """The one item that lists every net crossing sheets, kept equal to the netlist. A crossing the student has not seen (a new net, or a
    net on one more sheet) opens it again; no crossing left closes it. The agent's own list of the same step is closed in its favour.
    Returns the item, or None when there is nothing to check."""
    nets, unread = cross_sheet_nets(project)
    with _LOCK:
        doc = load(project)
        it = next((i for i in doc["items"] if i["key"] == SHEETS_KEY), None)
        if not nets:
            if it and it["state"] != "closed" and not unread:
                it["nets"] = {}
                _hist(it, "closed", "no signal net is on two netlist sheets now")
                _save(project, doc)
            return None
        groups = {}
        for net, sids in nets.items():
            groups.setdefault(" + ".join(sids), []).append(net)
        title = f"Check in Altium that {len(nets)} {'net joins' if len(nets) == 1 else 'nets join'} across sheets"
        detail = ("The tool draws no ports: sheets join only by equal net names. Compile the project, then Alt+Click each net below and "
                  "check it highlights on every sheet named.\n"
                  + "\n".join(f"Sheets {g}: {', '.join(n)}." for g, n in sorted(groups.items())))
        if unread:
            detail += f"\nNOT complete: sheet {', '.join(unread)} could not be read, so its nets are not listed."
        if it is None:
            it = add(project, SHEETS_KEY, "hand_step", title, page="sch", source="netlist sheets")
            doc = load(project)
            it = _find(doc, it["id"])
        else:
            seen = it.get("nets") or {}
            new = [n for n, sids in nets.items() if set(sids) - set(seen.get(n, []))]
            if it["state"] == "closed" or (new and it["state"] != "open"):
                _hist(it, "open", "the sheets changed: " + (", ".join(new) or "nets cross sheets again"))
                it.pop("accepted_sha256", None)
        it.update(title=title, detail=detail, nets=nets)           # the whole list: add() would cut a long one
        for old in doc["items"]:
            if old["key"].startswith(_JOIN_REPLACED_KEYS) and old["kind"] == "hand_step" and old["state"] in OPEN_STATES and _is_join_check(old["title"]):
                _hist(old, "closed", f"replaced by {it['id']}, which lists every net that crosses sheets")
        _save(project, doc)
        return it


# ---------------------------------------------------------------- the chat

def tracked_ids(applied):
    """The ids of the items the agent added itself in a turn (its ledger.track actions), from the turn's applied markers."""
    return [m.group(1) for a in applied or [] for m in [re.match(r"ledger\.track:(F-\d+)", str(a))] if m]


def annotate_reply(project, reply, applied=None):
    """The reply with the ledger's part added: (text, [ids]). Every hand step in it becomes an item ("Tracked: F-007"), every limit it states
    becomes an item, advice that breaks a system rule is named and withdrawn, and a false "cannot" about something the tool does is
    corrected. The agent's text is never rewritten, only followed by short lines. When the agent tracked items itself this turn (`applied` holds
    ledger.track markers) those are the steps: the reply makes no item of its own, so the same advice is never counted twice."""
    import limits
    text = str(reply or "")
    own = tracked_ids(applied)
    ids, notes, limit_ids, unfinished_ids = list(dict.fromkeys(own)), [], [], []
    try:
        load(project)       # a damaged list is still said (LedgerCorrupt), as before
        tracked = []       # a finding comes from a structured ledger.track action, never from a plain chat sentence
        for t in tracked:
            ids.append(t["id"])
            if t.get("conflict"):
                c = t["conflict"]
                notes.append(f"Do not follow the step in {t['id']}: it breaks a rule of this tool ({c['rule']}). {c['why']}")
        for it in limits.track_text(project, text):
            if it["id"] not in ids:
                ids.append(it["id"])
            lim = limits.BY_ID.get(it.get("limit"))
            if lim and lim["instead"] not in text:       # a limit is said plainly, once: what the tool does not do, and what to do instead
                notes.append(f"Not done: {lim['title']}. {lim['says']} Instead: {lim['instead']}")
            if lim:
                limit_ids.append(it["id"])
        for it in track_unfinished(project, text):          # T12: a check the reply says is not done stays on the list
            if it["id"] not in ids:
                ids.append(it["id"])
                unfinished_ids.append(it["id"])
    except LedgerCorrupt as exc:
        notes.append(f"Nothing in this reply was added to your Findings list. {exc}")
    if not any(n.startswith("Do not follow the step") for n in notes):
        c = advice_conflict(original(text)) or rule_conflict(project, original(text))
        if c:          # not a hand step, so no item: the student is told all the same
            notes.append(f"Do not follow the advice in this reply that breaks a rule of this tool ({c['rule']}). {c['why']}")
    wrong = limits.false_claims(text)
    if wrong:
        notes.append(limits.correction(wrong))
    if ids:
        steps = [i for i in ids if i not in limit_ids and i not in unfinished_ids]
        tail = (" Press Done there when you have done it and the tool checks the file again." if steps
                else "" if unfinished_ids and len(unfinished_ids) == len(ids) else " It stays there as a reminder of what the tool does not do.")
        if unfinished_ids:
            tail += " " + ("It stays" if len(unfinished_ids) == 1 else "They stay") + " there until checked."
        # E2E 21/12: never a bare "F-001": the item is said by its own words, and the list by what it is (a number alone told the student nothing)
        try:
            titles = {it["id"]: plain(it.get("title")) for it in load(project).get("items") or []}
        except LedgerCorrupt:
            titles = {}
        named = "; ".join(f'"{_cut(titles[i], 80)}" ({i})' if titles.get(i) else i for i in ids)
        notes.append("Tracked on your Findings list (the to-do list of checks this tool cannot make itself; open it with Findings on the page): " + named + "." + tail)
    return (text + "".join("\n\n" + n for n in notes)).strip(), ids
