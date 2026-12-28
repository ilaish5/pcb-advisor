"""H19: once the last BOM card is approved the server asks, once per chat, "Draw an example schematic?" (buttons). No engine turn follows
an approval, so the question comes from the server. Real HTTP routes on a real empty project."""
import session as session_mod
import store
from test_server import get, post, server  # noqa: F401  (server is a fixture)

Q = {"en": "Draw an example schematic?", "he": "לצייר סכמה לדוגמה?"}


def _asks(base, project):
    _, st = get(base, "/api/state", project)
    return [m for m in st["chat"] if (m.get("ask") or {}).get("question") in Q.values()], st


def _card(project, ref):
    # a part number: E2E 20/12 #4 offers to find missing part numbers first, so the draw question is asked of a BOM that has them
    return store.propose_bom(project, ref, {"value": "1k", "mpn": "0603WAF1001T5E"}, new=True)["id"]


def test_the_last_approval_asks_once_with_buttons(server, empty):
    a, b = _card(empty, "R1"), _card(empty, "R2")
    post(server, "/api/proposal", {"id": a, "decision": "approved"}, empty)
    assert _asks(server, empty)[0] == []                    # a card still waits: no question yet
    post(server, "/api/proposal", {"id": b, "decision": "approved"}, empty)
    asks, _ = _asks(server, empty)
    assert len(asks) == 1 and asks[0]["role"] == "agent"
    assert asks[0]["ask"] == {"question": Q["en"], "yes": "Yes, draw it", "no": "Not yet", "keep": "draw"}
    assert asks[0]["text"] == "Parts chosen. " + Q["en"]
    c = _card(empty, "R3")                                   # a later approval does not ask again
    post(server, "/api/proposal", {"id": c, "decision": "approved"}, empty)
    assert len(_asks(server, empty)[0]) == 1


def test_the_batch_approval_asks_once_and_not_while_a_card_waits(server, empty):
    ids = [_card(empty, f"R{i}") for i in range(1, 4)]
    post(server, "/api/proposals/batch", {"ids": ids[:2], "decision": "approved"}, empty)
    assert _asks(server, empty)[0] == []                     # R3 is still pending
    post(server, "/api/proposals/batch", {"ids": ids[2:], "decision": "approved"}, empty)
    assert len(_asks(server, empty)[0]) == 1


def test_a_rejection_of_the_last_card_asks_nothing(server, empty):
    a, b = _card(empty, "R1"), _card(empty, "R2")
    post(server, "/api/proposal", {"id": a, "decision": "approved"}, empty)
    post(server, "/api/proposal", {"id": b, "decision": "rejected"}, empty)
    assert _asks(server, empty)[0] == []                     # the question follows an approval only


def test_no_question_when_a_sheet_already_exists(server, lte):
    assert store.sheet_ids(lte)
    pid = store.propose_bom(lte, "R991", {"value": "1k"}, new=True)["id"]
    post(server, "/api/proposal", {"id": pid, "decision": "approved"}, lte)
    assert _asks(server, lte)[0] == []


def test_the_question_follows_the_chats_language(server, empty):
    _, st = get(server, "/api/state", empty)
    session_mod.append(empty, st["session"], {"ts": "2026-12-06T00:00:00", "role": "user", "text": "אני רוצה לוח קטן שמודד טמפרטורה"})
    post(server, "/api/proposal", {"id": _card(empty, "R1"), "decision": "approved"}, empty)
    asks, _ = _asks(server, empty)
    assert len(asks) == 1 and asks[0]["ask"]["question"] == Q["he"]
    assert "תצייר" in asks[0]["ask"]["yes"]                  # carries a draw word: the draw guard reads the click as the student's word


def _line(project, ref, role, **ch):
    return store.propose_bom(project, ref, {"value": "1k", "role": role, "mpn": "0603WAF1001T5E", **ch}, new=True)["id"]


FIND = {"en": "Find the missing part numbers first?", "he": "למצוא קודם את מספרי החלק החסרים?"}


def _finds(base, project):
    _, st = get(base, "/api/state", project)
    return [m for m in st["chat"] if (m.get("ask") or {}).get("question") in FIND.values()], st


def test_a7_no_question_while_a_line_holds_fewer_parts_than_its_role(server, empty):
    """A7: R1 is the 'CC1/CC2 pull-downs' card but holds one part: the question waits until the BOM matches the role."""
    a = _line(empty, "R1", "CC1/CC2 pull-downs")
    post(server, "/api/proposal", {"id": a, "decision": "approved"}, empty)
    assert _asks(server, empty)[0] == []
    b = _line(empty, "R2", "CC1/CC2 pull-downs")             # the second part arrives: the BOM matches its role
    post(server, "/api/proposal", {"id": b, "decision": "approved"}, empty)
    assert len(_asks(server, empty)[0]) == 1


