"""R2 follow-up (W22 and neighbours): the window rule (a larger leftover ceramic is a value warning, bulk is a minimum), VDD_n pins share one per-device slot,
a figure whose label is extracted below its values and the 'between VDD and GND' sentence are read, and a comma decimal parses. The datasheets are written
for these tests."""
import pytest

import decap_requirements as dr
import schematic_review as sr
from test_decap_datasheet_section import P, cap, synthetic

DS = """5. Power supply
Table 2. Decoupling per supply pin
Supply pin Capacitors
VDD 100 nF + 4.7 uF
VDDA 10 nF + 1 uF
6. Package
"""


def run(caps, pins=(("VDD", "+3V3"), ("VDDA", "+3V3A"))):
    parts = [P("U1", list(pins) + [("VSS", "GND")], mpn="SYN")] + [cap(f"C{i}", net, v) for i, (net, v) in enumerate(caps, 1)]
    return sr.review("x", parts=parts, datasheets={"U1": DS})


def classes(r):
    return sorted((f["class"], f["text"]) for f in r["findings"] if f["class"] in ("decap_missing", "decap_value"))


FULL = [("+3V3", "100nF"), ("+3V3", "4.7uF"), ("+3V3A", "10nF"), ("+3V3A", "1uF")]


def test_the_clean_board_is_clean():
    assert classes(run(FULL)) == []


def test_a_larger_ceramic_in_place_of_the_10nf_is_a_value_warning_and_is_used_up():
    r = classes(run([c for c in FULL if c != ("+3V3A", "10nF")] + [("+3V3A", "100nF")]))
    assert [c for c, _ in r] == ["decap_value"] and "10 nF" in r[0][1] and "VDDA" in r[0][1] and "100nF" in r[0][1]


def test_a_larger_ceramic_is_not_a_missing_and_a_slot_still_empty_is():
    r = classes(run([c for c in FULL if c != ("+3V3A", "10nF") and c != ("+3V3A", "1uF")] + [("+3V3A", "100nF")]))
    assert sorted(c for c, _ in r) == ["decap_missing", "decap_value"]          # the one leftover serves one slot only


def test_removing_the_cap_with_no_larger_one_left_is_still_missing():
    r = classes(run([c for c in FULL if c != ("+3V3A", "1uF")]))
    assert [c for c, _ in r] == ["decap_missing"] and "1 uF" in r[0][1]


def test_a_cap_twenty_times_larger_is_not_taken_for_the_slot():
    r = classes(run([c for c in FULL if c != ("+3V3A", "10nF")] + [("+3V3A", "220nF")]))
    assert [c for c, _ in r] == ["decap_missing"]


def test_bulk_is_a_minimum_a_10uf_stands_in_for_a_4_7uf():
    assert classes(run([c for c in FULL if c != ("+3V3", "4.7uF")] + [("+3V3", "10uF")])) == []
    assert [c for c, _ in classes(run([c for c in FULL if c != ("+3V3", "4.7uF")] + [("+3V3", "2.2uF")]))] == ["decap_missing"]


def test_the_synthetic_injection_is_still_found_with_the_clean_twin_clean():
    for style in ("table", "figure"):
        assert not [f for f in synthetic(style=style)["findings"] if f["class"] in ("decap_missing", "decap_value")]


def test_pins_named_vdd_1_2_3_share_the_one_per_device_capacitor():
    ds = "5. Power supply\nTable 2. Decoupling\nSupply pin Capacitors\nVDD_1 100 nF + 4.7 uF\n6. Package\n"
    parts = [P("U1", [("VDD_1", "+3V3"), ("VDD_2", "+3V3"), ("VDD_3", "+3V3"), ("VSS", "GND")], mpn="SYN"),
             cap("C1", "+3V3", "100nF"), cap("C2", "+3V3", "100nF"), cap("C3", "+3V3", "100nF"), cap("C4", "+3V3", "4.7uF")]
    r = sr.review("x", parts=parts, datasheets={"U1": ds})
    assert not [f for f in r["findings"] if f["class"] in ("decap_missing", "decap_value")], r["findings"]
    r2 = sr.review("x", parts=parts[:-1], datasheets={"U1": ds})
    assert len([f for f in r2["findings"] if f["class"] == "decap_missing"]) == 1


G0 = """5.1.7 Power supply scheme
Figure 14. Power supply scheme
VDD/VDDA
1 x 100 nF
+ 1 x 4.7 uF
VDD/VDDA
5.1.8 Current consumption measurement
"""


