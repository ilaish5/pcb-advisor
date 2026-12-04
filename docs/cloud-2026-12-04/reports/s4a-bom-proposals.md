# Stream 4a: BOM proposals (B11, B10, B9)

Branch `claude/cloud-s4a-bom-proposals`. Commits: `9314fea` (source + new tests, all three ids), `0a72a23` (two old tests that followed the intended change).
**Deviation:** the three ids share one mechanism in `propose_bom`/`_decide`, so they are ONE source commit, not three.

## B11 FIXED
Reproduction (real HTTP handler, in-process, seeded project `lte-tracker`; engine stubbed to answer one `/api/chat` turn with two cards: `bom.propose C100 remove [C35]` and `bom.propose C200 new refs [C35]`; each order clicked through `/api/proposal`). Base output, where C35 ends:
- A+ then B+: C200 (ok). B+ then A+: B refused at the click ("C35 is already on line C100"), then A+ leaves **C35 on no line**.
- **A+ then B-: C35 on no line. B- then A+: no line.** B+ then A-: B refused at click, C35 stays on C100. A-,B+: B refused. Rejects only: C100.
Rule now: cards of one move are linked (`needs`); approving or rejecting either decides both, removal first; checked before anything is written. After every click C35 is on exactly one line.
Page: each card shows "One move: … Approving or rejecting either decides both" (one line in `ui/js/chat.js`, two places: the card and the delete card). "Approve all" refuses such a card (a delete is never approved in bulk).
Test: `tests/test_bom_proposals_s4a.py::test_b11_*` (6 orders parametrised + note + batch). Fail on base: 12 of 14 tests in the file fail (the two A-/B- order cases pass on base, both rejected).

## B10 FIXED
Rule chosen: **the newer card replaces the older pending cards of the same line; the older shows "Replaced" (`rejected` by `superseded`, which the page already draws).** Nothing of the older card is carried over (merging was tried: an older supplier code leaked into a newer part number, `test_order_check` caught it). A newer card that says "as it is now" also withdraws the older one. Simpler and always true: one waiting card per line.
Test: `test_b10_*`. Base: both fail. Screenshots `docs/cloud-2026-12-04/shots/b10-b11-{before,after}-{1440,1366,1024}.png` (after at 1440 and 1366 shows "Replaced" and "One move"; at 1024 the chat is collapsed so "Replaced" is not in view).

## B9 FIXED
A card putting a designator held by another line is now refused when PROPOSED ("C35 is on line C100 already … propose taking it off first") unless a waiting card takes it off (then the two are one move, B11). Two waiting cards adding the same designator: the second is refused at proposal. Test: `test_b9_*` (route `/api/bom/propose` and a chat turn). Base: both fail.
Product change: the old test `test_a_card_that_reuses_a_designator…` expected the refusal at the click; now it comes from `propose_bom` (message names both lines). `test_w8_round2`: 2 pending → 1 (B10). Both in `0a72a23`; the assertion lines changed are those two.

## Review round (parent's two gaps)
Merged `origin/claude/new-session-d2g148` first (clean).
1. **Undo of a move FIXED.** The cards decided together record `together` (an event in proposals.jsonl, not re-derived from `needs`). `/api/undo` of either card undoes both (new-line card first, then the removal comes back); if one cannot be undone, nothing stays written (logs cut back to their sizes before) and the 409 names both cards. The chat note names both ids. Tests: `test_b11_undo_of_a_move_undoes_both_cards_whichever_is_clicked[A|B]`, `test_b11_an_undo_that_cannot_be_done_for_both_writes_nothing`; C35 on exactly one line after every click. Fail on base (store/serve/ui reverted to the previous commit): all 3.
2. **B10 nothing lost silently FIXED.** The result of the newer propose that the agent reads now says "(replaced the waiting card <id>, which set package = 0402; propose that again if it is still wanted)"; the replaced card records `replaced_by`. The page already shows a separate line "Replaced: N older change (a newer one took its place)" for such cards (chat.js `propsHTML`), not "Rejected", so no further page change. Test `test_b10_the_agent_is_told_…`: fails on base.
Run: my file 18 passed; plus test_bom_integrity, test_w8_round2, test_order_check, test_bom_delete, test_autonomy, test_w2_round2: all pass; `-k "bom or proposal or chat or card or undo"` passes. Full suite not re-run (the first run: below).

## Suite (first run, before the review round)
junit: 5903 tests, 1 failure, 0 errors, 28 skipped. The one failure, `tests/test_w2_round2.py::test_no_marks_no_correction_and_the_idea_page_lists_the_diagram_marks` (a node script run), fails the same way on the base code `864305e` (checked with my source reverted), so it is not from this stream; cause not investigated. `node --check` on ui/js/chat.js passes.

## Not verified
- Undo of a split move is now fixed (review round); a move whose two cards were approved BEFORE this change has no `together` record and undoes as before.
- A card proposed to a line while an older "set refs" card is waiting is replaced as any card (B10); not exercised with qty cards.
- Real `serve.py` subprocess: I used the real handler in-process with a stubbed engine (no engine in this container); the 400 on the first subprocess try showed `/api/bom/propose` cannot create new lines, so the repro uses a chat turn.
- Only my pages in the browser (no 1024 check of "Replaced"); Hebrew text direction not checked.
- `_decide` (store.py ~1485) is inside the other sessions' region: I added one block at its start, conflict possible at merge.
