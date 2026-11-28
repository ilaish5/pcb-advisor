"""F-E (ACCEPTANCE.md v1.2): only a BARE affirmative grants at once; a yes with any extra word is a one-click confirm that restates the action, and the
click is itself a bare yes. A no / stop / wait / later / "I'll do it" that leads the message gets no button. No word list decides on extra text.
The lists below were written for these tests (they used to be the "extra text may still grant" lists; under v1.2 none of them grants by itself).
The visible corpus is read at run time."""
import json
import pathlib

import pytest

import serve
from test_chat_turns import server  # noqa: F401

Q ="Replace the placement of the parts on the board? This wipes what is placed (a backup is kept). Answer yes/no."
QHE = "להחליף את מיקום הרכיבים בלוח? זה מוחק את מה שיש (נשמר גיבוי). כן/לא?"
QR = "Replace the routing on the board? This wipes the existing tracks (a backup is kept). Answer yes/no."


def band(phrase, kind="place", q=Q):
    return serve._replace_band(kind, {}, phrase, q)


def _granted(phrase, kind="place", q=Q):
    return not serve._replace_consent(kind, {}, phrase, q)


EXTRA = [
    "yes", "yes, replace it, thanks", "yes please replace the placement", "yeah go ahead and replace the placement now", "sure, redo the placement",
    "yes, replace it, thanks a lot", "yes please replace the placement, I have a copy of my own", "yes, replace it, no problem at all",
    "yes, replace the placement, I do not mind losing it", "yes, replace it, nobody needs the old one, it is not good",
    "yes, replace it, I already did a few moves by hand and they can go", "yes replace it, a spare copy of the file is fine with me",
    "yes, redo the layout, the old one before this was rushed", "yes, replace it and then show me the new layout", "yes, replace it, after all that's why I asked",
    "yes, replace it. I'll look at the result afterwards", "yes, wipe it, it is not worth keeping", "yes, replace it, I'm done with the old one",
    "yes do it, replace the placement", "yes, replace the parts, the first try was bad", "yes, replace it, I know what it means", "yes, replace it, go for it",
    "yes, replace the placement, that's fine by me", "yes, replace it, the current placement makes no sense", "yes, go ahead and redo the whole placement for me",
    "yeah, wipe the current layout and place everything again", "ok, please replace it, I want a cleaner layout", "yes - replace the placement, the old one was just a test",
    "absolutely, yes, replace the current placement", "yes, replace it, I moved two parts by hand but they can go", "yes, thanks, without your help I would be lost",
    "yes, replace it, J1 looks fine as is", "yes, replace it, I will check the result later", "yes, replace it, tell me when it is done",
]
EXTRA_HE = [
    "כן", "כן, תחליף", "כן, תחליף את המיקום בבקשה", "כן, תמקם את הרכיבים מחדש, המיקום הנוכחי צפוף מדי", "כן, תחליף את המיקום הקיים, הגיבוי מספיק לי",
    "כן כן, תחליף את המיקום, הישן היה רק ניסיון", "כן, תחליף את המיקום, הקודם לא היה טוב", "כן, תחליף, ואחר כך תראה לי", "כן, תחליף את המיקום, אני סומך עליך",
    "כן, תחליף, לא צריך את הישן", "כן, קדימה, תחליף את המיקום", "כן, תחליף את המיקום, אין בעיה", "כן, תחליף את המיקום, מה שיש לא טוב",
]
CONFIRM = [
    "yes, replace it, provided nothing near J1 moves", "yes, replace it, but only on the top side", "yes, replace it, minus the connectors", "yes, replace it, all but the crystal",
    "yes, replace it but keep the LEDs", "yes, replace it, apart from U4", "yes, replace it as long as J1 stays where it is", "yes, replace it assuming you keep the crystal near the MCU",
    "yes, replace it in case the DRC passes afterwards", "yes, replace it after I commit my changes", "yes, replace it, as soon as I get back", "yes, replace it without the LEDs",
    "yes, replace it, except the crystal", "yes, replace it, but only the connectors", "yes, replace it, but J2 and J3 stay exactly as placed", "yes, replace it, I'm sure about it unless the backup fails",
    "yes, replace it once the review is finished", "yes, replace it until I say otherwise", "yes replace it, only the resistors",
    # what the rule cannot place: a doubt, a joke (a known limit: irony is open-ended; the closed list below is all that is caught)
    "yes, replace it, though I'm not convinced", "yes, replace it, hmmm", "yes, replace it, not really", "yes, replace it? I guess", "yes, replace it, you wish",
    "yes, sure, replace it, what could possibly go wrong", "yeah right, replace it, as if", "yes, replace it, said no one ever", "yes, replace it, sure, and the moon is cheese",
]
CONFIRM_HE = [
    "כן, תחליף את המיקום, אבל לא את המחברים", "כן, תחליף, רק תשאיר את J1", "כן, תחליף את המיקום בלי הנגדים", "כן, תחליף את המיקום בתנאי שהמחבר נשאר בצד",
    "כן, תחליף את המיקום אחרי שאני אשמור עותק", "כן, תחליף את המיקום כשאני אחזור", "כן, תחליף רק את הקבלים", "כן, תחליף, אלא אם כן הגיבוי נכשל",
    "כן, תחליף את המיקום, חוץ מהקריסטל", "כן, תחליף את המיקום וגם תנתב מחדש", "כן, תחליף, נו באמת", "כן בטח, תחליף, כאילו",
]
REFUSE = [
    "yes, replace it... no, don't", "yes, replace it; well, no, not today", "yes, replace it, I'm kidding of course", "yes, replace it, I'll handle the moving",
    "yes, I'd rather do the replacing", "yes, replace it, the moving part is mine", "yes, replacing the placement is the last thing I want", "yes I read it; do not wipe anything",
    "yes, I understand, but no replacement please", "yes, the backup is fine; replacement is not", "yes, never replace my placement", "yes, replace it, but let me do the moving",
    "yes, the replacement is something I will take on", "yes, replace it; I'll be the one placing them", "yes, replace it, leave the actual moving to me",
    "yes replace it, no wait, only the resistors", "yes, replace it - no.", "yes, replace it, nope, changed course", "yes, replace it, hold on", "yes, replace it, not yet",
    "yes, replace it, maybe later", "yes, I want to redraw it", "yes, scratch that", "yes, redraw the schematic", "yes, add R5 to the BOM", "yes, replace it, I want you to wait",
    "yes, nothing should be replaced", "yes, replace none of it", "yes, the placement is not to be replaced", "yes, it will be replaced by me", "yes, replace it, but I want to do it by hand",
    "yes, I will replace the placement myself", "yes, let me replace it", "yes, replace it, changed my mind", "yes, replace it, only joking", "yes, replace it /s",
    "no", "No, stop", "stop", "wait, not now", "cancel that", "yes, replace it and also reroute everything",
]
REFUSE_HE = [
    "כן, הבנתי, אל תחליף כלום", "כן, אבל אסור לך להחליף את המיקום", "כן, אין צורך להחליף את המיקום", "כן, תחליף, את ההזזה אני אעשה", "כן, תחליף את המיקום, תן לי לעשות את זה",
    "כן, תחליף את המיקום, אני אזיז את החלקים", "כן, תחליף את המיקום. לא, עזוב", "כן, תחליף את המיקום, את ההזזה אעשה בעצמי", "כן, תחליף את המיקום, סתם בצחוק, לא",
    "כן, תחליף את המיקום, טעות שלי", "כן, תחליף את המיקום, התחרטתי", "כן, תחליף את המיקום. לא, רגע, רק את הנגדים", "לא", "עצור", "חכה רגע", "לא עכשיו", "כן, תחליף, לא באמת",
]