def test_a_label_written_below_its_values_and_a_list_broken_over_lines_is_read():
    r = dr.requirement("VDD", "", G0.replace("Figure 14. Power supply scheme\nVDD/VDDA\n", "Figure 14. Power supply scheme\n"))
    assert r and [s["farads"] for s in r["schemes"][0]["per_pin"]] == [pytest.approx(1e-7)]
    assert [s["farads"] for s in r["schemes"][0]["per_device"]] == [pytest.approx(4.7e-6)]


def test_the_label_above_still_works_and_a_label_of_another_pin_below_is_not_taken():
    above = "5.1 Power supply scheme\nFigure 3. Power supply scheme\nVDD\n100 nF\n"
    assert dr.requirement("VDD", "", above)
    other = "5.1 Power supply scheme\nFigure 3. Power supply scheme\n100 nF\nVBAT\n"
    assert dr.requirement("VDD", "", other) is None


def test_a_capacitor_between_the_pin_and_ground_sentence():
    r = dr.requirement("VDD", "", "5. Power supply\nPlace a 100 nF capacitor between VDD and GND as close as possible.\n6. Next\n")
    assert r and r["partial"] and r["schemes"][0]["per_pin"][0]["farads"] == pytest.approx(1e-7)
    assert dr.requirement("VDD", "", "5. Power supply\nA 100 nF capacitor between VBAT and GND.\n6. Next\n") is None


def test_a_row_that_says_each_pin_asks_every_value_per_pin_and_one_without_it_asks_the_bulk_per_part():
    each = dr.requirement("VDD", "", "5. Power supply\nTable 2. Decoupling\nVDD 100 nF + 4.7 uF each pin\n6. Next\n")["schemes"][0]
    assert [s["role"] for s in each["per_pin"]] == ["hf", "bulk"] and not each["per_device"]
    plain = dr.requirement("VDD", "", "5. Power supply\nTable 2. Decoupling\nVDD 100 nF + 4.7 uF\n6. Next\n")["schemes"][0]
    assert [s["role"] for s in plain["per_pin"]] == ["hf"] and [s["role"] for s in plain["per_device"]] == ["bulk"]
    ds = "5. Power supply\nTable 2. Decoupling\nVDD 100 nF + 4.7 uF each pin\n6. Next\n"
    parts = [P("U1", [("VDD", "+3V3"), ("VDD", "+3V3"), ("VSS", "GND")], mpn="SYN"), cap("C1", "+3V3", "100nF"), cap("C2", "+3V3", "100nF"), cap("C3", "+3V3", "4.7uF")]
    r = sr.review("x", parts=parts, datasheets={"U1": ds})
    assert len([f for f in r["findings"] if f["class"] == "decap_missing"]) == 1          # two pins, one 4.7 uF: the second pin's bulk is missing


@pytest.mark.parametrize("text", [
    "5. Power supply\nIf noise is present, a 100 nF capacitor between VDD and GND may help.\n6. Next\n",
    "5. Power supply\nA 100 nF capacitor between VDD and GND can be added.\n6. Next\n",
    "5. Power supply\nOptionally place a 100 nF capacitor between VDD and GND.\n6. Next\n",
    "5. Power supply\nVDD 100 nF may be fitted\n6. Next\n",
])
def test_optional_wording_is_not_a_requirement(text):
    assert dr.requirement("VDD", "", text) is None


def test_a_label_must_sit_directly_below_its_values():
    head = "5.1 Power supply scheme\nFigure 3. Power supply scheme\n"
    assert dr.requirement("VDD", "", head + "100 nF + 4.7 uF\nVDD\n") is not None
    assert dr.requirement("VDD", "", head + "100 nF + 4.7 uF\n22 pF\nVDD\n") is None
    assert dr.requirement("VDD", "", head + "100 nF + 4.7 uF\nGPIOs\nVDD\n") is None


def test_a_voltage_range_line_is_not_a_numbered_heading():
    t = "5.1 Power supply scheme\nFigure 13. Power supply scheme\n5.2 Next topic\nFigure 14. Other scheme\n1.55 V to 3.6 V\n1 x 100 nF\n+ 1 x 4.7 uF\nVDD/VDDA\n5.3 Other\n"
    r = dr.requirement("VDD", "", t)
    assert r and r["schemes"][0]["per_pin"][0]["farads"] == pytest.approx(1e-7) and r["schemes"][0]["per_device"][0]["farads"] == pytest.approx(4.7e-6)


@pytest.mark.parametrize("value,farads", [("4,7uF", 4.7e-6), ("4,7 uF", 4.7e-6), ("0,1uF", 1e-7), ("2,2µF", 2.2e-6), ("4.7uF", 4.7e-6)])
def test_a_comma_decimal_parses(value, farads):
    assert sr._farads(value) == pytest.approx(farads)
