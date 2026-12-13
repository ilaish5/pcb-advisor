"""Spec phase 3 placement rules (scripts/altium/layout.py): decoupling caps within 3 mm of their own supply pin, crystal next to the
MCU oscillator pins with its load caps. Pure Python, offline (plan_placement)."""
import math

from pytest import approx

import store
from altium import layout

MIL = 0.0254


def fp(name, pads):
    return {"name": name, "pads": [{"name": n, "x": x / MIL, "y": y / MIL, "xsize": w / MIL, "ysize": h / MIL, "layer": 1}
                                   for n, x, y, w, h in pads]}


# 16-pin MCU, 4 pins a side on a 9 mm square: 1-4 bottom, 5-8 right, 9-12 top, 13-16 left
_MCU_PADS = ([(str(1 + i), -2.25 + 1.5 * i, -4.5, 0.4, 1.0) for i in range(4)] + [(str(5 + i), 4.5, -2.25 + 1.5 * i, 1.0, 0.4) for i in range(4)] +
             [(str(9 + i), 2.25 - 1.5 * i, 4.5, 0.4, 1.0) for i in range(4)] + [(str(13 + i), -4.5, 2.25 - 1.5 * i, 1.0, 0.4) for i in range(4)])
FPS = {"MCU": fp("MCU", _MCU_PADS),
       "C0402": fp("C0402", [("1", -0.5, 0, 0.6, 0.6), ("2", 0.5, 0, 0.6, 0.6)]),
       "XTAL": fp("XTAL", [("1", -1.1, 0, 1.4, 1.9), ("2", 1.1, 0, 1.4, 1.9)]),
       "WALL": fp("WALL", [("1", -10, -10, 1, 1), ("2", 10, 10, 1, 1)])}
OUT = [0, 0, 60, 40]
VDD_PINS = {"1", "6", "11", "16"}


def part(ref, footprint, nets, names=None, value=None):
    p = {"ref": ref, "footprint": footprint,
         "pins": [{"num": str(i + 1), "net": n, **({"name": names[i]} if names else {})} for i, n in enumerate(nets)]}
    if value:
        p["value"] = value
    return p


def mcu(vdd_net="+3V3", osc=None):
    nets, names = [], []
    for i in range(1, 17):
        if str(i) in VDD_PINS:
            nets.append(vdd_net), names.append("VDD")
        elif i in (4, 8, 12, 13):
            nets.append("GND"), names.append("VSS")
        elif osc and i == 14:
            nets.append(osc[0]), names.append("PH0-OSC_IN")
        elif osc and i == 15:
            nets.append(osc[1]), names.append("PH1-OSC_OUT")
        else:
            nets.append(f"IO{i}"), names.append(f"PA{i}")
    return part("U1", "MCU", nets, names)


def at_of(plan):
    return {p["ref"]: p for p in plan["places"]}


def pad_xy(plan, parts, ref, pad):
    p = at_of(plan)[ref]
    fpd = FPS[next(q for q in parts if q["ref"] == ref)["footprint"]]
    q = next(q for q in fpd["pads"] if q["name"] == pad)
    rx, ry = layout.rot_point(q["x"] * MIL, q["y"] * MIL, p["rot"])
    return p["x"] + rx, p["y"] + ry


def d(plan, parts, a, pa, b, pb):
    (ax, ay), (bx, by) = pad_xy(plan, parts, a, pa), pad_xy(plan, parts, b, pb)
    return math.hypot(ax - bx, ay - by)


def test_value_and_pin_name_parsing():
    assert layout.cap_farads("100nF") == approx(100e-9) and layout.cap_farads("0.1uF") == approx(100e-9)
    assert layout.cap_farads("4.7 µF 16V") == approx(4.7e-6)
    assert layout.cap_farads("10u") == approx(10e-6) and layout.cap_farads("10") is None and layout.cap_farads("10 mm") is None
    assert all(layout.is_osc_pin(n) for n in ("OSC_IN", "OSC_OUT", "XTAL1", "XTAL2", "XIN", "XOUT", "PH0-OSC_IN", "PC14-OSC32_OUT"))
    assert not any(layout.is_osc_pin(n) for n in ("PA1", "VDD", "XINT", "", None))


