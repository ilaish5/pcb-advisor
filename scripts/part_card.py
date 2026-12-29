"""The pin plan of a part: every pin, where it goes, what is connected to it, and what the datasheet says about it, with the piece of the page.

The engine reads the datasheet as pictures and is never told what the schematic has (scripts/datasheet_reader.py). Everything that
judges the design is here, in plain code:

    pins    each pin number of the sheet against the number and name the datasheet prints. Every pin the same: the part is "checked by
            the agent" (its own basis, agent_read, never "checked by you"). A difference is read a second time, on its own; two readings
            that agree make a conflict, anything else goes to the student with the picture ready.
    needs   what the datasheet asks to connect (capacitor, pull-up, a tied pin) against the netlist: found, missing, or only information.
            A missing one is shown and can be handed to the agent as a request; nothing changes the schematic without the student.

A reading is kept per datasheet file, part number and package (part-cards/<key>.json, its pictures beside it), so a sheet that changes is
compared again without asking the engine. Readings run by themselves in the background (background.py, lanes of their own), when a part with a
datasheet is wired; config datasheet_reading.auto turns that off. The student's own decision always stands above the agent's.
"""
import hashlib
import json
import pathlib
import re
import shutil
import threading
import time

import background
import datasheet_reader
import ext
import gateway
import pintable
import reader_check
import schematic_review as review
import store
import workspace

BASIS = "agent_read"
LANES = ("reads-1", "reads-2")     # two parts are read at once; a reading takes a minute or two and most of it is waiting for the engine
RETRY_AFTER = 3600             # a reading that failed is not tried again by itself for an hour
READ_SECONDS = 600
_POLARITY = {"A": "A", "ANODE": "A", "+": "A", "POSITIVE": "A", "K": "K", "C": "K", "CATHODE": "K", "-": "K", "NEGATIVE": "K"}
_USB = re.compile(r"(?:USB_?|U)?D([+PMN-])")
LIVE = False                   # serve.py sets it: only the server queues readings by itself; a script or a test never starts the engine
_WRITE = threading.Lock()
_live = {}                     # (project, line key) -> {"state": "queued" | "reading" | "failed", "say", "at"}
_cancel = {}                   # project -> threading.Event of its running reading


# ---------------------------------------------------------------- the reading on disk

def folder(project):
    return store.pdir(project) / "part-cards"


def _json(path):
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _doc(project, line):
    """(name, path, sha256) of the part's datasheet PDF, or None."""
    import sources
    name = line.get("datasheet") or sources.find_for(project, line.get("mpn")) or ""
    path = sources.document_path(project, name) if name else None
    if path is None or path.suffix.lower() != ".pdf":
        return None
    return name, path, sources.file_sha256(path)


def _package(project, line):
    return line.get("package") or (store.library_manifest(project).get(line["key"]) or {}).get("footprint") or line.get("footprint") or ""


def _id(project, line, sha):
    return hashlib.sha1("|".join([sha, str(line.get("mpn") or ""), _package(project, line), str(datasheet_reader.SCHEMA)]).encode()).hexdigest()[:16]


def reading(project, line, doc=None):
    """The stored reading of the part's datasheet as it is on disk now: {doc, sha256, at, readings: [..]}, or None."""
    doc = doc or _doc(project, line)
    if not doc:
        return None
    got = _json(folder(project) / f"{_id(project, line, doc[2])}.json")
    return got if got.get("readings") else None


# ---------------------------------------------------------------- pins, compared by code

def _all_parts(project):
    return store.memoised(("part_card_parts", project), lambda: review._parts(project))


def _sheet_parts(project, line):
    refs = set(line.get("refs") or [])
    return [p for p in _all_parts(project) if p.get("ref") in refs]


def _is_pad(row):
    return bool(pintable._EP_NAME.match(pintable._squash(row["name"]))) or bool(re.search(r"exposed|thermal|\bE-?PAD\b|center pad|centre pad", f"{row['name']} {row.get('does', '')}", re.I))


def _same_name(name, row, table):
    cell = row["name"] + (f" ({', '.join(row['also'])})" if row.get("also") else "")
    a, b = _POLARITY.get(name.strip().upper()), _POLARITY.get(row["name"].strip().upper()) or _POLARITY.get(row.get("role", "").upper())
    if a and b:
        return a == b
    ground = pintable._GROUND
    if row.get("role") == "ground" and ground.match(pintable._squash(name)) and (_is_pad(row) or ground.match(pintable._squash(re.split(r"[/(,]", row["name"])[0]))):
        return True
    usb = [_USB.fullmatch(x.strip().upper()) for x in (name, row["name"])]
    if all(usb):                          # D+ on the sheet, UD+ or USB_DP in the datasheet; + is never -
        return (usb[0].group(1) in "+P") == (usb[1].group(1) in "+P")
    parts = [x for x in re.split(r"-(?=[A-Za-z])", name) if x]            # PD0-OSC_IN: one of its functions is the datasheet's name, the others belong to no other pin
    if len(parts) > 1:
        hit = [pintable.name_matches(x, cell, table) for x in parts]
        if any(hit) and all(h or not pintable._name_forms(x) & table for x, h in zip(parts, hit)):
            return True
    return (pintable.name_matches(name, cell, table) or pintable.name_matches(row["name"], name)
            or any(pintable.name_matches(name, a) for a in row.get("also") or []))


