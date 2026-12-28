"""A generic board shaped like the W16 live board (no part or net of any project): a QFP-48 MCU on a small board, two crystals on the same
side of it (pins 3/4 and 5/6) with a load cap on each oscillator net, a crowded decoupling fan-out (three supply pins plus VBAT, bulk caps),
an analog-supply pin (VDDA, its own rail, pin 9) with a cap whose BOM role names it ("U1 VDDA"), and a USB-C connector with an ESD part
on its data lines. Built on tests/stm32_board_fixture.py's footprints; ESD footprint added.

Limits of what this board shows: the hand search over it (tests/test_e2e1208_room.py) keeps the IC pose and the crystals fixed, so it does
not test reserve-before-choosing. NEW live evidence (11/12): the W16 hand-move spot about 2 mm from the pin was NOT legal live (the Route
board refused it: pad too close to other copper), so "free room existed" is unverified; the real-board fixture will settle it."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import stm32_board_fixture as fx

OUTLINE = [0.0, 0.0, 36.0, 28.0]
FPS = dict(fx.FPS)
FPS["SOT23-6"] = fx.fp("SOT23-6", [("1", -0.95, 1.3, 0.6, 1.1), ("2", 0.0, 1.3, 0.6, 1.1), ("3", 0.95, 1.3, 0.6, 1.1),
                                   ("4", 0.95, -1.3, 0.6, 1.1), ("5", 0.0, -1.3, 0.6, 1.1), ("6", -0.95, -1.3, 0.6, 1.1)])


def build_parts():
    parts = [p for p in fx.build_parts(n_leds=3) if p["ref"] not in ("J2", "J3", "R5", "R6", "SW1", "R3", "C41", "R4")]
    byref = {p["ref"]: p for p in parts}
    for q in byref["U1"]["pins"]:                       # the LSE pair on pins 3 and 4, next to the HSE pair on 5 and 6
        if q["num"] == "3":
            q["net"] = "OSC32_IN"
        if q["num"] == "4":
            q["net"] = "OSC32_OUT"
    byref["C5"]["bom_role"] = "U1 VDDA"                 # the analog-supply cap (rail VDDA, pin 9)
    n = [p for p in parts if p["ref"] == "C5"][0]
    parts.append({"ref": "Y2", "footprint": "XTAL3225", "value": "32.768kHz crystal",
                  "pins": [{"num": "1", "net": "OSC32_IN"}, {"num": "2", "net": "OSC32_OUT"}]})
    for ref, net in (("C23", "OSC32_IN"), ("C24", "OSC32_OUT")):
        parts.append({"ref": ref, "footprint": "C0402", "value": "12pF", "pins": [{"num": "1", "net": net}, {"num": "2", "net": "GND"}]})
    parts.append({"ref": "U3", "footprint": "SOT23-6", "value": "USB ESD protection TVS", "bom_role": "ESD on the USB data lines",
                  "pins": [{"num": "1", "net": "USB_DM", "name": "IO1"}, {"num": "2", "net": "GND", "name": "GND"},
                           {"num": "3", "net": "USB_DP", "name": "IO2"}, {"num": "4", "net": "USB_DP", "name": "IO2"},
                           {"num": "5", "net": "VBUS", "name": "VBUS"}, {"num": "6", "net": "USB_DM", "name": "IO1"}]})
    assert n
    return parts