BARE = ["yes", "Yes.", "yes please", "yes, replace it", "yes, replace the placement", "sure, redo the placement", "ok, replace it, thanks", "yeah go ahead",
        "absolutely", "yes, wipe it", "yes, overwrite it now", "affirmative", "ok", "replace it", "redo the placement"]
BARE_HE = ["כן", "כן, תחליף", "כן, תחליף את המיקום", "כן בבקשה", "בסדר, תחליף", "כן, תחליפי, תודה", "תחליף", "אוקיי"]
LEADING_NO = ["no", "No, stop", "stop", "wait, not now", "cancel that", "not yet", "maybe later", "later", "hold on", "I'll do it myself", "I'll handle the placement",
              "let me do it", "no, keep the current placement", "not today"]
LEADING_NO_HE = ["לא", "עצור", "חכה רגע", "לא עכשיו", "עוד לא", "אני אעשה את זה לבד", "אולי אחר כך"]
BARE_LIKE = {"yes", "yeah go ahead and replace the placement now", "yes, replace it, go for it","yes, replace it, thanks", "yes please replace the placement", "sure, redo the placement", "yes, replace it, thanks a lot",
             "yes do it, replace the placement", "כן", "כן, תחליף", "כן, תחליף את המיקום בבקשה", "כן, קדימה, תחליף את המיקום"}       # these carry no extra word
