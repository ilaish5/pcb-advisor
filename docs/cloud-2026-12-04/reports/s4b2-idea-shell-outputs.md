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

---
# Round 2 (orchestrator review)

Commits (one per id): R5 `f2b76ad` (+ harness stub of `test_ux12_recheck`, `f42cba1`), B12 (commit "B12 round 2"), W2 (commit "W2 round 2"), O5 (commit "O5 round 2"). See `git log`.

## R5 round 2: FIXED
`ideaOpenCount()` is now the Accept-all count (one definition): the header "N proposed", the Next line and the draft bar ("N proposals to accept") use it. Unverified items have their own words: header "N unverified", Next line "check the N unverified item(s) against the new part (Still true on each)". With only unverified items no text says "accept". The bulk buttons always carry their count ("Accept all (1)" after Dismiss all: no bare "Accept"). Tests: `test_r5_every_number_about_proposals_on_the_page_is_the_same`, `test_r5_after_dismiss_all_the_constraint_button_says_what_it_does`, `test_r5_only_unverified_items_means_no_bulk_buttons` (now also checks the Next text). Dismiss all and the server: unchanged, as asked.
Test edit (stub only): `tests/test_ux12_recheck.py` line 53 `ideaOpenCount = () => 2` to `0` plus `ideaUnverifiedCount = () => 2`: the harness cuts `ideaHeaderHTML` out of idea.js, which now calls a second helper. No assertion line changed.

## B12 round 2: FIXED
1. Replacement is keyed per BOM line (`(line, old MPN)`), chains followed inside one line only, and the name is given only when every line that held the part ends in the same part the BOM holds. Scenarios as tests: "U1 A to B, U2 B to C while U1 holds B" names B, not C; "R1 A to B, R2 A to C" names nothing.
2. "Use X" posts `keep_status: true` to `/api/idea/goal`; `store.set_idea_goal(..., keep_status=True)` changes only the text when the description is still proposed. An ordinary edit still confirms. Tests through the real route and in the browser (the description keeps its Accept button).
Reported, not fixed: Ctrl+Z / the toolbar Undo do not undo "Use X" (the goal is not in the diagram's undo stack); the way back is Revert (drops the whole draft) or editing the text. Not small.

## W2 round 2: FIXED
1. Keyboard: `scroll-padding-top` (the bar height, `--bulk-h`, default 48 px) on `.req-scroll` and on the page scroller when expanded. Test: 20 rows, Shift+Tab 45 times from the last row, the focused control is always the topmost element at its centre (fails without the padding: run with the line removed).
2. "Show all N" / "Show less" button next to "+ Add requirement" (visible only while the list is cut or open; first render included). One click: the list takes its full height, the diagram goes below, the page scrolls; second click restores the same box height. Remembered per project for the session (JS, not storage). Tests at 1366x768 and 1024x700 with 9 and 20 rows: one click, every row and its Accept button reachable by scrolling the page, second click restores; and the state survives leaving and returning to the page. Shots: `shots/W2-r2-collapsed-*.png`, `shots/W2-r2-expanded-*.png` (20 requirements incl. a Hebrew row, direction and clipping fine).
Simpler alternative considered: a larger cap only moves the problem (as the review says), so no.

## O5 round 2: FIXED
1. New fixture: the led-chaser example (the pin warning and "Before you order" cards) with Altium linked and 10 exports. The assertion is the table's top position: it must be within the top 30% of the viewport. On base: 303 px of 768 (39%) and 248 of 700 (35%): fails; on the branch 118 and 122. (The first fold test passed on base, as the review found: it only failed through the path assertion. In this fixture the page has less above the table than the 361 px I measured in my first demo; a pure "below the fold" assertion cannot fail on base, so the test pins the position instead.)
2. The path is whole text; `<wbr>` after each `/` or `\` is the only break; scoped CSS `.view:has(.out-tbl) .vh .meta span{overflow-wrap:break-word}` (the earlier global rule is gone). Test: text equals "in <path>" and takes at most 2 lines.

## Browser-only coverage and skips
Tests needing python `playwright` skip with: "python playwright is not installed: run `.venv/bin/pip install playwright` (Chromium is preinstalled at /opt/pw-browsers/chromium; do not run `playwright install`)". Covered ONLY by browser tests: W2 (all), R5 (all), R9 (all), O5 (all); B12's two button tests (the server part of B12 has plain tests).

## The two assertion edits in b6dc8d0 (old tests)
- `tests/test_ui_clarity.py` line 190: `.idea-reqs{...min-height:150px;max-height:36%}` to `min-height:190px;max-height:46%`. Intent: commit "W2: the Idea list box..." changed exactly that rule (`ui/styles/idea.css:14`), the finding W2 is that cap.
- `tests/test_ux4_accept_model.py` line 52: `"Accept all (${waiting})" in IDEA` to `"Accept all (${accept})"`. Intent: commit "R5+B12 (one file...)" renamed the count (R5 finding).

## Suite on the final tip (round 2)
junit: tests=5797, failures=1, errors=0, skipped=26, 1080 s. The one failure, `tests/test_w2_round2.py::test_no_marks_no_correction_and_the_idea_page_lists_the_diagram_marks`, was mine: its node harness gives `updateIdeaContent` a stub element with no `classList`, and my new `Show all` line used it. Fixed in the product line (`iv && iv.classList`), the test untouched; that file and the stream's test file pass after the fix. The full suite was not run a third time.
