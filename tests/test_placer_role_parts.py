"""Placer, role-bound parts (WIN-CHECKS P02/P03, live run 11/12): a cap whose BOM role names a pin or a connector, an ESD part on a data
path, crystal load caps. One resolver for the placer, the findings and the records; a connector hides its pins in its body. Generic
fixtures only (synthetic footprints and nets), pure Python, offline."""
import math

import pytest

from altium import layout
from test_altium_layout_decap_xtal import FPS as BASE_FPS, OUT, fp, part
from test_e2e1208_placer import mcu

# a card-socket-like connector: its contacts sit in a row 5 mm inside the far end of the body (shell tabs beyond them)
SKT = fp("SKT", [("1", -1.5, 0, 0.5, 1.2), ("2", -0.5, 0, 0.5, 1.2), ("3", 0.5, 0, 0.5, 1.2), ("4", 1.5, 0, 0.5, 1.2),
                 ("S1", -6.5, -6, 1.2, 2.0), ("S2", 6.5, -6, 1.2, 2.0), ("S3", -6.5, 5, 1.2, 2.0), ("S4", 6.5, 5, 1.2, 2.0)])
# a six-pin pass-through ESD part: each data net has one pin on each side
ESD6 = fp("ESD6", [("1", -0.95, 1.0, 0.6, 0.8), ("2", 0, 1.0, 0.6, 0.8), ("3", 0.95, 1.0, 0.6, 0.8),
                   ("4", 0.95, -1.0, 0.6, 0.8), ("5", 0, -1.0, 0.6, 0.8), ("6", -0.95, -1.0, 0.6, 0.8)])
HDR = fp("HDR", [("1", -1.27, 0, 1.0, 1.0), ("2", 1.27, 0, 1.0, 1.0)])
FPS = {**BASE_FPS, "SKT": SKT, "ESD6": ESD6, "HDR": HDR, "CONN": fp("CONN", [("1", -1.5, 0, 1.0, 1.0), ("2", 1.5, 0, 1.0, 1.0)]),
       "REG": fp("REG", [("1", -2.3, 3.2, 1.0, 1.6), ("2", 0, 3.2, 1.0, 1.6), ("3", 2.3, 3.2, 1.0, 1.6), ("4", 0, -3.2, 3.2, 1.6)]),
       "UCON": fp("UCON", [("1", -1.5, 0, 0.5, 1.2), ("2", -0.5, 0, 0.5, 1.2), ("3", 0.5, 0, 0.5, 1.2), ("4", 1.5, 0, 0.5, 1.2),
                           ("S1", -4.0, 2.5, 1.2, 2.0), ("S2", 4.0, 2.5, 1.2, 2.0)]),
       "HOLE": fp("HOLE", [("1", 0, 0, 3.2, 3.2)]), "C0805": fp("C0805", [("1", -1.0, 0, 1.0, 1.4), ("2", 1.0, 0, 1.0, 1.4)])}
BOARD = [0, 0, 50, 50]


def pad_at(plan, parts, ref, num):
    pl = next(p for p in plan["places"] if p["ref"] == ref)
    q = next(q for q in FPS[next(p for p in parts if p["ref"] == ref)["footprint"]]["pads"] if q["name"] == num)
    x, y = layout.rot_point(q["x"] * layout.MIL, q["y"] * layout.MIL, pl["rot"])
    return pl["x"] + x, pl["y"] + y


def saved_board(plan, parts):
    """What read_pcbdoc(geometry=True) gives for the plan: pads, and the box of every part (what the connector's body adds to its pads)."""
    pads, comps = [], []
    for pl in plan["places"]:
        part_ = next((p for p in parts if p["ref"] == pl["ref"]), None)
        if part_ is None:
            continue
        f = FPS[part_["footprint"]]
        for q in f["pads"]:
            x, y = layout.rot_point(q["x"] * layout.MIL, q["y"] * layout.MIL, pl["rot"])
            pads.append({"ref": pl["ref"], "name": q["name"], "x_mm": pl["x"] + x, "y_mm": pl["y"] + y,
                         "xsize_mm": q["xsize"] * layout.MIL, "ysize_mm": q["ysize"] * layout.MIL, "layer": 1})
        b = layout._moved(layout.rot_box(layout.footprint_extent(f), pl["rot"]), pl["x"], pl["y"])
        comps.append({"ref": pl["ref"], "pattern": f["name"], "x_mm": pl["x"], "y_mm": pl["y"], "rotation": pl["rot"], "body_bbox_mm": b})
    return {"pads": pads, "components": comps}