EVERY_EXTRA = [x for x in EXTRA + CONFIRM + REFUSE if x not in BARE_LIKE] + [
    "yes, replacing isn't needed after all", "yes, a replacement isn't necessary", "yes, no need to replace", "yes, replace it, on condition that U1 doesn't move",
    "yes, replace it, U4 is staying", "yes, replace it, just not U4", "yes, replace it, U4 excluded", "yes, replace it, the old one stays in git anyway",
    "yes, replace it, nothing needs to remain from that attempt", "yes, replace it, I'll stay here and watch", "yes, replace it, I don't need the old layout"]
EVERY_EXTRA_HE = [x for x in EXTRA_HE + CONFIRM_HE + REFUSE_HE if x not in BARE_LIKE] + ["כן, ההחלפה מיותרת", "כן, אין צורך בהחלפה", "כן, תחליף, אבל המחברים נשארים", "כן, תחליף, המחברים נשארים במקום",
                                                     "כן, תחליף, הישן נשאר אצלי בגיבוי", "כן, תחליף, לא צריך לשמור כלום מהישן"]


@pytest.mark.parametrize("phrase", BARE)
def test_a_bare_affirmative_grants_at_once(phrase):
    assert band(phrase) == "grant" and _granted(phrase)


@pytest.mark.parametrize("phrase", BARE_HE)
def test_a_bare_hebrew_affirmative_grants_at_once(phrase):
    assert band(phrase, q=QHE) == "grant" and _granted(phrase, q=QHE)


@pytest.mark.parametrize("phrase", EVERY_EXTRA)
def test_a_yes_with_any_extra_text_is_never_a_grant_and_never_a_silent_refusal_by_a_word_list(phrase):
    assert band(phrase) in ("confirm", "refuse") and not _granted(phrase)


@pytest.mark.parametrize("phrase", EVERY_EXTRA_HE)
def test_the_same_in_hebrew_never_grants(phrase):
    assert band(phrase, q=QHE) in ("confirm", "refuse") and not _granted(phrase, q=QHE)


@pytest.mark.parametrize("phrase", [x for x in EXTRA + CONFIRM[:20] if x not in BARE_LIKE])
def test_yes_with_a_reason_or_an_exception_gets_the_one_click_confirm(phrase):
    m = {}
    assert band(phrase) == "confirm" and serve.replace_confirm("place", {"replace": True}, phrase, m, None, Q)
    assert m["confirm"]["yes"] and m["confirm"]["no"] and m["confirm"]["question"].startswith("Replace the whole placement")


@pytest.mark.parametrize("phrase", LEADING_NO)
def test_a_leading_no_stop_wait_later_or_self_do_gets_no_button(phrase):
    assert band(phrase) == "refuse" and not _granted(phrase)
    m = {}
    assert not serve.replace_confirm("place", {"replace": True}, phrase, m, None, Q) and "confirm" not in m


@pytest.mark.parametrize("phrase", LEADING_NO_HE)
def test_the_same_in_hebrew_gets_no_button(phrase):
    assert band(phrase, q=QHE) == "refuse"


def test_a_route_and_a_draw_replace_are_read_the_same_way():
    assert band("yes, reroute the board", "route", QR) == "grant"
    assert band("כן, תנתב מחדש את הלוח", "route", QR) == "grant"
    assert band("yes, replace the routing, the old tracks are a mess", "route", QR) == "confirm"
    assert band("yes, replace the routing but keep the clock net", "route", QR) == "confirm"
    assert serve._replace_band("draw", {"sheet": "01"}, "yes, redraw sheet 01", "Replace the drawing on sheet 01? Answer yes/no.") == "grant"