def test_mcu_with_four_vdd_pins_and_four_caps_each_pin_gets_a_cap_within_3_mm():
    parts = [mcu()] + [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(1, 5)]
    plan = layout.plan_placement(parts, FPS, OUT)
    assert not plan["errors"] and not [f for f in plan["findings"] if f["level"] == "error"], plan
    near = {}
    for c in ("C1", "C2", "C3", "C4"):
        pin, dist = min(((p, d(plan, parts, c, "1", "U1", p)) for p in VDD_PINS), key=lambda t: t[1])
        assert dist <= layout.DECAP_NEAR_MM + layout.DECAP_TOL_MM, (c, pin, dist)
        near[c] = pin
    assert set(near.values()) == VDD_PINS, near                       # one cap per pin
    assert not [f for f in plan["findings"] if f["level"] == "warning"], plan["findings"]


def test_smallest_value_is_placed_nearest():
    parts = [mcu(), part("C1", "C0402", ["+3V3", "GND"], value="10uF"), part("C2", "C0402", ["+3V3", "GND"], value="100nF")]
    plan = layout.plan_placement(parts, FPS, OUT)
    order = [p["ref"] for p in plan["places"] if p["ref"].startswith("C")]
    assert order.index("C2") < order.index("C1")                       # the 100 nF is placed (and so gets its pin) first
    assert min(d(plan, parts, "C2", "1", "U1", p) for p in VDD_PINS) <= 3.05


def test_too_few_caps_reports_the_pins_without_one():
    parts = [mcu()] + [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in (1, 2)]
    plan = layout.plan_placement(parts, FPS, OUT)
    assert not plan["errors"]
    errs = [f for f in plan["findings"] if f["level"] == "error"]
    warns = [f for f in plan["findings"] if f["level"] == "warning"]
    assert not errs, errs
    assert len(warns) == 1 and warns[0]["ref"] == "U1" and "2 of 4 supply pin(s) on +3V3" in warns[0]["text"], warns
    assert warns[0]["text"] in plan["warnings"]
    none = layout.plan_placement([mcu()], FPS, OUT)                    # no cap at all: all four pins named
    assert "4 of 4 supply pin(s)" in [f for f in none["findings"] if f["level"] == "warning"][0]["text"]


def _bare_pin_text(plan):
    return [f for f in plan["findings"] if "no decoupling cap" in f["text"] and f["ref"] == "U1"][0]["text"]


def _walled(extra):
    """The MCU kept in the middle with a kept 20 x 20 mm block over it: nothing is free within 5 mm of any pin."""
    wall = part("R9", "WALL", ["W1", "W2"])
    return [mcu(osc=extra), wall], {"U1": (30, 20, 0), "R9": (30, 20, 0)}


def _caps(refs):
    return [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in refs]


def test_bare_pin_text_counts_the_caps_of_the_whole_rail():
    """A31: caps short on the rail: the text says how many are missing. Another IC on the rail wants its own caps, so 6 caps for 8 supply
    pins is short although U1 alone has fewer pins than caps."""
    short = layout.plan_placement([mcu()] + _caps((1, 2)), FPS, OUT)
    assert _bare_pin_text(short).endswith("the board has 2 decoupling capacitor(s) on +3V3 for 4 supply pins: add 2"), _bare_pin_text(short)
    parts, keep = _walled(None)
    u2 = mcu()
    u2["ref"] = "U2"
    plan = layout.plan_placement(parts + [u2] + _caps(range(1, 7)), FPS, OUT, keep=keep)
    assert _bare_pin_text(plan).endswith("the board has 6 decoupling capacitor(s) on +3V3 for 8 supply pins: add 2"), _bare_pin_text(plan)


def test_bare_pin_text_says_room_when_the_caps_are_enough():
    parts, keep = _walled(None)
    text = _bare_pin_text(layout.plan_placement(parts + _caps(range(1, 5)), FPS, OUT, keep=keep))
    assert text.endswith("the 4 capacitors on +3V3 are enough, but none could be placed within 3 mm of those pins"), text


