"""Stream C: the board's physical constraints (mounting holes, edge parts, keep-apart, keep-outs, part attributes).

A constraint is data in the idea (idea["constraints"]), not free text: the placer, the router and the board checks read it, and the
agent states a board fact only from what check_requirements measured on the saved board (see board_facts).

    idea["constraints"] = {"version": 1, "items": [item, ...]}
    item = {"id", "kind", "by": "agent"|"student", "status": "proposed"|"confirmed", "note"?, ...kind fields}
      mounting_hole  diameter_mm (default 3.2), inset_mm (3.5, centre to each board edge), corners ["BL","BR","TL","TR"] or points_mm [[x, y]]
                     (from the board's lower left corner)
      (a part = a reference, or - before there are references - the part's name: constraints are written at Idea time; match_part
                     says which BOM line a name means, bind_all rewrites it to the reference)
      edge           target (a part), side: any|left|right|top|bottom, holds? [requirement subjects the student pointed at the part]
      names?         {field: the name a field was written with}: set when bind_all makes the field a reference, and checked
                     again at Place (the BOM may have changed since)
      keep_apart     a, b (parts), min_mm
      keepout        rect_mm [x0, y0, x1, y1] from the board's lower left corner, or edge + depth_mm (a strip along a whole edge)
      attr           target, attr: heat_source|heat_sensitive|rf_antenna   (recorded; nothing on the board can prove it)

The agent proposes (action idea.constrain), the student confirms everything with the one Save of the idea; only SAVED, confirmed
items reach the library, the placer and the checks. Holes and keep-outs are generated as MECH_ footprints (H1.., KO1..) in the
project library and placed with the existing FPBATCH / PLACEFP: the Altium script has no hole command.
"""
import json
import math
import pathlib
import re
import time

import ext

VERSION = 1
KINDS = ("mounting_hole", "edge", "keep_apart", "keepout", "attr")
ATTRS = ("heat_source", "heat_sensitive", "rf_antenna")
SIDES = ("any", "left", "right", "top", "bottom")
CORNERS = ("BL", "BR", "TL", "TR")
DEFAULTS = {"hole_dia_mm": 3.2, "hole_inset_mm": 3.5, "apart_mm": 10.0, "edge_gap_mm": 1.5}
SIDE_LETTER = {"left": "L", "right": "R", "top": "T", "bottom": "B"}
HOLE_PREFIX, KEEPOUT_PREFIX = "H", "KO"
MECH_REF = re.compile(r"^(?:H|KO)\d+$")
FACTS_FILE = "board-facts.json"
BY = ("agent", "student")
STATUS = ("proposed", "confirmed")


def empty():
    return {"version": VERSION, "items": []}


