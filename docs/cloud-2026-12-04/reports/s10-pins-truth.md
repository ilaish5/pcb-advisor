# S10 - pins truth (N2, N3, N8, N1) - round 2, against the frozen oracle
Base `864305e`, branch `claude/cloud-s10-pins-truth` (merged with `origin/claude/new-session-d2g148`). Frozen project served by a real `pcb.py serve`.
Round 1 followed the product's own idea of correct; the review showed the oracle disagrees on three numbers. This round follows the oracle's rules (read, never edited).

## Gate before / after (frozen project, `readiness.summary`)
| | base | now |
|---|---|---|
| pin item of the gate | 10 lines: U1 U3 F1 J1 J2 Y1 Y2 SW1 D3 D4 | **same 10** |
| gate total open | 274 | **274** |
| Unverified list (lines) | 2 (U1 U3) | **10, the same lines as the gate and the oracle** |
| Accepted risks | D1 D2 J3 (and "Checked by you": U2 U4 U5) | unchanged, D1 D2 J3 |
The gate does not move. Base already showed Accepted risks = 3 on the page (pins.js splits by basis): my round-1 "6" came from `risks()` holding all accepted lines, which the UI separates.

## N2 FIXED - one definition (`store.pins_waiting_lines`)
Oracle rule (W14): waiting = on a sheet, not an unpolarised 2-terminal passive, no standing student decision with a basis, no datasheet evidence record (file on disk, sha256, page, every pin compared); a `not_checked` part waits once a pin is wired (nothing wired: nothing to decide, and an accept would be refused).
Read by: the Unverified list, its count, Confirm all, the BOM tag (`bom.js`: one added line for the library-model case, the only change in that file), the gate's pin item (`readiness.unchecked_pin_lines` now delegates). Kept: `_pins_status` lets an accept on a crystal/fuse/switch stand.
| status | BOM tag | list/count/Confirm all | gate |
|---|---|---|---|
| unverified / mismatch | Verify pins / Pins conflict | yes | yes |
| not_checked, wired | Pins not checked | yes | yes |
| verified by library model only (J1 J2 D3 D4) | Pins not checked (new) | yes (row says "agree with the library model, no datasheet table compared") | yes |
| verified with datasheet evidence | green | no | no |
| accepted (decision) | Accepted risk / Checked by you | no | no |
| not_applicable | none | no | no |
Differences between product status and oracle on the frozen project: none in the set of lines. One in the count shown: the DFM heading says **"Unverified parts (11)"**, the oracle counts 10 lines. The page counts parts (designators, E11, as "55 parts" on the BOM); line SW1 holds two parts (SW1, SW2). Owner's call: keep parts (my test pins 11 = designators of the oracle's 10 lines) or count lines.
Test edits (each pinned "a library-model match is not asked about", which W14 and the oracle contradict): `test_pin_model` D1 listed; `test_pin_waiting` two (D2 waits beside the D1 mismatch; manifest lists D1 as unverified); `test_altium_bridge` "2 parts" -> "3 parts" (transistor Q3, no check, now named).
Tests: `test_pins_one_definition.py`, `test_cloud_s10_three_numbers.py`. Fail on base: round-1 proof kept (list `[] == ['F1','Y1']`); three-numbers DFM test fails on base (list 2 vs 10).

## N3 FIXED (redone) - the decision stands, the truth is shown
Reverted the "does not stand" rule and all its test edits. `pin_decisions.risks()` carries `note` = "accepted on <date>, no reason recorded" when there is no reason and no evidence; `reason` stays empty, nothing invented. Shown on the Accepted risks list (`pins.js`), the order note and the design report. No existing way to add a reason to a stored decision exists (accept is idempotent); not added.
Test: `test_pin_decision_note.py` (fails on base: no `note`). `git diff 864305e -- tests | grep '^-.*assert'` now lists 5 lines, all justified under N2 above.

