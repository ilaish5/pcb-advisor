"""E2E 2026-12-08, lane D (placer): P01-P06. Pure Python, offline (no Altium)."""
import math
import pathlib

import pytest

import jlc_preset
import project as project_mod
from altium import bridge, layout
from test_altium_layout_decap_xtal import FPS as BASE_FPS, OUT, fp, part

FPS = {**BASE_FPS, "CONN": fp("CONN", [("1", -1.5, 0, 1.0, 1.0), ("2", 1.5, 0, 1.0, 1.0)])}
MCU_NAMES = {1: "VDD", 4: "VSS", 6: "VDDA", 8: "VSS", 11: "VDD", 12: "VSS", 13: "VSS", 16: "VDD"}


def mcu(nets):
    """16-pin MCU; nets = {pin number: net}; unlisted pins are signals."""
    n, names = [], []
    for i in range(1, 17):
        n.append(nets.get(i, "GND" if MCU_NAMES.get(i) == "VSS" else f"IO{i}"))
        names.append(MCU_NAMES.get(i, f"PA{i}"))
    return part("U1", "MCU", n, names)


def pad(plan, parts, ref, num):
    p = next(q for q in plan["places"] if q["ref"] == ref)
    f = FPS[next(q for q in parts if q["ref"] == ref)["footprint"]]
    q = next(q for q in f["pads"] if q["name"] == num)
    x, y = layout.rot_point(q["x"] * layout.MIL, q["y"] * layout.MIL, p["rot"])
    return p["x"] + x, p["y"] + y


def dist(plan, parts, a, b):
    (x1, y1), (x2, y2) = pad(plan, parts, *a), pad(plan, parts, *b)
    return math.hypot(x1 - x2, y1 - y2)


def doc_of(plan, parts):
    pads = []
    for pl in plan["places"]:
        for q in FPS[next(p for p in parts if p["ref"] == pl["ref"])["footprint"]]["pads"]:
            x, y = layout.rot_point(q["x"] * layout.MIL, q["y"] * layout.MIL, pl["rot"])
            pads.append({"ref": pl["ref"], "name": q["name"], "x_mm": pl["x"] + x, "y_mm": pl["y"] + y})
    return {"pads": pads}


# ---- P01: a supply net is found by what is connected, not by its name ----
def test_p01_supply_net_with_an_unusual_name_is_a_rail_through_its_pins():
    parts = [mcu({6: "CORE_REG"}), part("C1", "C0402", ["CORE_REG", "GND"], value="4.7uF")]
    parts[0]["pins"][5]["name"] = "VCAP_1"
    assert not layout.is_rail("CORE_REG")
    assert "CORE_REG" in layout.supply_nets(parts)
    layout.register_rails(parts)
    assert layout.is_rail("CORE_REG") and not layout.is_rail("GND")
    layout.register_rails([])
    assert not layout.is_rail("CORE_REG")


def test_p01_power_type_pin_makes_a_rail():
    p = mcu({6: "AVREF"})
    p["pins"][5]["name"] = "REF"
    p["pins"][5]["electrical"] = "Power"
    assert "AVREF" in layout.supply_nets([p])


def test_p01_cap_on_an_oddly_named_supply_net_is_placed_at_its_pin_and_checked():
    parts = [mcu({6: "CORE_REG"}), part("C1", "C0402", ["CORE_REG", "GND"], value="4.7uF")]
    parts[0]["pins"][5]["name"] = "VCAP_1"
    plan = layout.plan_placement(parts, FPS, OUT)
    assert dist(plan, parts, ("C1", "1"), ("U1", "6")) <= layout.DECAP_NEAR_MM + 0.5
    doc = doc_of(plan, parts)
    for p in doc["pads"]:                                         # move the cap far away on the read-back board
        if p["ref"] == "C1":
            p["x_mm"] += 20
    texts = layout.decap_distance_warnings(doc, parts)
    assert any("C1" in t and "pin 6" in t for t in texts)


