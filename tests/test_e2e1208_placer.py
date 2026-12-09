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


def test_p01_power_type_pin_and_power_port_make_a_rail():
    p = mcu({6: "AVREF"})
    p["pins"][5]["name"] = "REF"
    p["pins"][5]["electrical"] = "Power"
    assert "AVREF" in layout.supply_nets([p])
    assert "XRAIL" in layout.supply_nets([{"ref": "PWR1", "pins": [], "power_port_nets": ["XRAIL"]}])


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
    monkeypatch.setattr(project_mod, "board", lambda p: {"layers": 4})
    monkeypatch.setattr(bridge, "_board_size", lambda p: (50.0, 50.0))
    s = bridge.new_board_spec("x")
    assert s["layers"] == 4 and s["layers_source"] == "idea" and s["size_mm"] == [50.0, 50.0] and s["notes"] == []


def test_p06_missing_idea_values_fall_back_and_say_so(monkeypatch):
    monkeypatch.setattr(project_mod, "board", lambda p: {})
    monkeypatch.setattr(bridge, "_board_size", lambda p: None)
    s = bridge.new_board_spec("x")
    assert s["layers"] == 2 and s["layers_source"] == "default" and s["size_source"] == "default"
    assert len(s["notes"]) == 2 and "default" in s["notes"][0]


def test_p06_add_pcb_sets_the_four_layer_stack_from_the_idea(lte, monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "_linked", lambda p: pathlib.Path("proj.PrjPcb"))
    monkeypatch.setattr(bridge, "read_prjpcb", lambda p: {"pcbs": []})
    monkeypatch.setattr(bridge, "_backup", lambda *a: "bk")
    monkeypatch.setattr(bridge, "run_commands", lambda cmds: None)
    monkeypatch.setattr(pathlib.Path, "exists", lambda self: False)
    monkeypatch.setattr(pathlib.Path, "is_file", lambda self: True)
    monkeypatch.setattr(project_mod, "altium_link", lambda p: {"pcb_file": "x"})
    monkeypatch.setattr(project_mod, "board", lambda p: {"layers": 4})
    monkeypatch.setattr(bridge, "_board_size", lambda p: (50.0, 50.0))
    monkeypatch.setattr(bridge, "ensure_stack", lambda prj, pcb, n: calls.append(n))
    monkeypatch.setattr(bridge, "_log", lambda *a, **k: None)
    res = bridge.add_pcb(lte)
    assert calls == [4] and res["layers"] == 4 and res["layers_source"] == "idea"