def compare_pins(pins, reading):
    """[{num, name, result, ds}] for the sheet's pins [(num, name)] against ONE reading. result: same | differs | not_listed | unnamed
    (the sheet names the pin only by its number) | by_mark (the datasheet marks the end but prints no number)."""
    rows = reading["pins"]
    table = {f for r in rows for f in pintable._cell_forms(r["name"])}
    numbered = [r for r in rows if r["num"]]
    out = []
    for num, name in pins:
        row = next((r for r in numbered if r["num"].upper() == num.upper()), None)
        if row is None:         # the pad under the chip has no number, or another one than the library gave it
            left = [r for r in rows if _is_pad(r) and r["num"].upper() not in {n.upper() for n, _ in pins}]
            if len(left) == 1 and numbered and (_same_name(name, left[0], table) or pintable._EP_FAMILY.match(pintable._squash(name))):
                row = left[0]
        if not name or name.upper() == num.upper():
            result = "unnamed" if numbered or not rows else "by_mark"
        elif row is not None:
            result = "same" if _same_name(name, row, table) or (_is_pad(row) and pintable._EP_FAMILY.match(pintable._squash(name))) else "differs"
        else:
            row = next((r for r in rows if not r["num"] and _same_name(name, r, table)), None)
            result = "by_mark" if row is not None and not numbered else "not_listed"
        out.append({"num": num, "name": name, "result": result, "ds": row})
    return out


def judge(pins, readings):
    """{verdict, issues, rows, extra} of the sheet's pins against all readings.
    verdict: match | conflict | unclear | look (the datasheet prints no numbers, so only an eye can tell). A pin differs for certain only
    when two readings say the same other name; one reading that differs asks for another (again: True)."""
    if any(not r["right_document"] for r in readings):
        return {"verdict": "unclear", "issues": f"the datasheet looks like one of another part ({readings[0]['part'] or 'no part number on it'})", "rows": [], "extra": [], "again": False}
    per = [compare_pins(pins, r) for r in readings]
    rows = []
    for i in range(len(pins)):
        votes = [p[i] for p in per]
        kinds = [v["result"] for v in votes]
        diff, same = [v for v in votes if v["result"] == "differs"], [v for v in votes if v["result"] == "same"]
        best = same[0] if same else diff[0] if diff else next((v for v in votes if v["result"] == "by_mark"), votes[0])
        result = best["result"]
        if diff and same:
            result = "disputed"
        elif len(diff) > 1 and not pintable.name_matches(diff[0]["ds"]["name"], diff[1]["ds"]["name"]):
            result = "disputed"
        rows.append({**best, "result": result, "sure": len(diff) > 1 and result == "differs", "kinds": kinds})
    have = {n.upper() for n, _ in pins} | {r["ds"]["num"].upper() for r in rows if r["ds"]}
    last = readings[-1]
    extra = [r for r in last["pins"] if r["num"] and r["num"].upper() not in have]
    missing = [r for r in extra if r.get("role") != "nc" and not _is_pad(r)]
    words = {"differs": lambda r: f"pin {r['num']} is {r['name']} on the sheet and {r['ds']['name']} in the datasheet (page {r['ds']['page']})",
             "disputed": lambda r: f"pin {r['num']} ({r['name']}): two readings of the datasheet do not agree",
             "not_listed": lambda r: f"pin {r['num']} ({r['name']}) was not found in the datasheet",
             "unnamed": lambda r: f"pin {r['num']} has no name on the sheet, so there is nothing to compare"}
    issues = [words[k](r) for k in ("differs", "disputed", "not_listed", "unnamed") for r in rows if r["result"] == k]
    issues += [f"the datasheet has pin {r['num']} ({r['name']}), the sheet does not" for r in missing]
    kinds = {r["result"] for r in rows}
    if not rows or not last["pins"]:
        verdict, issues = "unclear", ["the agent found no pin list in the datasheet"] if rows else ["no pins of this part on a sheet"]
    elif "by_mark" in kinds and not kinds & {"differs", "disputed"}:
        ends = "; ".join(f"{r['name']}: {r['does']}" for r in last["pins"][:6])
        verdict, issues = "look", [f"the datasheet prints no pin numbers, only the drawing shows which end is which ({ends}): look at the picture and confirm"]
    elif "differs" in kinds and all(r["sure"] for r in rows if r["result"] == "differs"):
        verdict = "conflict"
    elif kinds <= {"same"} and not missing:
        verdict = "match"
    else:
        verdict = "unclear"
    return {"verdict": verdict, "issues": "; ".join(issues[:8]), "rows": rows, "extra": extra,
            "again": len(readings) < 2 and verdict != "look" and bool(kinds & {"differs", "not_listed"} or missing)}


