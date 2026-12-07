"""P11 (A9, A8): the reply states the card count the page shows; a text-only follow-up is not reported as "not run" for a question,
and "nothing ran" is never shown under a reply that proposed cards."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import turn_truth as tt


def cards(n):
    return [f"bom.propose:R{i}" for i in range(n)]


def test_the_first_sentence_says_the_number_of_cards_created():
    out = tt.fix_card_counts("I've proposed 14 cards for the idea.", cards(13), [])
    assert out == "I've proposed 13 cards for the idea."
    assert tt.fix_card_counts("I've proposed 13 cards.", cards(13), []) == "I've proposed 13 cards."
    assert tt.fix_card_counts("I've proposed 3 cards.", cards(1), []) == "I've proposed 1 card."


def test_ambiguous_or_promise_sentences_are_left_for_the_correction_line():
    for reply in ("I've proposed 14 cards in total.", "I've proposed 14 cards and 2 lines.",
                  "The remaining 3 cards I will add in my next reply."):
        assert tt.fix_card_counts(reply, cards(13), []) == reply, reply
    assert "not 14" in tt.card_correction("I've proposed 14 cards in total.", cards(13), [])


def test_a_card_replaced_in_the_same_turn_is_not_counted():
    applied = ["bom.propose:C1", "bom.propose:C1", "bom.propose:R1"]      # three records, the page shows two cards
    assert tt.fix_card_counts("I've proposed 3 cards.", applied, [], live=2) == "I've proposed 2 cards."
    assert tt.n_cards(applied, [], 2) == 2 and tt.n_cards(applied, [], None) == 3
    lines = tt.closing_lines("I've proposed 3 cards in total. I'll add more in my next reply.", applied, [], [], live=2)
    assert any("created 2 BOM cards, not 3" in x for x in lines), lines


def test_nothing_ran_is_never_said_under_cards():
    line = tt.stopped_line([], cards(13), "I'll add more in my next reply.", proposals=[])
    assert line.startswith("(Done: 13 BOM cards proposed") and "nothing ran" not in line
    assert "1 BOM card proposed" in tt.stopped_line([], cards(1), "I'll add more in my next reply.")
    assert "nothing ran" in tt.stopped_line([], [], "I'll add more in my next reply.")


def test_cards_on_page_counts_only_cards_not_withdrawn(monkeypatch):
    import serve
    rows = [{"id": "a", "kind": "bom", "status": "rejected"}, {"id": "b", "kind": "bom", "status": "pending"},
            {"id": "c", "status": "approved"}, {"id": "d", "kind": "net_current", "status": "pending"}]
    monkeypatch.setattr(serve.store, "proposals", lambda project: rows)
    assert serve._cards_on_page("p", ["a", "b", "c", "d"]) == 2
    monkeypatch.setattr(serve.store, "proposals", lambda project: 1 / 0)
    assert serve._cards_on_page("p", ["a"]) is None


def test_a_net_or_diagram_proposal_is_not_counted_as_a_bom_card():
    line = tt.stopped_line([], ["net.set_current:VBUS"], "I'll add more in my next reply.", proposals=["p1"])
    assert "BOM card" not in line, line
    lines = tt.closing_lines("I'll add more in my next reply.", ["net.set_current:VBUS"], ["p1"], [])
    assert lines and all("BOM card" not in x for x in lines), lines


def test_a_breakdown_with_a_total_later_is_left_alone():
    reply = "- Power: added 3 cards (U2, C1, C2)\nIn total I proposed 14 cards."
    assert tt.fix_card_counts(reply, cards(13), []) == reply
    assert "created 13 BOM cards" in tt.card_correction(reply, cards(13), [])
    two = "I've proposed 3 cards for power. I've proposed 10 cards for the MCU."
    assert tt.fix_card_counts(two, cards(13), []) == two


def test_the_noun_follows_the_number_both_ways():
    assert tt.fix_card_counts("I've proposed 1 card.", cards(3), []) == "I've proposed 3 cards."
    assert tt.fix_card_counts("I've proposed 1 proposal.", cards(3), []) == "I've proposed 3 proposals."
    assert tt.fix_card_counts("I've proposed 4 cards.", cards(1), []) == "I've proposed 1 card."


def test_dropped_actions_are_named_in_plain_words():
    assert tt.dropped_words(["netlist.write", "bom.propose", "bom.delete", "zzz.unknown"]) == "writing the sheet, BOM cards, a change"
