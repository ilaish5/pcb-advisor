"""W8 round 2: a card for a field the BOM does not store is refused, the same pending card is not made twice, and the BOM-total corrector fires on
every way of saying the total but never on a subset or on this turn's work."""
import pathlib

import pytest

import serve
import store
import turn_truth

F = {"parts": 28, "lines": 28}

WRONG = ["The BOM now has 51 parts.", "The BOM has 28 lines and 51 parts.", "Your BOM: 51 parts across 28 lines.",
         "I updated the BOM; it now has 51 parts.", "You now have 51 parts. The BOM is the list.", "There are 51 parts in the BOM now.", "BOM total: 51 parts.",
         "The BOM is now 51 parts.", "After this change the bill of materials lists 51 components.", "Total parts in the BOM: 51.",
         "With C5 the BOM comes to 51 parts.", "בפרויקט יש עכשיו 51 חלקים ב-BOM.", "The BOM now has 28 parts and 51 lines.",
         "Done. Your BOM: 51 parts across 28 lines.", "You now have 51 parts in the BOM."]
RIGHT = ["The BOM now has 28 parts.", "Your BOM: 28 parts across 28 lines.", "Total parts in the BOM: 28.", "I added 3 parts to the BOM.",
         "The BOM has 2 parts without a datasheet.", "3 lines in the BOM need an LCSC code.", "The BOM has 28 parts, 5 of them without a datasheet.",
         "I picked 51 parts for the BOM.", "Only 12 parts in the BOM have a price.", "The BOM has 28 parts and 5 lines that still need a code.",
         "Of the BOM, 40 parts are missing a datasheet.", "The BOM total is 28 parts at 3.3 V.", "Make the board 51 mm wide for the BOM review.",
         "After you approve them the BOM will have 31 parts.", "Once approved, the BOM has 31 parts on 30 lines.", "If you approve, the BOM comes to 31 parts.",
         "The cards are on the BOM page: 3 parts.", "The BOM is unchanged: 3 parts wait for your approval.", "ה-BOM לא השתנה, יש 3 חלקים מוצעים.",
         "אחרי האישור יהיו ב-BOM 31 רכיבים.", "יש 3 רכיבים חדשים שמחכים לאישור בעמוד ה-BOM."]


@pytest.mark.parametrize("text", WRONG)
def test_the_total_in_any_wording_is_corrected(text):
    assert turn_truth.bom_state_correction(text, F), text


@pytest.mark.parametrize("text", RIGHT)
def test_a_true_total_a_subset_or_this_turns_work_is_not_corrected(text):
    assert turn_truth.bom_state_correction(text, F) == "", text


def test_the_correction_line_is_added_by_closing_lines_and_the_followup_uses_the_same_call():
    assert turn_truth.closing_lines("The BOM now has 51 parts.", [], [], [], facts=F)
    src = (pathlib.Path(__file__).resolve().parent.parent / "scripts" / "serve.py").read_text(encoding="utf-8")
    body = src[src.index("def _run_followup("):]
    body = body[:body.index("\ndef _run_retry(")]
    assert "fact_lines(reply, _bom_facts(proj)" in body


def _approved(p):
    store.propose_bom(p, "R3", {"mpn": "RC0603-10K", "refs": ["R3", "R4"], "value": "10k"}, new=True)
    store.decide(p, store.proposals(p)[-1]["id"], "approved")


def test_a_field_the_bom_does_not_store_makes_no_card(empty):
    _approved(empty)
    n = len(store.proposals(empty))
    for ch in ({"count": 51}, {"mpn": "X1", "total_parts": 51}):
        with pytest.raises(ValueError) as e:
            store.propose_bom(empty, "R3", ch)
        assert "not stored" in str(e.value) and ("count" in str(e.value) or "total_parts" in str(e.value))
    assert len(store.proposals(empty)) == n


def test_the_same_pending_card_is_not_made_twice_but_another_is(empty):
    _approved(empty)
    store.propose_bom(empty, "R3", {"mpn": "RC0603-22K"})
    with pytest.raises(ValueError) as e:
        store.propose_bom(empty, "R3", {"mpn": " RC0603-22K "})
    assert "already waiting" in str(e.value)
    store.propose_bom(empty, "R3", {"mpn": "RC0603-47K"})                # a different value is a different card that replaces the older one (B10)
    assert len([p for p in store.proposals(empty) if p.get("status") == "pending"]) == 1


def test_stored_fields_still_make_cards(empty):
    _approved(empty)
    for ch in ({"note": "hello"}, {"package": "0603"}, {"qty": 3}, {"dnp": True}, {"datasheet": "x.pdf"}, {"voltage": "50V"}):
        store.propose_bom(empty, "R3", ch)


def test_the_approval_text_of_a_refused_duplicate_is_not_reached(empty):
    _approved(empty)
    pre = serve.approval_state(empty, "R3")
    p = store.propose_bom(empty, "R3", {"mpn": "A"})
    store.decide(empty, p["id"], "approved")
    assert serve.approval_text(empty, p, "R3", pre)