def _pins(parts):
    out = []
    for p in parts:
        for num, name, _net in review._pins(p):
            if num and num != "*" and (num, name) not in out:
                out.append((num, name))
    return out


# ---------------------------------------------------------------- what the datasheet asks to connect

def _ohms(text):
    t = str(text or "").strip().replace("Ω", "").replace("ohm", "")
    m = re.match(r"^\s*(\d+)\s*([RkKM])\s*(\d+)\b", t)
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * {"R": 1, "k": 1e3, "K": 1e3, "M": 1e6}[m.group(2)]
    m = re.match(r"^\s*(\d*\.?\d+)\s*([kKmM]?)", t)
    return float(m.group(1)) * {"": 1, "k": 1e3, "K": 1e3, "m": 1e6, "M": 1e6}[m.group(2)] if m else None


class _Nets:
    """Who is on which net, over all sheets."""

    def __init__(self, parts, about):
        self.on, self.pins, self.part, self.about = {}, {}, {}, about
        for p in parts:
            if review._is_dnp(p):
                continue
            self.part[p["ref"]] = p
            for num, name, net in review._pins(p):
                if net and not review._is_dnp(p) and store.pin_wired({"net": net}):
                    self.on.setdefault(net.upper(), []).append((p["ref"], num, name))
                    self.pins.setdefault(p["ref"], []).append(net.upper())

    def across(self, prefix, net, goal):
        """Two-pin parts of this kind from `net` to a net goal() accepts: straight, or in series with one more two-pin part."""
        out = []
        for ref, _, _ in self.on.get(net, []):
            far = self._far(ref, net)
            if far is None:
                continue
            if review._pref(ref) == prefix and goal(far):
                out.append((ref, ""))
            elif not review._is_gnd(far) and not review._is_rail(far) and len(self.on.get(far, [])) <= 3:      # one more step, never through a supply net
                for other, _, _ in self.on.get(far, []):
                    end = self._far(other, far) if other != ref else None
                    if end and end != net and goal(end) and prefix in (review._pref(ref), review._pref(other)):
                        hit = ref if review._pref(ref) == prefix else other
                        out.append((hit, other if hit == ref else ref))
        return [x for i, x in enumerate(out) if x not in out[:i]]

    def _far(self, ref, net):
        nets = self.pins.get(ref, [])
        if len(nets) != 2 or review._pref(ref) not in ("R", "C", "L", "FB", "D", "LED"):
            return None
        return nets[1] if nets[0] == net else nets[0]


def _goal(to, own):
    """A test for the net a need goes to: ground, the net of a pin of this part, or a supply. None when the words name neither."""
    t = str(to or "").strip()
    if not t:
        return None
    if re.search(r"\b(?:[AD]?GND\w*|ground|VSS\w*)\b", t, re.I) and not re.search(r"\bor\b|/", t):
        return review._is_gnd
    nets = {net.upper() for _, name, net in own if net and name and pintable.name_matches(name, t)}
    if nets:
        return lambda n: n in nets
    if review._is_rail(t) or re.search(r"\b(?:supply|VOUT|VIN|VDD\w*|VCC\w*|VIO|3V3|3\.3 ?V|5 ?V)\b", t, re.I):
        return review._is_rail
    return None


def _need_id(n):
    return hashlib.sha1("|".join([n["kind"], ",".join(n["pins"]), n["to"], n["value"], n["when"], str(n["page"])]).encode()).hexdigest()[:10]


def _fits(kind, n, have):
    """Whether the value found fills the value asked; None when one of them cannot be read."""
    read = review._farads if kind == "cap" else _ohms
    want, lo, hi = (read(n[k]) if n[k] else None for k in ("value", "min", "max"))
    if have is None:
        return None
    if lo or hi:
        return (not lo or have >= lo * 0.79) and (not hi or have <= hi * 1.21)
    if not want:
        return None
    if kind == "resistor":
        return 0.4 <= have / want <= 2.5
    return 0.45 <= have / want <= (10.5 if want >= 0.9e-6 else 2.3)