# ---- P02: the pin the BOM role names ----
def test_p02_role_names_the_vdda_pin_the_cap_goes_there_and_the_warning_names_it():
    parts = [mcu({1: "+3V3", 6: "+3V3", 11: "+3V3", 16: "+3V3"}), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    parts[1]["bom_role"] = "U1 VDDA decoupling"
    assert layout.decap_hints(parts)["C1"] == [("U1", "6")]
    plan = layout.plan_placement(parts, FPS, OUT)
    assert dist(plan, parts, ("C1", "1"), ("U1", "6")) <= layout.DECAP_NEAR_MM + 0.5
    doc = doc_of(plan, parts)
    for p in doc["pads"]:
        if p["ref"] == "C1":
            p["x_mm"] += 20
    texts = layout.decap_distance_warnings(doc, parts)
    assert any("C1" in t and "U1 pin 6 VDDA" in t for t in texts)


# ---- P03 / P04: role-based near-constraints, all reported at once ----
def _topology():
    j1 = part("J1", "CONN", ["DP", "+5V"], ["D+", "VBUS"])
    u1 = mcu({2: "DP", 14: "OSC_IN", 15: "OSC_OUT", 1: "+3V3", 6: "+3V3"})
    u1["pins"][13]["name"] = "PH0-OSC_IN"
    u1["pins"][14]["name"] = "PH1-OSC_OUT"
    esd = part("U2", "C0402", ["DP", "GND"], value="USBLC6 ESD")
    esd["bom_role"] = "USB ESD protection"
    y1 = part("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz")
    c3 = part("C3", "C0402", ["OSC_IN", "GND"], value="12pF")
    c9 = part("C9", "C0402", ["+5V", "GND"], value="10uF")
    c9["bom_role"] = "J1 supply"
    return [j1, u1, esd, y1, c3, c9]


def test_p03_p04_every_role_constraint_is_reported_at_once():
    parts = _topology()
    pos = {("J1", "1"): (0, 0), ("J1", "2"): (3, 0), ("U1", "2"): (30, 0), ("U1", "14"): (30, 10), ("Y1", "1"): (30, 14),
           ("C3", "1"): (30, 25), ("U2", "1"): (20, 0), ("C9", "1"): (25, 25)}
    texts = [f["text"] for f in layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n))))]
    assert any(t.startswith("U2 ") and "J1 pin 1" in t for t in texts)        # ESD far from the connector
    assert any(t.startswith("C3 ") and "Y1" in t for t in texts)               # load cap far from the crystal
    assert any(t.startswith("C9 ") and "J1" in t for t in texts)               # connector supply cap far from the connector
    assert len(texts) == 3


def test_p03_esd_on_the_wrong_side_of_the_data_path_is_named():
    parts = _topology()
    pos = {("J1", "1"): (0, 0), ("U1", "2"): (6, 0), ("U2", "1"): (4.5, 0)}
    texts = [f["text"] for f in layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n))))]
    assert any("nearer to the IC" in t for t in texts)
    pos[("U2", "1")] = (2, 0)
    assert layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n)))) == []


def test_p03_placer_puts_esd_and_connector_supply_cap_next_to_the_connector():
    parts = _topology()
    plan = layout.plan_placement(parts, FPS, [0, 0, 60, 40])
    assert dist(plan, parts, ("U2", "1"), ("J1", "1")) <= layout.ESD_NEAR_MM
    assert dist(plan, parts, ("C9", "1"), ("J1", "2")) <= layout.CONN_CAP_NEAR_MM
    assert not [w for w in plan["warnings"] if w.startswith(("U2 ", "C9 "))]


def test_p03_no_role_no_finding_and_unmeasured_is_not_guessed():
    parts = [part("J1", "CONN", ["DP", "+5V"], ["D+", "VBUS"]), part("U2", "C0402", ["DP", "GND"], value="74LVC")]
    assert layout.role_near_findings(parts, lambda r, n: None) == []
    assert layout.esd_paths(parts) == {}


# ---- P05: the preset covers the holes the system places ----
def test_p05_hole_size_rule_covers_m3_and_the_largest_confirmed_hole():
    rule = next(r for r in jlc_preset.build_preset({})["rules"] if r["kind"] == "HoleSize")
    assert rule["max_mm"] >= 3.2
    big = next(r for r in jlc_preset.build_preset({"max_hole_mm": 8.0})["rules"] if r["kind"] == "HoleSize")
    assert big["max_mm"] >= 8.0 and big["attributes"]["MAXLIMIT"].startswith("314.9")


def test_p05_project_board_carries_the_largest_confirmed_hole(lte):
    import constraints
    import store
    idea = store.load_idea(lte)
    idea["constraints"] = constraints.validate({"items": [{"kind": "mounting_hole", "status": "confirmed", "diameter_mm": 7.0}]})
    store.save_idea(lte, idea)
    assert project_mod.largest_hole_mm(lte) == pytest.approx(7.0)
    assert project_mod.board(lte)["max_hole_mm"] == pytest.approx(7.0)


