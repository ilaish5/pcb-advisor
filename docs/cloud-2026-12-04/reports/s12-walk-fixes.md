# S12: fixes for the walk findings K1, K3, K7, K2 (K5, K4 not done)

Base 5184613 (merged origin/claude/new-session-d2g148 again before the suite). Frozen project from `fetch_fixture.py`, a COPY served by a real server, Chromium 1366x768 and 1024x700.
Spec/oracle: `docs/e2e-2026-11-27/ACCEPTANCE.md` and `tests/acceptance/` were searched for each page name, button text and banner text. Nothing in them pins "Not made yet",
"(the outputs are still made)", "Revoke", "Check stock" empty-state, "Build library" empty-state, or "Make anyway" layout text. The only hits: W33 (Outputs shows DRC counts by class, "make anyway" records open item ids: kept, untouched),
U7 (readiness counts: kept), and `tests/acceptance/metrics/altium_faults.py` which uses the "Build library" button label (label kept). Old unit tests pin the server texts "Not made yet:" and "Warning (the outputs are still made):" (tests/test_manufacturing_block.py, test_altium_bridge.py, test_ui_e2e_2026_11_25.py): the server text is unchanged, only the page's wording changed. No old assertion changed (`git diff 5184613 -- tests | grep '^-.*assert'` is empty).

## K3 FIXED (commit "K3: ...")
Reproduced on the frozen copy at 1366: "Not made yet: the board changed since its last check ... nothing on record says the copper is complete" (store.route_state/route_block, gate) + "Warning (the outputs are still made): 10 parts have ..." (store.pins_warning) + table "Out of date" (lineage).
Sources: the first is the GATE (can the files be made now), the second is a pins WARNING that never blocks (its lead meant "this does not stop the outputs"), the third is lineage of files already made.
Change (ui/js/views/outputs.js only): gate text reads "Not made again yet:" when files are listed, "Not made yet:" only when nothing was made; the warning lead reads "Warning (this does not stop the outputs):".
| state | page says |
|---|---|
| never made, gate blocked | "Not made yet: <why>" + "Warning (this does not stop the outputs): ..." (test_nothing_made_says_not_made_yet) |
| made, out of date, gate blocked | table "Out of date", "Not made again yet: <why>", same warning (test_files_made_before...) |
| made and current, gate clear | no gate banner; table "Current"; the warning only if pins unchecked (not tested through a clear gate: Not verified) |
| refused on press | toast carries the server's text unchanged (not changed here, not re-tested) |
Tests: tests/test_cloud_s12_outputs_words.py (fail on base, pass now). The gate is forced with `store.route_block` patched to the text the walk saw, because a pytest copy of the fixture does not reproduce the stale board on its own. Shots: K3-before/after.png.

## K1 FIXED
Convention found in the product: a reversible one-item change is done at once with an Undo (BOM delete "Undo puts it back", chat changes `undo-change`, accept-all toast Undo in pins.js). Revoke of one part was the exception (no Undo).
Change: `/api/pins/revoke` now also returns `previous` (the full record); new `/api/pins/restore` puts that exact record back (same basis, reason, evidence, timestamp), refuses (409) a record that is not the revoked one, does nothing if the part was decided again; the Revoke toast has "Undo" and says the order gate counts the part again.
Tests: tests/test_cloud_s12_revoke_undo.py (Chromium: Revoke on U2 in Outputs, gate +1, Undo click, record equal to original, gate back; route test with a forged record -> 409). Fail on base, pass now. Shots K1-before/after.png (toast with Undo).

## K7 NOT A BUG, wording fixed (commit "K7: ...")
Reproduced on a new empty project at 1366 and 1024: both buttons have `aria-disabled="true"`, a click starts no request (only usage log). They already look greyed. Only the tooltip (also shown as a toast on click) said what they would do, not why they wait: now "Nothing to check yet: the BOM has no parts" / "Nothing to build yet: ...". Test tests/test_cloud_s12_empty_bom_buttons.py (both sizes). Shots K7-before/after.png.

## K2 FIXED
Reproduced at 1024x700: the two buttons 4 px apart, right edge at the card edge (-1 px); with a long count 6 digits they overlapped lines. Change: text and controls are two flex blocks (`.out-rd-t`, `.out-rd-acts`), 16 px gap, wrap, 12 px inset (ui/styles/outputs.css). Test tests/test_cloud_s12_before_you_order_layout.py: 2 sizes x normal/long count (3 of 4 fail on base). Shots K2-before/after.png (1024x700; 1366 measured, not screenshotted).

## K5, K4: NOT DONE (time limit)

## Suite
Full suite: 6040 tests, 1 failure, 0 errors, 20 skipped (junit /tmp/s12.xml). The one failure was mine: ruff F401 (unused `import re`) in tests/test_cloud_s12_revoke_undo.py; fixed, test_static_gates and the file re-run green. The rest of the suite was not re-run after that one-line fix.

## Not verified
Hebrew text in these places; dark theme; "made and current" Outputs state through a clear gate; the toast Undo visually at 1024; Windows/Altium: nothing here needs them, but a real Altium board state (stale after real PcbDoc edit) was not exercised, only the text the walk saw.
