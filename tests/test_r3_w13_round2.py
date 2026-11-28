"""R3 / W13 round 2: no false pass on the LSE crystal (limit paired by its table, never "all lines"), the frequency comes from the card value, the ambient is the
MAX of a signed range. Shapes follow a real PDF text extract (digits spread out, the value on the lines after the label, a table heading above)."""
import json

import pytest

import part_checks
import store

# The shape of an ST datasheet text extract: Table 37 HSE (value on the label's line), Table 38 LSE (values on the lines after the label, digits spread out).
MCU_TEXT = """Table 37. HSE 4-26 MHz oscillator characteristics(1)
Symbol Parameter Conditions Min Typ Max Unit
Gm_crit_max Maximum critical crystal gm Startup - - 1 mA/V
tSU(HSE) Startup time VDD is stabilized - 2 - ms
Table 38. LSE oscillator characteristics (fLSE = 32.768 kHz) (1)
1. Guaranteed by design, not tested in production.
Symbol Parameter Condi tions Min Typ Max Unit
RF Feedback resistor - - 18.4 - M M-NM-)
IDD LSE current consumption
Low-power mode
(default) --1
µA
High-drive mode - - 3
Gm_crit_max Maximum critical crystal g m
Startup, low-power
mode -- 0 . 5 6
µA/V
Startup, high-drive
mode -- 1 . 5 0
µA/V
tSU(LSE)
"""


def _src(p, name, text):
    d = store.pdir(p) / "sources"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.pdf.txt").write_text(text, encoding="utf-8")


def _mcu(p, text=MCU_TEXT, mpn="SYN-MCU"):
    _src(p, mpn, text)
    store.propose_bom(p, "U2", {"mpn": mpn, "value": mpn, "refs": ["U2"], "role": "MCU", "datasheet": f"{mpn}.pdf"}, new=True)
    store.decide(p, store.proposals(p)[-1]["id"], "approved")


def _xtal(p, ds, value, role, mpn="SYN-X", ref="Y1"):
    _src(p, mpn, ds)
    return store.propose_bom(p, ref, {"mpn": mpn, "value": value, "refs": [ref], "role": role, "datasheet": f"{mpn}.pdf"}, reason=role, new=True)["checks"]


def test_the_spread_out_lse_limit_is_read_and_paired():
    lim = part_checks._gm_limits(MCU_TEXT)
    assert ("HSE", 1e-3) in [(o, round(v, 9)) for o, v, _ in lim]
    lse = sorted(round(v * 1e6, 2) for o, v, _ in lim if o == "LSE")
    assert lse == [0.56, 1.5]


def test_the_27_11_lse_crystal_fails_against_the_lse_limit_not_the_hse_one(empty):
    _mcu(empty)
    ck = _xtal(empty, "SYN-LSE 32.768 kHz tuning fork\nESR max 90 kOhm\nShunt capacitance C0 1.4 pF\nLoad capacitance CL 12.5 pF\n",
               "32.768kHz 12.5pF", "LSE crystal (RTC)")
    assert ck["flags"] and "2.95 uA/V" in ck["flags"][0] and "1.5 uA/V" in ck["flags"][0], ck


@pytest.mark.parametrize("esr_k,expect_flag", [(90, True), (70, True), (40, False), (30, False)])
def test_lse_passing_twins_show_no_number(empty, esr_k, expect_flag):
    _mcu(empty)
    ck = _xtal(empty, f"SYN-LSE 32.768 kHz\nESR max {esr_k} kOhm\nC0 1.4 pF\nCL 12.5 pF\n", "32.768kHz 12.5pF", "LSE crystal for the RTC")
    assert bool(ck["flags"]) is expect_flag, ck
    if not expect_flag:
        assert ck["checked"] == ["crystal start-up"] and not ck["not_determined"]
        assert "A/V" not in json.dumps(ck)


