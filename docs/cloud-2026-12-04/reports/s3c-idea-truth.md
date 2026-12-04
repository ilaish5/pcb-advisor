# Stream 3c: idea truth (B1, R3, B4)

Branch `claude/cloud-s3c-idea-truth`, base `claude/new-session-d2g148`. Tests: `tests/test_cloud_s3c_idea_truth.py` (real HTTP server, real project files, real Chromium).

## B1 - FIXED (commit d9bd4f7)
Reproduction (real project, MCU line STM32L476RGT6 swapped to STM32F411CEU6 through propose + approve, 8 confirmed agent requirements, no cites):
- Marked on the base code: "Powered from a USB-C connector" (matched the word `usb`), "A push button resets the board" (`reset`), "Fits a 40x30 mm board; can mount with M3 screws" (`can`), "Runs from the internal clock" (`clock`), plus the two that really rest on the part ("USB DFU via BOOT0 of the STM32L476RGT6" names it, "The MCU must have 1 MB flash" is about the MCU). Every note blamed the swap.
- Cause: `idea_cites._unverify` treated any no-cite item containing a generic word (usb, can, reset, flash, clock, pins, load, current, input, output...) as depending on the MCU/regulator.
- Fix (`scripts/idea_cites.py`): the vocabulary is only chip-only words (boot, DFU, SWD, JTAG, HSE/LSE, DMA, RTC, BOOTSEL, strap, SRAM, peripherals, firmware; regulator: dropout, quiescent, ripple, headroom, dissipation, Vin/Vout). The role word counts only for the MCU/regulator kinds. The note now names the true cause: "it names <old part>", "it names U2, the line that changed", "it is about the MCU", or "it speaks of "boot", which the MCU decides"; then the no-source/cite clause.
- Now: DFU and "MCU must have 1 MB flash" marked with those causes; USB-C, reset button, enclosure, LED, clock, output stay Confirmed with no note.
- Test: `test_b1_a_swap_marks_only_what_rests_on_the_part` (HTTP propose + approve). Fails on base (Power input marked Unverified). Existing `test_r3_w4_cites_unverify.py` passes unchanged.
- Judgement call: "Runs from the internal clock" is no longer marked (it does depend on the chip, but the word is not chip-only). Owner may want it stricter.

## R3 - FIXED (commits 6e3b632 + follow-up)
Reproduction: description written by the agent (`goal_by: agent`, status confirmed, as `set_idea_goal(by="agent")` stores it) with "Sensor board, 30x20 mm board" gave `board.source = "text"` and the page said "from the idea text". Shots: `shots/R3-before.png`, `shots/R3-after.png` (1366x768).

Source -> label table (every row tested over HTTP `/api/state` and in the browser at 1366x768 and 1024x700):
| where the size is stated | stored source | label |
|---|---|---|
| typed by the student (Set) | none | none |
| confirmed requirement (student or agent wrote it) | text | from the idea text |
| description the student wrote | text | from the idea text |
| description the agent wrote, student has not saved/confirmed the idea yet | agent_goal (new) | from the agent's description |
| same description after the student saves or confirms the idea | text | from the idea text (the student's save is the confirmation; two old tests in `test_verify_round_fixes.py` pin this and pass unchanged) |
| description the agent only proposed | assumed | Assumed tag |
| requirement proposed / marked assumed | assumed | Assumed tag |
| none states a size | no size | none |
Also tested: the student's own text beats the agent's description (50x40 text over 30x20 description); Set with the same numbers makes it the student's (source removed); one Hebrew description (`לוח חיישנים, לוח 30x20 מ"מ`) reads "from the agent's description" with `dir=auto` and is not clipped.
Files: `scripts/store.py` (`board_from_text`, `set_board_size`), `ui/js/views/idea.js` (label, same-numbers check; not a taken file).
Fail-on-base: the 3 tests for the agent-description row fail with store.py/idea.js reverted.

## B4 - FIXED (commit 14a0355)
Reproduction (real server, regulator card proposed with no datasheet, idea says ambient 40 C; then `sources/SYN-LDO.txt` added with RthJA 400, Tj max 125): the card said "Not checked ... thetaJA, Tj max" before AND after the datasheet arrived. Shots `shots/B4-before.png` (no datasheet) and `shots/B4-after.png` (datasheet there).
Choice: re-run, not "note plus re-check button". It is always true (also when the idea's ambient temperature arrives later), needs no new button, and adds no state to keep. `store.proposals()` re-runs `part_checks.check_card` for pending BOM cards that carry a `not_determined` result; decided cards keep the checks they had. Cost: a few small file reads per state poll, only for such pending cards.
After: the card shows "Fails a datasheet check: U5: regulator Tj 312 C exceeds the junction limit 125 C ..."; with a datasheet of RthJA 40 it passes silently ("checked").
Tests: `test_b4_a_check_that_said_not_checked_runs_again_when_the_datasheet_arrives`, `test_b4_a_decided_card_keeps_the_checks_it_had`. First fails on base (card still "not determined").
No edit to `propose_bom` / `_apply_bom_*` or pins code; `proposals()` (~line 564) only. `chat.js` untouched.

## Suite
First full run (junit): 5916 tests, 3 failures, 0 errors, 28 skipped, 968 s.
- `test_verify_round_fixes.py::test_confirm_stores_the_board_size_the_idea_states` and `::test_set_with_the_same_numbers_keeps_a_size_read_from_the_text`: MINE, found by the suite; fixed by the follow-up commit (`board_from_text(saved=...)`: after save/confirm the agent's description counts as idea text). Re-run with the other idea/board test files: pass.
- `test_w2_round2.py::test_no_marks_no_correction_and_the_idea_page_lists_the_diagram_marks`: NOT mine, fails identically on base 864305e (node: `iv.classList` undefined in `updateIdeaContent`, from stream 4b2's idea.js).
The full suite was not re-run after the follow-up; only the idea/board files above.

## Not verified
- The card refresh in an already open browser tab was not watched live; I reloaded the page between shots (state polls were not timed).
- Hebrew checked only for R3; B1/B4 texts are English and untranslated.
- No live engine turn was run.
- Windows/Altium paths not run.
- Shots taken at 1366x768 only (R3 tests also assert 1024x700 layout, no shot).
