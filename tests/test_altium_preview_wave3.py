"""Wave 3 stream 4: previews. A designator is drawn once on the PCB preview (10); a switch is drawn as a switch, and an
unknown "kind" falls back to the designator (11). Fakes only; nothing here needs Altium."""
import re

from scripts.preview_pcb import render_pcbdoc
from scripts.skills import render_sheet


def _doc(texts):
    comps = [{"ref": "R1", "x_mm": 10, "y_mm": 10, "rotation": 0.0, "layer": "TOP"},
             {"ref": "R2", "x_mm": 20, "y_mm": 10, "rotation": 0.0, "layer": "TOP"}]
    return {"components": comps, "pads": [], "tracks": [], "arcs": [], "texts": texts, "vias": [], "nets": [], "polygons": [],
            "regions": [], "fills": []}


def _labels(svg, ref):
    """Every text of the preview that reads `ref`."""
    return len(re.findall(rf">{ref}</text>", svg))


def test_a_designator_drawn_on_the_silkscreen_is_not_labelled_twice():
    silk = [{"layer": 33, "text": "R1", "x_mm": 10, "y_mm": 8, "height_mm": 1.0, "rotation": 0.0, "mirrored": False, "kind": "designator"}]
    svg = render_pcbdoc(_doc(silk))
    assert _labels(svg, "R1") == 1                      # the silk text only
    assert _labels(svg, "R2") == 1                      # R2's designator is hidden: the box keeps its own label


def test_with_no_silk_designator_the_box_label_is_kept():
    svg = render_pcbdoc(_doc([]))
    assert _labels(svg, "R1") == 1 and _labels(svg, "R2") == 1


def _part(ref, kind=None, pins=2):
    p = {"ref": ref, "section": "A", "pins": [{"name": str(i + 1), "num": str(i + 1), "net": "GND" if i else "BTN"} for i in range(pins)]}
    if kind:
        p["kind"] = kind
    return p


def test_a_switch_is_a_switch_whatever_the_agent_called_it():
    assert render_sheet.part_kind(_part("SW1")) == "switch"                       # by its designator
    for word in ("switch", "sw", "button", "SWITCH"):
        assert render_sheet.part_kind(_part("X9", word)) == "switch", word
    assert render_sheet.part_kind(_part("SW1", "conn")) == "conn"                 # an explicit known kind still wins
    assert render_sheet.part_kind(_part("R3", "wibble")) == "res"                 # an unknown word is no kind: the designator decides


def test_a_two_pin_switch_draws_its_contact_and_both_labels():
    svg, w, h = render_sheet.render_part(_part("SW1"), None, {"mpn": "TS-1187", "value": "TS-1187"})
    assert "SW1" in svg and "TS-1187" in svg and "<line" in svg and w > 0 and h > 0
    assert "BTN" in svg and "GND" in svg                                           # both nets are shown


def _y(ref, kind=None):
    p = {"ref": ref, "section": "C", "pins": [{"num": "1", "net": "LSE_IN"}, {"num": "2", "net": "LSE_OUT"}]}
    if kind:
        p["kind"] = kind
    return p


def test_a_two_pin_crystal_is_drawn_as_a_crystal_not_a_resistor():
    assert render_sheet.part_kind(_y("Y2")) == "box"                                # no designator guess
    assert render_sheet.part_kind(_y("X1")) == "box"
    y2 = lambda: _y("Y2", "crystal")
    for word in ("xtal", "crystal", "Resonator"):
        assert render_sheet.part_kind(_y("U9", word)) == "xtal", word
    bom = {"value": "32.768 kHz 7 pF", "mpn": "SC-32S"}
    svg, w, h = render_sheet.render_part(y2(), None, bom)
    assert "<polyline" not in svg                                                  # no zigzag
    for text in ("Y2", "32.768 kHz 7 pF", "LSE_IN", "LSE_OUT", "1", "2"):
        assert f">{text}</text>" in svg, text
    # ref and value sit above and below the net names' line, and the width holds the whole value
    ys = {m[1]: float(m[0]) for m in re.findall(r'y="([\d.]+)"[^>]*>([^<]+)</text>', svg)}
    assert ys["Y2"] < ys["LSE_IN"] - 10 and ys["32.768 kHz 7 pF"] > 42
    long = "SC-32S32.768kHz20PPM7pF-and-a-much-longer-tail"
    svg, w, h = render_sheet.render_part(y2(), None, {"value": long})
    mid = float(re.search(rf'x="([\d.]+)"[^>]*>{re.escape(long)}</text>', svg)[1])
    half = len(long) * render_sheet.CW / 2
    assert mid - half >= 0 and mid + half <= w


def test_a_four_pin_crystal_keeps_its_box_and_an_unnamed_two_pin_part_is_not_a_resistor():
    four = {"ref": "Y1", "pins": [{"num": str(i), "name": n, "net": net} for i, (n, net) in
                                  enumerate((("OSC1", "HSE_IN"), ("GND", "GND"), ("OSC2", "HSE_OUT"), ("GND", "GND")), 1)]}
    assert render_sheet.part_kind(four) == "ic"
    assert "OSC2" in render_sheet.render_part(four, None, None)[0]
    for ref in ("L1", "FB1", "F1", "BT1"):
        assert render_sheet.part_kind(_y(ref)) == "box", ref
        svg = render_sheet.render_part(_y(ref), None, None)[0]
        assert "<polyline" not in svg and 'class="body"' in svg and "LSE_OUT" in svg, ref
    assert "<polyline" in render_sheet.render_part(_y("R3"), None, None)[0]        # a resistor stays a zigzag
