"""Tests for scripts/checks/board.py (PcbDoc board layout checks)."""
import pathlib
import sys
import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from checks import board
from checks.board import check_board, check_decoupling_caps, derive_opening_direction

FIXTURES = REPO / "tests" / "fixtures" / "altium"
OUTLINE = [0, 0, 100, 80]


def comp(ref, x, y, rotation=0.0, pattern="", lib_ref="", body=None, outline=None):
    c = {"ref": ref, "pattern": pattern, "lib_ref": lib_ref, "x_mm": x, "y_mm": y, "rotation": rotation}
    if body is not None:
        c["body_bbox_mm"] = body
    if outline is not None:
        c["outline_bbox_mm"] = outline
    return c


def pad(ref, name, x, y, net=None):
    return {"ref": ref, "name": name, "net": net, "x_mm": x, "y_mm": y}


def ids(res, id_):
    return [f for f in res["findings"] if f["id"] == id_]


def test_finished_board_checks():
    """Verify board checks run on finished-board.PcbDoc fixture."""
    res = check_board(FIXTURES / "finished-board.PcbDoc")
    assert res["component_count"] == 56
    assert res["pad_count"] == 272
    assert res["net_count"] == 71

    finding_ids = {f["id"] for f in res["findings"]}
    # Should flag CPL rotation sanity list
    assert "cpl_rotation_sanity" in finding_ids

    # per supply pin (W23): Reg5 pin 4 (5V) has its nearest cap C8 11.4 mm away; a header row of one rail is no supply pin
    # the PcbDoc pads are numbers: without pin names nothing is guessed, the part is listed as not checked
    assert not ids(res, "decap_distance_excessive") and "Reg5" in [r for f in ids(res, "decap_not_checked") for r in f["refs"]]
    res = check_board(FIXTURES / "finished-board.PcbDoc", pin_names={"Reg5": {"4": "VIN"}})
    decap_findings = ids(res, "decap_distance_excessive")
    assert ["C8", "Reg5"] in [f["refs"] for f in decap_findings] and "Reg5-4" in next(f for f in decap_findings if f["refs"] == ["C8", "Reg5"])["message"]
    assert not [f for f in decap_findings if f["refs"][-1].startswith("IOP_")]

    # The fixture's headers have no derivable opening direction: no error from a guess
    assert ids(res, "connector_faces_inward") == []

    # Every finding conforms to schema
    for f in res["findings"]:
        assert "id" in f
        assert f["severity"] in ("error", "warning", "info")
        assert isinstance(f["refs"], list)
        assert "message" in f
        assert "evidence" in f


# ---- connector opening direction: explicit spec -------------------------------------------------------

def test_connector_faces_inward_detected():
    """An explicit spec (opening at rotation 0 toward -Y) rotated by the component: pointing away from the edge is flagged."""
    mock_doc = {
        "file": "mock.PcbDoc",
        "components": [
            comp("J1", 5.0, 50.0, rotation=90.0, pattern="HDR1X2", lib_ref="Header 2"),   # (0,-1) -> (1,0): inward
            comp("J2", 5.0, 20.0, rotation=270.0, pattern="HDR1X2", lib_ref="Header 2"),  # (0,-1) -> (-1,0): outward
        ],
        "pads": [pad("J1", "1", 5.0, 50.0, "5V"), pad("J2", "1", 5.0, 20.0, "5V")],
        "nets": ["5V"],
    }
    specs = {"J1": {"wire_entry_dir_at_rot0": [0.0, -1.0]}, "J2": {"wire_entry_dir_at_rot0": [0.0, -1.0]}}

    res = check_board(mock_doc, outline_mm=OUTLINE, connector_specs=specs)
    inward = ids(res, "connector_faces_inward")
    assert len(inward) == 1
    assert inward[0]["refs"] == ["J1"]
    assert inward[0]["severity"] == "error"
    assert "inward" in inward[0]["message"]
    assert "facing vector (1.00," in inward[0]["evidence"]
    assert ids(res, "connector_direction_unknown") == []


