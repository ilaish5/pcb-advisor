"""Live round 16/12, agent-side faults (REPORT.md top problems 4 and 8; confusions C12-C15, C19, C28, C30, C31)."""
import serve

BUTTON = "Draw the schematic from the approved parts."


def _chat(text, generated=True):
    return [{"role": "agent", "text": "The parts are approved."}, {"role": "user", "text": text, **({"generated": True} if generated else {})}]


def _draw_why(text, a, generated=True):
    chat = _chat(text, generated)
    said = serve.consent_words(chat, text, "draw")
    page = bool(said) and said != serve.consent_words(chat, text)
    return serve._draw_consent(dict(a, student_said=said) if page and not a.get("replace") else a, said,
                               serve.earlier_student_messages(chat, "draw", text), serve.previous_agent_text(chat, text))


# ---------------------------------------------------------------- 1 (C31): the page's own Draw request button is the student's request
def test_the_pages_draw_button_is_the_students_request_whatever_the_agent_quotes():
    assert serve.consent_words(_chat(BUTTON), BUTTON, "draw") == BUTTON
    assert _draw_why(BUTTON, {"student_said": "Ask the agent to write the schematic"}) == ""
    assert _draw_why(BUTTON, {}) == ""


def test_the_button_grants_draw_only_and_never_a_replace():
    assert serve.consent_words(_chat(BUTTON), BUTTON, "place") == ""
    assert serve.consent_words(_chat(BUTTON), BUTTON) == ""
    assert _draw_why(BUTTON, {"student_said": BUTTON, "replace": True}) != ""


def test_any_other_button_text_is_still_no_consent():
    other = "Draw the schematic from the approved parts, and place them."
    assert serve.consent_words(_chat(other), other, "draw") == ""
    assert _draw_why(other, {"student_said": other}) != ""
    ask = "What is wrong in sheet 01? Draw the schematic from the approved parts."
    assert _draw_why(ask, {"student_said": ask}) != ""


def test_the_same_words_typed_by_the_student_are_judged_as_before():
    assert _draw_why(BUTTON, {"student_said": BUTTON}, generated=False) == ""
