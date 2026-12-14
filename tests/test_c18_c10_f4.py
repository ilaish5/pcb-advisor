from altium import bridge
from gateway import events


def test_c10_object_and_how_far():
    seen = []
    assert events.step_object("Running jlc.py search U3 --x") == "U3"
    assert events.step_object("Reading U3.pdf") == ""
    assert events.with_progress("Searching JLC", "U3", seen, 12) == "Searching JLC for U3 (part 1 of 12)"
    assert events.with_progress("Searching JLC", "U7", seen) == "Searching JLC for U7 (part 2)"
    assert events.with_progress("Searching JLC", "U3", seen) == "Searching JLC for U3 (part 1)"
    assert events.with_progress("Working", "", seen) == "Working"


def test_c18_save_not_done_offers_the_button_and_keeps_plain_words():
    exc = bridge.SaveNotDone("I tried to save 02.SchDoc in Altium but the save did not happen.", bridge.SAVE_BY_HAND)
    assert exc.save_offer is True and "Ctrl+S" in str(exc) and "Ctrl+S" not in exc.short


def test_c18_step_body_has_short_text_and_by_hand(empty):
    import serve
    exc = bridge.SaveNotDone("I tried to save 02.SchDoc in Altium but the save did not happen.", bridge.SAVE_BY_HAND)
    code, body = serve._step_failed(empty, "s", "draw", [], "altium.draw_schematic", exc, False)
    assert body["save_offer"] is True and body["save_kind"] == "sheets"
    assert "Ctrl+S" not in body["error"] and "Ctrl+S" in body["save_by_hand"]
