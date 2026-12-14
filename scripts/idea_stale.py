"""W2: the idea's description (goal) and diagram text against the values the project holds now.

A sentence such as "a 45 x 35 mm board with an ME6211" is only true while the board is 45 x 35 mm and the BOM still has the ME6211. This module
reads the entities out of the description and the diagram's texts with a fixed regex set, compares each with the saved value, and returns what no
longer matches. Nothing is rewritten: the API (model.idea_stale) and the Idea page mark the text "stale" and name what it should say, and a chat
reply that claims "updated" is corrected when marks remain (serve closing line).

Entities: board size (N x M mm, against idea["board"]), copper layer count (N-layer, against the project's stored layer count), and every MPN the
BOM has ever held that is no longer in it (a replaced part). An entity with no saved value to compare with is never marked: nothing is guessed.
"""
import hashlib
import json
import re

import store

SIZE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(mm|cm)?\s*(?:x|×|by)\s*(\d+(?:[.,]\d+)?)\s*(mm|cm)\b", re.I)    # "45 x 35 mm", "45x35mm", "45 mm x 35 mm", "4.5 by 3.5 cm"
MIN_FAMILY = 5                   # an MPN family is named by at least this many leading characters
LAYERS = re.compile(r"\b(\d{1,2})\s*-?\s*layers?\b", re.I)


def _num(s):
    return float(str(s).replace(",", "."))


def _size_mm(m):
    k2 = 10.0 if m.group(4).lower() == "cm" else 1.0
    k1 = (10.0 if m.group(2).lower() == "cm" else 1.0) if m.group(2) else k2
    return sorted([round(_num(m.group(1)) * k1, 1), round(_num(m.group(3)) * k2, 1)])


def about_board(text, m, old=None, topic="", fallback=False):
    """True when the size phrase m is about the board: its numbers equal the OLD board size (when that is known), else the word "board" stands within 4 words
    before or 3 after, else the requirement's topic names the board ("Board": "60 x 45 mm, 4 layers") and m is the first size phrase of the text with no part named before it."""
    if old:
        olds = old if isinstance(old[0], (list, tuple)) else [old]       # one old size, or several (the field's and the one the text states)
        if any(_size_mm(m) == sorted(o) for o in olds) or not fallback:
            return any(_size_mm(m) == sorted(o) for o in olds)       # fallback: the old size came only from the text, so the words may still say it
    before = re.findall(r"\w+", text[:m.start()])[-4:]
    after = re.findall(r"\w+", text[m.end():])[:3]
    if any(w.lower() in ("board", "boards", "pcb") for w in before + after):
        return True
    first = SIZE.search(text)      # the topic alone says it only for the text's first size phrase, and only when nothing names a part before it
    lead = re.findall(r"\w+", text[:m.start()])          # "OLED 27 x 27 mm on a 70 x 70 mm outline": 27 x 27 is the OLED's
    return (bool(re.search(r"\b(board|pcb)\b", str(topic), re.I)) and first is not None and first.start() == m.start()
            and all(w.lower() in ("size", "outline", "about", "approx", "approximately", "max", "maximum") for w in lead))


def _topic(field):
    return field[len("requirement "):] if field.startswith("requirement ") else ""


def texts(idea):
    """[(field, text)]: the description, and each text of a diagram shape, connector or frame, named by where it is."""
    out = []
    goal = str((idea or {}).get("goal") or "").strip()
    if goal:
        out.append(("goal", goal))
    for i, it in enumerate((idea or {}).get("agreed") or []):
        if isinstance(it, dict) and str(it.get("text") or "").strip():
            out.append((f"requirement {it.get('topic') or i + 1}", str(it["text"])))
    dia = (idea or {}).get("diagram") or {}
    for kind in ("shapes", "connectors", "frames"):
        for i, x in enumerate(dia.get(kind) or []):
            if not isinstance(x, dict):
                continue
            for k in ("text", "label", "title"):
                if isinstance(x.get(k), str) and x[k].strip():
                    out.append((f"diagram {kind[:-1]} {x.get('id') or i + 1}", x[k]))
    return out


def want_size(idea):
    """The idea's board size as a sorted [a, b] in mm, or None."""
    board = (idea or {}).get("board")
    if isinstance(board, dict) and board.get("width_mm") and board.get("height_mm"):
        return sorted([round(float(board["width_mm"]), 1), round(float(board["height_mm"]), 1)])
    return None