def test_explicit_spec_beats_footprint_geometry():
    """The spec wins over what the body outline says, in both directions."""
    pads_ = [pad("J1", "1", 10.0, 40.0), pad("J1", "2", 10.0, 42.5)]
    outward_body = [0.0, 38.0, 10.0, 44.5]      # body overhangs toward the left edge: derived outward
    doc = {"components": [comp("J1", 10.0, 40.0, pattern="HDR", body=outward_body)], "pads": pads_}
    assert ids(check_board(doc, outline_mm=OUTLINE), "connector_faces_inward") == []
    inward_spec = {"J1": {"wire_entry_dir_at_rot0": [1.0, 0.0]}}
    bad = ids(check_board(doc, outline_mm=OUTLINE, connector_specs=inward_spec), "connector_faces_inward")
    assert len(bad) == 1 and "derived" not in bad[0]["message"]

    inward_body = [10.0, 38.0, 20.0, 44.5]      # derived inward, spec says outward: the spec wins
    doc["components"][0]["body_bbox_mm"] = inward_body
    assert ids(check_board(doc, outline_mm=OUTLINE), "connector_faces_inward")
    outward_spec = {"J1": {"wire_entry_dir_at_rot0": [-1.0, 0.0]}}
    assert ids(check_board(doc, outline_mm=OUTLINE, connector_specs=outward_spec), "connector_faces_inward") == []


# ---- connector opening direction: derived from the footprint ------------------------------------------

def edge_connector(ref="J1", x=10.0, body=None, outline=None, rotation=0.0):
    """Two pads in a vertical line at x, near the left edge of OUTLINE."""
    return {
        "components": [comp(ref, x, 40.0, rotation=rotation, pattern="HDR1X2", body=body, outline=outline)],
        "pads": [pad(ref, "1", x, 40.0, "5V"), pad(ref, "2", x, 42.54, "GND")],
    }


def test_vertical_connector_has_no_direction():
    """A pin header / U.FL / test point: body centred on its pads, so no opening, no finding, no info."""
    doc = edge_connector(body=[8.73, 38.73, 11.27, 43.81])
    assert derive_opening_direction(doc["components"][0], doc["pads"])["dir"] is None
    res = check_board(doc, outline_mm=OUTLINE)
    assert ids(res, "connector_faces_inward") == [] and ids(res, "connector_direction_unknown") == []


@pytest.mark.parametrize("name,pad_centroid,body", [
    # numbers measured on a real finished board: pad centroid -> 3D body box
    ("terminal block, offset 0.47 mm (centred pads)", (32.59, 91.75), [27.98, 86.75, 37.81, 97.48]),
    ("U.FL receptacle, offset 0.51 mm (16% of 3.1 mm)", (99.4, 99.77), [97.9, 98.72, 100.9, 101.82]),
    ("terminal block, offset 0.50 mm", (36.67, 42.52), [33.42, 37.52, 40.92, 47.53]),
])
def test_small_offset_is_no_direction(name, pad_centroid, body):
    px, py = pad_centroid
    c = comp("J1", px, py, pattern="CONN", body=body)
    res = derive_opening_direction(c, [pad("J1", "1", px, py - 1), pad("J1", "2", px, py + 1)])
    assert res["dir"] is None, name


@pytest.mark.parametrize("name,pad_centroid,body,nearest_edge", [
    ("pluggable header, right edge", (116.2, 44.69), [115.0, 40.18, 124.2, 49.19], "right"),
    ("USB-C, bottom edge", (82.15, 32.62), [77.68, 25.98, 86.62, 33.76], "bottom"),
    ("SIM socket, right edge", (111.8, 77.84), [111.98, 72.66, 124.63, 83.01], "right"),
])
def test_right_angle_connectors_facing_their_edge(name, pad_centroid, body, nearest_edge):
    """Real right-angle geometry: the body overhangs the pads toward the nearest edge, so no error."""
    px, py = pad_centroid
    x, y = {"right": (px + 3, py), "bottom": (px, py - 3)}[nearest_edge]
    doc = {"components": [comp("J1", x, y, rotation=90.0, pattern="CONN", body=body)], "pads": [pad("J1", "1", px, py)]}
    outline = [26.0, 25.4, 126.2, 103.9]
    assert ids(check_board(doc, outline_mm=outline), "connector_faces_inward") == [], name
    d = derive_opening_direction(doc["components"][0], doc["pads"])
    assert d["dir"] is not None and d["source"] == "3D body"


def test_right_angle_connector_derived_inward_is_error():
    # pads at x=10, body from 10 to 20: the mating face is on the +X side, the nearest edge is the left one
    doc = edge_connector(body=[10.0, 38.0, 20.0, 44.5])
    res = check_board(doc, outline_mm=OUTLINE)
    bad = ids(res, "connector_faces_inward")
    assert len(bad) == 1 and bad[0]["severity"] == "error" and bad[0]["refs"] == ["J1"]
    assert "derived from the 3D body" in bad[0]["message"] and "3D view" in bad[0]["message"]
    assert "pad centroid" in bad[0]["evidence"]
    # the placement rotation is already in the board coordinates: rotating the field changes nothing
    doc["components"][0]["rotation"] = 90.0
    assert ids(check_board(doc, outline_mm=OUTLINE), "connector_faces_inward")


