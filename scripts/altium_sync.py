"""
Update from Altium: take the student's saved edits of the schematic back into the system's netlist.

The system plans the schematic in its own netlist sheets (netlist/<id>.json); the review of the schematic, the BOM count and the
placement read those, not the SchDoc. When the student rewires, adds or deletes a part in Altium and saves, the netlist must follow,
or every check keeps answering about the design as it was. This module reads the saved SchDocs of the linked project (the files on
disk: what is not saved in Altium does not exist here) and compares them with the netlist sheets that have a drawn SchDoc:

    preview(project) -> {"ok", "why", "pins": [...], "added": [...], "removed": [...], "values": [...], "untracked": [...],
                         "unannotated": [...], "board_changed": bool, "files": [...], "count": n}
    apply(project) -> {"ok", "sheets": [ids written], "pins", "added", "removed", "bom_cards": [proposal ids], "not_in_bom": [refs],
                       "synced": [files], "note": text for the agent}

Nothing is guessed: a pin is matched by its number (as the draw matched it to the library symbol), an Altium net name the tool drew
under an ASCII alias is mapped back to the netlist's own name, and a pin the student left unconnected is an open pin (""), never NC.
A part that is gone from the schematic is taken off its netlist sheet; its BOM line is only proposed for deletion (a card the student
approves). A part added in Altium joins the netlist sheet of the file it is on; when the BOM has no line for it, the sheet shows it as
"not in the BOM yet", like any other part. The sheet writes are logged (sheet-log.jsonl), so each can be undone.
"""
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import project as project_mod  # noqa: E402
import store                   # noqa: E402

BY = "altium-sync"

_ASSUMED = re.compile(r"\s*\(\s*assumed\s*\)|\bassumed\b", re.I)


def clean_value(v):
    """A value as the student reads it: without the "(assumed)" mark and the spaces around it."""
    return re.sub(r"\s+", " ", _ASSUMED.sub(" ", str(v or ""))).strip()


def _same_figures(x, y):
    """Two lists of rating figures (numbers, or dielectric class names) are one: the same count, each figure equal."""
    if len(x) != len(y):
        return False
    return all(abs(p - q) <= 1e-9 * max(abs(p), abs(q), 1e-12) if isinstance(p, float) and isinstance(q, float) else p == q for p, q in zip(sorted(x), sorted(y)))


def same_value(ref, a, b):
    """True when two value texts are one value: the "(assumed)" mark, case, spaces and units do not count (100nF = 100 nF = 0.1uF, 4K7 = 4.7k).
    Resistors, capacitors and inductors compare by number and by every rating the text states (voltage, power, current, tolerance, dielectric); any other text compares as text without case, spaces and the mu sign."""
    a, b = clean_value(a), clean_value(b)
    prefix = re.match(r"[A-Za-z]+", str(ref or ""))
    prefix = prefix.group(0).upper() if prefix else ""
    if prefix in ("R", "C", "L"):
        import partlib_match
        x, y = partlib_match.value(prefix, a), partlib_match.value(prefix, b)
        if x is not None and y is not None:
            # the whole value, not its first number: "100nF 16V" is not "100nF 50V", "10k 1%" is not "10k 5%" (voltage, watts, amps, tolerance, dielectric)
            return partlib_match.same_value(x, y) and all(_same_figures(partlib_match.ratings(r, a), partlib_match.ratings(r, b)) for r in ("volts", "watts", "amps", "tol", "diel"))
    norm = lambda t: re.sub(r"\s+", "", t.lower().replace("\u00b5", "u").replace("\u03bc", "u"))      # noqa: E731
    return norm(a) == norm(b)


def _is_nc(net):
    try:
        import pinnames
        return pinnames.is_nc_net(net)
    except Exception:          # noqa: BLE001
        return str(net or "").strip().upper() in ("NC", "N/C", "NO_CONNECT")


def _num(pin):
    return str(pin.get("num", pin.get("number", "")) or "").strip()