# ---- P06: a new board takes layers (and says where the size comes from) from the Idea ----
def test_p06_new_board_spec_uses_confirmed_idea_values(monkeypatch):
    monkeypatch.setattr(project_mod, "board", lambda p: {"layers": 4, "layers_source": "idea"})
    monkeypatch.setattr(bridge, "_board_size", lambda p: (50.0, 50.0))
    s = bridge.new_board_spec("x")
    assert s["layers"] == 4 and s["layers_source"] == "idea" and s["size_mm"] == [50.0, 50.0] and s["notes"] == []


def test_p06_missing_idea_values_fall_back_and_say_so(monkeypatch):
    monkeypatch.setattr(project_mod, "board", lambda p: {})
    monkeypatch.setattr(bridge, "_board_size", lambda p: None)
    s = bridge.new_board_spec("x")
    assert s["layers"] == 2 and s["layers_source"] == "default" and s["size_source"] == "default"
    assert len(s["notes"]) == 2 and "default" in s["notes"][0]


def _add_pcb_env(monkeypatch, shape_why=""):
    calls, runs = [], []
    monkeypatch.setattr(bridge, "_linked", lambda p: pathlib.Path("proj.PrjPcb"))
    monkeypatch.setattr(bridge, "read_prjpcb", lambda p: {"pcbs": []})
    monkeypatch.setattr(bridge, "_backup", lambda *a: "bk")
    monkeypatch.setattr(bridge, "run_commands", lambda cmds: runs.append(cmds))
    monkeypatch.setattr(pathlib.Path, "exists", lambda self: False)
    monkeypatch.setattr(pathlib.Path, "is_file", lambda self: True)
    monkeypatch.setattr(project_mod, "altium_link", lambda p: {"pcb_file": "x"})
    monkeypatch.setattr(project_mod, "board", lambda p: {"layers": 4, "layers_source": "idea"})
    monkeypatch.setattr(bridge, "_board_size", lambda p: (50.0, 50.0))
    monkeypatch.setattr(bridge, "ensure_stack", lambda prj, pcb, n: calls.append(n))
    monkeypatch.setattr(bridge, "_write_shape", lambda pcb, box: shape_why)
    monkeypatch.setattr(bridge, "_log", lambda *a, **k: None)
    return calls, runs


def test_p06_add_pcb_sets_the_four_layer_stack_and_the_outline_from_the_idea(lte, monkeypatch):
    calls, runs = _add_pcb_env(monkeypatch)
    res = bridge.add_pcb(lte)
    assert calls == [4] and res["layers"] == 4 and res["layers_source"] == "idea"
    outline = [c for r in runs for c in r if c[0] == "OUTLINE"]
    assert outline and outline[0][2:] == ("0", "0", "50", "50")
    assert res["size_applied"] is True and res["notes"] == []


def test_p06_outline_that_cannot_be_drawn_is_told_not_claimed(lte, monkeypatch):
    _add_pcb_env(monkeypatch, shape_why="the board shape could not be written")
    res = bridge.add_pcb(lte)
    assert res["size_applied"] is False
    assert any("50 x 50 mm when the parts are placed" in n for n in res["notes"])


# ---- P05: the hole-adding run itself raises the board's Hole Size rule ----
def _hole_cmds(dias):
    parts = [{"ref": f"H{i}", "footprint": "HOLE", "pins": [], "mech": "hole", "hole_mm": d} for i, d in enumerate(dias, 1)]
    places = [{"ref": p["ref"], "footprint": "HOLE", "x": 1, "y": 1, "rot": 0} for p in parts]
    return layout.plan_commands("b.PcbDoc", [0, 0, 50, 50], False, places, {}, parts, "l.PcbLib")


def test_p05_placement_commands_raise_the_hole_size_rule_to_cover_the_holes():
    cmds = _hole_cmds([3.2, 8.0])
    rule = next(c for c in cmds if c[0] == "RULE")
    assert rule[2] == "HoleSize" and int(rule[-1].split("=")[1]) >= round(8.0 * 10000 / 0.0254)
    assert cmds.index(rule) > max(i for i, c in enumerate(cmds) if c[0] == "PLACEFP")
    assert not [c for c in layout.plan_commands("b.PcbDoc", [0, 0, 50, 50], False, [], {}, [], "l.PcbLib") if c[0] == "RULE"]


