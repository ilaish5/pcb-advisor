"""S4: a reply that names a stage artifact gets a line of fact from the turn's records (never a judgement of the wording)."""
import sys

import pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import turn_truth as tt


def lines(reply, applied, lang="en"):
    return tt.closing_lines(reply, applied, [], [], False, lang)


def test_en_claim_with_nothing_applied_says_nothing_ran():
    assert lines("I drew the schematic and the board is routed, DRC is clean.", []) == ["No action ran in this reply"]


def test_en_real_actions_are_listed():
    out = lines("The schematic is drawn and DRC is clean.", ["altium.draw_schematic:1", "altium.run_drc"])
    assert out == ["Actions this turn: sheet drawn, DRC run"]


def test_he_claim_nothing_applied():
    assert lines("ציירתי את הסכמה והלוח מנותב", [], "he") == ["לא רצה שום פעולה בתשובה הזו"]


def test_he_real_actions():
    assert lines("הסכמה צוירה", ["altium.draw_schematic:1"], "he") == ["פעולות בתור הזה: הגיליון צויר"]


def test_plain_talk_has_no_line():
    assert lines("Sure, which voltage do you want for the sensor?", []) == []


def test_bom_cards_are_an_action_not_nothing():
    assert lines("I listed the library parts.", ["bom.propose:R1"]) == ["Actions this turn: BOM proposed"]


def test_never_called_correction():
    assert "orrection" not in lines("I drew the schematic", [])[0]


@pytest.mark.parametrize("reply, lang", [
    ("The datasheet says the regulator needs 10 uF on its output.", "en"),
    ("The output voltage is 3.3 V and the dropout is 0.3 V.", "en"),
    ("הדאטהשיט אומר שצריך קבל של 10 מיקרופרד בפלט של הרגולטור.", "he"),
    ("קראתי ספרים על הנושא והמתח ביציאה הוא 3.3 וולט.", "he"),
])
def test_ordinary_talk_about_datasheets_and_outputs_gets_no_line(reply, lang):
    assert lines(reply, [], lang) == []


@pytest.mark.parametrize("reply", ["The library is built and the schematic is done.", "The output files are ready.", "Sheets 1 and 2 are placed."])
def test_whole_stage_words_still_trigger(reply):
    assert lines(reply, []) == ["No action ran in this reply"]