def test_right_angle_connector_derived_outward_is_clean():
    doc = edge_connector(body=[0.0, 38.0, 10.0, 44.5])
    res = check_board(doc, outline_mm=OUTLINE)
    assert ids(res, "connector_faces_inward") == [] and ids(res, "connector_direction_unknown") == []
    d = derive_opening_direction(doc["components"][0], doc["pads"])
    assert d["dir"] == pytest.approx((-1.0, 0.0), abs=0.01)


def test_outline_is_used_when_there_is_no_body():
    doc = edge_connector(outline=[10.0, 38.0, 20.0, 44.5])
    bad = ids(check_board(doc, outline_mm=OUTLINE), "connector_faces_inward")
    assert len(bad) == 1 and "outline" in bad[0]["message"]
    # the 3D body wins over the outline when both exist
    doc["components"][0]["body_bbox_mm"] = [0.0, 38.0, 10.0, 44.5]
    assert ids(check_board(doc, outline_mm=OUTLINE), "connector_faces_inward") == []


def test_no_geometry_is_info_never_error():
    """Nothing to derive a direction from (and no spec): one info finding listing the connectors, no error."""
    doc = edge_connector()
    doc["components"].append(comp("J2", 10.0, 20.0, pattern="HDR1X2"))
    doc["pads"].append(pad("J2", "1", 10.0, 20.0))
    res = check_board(doc, outline_mm=OUTLINE)
    assert ids(res, "connector_faces_inward") == []
    unknown = ids(res, "connector_direction_unknown")
    assert len(unknown) == 1 and unknown[0]["severity"] == "info"
    assert unknown[0]["refs"] == ["J1", "J2"] and "3D view" in unknown[0]["message"]
    assert not [f for f in res["findings"] if f["severity"] == "error"]


def test_diode_in_sma_package_is_not_a_connector():
    assert not board.is_connector(comp("D3", 1, 1, pattern="SMA_L4.2-W2.6-LS5.0-RD_1"))
    assert board.is_connector(comp("J3", 1, 1, pattern="SMA_EDGE"))


# ---- decoupling caps ----------------------------------------------------------------------------------

def cap(ref, x, y, net_a, net_b, pattern="C0603", gap=1.4):
    return ([comp(ref, x, y, pattern=pattern)],
            [pad(ref, "1", x, y, net_a), pad(ref, "2", x + gap, y, net_b)])


def decap_doc(*parts):
    comps_, pads_ = [], []
    for c, p in parts:
        comps_ += c
        pads_ += p
    return {"components": comps_, "pads": pads_}


def ic(ref, x, y, net, pin="7"):
    return ([comp(ref, x, y, pattern="QFN32")],
            [dict(pad(ref, pin, x, y, net), pin_name="VDD"), pad(ref, "8", x, y + 1, None), pad(ref, "9", x + 5, y, "GND"), pad(ref, "10", x + 5, y + 1, None)])


def test_decap_far_from_its_ic_is_a_warning():
    doc = decap_doc(cap("C1", 0, 0, "+3V3", "GND"), ic("U1", 12.0, 0.0, "+3V3"))
    found = check_decoupling_caps(doc)
    assert len(found) == 1
    f = found[0]
    assert f["id"] == "decap_distance_excessive" and f["severity"] == "warning" and f["refs"] == ["C1", "U1"]
    assert "12.0 mm" in f["message"] and "<= 3 mm" in f["message"] and "general knowledge" in f["message"]
    assert "U1-7" in f["evidence"]


def test_decap_close_to_its_ic_is_fine():
    doc = decap_doc(cap("C1", 0, 0, "+3V3", "GND"), ic("U1", 3.0, 0.0, "+3V3"))
    assert check_decoupling_caps(doc) == []


def test_decap_limit_is_configurable_and_matches_the_text():
    assert board.DECAP_MAX_DIST_MM == 3.0
    doc = decap_doc(cap("C1", 0, 0, "+3V3", "GND"), ic("U1", 12.0, 0.0, "+3V3"))
    assert check_decoupling_caps(doc, max_dist_mm=15.0) == []
    f = check_decoupling_caps(doc, max_dist_mm=8.0)
    assert len(f) == 1 and "<= 8 mm" in f[0]["message"]
    assert len(ids(check_board(doc, outline_mm=OUTLINE), "decap_distance_excessive")) == 1
    assert ids(check_board(doc, outline_mm=OUTLINE, decap_max_dist_mm=15.0), "decap_distance_excessive") == []


