"""A8 (stream 6b): claims of the paused 27/11 E2E run, run on the current code.
(a) a vertical pin header (J3) is no edge connector; (d) one part on two BOM lines (C10, C11) is one line of the JLC BOM."""


from altium import layout
from skills import export_bom
import store

J3_FP = "HDR-SMD_10P-P1.27-V-M-R2-C5-LS5.5_1"


# ---- (d) one part, one JLC BOM line
def _jlc_rows(monkeypatch, lines):
    monkeypatch.setattr(store, "bom", lambda project, write=True: lines)
    monkeypatch.setattr(export_bom, "sheet_refs", lambda project: None)
    monkeypatch.setattr(export_bom, "lcsc_code", lambda project, key, line=None: (line or {}).get("lcsc") or "")
    return export_bom.table("x", "jlc")["rows"]


def _line(key, refs, value="4.7uF", package="0603", lcsc="C19666", role=""):
    return {"key": key, "refs": refs, "value": value, "package": package, "lcsc": lcsc, "role": role, "qty": len(refs)}


def test_d_same_part_on_two_lines_is_one_jlc_line(monkeypatch):
    rows = _jlc_rows(monkeypatch, [_line("C10", ["C10"], role="VCAP1 capacitor"), _line("C11", ["C11"], role="MCU 3V3 bulk"),
                                   _line("C12", ["C12"], value="100nF", lcsc="C14663")])
    assert rows[1:] == [["4.7uF", "C10, C11", "0603", "C19666"], ["100nF", "C12", "0603", "C14663"]]


def test_d_different_value_footprint_or_missing_code_are_not_merged(monkeypatch):
    rows = _jlc_rows(monkeypatch, [_line("A", ["C1"]), _line("B", ["C2"], package="0805"), _line("C", ["C3"], value="10uF"),
                                   _line("D", ["C4"], lcsc=""), _line("E", ["C5"], lcsc="")])
    assert [r[1] for r in rows[1:]] == ["C1", "C2", "C3", "C4", "C5"]


# ---- (a) a vertical header is placed like any part, not flush on an edge
def _fp(name, pads):
    # pad coordinates in mil, like read_pcblib
    return {"name": name, "pads": [{"name": str(i + 1), "x": x / layout.MIL, "y": y / layout.MIL, "sx": 40.0, "sy": 40.0, "rot": 0, "layer": 1}
                                   for i, (x, y) in enumerate(pads)]}


def test_a_is_vertical_header_names():
    assert layout.is_vertical_header({"name": J3_FP}, {"ref": "J3", "value": "2x5 1.27mm header"})
    assert not layout.is_vertical_header({"name": "HDR-SMD_10P-P1.27-H-M-R2"}, {"ref": "J3", "value": "header right angle"})
    assert not layout.is_vertical_header({"name": "HDR_1x2_RA_V"}, {"ref": "J4"})
    assert not layout.is_vertical_header({"name": "USB-C_SMD-TYPE-C-31-M-12_1"}, {"ref": "J1", "value": "USB-C receptacle"})
    assert not layout.is_vertical_header({"name": "KF128-2P_V"}, {"ref": "J5", "value": "screw terminal"})


def test_a_small_board_vertical_header_is_not_put_on_the_edge():
    fps = {"HDR_1x4_V": _fp("HDR_1x4_V", [(0, 0), (0, 2.54), (0, 5.08), (0, 7.62)]), "R0603": _fp("R0603", [(-0.8, 0), (0.8, 0)])}
    parts = [{"ref": "J3", "footprint": "HDR_1x4_V", "pins": [{"num": "1", "net": "A"}, {"num": "2", "net": "B"}]},
             {"ref": "R1", "footprint": "R0603", "pins": [{"num": "1", "net": "A"}, {"num": "2", "net": "B"}]}]
    plan = layout.plan_placement(parts, fps, [0, 0, 40, 30])
    assert not plan["errors"]
    j3 = next(p for p in plan["places"] if p["ref"] == "J3")
    assert 5 < j3["x"] < 35 and 5 < j3["y"] < 25, j3                   # on the edge it sat at x or y within 1-2 mm of the outline
    assert not [w for w in plan["warnings"] if "J3" in w and "opens" in w]


def test_a_explicit_edge_request_still_wins():
    fps = {"HDR_1x4_V": _fp("HDR_1x4_V", [(0, 0), (0, 2.54), (0, 5.08), (0, 7.62)])}
    parts = [{"ref": "J3", "footprint": "HDR_1x4_V", "pins": [{"num": "1", "net": "A"}]}]
    plan = layout.plan_placement(parts, fps, [0, 0, 40, 30], rules={"edge": {"J3": "L"}})
    j3 = plan["places"][0]
    assert j3["x"] < 8, j3


def test_a_library_description_alone_does_not_make_a_header():
    assert not layout.is_vertical_header({"name": "TO-220AB", "description": "TO, Thru-Hole, Vertical, Heatsink Mounted; Pitch 2.54 mm"}, {"ref": "J9"})
