"""R3 / W24: the constrained distances (decoupling cap to its supply pin, crystal to its MCU pins) are measured on the placed board as typed records, and a
re-placement that makes one worse names that record (27/11: the 2nd placement was worse for C13, C19, C22 and replaced the 1st silently)."""
import re

import pytest

from altium import layout
from test_altium_layout_decap_xtal import mcu, part


def _doc(c1_x, c2_x, y_x=None):
    pads = [{"ref": "U1", "name": "1", "x_mm": 10.0, "y_mm": 10.0}, {"ref": "U1", "name": "6", "x_mm": 20.0, "y_mm": 10.0},
            {"ref": "U1", "name": "14", "x_mm": 10.0, "y_mm": 20.0}, {"ref": "U1", "name": "15", "x_mm": 12.0, "y_mm": 20.0},
            {"ref": "C1", "name": "1", "x_mm": c1_x, "y_mm": 10.0}, {"ref": "C1", "name": "2", "x_mm": c1_x + 1.0, "y_mm": 10.0},
            {"ref": "C2", "name": "1", "x_mm": c2_x, "y_mm": 10.0}, {"ref": "C2", "name": "2", "x_mm": c2_x + 1.0, "y_mm": 10.0}]
    if y_x is not None:
        pads += [{"ref": "Y1", "name": "1", "x_mm": y_x, "y_mm": 20.0}, {"ref": "Y1", "name": "2", "x_mm": y_x + 2.0, "y_mm": 20.0}]
    return {"pads": pads}


def _parts():
    return [mcu("+3V3", ("OSC_IN", "OSC_OUT")), part("C1", "C0402", ["+3V3", "GND"], value="100nF"), part("C2", "C0402", ["+3V3", "GND"], value="100nF"),
            part("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz")]


def test_records_are_measured_for_each_decap_and_crystal():
    rec = layout.constraint_records(_doc(11.5, 24.0, 6.0), _parts())
    assert rec["C1"]["kind"] == "decap" and rec["C1"]["ic"] == "U1" and rec["C1"]["mm"] > 0
    assert rec["C2"]["kind"] == "decap" and rec["C2"]["mm"] > rec["C1"]["mm"]
    assert "U1" not in rec


def test_a_part_with_no_pad_position_is_left_out_not_guessed():
    doc = _doc(11.5, 24.0)
    doc["pads"] = [p for p in doc["pads"] if p["ref"] != "C2"]
    assert "C2" not in layout.constraint_records(doc, _parts())


@pytest.mark.parametrize("old,new,named", [(1.5, 6.0, True), (2.0, 2.3, False), (3.0, 3.6, True), (5.0, 2.0, False), (2.0, 2.0, False)])
def test_a_re_placement_that_is_worse_names_the_record(old, new, named):
    prev = {"C13": {"kind": "decap", "mm": old, "ic": "U1", "pin": "22"}, "C5": {"kind": "decap", "mm": 1.0, "ic": "U1", "pin": "3"}}
    cur = {"C13": {"kind": "decap", "mm": new, "ic": "U1", "pin": "22"}, "C5": {"kind": "decap", "mm": 1.0, "ic": "U1", "pin": "3"},
           "C9": {"kind": "decap", "mm": 9.0, "ic": "U1", "pin": "4"}}
    out = layout.regression_warnings(prev, cur)
    assert bool([w for w in out if w.startswith("C13 is ")]) is named
    assert not [w for w in out if w.startswith(("C5", "C9"))]
    if named:
        assert f"{new:.1f} mm from U1 pin 22" in out[0] and f"{old:.1f} mm" in out[0]


def _rename(doc, old, new):
    return {"pads": [dict(p, ref=new) if p["ref"] == old else p for p in doc["pads"]]}


@pytest.mark.parametrize("xref", ["Y1", "X1", "X2", "Y3"])
def test_x_designated_crystals_are_recorded(xref):
    parts = [dict(p, ref=xref) if p["ref"] == "Y1" else p for p in _parts()]
    rec = layout.constraint_records(_rename(_doc(11.5, 24.0, 6.0), "Y1", xref), parts)
    assert rec[xref]["kind"] == "crystal" and rec[xref]["mm"] > 0


@pytest.mark.parametrize("cref", ["CB1", "CB12"])
def test_a_cb_bypass_cap_with_a_capacitance_value_is_recorded(cref):
    parts = [dict(p, ref=cref) if p["ref"] == "C1" else p for p in _parts()]
    rec = layout.constraint_records(_rename(_doc(11.5, 24.0), "C1", cref), parts)
    assert rec[cref]["kind"] == "decap"


def test_a_two_pin_con_part_between_a_rail_and_ground_is_not_a_cap():
    parts = [dict(p, ref="CON1", value="DC jack") if p["ref"] == "C1" else p for p in _parts()]
    assert "CON1" not in layout.constraint_records(_rename(_doc(11.5, 24.0), "C1", "CON1"), parts)


def test_the_warning_has_the_form_the_place_flags_are_read_in():
    w = layout.regression_warnings({"C10": {"mm": 2.0, "ic": "U1", "pin": "22"}}, {"C10": {"mm": 15.7, "ic": "U1", "pin": "22"}})[0]
    assert re.match(r"^[A-Z]+\d+ is [\d.]+ mm from [A-Z]+\d+ pin \w+", w)
