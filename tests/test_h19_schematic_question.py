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
    return store.propose_bom(project, ref, {"value": "1k"}, new=True)["id"]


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
