"""E-#S-2: a card whose quantity disagrees with its own text gets one warning and one action; no readable count says nothing."""
import pytest

import qty_text
import store


@pytest.mark.parametrize("text,n", [
    ("one per supply pin, 2 supply pins", 2), ("one per crystal pin (pins 1 and 3)", 2), ("one cap per supply pin (VDD1, VDD2)", 2),
    ("CC pull-downs pair", 2), ("LED x2", 2), ("2 x resistors", 2), ("both caps", 2), ("two LEDs, one each", 2), ("100nF x2", 2),
])
def test_count_patterns(text, n):
    assert qty_text.text_count(text) == n


@pytest.mark.parametrize("text", ["per datasheet", "5.1k per JLC", "2.2k pull-up", "0.1uF", "100nF, 10uF", "one per supply pin", "per datasheet, 2 pins",
                                  "gain x2", "", None])
def test_no_count_or_values_say_nothing(text):
    assert qty_text.text_count(text) is None


def test_warning_directions_and_lists():
    assert qty_text.warning("x", "one per supply pin, 2 supply pins", ["C1"])
    assert not qty_text.warning("x", "one per supply pin, 2 supply pins", ["C1", "C2"])
    assert qty_text.warning("pull-down pair", "", ["R1", "R2", "R3"])
    assert not qty_text.warning("Decoupling (3x VDD; flash) and NRST cap", "", ["C1"] * 5)


def test_proposal_path_warns_and_action_is_wired(empty):
    rec = store.propose_bom(empty, "C1", {"refs": ["C1"], "value": "100nF", "role": "Decoupling"}, reason="one per supply pin, 2 supply pins", new=True)
    assert "2 parts" in rec["count_warning"] and rec["status"] == "pending"
    rec = store.propose_bom(empty, "R1", {"qty": 1, "value": "5.1k", "role": "CC pull-downs pair"}, new=True)
    assert "2 parts" in rec["count_warning"]
    rec = store.propose_bom(empty, "R5", {"refs": ["R5", "R6"], "value": "5.1k", "role": "CC pull-downs pair"}, new=True)
    assert "count_warning" not in rec
    rec = store.propose_bom(empty, "R9", {"refs": ["R9"], "value": "5.1k", "role": "pull-up per datasheet"}, new=True)
    assert "count_warning" not in rec
    js = open("ui/js/chat.js", encoding="utf-8").read() + open("ui/js/views/bom.js", encoding="utf-8").read()
    assert "Ask the agent to fix the quantity" in js and "onAct('prop-fix-qty'" in js
