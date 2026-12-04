# S10 - pins truth (N2, N3, N8, N1)
Base `864305e`, branch `claude/cloud-s10-pins-truth`. Real data: the frozen project (`fetch_fixture.py`), served by a real `pcb.py serve`.

## READ THIS FIRST - the gate
Frozen project, `readiness.summary` (the manufacturing gate) and the Unverified list:
| | base | now |
|---|---|---|
| gate item "parts with pins not checked" | 10 lines (U1 U3 F1 J1 J2 Y1 Y2 SW1 D3 D4) | **13** (adds D1 D2 J3) |
| gate total open | 274 | **277** |
| Unverified parts list / count | 2 (U1 U3) | **10** parts (U1 U3 D1 D2 F1 J3 Y1 Y2 SW1 SW2) |
| accepted risks | 6 (D1 D2 J3 with empty reason) | 3 (U2 U4 U5, each with a reason) |
- N2 alone does not change the gate: it already counted F1 Y1 Y2 SW1 (its own definition, `readiness.unchecked_pin_lines`). It changes the list, the count, the warning and the manifest (2 -> 7 parts).
- The +3 on the gate is N3 (D1 D2 J3 are no decision again).
- Still two definitions: the gate also counts J1 J2 D3 D4 (verified by library model, no datasheet evidence; ACCEPTANCE W14 says verified needs evidence), the list does not. Left alone: owner's call.

## N2 FIXED - status -> where shown -> holds the gate table
Decision from W14: a polarised or multi-pin part with no pin check and no decision is never fine; it waits for the student.
| status | BOM | Unverified list + count + Confirm all | readiness gate |
|---|---|---|---|
| unverified | amber "Verify pins" | yes | yes |
| mismatch | red "Pins conflict" | yes (own look) | yes |
| not_checked, a pin wired | amber "Pins not checked" | **yes (new)** | yes (already) |
| not_checked, nothing wired | amber | no (nothing to decide) | yes (already) |
| accepted (reason or datasheet page) | "Checked by you" | no | no |
| verified with evidence / not_applicable | green / none | no | no |
`store.pins_waiting_lines` is the one definition for the list/count/Confirm all/grouping (`pin_decisions.remaining`, `group_lines`); the DFM list and BOM confirm button follow it (`checks.js`, `pins.js`; `bom.js` untouched). Also fixed: an accept on a crystal/fuse/switch was dropped (`_pins_status`), so such a line could never be settled.
- Repro: `/api/state` + `readiness.summary` on the frozen copy: list 2, BOM amber 4 (shots `N2-before/after-1366x768.png`: "Unverified parts (2)" -> "(10)" with N3).
- Tests: `tests/test_pins_one_definition.py` (3, one on the frozen project, skips if absent). Fail on base: `[] == ['F1','Y1']`, `['U1','U3'] == [F1, SW1, ...]`. Changed assertion: `test_altium_bridge.py` "2 parts" -> "3 parts" (transistor Q3, 3 pins, no check, is now named).
- Commit `0872c12`.

## N3 FIXED
`pin_decisions.state`: a stored accepted decision with no reason and no evidence (basis not legacy) is none; issue text says why. No reason invented.
- Repro: `pin_decisions.risks` on the frozen copy: D1 D2 J3 reason ''. Now they are in the list; risks = U2 U4 U5.
- Tests: `tests/test_pin_decision_without_reason.py` (4, one frozen). Fail on base: 3 of 4 (the frozen one included).
- Test edits (calls, not new weaker asserts): 28 calls that stored an accept with no reason now give one; `test_accept_records_basis_evidence_and_needs_no_reason` renamed and its `reason == ""` now asserts the given reason - the old line pinned the behaviour removed (the route refuses a blank reason, U5). `git diff 864305e -- tests | grep '^-.*assert'` lists 4 lines, all of that kind.
- Commit `6132d1b`.

## N8 FIXED
`shell.js`: "New project" right under the search box, above the list. 48 projects: button at y=1580 (window 768) -> y=101, visible at 1366x768 and 1024x700. Shots `N8-before/after-*`.
- Test: `tests/test_cloud_s10_n8_new_project.py` (real server, Chromium, both viewports, one click opens the dialog). Fails on base (`y: 1535 ... <= 768`).
- Commit `e509d1d`.

## N1 FIXED
`store.net_count` (distinct net names across sheets, NC marker not counted, None without netlist) -> state `net_count` -> `previews.js schHTML` header "3 sheets  39 nets" (not `pages.js`). Shot `N1-before/after-1366x768.png`.
- **The count is 39; the oracle's `sch.nets` expects 40 because it counts "NC" as a net. NC is a no-connect marker, not a net; I did not edit the oracle. The owner decides which is right.**
- Tests: `tests/test_cloud_s10_n1_net_count.py` (4, browser at both viewports). Fail on base (`KeyError: 'net_count'`).
- Commit `d2115fd`.

## Suite
Full run (junit): 5902 tests, 2 failures, 0 errors, 20 skipped.
- `test_static_gates::test_ruff_clean`: mine (unused import in my two new test files), fixed after the run, ruff now clean.
- `test_w2_round2::test_no_marks_no_correction_...`: `TypeError ... reading 'toggle'` in `idea.js updateIdeaContent`; also fails with base `shell.js`, so not from this stream (idea.js is another stream's).
- `node --check` on all UI files: clean.

## Not verified
- The suite was not re-run after the ruff fix (only ruff and the two files).
- Hebrew direction/clipping: none of these strings can hold Hebrew; not checked.
- 1440x900 shots not taken (task asked 1366x768 and 1024x700; N1/N2 shots are 1366x768 only).
- The 4 library-model lines (J1 J2 D3 D4), the oracle's 40 vs 39, and `unchecked_pin_lines` vs the list: not changed.
- Other callers that store an accept with no reason (agent paths) were not traced beyond the test suite.