def _read(project):
    """(netlist dict, {file name: [component dicts]}, error text). The netlist is the geometry join of every SchDoc of the project."""
    link = project_mod.altium_link(project)
    prj = pathlib.Path(link.get("project_file") or "")
    if not link.get("project_file") or not prj.is_file():
        return None, {}, "No Altium project is linked to this project."
    from altium.prjpcb import read_prjpcb
    from altium.schdoc import read_schdoc
    from checks.schematic import build_multisheet_schdoc_netlist, net_scope_of
    try:
        info = read_prjpcb(prj)
    except Exception as exc:       # noqa: BLE001
        return None, {}, f"The Altium project file could not be read ({exc})."
    docs, comps = [], {}
    for rel in info.get("sheets", []):
        f = prj.parent / pathlib.Path(str(rel).replace("\\", "/"))
        if not f.is_file() or f.suffix.lower() != ".schdoc":
            continue
        try:
            d = read_schdoc(f)
        except Exception as exc:   # noqa: BLE001  one unreadable sheet stops the import: a partial netlist would look like deleted parts
            return None, {}, f"{f.name} could not be read ({str(exc)[:120]}). Nothing was changed."
        d["file"] = f.name
        docs.append(d)
        comps[f.name] = d.get("components", [])
    if not docs:
        return None, {}, "The Altium project has no schematic sheets yet."
    return build_multisheet_schdoc_netlist(docs, net_scope_of(info, docs)), comps, ""


def _back_names(project):
    """{drawn name: netlist net} for the nets the tool drew under an ASCII alias."""
    try:
        from altium import draw
        return {v: k for k, v in draw.alias_map(project).items()}
    except Exception:          # noqa: BLE001
        return {}


def _altium_pins(net, project):
    """{(ref, pin number): netlist net name or ""} from the joined SchDoc netlist. A pin on a net of its own that no label, port or
    power port names is open (""): it touches nothing."""
    back = _back_names(project)
    named = set(net.get("labels_by_sheet") or {}) | set(net.get("ports_by_net") or {}) | set(net.get("power_ports_by_net") or {})
    auto = set(net.get("auto_nets") or [])
    out = {}
    for name, tags in (net.get("nets") or {}).items():
        lone = len(tags) == 1 and (name in auto or name not in named)
        real = "" if lone else back.get(name.split("@", 1)[0], name.split("@", 1)[0])
        for tag in tags:
            ref, _, num = tag.rpartition("-")
            if ref:
                out[(ref, num)] = real
    return out


def _tracked(project):
    """[(sheet id, sheet dict, SchDoc file name)] of the netlist sheets that have a drawn SchDoc recorded."""
    docs = store.sheet_docs(project)
    out = []
    for sid in store.sheet_ids(project):
        f = docs.get(sid)
        if f:
            out.append((sid, store.load_sheet(project, sid), pathlib.PureWindowsPath(str(f)).name))
    return out


