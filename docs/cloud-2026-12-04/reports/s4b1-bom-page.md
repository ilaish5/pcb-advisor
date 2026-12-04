# Stream 4b1: the BOM page (W3, B13, B14, B15, R7, O4)
Branch `claude/cloud-s4b1-bom-page`, base d725c3a. Test file: `tests/test_s4b1_bom_page.py` (15 tests). Shots (1366x768, before = base code, after = branch code, same projects): `docs/cloud-2026-12-04/shots/{W3-empty-unconfirmed,W3-pending,W3-pending-unconfirmed,B14,B13,B13-hebrew}-{before,after}.png`.
Setup: real `scripts/serve.py` on a scratch workspace, real projects made with the store (`e0` empty; `e1` idea confirmed; `e2` confirmed + 2 pending; `e3` 2 approved lines, no build; `e4` unconfirmed + 2 pending), Chromium via Playwright.

## W3: FIXED (17b5425)
Reproduction (base): open the BOM of `e4` (2 parts waiting, idea unconfirmed): the one filled button is "Confirm the idea" (a trip to another page) and "Approve selected" is demoted to outline. In `e2` the chat chip and stage next say "Propose the parts" while 2 parts wait.
Cause: `firstStepEnsure` (shell.js) puts the project's first open step on every not-started page; `bom_stage` (stages.py) knew nothing of pending proposals.
Fix: on an empty BOM with parts waiting, Approve stays the one filled button (shell.js); the stage's next is "Approve the proposed parts" (stages.py).
State -> primary action (each row is a Chromium test: `test_w3_the_primary_button_is_an_action_that_can_work_in_this_state[...]`, exactly one enabled filled button):
| state | the one filled button | does |
|---|---|---|
| empty, idea not confirmed, nothing waiting | Confirm the idea (header) | opens the Idea page (test clicks it and checks the page title) |
| empty, idea not confirmed, parts waiting | Approve selected (n) | approves them |
| empty, idea confirmed, nothing waiting | Propose parts from the idea (B14) | one generated chat turn to the agent |
| empty, idea confirmed, parts waiting | Approve selected (n) | approves them |
| lines, library not built | Build library | builds (Altium) |
Build library, Check stock and Next: Schematic are disabled and outlined while the BOM is empty. Not changed: with lines AND pending proposals the header's Build library is the filled one (the pending list's Approve is also filled; two filled buttons exist there, as on base). Next: Build library beside Build library is W7, not mine.
Base failure: 1 of 5 rows "parts waiting, idea unconfirmed" fails on base (and the "Propose parts" row needs B14).

## B13: FIXED (4af5440)
Base: `e3` row status red "Missing" for every approved line (shot B13-before).
Now: neutral "Not built yet", say: "The library is not built yet, so there is no symbol or footprint. Press Build library." True because the library row has `build_status === ''`: no build has run for the line. A build that ran and made nothing (`build_status 'missing'`) stays red "Missing". Test `test_b13_a_line_nobody_built_yet_is_not_a_red_missing`. Hebrew row checked (B13-hebrew-after.png): the status is English; the Hebrew value shows with the 0 of "10k" reordered by the browser's bidi, not clipped (pre-existing, not touched).