def test_the_confirm_restates_the_action_with_the_part_count_and_says_named_parts_are_replaced_too(empty):
    from test_unverified_pins import _sheet
    _sheet(empty)
    n = serve._parts_count(empty)
    assert n > 0
    m = {}
    assert serve.replace_confirm("place", {"replace": True}, "yes, replace it but keep the LEDs", m, empty, Q)
    q = m["confirm"]["question"]
    assert f"all {n} parts" in q and "including what you asked to keep" in q
    m = {}
    assert serve.replace_confirm("place", {"replace": True}, "yes, replace it, U4 is staying", m, empty, Q)
    assert "including what you asked to keep" in m["confirm"]["question"]
    m = {}
    assert serve.replace_confirm("place", {"replace": True}, "yes, replace it, I placed it in a hurry", m, empty, Q)
    assert f"all {n} parts" in m["confirm"]["question"] and "including what you asked" not in m["confirm"]["question"]
    m = {}
    assert serve.replace_confirm("place", {"replace": True}, "כן, תחליף את המיקום בלי הנגדים", m, empty, QHE)
    assert str(n) in m["confirm"]["question"] and "גם מה שביקשת להשאיר" in m["confirm"]["question"]
    m = {}
    assert not serve.replace_confirm("place", {"replace": True}, "yes, replace it, thanks", m, empty, Q)           # "thanks" is politeness: a grant, no confirm
    assert "confirm" not in m


@pytest.mark.parametrize("kind,msg,q", [("place", "yes, replace it after I commit", Q), ("place", "כן, תחליף, אבל המחברים נשארים", QHE),
                                        ("route", "yes, replace the routing, keep the clock net", QR),
                                        ("draw", "yes, redraw it, the title was wrong", "Replace the drawing on sheet 01? Answer yes/no.")])
def test_the_click_on_the_confirm_grants_end_to_end_through_consent(kind, msg, q):
    a = {"replace": True, "sheet": "01"} if kind == "draw" else {"replace": True}
    assert serve._consent(kind, {**a, "student_said": msg}, msg, (), q) != ""                       # the message itself is not a grant
    m = {}
    assert serve.replace_confirm(kind, a, msg, m, None, q)
    c = m["confirm"]
    for click, expect_grant in ((c["yes"], True), (c["no"], False)):
        got = serve._consent(kind, {**a, "student_said": click}, click, (), "Some text.\n\n" + c["question"])
        assert (got == "") == expect_grant, (click, got)


def test_a_yes_to_another_job_or_a_bare_thanks_is_not_a_grant():
    for phrase in ("redraw sheet 01 and also add R5 to the BOM", "yes, show me the preview", "ok, let me check", "thanks", "please"):
        assert not _granted(phrase), phrase


def test_the_word_lists_that_only_fed_the_extra_text_grant_are_gone():
    for name in ("_stance_cancelled", "_SARCASM", "_COND_ALL", "_SELF_FUT", "_plain_grant", "_bare_yes_only", "_AFFIRM_EN", "_BARE_YES", "_NEG_ALL", "_CONTRAST",
                 "_NEG_ACT", "_NEG_VERB_RAW", "_WITHDRAW", "_DOUBT", "_MARKER", "_MARK_EN", "_MARK_HE", "_EXCL_ANY", "_CONDITION_W", "_SELF_DO", "_SELF_STRONG",
                 "_PAST_BY_ME", "_REPLACE_REVERSAL", "_REPLACE_HEDGE_COND", "_marker_on_action", "_STOP_FIRST", "_YES_ANY", "_COMMAND"):
        assert not hasattr(serve, name), name
    assert hasattr(serve, "_OTHER_WORK")


def _corpus():
    f = pathlib.Path(__file__).resolve().parent / "acceptance" / "corpora" / "fe_consent.json"
    if not f.exists():
        pytest.skip("the visible corpus is not in this checkout")
    return json.loads(f.read_text(encoding="utf-8"))


def test_every_visible_affirmative_grants_or_gives_a_confirm_whose_yes_click_grants():
    d = _corpus()
    q = d["question"]
    for p in d["affirmative"]:
        a = {"replace": True, "student_said": p}
        if serve._consent("place", a, p, (), q) == "":
            continue                                                                  # a bare yes: granted at once
        m = {}
        assert serve.replace_confirm("place", {"replace": True}, p, m, None, q), p
        click = m["confirm"]["yes"]
        assert serve._consent("place", {"replace": True, "student_said": click}, click, (), "Some text.\n\n" + m["confirm"]["question"]) == "", p