def board(extra=()):
    """MCU with two crystals (load caps), a VDDA pin and VDD pins on one net, a USB-like connector (contacts inside its body) with a
    pass-through ESD part on its data path, a card-socket connector, decoupling caps."""
    u1 = mcu({1: "+3V3", 6: "+3V3", 11: "+3V3", 16: "+3V3", 2: "DP", 3: "DM", 14: "HSE_IN", 15: "HSE_OUT", 9: "LSE_IN", 10: "LSE_OUT"})
    for i, n in {14: "PH0-OSC_IN", 15: "PH1-OSC_OUT", 9: "PC14-OSC32IN", 10: "PC15-OSC32OUT"}.items():
        u1["pins"][i - 1]["name"] = n
    u1["pins"][5]["name"] = "VDDA"
    c1 = part("C1", "C0402", ["+3V3", "GND"], value="100nF")
    c1["bom_role"] = "U1 VDDA decoupling"
    return [u1,
            part("J1", "UCON", ["DP", "+5V", "DM", "GND"], ["D+", "VBUS", "D-", "GND"]),
            part("J2", "SKT", ["SD_CLK", "+3V3", "GND", "SD_DO", "GND", "GND", "GND", "GND"], ["CLK", "VDD", "VSS", "DAT0", "S1", "S2", "S3", "S4"]),
            part("U2", "ESD6", ["DP", "GND", "DM", "DM", "+5V", "DP"]),
            part("Y1", "XTAL", ["HSE_IN", "HSE_OUT"], value="8MHz"), part("Y2", "XTAL", ["LSE_IN", "LSE_OUT"], value="32.768kHz"),
            part("U3", "REG", ["GND", "+3V3", "+5V", "GND"], ["GND", "VOUT", "VIN", "TAB"], value="LDO 3.3V"),
            part("C20", "C0805", ["+5V", "GND"], value="10uF"), part("C21", "C0805", ["+3V3", "GND"], value="10uF"),
            c1, part("C2", "C0402", ["+3V3", "GND"], value="100nF"),
            part("C3", "C0402", ["HSE_IN", "GND"], value="12pF"), part("C4", "C0402", ["HSE_OUT", "GND"], value="12pF"),
            part("C5", "C0402", ["LSE_IN", "GND"], value="6pF"), part("C6", "C0402", ["LSE_OUT", "GND"], value="6pF"),
            *extra]


def holes():
    return {"fixed": {f"H{i}": (x, y, 0) for i, (x, y) in enumerate([(3.5, 3.5), (46.5, 3.5), (3.5, 46.5), (46.5, 46.5)], 1)},
            "keepouts": [], "edge": {"J1": "L"}, "apart": [], "antenna": {}}


def hole_parts():
    return [{"ref": r, "footprint": "HOLE", "pins": [], "mech": "hole"} for r in ("H1", "H2", "H3", "H4")]


def socket_caps():
    caps = [part("C9", "C0402", ["+3V3", "GND"], value="100nF"), part("C10", "C0805", ["+3V3", "GND"], value="10uF")]
    caps[0]["bom_role"] = "J2 supply"
    caps[1]["bom_role"] = "J2 card bulk cap"
    return caps


# ---- one resolver: the BOM role's own words ----
def test_a_range_in_a_role_note_names_every_cap_of_the_range():
    u1 = mcu({1: "+3V3", 6: "+3V3", 11: "+3V3", 16: "+3V3"})
    u1["pins"][5]["name"] = "VDDA"
    caps = [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in (7, 8, 9, 11)]
    for c in caps:
        c["bom_role"] = "Decoupling: U1 VDD x3 (C7-C9), U1 VDDA (C11)"
    hints = layout.decap_hints([u1] + caps)
    assert {"C7", "C8", "C9", "C11"} <= set(hints), sorted(hints)
    assert hints["C11"] == [("U1", "6")]


def _doc_with(pos):
    return {"pads": [{"ref": r, "name": n, "x_mm": x, "y_mm": y} for (r, n), (x, y) in pos.items()]}


