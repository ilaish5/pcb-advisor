"""W35 / W36 / F-I(a): the order note, one generated file beside the Gerber zip and the manifest (exports/<p>_order-note.md).

Everything in it is read from a file or a record, never from what the agent said: the copper layer count from the linked PcbDoc, the via mask
state from the solder mask Gerbers at the via positions of the PcbDoc, and every ledger item, accepted risk, requirement and open DRC item
is listed by its id with its state. What cannot be read is named "not read" with the reason; a line is never left out.
"""
import hashlib
import pathlib

import store

TOL_MM = 0.05


def _layer(text):
    import gerber_geometry as g
    return g.parse_layer(text) if text else None


def _centre(s):
    return ((s[1] + s[3]) / 2, (s[2] + s[4]) / 2)


def _covers(shapes, x, y, tol=TOL_MM):
    import gerber_geometry as g
    for s in shapes:
        d = g._rect_pt(s, x, y)[0] if s[0] == "rect" else g._seg_pt(s[1], s[2], s[3], s[4], x, y)[0] - s[5]
        if d <= tol:
            return True
    return False


MIN_ALIGNED = 3          # vias whose centre must meet a top copper pad before the Gerber and the PcbDoc are taken as sharing an origin
ALIGN_FRACTION = 0.9


def tenting(vias, top_mask, bottom_mask, top_copper):
    """{"total", "aligned", "why", "top", "bottom"}. A via is open on a side when a mask opening covers its centre. Nothing is claimed unless it is
    proven: the top copper Gerber must be there and at least MIN_ALIGNED (and 90 %) of the vias must have a copper PAD (a flash, not a track)
    centred on them, which shows the Gerber and the PcbDoc share an origin; a mask file with an aperture the reader does not understand, or a
    region, gives that side None (not read). aligned False means "not determined" and top/bottom are None."""
    n = len(vias or [])
    if not n:
        return {"total": 0, "aligned": True, "why": "", "top": {"open": 0, "tented": 0}, "bottom": {"open": 0, "tented": 0}}
    cu = _layer(top_copper)
    if cu is None:
        return {"total": n, "aligned": False, "why": "no readable top copper Gerber (GTL), so the Gerber origin cannot be matched to the PcbDoc", "top": None, "bottom": None}
    pads = [s for s in cu["shapes"] if s[0] == "rect" or (s[0] == "seg" and abs(s[1] - s[3]) + abs(s[2] - s[4]) < 4 * s[5])]
    hit = sum(1 for v in vias if any(abs(_centre(s)[0] - v["x_mm"]) <= 0.02 and abs(_centre(s)[1] - v["y_mm"]) <= 0.02 for s in pads))
    if hit < MIN_ALIGNED or hit < ALIGN_FRACTION * n:
        return {"total": n, "aligned": False, "why": f"only {hit} of {n} via centres meet a top copper pad, so the Gerber origin is not proven to match the PcbDoc",
                "top": None, "bottom": None}
    out = {"total": n, "aligned": True, "why": ""}
    for side, text in (("top", top_mask), ("bottom", bottom_mask)):
        lay = _layer(text)
        if lay is None or lay["unread"] or any(dark for dark, _pts in lay["polys"]):
            out[side] = None                                # missing, unreadable, an aperture or region not understood: never "tented"
            continue
        n_open = sum(1 for v in vias if _covers(lay["shapes"], v["x_mm"], v["y_mm"]))
        out[side] = {"open": n_open, "tented": n - n_open}
    return out


def _read(p):
    try:
        return pathlib.Path(p).read_text(encoding="latin-1")
    except OSError:
        return None


def board_facts(project):
    """What the linked PcbDoc and the newest Gerber set say: {"layers", "vias", "tenting", "files": {name: sha256}, "notes": [why not read]}."""
    facts = {"layers": None, "vias": None, "tenting": None, "files": {}, "notes": []}
    try:
        import lineage
        from altium import pcbdoc
        pcb = lineage.linked_pcb(project)
    except Exception as exc:        # noqa: BLE001
        facts["notes"].append(f"the linked board could not be looked up: {exc}")
        return facts
    if not pcb:
        facts["notes"].append("no linked PcbDoc: layer count and via mask state not read")
        return facts
    facts["files"][pcb.name] = hashlib.sha256(pcb.read_bytes()).hexdigest()
    try:
        facts["layers"] = pcbdoc.copper_layer_count(pcb)
        vias = pcbdoc.read_pcbdoc(pcb).get("vias") or []
        facts["vias"] = len(vias)
    except Exception as exc:        # noqa: BLE001
        facts["notes"].append(f"the PcbDoc could not be read: {exc}")
        return facts
    try:
        import jlc_upload
        gerbers = jlc_upload.find_set(project)["gerbers"]
    except Exception as exc:        # noqa: BLE001
        facts["notes"].append(f"no Gerber set to read the via mask from: {exc}")
        return facts
    by_ext = {p.suffix.lower(): p for p, _ in gerbers}
    for ext_ in (".gts", ".gbs", ".gtl"):
        if ext_ in by_ext:
            facts["files"][by_ext[ext_].name] = hashlib.sha256(by_ext[ext_].read_bytes()).hexdigest()
    facts["tenting"] = tenting(vias, _read(by_ext[".gts"]) if ".gts" in by_ext else None,
                               _read(by_ext[".gbs"]) if ".gbs" in by_ext else None,
                               _read(by_ext[".gtl"]) if ".gtl" in by_ext else None)
    return facts


