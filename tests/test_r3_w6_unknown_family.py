"""R3 / W6 round 2: an MCU family that is not in the boot table is never reported as checked for its boot/strap pins."""
import pytest

import schematic_review


def _mcu(ref, mpn, pins):
    return {"ref": ref, "value": mpn, "mpn": mpn, "pins": [{"num": str(i + 1), "name": n, "net": net} for i, (n, net) in enumerate(pins)]}


@pytest.mark.parametrize("mpn,pins", [("RP2040", [("QSPI_SS", ""), ("RUN", ""), ("GPIO1", "A"), ("GPIO2", "B")]),
                                      ("ESP32-C6-WROOM-1", [("IO8", ""), ("IO9", ""), ("IO15", "")]),
                                      ("PIC16F877A", [("RA0", ""), ("RA1", ""), ("PB1", "x"), ("PB2", "y")]),
                                      ("NRF52840", [("P0.01", ""), ("P0.02", "")])])
def test_an_unknown_family_says_not_checked(empty, mpn, pins):
    r = schematic_review.review(empty, parts=[_mcu("U1", mpn, pins + [("VDD", "+3V3")])])
    assert "boot/strap pins: not checked for U1" in r["scope"] and mpn in r["scope"] and r["boot_not_checked"] == ["U1"]


@pytest.mark.parametrize("mpn", ["STM32F411CEU6", "STM32L476RGT6", "ESP32-S3-WROOM-1"])
def test_a_known_family_is_not_listed_as_unchecked(empty, mpn):
    r = schematic_review.review(empty, parts=[_mcu("U1", mpn, [("BOOT0", "GND"), ("PB2", "GND"), ("GPIO0", "+3V3"), ("VDD", "+3V3")])])
    assert "boot/strap pins: not checked" not in r["scope"] and r["boot_not_checked"] == []