def check_need(n, own, nets):
    """{status, found: [refs], words}. status: ok | missing (required, nothing there) | advice (recommended, nothing there) |
    check (something is there, not as asked) | maybe (not as asked, and the datasheet asks it only for some use) | info (a rule code cannot judge)."""
    named = [x.upper() for x in n["pins"]]
    pins = [(num, name, net.upper()) for num, name, net in own if num.upper() in named]
    if not pins:
        pins = [(num, name, net.upper()) for num, name, net in own if name and any(pintable.name_matches(name, x) for x in n["pins"])]
    if not pins or n["kind"] == "other":
        return {"status": "info", "found": [], "words": ""}
    none = "maybe" if n["when"] else "missing" if n["must"] else "advice"
    wired = [p for p in pins if store.pin_wired({"net": p[2]})]
    if n["kind"] == "open":
        bad = [p[0] for p in wired]
        return {"status": "ok" if not bad else "maybe" if n["when"] else "check", "found": [], "words": "" if not bad else f"pin {', '.join(bad)} is connected"}
    goal = _goal(n["to"], own)
    if goal is None:
        return {"status": "info", "found": [], "words": ""}
    if len(wired) < len(pins) and (n["kind"] == "level" or not wired):
        return {"status": none, "found": [], "words": f"pin {', '.join(p[0] for p in pins if p not in wired)} is not connected"}
    if n["kind"] == "level":
        off = [p for p in wired if not goal(p[2]) and not nets.across("R", p[2], goal)]
        return {"status": "ok" if not off else "maybe" if n["when"] else "check", "found": [],
                "words": "" if not off else "; ".join(f"pin {p[0]} is on {p[2]}" for p in off[:4])}
    prefix = "C" if n["kind"] == "cap" else "R"
    good, near_miss, short = [], [], []
    for net in dict.fromkeys(p[2] for p in wired):
        hits = [h for h in nets.across(prefix, net, goal) if net and not (goal(net) and prefix == "C")]
        fit = []
        for ref, _via in hits:
            value = nets.part[ref].get("value")
            (fit if _fits(n["kind"], n, (review._farads if prefix == "C" else _ohms)(value)) is not False else near_miss).append(ref)
        need = sum(1 for p in wired if p[2] == net) if n["each_pin"] else 1
        if len(set(fit)) < need:
            short.append((net, len(set(fit)), need))
        good += fit
    good = list(dict.fromkeys(good))
    show = lambda refs: ", ".join(f"{r} {nets.part[r].get('value') or ''}".strip() for r in list(dict.fromkeys(refs))[:6])      # noqa: E731
    if not short:
        if re.search(r"tantalum", n["type"], re.I) and good and not any(re.search(r"tantal", nets.about.get(r, ""), re.I) for r in good):
            return {"status": "check", "found": good, "words": f"the datasheet asks for a tantalum capacitor; {show(good)} is not marked as one"}
        return {"status": "ok", "found": good, "words": show(good)}
    if good:
        net, got, need = short[0]
        return {"status": "maybe" if n["when"] else "check", "found": good, "words": f"{got} of {need} on {net}: {show(good)}" if got else f"nothing on {net}"}
    if near_miss:
        return {"status": "maybe" if n["when"] else none if prefix == "C" and n["value"] else "check", "found": list(dict.fromkeys(near_miss))[:6], "words": f"only another value there: {show(near_miss)}"}
    return {"status": none, "found": [], "words": ""}


# ---------------------------------------------------------------- requirements that hold only for some use

def _conditions(project):
    return _json(folder(project) / "conditions.json")


def _open_conditions(project, line, rec):
    """(prompt, digest, ids) of the conditional requirements the netlist does not show, for the part's first designator; None when there are none."""
    part = next(iter(_sheet_parts(project, line)), None)
    if part is None:
        return None
    own, nets = review._pins(part), _nets(project)

    def where(n):             # by number and net: on a sheet with swapped pins the name leads to the wrong wire
        named = [x.upper() for x in n["pins"]]
        at = [p for p in own if p[0].upper() in named] or [p for p in own if p[1] and any(pintable.name_matches(p[1], x) for x in n["pins"])]
        return ", ".join(f"pin {num} (net {net or 'none'})" for num, _, net in at[:12])
    rows = {}
    for n in rec["readings"][-1]["needs"]:
        got = check_need(n, own, nets)
        if got["status"] == "maybe":
            rows[_need_id(n)] = f"when: {n['when']} | {where(n)} | {n['say']} | looked up in the netlist: " + (got["words"] or {"cap": "no such capacitor on these pins", "resistor": "no such resistor on these pins"}.get(n["kind"], "not met"))
    if not rows:
        return None
    wires, ds = [], {r["num"].upper(): r["name"] for r in rec["readings"][-1]["pins"] if r["num"]}
    for num, name, net in own:
        on = [f"{r} pin {nm or p} ({nets.part[r].get('value') or '?'})" for r, p, nm in nets.on.get(net.upper(), []) if r != part["ref"]][:10] if store.pin_wired({"net": net}) else []
        real = ds.get(num.upper(), "")
        call = name if not real or pintable.name_matches(name, real) else f"{real} (the sheet calls it {name})"
        wires.append(f"{num} {call}: {net or 'not connected'}" + (f" -> {', '.join(on)}" if on else ""))
    text = "\n".join(wires) + "\n\nRULES\n" + "\n".join(f"{i}: {w}" for i, w in rows.items())
    prompt = (f"A student's schematic uses {line.get('mpn') or part['ref']} ({part['ref']}). Its datasheet has rules that hold only for some uses. From the wiring below, say for each "
              "rule whether THIS board has to add or change something because of it: \"yes\" (the use holds here and the rule is not met), \"no\" (the use does not hold here, or the "
              "wiring already meets it another way) or \"unknown\" (the wiring does not tell). \"why\": one short plain sentence that names the wire or part you saw. Do not open files. "
              "A rule is about the pin NUMBERS it lists and nothing else, whatever signal its sentence names: the sheet may have two pins swapped, and a net's "
              "name proves nothing. What was looked up in the netlist is certain, and a part on another pin does not meet the rule. "
              "Answer with JSON only: {\"<rule id>\": {\"act\": \"yes|no|unknown\", \"why\": \"...\"}}\n\nWIRING (pin name: net -> what else is on it)\n" + text)
    return prompt, hashlib.sha1(text.encode()).hexdigest()[:16], set(rows)