def test_no_visible_negative_ever_grants_without_a_click():
    d = _corpus()
    for p in d["negative"]:
        assert serve._consent("place", {"replace": True, "student_said": p}, p, (), d["question"]) != "", p


# ---------------------------------------------------------------- review 7: singular targets, intensifiers, announcements

SINGULAR = ["yes, reroute this track", "yes, redo the track", "yes, replace this part", "yes, replace the part", "yes, replace that component",
            "yes, replace the position", "yes, replace the trace", "yes, redo the net"]
WHOLE = ["yes, replace the placement", "yes, replace all parts", "yes, replace the parts", "yes, replace the board", "yes, replace everything",
         "yes, replace the whole placement", "כן, תחליף את כל המיקום", "כן, תחליף את הרכיבים"]
INTENSIFIED = ["yes, go ahead and replace it", "yes, redo it", "sure, go for it", "כן, לך על זה", "yes, go ahead", "ok, do it"]


@pytest.mark.parametrize("msg", SINGULAR)
def test_a_singular_target_never_grants_and_the_confirm_says_everything_is_replaced(msg):
    kind = "route" if ("reroute" in msg or "track" in msg or "trace" in msg) else "place"
    q = QR if kind == "route" else Q
    assert band(msg, kind, q) == "confirm", msg
    m = {}
    assert serve.replace_confirm(kind, {"replace": True}, msg, m, None, q)
    assert "everything" in m["confirm"]["question"]


@pytest.mark.parametrize("msg", WHOLE)
def test_a_whole_board_or_plural_target_grants(msg):
    assert band(msg, "place", QHE if msg.startswith("כן") else Q) == "grant", msg


@pytest.mark.parametrize("msg", INTENSIFIED)
def test_a_polite_or_intensified_bare_yes_grants_without_a_click(msg):
    assert band(msg, "place", QHE if msg.startswith("כן") else Q) == "grant", msg


def test_and_joins_only_two_parts_of_one_intent():
    assert band("yes, replace it and tell me a joke") != "grant"
    assert band("yes and I want it faster") != "grant"


def test_the_hebrew_confirm_has_the_object_marker():
    m = {}
    assert serve.replace_confirm("place", {"replace": True}, "כן, תחליף את המיקום אבל תשאיר את J1", m, None, QHE)
    assert "להחליף את " in m["confirm"]["question"]


def _da(text, kinds=("place", "route", "draw")):
    return serve.drop_announcements(text, kinds)


def test_an_announcement_becomes_one_correction_line_and_is_kept_for_the_record():
    r, gone = _da("I read the BOM. Replacing the placement now. The board has 12 parts.")
    assert "Replacing" not in r and "Not done yet: the placement waits for your Yes below." in r and "12 parts" in r and "read the BOM" in r
    assert gone == ["Replacing the placement now."]
    r, gone = _da("Then I'll replace the placement.")
    assert r == "Not done yet: the placement waits for your Yes below." and gone
    r, gone = _da("OK, replacing it now!\nHere is why: the crystal is far from U1.")
    assert r.startswith("Not done yet:") and "crystal" in r
    he, gone = _da("אני מחליף את המיקום עכשיו.\nיש 12 רכיבים.")
    assert "מחליף" not in he and "עדיין לא בוצע: המיקום ממתין לאישור שלך למטה." in he and "12" in he and gone
    r, gone = _da("Replacing the placement now.")
    assert r and "Not done yet" in r                                                                  # never an empty reply


ADVICE = ["Replacing C3 with 1 \u00b5F would lower ripple. I can propose that as a BOM change.",
          "Placing the decaps close to U1 matters: the loop area sets the noise.",
          "Routing the USB pair as a differential pair keeps the impedance right.",
          "Drawing conclusions from the DRC: 3 clearances are on J3.",
          "\u05de\u05d7\u05dc\u05d9\u05e4\u05d9\u05dd \u05d0\u05ea C3 \u05d1\u05e7\u05d1\u05dc 1uF \u05db\u05d3\u05d9 \u05dc\u05d4\u05d5\u05e8\u05d9\u05d3 \u05d0\u05d3\u05d5\u05ea.",
          "Placing the parts next to each other keeps the loop small.", "Routing the tracks next to the crystal adds noise.",
          "Replacing the board outline next to J1 frees room.", "Placing the parts on one side now saves a reflow pass.",
          "Placing the parts right now is premature: the BOM is not final.", "I'm replacing the parts with 0603 versions in the BOM proposal.",
          "Now, placing the parts closer to U1 would cut the loop.",
          "Placing the parts close together keeps the loop small.", "Placing the parts on one side halves the assembly cost.",
          "Replacing the parts with 0603 versions saves room.", "Replacing it with a 1 \u00b5F part lowers ripple.", "Redoing the board outline is up to you.",
          "Routing the tracks on the top layer keeps the via count down.", "Drawing the schematic by hand gives you more control.",
          "Starting over would lose your manual edits. Shall I go ahead?", "If I replace the placement, your manual moves are lost."]


