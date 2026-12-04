"""R1 (W8, W9): what the agent and the approval text say about the BOM equals what the BOM reads back."""
import random

import pytest

import background
import serve
import sources
import store
import turn_truth


def _approve(project, key, changes, **kw):
    store.propose_bom(project, key, changes, **kw)
    pid = store.proposals(project)[-1]["id"]
    store.decide(project, pid, "approved")
    return pid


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
    assert (facts["parts"], facts["lines"]) == (3, 1)
    lines = turn_truth.closing_lines("The BOM now has 51 parts.", [], [], [], facts=facts)
    assert len(lines) == 1 and "3 parts" in lines[0]


# ---------------------------------------------------------------- W9: the approval text is built from the read-back
def _decide_text(project, key, changes, **kw):
    """The approval through the real path (decide_and_note): the chat line the student reads."""
    import session as session_mod
    store.propose_bom(project, key, changes, **kw)
    pid = store.proposals(project)[-1]["id"]
    serve.decide_and_note(project, "main", pid, "approved", redraw_now=False)
    return [m for m in session_mod.load_chat(project, "main") if m.get("role") == "agent"][-1]["text"]


def test_w9_no_library_no_schematic_the_text_names_only_the_bom(empty):
    _decide_text(empty, "U5", {"mpn": "OLD-1", "refs": ["U5"]}, new=True)
    text = _decide_text(empty, "U5", {"mpn": "NEW-2"})
    assert "updated in the BOM (mpn)" in text and "OLD-1" not in text
    assert "library" not in text and "schematic" not in text           # none exists, so none is named


def test_w9_a_built_library_is_named_as_not_updated(empty, monkeypatch):
    _decide_text(empty, "U5", {"mpn": "OLD-1", "refs": ["U5"]}, new=True)
    monkeypatch.setattr(store, "library_manifest", lambda p: {"U5": {"built": True}})
    text = _decide_text(empty, "U5", {"mpn": "NEW-2"})
    assert "still holds the old data" in text and "part library" in text and "updated in the BOM" in text


def test_w9_a_drawn_schematic_is_named_as_not_updated_only_when_the_field_reaches_it(empty, monkeypatch):
    _decide_text(empty, "R5", {"mpn": "R-1", "refs": ["R5"], "lcsc": "C1"}, new=True)
    monkeypatch.setattr(store, "sheet_docs", lambda p: {"Main": "Main.SchDoc"})
    assert "Altium schematic still holds" in _decide_text(empty, "R5", {"value": "4k7"})
    assert "schematic" not in _decide_text(empty, "R5", {"lcsc": "C2"})


def test_w9_changed_but_unnamed_is_zero_the_fields_that_moved_are_listed(empty):
    _decide_text(empty, "C7", {"mpn": "A", "refs": ["C7"], "value": "1u"}, new=True)
    text = _decide_text(empty, "C7", {"mpn": "B", "value": "2u"})
    assert "mpn" in text and "value" in text


def test_w9_a_new_line_says_added(empty):
    assert "is added to the BOM" in _decide_text(empty, "C9", {"mpn": "Z", "refs": ["C9"]}, new=True)