@pytest.mark.parametrize("net", ["BTN1", "TC_P", "NRST", "OSC_IN", "RF_ANT", "NetC5_1"])
def test_signal_net_cap_is_not_a_decap(net):
    """A debounce / input-filter / crystal-load cap shares its signal net with a far IC pin: not a decoupling cap."""
    doc = decap_doc(cap("C61", 0, 0, net, "GND"), ic("U6", 30.0, 0.0, net, pin="34"))
    assert check_decoupling_caps(doc) == []


def test_a_bulk_cap_far_from_the_pin_does_not_hide_it():
    """A 100 uF electrolytic 25 mm away is the nearest cap of the pin, so the pin is flagged with that distance (W23: per supply pin)."""
    elec = cap("C1", 0, 0, "+12V", "GND", pattern="CAP_EEEFK1E101P", gap=6.2)
    found = check_decoupling_caps(decap_doc(elec, ic("U1", 25.0, 0.0, "+12V", pin="2")))
    assert [f["refs"] for f in found] == [["C1", "U1"]] and "25.0 mm" in found[0]["message"]


def test_a_pin_with_no_cap_on_its_net_is_flagged():
    found = check_decoupling_caps(decap_doc(ic("U1", 25.0, 0.0, "+12V", pin="2")))
    assert [f["refs"] for f in found] == [["U1"]] and "no decoupling cap" in found[0]["message"]


def test_every_supply_pin_is_checked_not_only_the_nearest_to_a_cap():
    """U1 has two supply pins on the rail; the cap sits at one of them: the other pin is flagged (the old nearest-pad rule hid it)."""
    u = ([comp("U1", 0.0, 0.0, pattern="QFN32")], [pad("U1", "VDD", 1.0, 0.0, "+3V3"), pad("U1", "VDDA", 15.0, 0.0, "+3V3"),
                                                  pad("U1", "VSS", 8.0, 5.0, "GND"), pad("U1", "PA1", 8.0, 6.0, "X")])
    found = check_decoupling_caps(decap_doc(cap("C1", 0, 0, "+3V3", "GND"), u))
    assert [f["message"].split(":")[0] for f in found] == ["Supply pin U1-VDDA on net '+3V3'"]


def test_a_datasheet_limit_with_its_page_replaces_the_general_one():
    doc = decap_doc(cap("C1", 0, 0, "+3V3", "GND"), ic("U1", 4.0, 0.0, "+3V3"))
    assert len(check_decoupling_caps(doc)) == 1
    assert check_decoupling_caps(doc, limits={"U1": (5.0, "datasheet p.31")}) == []


def test_decap_is_measured_to_the_connector_that_it_supplies():
    """SIM_VDD cap next to the SIM socket J7 (the card connector's supply pin is checked too); the modem pin 27 mm away is its own pin."""
    j7 = ([comp("J7", 7.0, 0.0, pattern="MOLEX_104224-0820")],
          [pad("J7", "S1", 2.0, 0.0, "SIM_VDD"), pad("J7", "G1", 3.5, 3, "GND"), pad("J7", "G2", 3.5, 4, "GND")])
    doc = decap_doc(cap("C42", 0, 0, "SIM_VDD", "GND"), j7, ic("U4", 27.7, 0.0, "SIM_VDD", pin="30"))
    assert [f["refs"] for f in check_decoupling_caps(doc)] == [["C42", "U4"]]


def test_passives_are_not_loads():
    """Resistors and other 2-terminal parts (even with a custom designator) on the rail are not supply pins."""
    r1 = ([comp("R1", 2.0, 0.0, pattern="R0603")], [pad("R1", "1", 2.0, 0.0, "+3V3")])
    rl2 = ([comp("RL2", 3.0, 0.0, pattern="0805_L")], [pad("RL2", "1", 3.0, 0.0, "+3V3"), pad("RL2", "2", 3.0, 2.0, "X")])
    other_cap = cap("CC2", 1.0, 3.0, "+3V3", "GND")
    doc = decap_doc(cap("C1", 0, 0, "+3V3", "GND"), r1, rl2, other_cap, ic("U1", 12.0, 0.0, "+3V3"))
    assert [f["refs"] for f in check_decoupling_caps(doc)] == [["CC2", "U1"]]