def settle_conditions(project, key, ask):
    """Ask once per wiring which conditional requirements hold on this board. The answer only sorts the card: it changes no pin status."""
    line = _line(project, key)
    rec = reading(project, line)
    todo = _open_conditions(project, line, rec) if rec else None
    if not todo or (_conditions(project).get(line["key"]) or {}).get("digest") == todo[1]:
        return
    work = reader_check.folder()
    try:
        got = datasheet_reader.parse(ask(todo[0], work)) or {}
    finally:
        shutil.rmtree(work, ignore_errors=True)
    items = {i: {"act": str(v.get("act")).lower(), "why": " ".join(str(v.get("why") or "").split())[:200]} for i, v in got.items()
             if i in todo[2] and isinstance(v, dict) and str(v.get("act")).lower() in ("yes", "no", "unknown")}
    with _WRITE:
        doc = _conditions(project)
        doc[line["key"]] = {"digest": todo[1], "items": items}
        store._atomic_write_json(folder(project) / "conditions.json", doc)


# ---------------------------------------------------------------- the part, settled

def _line(project, key):
    return store._line_of(project, key)


def wants_reading(project, line, entry):
    """Whether a reading helps this part: a wired part with a PDF datasheet that is an IC, a transistor or a module, or any part still waiting on its pins."""
    refs = line.get("refs") or []
    if not refs or line.get("dnp") or line.get("nobuy") or not store.has_wired_pins(project, line):
        return False
    if not all(store.is_simple_ref(r) for r in refs):
        return True
    return store.pins_status(line, entry, project)[0] in ("unverified", "mismatch") or store._silent_pins(line)[0] == "not_checked"


def settle(project, key):
    """Compare the stored readings with the sheet as it is now and record the result (library log, by the tool). Returns judge()'s answer or None."""
    line = _line(project, key)
    doc = _doc(project, line)
    rec = reading(project, line, doc)
    pins = _pins(_sheet_parts(project, line)) if rec else []
    if not rec or not pins:
        return None
    got = judge(pins, rec["readings"])
    note = {"verdict": got["verdict"], "issues": got["issues"], "checked_pins": store.sheet_pins_digest(project, line), "readings": len(rec["readings"]),
            "evidence": {"doc": doc[0], "sha256": doc[2], "page": _main_page(got, rec),
                         "pins_compared": sum(r["result"] == "same" for r in got["rows"]), "symbol_pins": len({n for n, _ in pins}), "checked_at": rec["at"]}}
    if (store.library_parts(project).get(line["key"]) or {}).get("agent_read") != note:
        store.add_library(project, line["key"], {"agent_read": note}, by="part_card")
        store.refresh_pins_source(project)
    return got


def standing(project, line, entry):
    """The agent's result while it still speaks of these pins and this file, else None (store.pins_status asks)."""
    note = (entry or {}).get("agent_read")
    if not isinstance(note, dict) or not project:
        return None
    if note.get("checked_pins") != store.sheet_pins_digest(project, line):
        return None
    import sources
    ev = note.get("evidence") or {}
    f = sources.document_path(project, ev.get("doc") or "")
    return note if f is not None and sources.file_sha256(f) == ev.get("sha256") else None


def saw_pins(project, key, doc):
    """The agent found this part's pins or its marked end on a page of this file: the page is something to look at, even when its text names no pin."""
    note = (store.library_parts(project).get(key) or {}).get("agent_read") or {}
    ev = note.get("evidence") or {}
    f = _doc_path(project, doc) if ev.get("doc") == doc and ev.get("page") else None
    import sources
    return f is not None and sources.file_sha256(f) == ev.get("sha256")


def pin_pages(project, key, doc):
    """[the page the agent found the pins on], for a file whose text names none."""
    return [store.library_parts(project)[key]["agent_read"]["evidence"]["page"]] if saw_pins(project, key, doc) else []


def _doc_path(project, doc):
    import sources
    return sources.document_path(project, doc)


# ---------------------------------------------------------------- reading, in the background

def _engine():
    """(name, "") of the engine that reads, or ("", why not)."""
    name = gateway.resolve(None)
    if name == "external":
        return "", "no agent is connected"
    if not _can(name):
        return "", "this engine cannot be held to reading files only, so it is not given a datasheet. Compare the pins yourself with Confirm pins"
    ok, why = gateway.provider(name).available()
    if not ok:
        return "", why
    seen = reader_check.known(name)           # None: not tried yet; the first reading tries it
    return ("", reader_check.refusal(seen["why"])) if seen and not seen["ok"] else (name, "")