def _num(item, key, default=None, lo=None, hi=None):
    v = item.get(key, default)
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{item.get('kind')}: {key} must be a number") from None
    if not math.isfinite(v) or (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValueError(f"{item.get('kind')}: {key} {v:g} is outside {lo:g} to {hi:g}")
    return round(v, 3)


def _ref(item, key):
    v = " ".join(str(item.get(key) or "").split())
    if not (re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.+/()\u00b5\u03a9-]{0,47}", v) and re.search(r"[A-Za-z]", v)):
        raise ValueError(f"{item.get('kind')}: {key} must be a part (a reference such as U1, a BOM line, or the part's name)")
    return v


def _coord(v, what):
    """A finite coordinate in mm as a rounded float, else ValueError (never TypeError for null / text, never NaN or infinity)."""
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ValueError(f"{what} must be numbers")
    try:
        f = float(v)
    except ValueError:
        raise ValueError(f"{what} must be numbers") from None
    if not math.isfinite(f) or abs(f) > 1e5:
        raise ValueError(f"{what} must be finite numbers within 100 m")
    return round(f, 3)


def validate_item(item):
    """One clean item (unknown keys dropped, defaults filled in) or ValueError, whatever the item holds (null, a list where a name
    belongs, NaN): never another exception type."""
    try:
        return _validate_item(item)
    except (TypeError, AttributeError, OverflowError) as exc:
        raise ValueError(f"constraint is malformed ({type(exc).__name__}: {exc})") from None


def _validate_item(item):
    if not isinstance(item, dict):
        raise ValueError("a constraint is an object")
    kind = item.get("kind")
    if kind not in KINDS:
        raise ValueError(f"constraint kind must be one of {', '.join(KINDS)}")
    out = {"id": str(item.get("id") or "")[:24], "kind": kind, "by": item.get("by") if item.get("by") in BY else "student",
           "status": item.get("status") if item.get("status") in STATUS else "proposed"}
    if item.get("note"):
        out["note"] = str(item["note"])[:200]
    if item.get("assumed") is True:
        out["assumed"] = True            # the agent's own guess: marked until the student edits or explicitly accepts this item
    if kind in ("edge", "keep_apart", "attr"):
        if isinstance(item.get("names"), dict):          # the name a field was written with before bind_all made it a reference
            names = {k: " ".join(v.split())[:48] for k, v in item["names"].items() if k in ("target", "a", "b") and isinstance(v, str) and v.strip()}
            if names:
                out["names"] = names
        if kind == "edge" and isinstance(item.get("holds"), list):      # requirement subjects the student pointed at this part
            holds = [" ".join(x.split())[:48] for x in item["holds"] if isinstance(x, str) and x.strip()][:8]
            if holds:
                out["holds"] = holds
    if kind == "mounting_hole":
        out["diameter_mm"] = _num(item, "diameter_mm", DEFAULTS["hole_dia_mm"], 0.5, 10)
        if item.get("points_mm") not in (None, []):
            pts = item["points_mm"]
            if not isinstance(pts, list) or not all(isinstance(p, (list, tuple)) and len(p) == 2 for p in pts) or len(pts) > 12:
                raise ValueError("mounting_hole: points_mm is a list of [x, y] (at most 12)")
            out["points_mm"] = [[_coord(p[0], "points_mm"), _coord(p[1], "points_mm")] for p in pts]
        else:
            out["inset_mm"] = _num(item, "inset_mm", DEFAULTS["hole_inset_mm"], 1, 50)
            corners = item.get("corners") or list(CORNERS)
            if not isinstance(corners, list) or not corners or any(c not in CORNERS for c in corners):
                raise ValueError("mounting_hole: corners are BL, BR, TL, TR")
            out["corners"] = [c for c in CORNERS if c in corners]
    elif kind == "edge":
        out["target"] = _ref(item, "target")
        out["side"] = item.get("side") if isinstance(item.get("side"), str) and item.get("side") in SIDES else "any"
    elif kind == "keep_apart":
        out["a"], out["b"] = _ref(item, "a"), _ref(item, "b")
        if out["a"] == out["b"]:
            raise ValueError("keep_apart: a and b are the same part")
        out["min_mm"] = _num(item, "min_mm", DEFAULTS["apart_mm"], 0.5, 200)
    elif kind == "keepout":
        if item.get("rect_mm"):
            r = item["rect_mm"]
            if not isinstance(r, (list, tuple)) or len(r) != 4:
                raise ValueError("keepout: rect_mm is [x0, y0, x1, y1]")
            x0, y0, x1, y1 = (_coord(v, "rect_mm") for v in r)
            if x1 - x0 < 0.5 or y1 - y0 < 0.5:
                raise ValueError("keepout: rect_mm must be at least 0.5 mm in each direction (x0 < x1, y0 < y1)")
            out["rect_mm"] = [x0, y0, x1, y1]
        elif isinstance(item.get("edge"), str) and item["edge"] in SIDE_LETTER:
            out["edge"] = item["edge"]
            out["depth_mm"] = _num(item, "depth_mm", None, 0.5, 100)
        else:
            raise ValueError("keepout: give rect_mm [x0, y0, x1, y1] or edge (left|right|top|bottom) with depth_mm")
    else:
        out["target"] = _ref(item, "target")
        if not isinstance(item.get("attr"), str) or item.get("attr") not in ATTRS:
            raise ValueError(f"attr: attr must be one of {', '.join(ATTRS)}")
        out["attr"] = item["attr"]
    return out


def validate(c):
    """The constraints object, clean, ids unique; ValueError when an item is wrong. None / {} is no constraints."""
    if c in (None, {}, []):
        return empty()
    if not isinstance(c, dict) or not isinstance(c.get("items", []), list):
        raise ValueError("constraints is {\"version\": 1, \"items\": [...]}")
    if len(c.get("items", [])) > 60:
        raise ValueError("at most 60 constraints")
    items, used = [], set()
    for raw in c.get("items", []):
        it = validate_item(raw)
        base = it["id"] or {"mounting_hole": "holes", "edge": "edge", "keep_apart": "apart", "keepout": "keepout", "attr": "attr"}[it["kind"]]
        n, name = 1, base if it["id"] else f"{base}-1"
        while name in used:
            n += 1
            name = f"{base}-{n}"
        it["id"] = name
        used.add(name)
        items.append(it)
    return {"version": VERSION, "items": items}


def of(idea):
    """The items of an idea dict (clean; a broken record gives no items rather than an exception)."""
    try:
        return validate((idea or {}).get("constraints"))["items"]
    except ValueError:
        return []


def confirmed(idea):
    return [i for i in of(idea) if i["status"] == "confirmed"]


def confirm_all(idea):
    """The Save of the idea is the student's one confirmation: every proposed item becomes confirmed (the idea dict is changed)."""
    c = validate((idea or {}).get("constraints"))
    if any(i["status"] != "confirmed" for i in c["items"]):
        for i in c["items"]:
            i["status"] = "confirmed"
    if c["items"] or "constraints" in idea:
        idea["constraints"] = c
    return idea


def changes(saved, draft):
    """How many constraints differ between the saved idea and the draft (added, removed or changed): counted by store.idea_changes,
    so a draft that only holds constraints is a draft that can be saved."""
    a = {i["id"]: json.dumps(i, sort_keys=True) for i in of(saved)}
    b = {i["id"]: json.dumps(i, sort_keys=True) for i in of(draft)}
    return sum(1 for k in set(a) | set(b) if a.get(k) != b.get(k))


# ---------------------------------------------------------------- what the constraints mean on a board

def corner_points(item, outline):
    """[(x, y)] mm board coordinates of a mounting_hole item on an outline [x0, y0, x1, y1]."""
    x0, y0, x1, y1 = outline
    if item.get("points_mm"):
        return [(x0 + p[0], y0 + p[1]) for p in item["points_mm"]]
    d = item.get("inset_mm", DEFAULTS["hole_inset_mm"])
    pos = {"BL": (x0 + d, y0 + d), "BR": (x1 - d, y0 + d), "TL": (x0 + d, y1 - d), "TR": (x1 - d, y1 - d)}
    return [pos[c] for c in item.get("corners", CORNERS)]


def keepout_rect(item, size=None, outline=None):
    """[x0, y0, x1, y1] mm FROM THE BOARD'S LOWER LEFT CORNER of a keepout item (an edge strip needs the board size), or None."""
    if item.get("rect_mm"):
        return list(item["rect_mm"])
    if not size:
        if outline:
            size = (outline[2] - outline[0], outline[3] - outline[1])
        else:
            return None
    w, h = size
    d = item.get("depth_mm") or 0
    return {"left": [0, 0, d, h], "right": [w - d, 0, w, h], "bottom": [0, 0, w, d], "top": [0, h - d, w, h]}.get(item.get("edge"))


def mech_name(kind_prefix, n):
    return f"{kind_prefix}{n}"


def library_specs(idea):
    """[{name, desc, lines}] mechanical footprints the project library must hold for the idea's CONFIRMED constraints: one hole
    footprint per diameter, one keep-out box per keepout item. A keep-out strip along an edge needs the board size."""
    import partlib_generate as gen
    from altium import layout
    specs, seen = [], set()
    size = layout.board_size(idea)
    for it in confirmed(idea):
        if it["kind"] == "mounting_hole":
            sp = gen.mounting_hole(it["diameter_mm"])
        elif it["kind"] == "keepout":
            rect = keepout_rect(it, size)
            if rect is None:
                continue
            sp = gen.keepout_box(rect[2] - rect[0], rect[3] - rect[1], name=gen.keepout_name(it["id"]))
        else:
            continue
        if sp["name"] not in seen:
            seen.add(sp["name"])
            specs.append(sp)
    return specs


class Lines(dict):
    """{BOM line key (upper case): [refs]}, plus what a name target is matched against: .rows (BOM lines) and .blocks (Idea)."""
    rows, blocks = (), ()


def known_refs(project):
    """Every part reference the project knows (BOM lines): {REF_UPPER: ref} plus the BOM line keys as {KEY_UPPER: [refs]}."""
    import store
    refs, lines = {}, Lines()
    lines.rows = store.bom_lines(project)
    lines.blocks = store.load_idea(project).get("blocks") or []
    for l in lines.rows:
        for r in l.get("refs") or []:
            refs[r.upper()] = r
        if l.get("key"):
            lines[str(l["key"]).upper()] = list(l.get("refs") or [])
    return refs, lines


def resolve(target, refs, lines):
    """The part references a constraint target names: a reference, a BOM line key (all its references), or a name that means
    exactly one BOM line (match_part). [] when unknown or when it could mean several."""
    t = str(target or "").upper()
    if t in refs:
        return [refs[t]]
    if lines and t in lines:
        return list(lines[t])
    rows = getattr(lines, "rows", None)
    return match_part(target, rows, lines.blocks)["refs"] if rows else []


# ---------------------------------------------------------------- a part named by name

_CONNECTOR_NOUN = re.compile(r"\s+(?:connector|receptacle|socket|header|jack|port|plug)$")
_CONNECTOR_REF = re.compile(r"^(?:J|P|X|CN|CON|USB)\d+$", re.I)
_PASSIVE_REF = re.compile(r"^(?:R|C|L|FB)\d+$", re.I)
_HELPER = re.compile(r"decoupl|bypass|capacitor|\bcap\b|resistor|pull[- ]?(?:up|down)|filter|series|ferrite|inductor")


def _norm(text):
    return " ".join(str(text or "").lower().split())


def _has_phrase(text, phrase):
    return bool(re.search(rf"(?<![a-z0-9-]){re.escape(phrase)}(?![a-z0-9-])", text))


def _prefix(value, t):
    """The value or part number starts with the name, up to a separator ("SHT31" of "SHT31-DIS"); a name that is itself a part
    number (5 characters or more with letters and digits) may stop anywhere ("STM32F103" of "STM32F103C8T6")."""
    if len(t) < 3 or not re.search(r"[a-z]", t) or value == t or not value.startswith(t):
        return False
    return not value[len(t)].isalnum() or (len(t) >= 5 and bool(re.search(r"\d", t)) and " " not in t)


def _helper_only(line, t):
    """A passive that only serves another part ("SHT31 VDD decoupling"): naming that part does not mean the passive."""
    refs = line.get("refs") or []
    text = _norm(f"{line.get('role') or ''} {line.get('description') or ''}")
    return bool(refs) and all(_PASSIVE_REF.match(r) for r in refs) and bool(_HELPER.search(text)) and not _HELPER.search(t)


def _tiers(t, rows):
    """(rule, [BOM lines]) from the surest rule to the weakest."""
    def values(l):
        return [_norm(l.get(k)) for k in ("value", "mpn")]

    def worded(l, phrase):
        return any(_has_phrase(_norm(l.get(k)), phrase) for k in ("role", "description", "value"))
    yield "value", [l for l in rows if t in values(l)]
    yield "prefix", [l for l in rows if any(_prefix(v, t) for v in values(l))]
    yield "role", [l for l in rows if len(t) >= 3 and worded(l, t)]
    base = _CONNECTOR_NOUN.sub("", t)          # "USB-C receptacle": the connector among the lines that say USB-C
    yield "connector", [l for l in rows if base != t and len(base) >= 3 and any(_CONNECTOR_REF.match(r) for r in l["refs"])
                        and (worded(l, base) or any(_prefix(v, base) for v in values(l)))]


def match_part(target, bom, blocks=(), loose=False):
    """{"refs": [...], "rule": str, "candidates": [BOM lines]} for a part named by reference, line key, value / part number (exact,
    then prefix), words of its role or description, or an Idea block. The first rule that hits anything decides: one line gives its
    references, several give none (never a guess) and are the candidates. Support passives ("LDO input capacitor") never count as
    the part their role names. loose: words picked out of a sentence, so the role rule (too weak for that) is left out."""
    t = _norm(target)
    rows = [l for l in bom or [] if l.get("refs")]
    nothing = {"refs": [], "rule": "", "candidates": []}
    if not t:
        return nothing
    for l in rows:
        for r in l["refs"]:
            if r.lower() == t:
                return {"refs": [r], "rule": "ref", "candidates": [l]}
    for l in rows:
        if _norm(l.get("key")) == t:
            return {"refs": list(l["refs"]), "rule": "key", "candidates": [l]}
    shape = re.fullmatch(r"([a-z]{1,3})\d{1,3}", t)
    if shape and any(re.fullmatch(rf"{shape.group(1)}\d+", r.lower()) for l in rows for r in l["refs"]):
        return nothing                          # a reference that is not there, not a name
    names = [t]                                 # an Idea block's id stands for its label
    names += [_norm(b.get("label")) for b in blocks or []
              if isinstance(b, dict) and _norm(b.get("id")) == t and _norm(b.get("label")) not in ("", t)]
    for name in names:
        for rule, hits in _tiers(name, rows):
            if rule == "role":
                hits = [] if loose else [l for l in hits if not _helper_only(l, name)]
            if not hits:
                continue
            return {"refs": list(hits[0]["refs"]) if len(hits) == 1 else [], "rule": rule if name == t else "block", "candidates": hits}
    return nothing


def _fields(item):
    return ("a", "b") if item["kind"] == "keep_apart" else ("target",) if item["kind"] in ("edge", "attr") else ()


def _choices(line):
    label = " - ".join(str(line.get(k)) for k in ("value", "role") if line.get(k))
    return [{"ref": r, "label": label} for r in line.get("refs") or []]


def _ref_order(choice):
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", choice["ref"])]


def unresolved(project):
    """The CONFIRMED constraints that name no one part of the BOM: [{id, kind, field, target, candidates: [{ref, label}],
    choices: [every ref], need, message}]. [] while there is no BOM (nothing to name yet)."""
    import store
    items = confirmed(store.load_idea(project))
    if not items:
        return []
    refs, lines = known_refs(project)
    if not refs:
        return []
    every = sorted((c for l in lines.rows for c in _choices(l)), key=_ref_order)
    out = []

    def add(it, field, candidates, why):
        names = ", ".join(f"{c['ref']} ({c['label']})" for c in candidates[:6])
        out.append({"id": it["id"], "kind": it["kind"], "field": field, "target": it[field], "candidates": candidates,
                    "choices": every, "need": describe(it),
                    "message": f"Constraint \"{describe(it)}\": {why}" + (f". Candidates: {names}" if names else "")})
    for it in items:
        got = {f: resolve(it[f], refs, lines) for f in _fields(it)}
        for f, found in got.items():
            name = (it.get("names") or {}).get(f)
            if not found:
                m = match_part(name or it[f], lines.rows, lines.blocks)
                add(it, f, [c for l in m["candidates"] for c in _choices(l)],
                    f"{it[f]} could be more than one part" if len(m["candidates"]) > 1 else f"{it[f]} is not a part of the BOM")
            elif name and sorted(resolve(name, refs, lines)) != sorted(found):      # bound once: is the name still that part?
                m = match_part(name, lines.rows, lines.blocks)
                add(it, f, [c for l in m["candidates"] for c in _choices(l)],
                    f"{name} was bound to {it[f]}, but the BOM changed and {name} no longer means only that part")
        if it["kind"] == "keep_apart" and got["a"] and got["a"] == got["b"]:
            add(it, "b", [], f"{it['a']} and {it['b']} are the same part")
    return out


def blocking(project):
    """Why the parts cannot be placed yet (a confirmed constraint would be dropped), or ""."""
    found = unresolved(project)
    if not found:
        return ""
    return ("The parts were not placed: " + "; ".join(f["message"] for f in found)
            + ". Pick the part for each on the Layout page (one click), or remove the constraint there. Nothing was changed.")


def _rewrite(project, change):
    """Run change(items) -> bool on the constraint items of the saved idea and of the draft when there is one, and write what
    changed. Both, so a draft never shows (or saves back) the old target."""
    import store
    for path, inner in ((store.pdir(project) / "idea.json", None), (store.idea_draft_path(project), "idea")):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            idea = data[inner] if inner else data
            c = validate(idea.get("constraints"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
        if change(c["items"]):
            idea["constraints"] = validate(c)
            store._atomic_write_json(path, data)


def bind_all(project):
    """Rewrite every constraint target that is a name meaning exactly one part into that reference (or BOM line key). Returns
    ["USB-C -> J1", ...]. A name that could mean several parts, or none, stays as it is (unresolved() reports it)."""
    refs, lines = known_refs(project)
    done = []
    if not refs:
        return done

    def bound(name):
        if str(name).upper() in refs or str(name).upper() in lines:
            return name
        got = resolve(name, refs, lines)
        if len(got) == 1:
            return got[0]
        key = next((str(l["key"]) for l in lines.rows if got and l.get("key") and list(l.get("refs") or []) == got), "")
        return key if key and resolve(key, refs, lines) == got else name

    def change(items):
        hit = False
        for it in items:
            new = {f: bound(it[f]) for f in _fields(it) if f not in (it.get("names") or {})}
            if it["kind"] == "keep_apart" and new.get("a", it["a"]) == new.get("b", it["b"]):
                continue
            for f, v in new.items():
                if v != it[f]:
                    done.append(f"{it[f]} -> {v}")
                    it.setdefault("names", {})[f] = it[f]          # kept: Place checks the name still means this part
                    it[f], hit = v, True
        return hit
    _rewrite(project, change)
    return list(dict.fromkeys(done))


def bind_when_bom_settled(project):
    """After a BOM decision: bind once nothing of the BOM waits any more (a half approved BOM can make a name look unique)."""
    import store
    if any(p.get("status") == "pending" and p.get("kind") != "idea_diagram" for p in store.proposals(project)):
        return []
    return bind_all(project)


def _known(project, ref):
    got = known_refs(project)[0].get(str(ref or "").upper())
    if not got:
        raise ValueError(f"{ref} is not a part of the BOM")
    return got


def bind_one(project, cid, field, ref):
    """The student's one click: this field of this constraint means this part."""
    ref = _known(project, ref)
    hit = []

    def change(items):
        for it in items:
            if it["id"] == cid and field in _fields(it):
                if it["kind"] == "keep_apart" and it["b" if field == "a" else "a"].upper() == ref.upper():
                    raise ValueError("the two parts of a distance cannot be the same part")
                it[field] = ref
                (it.get("names") or {}).pop(field, None)          # the student's pick, not a guess of ours: nothing to re-check
                if not it.get("names"):
                    it.pop("names", None)
                hit.append(cid)
                return True
        return False
    _rewrite(project, change)
    if not hit:
        raise ValueError(f"no constraint {cid}")


def remove_one(project, cid):
    def change(items):
        n = len(items)
        items[:] = [i for i in items if i["id"] != cid]
        return len(items) != n
    _rewrite(project, change)


def hold_edge(project, ref, side, subject=""):
    """The student's one click on a requirement no constraint holds: a confirmed edge constraint for that part and side."""
    ref = _known(project, ref)
    if side not in SIDE_LETTER:
        raise ValueError("side must be left, right, top or bottom")
    refs, lines = known_refs(project)
    subject = " ".join(str(subject or "").split())

    def change(items):
        mine = [i for i in items if i["kind"] == "edge" and resolve(i["target"], refs, lines) == [ref]]
        if mine:
            mine[0].update(target=ref, side=side, status="confirmed", by="student")
            items[:] = [i for i in items if i is mine[0] or i not in mine]
            hold = mine[0]
        else:
            ids, n = {i["id"] for i in items}, 1
            while f"edge-{ref}-{n}" in ids:
                n += 1
            hold = {"id": f"edge-{ref}-{n}", "kind": "edge", "target": ref, "side": side, "by": "student", "status": "confirmed"}
            items.append(hold)
        if subject and subject not in hold.get("holds", []):
            hold["holds"] = hold.get("holds", []) + [subject]
        return True
    _rewrite(project, change)


def plan_for_board(items, outline, refs=None, lines=None, size=None):
    """What the placer and the checks need from the CONFIRMED items, for a board outline [x0, y0, x1, y1]:
    {"holes": [{ref, footprint, x, y, rot, dia, item}], "keepouts": [{ref, footprint, x, y, rect, item}] (board mm),
     "edge": {part ref: side letter or ""}, "apart": [(ref a, ref b, min mm)], "attrs": [...], "findings": [str]}.
    Mechanical references are H1.. and KO1.. in item order. A target that is no part of the project is a finding, never a guess."""
    import partlib_generate as gen
    findings = []
    out = {"holes": [], "keepouts": [], "edge": {}, "apart": [], "attrs": [], "findings": findings}

    def parts(target, item):
        if refs is None:
            return [target]
        got = resolve(target, refs, lines or {})
        if not got:
            findings.append(f"constraint {item['id']} has no part: {target} is not one part of this project")
        return got
    nh = nk = 0
    for it in items:
        if it["kind"] == "mounting_hole":
            pts = corner_points(it, outline)
            r = it["diameter_mm"] / 2 + 0.3
            ok = [(x, y) for x, y in pts if outline[0] + r <= x <= outline[2] - r and outline[1] + r <= y <= outline[3] - r]
            if len(ok) < len(pts):
                findings.append(f"constraint {it['id']}: a hole at the board edge or outside the board was not placed")
            if any(math.hypot(a[0] - b[0], a[1] - b[1]) < it["diameter_mm"] + 1.0 for i, a in enumerate(ok) for b in ok[i + 1:]):
                findings.append(f"constraint {it['id']}: the holes would touch each other, the board is too small for them")
                ok = []
            for x, y in ok:
                nh += 1
                out["holes"].append({"ref": mech_name(HOLE_PREFIX, nh), "footprint": gen.mounting_hole_name(it["diameter_mm"]),
                                     "x": round(x, 3), "y": round(y, 3), "rot": 0, "dia": it["diameter_mm"], "item": it["id"]})
        elif it["kind"] == "keepout":
            rect = keepout_rect(it, size, outline)
            if rect is None:
                findings.append(f"constraint {it['id']}: the keep-out strip needs the board size")
                continue
            box = [outline[0] + rect[0], outline[1] + rect[1], outline[0] + rect[2], outline[1] + rect[3]]
            nk += 1
            out["keepouts"].append({"ref": mech_name(KEEPOUT_PREFIX, nk), "footprint": gen.keepout_name(it["id"]),
                                    "x": round((box[0] + box[2]) / 2, 3), "y": round((box[1] + box[3]) / 2, 3), "rot": 0,
                                    "rect": [round(v, 3) for v in box], "item": it["id"]})
        elif it["kind"] == "edge":
            for r in parts(it["target"], it):
                out["edge"][r] = SIDE_LETTER.get(it["side"], "")
        elif it["kind"] == "keep_apart":
            for a in parts(it["a"], it):
                for b in parts(it["b"], it):
                    if a != b:
                        out["apart"].append((a, b, it["min_mm"]))
        elif it["kind"] == "attr":
            for r in parts(it["target"], it):
                out["attrs"].append({"ref": r, "attr": it["attr"], "item": it["id"]})
    return out


def is_mech_ref(ref):
    return bool(MECH_REF.match(str(ref or "")))


# ---------------------------------------------------------------- the measured board: facts and requirement rows

def _facts_path(project):
    import store
    return store.pdir(project) / FACTS_FILE


def _pcb_stamp(pcb):
    try:
        st = pathlib.Path(pcb).stat()
        return {"size": st.st_size, "mtime_ns": st.st_mtime_ns}
    except OSError:
        return None


def record_facts(project, doc, outline, pcb="", drc_total=None, size=None):
    """Measure the saved board (read_pcbdoc dict) against the confirmed constraints and keep the answer next to the project, with the
    board file's size and time so it is known to be stale after any later change. Never raises (a check that cannot run is
    no reason to fail a placement); returns the facts, or None."""
    try:
        import store
        from checks import requirements
        items = confirmed(store.load_idea(project))
        refs, lines = known_refs(project)
        facts = requirements.measure(doc, outline, items, refs=refs, lines=lines, size=size)
        facts.update(measured_at=time.strftime("%Y-%m-%dT%H:%M:%S"), pcb=str(pcb), stamp=_pcb_stamp(pcb) if pcb else None,
                     drc_total=drc_total, outline=[round(v, 3) for v in outline] if outline else None)
        store._atomic_write_json(_facts_path(project), facts)
        return facts
    except Exception:       # noqa: BLE001 - see the docstring
        return None


def load_facts(project):
    """The recorded facts with "stale" set (the board file changed since, or there is no board file), or None when nothing was measured."""
    try:
        facts = json.loads(_facts_path(project).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(facts, dict):
        return None
    stamp = facts.get("stamp")
    facts["stale"] = bool(stamp is None or stamp != _pcb_stamp(facts.get("pcb") or ""))
    return facts


def requirement_rows(project, idea=None):
    """One row per CONFIRMED constraint: {id, kind, status: met|violated|unverifiable, measured, need}. The measurement is the last
    one recorded for the board; when the board changed since (or was never measured) every row says unverifiable."""
    import store
    idea = idea if idea is not None else store.load_idea(project)
    facts = load_facts(project)
    got = {r["id"]: r for r in (facts or {}).get("requirements", [])} if facts and not facts.get("stale") else {}
    rows = []
    for it in confirmed(idea):
        if it["id"] in got:
            rows.append(got[it["id"]])
        else:
            why = "the board was not measured yet" if not facts else "the board changed since it was last measured"
            rows.append({"id": it["id"], "kind": it["kind"], "status": "unverifiable", "measured": why,
                         "need": describe(it)})
    for r in (facts or {}).get("requirements", []):          # rows the checker adds itself (copper under a module's antenna keep-out)
        if r["id"].startswith("auto:") and not (facts or {}).get("stale"):
            rows.append(r)
    return rows


def describe(it):
    k = it["kind"]
    if k == "mounting_hole":
        n = len(it.get("points_mm") or it.get("corners") or [])
        return f"{n} mounting hole{'s' if n != 1 else ''}, {it['diameter_mm']:g} mm"
    if k == "edge":
        return f"{it['target']} at the {it['side']} edge" if it["side"] != "any" else f"{it['target']} at a board edge"
    if k == "keep_apart":
        return f"{it['a']} at least {it['min_mm']:g} mm from {it['b']}"
    if k == "keepout":
        return "no copper in the keep-out"
    return f"{it['target']}: {it['attr'].replace('_', ' ')}"


@ext.register("model")
def _model(project, out):
    try:
        res = {"requirements": requirement_rows(project, out.get("idea") if isinstance(out.get("idea"), dict) else None)}
    except Exception as exc:       # noqa: BLE001 - the state must always build
        res = {"requirements": [], "requirements_error": str(exc)}
    try:
        res["constraint_targets"] = unresolved(project)
    except Exception as exc:       # noqa: BLE001
        res.update(constraint_targets=[], constraint_targets_error=str(exc))
    return res


@ext.register("summary")
def _summary(project, s):
    """What the agent may say about the board: only these measured facts, or "none measured"."""
    import store
    idea = store.load_idea_working(project) if project else {}
    facts = load_facts(project) if project else None
    res = {"constraints": [dict(i) for i in of(idea)],
           "board_facts": "none measured: say planned, never is" if not facts else {
               k: facts.get(k) for k in ("measured_at", "stale", "size", "on_board", "edge_parts", "holes", "keepouts",
                                         "copper_under_keepout", "drc_total", "requirements")}}
    if facts and facts.get("stale"):
        res["board_facts"]["note"] = "the board file changed since this was measured"
    try:
        open_targets = unresolved(project) if project else []
    except Exception:       # noqa: BLE001 - the agent's context must always build
        open_targets = []
    if open_targets:
        res["constraints_without_a_part"] = [f["message"] for f in open_targets]
    unsaved = unsaved_notes(project) if project else []
    if unsaved:
        res["constraints_not_saved"] = unsaved
    return res


def unsaved_notes(project):
    """One short line per constraint whose draft form differs from the SAVED idea: what the draft says and what Place reads. The placer
    and every check read the saved idea only, so a constraint the agent proposed changes nothing until the student presses Save on the
    Idea page. Never raises (the agent's context must always build)."""
    try:
        import store
        if not store.has_idea_draft(project):
            return []
        saved = {i["id"]: i for i in of(store.load_idea(project))}
        draft = {i["id"]: i for i in of(store.load_idea_working(project))}
    except Exception:       # noqa: BLE001
        return []

    def words(it):
        return " ".join(str(it[k]) for k in ("kind", "target", "side", "a", "b") if it.get(k)) or it.get("kind", "")

    notes = []
    for cid in sorted(set(saved) | set(draft)):
        a, b = saved.get(cid), draft.get(cid)
        if a is not None and b is not None and json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True):
            continue
        if b is None:
            notes.append(f"{cid} ({words(a)}): removed in the draft; Place still reads it until Save")
        elif a is None:
            notes.append(f"{cid} ({words(b)}): only in the draft; Place does not read it until Save")
        else:
            notes.append(f"{cid}: the draft says ({words(b)}), Place reads the saved ({words(a)}) until Save")
    return notes


# ---------------------------------------------------------------- the agent's action and the student's edit

def _save(project, c):
    import store
    idea = store.load_idea_working(project)
    idea["constraints"] = validate(c)
    store.save_idea_draft(project, idea)
    return idea["constraints"]


# W25: a requirement whose check fails is not removed or changed by the agent unless the student asked for exactly that
_REMOVE_WORDS = r"\b(?:remove|delete|drop|cancel|get rid of)\b|(?:מחק|הסר|תסיר|להסיר|למחוק|בטל|לבטל|תוריד|להוריד)"
_CHANGE_WORDS = _REMOVE_WORDS + r"|\b(?:change|move|shrink|resize|reduce|update)\b|(?:שנה|לשנות|תשנה|הזז|להזיז|תזיז|הקטן|להקטין|תקטין|עדכן|לעדכן|תעדכן)"
_NEGATED = r"\b(?:don'?t|do not|never|not)\b|(?<!\w)(?:אל|לא)(?!\w)"


def _failing(project, item_id):
    """The requirement's check fails: now, or at the last measurement of the board (a stale one still counts). Unreadable: yes."""
    try:
        rows = requirement_rows(project) + (load_facts(project) or {}).get("requirements", [])
    except Exception:       # noqa: BLE001 - fail closed
        return True
    return any(r.get("id") == item_id and r.get("status") == "violated" for r in rows)


_ANY_NOUN = r"\b(?:requirements?|constraints?|rules?)\b|דריש|אילוץ|(?<!\w)ה?כלל(?!\w)"          # names a requirement of any kind
_KIND_WORDS = {"keepout": r"keep[- ]?outs?\b|קיפ", "mounting_hole": r"\b(?:mounting )?holes?\b|חור"}


def _names_it(item_id, items, text):
    """The text names this requirement and no other one: its id, or a requirement noun (requirement, constraint, rule; keep-out or
    hole for those kinds) together with what singles it out: the parts it is about, its note, or being the only one of its kind.
    A part reference alone is not enough: "move J1" is about the part, not about its requirement."""
    def found(w):
        return re.search(r"(?<![a-z0-9_-])" + re.escape(w) + r"(?![a-z0-9_-])", text)

    if found(item_id.lower()):
        return True
    item = next((i for i in items if i.get("id") == item_id), {})
    others = [i for i in items if i.get("id") != item_id]

    def words(i):
        got = [i.get(k) for k in ("target", "a", "b", "note")] + list((i.get("names") or {}).values())
        out = {" ".join(str(w).lower().split()) for w in got if w and len(str(w)) >= 2}
        generic = _ANY_NOUN + "|" + "|".join(_KIND_WORDS.values()) + r"|\bthe\b"
        return {w for w in out if re.sub(generic, "", w).strip(" .-")}

    taken = set().union(*(words(i) for i in others)) if others else set()
    kind = item.get("kind")
    kind_word = bool(kind in _KIND_WORDS and re.search(_KIND_WORDS[kind], text))
    if not (kind_word or re.search(_ANY_NOUN, text)):
        return False
    return any(found(w) for w in words(item) - taken) or (kind_word and not any(i.get("kind") == kind for i in others))


def _asked(op, item_id, said, last_user, items=()):
    """The student's own message of this turn tells to remove (or change) this requirement, and `said` quotes it."""
    norm = lambda t: " ".join(str(t or "").lower().replace("’", "'").split()).strip(" .!?,;:\"'")
    q, u = norm(said), norm(last_user)
    if len(q) < 8 or q not in u:
        return False
    words = _REMOVE_WORDS if op == "remove" else _CHANGE_WORDS
    return bool(re.search(words, q) and _names_it(item_id, list(items), q) and not re.search(_NEGATED, u))


def _keep_failing(project, op, item_id, said, last_user, items=()):
    if _failing(project, item_id) and not _asked(op, item_id, said, last_user, items):
        raise ValueError(f"requirement {item_id} is failing its check on the board, so it is not {'removed' if op == 'remove' else 'changed'}: "
                         f"fix the board instead. Only the student can decide otherwise: when their message says so (for example "
                         f"\"{'remove' if op == 'remove' else 'change'} requirement {item_id}\"), send those words as student_said.")


@ext.register("action")
def _idea_constrain(project, action, ctx):
    """idea.constrain {op: add|update|remove, item: {...}}: writes PROPOSED items into the idea draft; the student confirms them all
    with the one Save of the idea (nothing is asked item by item)."""
    if action.get("type") != "idea.constrain":
        return None
    import store
    op = action.get("op") or "add"
    item = action.get("item")
    if op not in ("add", "update", "remove") or not isinstance(item, dict):
        raise ValueError("idea.constrain needs op (add, update or remove) and item {kind, ...}")
    cur = validate(store.load_idea_working(project).get("constraints"))["items"]
    if op in ("remove", "update") and any(i["id"] == item.get("id") for i in cur):
        _keep_failing(project, op, str(item.get("id")), action.get("student_said"), (ctx or {}).get("last_user"), cur)
    if op == "remove":
        keep = [i for i in cur if i["id"] != item.get("id")]
        if len(keep) == len(cur):
            raise ValueError(f"no constraint {item.get('id')}")
        _save(project, {"items": keep})
        return f"idea.constrain:remove {item.get('id')}"
    new = dict(item, by="agent", status="proposed")
    if item.get("assumed") is True or re.search(r"\bassum", str(item.get("note") or ""), re.I):
        new["assumed"] = True
    if op == "update":
        if not any(i["id"] == item.get("id") for i in cur):
            raise ValueError(f"no constraint {item.get('id')}")
        merged = [dict(i, **new) if i["id"] == item["id"] else i for i in cur]
    else:
        merged = cur + [new]
    saved = _save(project, {"items": merged})
    got = [i for i in saved["items"] if i["id"] == item.get("id")] or saved["items"][-1:]
    return f"idea.constrain:{op} {got[0]['id']} (proposed; the student confirms with Save)"


@ext.register("post")
def _post(handler, path, data):
    if path in ("/api/idea/constraints/bind", "/api/idea/constraints/hold-edge"):
        d, proj = data or {}, handler.project()
        try:
            if path.endswith("/hold-edge"):
                hold_edge(proj, d.get("ref"), d.get("side"), d.get("subject"))
            elif d.get("remove"):
                remove_one(proj, str(d.get("id") or ""))
            else:
                bind_one(proj, str(d.get("id") or ""), str(d.get("field") or "target"), d.get("ref"))
        except ValueError as exc:
            raise ext.HTTPError(400, str(exc)) from exc
        return {"ok": True}
    if path != "/api/idea/constraints":
        return None
    items = (data or {}).get("items")
    if not isinstance(items, list):
        raise ext.HTTPError(400, "items must be a list")
    proj = handler.project()
    try:
        c = _save(proj, {"items": [dict(i, by=i.get("by") or "student") for i in items if isinstance(i, dict)]})
    except ValueError as exc:
        raise ext.HTTPError(400, str(exc)) from exc
    return {"ok": True, "constraints": c}
