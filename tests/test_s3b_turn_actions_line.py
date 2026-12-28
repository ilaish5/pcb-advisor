"""S4: a reply that names a stage artifact gets a line of fact from the turn's records (never a judgement of the wording)."""
import sys

import pytest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import turn_truth as tt


def lines(reply, applied, lang="en"):
    return tt.closing_lines(reply, applied, [], [], False, lang, first_reply=True)


def test_en_claim_with_nothing_applied_says_nothing_ran():
    assert lines("I drew the schematic and the board is routed, DRC is clean.", []) == ["No action ran in this reply"]


def test_en_real_actions_get_no_line_the_chips_list_them():
    assert lines("The schematic is drawn and DRC is clean.", ["altium.draw_schematic:1", "altium.run_drc"]) == []


def test_he_claim_nothing_applied():
    assert lines("ציירתי את הסכמה והלוח מנותב", [], "he") == ["לא רצה שום פעולה בתשובה הזו"]


def test_he_real_actions_get_no_line():
    assert lines("הסכמה צוירה", ["altium.draw_schematic:1"], "he") == []


def test_plain_talk_has_no_line():
    assert lines("Sure, which voltage do you want for the sensor?", []) == []


def test_bom_cards_are_an_action_not_nothing():
    assert lines("I listed the library parts.", ["bom.propose:R1"]) == []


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


@pytest.mark.parametrize("reply", ["The library is built and the schematic is done.", "The output files are generated.", "Sheets 1 and 2 are placed."])
def test_whole_stage_words_still_trigger(reply):
    assert lines(reply, []) == ["No action ran in this reply"]


NOT_DONE_REAL = [      # from the public frozen project's chat: stage words, but not work stated as done
    "Next: if the BOM looks right to you, ask me to draw the schematic.",
    "Next: press **Draw in Altium** on the Schematic page, redraw it by hand in Altium, or tell me to draw it.",
    "None of the 28 parts has a symbol or footprint in your project library",
    "This wipes what is placed now (a backup is kept).",
    "The schematic is not drawn yet.",
    "You can ask me to route the board when you are ready.",
    "Should I run DRC?",
    "לחץ על הכפתור כדי לצייר את הסכמה.",
    "הלוח עדיין לא מנותב.",
]
DONE_REAL = [
    "Approved. U5 is updated in the BOM, on the schematic label and in the library.",
    "The parts are placed, with **4 warnings**.",
    "I've routed the board and DRC is clean.",
    "ERC passes and the schematic is updated.",
    "ה-DRC נקי והלוח מנותב.",
    "הנחתי את החלקים וצייתי את הסכמה.".replace("צייתי", "ציירתי"),
]


@pytest.mark.parametrize("reply", NOT_DONE_REAL)
def test_future_instruction_question_and_negation_get_no_line(reply):
    assert lines(reply, []) == []


@pytest.mark.parametrize("reply", DONE_REAL)
def test_work_stated_as_done_with_nothing_applied_gets_the_line(reply):
    assert lines(reply, []) != [] and "orrection" not in lines(reply, [])[0]


def test_same_sentence_only():
    assert lines("The schematic is on the Schematic page. I ran out of time to explain.", []) == []


def test_retry_and_follow_up_paths_never_add_the_line():
    """closing_lines is called by a retry round without first_reply: the exchange already holds the turn's actions."""
    assert tt.closing_lines("The parts are placed, with 4 warnings.", [], [], [], False, "en") == []
    assert tt.closing_lines("The parts are placed, with 4 warnings.", [], [], [], False, "en", first_reply=True) == ["No action ran in this reply"]


def _stand_in(monkeypatch, reply, actions):
    import serve

    def respond(model, message, history, backend=None, timeout=None, on_event=None, cancel=None, **_kw):
        return {"reply": reply, "actions": actions, "steps": [], "provider": "fake", "seconds": 1, "usage": {}}

    monkeypatch.setattr(serve.agent, "respond", respond)


def _last_agent(project):
    import session as session_mod
    sess = session_mod.current(project, None)
    return [r for r in session_mod.load_chat(project, sess) if r["role"] == "agent"][-1]


from test_chat_turns import call, server  # noqa: E402,F401


def test_route_a_fresh_false_done_reply_ends_with_the_line(server, empty, monkeypatch):
    _stand_in(monkeypatch, "I drew the schematic and the board is routed.", [])
    code, _ = call(server, "POST", "/api/chat", empty, {"text": "go on"})
    assert code == 200 and _last_agent(empty)["text"].endswith("No action ran in this reply")


def test_route_a_done_reply_after_an_applied_action_has_no_line(server, empty, monkeypatch):
    _stand_in(monkeypatch, "The idea description is updated, and the schematic is ready to draw next time.",
              [{"type": "idea.describe", "text": "A small sensor board"}])
    code, _ = call(server, "POST", "/api/chat", empty, {"text": "describe it"})
    rec = _last_agent(empty)
    assert code == 200 and rec["applied"] and "No action ran" not in rec["text"]
