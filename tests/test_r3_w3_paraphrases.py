"""R3 / W3 round 2: paraphrases of "no battery" are caught, and the consistent twins stay free of conflicts."""
import pytest

import idea_conflicts as ic


def _find(a, b):
    return ic.find([{"topic": "Power", "text": a}, {"topic": "Features", "text": b}])


@pytest.mark.parametrize("a,b", [
    ("Only bus-powered (USB).", "Runs from a CR2032 for two years."),
    ("USB power only - batteries are not allowed.", "A Li-ion pack powers it on the road."),
    ("The board gets its power solely from the USB port.", "It records the date and time of each event even after a power loss."),
    ("Powered exclusively from the USB-C connector.", "The real-time clock keeps counting while the board is unplugged."),
    ("USB-powered only.", "An 18650 cell holder sits on the board."),
    ("Batteries are forbidden by the customer.", "A CR2032 backs the RTC."),
])
def test_the_paraphrase_is_a_conflict(a, b):
    assert _find(a, b), (a, b)


@pytest.mark.parametrize("a,b", [
    ("USB-C only, no battery.", "The RTC is set by the PC at every connection."),
    ("The board has a battery.", "The RTC keeps time."),
    ("USB power for the logger; a CR2032 backs the RTC.", "RTC keeps time while unplugged."),
    ("Board 60 x 40 mm max.", "A CR2032 holder (20 mm) on the back."),
    ("Powered from USB or a LiPo.", "A battery gauge reports the charge."),
])
def test_the_consistent_twins_stay_clean(a, b):
    assert not _find(a, b), (a, b)
