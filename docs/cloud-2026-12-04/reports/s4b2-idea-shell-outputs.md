# Stream 4b2: Idea page, shell, Outputs (W2, R5, B12, R9, O5)

Branch `claude/cloud-s4b2-idea-shell-outputs`, base d725c3a. Test file: `tests/test_cloud_s4b2_idea_shell_outputs.py` (14 tests, real server on a temp workspace, real Chromium).
Repro setup: `PCB_ADVISOR_HOME=<dir> .venv/bin/python scripts/serve.py demo 8765 --no-browser` on a copy of `examples/led-chaser` with 4 proposed items added; Playwright with `/opt/pw-browsers/chromium`.
Shots: `docs/cloud-2026-12-04/shots/` (W2-, O5- before/after at 1366 and 1024; R5-B12-after-*). Not taken: before shots for R5, B12, R9 (checked by test failing on base instead).

## W2: FIXED (cause found)
Measured on base, 9 requirements, 4 proposed, `.req-scroll`: 1366x768 clientHeight 200, scrollHeight 580; 1024x700 clientHeight 175, scrollHeight 561. Only 1 of 9 rows inside the box.
Cause (not the register's guess): `.idea-reqs` has `max-height:36%` (`ui/styles/idea.css:14`) of `.idea-body` (677 px / 609 px) = 244 / 219 px. `.req-scroll` inside it is the scroller. The bulk buttons, description and board-size row (about 190 px) sit inside that same scroller and use most of it. The scrollbar is `scrollbar-width:thin` with a transparent track (`base.css:90`): offsetWidth-clientWidth = 0, so nothing says the box scrolls. The rows are reachable only by scrolling blind.
Fix (CSS only): cap 36% to 46%, min 190px; always-drawn bar colour; gradient shadows at the cut edge ("more below"); `.req-bulk` sticky at the top so Accept all / Dismiss all never scroll away. After: box 267 / 236 px. Header "9 requirements" = rows reachable by scrolling (test scrolls to each of the 9).
Hebrew: a row with Hebrew text has `dir="auto"` and stays inside its row (test). Not fixed: at 1366x768 still about 3 rows show at once; the rest need scrolling (by design: the canvas keeps the rest of the page).
Test: `test_w2_every_requirement_and_the_bulk_buttons_are_reachable[1366-768|1024-700]`. Fails on base (bulk buttons scroll away, no bar/shadow).

## R5: FIXED
Written rules (they follow `store.accept_all_proposed`): **Accept all** acts on requirements with status `proposed` (assumed ones included), a proposed description, and every board constraint not yet confirmed. **Dismiss all** acts on requirements with status `proposed` and a proposed description; it does not touch board constraints or `unverified` items. Neither touches `unverified` items (each needs its own "Still true").
Base counted every item that is not confirmed (incl. unverified) for both labels, and showed "Dismiss all" with no count. Now `ideaBulkCounts()` gives Accept all (5) / Dismiss all (4) on the test project (3 proposed + description + 1 constraint, 1 unverified), and each count is compared with what the click changed on the server (5 and 4). A button with nothing to act on is not shown (only-unverified: no bulk row).
Tests: `test_r5_the_counts_are_what_each_button_does[x2]`, `test_r5_dismiss_acts_only_on_what_its_count_says`, `test_r5_only_unverified_items_means_no_bulk_buttons`. All fail on base.
Open question for the owner: should Dismiss all also remove proposed constraints? I kept the server as it is and made the label honest.

## B12: FIXED
`idea_stale.marks` now adds `replaced_by` and says "replaced by X in the BOM" only when `bom-log.jsonl` has an event whose `before.mpn` is the old part and `changes.mpn` another; chains A to B to C are followed and count only if the end is in the BOM now. No record: text stays "no longer in the BOM", no name. The Idea description note shows a button "Use X" that rewrites the old MPN in the description (exact token match, `staleFixText`). Diagram texts are marked as before but have no button (not in this stream's files to edit safely: they are edited in the diagram editor).
Tests: `test_b12_a_replacement_the_records_hold_is_named`, `test_b12_chain_ends_in_a_part_the_bom_holds`, `test_b12_button_rewrites_the_description_in_the_browser` (Hebrew text after the MPN kept), `test_b12_staleFixText_is_exact`; `test_b12_no_record_no_name` passes on base on purpose (behaviour kept).

## R9: REPRODUCED and FIXED
Reproduction (3 of 3 runs, `r9.py`): page open, project unlinked, `POST /api/altium/link` from outside the page (what the agent or another window does): after 1, 5 and 10 s the button stays `prj-open off`, `aria-disabled=true`, no `data-act`. A link made from Settings inside the page works (`pgLink` sets ALTIUM_DATA), so that path was fine.
Cause: `navAltiumBtn` read only the cached `ALTIUM_DATA`, loaded once. Fix (`ui/js/shell.js`): the link comes from the polled state `meta.altium.project_file`; `renderNav` reloads ALTIUM_DATA once per change. After: live within one 4 s poll; goes grey again on unlink.
Test: `test_r9_a_link_made_elsewhere_lights_the_button` (fails on base).

## O5: FIXED
Trace (1366x768, 4 files, Altium linked): table top at 361 px. Above it, in order: header (109 px, actions wrapped to a second row), info note, pin warning (77), "Before you order" card (95). In the Outputs view those advice blocks were drawn before the files, so any extra notice pushes the table below the fold. The folder shown was only the text "in exports/"; the state held no absolute path.
Fix: `model.py` adds `exports_dir` to the state; the header meta line shows the full path (wraps, title tooltip); files table is drawn right after the header and the notes that hold the buttons back, the pin warning and the "Before you order" card follow. After: table top 196 (1366x768), 157 (1024x700). Same order change in the branch where only Altium folders exist.
Not checked: Hebrew path segments in the folder path (the span is plain text and wraps with `overflow-wrap:anywhere`; I did not run a Hebrew-named project folder). `.vh .meta span{overflow-wrap:anywhere}` is a global rule (outputs.css), affects every header's meta line.
Test: `test_o5_files_table_is_on_screen_and_the_full_folder_is_shown[x2]` (fails on base).

## Proof
Run with the source files reverted to d725c3a (tests kept): 13 of 14 fail (the 14th is B12 no-record, unchanged behaviour on purpose). `git diff d725c3a -- tests | grep '^-.*assert'` prints nothing (only a new file).

## Suite and test edits
Full suite on the first commit set: 5 failures, all mine: ruff (unused import), `test_ux8_open_altium_button` (harness cut navAltiumBtn; function now works without state), `test_the_idea_stylesheet_uses_tokens_not_colours` (my rgba shadows, now tokens), and two tests that pin old text: `test_ui_clarity::test_nothing_cleared_says_nothing...` (the `.idea-reqs` rule, 36% to 46% on purpose, W2) and `test_ux4_accept_model` (`Accept all (${waiting})` to `${accept}`, R5). Those two edits changed assertion lines (each a string the product replaced on purpose), in their own commit. After the fixes the 5 files plus the new test file pass (56 tests). The full suite was NOT re-run after the fixes.
Commits: one per id except R5+B12 which share `idea.js` (one commit). `node --check` on all UI scripts: clean.

## Not verified
Full suite after the fixes; Windows/real Altium (Open-in-Altium click itself); Hebrew folder path (O5); before shots for R5/B12/R9; dark theme of the new scroll shadow; other pages' meta lines after the global `.vh .meta span` rule.