def _stands_alone(text, m):
    """True when no part word stands directly before or after the size phrase m: before it only filler words or punctuation, after it punctuation, the end, or a joining word."""
    before = re.sub(r"\b(about|approx|approximately|max|maximum|size|outline|of)\s*$", "", text[:m.start()].rstrip(), flags=re.I).rstrip()
    after = text[m.end():].lstrip()
    b = re.findall(r"\w+", before[-20:])
    a = re.findall(r"\w+", after[:20])
    ok_b = not before or not before[-1].isalnum() or (b and b[-1].lower() in ("is", "be", "at", "to", "a", "an", "the", "board", "pcb"))
    ok_a = not after or not after[0].isalnum() or (a and a[0].lower() in ("board", "pcb", "with", "and", "powered", "on", "in", "for", "using", "that", "which"))
    return bool(ok_b and ok_a)


def stated_size(idea):
    """The size the system's own description states when it holds exactly one size phrase ("about 50x50 mm"), as sorted [a, b] mm, else None.
    It is the size the text follows from when the board field already disagreed with it."""
    goal = str((idea or {}).get("goal") or "")
    sizes = {tuple(_size_mm(m)) for m in SIZE.finditer(goal) if _stands_alone(goal, m)}      # only a phrase no part is named next to ("OLED 27 x 27 mm display" is not)
    return list(next(iter(sizes))) if len(sizes) == 1 else None


def rewrite_size(text, idea, old=None, topic="", fallback=False):
    """The text with each board-size phrase that differs from the idea's board size replaced by the board's size (mm). A phrase counts as the board's only
    when its numbers equal the old board size `old` (sorted [a, b] mm, when known), else when "board" stands next to it. Any other number pair stays."""
    want = want_size(idea)
    if not want:
        return text
    b = idea["board"]
    new = f"{b['width_mm']:g} x {b['height_mm']:g} mm"
    return SIZE.sub(lambda m: m.group(0) if _size_mm(m) == want or not about_board(text, m, old, topic, fallback) else new, text)


def _mpn_history(project):
    """({every MPN the BOM ever held}, {the MPNs it holds now}), upper-cased."""
    seen = set()
    for ev in store.read_jsonl(store.pdir(project) / "bom-log.jsonl"):
        v = (ev.get("changes") or {}).get("mpn")
        if isinstance(v, str) and len(v.strip()) >= 4:
            seen.add(v.strip().upper())
    now = {str(l.get("mpn")).strip().upper() for l in store.bom_lines(project) if isinstance(l.get("mpn"), str) and len(l["mpn"].strip()) >= 4}
    return seen, now


def _replacements(project, now):
    """{gone MPN: the MPN that replaced it}: only from the BOM log's own record, kept PER BOM LINE (an event whose `before` held the old MPN
    and whose `changes` set another, on the line it names). A chain A -> B -> C is followed only within one line and counts only when it ends in
    a part the BOM holds now. When the lines that held the part end in different parts, or none ends in one, nothing is named: the records
    cannot tell which line the text meant. Nothing is guessed."""
    step = {}
    for ev in store.read_jsonl(store.pdir(project) / "bom-log.jsonl"):
        old, new = (ev.get("before") or {}).get("mpn"), (ev.get("changes") or {}).get("mpn")
        if isinstance(old, str) and isinstance(new, str) and old.strip() and new.strip() and old.strip().upper() != new.strip().upper():
            step[(str(ev.get("line")), old.strip().upper())] = new.strip().upper()          # the latest record for that part on that line wins
    ends = {}
    for line, g in step:
        cur, hops = g, 0
        while (line, cur) in step and hops < 8:
            cur, hops = step[(line, cur)], hops + 1
        ends.setdefault(g, set()).add(cur if cur in now and cur != g else None)
    return {g: next(iter(e)) for g, e in ends.items() if len(e) == 1 and None not in e}


_TOKEN = re.compile(r"(?<![A-Z0-9])[A-Z0-9][A-Z0-9._/+-]*[A-Z0-9]")


