"""A18: the first parts turn (the "Propose parts from the idea" button) carries the needed-parts list next to the request."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import turn_effects  # noqa: E402


def test_button_text_gets_the_needed_parts_list():
    ask = turn_effects.parts_turn_ask(turn_effects.PROPOSE_PARTS_TEXT, True, turn_effects.PROPOSE_PARTS_TEXT)
    assert ask.endswith(turn_effects.PROPOSE_PARTS_TEXT)
    for word in ("programming header", "charger", "cell protection", "reverse-polarity", "input AND the output cap", "(assumed)",
                 "needed:"):
        assert word in ask


def test_cell_protection_is_always_two_cards():
    note = turn_effects.PARTS_TURN_NOTE
    i = note.index("Cell protection is always TWO")
    part = note[i:note.index("In the reply", i)]
    assert "protection IC" in part and "MOSFET" in part and "8205A" in part and "DW01A" in part
    assert "reject the MOSFET card" in part and "built-in FETs" in part
    assert "external" not in note.lower()        # nothing makes the MOSFET card conditional
    assert "if the ic has" not in note.lower() and "when the ic needs" not in note.lower()


def test_other_messages_are_left_alone():
    assert turn_effects.parts_turn_ask("Propose the parts for the confirmed idea.", False, "x") == "x"   # typed by the student
    assert turn_effects.parts_turn_ask("Add a 10k pull-up", True, "y") == "y"


def test_button_and_server_use_the_same_text():
    assert f"send('{turn_effects.PROPOSE_PARTS_TEXT}'" in (ROOT / "ui/js/views/bom.js").read_text(encoding="utf-8")
    assert "turn_effects.parts_turn_ask(" in (ROOT / "scripts/serve.py").read_text(encoding="utf-8")