## B14: FIXED (89ffc30, test follows in 9bd2d34)
Base: empty BOM, idea confirmed: text "Describe your idea in the chat..." and no action. Now: "The idea is confirmed. The agent proposes the parts from it, and you approve them here." plus one filled button "Propose parts from the idea" (sends "Propose the parts for the confirmed idea." as a generated turn, via chat.js `send`, no edit of chat.js). Unconfirmed: "Confirm the idea first..." and no button (the header's filled button goes to the Idea). Altium-linked projects also get Import from Altium (outlined when confirmed).
Tests: `test_b14_an_empty_bom_after_the_idea_is_confirmed_offers_the_one_next_action`, `test_b14_the_button_sends_one_generated_turn_to_the_agent`.
**Test change, own commit 9bd2d34**: `tests/test_ui_bom.py::test_the_empty_bom_says_what_to_do...` asserted the old sentence and the old Import button kind; those two assertion lines now name the new sentence and `kind: agreed ? 'line' : 'pri'`. Intent: the old sentence is the defect (FINDINGS B14). `git diff d725c3a -- tests | grep '^-.*assert'` prints exactly those two lines.
Not run: the live agent's answer to the button's turn (no engine turn made in this stream).

## B15: FIXED (3f0220f)
- Unreadable: `verify_part._judge` returns `datasheet_unreadable: True` for an unreadable file, no text, or poor text; `verify` stores it on the library entry (cleared to False by any check that reads), `library_view` sends `ds_unreadable`, the row's Status shows "Datasheet unreadable" (warn) with what to do, while the pins are unverified or not checked. Tests: `test_b15_a_datasheet_that_could_not_be_read_is_marked_on_the_row` (a real text-less PDF on the lte project through the real `verify`), `..._clears_the_mark`.
- Link: `/api/parts/datasheet` stores the found URL on the line (`store.set_datasheet_url`, bom-log by=system; `datasheet_url` is already a stored BOM field) before the download, so it stays when the download fails. Test `test_b15_a_found_datasheet_link_stays_on_the_line_when_the_download_fails` (real HTTP server, download refused).
- Not done: the Library/inspector does not yet show the stored link as a clickable item; the toast "Open link" is as before.

## R7: FIXED (73cd8ae), reproduced
Reproduction (Chromium, real servers; project with line X1 already checked + pending X2, press "Approve all"):
- base: `POST /api/skill {"name":"check"}` = every line again (X1 re-looked-up).
- branch: `POST /api/skill {"name":"check","args":["X2"]}` = the new line only.
The header Check stock still sends the whole BOM. Tests: `test_r7_after_an_approval_only_the_new_line_is_checked_not_the_whole_bom` (node, whole files, stubbed `api`: one call, args `["X3"]`; none when every line has an answer), `test_r7_the_header_button_still_checks_the_whole_bom`. "Misses the new line" was not seen. The server also queues its own per-line background check on approval (`recheck_missing`); both can look up the same new line once (caches in check_availability/jlc). I did not remove either.

## O4: dead in code? NO. Fixed the wording (89f87ee)
Checked in Chromium on `e3`, network refusing jlcpcb.com (proxy 403):
- Side by side: opens the second pane (not dead). Note: with it open at 1366 the BOM table scrolls sideways and the row buttons are off screen (not changed).
- Check stock: calls the server, got a toast. Base text was "Stock checked. 2 supplier lookups failed (LCSC: ...)" which says checked when nothing answered, and the reason was cut at 80 characters. Now, when no supplier answered: "Stock was not checked: LCSC did not answer (<reason>). Check your connection, then press Check stock again." Partial answers keep "Stock checked. n lookups failed". Tests: `test_o4_a_check_the_network_refused_says_so_and_never_says_stock_checked`.
- Alternatives (U1..U5): opens the drawer; on the refused network it shows "Couldn't load alternatives: Network error: ... 403". The row's buttons are `opacity:0` until the row is hovered or focused (base.css:218), so a script that clicks them without hover finds them not visible. That is probably what the oracle's "does nothing" was. Not changed.
No supplier answer was faked.

## Proof rules
- New tests on base code (source files reverted to d725c3a, test file kept): 10 of the 14 tests then in the file fail (B13, B14 x2, R7, O4, B15 x3, W3 x2 rows); the others are rows and checks that already worked on base. Run once, before the commit split; the per-id commits each pass their own tests.
- Not shown failing on base: the added `test_w3_parts_waiting_for_approval_make_approving_them_the_next_step...` (written after that run).
- `node --check` on every ui/js file: no output.

## Suite
`pytest -m "not windows and not altium"` on the branch before the report commit: 5757 passed, 25 skipped, 1 xfailed, 0 failed, 0 errors (counted from the progress dots; pytest printed no summary line).

## Not verified
- Full flow on a real Altium / library build (Build library button not pressed).
- The live agent's reply to "Propose parts from the idea".
- 1440x900 and 1024x700 (only 1366x768 was shot); the 3-run timing check (nothing here is timing dependent beyond a 5 s wait for the check).
- Side-by-side layout with the BOM table clipped, and the off-screen row buttons.
- A real unreadable datasheet from the supplier (only a text-less PDF made in the test).