def test_p05_m3_hole_gets_at_least_the_jlc_maximum():
    rule = next(c for c in _hole_cmds([3.2]) if c[0] == "RULE")
    assert int(rule[-1].split("=")[1]) >= round(6.3 * 10000 / 0.0254)


# ---- P01: the supply nets are per thread ----
def test_p01_supply_nets_of_two_threads_do_not_mix():
    import threading
    a, b = [mcu({6: "RAIL_A"})], [mcu({6: "RAIL_B"})]
    a[0]["pins"][5]["name"] = b[0]["pins"][5]["name"] = "VCAP_1"
    seen = {}
    ready, go = threading.Event(), threading.Event()

    def other():
        layout.register_rails(b)
        ready.set()
        go.wait(5)
        seen["b"] = (layout.is_rail("RAIL_B"), layout.is_rail("RAIL_A"))

    t = threading.Thread(target=other)
    t.start()
    ready.wait(5)
    layout.register_rails(a)
    go.set()
    t.join()
    assert seen["b"] == (True, False)
    assert layout.is_rail("RAIL_A") and not layout.is_rail("RAIL_B")


# ---- P03: crystal load caps next to the crystal, on the IC side ----
def test_p03_placer_puts_the_load_cap_next_to_the_crystal_not_beyond_it():
    parts = _topology()
    plan = layout.plan_placement(parts, FPS, [0, 0, 60, 40])
    osc = ("U1", "14")
    assert dist(plan, parts, ("C3", "1"), ("Y1", "1")) <= layout.LOAD_NEAR_MM
    # the crystal's pad is 3 mm from the pin and the MCU courtyard leaves no room between them in this footprint set: when the cap
    # cannot be on the IC side the plan must say so, never stay silent
    beyond = dist(plan, parts, ("C3", "1"), osc) > dist(plan, parts, ("Y1", "1"), osc) + layout.DECAP_TOL_MM
    assert beyond == bool([w for w in plan["warnings"] if w.startswith("C3 ")])


def test_p03_load_cap_on_the_ic_side_gets_no_warning():
    parts = _topology()
    pos = {("Y1", "1"): (10, 0), ("C3", "1"): (8.5, 0), ("U1", "14"): (6.0, 0)}
    assert not [f for f in layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n)))) if f["ref"] == "C3"]
    pos[("C3", "1")] = (12.5, 0)
    assert [f for f in layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n)))) if f["ref"] == "C3"]


# ---- P06: the source is what the student chose, not the engineering default ----
def test_p06_real_project_without_a_layer_choice_is_a_default_and_a_choice_is_the_idea(lte):
    s = bridge.new_board_spec(lte)
    assert s["layers_source"] == "default" and any("default" in n for n in s["notes"])
    project_mod.set_layers(lte, 4)
    s = bridge.new_board_spec(lte)
    assert s["layers"] == 4 and s["layers_source"] == "idea" and not any("layer count" in n for n in s["notes"])


def test_p06_set_layers_to_the_default_value_still_counts_as_a_choice(lte):
    project_mod.set_layers(lte, 2)
    assert bridge.new_board_spec(lte)["layers_source"] == "idea"


def test_p06_the_student_is_told_the_notes(lte, monkeypatch):
    import serve
    monkeypatch.setattr(bridge, "add_pcb", lambda p: {"notes": ["The Idea has no confirmed layer count: the new board is 2 layers (the default)."]})
    assert "default" in serve._prep_said(lte, "altium.add_pcb", bridge.add_pcb(lte))
    assert serve._prep_said(lte, "altium.add_pcb", {"notes": []}) == ""
    applied, _, refused = serve.apply_actions(lte, [{"type": "altium.add_pcb"}])
    assert not refused and any(a.startswith("altium.add_pcb: ") and "default" in a for a in applied) and "altium.add_pcb" in applied


# ---- P04: a role finding the plan told is not told again by the read-back ----
def test_p04_read_back_role_lines_are_not_repeated():
    told = ["C3 (load capacitor of Y1) is 5.5 mm from the IC oscillator pin, farther than Y1 (3.0 mm): x",
            "U2 is nearer to the IC (1.0 mm) than to J1 pin 1 (4.5 mm) on net DP: y"]
    found = ["C3 (load capacitor of Y1) is 5.6 mm from the IC oscillator pin, farther than Y1 (3.0 mm): x",
             "U2 is nearer to the IC (1.1 mm) than to J1 pin 1 (4.4 mm) on net DP: y", "C9 is 8.0 mm from J1 (its BOM role names it); z"]
    assert bridge._new_distance_lines(told, found) == [found[2]]