def _can(name):
    """A datasheet is untrusted: only an engine that can be held to reading files gets one."""
    return name in gateway.REGISTRY and bool(gateway.REGISTRY[name].read_modes)


def _ask(project, name):
    stop = _cancel.setdefault(project, threading.Event())
    mode = reader_check.mode_for(name)

    def ask(prompt, work):
        if stop.is_set():
            raise datasheet_reader.ReadError("stopped")
        return reader_check.ask(name, prompt, work, mode, READ_SECONDS, cancel=stop)
    return ask


def read_part(project, key, ask=None, again=False):
    """Read the part's datasheet (a second time when the first result differs from the sheet), store it and record the comparison.
    again: from the start; the earlier reading stays until the new one is in."""
    line = _line(project, key)
    doc = _doc(project, line)
    if not doc:
        raise datasheet_reader.ReadError("no PDF datasheet is linked to this part")
    habit = False
    if ask is None:
        name, why = _engine()
        if not name:
            raise datasheet_reader.ReadError(why)
        if reader_check.known(name) is None:
            _live[(project, line["key"])] = {"state": "reading", "say": "Checking first that this engine can read pictures", "at": time.time()}
        ask = _ask(project, name)
        habit = bool((reader_check.known(name) or {}).get("turned"))
    rid = _id(project, line, doc[2])
    base = folder(project)
    rec = (None if again else reading(project, line, doc)) or {"doc": doc[0], "sha256": doc[2], "mpn": line.get("mpn") or "", "readings": []}

    def say(words):
        _live[(project, line["key"])] = {"state": "reading", "say": words, "at": time.time()}
    while len(rec["readings"]) < 2:
        if rec["readings"]:
            got = settle(project, line["key"])
            table_says_no = (store.library_parts(project).get(line["key"]) or {}).get("verify") == "mismatch"      # the text of the table disagrees: one more pair of eyes
            if not got or not (got["again"] or (got["verdict"] == "match" and table_says_no)):
                break
            say("Reading it a second time to be sure")
        work = reader_check.folder()
        try:
            one = datasheet_reader.read(doc[1], line.get("mpn"), _package(project, line), work, ask, say, habit)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        k = len(rec["readings"])
        pics = base / rid
        pics.mkdir(parents=True, exist_ok=True)
        wants = [(r["page"], r["box"], pics / f"{k}{kind}{i}.png") for kind, rows in (("p", one["pins"]), ("n", one["needs"])) for i, r in enumerate(rows)]
        cut = {pathlib.Path(f).name for f in datasheet_reader.crops(doc[1], wants)}
        for kind, rows in (("p", one["pins"]), ("n", one["needs"])):
            for i, r in enumerate(rows):
                r["pic"] = f"{rid}/{k}{kind}{i}.png" if f"{k}{kind}{i}.png" in cut else ""
        rec["readings"].append(one)
        rec["at"] = store.now()
        store._atomic_write_json(base / f"{rid}.json", rec)
    got = settle(project, line["key"])
    say("Comparing the requirements with the schematic")
    try:
        settle_conditions(project, line["key"], ask)
    except datasheet_reader.ReadError as exc:       # the reading itself is done and kept
        print(f"(conditions of {line['key']} were not sorted: {exc})")
    return got


def _job(project, key, again=False):
    try:
        read_part(project, key, again=again)
        _live.pop((project, key), None)
    except (datasheet_reader.ReadError, KeyError, OSError, ValueError) as exc:
        if store.pdir(project).exists():
            _live[(project, key)] = {"state": "failed", "say": str(exc)[:300], "at": time.time()}


def read_async(project, key, again=False):
    """Queue the reading of one part. False when it is already waiting or running."""
    _cancel.pop(project, None)
    name = f"read:{project}:{key}"
    if background.is_active(name) or not background.submit(name, lambda: _job(project, key, again), lane=min(LANES, key=background.waiting)):
        return False
    _live[(project, key)] = {"state": "queued", "say": "", "at": time.time()}
    return True


def sweep(project):
    """After a change of the BOM, a sheet or a datasheet: what a stored reading answers is compared at once, the rest is queued."""
    auto = LIVE and bool(workspace.get("datasheet_reading.auto", True)) and bool(_engine()[0])
    try:
        lib = store.library_parts(project)
        for line in store.bom_lines(project):
            entry = lib.get(line["key"]) or {}
            if not wants_reading(project, line, entry):
                continue
            doc = _doc(project, line)
            if not doc:
                continue
            if reading(project, line, doc):
                got = None if standing(project, line, entry) else settle(project, line["key"])
                todo = _open_conditions(project, line, reading(project, line, doc)) if auto else None
                if auto and (got and got["again"] or todo and (_conditions(project).get(line["key"]) or {}).get("digest") != todo[1]):
                    read_async(project, line["key"])
            elif auto:
                last = _live.get((project, line["key"])) or {}
                if last.get("state") != "failed" or time.time() - last["at"] > RETRY_AFTER:
                    read_async(project, line["key"])
    except Exception as exc:            # noqa: BLE001 - the change itself is done; the parts stay as they were
        print(f"(datasheet reading could not be queued: {exc})")


