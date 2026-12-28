"""W26 / W27: the layer stack the PcbDoc really holds (Board6 V9_STACK_*) against the JLC stack code the project names.

The values are the profile of shared/reference/jlc/stackups.json (from pcb-capabilities.en.md), the same table pcbdoc.set_stack writes. A
difference larger than TOL_MM (Altium rounds to mils) is a mismatch.
Nothing here writes to Altium: it reads, compares and states what the file holds.
"""
from altium import pcbdoc as _pcbdoc

TOL_MM = _pcbdoc.STACK_TOL_MM
ER_TOL = _pcbdoc.STACK_ER_TOL
_PROFILE = _pcbdoc.stack_profile(layers=4)          # shared/reference/jlc/stackups.json: the numbers the writer writes
CODE = _PROFILE["code"]
EXPECTED = {
    4: {"code": CODE, "copper_mm": [round(m * 0.0254, 4) for m in _PROFILE["copper_mil"]],
        "dielectric_mm": [d["height_mm"] for d in _PROFILE["dielectrics"]], "er": [d["er"] for d in _PROFILE["dielectrics"]]},
}


def read(pcb):
    """The stack of the PcbDoc: {"layers": [...]} as pcbdoc.parse_stack gives it, or {"layers": [], "why": ...} when it cannot be read."""
    try:
        from altium import pcbdoc
        return {"layers": pcbdoc.stack_layers(pcb)}
    except Exception as exc:        # noqa: BLE001
        return {"layers": [], "why": f"the stack could not be read: {exc}"}


def _unread(code, why):
    return {"code": code, "ok": None, "diffs": [], "read": False, "why": why}


def compare(layers, copper_layers, expected=None):
    """{"code", "ok", "diffs": [text], "read": bool}: the stack read from the file (pcbdoc.parse_stack: one row per layer, dielectrics their own rows)
    against the code's values. ok is True only when every value was read and is within tolerance, False when a value read differs, None when
    nothing is claimed: no copper layer count (read False, "why" says what was not read), the stack rows could not be read, or a board with no
    stack code (2 layers)."""
    if copper_layers is None:
        return _unread(None, "the copper layer count was not read, so no stack code can be chosen")
    exp = expected or EXPECTED.get(copper_layers)
    if not exp:
        return {"code": None, "ok": None, "diffs": [], "read": bool(layers)}
    if not layers:
        return _unread(exp["code"], "the file holds no readable stack values (V9_STACK_*)")
    cu = [r for r in layers if r["kind"] == "copper"]
    die = [r for r in layers if r["kind"] == "dielectric"]
    other = [r for r in layers if r["kind"] == "other"]
    if other or len(cu) != len(exp["copper_mm"]) or len(die) != len(exp["dielectric_mm"]):
        return _unread(exp["code"], f"the stack rows do not have the shape of {exp['code']} ({len(cu)} copper, {len(die)} dielectric rows"
                       + (f", {len(other)} unreadable" if other else "") + "), so they were not compared")
    diffs = []
    for i, (r, want) in enumerate(zip(cu, exp["copper_mm"])):
        if abs(r["copper_mm"] - want) > TOL_MM:
            diffs.append(f"L{i + 1} copper {r['copper_mm']} mm, {exp['code']} has {want} mm")
    for i, (r, want, er) in enumerate(zip(die, exp["dielectric_mm"], exp["er"])):
        if abs(r["dielectric_mm"] - want) > TOL_MM:
            diffs.append(f"dielectric L{i + 1}-L{i + 2} {r['dielectric_mm']} mm, {exp['code']} has {want} mm")
        if r["er"] is None:
            diffs.append(f"dielectric L{i + 1}-L{i + 2} Er not read, {exp['code']} has {er}")
        elif abs(r["er"] - er) > ER_TOL:
            diffs.append(f"dielectric L{i + 1}-L{i + 2} Er {r['er']}, {exp['code']} has {er}")
    return {"code": exp["code"], "ok": not diffs, "diffs": diffs, "read": True}


def for_project(project):
    """The stack facts of the project's linked board: {"layers", "stack": [...], "check": compare(...)} or {"why"} when there is no board."""
    try:
        import lineage
        from altium import pcbdoc
        pcb = lineage.linked_pcb(project)
        if not pcb:
            return {"why": "no linked PcbDoc"}
        n = pcbdoc.copper_layer_count(pcb)
    except Exception as exc:        # noqa: BLE001
        return {"why": f"the board could not be read: {exc}"}
    got = read(pcb)
    return {"copper_layers": n, "stack": got["layers"], "check": compare(got["layers"], n) if not got.get("why") else _unread(None, got["why"])}


def line(facts):
    """One plain sentence of the stack facts for the order note and the agent context. Only what was read is stated; the rest says "not read"."""
    if "why" in facts:
        return f"stack not read ({facts['why']})"
    c = facts["check"]
    if c.get("read") is False and c.get("ok") is None and c.get("why"):
        n = facts.get("copper_layers")
        return (f"{n} copper layers; " if n else "") + f"stack not read ({c['why']})"
    if c["ok"] is None:
        return f"{facts['copper_layers']} copper layers, no JLC stack code applies"
    if c["ok"]:
        return f"{facts['copper_layers']} copper layers; the file's stack matches {c['code']} (read from Board6 V9_STACK_*)"
    return f"{facts['copper_layers']} copper layers; the file's stack does NOT match {c['code']}: " + "; ".join(c["diffs"][:4])
