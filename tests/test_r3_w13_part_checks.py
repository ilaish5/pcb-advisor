"""R3 / W13: a BOM card for a crystal or a linear regulator carries the datasheet-mandated check; a failing part is flagged with the numbers,
a passing twin is not, and an input that cannot be read is said to be "not determined" (never a pass)."""
import json
import math

import pytest

import store


def _src(project, name, text):
    d = store.pdir(project) / "sources"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.pdf.txt").write_text(text, encoding="utf-8")


def _mcu(project, unit="mA/V", limit=1.0, mpn="SYN-MCU-A1", ref="U2", name="Gmcritmax", osc="HSE"):
    _src(project, mpn, f"Table 33. {osc} oscillator characteristics\n{name}  Maximum critical crystal gm  Startup  -  -  {limit:g}  {unit}\n")
    store.propose_bom(project, ref, {"mpn": mpn, "value": mpn, "refs": [ref], "role": "MCU", "datasheet": f"{mpn}.pdf"}, new=True)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


def _xtal(project, f_hz, esr, c0, cl, mpn="SYN-XTAL-1", ref="Y1", mcu="U2", osc="HSE"):
    _src(project, mpn, f"{mpn} crystal unit\nNominal frequency {f_hz / 1e6:g} MHz\nEquivalent series resistance ESR max {esr:.0f} Ohm\n"
                       f"Shunt capacitance C0 {c0 * 1e12:.2f} pF\nLoad capacitance CL {cl * 1e12:.0f} pF\n")
    return store.propose_bom(project, ref, {"mpn": mpn, "value": f"{f_hz / 1e6:g} MHz {cl * 1e12:.0f} pF", "refs": [ref], "role": f"{osc} crystal for {mcu}",
                                             "datasheet": f"{mpn}.pdf"}, reason=f"{osc} crystal for the MCU", new=True)


def _esr_for(gm, f, c0, cl):
    return gm / (4 * (2 * math.pi * f) ** 2 * (c0 + cl) ** 2)


@pytest.mark.parametrize("unit,limit,scale", [("mA/V", 1.0, 1e3), ("mA/V", 0.5, 1e3), ("uA/V", 500, 1e6), ("µA/V", 25, 1e6)])
@pytest.mark.parametrize("f,c0,cl,k", [(8e6, 3e-12, 10e-12, 1.5), (25e6, 5e-12, 8e-12, 2.2), (16e6, 2e-12, 18e-12, 1.3)])
def test_a_crystal_above_the_mcu_gm_limit_is_flagged_with_the_number_and_the_twin_is_not(empty, unit, limit, scale, f, c0, cl, k):
    _mcu(empty, unit, limit)
    lim = limit / scale
    gm = lim * k
    esr = _esr_for(gm, f, c0, cl)
    esr_r = round(esr)                                           # the datasheet shows ESR whole; the check uses what the datasheet says
    gm_shown = 4 * esr_r * (2 * math.pi * f) ** 2 * (c0 + cl) ** 2
    rec = _xtal(empty, f, esr_r, c0, cl)
    flags = rec["checks"]["flags"]
    assert len(flags) == 1 and f"{gm_shown * 1e3:.3g} mA/V" in flags[0] and "gm_crit" in flags[0]
    store.decide(empty, rec["id"], "approved")                   # a flag never blocks the card
    twin = _xtal(empty, f, round(_esr_for(lim * 0.5, f, c0, cl)), c0, cl, mpn="SYN-XTAL-2", ref="Y2")
    assert not twin["checks"]["flags"] and twin["checks"]["checked"] == ["crystal start-up"]
    assert "gm" not in json.dumps(twin["checks"]) and not any(ch.isdigit() for ch in json.dumps(twin["checks"]))


def test_a_crystal_whose_esr_cannot_be_read_is_not_determined_not_passed(empty):
    _mcu(empty)
    _src(empty, "SYN-XTAL-9", "SYN-XTAL-9 crystal unit\nNominal frequency 8 MHz\nLoad capacitance CL 10 pF\n")
    rec = store.propose_bom(empty, "Y1", {"mpn": "SYN-XTAL-9", "value": "8 MHz 10 pF", "refs": ["Y1"], "role": "HSE crystal for U2", "datasheet": "SYN-XTAL-9.pdf"}, new=True)
    assert not rec["checks"]["flags"] and not rec["checks"]["checked"]
    assert "not determined" in rec["checks"]["not_determined"][0] and "ESR" in rec["checks"]["not_determined"][0]


