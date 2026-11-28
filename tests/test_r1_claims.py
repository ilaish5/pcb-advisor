"""R1 (W8, W9): what the agent and the approval text say about the BOM equals what the BOM reads back."""
import random

import pytest

import serve
import store
import turn_truth


def _approve(project, key, changes, **kw):
    store.propose_bom(project, key, changes, **kw)
    pid = store.proposals(project)[-1]["id"]
    store.decide(project, pid, "approved")
    return pid


def _said(project, sess="s"):
    out = []
    monkey = serve.say
    return out, monkey


# ---------------------------------------------------------------- W8 (a): a no-op card is refused at propose time
def test_w8_a_card_with_no_effective_change_is_refused_naming_the_line_and_creates_nothing(empty):
    _approve(empty, "R3", {"mpn": "RC0603-10K", "refs": ["R3", "R4"], "value": "10k"}, new=True)
    n = len(store.proposals(empty))
    for ch in ({"value": "10k"}, {"mpn": "RC0603-10K", "value": "10k"}, {"qty": 2}, {"refs": ["R3", "R4"]}):
        with pytest.raises(ValueError, match="No change: line R3 already has"):
            store.propose_bom(empty, "R3", ch)
    assert len(store.proposals(empty)) == n                    # no card, so nothing to approve


def test_w8_a_random_canary_line_and_a_real_change_still_goes_through(empty):
    rnd = random.Random(2711)
    keys = [f"C{i}" for i in rnd.sample(range(1, 90), 4)]
    for k in keys:
        _approve(empty, k, {"mpn": f"MPN-{k}", "refs": [k]}, new=True)
    k = rnd.choice(keys)
    with pytest.raises(ValueError, match=f"No change: line {k}"):
        store.propose_bom(empty, k, {"mpn": f"MPN-{k}"})
    store.propose_bom(empty, k, {"mpn": f"MPN-{k}-B"})         # a real change is a card
    assert store.proposals(empty)[-1]["status"] == "pending"


# ---------------------------------------------------------------- W8 (b): a stated BOM count is the BOM's count
def test_w8_the_27_11_sentence_is_corrected_to_the_bom_count():
    facts = {"parts": 28, "lines": 28}
    line = turn_truth.bom_state_correction("Done. The BOM now has 51 parts.", facts)
    assert "28 parts" in line and "not 51" in line
    assert turn_truth.bom_state_correction("The BOM now has 28 parts.", facts) == ""
    assert turn_truth.bom_state_correction("The BOM has 12 lines.", {"parts": 28, "lines": 12}) == ""
    assert "not 40" in turn_truth.bom_state_correction("The BOM has 40 lines.", {"parts": 28, "lines": 12})
    assert turn_truth.bom_state_correction("A 4-layer board needs 3 parts of FR4", facts) == ""        # not about the BOM
    assert turn_truth.bom_state_correction("The BOM now has 51 parts.", {}) == ""                      # unreadable BOM: never guess


def test_w8_closing_lines_carry_the_state_correction(empty):
    _approve(empty, "R3", {"mpn": "X", "refs": ["R3", "R4", "R5"]}, new=True)
    facts = serve._bom_facts(empty)
    assert facts == {"parts": 3, "lines": 1}
    lines = turn_truth.closing_lines("The BOM now has 51 parts.", [], [], [], facts=facts)
    assert len(lines) == 1 and "3 parts" in lines[0]


# ---------------------------------------------------------------- W9: the approval text is built from the read-back
def _decide_text(project, key, changes, **kw):
    store.propose_bom(project, key, changes, **kw)
    pid = store.proposals(project)[-1]["id"]
    store.decide(project, pid, "approved")
    prop = next(p for p in store.proposals(project) if p["id"] == pid)
    return serve.approval_text(project, prop, key)


def test_w9_no_library_no_schematic_the_text_names_only_the_bom(empty):
    _decide_text(empty, "U5", {"mpn": "OLD-1", "refs": ["U5"]}, new=True)
    text = _decide_text(empty, "U5", {"mpn": "NEW-2"})
    assert "updated in the BOM (mpn)" in text
    assert "library" not in text and "schematic" not in text           # none exists, so none is named


def test_w9_a_built_library_is_named_as_not_updated(empty, monkeypatch):
    _decide_text(empty, "U5", {"mpn": "OLD-1", "refs": ["U5"]}, new=True)
    monkeypatch.setattr(store, "library_manifest", lambda p: {"U5": {"built": True}})
    text = _decide_text(empty, "U5", {"mpn": "NEW-2"})
    assert "still holds the old data" in text and "part library" in text and "updated in the BOM" in text


def test_w9_a_drawn_schematic_is_named_as_not_updated_only_when_the_field_reaches_it(empty, monkeypatch):
    _decide_text(empty, "R5", {"mpn": "R-1", "refs": ["R5"], "supply": "a"}, new=True)
    monkeypatch.setattr(store, "sheet_docs", lambda p: {"Main": "Main.SchDoc"})
    assert "Altium schematic still holds" in _decide_text(empty, "R5", {"value": "4k7"})
    assert "schematic" not in _decide_text(empty, "R5", {"supply": "b"})


def test_w9_changed_but_unnamed_is_zero_the_fields_that_moved_are_listed(empty):
    _decide_text(empty, "C7", {"mpn": "A", "refs": ["C7"], "value": "1u"}, new=True)
    text = _decide_text(empty, "C7", {"mpn": "B", "value": "2u"})
    assert "mpn" in text and "value" in text


def test_w9_a_new_line_says_added(empty):
    assert "is added to the BOM" in _decide_text(empty, "C9", {"mpn": "Z", "refs": ["C9"]}, new=True)