def test_an_oscillator_that_cannot_be_paired_is_not_determined_never_taken_from_all_lines(empty):
    _mcu(empty, "Table 33\nGmcritmax Maximum critical crystal gm Startup 1 mA/V\nTable 38\nGmcritmax Maximum critical crystal gm 1.5 uA/V\n")
    ck = _xtal(empty, "SC-32S 32.768 kHz\nESR 70 kOhm\nC0 1.0 pF\nCL 6 pF\n", "32.768kHz 6pF", "LSE crystal for the RTC")
    assert not ck["flags"] and ck["not_determined"] and "LSE" in ck["not_determined"][0], ck


def test_an_hse_crystal_is_still_judged_against_the_hse_limit(empty):
    _mcu(empty)
    ck = _xtal(empty, "SYN-HSE 25 MHz\nESR max 80 Ohm\nShunt capacitance C0 3 pF\nLoad capacitance CL 20 pF\n", "25MHz 20pF", "HSE crystal for U2")
    assert ck["flags"] and "mA/V" in ck["flags"][0], ck          # 4 x 80 x (2 pi 25e6)^2 x (23 pF)^2 = 4.18 mA/V > 1


def test_the_frequency_comes_from_the_card_value_not_a_datasheet_range(empty):
    _mcu(empty)
    ck = _xtal(empty, "S3225 series\nFrequency range 8 MHz to 50 MHz\nESR max 80 Ohm\nShunt capacitance C0 3 pF\nLoad capacitance CL 20 pF\n", "25MHz 20pF", "HSE crystal")
    assert ck["flags"], ck


def test_a_datasheet_with_two_frequencies_and_no_card_value_is_not_determined(empty):
    _mcu(empty)
    ck = _xtal(empty, "S3225 series\nFrequency range 8 MHz to 50 MHz\nESR max 80 Ohm\nC0 3 pF\nCL 20 pF\n", "20pF", "HSE crystal")
    assert not ck["flags"] and ck["not_determined"] and "frequency" in ck["not_determined"][0], ck


def _reg(p, idea_text, role="3.3 V LDO", reason="3.3 V LDO from 5 V, load 400 mA"):
    (store.pdir(p) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": [{"topic": "Environment", "text": idea_text, "by": "student", "status": "confirmed"}],
                                                          "blocks": [], "links": [], "confirmed": True}), encoding="utf-8")
    _src(p, "SYN-LDO", "SYN-LDO low dropout regulator\nThermal resistance junction-to-ambient RthJA 120 C/W\nTJ max 125 C\n")
    return store.propose_bom(p, "U5", {"mpn": "SYN-LDO", "value": "SYN-LDO", "refs": ["U5"], "role": role, "datasheet": "SYN-LDO.pdf"}, reason=reason, new=True)["checks"]


# Pd = 1.7 V x 0.4 A = 0.68 W; x 120 = 81.6 C rise. Tamb 50 -> 131.6 C > 125 flag. Tamb 20 -> 101.6 C pass.
@pytest.mark.parametrize("idea", ["Operating temperature -20 to 50 C", "Operating range 0 to 50 C ambient", "Ambient: 5 C to 50 C", "Works outdoors, 50 C max ambient",
                                  "Temperature range: -10 C ... +50 C", "Operating temperature: −10 °C to +50 °C"])
def test_the_ambient_is_the_max_of_a_signed_range(empty, idea):
    ck = _reg(empty, idea)
    assert ck["flags"] and "Tamb_max 50 C" in ck["flags"][0], (idea, ck)


@pytest.mark.parametrize("idea", ["Operating temperature -20 to 25 C", "Ambient 0 to 20 C", "Indoor, 20 C"])
def test_a_cool_ambient_passes_without_a_number(empty, idea):
    ck = _reg(empty, idea)
    assert not ck["flags"] and ck["checked"] == ["regulator thermal"] and "Tj" not in json.dumps(ck), (idea, ck)


@pytest.mark.parametrize("idea", ["Works in a warm greenhouse", "Board in a hot enclosure", "Storage temperature -40 to 85 C"])
def test_an_ambient_that_cannot_be_read_is_not_determined(empty, idea):
    ck = _reg(empty, idea)
    assert not ck["flags"] and ck["not_determined"] and "Tamb_max" in ck["not_determined"][0], (idea, ck)