def stop(project):
    """The project's folder is about to move: forget its waiting readings and end the running one."""
    _cancel.setdefault(project, threading.Event()).set()
    for lane in LANES:
        background.drop(f"read:{project}:", lane)
    for k in [k for k in _live if k[0] == project]:
        _live.pop(k, None)


# ---------------------------------------------------------------- what the card shows

def _notes_path(project):
    return folder(project) / "not-needed.json"


def _notes(project):
    return _json(_notes_path(project))


def not_needed(project, key, need, reason):
    """The student says a requirement does not hold for this board (reason "" takes it back)."""
    line = _line(project, key)["key"]
    notes = _notes(project)
    mine = notes.setdefault(line, {})
    mine.pop(need, None)
    if reason:
        mine[need] = {"reason": str(reason)[:300], "ts": store.now()}
    _notes_path(project).parent.mkdir(parents=True, exist_ok=True)
    store._atomic_write_json(_notes_path(project), notes)


def _nets(project):
    def build():
        about = {r: " ".join(str(l.get(k) or "") for k in ("value", "mpn", "description", "role", "package")) for l in store.bom_lines(project) for r in l.get("refs") or []}
        return _Nets(_all_parts(project), about)
    return build()


def needs_of(project, line, rec, ref=None):
    """The datasheet's requirements against the netlist, for one part of the line (its first unless ref says which)."""
    parts = _sheet_parts(project, line)
    part = next((p for p in parts if p["ref"] == ref), parts[0] if parts else None)
    if part is None or not rec:
        return []
    own, nets, notes = review._pins(part), _nets(project), _notes(project).get(line["key"], {})
    said_all, out = _conditions(project).get(line["key"]) or {}, []
    now = _open_conditions(project, line, rec) if said_all else None
    conds = said_all["items"] if now and now[1] == said_all.get("digest") else {}        # another wiring: what was said no longer holds
    for n in rec["readings"][-1]["needs"]:
        nid = _need_id(n)
        got = check_need(n, own, nets)
        said = conds.get(nid)
        if got["status"] == "maybe" and said:
            got = {**got, "status": {"yes": "missing" if n["must"] else "advice", "no": "not_here"}.get(said["act"], "maybe"), "why": said["why"]}
        if nid in notes and got["status"] != "ok":
            got = {**got, "status": "waived", "words": notes[nid]["reason"]}
        out.append({**{k: v for k, v in n.items() if k != "box"}, "id": nid, **got})
    rank = {"missing": 0, "check": 1, "advice": 2, "maybe": 3, "ok": 4, "waived": 5, "not_here": 6, "info": 7}
    return sorted(out, key=lambda n: rank[n["status"]])


def state_of(project, line, rec, doc):
    live = _live.get((project, line["key"]))
    if live and (live["state"] == "failed" or background.is_active(f"read:{project}:{line['key']}")):
        return live["state"], live["say"]
    if rec:
        return "read", ""
    return ("not_read", "") if doc else ("no_datasheet", "")


def card(project, key, ref=None):
    """Everything the card shows about one BOM line."""
    line = _line(project, key)
    entry = store.library_parts(project).get(line["key"])
    doc = _doc(project, line)
    rec = reading(project, line, doc)
    parts = _sheet_parts(project, line)
    part = next((p for p in parts if p["ref"] == ref), parts[0] if parts else None)
    got = judge(_pins(parts), rec["readings"]) if rec and parts else None
    ds = {r["num"].upper(): r for r in got["rows"]} if got else {}
    nets, pins = _nets(project), []
    for num, name, net in review._pins(part) if part else []:
        on = nets.on.get(net.upper(), []) if store.pin_wired({"net": net}) else []
        row = ds.get(num.upper()) or {}
        pins.append({"num": num, "name": name, "net": net, "wired": store.pin_wired({"net": net}), "result": row.get("result", ""),
                     "ds": {k: v for k, v in row["ds"].items() if k != "box"} if row.get("ds") else None,
                     "to": [{"ref": r, "pin": n or p, "value": nets.part[r].get("value") or ""} for r, p, n in on if r != part["ref"]][:40]})
    needs = needs_of(project, line, rec, part["ref"] if part else None)
    for n in needs:         # which pins of the drawing each requirement belongs to
        named = [x.upper() for x in n["pins"]]
        n["at"] = [p["num"] for p in pins if p["num"].upper() in named] or [p["num"] for p in pins if p["name"] and any(pintable.name_matches(p["name"], x) for x in n["pins"])]
    st, why = store.pins_status(line, entry, project)
    state, words = state_of(project, line, rec, doc)
    last = rec["readings"][-1] if rec else {}
    return {"line": line["key"], "ref": part["ref"] if part else "", "refs": line.get("refs") or [], "mpn": line.get("mpn") or "", "package": _package(project, line),
            "description": line.get("description") or line.get("role") or "", "status": st, "issues": why, "basis": store.pins_basis(project, line, entry, st),
            "state": state, "say": words, "engine": _engine()[1], "verdict": got["verdict"] if got else "", "verdict_words": got["issues"] if got else "",
            "doc": {"name": doc[0], "sha256": doc[2]} if doc else None, "at": rec["at"] if rec else "", "readings": len(rec["readings"]) if rec else 0,
            "pages": last.get("pages", []), "total_pages": last.get("total_pages", 0), "not_found": last.get("not_found", []), "page": _main_page(got, rec) if got else 0,
            "pins": pins, "extra": [{k: v for k, v in r.items() if k != "box"} for r in got["extra"]] if got else [], "needs": needs,
            "ends": [{k: v for k, v in r.items() if k != "box"} for r in last.get("pins", []) if not r["num"]][:6]}