def _tent_line(t, n_vias):
    if t is None:
        return "Via mask (tenting): not read (no Gerber set)."
    if not t["aligned"]:
        return f"Via mask (tenting): not determined; {t.get('why') or 'alignment of the Gerbers with the PcbDoc is not proven'}."
    parts = []
    for side in ("top", "bottom"):
        s = t.get(side)
        parts.append(f"{side}: " + (f"{s['tented']} tented, {s['open']} open" if s else "not read (mask file missing, or it holds an aperture or region the reader does not understand)"))
    return f"Via mask (tenting), {t['total']} vias, read from the solder mask Gerbers: " + "; ".join(parts) + "."


def build(project, facts=None):
    """The note's text. facts defaults to board_facts(project); a test passes its own."""
    import ledger
    import pin_decisions
    facts = facts if facts is not None else board_facts(project)
    if "stack" not in facts:
        try:
            import stack_check
            facts = {**facts, "stack": stack_check.line(stack_check.for_project(project))}
        except Exception as exc:        # noqa: BLE001
            facts = {**facts, "stack": f"not read ({exc})"}
    L = [f"# Order note: {project}", "", "Generated from the project files; every line below is read from a file or a record.", "", "## Board"]
    L.append(f"- Copper layers: {facts['layers'] if facts.get('layers') else 'not read'}")
    L.append("- " + _tent_line(facts.get("tenting"), facts.get("vias")))
    for n in facts.get("notes") or []:
        L.append(f"- Not read: {n}")
    if facts.get("stack"):
        L.append(f"- Stack: {facts['stack']}")
    L += ["", "## Requirements"]
    idea = store.load_idea(project)
    reqs = idea.get("agreed") or []
    L += [f"- {r.get('topic') or '?'}: {r.get('text') or ''}" for r in reqs] or ["- none recorded"]
    L += ["", "## Findings (every item, by id and state)"]
    try:
        items = ledger.view(project)["items"]
    except Exception as exc:        # noqa: BLE001
        items = []
        L.append(f"- the ledger could not be read: {exc}")
    for it in items:
        reason = f" ({it['reason']})" if it.get("reason") else ""
        L.append(f"- {it['id']} [{it['state']}] {it['title']}{reason}")
    if not items:
        L.append("- none")
    L += ["", "## Accepted risks (parts whose pins stand on a decision, not a datasheet pin table)"]
    try:
        acc = ledger.accepted_for_manifest(project)
    except Exception:        # noqa: BLE001 - the Findings section above already says the ledger could not be read
        acc = []
    try:
        import readiness
        mk = readiness.override_current(project)
    except Exception:        # noqa: BLE001 - the Open DRC items section says when the check cannot be read
        mk = None
    if mk and mk.get("open_by_rule"):
        acc = list(acc) + [{"_made_anyway": ", ".join(f"{k} {v}" for k, v in mk["open_by_rule"].items())}]
    L += [f"- JLC-reject DRC items made anyway on the student's decision: {a['_made_anyway']} (the fab may reject these)" if "_made_anyway" in a
          else f"- {a['id']} {a['title']}: {a['reason'] or 'no reason recorded'}" + (" (made anyway: the fab may reject this)" if a.get("accepted_anyway") else "") for a in acc]
    risks = pin_decisions.risks(project, real=True)        # a part checked against a datasheet page is no risk (E2E A38)
    L += [f"- {r['line']} {r['mpn']} ({', '.join(r['refs'])}): {r['reason'] or r.get('note') or 'no reason recorded'}" for r in risks] or ([] if acc else ["- none"])
    L += ["", "## Open DRC items"]
    try:
        import readiness
        d = readiness.manifest_block(project)
        if d["state"] == "not_checked":
            L.append("- DRC not checked on this board file")
        else:
            by_rule = dict(d["drc_open_by_rule"] or {})
            total = d["total"]
            import readiness
            mk0 = readiness.override_current(project)
            for k, v in ((mk0 or {}).get("open_by_rule") or {}).items():       # W9: made anyway is counted once, as an accepted risk below, not again as open
                if k in by_rule:
                    by_rule[k] -= min(v, by_rule[k])
                    total = total - min(v, d["drc_open_by_rule"][k]) if isinstance(total, int) else total
            by_rule = {k: v for k, v in by_rule.items() if v}
            L.append(f"- {total} open ({d['scope']}); by rule: " + (", ".join(f"{k} {v}" for k, v in by_rule.items()) or "none"))
        if d.get("drc_not_routed"):
            L.append(f"- {d['drc_not_routed']} net(s) not routed yet: the board has no copper, so this is not a JLC-reject count")
        mk = readiness.override_current(project)
        if mk:
            L.append("- made anyway on the student's decision: " + (", ".join(f"{k} {v}" for k, v in (mk.get("open_by_rule") or {}).items()) or "JLC-reject items") + f" ({mk.get('ts')})")
        for a in readiness.drc_open(project).get("accepted") or []:
            L.append(f"- accepted, not counted above: {a['rule']} ({a.get('count')} violation(s))" + (": made anyway, the fab may reject it" if a.get("anyway") else ""))
        for n in d.get("not_checked") or []:
            L.append(f"- not checked: {n['what']}: {n['reason']}" + (" (the files were made anyway, on the student's decision)" if n.get("made_anyway") else ""))
    except Exception as exc:        # noqa: BLE001
        L.append(f"- the DRC state could not be read: {exc}")
    return "\n".join(L) + "\n"


def write(project, facts=None):
    """exports/<p>_order-note.md, rewritten only when its text changed. Returns the path."""
    import workspace
    path = store.pdir(project) / "exports" / f"{workspace.safe_name(project)}_order-note.md"
    text = build(project, facts)
    try:
        same = path.read_text(encoding="utf-8") == text
    except OSError:
        same = False
    if not same:
        path.parent.mkdir(parents=True, exist_ok=True)
        store._write_text(path, text)
    return path
