"""The layout preview draws a pad as it lies on the board: its sizes are its own, and its rotation turns them."""
import re

import pytest

import preview_pcb


def _rect(rot, layer=1):
    doc = {"components": [], "pads": [{"ref": "U1", "name": "1", "net": "GND", "layer": layer, "x_mm": 10.0, "y_mm": 10.0,
                                       "sx_mm": 2.5, "sy_mm": 1.1, "rot": rot}]}
    tag = re.search(r'<rect class="pad [^>]*>', preview_pcb.render_pcbdoc(doc)).group(0)
    return float(re.search(r' width="([\d.]+)"', tag).group(1)), float(re.search(r' height="([\d.]+)"', tag).group(1)), tag


@pytest.mark.parametrize("layer", [1, 32, 74])
def test_a_pad_turned_90_degrees_is_drawn_turned(layer):
    w, h, _ = _rect(0, layer)
    assert w > h
    assert _rect(90.0, layer)[:2] == (h, w) == _rect(270.0, layer)[:2]
    assert _rect(180.0, layer)[:2] == (w, h)


def test_a_pad_at_another_angle_gets_a_rotation():
    w, h, tag = _rect(45.0)
    assert w > h and 'transform="rotate(-45.00 ' in tag
