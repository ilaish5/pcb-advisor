"""W26 / W27: the layer stack the PcbDoc really holds (Board6 V9_STACK_*) against the JLC stack code the project names.

Values are the ones shared/reference/jlc/pcb-capabilities.en.md lists for JLC04161H-7628 (prepreg 0.2104 mm Er 4.4 on L1-L2 and L3-L4, core 1.065 mm,
outer copper 1 oz, inner 0.5 oz; core Er 4.6 from docs/FOUR-LAYER.md). A difference larger than TOL_MM (Altium rounds to mils) is a mismatch.
Nothing here writes to Altium: it reads, compares and states what the file holds.
"""
TOL_MM = 0.001
ER_TOL = 0.05
CODE = "JLC04161H-7628"
EXPECTED = {
    4: {"code": CODE, "copper_mm": [0.035, 0.0152, 0.0152, 0.035], "dielectric_mm": [0.2104, 1.065, 0.2104], "er": [4.4, 4.6, 4.4]},
}


def read(pcb):
    """The stack of the PcbDoc: {"layers": [...]} as pcbdoc.parse_stack gives it, or {"layers": [], "why": ...} when it cannot be read."""
    try:
        from altium import pcbdoc
        return {"layers": pcbdoc.stack_layers(pcb)}
    except Exception as exc:        # noqa: BLE001
        return {"layers": [], "why": f"the stack could not be read: {exc}"}


def compare(layers, copper_layers, expected=None):
    """{"code", "ok", "diffs": [text], "read": bool}: the stack read from the file against the code's values. ok is True only when every value was read
    and is within tolerance. A board with no stack code (2 layers) has no expectation: ok None, nothing is claimed."""
    exp = expected or EXPECTED.get(copper_layers)
    if not exp:
        return {"code": None, "ok": None, "diffs": [], "read": bool(layers)}
    if not layers:
        return {"code": exp["code"], "ok": False, "diffs": ["the file holds no readable stack values (V9_STACK_*)"], "read": False}
    diffs = []
    if len(layers) != len(exp["copper_mm"]):
        diffs.append(f"the file's stack has {len(layers)} layers, {exp['code']} has {len(exp['copper_mm'])}")
    for i, want in enumerate(exp["copper_mm"][:len(layers)]):
        got = layers[i]["copper_mm"]
        if got is None or abs(got - want) > TOL_MM:
            diffs.append(f"L{i + 1} copper {got} mm, {exp['code']} has {want} mm")
    for i, want in enumerate(exp["dielectric_mm"][:max(len(layers) - 1, 0)]):
        got, er = layers[i]["dielectric_mm"], layers[i]["er"]
        if got is None or abs(got - want) > TOL_MM:
            diffs.append(f"dielectric L{i + 1}-L{i + 2} {got} mm, {exp['code']} has {want} mm")
        if er is None or abs(er - exp["er"][i]) > ER_TOL:
            diffs.append(f"dielectric L{i + 1}-L{i + 2} Er {er}, {exp['code']} has {exp['er'][i]}")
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
    return {"copper_layers": n, "stack": got["layers"], "check": compare(got["layers"], n) if not got.get("why") else
            {"code": None, "ok": False, "diffs": [got["why"]], "read": False}}


def line(facts):
    """One plain sentence of the stack facts for the order note and the agent context."""
    if "why" in facts:
        return f"stack not read ({facts['why']})"
    c = facts["check"]
    if c["ok"] is None:
        return f"{facts['copper_layers']} copper layers, no JLC stack code applies"
    if c["ok"]:
        return f"{facts['copper_layers']} copper layers; the file's stack matches {c['code']} (read from Board6 V9_STACK_*)"
    return f"{facts['copper_layers']} copper layers; the file's stack does NOT match {c['code']}: " + "; ".join(c["diffs"][:4])
