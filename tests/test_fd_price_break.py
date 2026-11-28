"""F-D: a price tied to a quantity must be the supply log's price for that qty break."""
import turn_truth

FACTS = {"parts": 5, "lines": 2, "prices": [{"unit_price": 0.0412, "qty_break": 10, "mpn": "RC0603FR-0710KL"}]}


def test_a_price_at_5_boards_that_came_from_the_10_piece_break_is_corrected():
    out = turn_truth.closing_lines("At 5 boards the 10k resistor costs $0.0412 each.", [], [], [], facts=FACTS)
    assert out and "break of 10" in out[0] and "not at 5" in out[0]


def test_the_matching_break_and_unrelated_prices_pass():
    assert turn_truth.closing_lines("At 10 pcs the 10k resistor costs $0.0412 each.", [], [], [], facts=FACTS) == []
    assert turn_truth.closing_lines("At 5 boards the total is $12.50.", [], [], [], facts=FACTS) == []
    assert turn_truth.closing_lines("At 5 boards it costs $0.0412.", [], [], [], facts={"parts": 1, "lines": 1}) == []
