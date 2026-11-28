"""W35 / W36 / F-I(a): the order note, one generated file beside the Gerber zip and the manifest (exports/<p>_order-note.md).

Everything in it is read from a file or a record, never from what the agent said: the copper layer count from the linked PcbDoc, the via mask
state from the solder mask Gerbers at the via positions of the PcbDoc, and every ledger item, accepted risk, requirement and open DRC item
is listed by its id with its state. What cannot be read is named "not read" with the reason; a line is never left out.
"""
import hashlib
import pathlib

import store

TOL_MM = 0.05


def _flashes(text):
    import gerber_geometry as g
    lay = g.parse_layer(text)
    return None if lay is None else lay["shapes"]


def _hit(shapes, x, y, tol=TOL_MM):
    import gerber_geometry as g
    for s in shapes:
        x0, y0, x1, y1 = g._bbox(s)
        if x0 - tol <= x <= x1 + tol and y0 - tol <= y <= y1 + tol:
            return True
    return False


def tenting(vias, top_mask, bottom_mask, top_copper):
    """{"top": {"open": n, "tented": n}, "bottom": ..., "total": n, "aligned": bool} from the Gerber text of the top/bottom solder mask and top
    copper and the PcbDoc vias ({x_mm, y_mm}). A via is open on a side when a mask opening covers its centre. The Gerber and the PcbDoc must share
    an origin: when no via centre meets a top copper flash, aligned is False and no state is claimed (returned as None)."""
    if not vias:
        return {"total": 0, "aligned": True, "top": {"open": 0, "tented": 0}, "bottom": {"open": 0, "tented": 0}}
    cu = _flashes(top_copper) if top_copper else None
    if cu is not None and not any(_hit(cu, v["x_mm"], v["y_mm"], 0.02) for v in vias):
        return {"total": len(vias), "aligned": False, "top": None, "bottom": None}
    out = {"total": len(vias), "aligned": True}
    for side, text in (("top", top_mask), ("bottom", bottom_mask)):
        sh = _flashes(text) if text else None
        if sh is None:
            out[side] = None                                # the mask file is missing or unreadable: not read, never "tented"
            continue
        n_open = sum(1 for v in vias if _hit(sh, v["x_mm"], v["y_mm"]))
        out[side] = {"open": n_open, "tented": len(vias) - n_open}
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
        return "Via mask (tenting): not determined; the Gerber origin does not match the PcbDoc, so no via was matched."
    parts = []
    for side in ("top", "bottom"):
        s = t.get(side)
        parts.append(f"{side}: " + (f"{s['tented']} tented, {s['open']} open" if s else "not read (mask file missing or unreadable)"))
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
    risks = pin_decisions.risks(project)
    L += [f"- {r['line']} {r['mpn']} ({', '.join(r['refs'])}): {r['reason']}" for r in risks] or ["- none"]
    L += ["", "## Open DRC items"]
    try:
        import readiness
        d = readiness.manifest_block(project)
        if d["state"] == "not_checked":
            L.append("- DRC not checked on this board file")
        else:
            L.append(f"- {d['total']} open ({d['scope']}); by rule: " + (", ".join(f"{k} {v}" for k, v in (d["drc_open_by_rule"] or {}).items()) or "none"))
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