def _gone_part(tok, gone, now):
    """The replaced MPN a text token names, or None. The token is the MPN itself, or its family: a leading part of it of MIN_FAMILY characters or more
    ("ME6211", "ME6211C33" for ME6211C33M5G-N). A family the BOM still holds in any part is not marked, and a token with no digit is not a part number."""
    tok = tok.strip("-._/+")
    if len(tok) < MIN_FAMILY or not re.search(r"\d", tok) or not re.search(r"[A-Z]", tok):
        return None
    if any(n.startswith(tok) or tok.startswith(n) for n in now):
        return None
    return next((g for g in gone if g == tok or g.startswith(tok)), None)


_EITHER = re.compile(r"(?<![A-Z0-9])([A-Z0-9][A-Z0-9._+-]*[A-Z0-9])\s+OR\s+([A-Z0-9][A-Z0-9._+-]*[A-Z0-9])(?![A-Z0-9])")


def _is_part_token(t):
    return len(t) >= MIN_FAMILY and bool(re.search(r"\d", t)) and bool(re.search(r"[A-Z]", t))


def _chosen_alternatives(goal, idea):
    """[(said, chosen)]: the description offers two parts ("A or B") but the requirements name only one of them: the choice was made after the description was written."""
    reqs = " | ".join(str(i.get("text") or "") for i in (idea.get("agreed") or []) if isinstance(i, dict)).upper()
    out = []
    for m in _EITHER.finditer(goal.upper()):
        a, b = m.group(1), m.group(2)
        if not (_is_part_token(a) and _is_part_token(b)):
            continue
        in_a, in_b = a in reqs, b in reqs
        if in_a != in_b:
            out.append((f"{a} or {b}", a if in_a else b))
    return out


def stored_layers(project):
    import project as project_mod
    n = (project_mod.load_meta(project).get("board") or {}).get("layers")
    return n if n in (2, 4) else None


def marks(project, idea=None):
    """[{field, kind, said, now, text}]: every entity in the description or the diagram that differs from what the project holds now."""
    idea = idea if idea is not None else store.load_idea_working(project)
    out = []
    board = idea.get("board") if isinstance(idea.get("board"), dict) else {}
    want = want_size(idea)
    want_layers = stored_layers(project)
    ever, now = _mpn_history(project)
    gone = sorted(ever - now, key=len, reverse=True)
    replaced = _replacements(project, now)
    for field, text in texts(idea):
        if field == "goal":
            for said, chosen in _chosen_alternatives(text, idea):
                out.append({"field": field, "kind": "choice made", "said": said, "now": f"the requirements say {chosen}"})
        if want:
            for m in SIZE.finditer(text):
                if _size_mm(m) != want and about_board(text, m, topic=_topic(field)):
                    mark = {"field": field, "kind": "board size", "said": m.group(0), "now": f"{board['width_mm']:g} x {board['height_mm']:g} mm"}
                    if field == "goal" or field.startswith("requirement "):          # only the texts align_size_text can update get the one-click fix
                        mark.update(fix="size", text_field=field)
                    out.append(mark)
        if want_layers:
            for m in LAYERS.finditer(text):
                if int(m.group(1)) in (2, 4) and int(m.group(1)) != want_layers:
                    out.append({"field": field, "kind": "layer count", "said": m.group(0), "now": f"{want_layers} layers"})
        for tok in dict.fromkeys(_TOKEN.findall(text.upper())):
            hit = _gone_part(tok, gone, now)
            if hit:
                rep = replaced.get(hit)
                out.append({"field": field, "kind": "part", "said": tok, "now": f"replaced by {rep} in the BOM" if rep else "no longer in the BOM",
                            **({"replaced_by": rep} if rep else {})})
    return out


def say(m):
    return f"{m['field']} says {m['said']} ({m['kind']}); now: {m['now']}"


def evidence(project, idea=None):
    """The A10 record of the check: which texts were read (sha256 of each), how many entities differ."""
    idea = idea if idea is not None else store.load_idea_working(project)
    return {"check": "idea_stale", "texts": {f: hashlib.sha256(t.encode("utf-8")).hexdigest() for f, t in texts(idea)},
            "bom_sha256": hashlib.sha256(json.dumps(store.bom_lines(project), sort_keys=True, default=str).encode("utf-8")).hexdigest(),
            "stale": len(marks(project, idea))}