def preview(project):
    """What "Update from Altium" would change in the netlist, read from the saved SchDocs. Changes nothing."""
    import altium_watch
    st = altium_watch.status(project)
    base = {"ok": False, "why": "", "pins": [], "added": [], "removed": [], "values": [], "values_before": [], "untracked": [], "unannotated": [],
            "files": [c["file"] for c in st.get("changed", [])], "board_changed": "board" in st.get("kinds", []), "count": 0}
    tracked = _tracked(project)
    if not tracked:
        base["ok"] = True
        base["why"] = "No sheet of the system has been drawn in Altium yet, so there is no schematic to take back."
        return base
    net, comps, err = _read(project)
    if err:
        return {**base, "why": err}
    if net.get("unannotated"):
        names = sorted({str(r).split("#", 1)[0] for r in net["unannotated"]})      # "C?#2" is the join's own tag for the second "C?"
        return {**base, "unannotated": names,
                "why": f"{len(net['unannotated'])} parts in Altium have no designator yet ({', '.join(names[:8])}). Annotate them in Altium "
                       "(Tools > Annotation), save, and update again. Nothing was changed."}
    pins_now = _altium_pins(net, project)
    where = {}                 # ref -> (file, component)
    for f, cs in comps.items():
        for c in cs:
            if c.get("ref") and "?" not in c["ref"]:
                where.setdefault(c["ref"], (f, c))
    files = {f.lower(): sid for sid, _sh, f in tracked}
    bom = {r: l for l in store.bom_lines(project) for r in (l.get("refs") or [])}
    mine = {}
    for sid, sh, f in tracked:
        for p in sh.get("parts", []) or []:
            if isinstance(p, dict) and p.get("ref"):
                mine[p["ref"]] = (sid, p)
    every_ref = {p.get("ref") for s in store.sheet_ids(project) for p in store.load_sheet(project, s).get("parts", []) or [] if isinstance(p, dict)}
    out = dict(base)
    for ref, (sid, p) in sorted(mine.items()):
        if ref not in where:
            out["removed"].append({"ref": ref, "sheet": sid, "in_bom": ref in bom})
            continue
        listed = {}
        for pin in p.get("pins", []) or []:
            n = _num(pin)
            if not n:
                continue
            listed[n] = pin
            before = str(pin.get("net") or "").strip()
            after = pins_now.get((ref, n))
            if after is None:          # a pad the symbol does not have (drawn nothing for it): nothing to compare
                continue
            if _is_nc(before) and not after:
                continue
            if before != after:
                out["pins"].append({"ref": ref, "pin": n, "name": str(pin.get("name") or ""), "sheet": sid, "before": before, "after": after})
        mates = {str(pin.get("net") or "").strip() for pin in listed.values()}
        for (r, n), after in sorted(pins_now.items()):
            if r == ref and n not in listed and after and after not in mates:      # a library pin the netlist never listed, now wired
                comp_pin = next((q for q in where[ref][1].get("pins", []) if str(q.get("number")) == n), {})
                out["pins"].append({"ref": ref, "pin": n, "name": str(comp_pin.get("name") or ""), "sheet": sid, "before": "", "after": after, "new_pin": True})
        val = str(where[ref][1].get("comment") or "").strip()
        bval = str((bom.get(ref) or {}).get("value") or "").strip()
        if val and bval and not val.startswith("=") and not same_value(ref, val, bval):
            out["values"].append({"ref": ref, "bom": clean_value(bval), "altium": clean_value(val)})
    for ref, (f, c) in sorted(where.items()):
        if ref in every_ref:
            continue
        sid = files.get(f.lower())
        pins = [{"num": str(q.get("number")), "name": str(q.get("name") or q.get("number") or ""),
                 "net": pins_now.get((ref, str(q.get("number"))), "")}
                for q in c.get("pins", []) if int(q.get("part_id", c.get("current_part_id") or 1) or 1) in (int(c.get("current_part_id") or 1), 0, -1)]
        item = {"ref": ref, "sheet": sid, "file": f, "comment": str(c.get("comment") or ""), "footprint": str(c.get("footprint") or ""),
                "symbol": str(c.get("lib_ref") or ""), "pins": pins, "in_bom": ref in bom}
        (out["added"] if sid else out["untracked"]).append(item)
    seen = altium_watch.values_seen(project)
    out["no_baseline"] = seen is None       # an Altium project the system never drew: its differences are not "the student's changes"
    if seen is not None:       # a difference the student already saw (same Altium value, same BOM value) is old: it is the student's change only when it is new
        out["values_before"] = [v for v in out["values"] if seen.get(v["ref"]) == [v["altium"], v["bom"]]]
        out["values"] = [v for v in out["values"] if seen.get(v["ref"]) != [v["altium"], v["bom"]]]
    out["ok"] = True
    out["count"] = len(out["pins"]) + len(out["added"]) + len(out["removed"])
    return out