@pytest.mark.parametrize("net,rail", [
    ("+3V3", True), ("3V3", True), ("+3V3A", True), ("+3V8", True), ("+12V", True), ("+12V_RLY", True),
    ("5V", True), ("1V8", True), ("3V3bd", True), ("VDD", True), ("VDD_EXT", True), ("VCC", True), ("VDDA", True),
    ("SIM_VDD", True), ("VBAT", True), ("VBUS", True), ("USB_VBUS", True), ("MDM_USB_VBUS", True),
    ("VCAP1", True), ("VREF+", True), ("AVDD", True),
    ("BTN1", False), ("TC_P", False), ("NRST", False), ("OSC_IN", False), ("RF_ANT", False), ("SW", False),
    ("MDM_RXD_1V8", False), ("I2C_SDA", False), ("GND", False), ("NetC5_1", False), ("COIL1_N", False),
])
def test_power_rail_name_pattern(net, rail):
    assert bool(board.POWER_NET.search(net)) is rail


def test_edge_checks_use_the_board_shape_only_when_it_holds_the_parts():
    fixtures = pathlib.Path(__file__).parent / "fixtures" / "altium"
    fin = board.check_board(fixtures / "finished-board.PcbDoc")
    assert fin["bounds_mm"] == (25.4, 25.4, 127.127, 127.0)
    assert not [f for f in fin["findings"] if f["id"] == "board_shape_does_not_hold_parts"]
    # rules-board still has Altium's default shape and parts far outside it: fall back, and say so
    rb = board.check_board(fixtures / "rules-board.PcbDoc")
    assert [f for f in rb["findings"] if f["id"] == "board_shape_does_not_hold_parts"]
    assert rb["bounds_mm"][2] > 200


# ---------------------------------------------------------------- drills (JLC minimums)

def dpad(hole, size, plated=True, ref="J1", name="1"):
    return {"ref": ref, "name": name, "x_mm": 1.0, "y_mm": 2.0, "hole_mm": hole, "min_size_mm": size, "plated": plated}


def drill_ids(doc):
    return [(f["id"], f["refs"]) for f in board.check_drills(doc)]


def test_drill_check_passes_a_good_pad_and_via():
    doc = {"drilled_pads": [dpad(0.8, 1.4), dpad(3.2, 3.2, plated=False)], "vias": [{"hole_mm": 0.3, "dia_mm": 0.6}]}
    assert board.check_drills(doc) == []


def test_drill_check_flags_a_hole_below_the_jlc_minimum():
    res = board.check_drills({"drilled_pads": [dpad(0.1, 0.6)], "vias": []})
    assert res[0]["id"] == "drill_too_small" and res[0]["refs"] == ["J1"]
    assert "J1-1" in res[0]["message"] and "0.1 mm" in res[0]["message"] and "0.15 mm" in res[0]["message"]
    assert drill_ids({"drilled_pads": [dpad(0.3, 1.0, plated=False)]}) == [("npth_too_small", ["J1"])]
    assert drill_ids({"vias": [{"hole_mm": 0.1, "dia_mm": 0.4, "x_mm": 1, "y_mm": 2}]}) == [("drill_too_small", [])]


def test_drill_check_flags_a_plated_pad_with_no_ring_and_a_thin_ring():
    assert drill_ids({"drilled_pads": [dpad(1.0, 1.0)]}) == [("plated_pad_no_ring", ["J1"])]
    assert drill_ids({"drilled_pads": [dpad(1.0, 0.9)]}) == [("plated_pad_no_ring", ["J1"])]
    res = board.check_drills({"drilled_pads": [dpad(1.0, 1.2)]})                 # ring 0.1 mm
    assert res[0]["id"] == "annular_ring_too_thin" and "0.1 mm" in res[0]["message"] and "0.15 mm" in res[0]["message"]
    assert drill_ids({"drilled_pads": [dpad(1.0, 1.34)]})[0][0] == "annular_ring_thin_2layer"   # 0.17: ok multilayer only
    assert drill_ids({"vias": [{"hole_mm": 0.15, "dia_mm": 0.2}]}) == [("via_too_small", [])]
    assert drill_ids({"vias": [{"hole_mm": 0.3, "dia_mm": 0.38}]}) == [("annular_ring_too_thin", [])]