def test_far_crystal_says_why():
    """A31: the crystal is far from the oscillator pins because no free place was found beside them (the MCU is walled in), and the
    warning says so; with a part beside the pin it names the parts that sit there."""
    parts, keep = _walled(("XI", "XO"))
    parts.append(part("Y1", "XTAL", ["XI", "XO"], value="8MHz"))
    plan = layout.plan_placement(parts, FPS, OUT, keep=keep)
    text = [f["text"] for f in plan["findings"] if f["ref"] == "Y1"]
    assert len(text) == 1 and text[0].endswith("; no free place was found beside the pins"), text
    near = part("R8", "C0402", ["W1", "W2"])                        # a part kept right beside the oscillator pin
    plan = layout.plan_placement(parts + [near], FPS, OUT, keep=dict(keep, R8=(23.5, 19.25, 0)))      # 2 mm left of U1 pin 15 (at 25.5, 19.25)
    text = [f["text"] for f in plan["findings"] if f["ref"] == "Y1"]
    assert len(text) == 1 and "other part(s) already sit within 5 mm of that pin (R8" in text[0], text


def test_cap_that_cannot_get_close_is_an_error_finding_with_a_clear_text():
    parts, keep = _walled(None)
    parts += [part("C5", "C0402", ["+3V3", "GND"], value="100nF")]
    plan = layout.plan_placement(parts, FPS, OUT, keep=keep)
    assert not plan["errors"], plan
    errs = [f for f in plan["findings"] if f["level"] == "error"]
    assert len(errs) == 1 and errs[0]["ref"] == "C5", plan["findings"]
    assert "C5 is " in errs[0]["text"] and "mm from U1 pin " in errs[0]["text"] and "VDD; limit 3 mm" in errs[0]["text"]
    assert "placement error: " + errs[0]["text"] in plan["warnings"]          # visible to callers that only read warnings


def test_bulk_cap_is_not_held_to_the_3_mm_rule():
    parts, keep = _walled(None)
    parts += [part("C5", "C0402", ["+3V3", "GND"], value="100uF")]
    plan = layout.plan_placement(parts, FPS, OUT, keep=keep)
    assert not [f for f in plan["findings"] if f["level"] == "error"], plan["findings"]


def test_readback_distance_is_a_warning_and_never_a_verify_problem():
    parts = [mcu(), part("C1", "C0402", ["+3V3", "GND"], value="100nF"), part("C2", "C0402", ["+3V3", "GND"], value="100nF")]
    pads = [{"ref": "U1", "name": "1", "x_mm": 10.0, "y_mm": 10.0}, {"ref": "U1", "name": "6", "x_mm": 20.0, "y_mm": 10.0},
            {"ref": "C1", "name": "1", "x_mm": 11.5, "y_mm": 10.0}, {"ref": "C1", "name": "2", "x_mm": 12.5, "y_mm": 10.0},
            {"ref": "C2", "name": "1", "x_mm": 24.2, "y_mm": 10.0}, {"ref": "C2", "name": "2", "x_mm": 25.2, "y_mm": 10.0}]
    doc = {"pads": pads}
    warns = layout.decap_distance_warnings(doc, parts)
    assert len(warns) == 1 and warns[0].startswith("C2 is 4.2 mm from U1 pin 6 VDD; limit 3 mm"), warns
    assert not [p for p in layout.verify_layout(doc, parts) if "limit 3 mm" in p]       # place_on restores the backup on any problem