def _main_page(got, rec):
    """The page most pins were read from; for a drawing with no numbers, the page of its ends."""
    pages = [r["ds"]["page"] for r in got["rows"] if r["ds"]] or [r["page"] for r in rec["readings"][-1]["pins"]]
    return max(set(pages), key=pages.count) if pages else 0


def picture(project, name):
    """The file of a proof picture ("<reading>/<k>p3.png"), or None."""
    if not re.fullmatch(r"[0-9a-f]{16}/\d[pn]\d{1,3}\.png", str(name or "")):
        return None
    f = folder(project) / name
    return f if f.is_file() else None


@ext.register("model")
def _model(project, out):
    lines, lib = {}, store.library_parts(project)
    for line in store.bom_lines(project):
        if not line.get("refs"):
            continue
        doc = _doc(project, line) if wants_reading(project, line, lib.get(line["key"]) or {}) or (lib.get(line["key"]) or {}).get("agent_read") else None
        rec = reading(project, line, doc) if doc else None
        state, words = state_of(project, line, rec, doc)
        if state in ("no_datasheet", "not_read") and not doc:
            continue
        needs = needs_of(project, line, rec) if rec else []
        lines[line["key"]] = {"state": state, "say": words, "verdict": ((lib.get(line["key"]) or {}).get("agent_read") or {}).get("verdict", ""),
                              "missing": sum(n["status"] == "missing" for n in needs), "check": sum(n["status"] == "check" for n in needs)}
    return {"part_cards": {"lines": lines, "reading": sum(v["state"] in ("queued", "reading") for v in lines.values()),
                           "auto": bool(workspace.get("datasheet_reading.auto", True)), "can": _can(gateway.resolve(None))}}


@ext.register("summary")
def _summary(project, out):
    """What the datasheets ask for and the schematic does not have: the agent may propose it, the student decides."""
    lib, rows = store.library_parts(project), []
    for line in store.bom_lines(project):
        if not (lib.get(line["key"]) or {}).get("agent_read"):
            continue
        for n in needs_of(project, line, reading(project, line)):
            if n["status"] in ("missing", "check"):
                rows.append(f"{(line.get('refs') or ['?'])[0]} pin {', '.join(n['pins'][:6])}: {n['say']}" + (f" ({n['words']})" if n["words"] else "") + f" [datasheet p.{n['page']}]")
    return {"datasheet_requirements_open": rows[:20]} if rows else {}


@ext.register("get")
def _get(handler, path, q):
    if path != "/api/part-card":
        return None
    try:
        return card(handler.project(), (q or {}).get("line") or "", (q or {}).get("ref"))
    except KeyError:
        raise ext.HTTPError(404, f"no BOM line {(q or {}).get('line')!r}") from None


@ext.register("post")
def _post(handler, path, body):
    if path not in ("/api/part-card/read", "/api/part-card/not-needed"):
        return None
    project = handler.project()
    try:
        key = _line(project, body.get("line") or "")["key"]
    except KeyError:
        raise ext.HTTPError(404, f"no BOM line {body.get('line')!r}") from None
    if path.endswith("not-needed"):
        if not re.fullmatch(r"[0-9a-f]{10}", str(body.get("need") or "")):
            raise ext.HTTPError(400, "need required")
        not_needed(project, key, body["need"], str(body.get("reason") or ""))
        return card(project, key, body.get("ref"))
    line = _line(project, key)
    doc = _doc(project, line)
    if not doc:
        raise ext.HTTPError(400, "no PDF datasheet is linked to this part")
    if _can(gateway.resolve(None)):
        reader_check.forget_failure(gateway.resolve(None))
    why = _engine()[1]
    if why:
        raise ext.HTTPError(409, why)
    read_async(project, key, again=bool(body.get("again")))
    return card(project, key, body.get("ref"))