## N8 ACCEPTED (unchanged)  `e509d1d`

## N1 FIXED (redone)
Header "3 sheets  40 nets (one is the no-connect name NC)": `store.net_names/net_count` = distinct non-empty net strings of every sheet (the oracle's rule, NC included), state keys `net_count`, `net_has_nc`; header in `previews.js`. Test `test_cloud_s10_n1_net_count.py` (browser, both viewports) and the three-numbers test (40 = oracle's 40 on the frozen project).

## Suite
Full run (junit, after the merge of the base branch): 5903 tests, 0 failures, 0 errors, 20 skipped (windows/altium/no-fixture). `node --check` and ruff clean.

## Not verified
- The oracle itself was not run (only its three rules re-implemented in the test).
- Hebrew (no Hebrew strings here); 1440x900.
- Projects with a part not on any sheet: the gate no longer counts it (it has nothing to decide); the frozen project has none.
- The 5 N2/N3/N1 changes share one commit (`N2+N1 (redo)`): store.py hunks of both ids are interleaved.


## Round 3 (after the second review)
- ONE definition = the base body of `readiness.unchecked_pin_lines`, moved to `store.pins_waiting_lines`, nothing looser: every BOM line with designators, no decision, no datasheet evidence, not not_applicable. A line off every sheet or with nothing wired is in the gate AND the list, with "not on a sheet yet" / "no pin ... is wired"; Confirm all settles what can be decided, the rest stays listed (accept_all now reports only what it settled). This overturns the old rule "a part with nothing wired is never asked about" (docs in `pins_status`, 4 tests in `test_pin_waiting`).
- Count = lines everywhere (`store.pin_counts`: parts = lines; new `designators`). Heading: "Unverified parts (10) to resolve before ordering (11 designators)"; warning: "N parts have (M designators) ...". Three-numbers test: 10 = oracle, no special case.
- `stages._net_facts` walks the sheets once.
- Frozen project: gate 10 lines / 274 open (unchanged); list 10 lines (same keys); heading "(10)"; accepted risks 3 (D1 D2 J3); nets "40 nets (one is the no-connect name NC)".
- Old-test assertion edits: test_pin_waiting (4: unwired parts are listed, Confirm all leaves them), test_e2e_minor_defects pin_counts (lines + designators), test_altium_bridge ("4 parts"), plus round 2's test_pin_model (1) and test_pin_waiting (2).
- New tests: test_pins_one_definition (off-sheet line in gate AND list), test_pins_warning_counts_lines.

## Round 4 (listed is not asked)
One set (the gate's lines) with one flag per row, `decidable` (on a sheet and a pin wired). The DFM list and heading show all rows ("Unverified parts (N)", N = oracle); rows that cannot be decided yet show their reason and no control, and the words say "K are not on a sheet or not wired yet". Everything that asks or acts reads only the decidable rows, as on base: `pin_decisions.waiting` (questions, groups, bulk, blind), `remaining`, `accept_all`, "Confirm all (K)" (K = what it settles), `pins_warning`, the manufacturing warning, the agent context (`pins_waiting`, `pins_waiting_count`). `pin_counts` has `parts` (all rows), `to_confirm`/`conflicts` (decidable), `not_yet`, `designators`.
Frozen project: gate 10 lines / 274 open (unchanged), list 10 = gate = oracle, heading (10) "(11 designators)", Confirm all (10), accepted risks 3, nets 40 (one is NC).
Old assertions still differing from base: library-model (test_pin_model 1, test_pin_waiting 2: D1/D2 wait), `pin_counts` keys (test_e2e_minor_defects: lines + not_yet + designators), altium_bridge count ("3 parts": Q3, wired, no check, W14). The four unwired-part tests of test_pin_waiting are back to the base assertions plus new lines (listed with reason, in the gate, not asked).
New: browser test of a part on no sheet (listed with reason, no control, Confirm all (10)).