def test_reset_pin_tied_to_the_rail_is_not_a_supply_pin():
    nets = ["+3V3"] + ["IO%d" % i for i in range(2, 9)]
    names = ["VDD", "NRST", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7"]
    nets[1] = "+3V3"                                           # NRST tied to the rail
    u = part("U1", "MCU", nets + ["GND"] * 8, names + ["VSS"] * 8)
    plan = layout.plan_placement([u, part("C1", "C0402", ["+3V3", "GND"], value="100nF")], FPS, OUT)
    assert not plan["findings"], plan["findings"]              # one VDD pin, one cap; NRST needs no cap
    assert d(plan, [u, part("C1", "C0402", [], value="")], "C1", "1", "U1", "1") <= 3.05


def test_regulator_cap_has_no_mm_finding_and_a_bulk_cap_is_no_missing_cap():
    reg = part("U1", "MCU", ["+5V"] + ["+3V3"] + ["X%d" % i for i in range(14)] + ["GND"], ["VIN", "VOUT"] + ["P"] * 14 + ["GND"])
    reg["bom_description"] = "LDO voltage regulator"
    parts, keep = [reg, part("R9", "WALL", ["W1", "W2"])], {"U1": (30, 20, 0), "R9": (30, 20, 0)}
    parts += [part("C1", "C0402", ["+3V3", "GND"], value="22uF")]
    plan = layout.plan_placement(parts, FPS, OUT, keep=keep)
    assert not [f for f in plan["findings"] if f["level"] == "error"] and not [f for f in plan["findings"] if "no decoupling cap" in f["text"]]
    parts[2]["bom_value"] = "100nF"; parts[2].pop("value")
    plan = layout.plan_placement(parts, FPS, OUT, keep=keep)
    # A43: the 3 mm is for IC supply pins; a regulator's in/out cap follows its datasheet, so no mm warning for it
    assert not [f for f in plan["findings"] if f["ref"] == "C1" and ("as close as possible" in f["text"] or "limit" in f["text"])], plan["findings"]


def test_bom_value_from_the_real_bridge_path_drives_bulk_and_order(empty):
    from altium import bridge
    pins = [{"num": p["num"], "name": p["name"], "net": p["net"]} for p in mcu()["pins"]]
    store.write_sheet(empty, "01", {"id": "01", "title": "T", "sections": [], "parts": [
        {"ref": "U1", "pins": pins}, {"ref": "R9", "pins": [{"num": "1", "net": "W1"}, {"num": "2", "net": "W2"}]},
        {"ref": "C1", "pins": [{"num": "1", "net": "+3V3"}, {"num": "2", "net": "GND"}]},
        {"ref": "C2", "pins": [{"num": "1", "net": "+3V3"}, {"num": "2", "net": "GND"}]}]})
    for ref, value in (("C1", "22uF"), ("C2", "100nF")):
        store.append(empty, "bom-log.jsonl", {"ts": store.now(), "by": "student", "line": ref,
                                              "changes": {"refs": [ref], "value": value, "description": "MLCC capacitor"}})
    parts = {p["ref"]: p for p in bridge._netlist_parts(empty)}
    assert parts["C1"]["bom_value"] == "22uF" and parts["C2"]["bom_description"] == "MLCC capacitor"
    assert "value" not in parts["C1"]                       # PLACEFP's own value argument is untouched
    fp = {"U1": "MCU", "R9": "WALL", "C1": "C0402", "C2": "C0402"}
    plan = layout.plan_placement([dict(p, footprint=fp[r]) for r, p in parts.items()], FPS, OUT,
                                 keep={"U1": (30, 20, 0), "R9": (30, 20, 0)})
    errs = [f["ref"] for f in plan["findings"] if f["level"] == "error"]
    assert errs == ["C2"], plan["findings"]                 # 100 nF is held to 3 mm, the 22 uF is bulk


def test_resonator_x_ref_with_three_pads_and_xi_xo_pins():
    mc = mcu(osc=("XI_N", "XO_N"))
    for p in mc["pins"]:
        p["name"] = {"PH0-OSC_IN": "XI", "PH1-OSC_OUT": "XO"}.get(p["name"], p["name"])
    fps = dict(FPS, RES3=fp("RES3", [("1", -1.2, 0, 0.8, 1.2), ("2", 0, 0, 0.8, 1.2), ("3", 1.2, 0, 0.8, 1.2)]))
    x = part("X1", "RES3", ["XI_N", "GND", "XO_N"])
    plan = layout.plan_placement([mc, x], fps, OUT)
    assert [c["ref"] for c in plan["crystals"]] == ["X1"], plan


def test_series_resistor_on_osc_out_still_finds_the_crystal_and_its_load_cap():
    parts = [mcu(osc=("OSC_IN", "OSC_OUT_R")), part("Y1", "XTAL", ["OSC_IN", "XT_B"], value="8MHz"),
             part("R1", "C0402", ["XT_B", "OSC_OUT_R"]), part("C5", "C0402", ["OSC_IN", "GND"], value="12pF"),
             part("C6", "C0402", ["XT_B", "GND"], value="12pF")]
    for p in parts[0]["pins"]:
        if p["name"] == "PH1-OSC_OUT":
            p["net"] = "OSC_OUT_R"
    plan = layout.plan_placement(parts, FPS, OUT)
    assert not plan["errors"] and [c["ref"] for c in plan["crystals"]] == ["Y1"], plan
    assert {p["pin"] for p in plan["crystals"][0]["pins"]} == {"14", "15"}
    y_pad = {p["pad"] for p in plan["crystals"][0]["pins"] if p["pin"] == "15"}.pop()
    assert d(plan, parts, "C6", "1", "Y1", y_pad) <= 3.0


def test_forty_nine_part_board_places_within_a_cpu_budget():
    """Perf: 2 ICs (32 pins, many supply pins) and 47 passives; the first version spent 27 s on ring searches per pin per cap."""
    import time
    pads = ([(str(1 + i), -4.5 + 1.0 * i, -5.5, 0.4, 1.0) for i in range(10)] + [(str(11 + i), 5.5, -4.5 + 1.0 * i, 1.0, 0.4) for i in range(10)] +
            [(str(21 + i), 4.5 - 1.0 * i, 5.5, 0.4, 1.0) for i in range(10)] + [(str(31 + i), -5.5, 4.5 - 1.0 * i, 1.0, 0.4) for i in range(2)])
    fps = dict(FPS, BIG=fp("BIG", pads), R0402=FPS["C0402"])

    def ic(ref):
        names = ["VDD" if i % 4 == 0 else ("VSS" if i % 4 == 1 else "PA%d" % i) for i in range(32)]
        nets = [("+3V3" if n == "VDD" else "GND" if n == "VSS" else f"{ref}_{i}") for i, n in enumerate(names)]
        return part(ref, "BIG", nets, names)

    parts = [ic("U1"), ic("U2")]
    parts += [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF" if i % 3 else "1uF") for i in range(1, 17)]
    parts += [part(f"R{i}", "R0402", [f"U1_{(i * 2) % 32 + 2}", f"U2_{(i * 3) % 32 + 2}"]) for i in range(1, 32)]
    t0 = time.process_time()
    plan = layout.plan_placement(parts, fps, [0, 0, 100, 80])
    assert time.process_time() - t0 < 300, time.process_time() - t0      # a hang guard only: what is asserted is the result below, not the speed
    assert not plan["errors"] and len(plan["places"]) == 49


def test_crystal_next_to_the_oscillator_pins_with_load_caps_beside_it():
    parts = [mcu(osc=("OSC_IN", "OSC_OUT")), part("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz"),
             part("C5", "C0402", ["OSC_IN", "GND"], value="12pF"), part("C6", "C0402", ["OSC_OUT", "GND"], value="12pF")]
    plan = layout.plan_placement(parts, FPS, OUT)
    assert not plan["errors"], plan
    assert len(plan["crystals"]) == 1 and plan["crystals"][0]["ref"] == "Y1"
    pins = {p["pin"]: p for p in plan["crystals"][0]["pins"]}
    assert set(pins) == {"14", "15"} and plan["crystals"][0]["max_mm"] <= layout.XTAL_NEAR_MM, plan["crystals"]
    for q in pins.values():                                            # the reported distance is the real pad-to-pin distance
        assert abs(q["mm"] - d(plan, parts, "Y1", q["pad"], "U1", q["pin"])) < 0.02
    assert not [f for f in plan["findings"] if f["ref"] == "Y1"]
    y_in = next(p for p in ("1", "2") if pins["14"]["pad"] == p)
    y_out = "2" if y_in == "1" else "1"
    assert d(plan, parts, "C5", "1", "Y1", y_in) <= 3.0 and d(plan, parts, "C6", "1", "Y1", y_out) <= 3.0     # load caps next to the crystal


def test_crystal_found_by_description_and_xtal_pin_names():
    mc = mcu(osc=("XI", "XO"))
    for p in mc["pins"]:
        p["name"] = {"PH0-OSC_IN": "XTAL1", "PH1-OSC_OUT": "XTAL2"}.get(p["name"], p["name"])
    xt = part("X1", "XTAL", ["XI", "XO"])
    xt["description"] = "Crystal 16 MHz"
    plan = layout.plan_placement([mc, xt], FPS, OUT)
    assert [c["ref"] for c in plan["crystals"]] == ["X1"], plan


def test_crystal_far_from_the_pins_gets_a_finding_citing_the_guideline():
    parts, keep = _walled(("OSC_IN", "OSC_OUT"))
    parts += [part("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz")]
    plan = layout.plan_placement(parts, FPS, OUT, keep=keep)
    assert not plan["errors"], plan
    f = [f for f in plan["findings"] if f["ref"] == "Y1"]
    assert len(f) == 1 and "ST AN2867" in f[0]["text"] and "mm from U1 pin " in f[0]["text"], plan["findings"]
    assert plan["crystals"][0]["max_mm"] > layout.XTAL_NEAR_MM


def test_no_crystal_no_change():
    parts = [mcu()] + [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(1, 5)]
    plan = layout.plan_placement(parts, FPS, OUT)
    assert plan["crystals"] == []
    # a crystal-looking part whose nets reach no oscillator pin is an ordinary part
    odd = layout.plan_placement(parts + [part("Y1", "XTAL", ["A", "B"], value="8MHz")], FPS, OUT)
    assert odd["crystals"] == [] and not [f for f in odd["findings"] if f["ref"] == "Y1"]
    assert {p["ref"] for p in odd["places"]} == {p["ref"] for p in parts} | {"Y1"}


def test_transistor_on_a_supply_rail_does_not_break_the_placement():
    """A Q part counts as an IC for the placement order but is no supply-pin IC: its share of a rail's supply pins must not divide by 0."""
    fps = dict(FPS, SOT23=fp("SOT23", [("1", -0.95, 1.0, 0.6, 0.7), ("2", 0.95, 1.0, 0.6, 0.7), ("3", 0.0, -1.0, 0.6, 0.7)]))
    q = part("Q1", "SOT23", ["IO1", "+3V3", "GND"], names=["B", "VDD", "E"])
    parts = [q] + [part(f"C{i}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(1, 3)]
    plan = layout.plan_placement(parts, fps, OUT)
    assert not plan["errors"] and {p["ref"] for p in plan["places"]} == {"Q1", "C1", "C2"}, plan


def test_other_parts_keep_out_of_the_fan_out_band_of_a_fine_pitch_ic():
    """The pins of a 0.5 mm pitch IC need a channel along the row: the decoupling caps may sit beside it, a resistor wired to a pin
    waits outside FANOUT_FREE_PITCHES pitches of its pads."""
    pads = [(str(1 + i), -2.75 + 0.5 * i, 3.0, 0.28, 1.2) for i in range(12)] + [(str(13 + i), -2.75 + 0.5 * i, -3.0, 0.28, 1.2) for i in range(12)]
    fps = dict(FPS, FINE=fp("FINE", pads), R0402=fp("R0402", [("1", -0.5, 0, 0.6, 0.6), ("2", 0.5, 0, 0.6, 0.6)]))
    nets = [f"IO{i}" for i in range(24)]
    names = [f"PA{i}" for i in range(24)]
    nets[0], names[0] = "+3V3", "VDD"
    nets[12], names[12] = "GND", "VSS"
    parts = [part("U1", "FINE", nets, names), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]
    parts += [part(f"R{i}", "R0402", [f"IO{i}", f"S{i}"]) for i in range(1, 6)]
    plan = layout.plan_placement(parts, fps, OUT)
    assert not plan["errors"], plan
    at = at_of(plan)
    u = at["U1"]
    pb = layout.pads_box(fps["FINE"])
    band = layout.FANOUT_FREE_PITCHES * 0.5
    for r in ("R1", "R2", "R3", "R4", "R5"):
        fb = layout.rot_box(layout.footprint_box(fps["R0402"]), at[r]["rot"])
        box = [fb[0] + at[r]["x"], fb[1] + at[r]["y"], fb[2] + at[r]["x"], fb[3] + at[r]["y"]]
        assert not layout._hit(box, [pb[0] + u["x"] - band, pb[1] + u["y"] - band, pb[2] + u["x"] + band, pb[3] + u["y"] + band], -1e-6), r


def test_a_vdd_pin_of_a_sot23_5_part_keeps_the_3_mm_rule():
    """A43: only a regulator's in/out pin is exempt; an op-amp in a SOT-23-5 (a 'regulator package') still needs its 100 nF at its VDD pin."""
    amp = {"ref": "U4", "bom_mpn": "OPA350", "footprint": "SOT-23-5",
           "pins": [{"num": "5", "name": "VDD", "net": "+3V3"}, {"num": "2", "name": "VSS", "net": "GND"}, {"num": "1", "name": "OUT", "net": "S"},
                    {"num": "3", "name": "IN+", "net": "A"}, {"num": "4", "name": "IN-", "net": "B"}]}
    cap = {"ref": "C4", "bom_value": "100nF", "bom_role": "decoupling cap for OPA350", "pins": [{"num": "1", "net": "+3V3"}, {"num": "2", "net": "GND"}]}
    at = {("U4", "5"): (10.0, 10.0), ("C4", "1"): (14.5, 10.0), ("C4", "2"): (15.5, 10.0)}
    doc = {"pads": [{"ref": r, "name": n, "x_mm": x, "y_mm": y} for (r, n), (x, y) in at.items()]}
    for p in ([amp, cap], [amp, dict(cap, bom_role="")]):
        out = layout.decap_distance_warnings(doc, p)
        assert len(out) == 1 and "limit 3 mm" in out[0] and "U4 pin 5 VDD" in out[0], out


def test_an_ldo_output_cap_at_4_5_mm_gets_no_warning():
    """A43 (owner report): C2 4.5 mm from U2 pin 2 VOUT of an AMS1117 is fine; no 3 mm warning on the read-back."""
    reg = {"ref": "U2", "bom_mpn": "AMS1117-3.3", "bom_description": "LDO voltage regulator", "footprint": "SOT-223",
           "pins": [{"num": "1", "name": "GND", "net": "GND"}, {"num": "2", "name": "VOUT", "net": "+3V3"}, {"num": "3", "name": "VIN", "net": "+5V"}]}
    cap = {"ref": "C2", "bom_value": "22uF", "bom_role": "output cap for AMS1117", "pins": [{"num": "1", "net": "+3V3"}, {"num": "2", "net": "GND"}]}
    cap2 = dict(cap, bom_value="100nF", bom_role="")
    for c in (cap, cap2):
        at = {("U2", "2"): (10.0, 10.0), ("C2", "1"): (14.5, 10.0), ("C2", "2"): (15.5, 10.0)}
        doc = {"pads": [{"ref": r, "name": n, "x_mm": x, "y_mm": y} for (r, n), (x, y) in at.items()]}
        assert layout.decap_distance_warnings(doc, [reg, c]) == []


def test_an_ldo_cap_close_to_the_regulator_is_fine_even_when_nearer_to_another_ic():
    """A43 review: C2 is 1.5 mm from U2 VOUT and 1.0 mm from U1 VDD on the same rail: it sits at the regulator, no finding."""
    reg = {"ref": "U2", "bom_mpn": "AMS1117-3.3", "bom_description": "LDO voltage regulator", "footprint": "SOT-223",
           "pins": [{"num": "1", "name": "GND", "net": "GND"}, {"num": "2", "name": "VOUT", "net": "+3V3"}, {"num": "3", "name": "VIN", "net": "+5V"}]}
    mcu = {"ref": "U1", "bom_mpn": "MCU1", "footprint": "QFP-8",
           "pins": [{"num": str(i), "name": n, "net": t} for i, (n, t) in enumerate(
               [("VDD", "+3V3"), ("VSS", "GND"), ("P1", "A"), ("P2", "B"), ("P3", "C"), ("P4", "D")], 1)]}
    for role in ("output cap for AMS1117", ""):
        cap = {"ref": "C2", "bom_value": "22uF" if role else "100nF", "bom_role": role, "pins": [{"num": "1", "net": "+3V3"}, {"num": "2", "net": "GND"}]}
        at = {("U2", "2"): (10.0, 10.0), ("U1", "1"): (10.5, 10.0), ("C2", "1"): (11.5, 10.0), ("C2", "2"): (12.5, 10.0)}
        doc = {"pads": [{"ref": r, "name": n, "x_mm": x, "y_mm": y} for (r, n), (x, y) in at.items()]}
        assert not [w for w in layout.decap_distance_warnings(doc, [reg, mcu, cap]) if "U2" in w or "regulator" in w], role


def test_a_buck_converter_vin_cap_at_4_5_mm_is_still_reported_on_the_read_back():
    """A43 review: a switching regulator (found by its text) keeps the earlier rule; an AMS1117 LDO at the same distance stays silent."""
    for role in ("input cap for TPS5430", ""):
        buck = {"ref": "U2", "bom_mpn": "TPS5430", "bom_description": "buck converter", "footprint": "SOIC-8",
                "pins": [{"num": "1", "name": "GND", "net": "GND"}, {"num": "2", "name": "VIN", "net": "+5V"}, {"num": "3", "name": "SW", "net": "SW"}]}
        cap = {"ref": "C2", "bom_value": "10uF" if role else "100nF", "bom_role": role, "pins": [{"num": "1", "net": "+5V"}, {"num": "2", "net": "GND"}]}
        at = {("U2", "2"): (10.0, 10.0), ("C2", "1"): (14.5, 10.0), ("C2", "2"): (15.5, 10.0)}
        doc = {"pads": [{"ref": r, "name": n, "x_mm": x, "y_mm": y} for (r, n), (x, y) in at.items()]}
        out = layout.decap_distance_warnings(doc, [buck, cap])
        assert out and any("C2" in w and "U2" in w for w in out), (role, out)
        assert layout.decap_distance_warnings(doc, [dict(buck, bom_description="LDO voltage regulator"), cap]) == [], role


def test_load_caps_are_placed_with_the_crystal_on_the_ic_side_of_its_pads():
    """The crystal and its two load caps are one group: the caps take the slot between the oscillator pins and the crystal pads before the
    decoupling caps can fill it, and the crystal stays within XTAL_NEAR_MM. No load-cap finding on the read-back, and each cap's pad is
    no farther from the IC's oscillator pin than the crystal pad it belongs to."""
    parts = [mcu(osc=("OSC_IN", "OSC_OUT")), part("Y1", "XTAL", ["OSC_IN", "OSC_OUT"], value="8MHz"),
             part("C5", "C0402", ["OSC_IN", "GND"], value="12pF"), part("C6", "C0402", ["OSC_OUT", "GND"], value="12pF")]
    parts += [part(f"C{10 + i}", "C0402", ["+3V3", "GND"], value="100nF") for i in range(4)]
    plan = layout.plan_placement(parts, FPS, OUT)
    assert not plan["errors"] and plan["crystals"][0]["max_mm"] <= layout.XTAL_NEAR_MM
    loads = [f for f in plan["findings"] if f["ref"] in ("C5", "C6")]
    print(f"\nload-cap findings: {len(loads)}", [f["text"][:90] for f in loads])
    assert loads == []
    pins = {p["pin"]: p for p in plan["crystals"][0]["pins"]}
    for cap, pin in (("C5", "14"), ("C6", "15")):
        assert d(plan, parts, cap, "1", "U1", pin) <= d(plan, parts, "Y1", pins[pin]["pad"], "U1", pin) + layout.DECAP_TOL_MM