def test_records_measure_a_role_named_cap_to_the_pin_its_role_names():
    parts = [mcu({1: "+3V3", 6: "+3V3", 11: "+3V3", 16: "+3V3"}), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    parts[0]["pins"][5]["name"] = "VDDA"
    parts[1]["bom_role"] = "U1 VDDA decoupling"
    pos = {("U1", "1"): (0, 0), ("U1", "6"): (20, 0), ("C1", "1"): (1, 0), ("C1", "2"): (2, 0)}     # next to pin 1, far from the VDDA pin
    rec = layout.constraint_records(_doc_with(pos), parts)["C1"]
    assert (rec["ic"], rec["pin"]) == ("U1", "6") and rec["mm"] == pytest.approx(19.0)


def test_records_measure_a_connector_cap_to_its_connector_and_the_placer_keeps_it_there():
    parts = [mcu({1: "+3V3", 6: "+3V3"}), part("J1", "HDR", ["+3V3", "GND"], ["VCC", "GND"]), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    parts[2]["bom_role"] = "J1 supply"
    pos = {("U1", "1"): (0, 0), ("J1", "1"): (30, 0), ("C1", "1"): (1, 0), ("C1", "2"): (2, 0)}
    rec = layout.constraint_records(_doc_with(pos), parts)["C1"]
    assert (rec["ic"], rec["pin"]) == ("J1", "1") and rec["mm"] == pytest.approx(29.0)
    plan = layout.plan_placement(parts, FPS, OUT)
    assert math.dist(pad_at(plan, parts, "C1", "1"), pad_at(plan, parts, "J1", "1")) <= layout.CONN_CAP_NEAR_MM
    prev = layout.constraint_records(saved_board(plan, parts), parts)
    poses = {p["ref"]: (p["x"], p["y"], p["rot"]) for p in plan["places"] if p["ref"] == "U1"}
    again = layout.plan_placement(parts, FPS, OUT, previous=prev, poses=poses)
    assert layout.regression_warnings(prev, layout.constraint_records(saved_board(again, parts), parts)) == []
    assert pad_at(again, parts, "C1", "1") == pytest.approx(pad_at(plan, parts, "C1", "1"))      # the offset it had is tried first


# ---- a connector hides its pins in its body; the ESD part and the supply caps go where the pins are ----
def test_esd_part_with_a_pin_on_each_side_of_its_data_nets_sits_at_the_connector():
    parts = board()
    plan = layout.plan_placement(parts + hole_parts(), FPS, BOARD, rules=holes())
    assert [w for w in plan["warnings"] if w.startswith("U2 ")] == []
    assert not [w for w in layout.decap_distance_warnings(saved_board(plan, parts), parts) if w.startswith("U2 ")]


def test_role_named_caps_of_a_card_socket_sit_at_the_socket_both_sizes():
    parts = board(socket_caps())
    plan = layout.plan_placement(parts + hole_parts(), FPS, BOARD, rules=holes())
    assert not [w for w in plan["warnings"] if w.startswith(("C9 ", "C10 "))], plan["warnings"]
    assert not [w for w in layout.decap_distance_warnings(saved_board(plan, parts), parts) if w.startswith(("C9 ", "C10 "))]
    for c in ("C9", "C10"):          # next to the pin on its rail: the body of the socket is the only thing between them
        assert math.dist(pad_at(plan, parts, c, "1"), pad_at(plan, parts, "J2", "2")) <= layout.CONN_CAP_NEAR_MM + 6.0


def test_the_plan_and_the_read_back_of_the_saved_board_blame_the_same_parts():
    parts = board(socket_caps())
    plan = layout.plan_placement(parts + hole_parts(), FPS, BOARD, rules=holes())
    told = {w.removeprefix("placement error: ").split()[0] for w in plan["warnings"] if " mm " in w and "connector turned" not in w}
    found = {w.split()[0] for w in layout.decap_distance_warnings(saved_board(plan, parts), parts)}
    assert found <= told, (found - told, plan["warnings"])


# ---- the check itself: a net that passes through the ESD part, a pin inside the connector body ----
def _esd_parts():
    return [part("J1", "UCON", ["DP", "+5V"], ["D+", "VBUS"]), part("U1", "MCU", ["DP", "GND"], ["PA1", "VSS"]),
            part("U2", "ESD6", ["DP", "GND", "DM", "DM", "+5V", "DP"])]


def test_an_esd_part_whose_data_net_passes_through_is_measured_to_its_nearer_pin():
    parts = _esd_parts()
    parts[2]["bom_role"] = "USB ESD protection"
    pos = {("J1", "1"): (0, 0), ("U1", "1"): (30, 0), ("U2", "1"): (4.9, 0), ("U2", "6"): (6.9, 0)}      # the far pin of the pair is 2 mm farther
    assert layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n)))) == []
    pos[("U2", "1")] = (5.5, 0)
    assert [f["ref"] for f in layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n))))] == ["U2"]


def test_a_pin_inside_the_connector_body_is_measured_from_where_the_body_ends():
    parts = _esd_parts()
    parts[2]["bom_role"] = "USB ESD protection"
    pos = {("J1", "1"): (0, 0), ("U1", "1"): (30, 0), ("U2", "1"): (8.0, 0), ("U2", "6"): (9.0, 0)}
    assert [f["ref"] for f in layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n))))] == ["U2"]      # no body known: 5 mm
    body = {"J1": [-5, -5, 5, 5]}                                                                                   # the pin is 5 mm inside it
    assert layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n))), body.get) == []
    pos[("U2", "1")], pos[("U2", "6")] = (12.0, 0), (13.0, 0)
    assert layout.role_near_findings(parts, lambda r, n: pos.get((r, str(n))), body.get) != []


def test_a_connector_cap_is_judged_by_its_connector_not_by_the_nearest_ic_pin():
    parts = [mcu({1: "+3V3", 6: "+3V3"}), part("J1", "HDR", ["+3V3", "GND"], ["VCC", "GND"]), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    parts[2]["bom_role"] = "J1 supply"
    pos = {("U1", "1"): (0, 0), ("J1", "1"): (30, 0), ("C1", "1"): (29, 0), ("C1", "2"): (28, 0)}     # at the connector, 29 mm from the IC pin
    texts = layout.decap_distance_warnings(_doc_with(pos), parts)
    assert not [t for t in texts if t.startswith("C1 ")], texts
