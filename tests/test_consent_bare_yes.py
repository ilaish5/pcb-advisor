"""Dead end 2: "Shall I place the parts?" answered with a bare yes (typed, or the generic Yes quick reply) was refused, so the agent looped.
A bare yes now grants place / route when the agent's last question asked about exactly that action (as _asked_replace does for replace).
A negation, wait, later, "I'll do it", extra words, or a yes to a question about another action grants nothing (F-E, ACCEPTANCE.md v1.2)."""
import pytest

import serve

PLACE_Q = "I have the parts and the outline. Shall I place the parts on the board?"
ROUTE_Q = "The parts are placed. Should I route the board now?"


def grant(kind, reply, question, said=None):
    return serve._consent(kind, {"student_said": said if said is not None else reply}, reply, [], question) == ""


@pytest.mark.parametrize("reply", ["yes", "Yes", "yes!", "Yes please", "ok", "okay, go ahead", "sure", "yes, place them", "go ahead and place", "do it", "כן", "כן בבקשה", "בסדר"])
def test_a_bare_yes_to_the_place_question_grants_place(reply):
    q = PLACE_Q if reply[0].isascii() else "האם למקם את הרכיבים על הלוח?"
    assert grant("place", reply, q)


@pytest.mark.parametrize("reply", ["yes", "ok go ahead", "yes, route it", "yes please", "כן"])
def test_a_bare_yes_to_the_route_question_grants_route(reply):
    q = ROUTE_Q if reply[0].isascii() else "לנתב את הלוח עכשיו?"
    assert grant("route", reply, q)


def test_the_generic_quick_reply_after_a_structured_ask_grants_it():
    chat = [{"role": "user", "text": "what next?"},
            {"role": "agent", "text": "The parts are ready.", "ask": {"question": "Shall I place the parts?", "yes": "Yes", "no": "No"}},
            {"role": "user", "text": "Yes"}]
    prev = serve.previous_agent_text(chat, "Yes")
    assert serve._consent("place", {"student_said": "Yes"}, serve.consent_words(chat, "Yes"), serve.earlier_student_messages(chat, "place", "Yes"), prev) == ""


@pytest.mark.parametrize("reply", ["no", "No", "wait", "not yet", "later", "maybe later", "I'll do it myself", "yes, I'll do it myself", "yes but wait",
                                   "yes, but don't", "stop", "cancel", "yes, but keep C1 where it is", "yes because it is faster",
                                   "yes?", "yes or no", "let me do it", "לא", "אחר כך", "אני אעשה את זה", "כן, אבל חכה", "חכה"])
def test_negations_waits_and_extra_words_never_grant_through_a_yes(reply):
    q = PLACE_Q if reply[0].isascii() else "האם למקם את הרכיבים על הלוח?"
    assert not grant("place", reply, q)


def test_a_yes_to_a_question_about_another_action_does_not_grant_this_one():
    assert not grant("place", "yes", ROUTE_Q)
    assert not grant("route", "yes", PLACE_Q)
    assert not grant("route", "כן", "האם למקם את הרכיבים על הלוח?")
    assert not grant("place", "yes", "Shall I draw the schematic?")
    assert not grant("place", "yes", "Should I place and route the board?"), "a question that names two actions grants neither with one yes"


def test_a_question_that_leaves_the_choice_to_the_student_is_not_an_instruction():
    assert not grant("place", "yes", "Do you want to place the parts yourself, or should I?")
    assert not grant("place", "yes", "")
    assert not grant("place", "yes", "I placed nothing yet. The parts are ready.")      # no question at all


def test_only_the_last_question_counts_and_a_stale_one_is_not_answered():
    assert not grant("place", "yes", PLACE_Q + " By the way, do you want the BOM exported?")
    assert grant("place", "yes", "The BOM is exported. " + PLACE_Q)


def test_the_message_before_the_agent_s_question_never_carries_over():
    chat = [{"role": "agent", "text": PLACE_Q}, {"role": "user", "text": "hmm"}, {"role": "agent", "text": "Take your time."}, {"role": "user", "text": "yes"}]
    assert serve.previous_agent_text(chat, "yes") == "Take your time.", "the agent's last message is the one that was answered"
    assert serve._consent("place", {"student_said": "yes"}, "yes", [], "Take your time.") != ""


def test_a_wrong_or_missing_quote_still_refuses():
    assert serve._consent("place", {"student_said": "place the parts"}, "yes", [], PLACE_Q) != "", "the quote must be the student's own words"
    assert serve._consent("place", {"student_said": "yes"}, "yes", [], PLACE_Q) == ""


def test_draw_and_replace_are_unchanged_by_it():
    assert serve._consent("place", {"student_said": "yes", "replace": True}, "yes", [], PLACE_Q) != "", "no replace without its own question"
    said = "please place the parts for me"
    assert serve._consent("place", {"student_said": said}, said, [], "") == ""
