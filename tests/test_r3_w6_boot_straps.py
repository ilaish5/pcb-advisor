"""R3 / W6: every boot/strap pin an MCU's boot table lists is tied at a level; a strap that nothing ties is named in the review and in the findings."""
import pytest

import boot_straps
import schematic_review
from checks import coverage


def _pin(n, name, net):
    return {"num": str(n), "name": name, "net": net, "side": "left"}


def _res(ref, a, b):
    return {"ref": ref, "kind": "res", "value": "10k", "pins": [_pin(1, "1", a), _pin(2, "2", b)]}


def _hdr(ref, a):
    return {"ref": ref, "kind": "conn", "value": "1x2 header", "pins": [_pin(1, "1", a), _pin(2, "2", "GND")]}


# (part number, [(pin number, pin name as the symbol has it, level)]); names the way real symbols write them
MCUS = [
    ("STM32F411CEU6", [("44", "BOOT0", "0"), ("20", "PB2", "0")]),
    ("STM32F103C8T6", [("44", "BOOT0", "0"), ("20", "PB2/BOOT1", "0")]),
    ("STM32G031K8T6", [("31", "PA14-BOOT0", "0")]),
    ("STM32L476RGT6", [("60", "PH3-BOOT0", "0")]),
    ("ESP32-WROOM-32E", [("25", "IO0", "1"), ("24", "IO2", "0"), ("14", "IO12", "0"), ("23", "IO15", "1")]),
    ("ESP32-S3-WROOM-1", [("27", "IO0", "1"), ("15", "IO3", "0"), ("26", "IO45", "0"), ("16", "IO46", "0")]),
    ("STM32H743VIT6", [("94", "BOOT0", "0")]),
]


def _sheet(mpn, straps, drop=None, how="header"):
    pins = [_pin(n, nm, f"S{n}_STRAP") for n, nm, _ in straps] + [_pin(90, "VDD", "+3V3"), _pin(91, "VSS", "GND")]
    parts = [{"ref": "U7", "kind": "ic", "value": mpn, "pins": pins}]
    for i, (n, nm, lvl) in enumerate(straps):
        net = f"S{n}_STRAP"
        if nm == drop:
            parts.append(_hdr(f"J{i + 3}", net) if how == "header" else {"ref": f"TP{i + 3}", "kind": "tp", "pins": [_pin(1, "1", net)]})
        else:
            parts.append(_res(f"R{i + 11}", net, "GND" if lvl == "0" else "+3V3"))
    return parts


@pytest.mark.parametrize("mpn,straps", MCUS, ids=[m[0] for m in MCUS])
def test_every_removed_strap_is_named_and_the_complete_plan_is_quiet(mpn, straps):
    assert boot_straps.findings(_sheet(mpn, straps)) == []
    for _, nm, _ in straps:
        for how in ("header", "testpoint"):
            f = boot_straps.findings(_sheet(mpn, straps, drop=nm, how=how))
            assert len(f) == 1 and f[0]["ref"] == "U7"
            assert nm.split("/")[0].split("-")[-1] in f[0]["text"] or nm in f[0]["text"], f[0]["text"]
            assert "not tied" in f[0]["text"] and "strap" in f[0]["text"]


def test_a_floating_strap_net_with_no_part_on_it_is_not_tied():
    parts = _sheet("STM32F411CEU6", MCUS[0][1])
    parts[0]["pins"][1]["net"] = "NC"
    f = boot_straps.findings(parts)
    assert [x["name"] for x in f] == ["PB2 (BOOT1)"] and "BOOT1" in f[0]["text"]


def test_a_strap_on_a_rail_a_ground_a_switch_or_a_driver_is_tied():
    parts = _sheet("STM32F411CEU6", MCUS[0][1])
    parts[0]["pins"][0]["net"] = "GND"                                     # BOOT0 straight to ground
    parts[0]["pins"][1]["net"] = "PB2_NET"
    parts.append({"ref": "SW2", "kind": "switch", "pins": [_pin(1, "1", "PB2_NET"), _pin(2, "2", "+3V3")]})
    assert boot_straps.findings([p for p in parts if not p["ref"].startswith(("R", "J"))]) == []
    drv = _sheet("ESP32-WROOM-32E", MCUS[4][1], drop="IO0")
    drv = [p for p in drv if p["ref"] != "J3"] + [{"ref": "Q1", "kind": "transistor", "pins": [_pin(1, "B", "x"), _pin(2, "C", "S25_STRAP")]}]
    assert boot_straps.findings(drv) == []


def test_an_unknown_family_gets_the_generic_boot_rule_and_nothing_else():
    parts = [{"ref": "U2", "kind": "ic", "value": "XYZ9000", "pins": [_pin(1, "NBOOT0", "B0"), _pin(2, "PA2", "UART_TX")]},
             _hdr("J1", "B0")]
    f = boot_straps.findings(parts)
    assert [x["name"] for x in f] == ["NBOOT0"] and f[0]["family"] is None
    assert boot_straps.findings([{"ref": "U2", "kind": "ic", "value": "XYZ9000", "pins": [_pin(1, "PA2", "UART_TX")]}]) == []


def test_the_schematic_review_and_the_design_findings_name_it():
    parts = _sheet("STM32F411CEU6", MCUS[0][1], drop="PB2")
    rev = schematic_review.review("x", parts=parts, datasheets={})
    hits = [f for f in rev["findings"] if f["class"] == "strap_untied"]
    assert len(hits) == 1 and "BOOT1" in hits[0]["text"] and "PB2" in hits[0]["text"]
    assert "strap_untied" in rev["classes"]
    assert [f["id"] for f in coverage.strap_findings([{"id": "Main", "parts": parts}])] == ["strap_untied"]
    ok = schematic_review.review("x", parts=_sheet("STM32F411CEU6", MCUS[0][1]), datasheets={})
    assert not [f for f in ok["findings"] if f["class"] == "strap_untied"]