def test_no_mcu_gm_table_is_not_determined(empty):
    rec = _xtal(empty, 8e6, 50, 3e-12, 10e-12)
    assert "not determined" in rec["checks"]["not_determined"][0] and "MCU datasheet" in rec["checks"]["not_determined"][0]


def _ldo(project, tj_max=125.0, theta=250.0, vout=3.3, mpn="SYN-LDO-SOT23"):
    _src(project, mpn, f"{mpn} low-dropout regulator, SOT-23-5\nOutput voltage {vout} V\nThermal resistance junction-to-ambient RthJA {theta:.0f} C/W\n"
                       f"Maximum junction temperature TJ max {tj_max:.0f} C\n")


def _idea(project, tamb=None, items=()):
    agreed = [{"topic": "Environment", "text": f"Ambient temperature up to {tamb} C", "by": "student", "status": "confirmed"}] if tamb is not None else []
    agreed += [{"topic": "Power", "text": t, "by": "student", "status": "confirmed"} for t in items]
    store.write_json(project, "idea.json", {"goal": "x", "agreed": agreed, "blocks": [], "links": [], "confirmed": True}) if hasattr(store, "write_json") else \
        (store.pdir(project) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": agreed, "blocks": [], "links": [], "confirmed": True}), encoding="utf-8")


@pytest.mark.parametrize("theta,tamb,vin,vout,k", [(250, 55, 5.0, 3.3, 1.5), (60, 40, 12.0, 5.0, 1.8), (180, 70, 5.0, 1.8, 1.3), (90, 50, 9.0, 3.3, 2.0), (350, 60, 5.0, 3.3, 1.25)])
def test_a_regulator_that_runs_too_hot_is_flagged_with_tj_and_the_twin_is_not(empty, theta, tamb, vin, vout, k):
    _ldo(empty, 125, theta, vout)
    _idea(empty, tamb)
    iout = round(((125 - tamb) / theta / (vin - vout)) * k, 3)
    tj = tamb + (vin - vout) * iout * theta
    rec = store.propose_bom(empty, "U3", {"mpn": "SYN-LDO-SOT23", "value": f"{vout} V LDO", "refs": ["U3"],
                                          "role": f"{vout} V regulator from {vin:g} V USB, load {iout:g} A", "datasheet": "SYN-LDO-SOT23.pdf"}, reason="regulator", new=True)
    fl = rec["checks"]["flags"]
    assert len(fl) == 1 and f"Tj {tj:.0f} C" in fl[0] and "junction" in fl[0]
    iok = round(((125 - tamb) / theta / (vin - vout)) * 0.4, 3)
    twin = store.propose_bom(empty, "U4", {"mpn": "SYN-LDO-SOT23", "value": f"{vout} V LDO", "refs": ["U4"],
                                           "role": f"{vout} V regulator from {vin:g} V USB, load {iok:g} A", "datasheet": "SYN-LDO-SOT23.pdf"}, reason="regulator", new=True)
    assert not twin["checks"]["flags"] and twin["checks"]["checked"] == ["regulator thermal"]


def test_the_load_may_come_from_the_idea_and_a_missing_ambient_is_not_checked(empty):
    _ldo(empty)
    _idea(empty, None, ["The 3.3 V rail draws up to 0.9 A"])
    card = {"mpn": "SYN-LDO-SOT23", "value": "3.3 V LDO", "refs": ["U3"], "role": "3.3 V regulator from 5 V USB", "datasheet": "SYN-LDO-SOT23.pdf"}
    rec = store.propose_bom(empty, "U3", card, new=True)
    nd = rec["checks"]["not_determined"][0]
    assert "Tj" in nd and "Tamb_max" in nd and "load current" not in nd and not rec["checks"]["flags"]
    _idea(empty, 55, ["The 3.3 V rail draws up to 0.9 A"])
    rec2 = store.propose_bom(empty, "U5", {**card, "refs": ["U5"]}, new=True)
    assert len(rec2["checks"]["flags"]) == 1                      # 55 + 1.7 * 0.9 * 250 = 437 C


def test_a_switching_regulator_and_a_plain_resistor_get_no_check(empty):
    _src(empty, "SYN-BUCK", "SYN-BUCK buck converter inductor\nRthJA 40 C/W\nTJ max 125 C\n")
    rec = store.propose_bom(empty, "U3", {"mpn": "SYN-BUCK", "value": "3.3 V buck", "refs": ["U3"], "role": "3.3 V DC-DC regulator, load 2 A", "datasheet": "SYN-BUCK.pdf"}, new=True)
    assert "checks" not in rec
    assert "checks" not in store.propose_bom(empty, "R1", {"value": "10k", "refs": ["R1"], "role": "pull-up"}, new=True)