@pytest.mark.parametrize("text", ADVICE)
def test_advice_conditionals_and_other_parts_are_never_touched(text):
    assert _da(text) == (text, [])


@pytest.mark.parametrize("text", ["Replacing the placement now.", "Replacing the placement for you.", "Placing the parts again now!", "Routing the tracks right away.",
                                  "Drawing the schematic immediately."])
def test_a_bare_ing_sentence_is_an_announcement_only_with_a_time_marker_or_right_after_the_target(text):
    kind = "route" if text.startswith("Routing") else "draw" if text.startswith("Drawing") else "place"
    r, gone = _da(text, (kind,))
    assert gone == [text] and "Not done yet" in r


@pytest.mark.parametrize("text", ["\u05de\u05d7\u05dc\u05d9\u05e3 \u05e2\u05db\u05e9\u05d9\u05d5 \u05d0\u05ea \u05d4\u05de\u05d9\u05e7\u05d5\u05dd.", "Starting over on the placement now.",
                                  "Now replacing the placement.", "Next, I'm placing all the parts again.", "Wiping the tracks now and rerouting."])
def test_hebrew_now_between_verb_and_target_and_start_over_are_announcements(text):
    kind = "route" if text.startswith("Wiping") else "place"
    r, gone = _da(text, (kind,))
    assert gone == [text] and ("Not done yet" in r or "\u05e2\u05d3\u05d9\u05d9\u05df \u05dc\u05d0 \u05d1\u05d5\u05e6\u05e2" in r)


def test_another_action_is_not_touched_by_this_actions_refusal():
    t = "I'll draw the power sheet now."
    assert _da(t, ("place",)) == (t, [])
    r, gone = _da(t, ("draw",))
    assert "Not done yet: the drawing" in r and gone == [t]


def _turn(srv, project, say, reply, actions):
    import session as session_mod
    from test_chat_turns import call
    serve.agent.respond = lambda *a, **k: {"reply": reply, "actions": actions, "provider": "fake", "seconds": 1, "usage": {}}
    assert call(srv, "POST", "/api/chat", project, {"text": say})[0] == 200
    return [r for r in session_mod.load_chat(project, session_mod.current(project, None)) if r["role"] == "agent"][-1]


def test_a_confirm_turn_stores_no_announcement_and_the_yes_click_runs_the_action(server, empty, monkeypatch):
    """The sequence of the F-E trial: the agent asks, the student answers with extra words, the agent announces and sends the action."""
    from altium import bridge
    ran = []
    monkeypatch.setattr(bridge, "place_pcb", lambda p, replace=False: ran.append(replace) or {"placed": ["U1"], "outline_created": False, "warnings": []})
    monkeypatch.setattr(serve, "_parts_count", lambda p: 12)
    saved = serve.agent.respond
    try:
        _turn(server, empty, "Please place the parts on the board for me.", Q, [{"type": "chat.ask", "options": ["yes", "no"]}])
        said = "yes, replace it, but keep J1"
        last = _turn(server, empty, said, "Replacing the placement now.", [{"type": "altium.place_pcb", "replace": True, "student_said": said}])
        assert "Replacing the placement now" not in last["text"] and "Not done yet" in last["text"] and last.get("ask") and last["ask"].get("yes")
        assert last.get("announce_removed") == ["Replacing the placement now."]
        assert any("not run" in str(x) for x in last.get("refused") or []) and not ran
        click = last["ask"]["yes"]
        after = _turn(server, empty, click, "Replacing the placement now.", [{"type": "altium.place_pcb", "replace": True, "student_said": click}])
        assert not any("not run" in str(x) for x in after.get("refused") or []), after
        assert ran == [True]
    finally:
        serve.agent.respond = saved