def test_a13_lines_without_a_part_number_are_said_before_the_question(server, empty):
    """A13: the student hears which lines have no part number, and which of them become placeholders, before the draw question."""
    """E2E 20/12 #4: ... and the offer is to find them first (the BOM's Next rule), never "Parts chosen. Draw an example schematic?"."""
    a = _line(empty, "R1", "pull-up", package="0603", mpn="")         # no part number but a generatable package: a real part
    b = _line(empty, "R2", "pull-up")
    c = _line(empty, "C1", "decoupling", value="1uF (assumed)", mpn="")       # no part number and no package: a placeholder
    post(server, "/api/proposals/batch", {"ids": [a, b, c], "decision": "approved"}, empty)
    asks, st = _asks(server, empty)
    finds, _ = _finds(server, empty)
    note = [m["text"] for m in st["chat"] if "no part number" in m.get("text", "")]
    assert asks == [] and len(finds) == 1 and len(note) == 1
    assert note[0].startswith("2 BOM line(s) have no part number yet: R1, C1.")
    assert "the ones with no package either are drawn as placeholders, without a real symbol: C1." in note[0]
    assert finds[0]["ask"] == {"question": FIND["en"], "yes": "Find the missing part numbers (2)", "no": "Draw the schematic anyway", "keep": "draw"}


def test_a13_a_line_with_a_package_is_not_called_a_placeholder(server, empty):
    a = _line(empty, "R1", "pull-up", package="0603", mpn="")
    post(server, "/api/proposal", {"id": a, "decision": "approved"}, empty)
    _, st = _asks(server, empty)
    note = [m["text"] for m in st["chat"] if "no part number" in m.get("text", "")]
    assert note == ["1 BOM line(s) have no part number yet: R1. I can search JLC for them before we draw. Find the missing part numbers first?"]


def test_a7_a_non_passive_line_that_is_short_holds_the_question_and_says_so(server, empty):
    """A7 (D1 'for 4 LEDs' holding only D1): the question waits, one line names D1, and the question comes once D2-D4 are approved."""
    # a card this short is refused when proposed now; the BOM reaches this state from older data or an engine that wrote the line itself
    store.append(empty, "bom-log.jsonl", {"ts": 1, "by": "test", "line": "D1", "reason": "", "changes": {"role": "status LEDs (x4)", "refs": ["D1"], "value": "red", "mpn": "XL-1608UOC"}})
    a = _card(empty, "R1")
    post(server, "/api/proposal", {"id": a, "decision": "approved"}, empty)
    asks, st = _asks(server, empty)
    notes = [m["text"] for m in st["chat"] if "role says" in m.get("text", "")]
    assert asks == [] and notes == ["D1: the role says 4 parts, the lines with this role hold 1. Add the missing parts and I'll ask about the drawing."]
    b = _card(empty, "R2")
    post(server, "/api/proposal", {"id": b, "decision": "approved"}, empty)
    asks, st = _asks(server, empty)
    assert asks == [] and len([m for m in st["chat"] if "role says" in m.get("text", "")]) == 1      # same short set: not said again
    more = store.propose_bom(empty, "D2", {"value": "red", "role": "status LEDs (x4)", "refs": ["D2", "D3", "D4"], "mpn": "XL-1608UOC"}, new=True)["id"]
    post(server, "/api/proposal", {"id": more, "decision": "approved"}, empty)
    assert len(_asks(server, empty)[0]) == 1


def test_a7_a_role_split_over_two_lines_does_not_say_one_line_holds_the_total(server, empty):
    """D1 holds D1, D2 holds D2 and D3, same role of 4 LEDs: the text counts the lines of the role (3), never "the line holds 3"."""
    for k, refs in (("D1", ["D1"]), ("D2", ["D2", "D3"])):
        store.append(empty, "bom-log.jsonl", {"ts": 1, "by": "test", "line": k, "reason": "", "changes": {"role": "status LEDs (x4)", "refs": refs, "value": "red"}})
    a = _card(empty, "R1")
    post(server, "/api/proposal", {"id": a, "decision": "approved"}, empty)
    asks, st = _asks(server, empty)
    notes = [m["text"] for m in st["chat"] if "role says" in m.get("text", "")]
    assert asks == [] and len(notes) == 1
    assert "D1: the role says 4 parts, the lines with this role hold 3." in notes[0] and "the line holds" not in notes[0]