# ---------------------------------------------------------------- W16: a page cite is a source only when its quote is on that page
def _pdf(project, name, pages):
    d = sources.folder_of(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(b"%PDF-1.4 stub")
    (d / (name + ".txt")).write_text("".join(pages), encoding="utf-8")


QUOTE = "The cathode is marked with a green line on the package"


def test_w16_a_blank_scanned_page_is_file_only_its_twin_with_text_is_a_source(empty):
    _pdf(empty, "scan.pdf", ["Front page text of the datasheet", "", "Third page"])            # page 2 is a scan: no text
    _pdf(empty, "twin.pdf", ["Front page text of the datasheet", QUOTE + " and the anode is the other side", "Third page"])
    blank = background.check_one(empty, "scan.pdf", "p. 2")
    assert blank["status"] == "file_only" and "page 2" in blank["reason"] and "not read" in blank["reason"]
    assert background.check_one(empty, "scan.pdf", f'p. 2, "{QUOTE}"')["status"] == "file_only"      # a quote cannot be on a page with no text
    assert background.check_one(empty, "twin.pdf", f'p. 2, "{QUOTE}"')["status"] == "ok"
    assert background.check_one(empty, "twin.pdf", "p. 2")["status"] == "file_only"                  # a page with no quote proves nothing


def test_w16_a_quote_from_another_page_is_not_found_on_this_one(empty):
    _pdf(empty, "ds.pdf", ["Page one has the pin table with enough words here", QUOTE + " and the anode is the other side"])
    # B2 (378ab2f): a quote that is on another page of the file is no longer "not found" (the printed page number differs from the PDF index);
    # it is ok and says where it is. "Not found" is only for a quote that is nowhere in the file.
    moved = background.check_one(empty, "ds.pdf", f'p. 1, "{QUOTE}"')
    assert moved["status"] == "ok" and moved["found_page"] == 2 and moved["cited_page"] == 1
    assert background.check_one(empty, "ds.pdf", 'p. 1, "This sentence is nowhere in this document at all"')["status"] == "not_found"
    assert background.check_one(empty, "ds.pdf", f'page 2, "{QUOTE}"')["status"] == "ok"
    past = background.check_one(empty, "ds.pdf", f'p. 9, "{QUOTE}"')       # past the end of the file: B2 finds a long quote elsewhere and says so
    assert past["status"] == "ok" and past["found_page"] == 2 and past["cited_page"] == 9
    assert background.check_one(empty, "ds.pdf", 'p. 9, "This sentence is nowhere in this document at all"')["status"] == "file_only"


def test_w16_a_file_with_no_page_breaks_never_confirms_a_page(empty):
    d = sources.folder_of(empty)
    d.mkdir(parents=True, exist_ok=True)
    (d / "n.md").write_text(QUOTE + " and more words", encoding="utf-8")
    assert background.check_one(empty, "n.md", f'p. 1, "{QUOTE}"')["status"] == "file_only"
    assert background.check_one(empty, "n.md", f'"{QUOTE}"')["status"] == "ok"                       # no page named: the old rule


def test_w16_page_numbers_are_read_in_every_usual_form():
    assert background.cited_pages("p. 2") == [2] and background.cited_pages("pp. 3-4, Pins") == [3, 4]
    assert background.cited_pages("page 7") == [7] and background.cited_pages("Pin configuration") == []


def test_w8_through_apply_actions_a_qty_card_the_line_already_has_is_refused_with_the_line_and_the_field(empty):
    _approve(empty, "C10", {"mpn": "CAP-1", "refs": ["C10", "C11"]}, new=True)
    n = len(store.proposals(empty))
    applied, proposals, refused = serve.apply_actions(empty, [
        {"type": "bom.propose", "line": "C10", "changes": {"qty": 2}, "reason": "count"},
        {"type": "bom.propose", "line": "C10", "changes": {"mpn": "CAP-1"}, "reason": "same"}], allow_auto=True)
    assert not proposals and not [a for a in applied if a.startswith("bom.propose")]
    assert len(refused) == 2 and all("line C10" in r and "No change" in r for r in refused)
    assert "qty = 2" in refused[0] and "mpn = CAP-1" in refused[1]
    assert len(store.proposals(empty)) == n                                # no card, so nothing was auto-approved either


def test_w8_a_sentence_with_work_and_a_state_count_is_still_corrected():
    facts = {"parts": 28, "lines": 20}
    line = turn_truth.bom_state_correction("I added the caps, so the BOM now has 51 parts.", facts)
    assert "28 parts" in line


def test_w9_a_library_record_the_approval_wrote_is_named_and_an_unstored_field_is_said(empty):
    _decide_text(empty, "U7", {"mpn": "A-1", "refs": ["U7"]}, new=True)
    store.propose_bom(empty, "U7", {"mpn": "A-2"}, library={"symbol": "SYM-A2", "footprint": "FP-A2"})
    pid = store.proposals(empty)[-1]["id"]
    serve.decide_and_note(empty, "main", pid, "approved", redraw_now=False)
    import session as session_mod
    text = [m for m in session_mod.load_chat(empty, "main") if m.get("role") == "agent"][-1]["text"]
    assert "updated in the BOM (mpn)" in text and "library record of the line changed too" in text and "symbol" in text


def test_w9_approving_a_card_that_became_a_no_op_after_it_was_proposed_says_nothing_changed(empty):
    _decide_text(empty, "C3", {"mpn": "X-1", "refs": ["C3"], "value": "1u"}, new=True)
    store.propose_bom(empty, "C3", {"value": "2u"})
    pid = store.proposals(empty)[-1]["id"]
    store.append(empty, "bom-log.jsonl", {"ts": store.now_ms(), "by": "student", "line": "C3", "changes": {"value": "2u"}})       # the student made the same edit meanwhile
    serve.decide_and_note(empty, "main", pid, "approved", redraw_now=False)
    import session as session_mod
    assert "already had these values, so nothing changed" in [m for m in session_mod.load_chat(empty, "main") if m.get("role") == "agent"][-1]["text"]