def test_the_finished_board_has_no_drill_findings():
    res = check_board(FIXTURES / "finished-board.PcbDoc")
    assert not [f for f in res["findings"] if f["id"] in {"drill_too_small", "npth_too_small", "via_too_small",
                "plated_pad_no_ring", "annular_ring_too_thin", "annular_ring_thin_2layer"}]


def reg_doc(dist, ref="U2", pattern="SOT-223", pin_name="VIN"):
    """A cap C2 on +3V3 at `dist` mm from a regulator pin."""
    return decap_doc(cap("C2", 0.0, 0.0, "+3V3", "GND"),
                     ([comp(ref, dist, 0.0, pattern=pattern)],
                      [dict(pad(ref, "2", dist, 0.0, "+3V3"), pin_name=pin_name), pad(ref, "1", dist, 3.0, "GND"), pad(ref, "3", dist, 6.0, "+5V")]))


def decap_msgs(doc, **kw):
    return [f["message"] for f in check_decoupling_caps(doc, **kw) if f["id"] == "decap_distance_excessive"]


def test_regulator_output_cap_at_4_5_mm_is_not_flagged_but_a_vdd_pin_still_is():
    """A43: the 3 mm limit is for IC supply pins; a regulator in/out cap at 4.5 mm needs no warning."""
    assert decap_msgs(reg_doc(4.5)) == []
    vdd = decap_msgs(reg_doc(4.5, ref="U3", pattern="SOT-23-5", pin_name="VDD"))      # a SOT-23-5 op-amp is no regulator at its VDD pin
    assert len(vdd) == 1 and "<= 3 mm" in vdd[0], vdd
    assert len(decap_msgs(reg_doc(4.5), limits={"U2": (3.0, "datasheet p.5")})) == 1       # a cited limit still applies


def test_regulator_input_cap_at_the_connector_is_told_and_names_it():
    """A43: the only cap on the rail sits at J1, 30 mm from the regulator pin: a warning that names J1 and gives no mm limit."""
    j1 = ([comp("J1", 0.0, 0.0, pattern="HDR-1x2")], [pad("J1", "1", 0.0, 0.0, "+3V3"), pad("J1", "2", 0.0, 2.0, "GND")])
    base = reg_doc(30.0)
    doc = decap_doc(cap("C2", 1.0, 0.0, "+3V3", "GND"), j1, (base["components"][1:], base["pads"][2:]))
    found = [f for f in check_decoupling_caps(doc) if f["id"] == "decap_distance_excessive"]
    assert len(found) == 1 and "J1" in found[0]["message"] and "<=" not in found[0]["message"], found


def test_regulator_cap_close_to_the_regulator_is_fine_even_when_nearer_to_another_ic():
    """A43 review: C2 is 1.5 mm from U2 VOUT and 1.0 mm from U5 VDD on the same rail: it sits at the regulator, no finding."""
    doc = decap_doc(cap("C2", 0.0, 0.0, "+3V3", "GND"),
                    ([comp("U2", 1.5, 0.0, pattern="SOT-223")],
                     [dict(pad("U2", "2", 1.5, 0.0, "+3V3"), pin_name="VIN"), pad("U2", "1", 1.5, 3.0, "GND"), pad("U2", "3", 1.5, 6.0, "+5V")]),
                    ([comp("U5", -1.0, 0.0, pattern="SOIC-8")],
                     [dict(pad("U5", "1", -1.0, 0.0, "+3V3"), pin_name="VDD"), pad("U5", "2", -1.0, 3.0, "GND"), pad("U5", "3", -1.0, 6.0, "SIG")]))
    assert not [m for m in decap_msgs(doc) if "U2" in m], decap_msgs(doc)


def test_a_buck_converter_input_cap_at_4_5_mm_is_still_flagged():
    """A43 review: a switcher's input cap closes the hot loop; only a linear regulator / LDO is exempt from the 3 mm limit."""
    def buck(dist):
        return decap_doc(cap("C2", 0.0, 0.0, "+5V", "GND"),
                         ([comp("U2", dist, 0.0, pattern="SOIC-8", lib_ref="TPS5430 buck converter")],
                          [dict(pad("U2", "2", dist, 0.0, "+5V"), pin_name="VIN"), pad("U2", "1", dist, 3.0, "GND"), pad("U2", "3", dist, 6.0, "SW")]))
    msgs = decap_msgs(buck(4.5))
    assert len(msgs) == 1 and "<= 3 mm" in msgs[0], msgs
    assert decap_msgs(buck(1.5)) == []
    ldo = decap_msgs(reg_doc(4.5))                    # the AMS1117 case stays silent
    assert ldo == []