def _words(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


def note_text(res):
    """One paragraph for the agent and the page: what the update took in."""
    bits = []
    if res.get("pins"):
        bits.append(_words(len(res["pins"]), "pin connection") + " (" + ", ".join(f"{p['ref']}.{p['pin']} {p['before'] or 'open'} -> {p['after'] or 'open'}" for p in res["pins"][:6])
                    + (" ..." if len(res["pins"]) > 6 else "") + ")")
    if res.get("added"):
        bits.append("added " + ", ".join(a["ref"] for a in res["added"][:8]))
    if res.get("removed"):
        bits.append("removed " + ", ".join(r["ref"] for r in res["removed"][:8]))
    head = "The student updated the system from Altium (saved files: " + (", ".join(res.get("synced") or []) or "none new") + "). "
    body = ("The netlist now follows the saved schematic: " + "; ".join(bits) + ". ") if bits else "The schematic netlist did not change. "
    tail = []
    if res.get("not_in_bom"):
        tail.append(f"Not in the BOM yet: {', '.join(res['not_in_bom'][:8])}: propose a line for each, or ask the student")
    if res.get("bom_cards"):
        tail.append("BOM deletions wait for approval for the removed parts")
    if res.get("values"):
        tail.append("value differs from the BOM: " + ", ".join(f"{v['ref']} {v['altium']} (BOM {v['bom']})" for v in res["values"][:6]))
    if res.get("board_changed"):
        tail.append("the board was edited by hand: earlier board check results are out of date, run Check board again before talking about violations")
    return head + body + ("; ".join(tail) + "." if tail else "")


def apply(project):
    """Write the preview into the netlist sheets (one logged, undoable write per sheet), propose BOM deletions for removed parts,
    and take the saved files in (altium_watch.sync). Refuses, changing nothing, when the preview cannot be made."""
    import altium_watch
    pv = preview(project)
    if not pv["ok"]:
        return {**pv, "ok": False}
    written, errors = [], []
    if pv["count"]:
        by_sheet = {}
        for p in pv["pins"]:
            by_sheet.setdefault(p["sheet"], {"pins": [], "added": [], "removed": set()})["pins"].append(p)
        for a in pv["added"]:
            by_sheet.setdefault(a["sheet"], {"pins": [], "added": [], "removed": set()})["added"].append(a)
        for r in pv["removed"]:
            by_sheet.setdefault(r["sheet"], {"pins": [], "added": [], "removed": set()})["removed"].add(r["ref"])
        for sid, ch in by_sheet.items():
            sh = store.load_sheet(project, sid)
            parts = []
            for part in sh.get("parts", []) or []:
                if not isinstance(part, dict) or part.get("ref") in ch["removed"]:
                    continue
                part = dict(part)
                mine = {p["pin"]: p for p in ch["pins"] if p["ref"] == part.get("ref")}
                if mine:
                    pins = []
                    for pin in part.get("pins", []) or []:
                        n = _num(pin)
                        pins.append({**pin, "net": mine[n]["after"]} if n in mine and not mine[n].get("new_pin") else pin)
                    pins += [{"num": p["pin"], "name": p["name"] or p["pin"], "net": p["after"]} for p in mine.values() if p.get("new_pin")]
                    part["pins"] = pins
                parts.append(part)
            first = next((s.get("id") for s in sh.get("sections", []) if isinstance(s, dict)), None)
            for a in ch["added"]:
                if not a["pins"]:
                    continue
                parts.append({"ref": a["ref"], **({"section": first} if first else {}),
                              "pins": [{"num": q["num"], "name": q["name"], "net": q["net"]} for q in a["pins"]],
                              **({"value": a["comment"]} if a["comment"] and not a["comment"].startswith("=") else {})})
            res = store.write_sheet_logged(project, sid, {**sh, "parts": parts}, by=BY)
            if res.get("ok"):
                written.append(sid)
            else:
                errors.append(f"sheet {sid}: " + "; ".join(res.get("errors") or ["not written"]))
    if errors:
        return {**pv, "ok": False, "sheets": written, "why": "Part of the update could not be written: " + " ".join(errors)}
    cards = []
    gone = [r["ref"] for r in pv["removed"] if r["in_bom"]]
    for line in store.bom_lines(project):
        refs = [r for r in line.get("refs") or [] if r in gone]
        if refs:
            try:
                cards.append(store.propose_bom_delete(project, line["key"], refs, reason="Deleted from the schematic in Altium (Update from Altium).",
                                                      origin=BY)["id"])
            except (KeyError, ValueError):
                pass
    synced = altium_watch.sync(project)
    altium_watch.remember_values(project, pv["values"] + pv["values_before"])
    res = {**pv, "ok": True, "sheets": written, "bom_cards": cards, "synced": synced,
           "not_in_bom": [a["ref"] for a in pv["added"] if not a["in_bom"]]}
    res["note"] = note_text(res)
    return res
