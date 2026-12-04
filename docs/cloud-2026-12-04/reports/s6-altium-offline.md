# Stream 6 - Altium items that close without a live Altium

Branch `claude/cloud-s6-altium-offline`, base `56080f2`. A5 was withdrawn by the orchestrator (message from the orchestrator session):
`AdvisorBridge.pas` is byte-identical to base (`git diff 56080f2 -- scripts/altium/bridge` is empty; my A5 deletion was reverted).

| id | result | reproduce | test | notes |
|---|---|---|---|---|
| A1 | FIXED | `audit_doc` on tracks (0,0)-(10,0), (10,0)-(10,5) + an arc ending at (10,0): base gave 1 sharp corner | `test_routing_audit.py::test_a1_...` | arc ends (centre/radius/angle, 0.01 mm tolerance, same copper layer) now count as a join. Control without the arc still reports the corner. |
| A2 | FIXED | real finished-board.PcbDoc with the Tracks6 stream cut by 7 bytes: base said read, N segments (no error) | `test_a2_truncated_tracks_stream_...`, `test_a2_intact_file_...`, `test_a2_truncated_arcs_...` | `read_pcbdoc` adds `"unread": [...]` (tracks/arcs: truncated, short record, or present-but-unreadable). Lists stay lists. Audit says `read: False`. The truncation is simulated by monkeypatching the stream read (grow_stream refuses these fixtures); the arcs test falls back to the walker unit check if the fixture has no arcs. |
| A3 | FIXED | `verify_layout` on fresh-4layer.PcbDoc (texts None): base silent | `test_a3_designator_notice.py` | new `layout.verify_notices(doc)` -> "designators not read, not checked ..."; `bridge.py` adds it to `warnings`, never `problems`. `verify_layout` unchanged (still no problem). Three `test_altium_place.py` fakes lacked `"texts"`, so they now got the notice: I gave them `"texts": []` (a board whose texts were read); no assertion changed. |
| A5 | WITHDRAWN | - | - | Note only: `StackLayerProps` has no caller (4 call lines are commented out; no Python string names it; only two tests used it as a slice marker). D2 and D3 both flag it (see below). |
| D1 | DONE | bad sample: global `TStringList` tested `= nil`/`<> nil` | `test_lint_d1_...` | current `.pas` has no violation. |
| D2 | DONE | bad sample: `except` outside the per-routine budget | `test_lint_d2_...` | budget SaveRetry 1, LibFootprintsBatch 2, Run 1. **Real finding:** `StackLayerProps` has 7 `except` (the dead code). Allow-listed with a comment naming this report; .pas not fixed. |
| D3 | DONE | bad sample: `L.CopperThickness` / `L.CopThickness` on an IDispatch var | `test_lint_d3_...` | **Real finding:** `L.CopThickness` in `StackLayerProps` (dead code). Allow-listed in `KNOWN_VIOLATIONS`. |
| D4 | DONE | - | `test_golden_frozen_1127.py` (6 tests) | read-only; skipped with a reason when `local/acceptance-fixtures/final-e2e-4l-1127` is absent (checked: 6 skipped). Golden: 59 components, 39 nets, 234 pads, 157 vias, 1134 tracks, 25 arcs, 59 texts, routing 762 segments / corners 45:415, 90:2, CPL 55 parts in the board, file hash unchanged. Imports nothing from tests/acceptance. D1-D3 are in one commit (shared file). |

## Tests fail on the base code (source file reverted with `git checkout 56080f2 -- <file>`, test kept, then restored)
- routing.py base: `test_a1_...` and `test_a2_truncated_tracks...` FAIL.
- pcbdoc.py base: `test_a2_truncated_tracks...`, `test_a2_intact_file...`, `test_a2_truncated_arcs...` FAIL.
- layout.py base: `test_a3_unread_texts...`, `test_read_texts_give_no_notice` FAIL.
- D1-D3 unit tests exercise new functions (they do not exist on base). D4 passes on base by design (golden).
- `git diff 56080f2 -- tests | grep '^-.*assert'` prints nothing.

## Suite (final run, tip `47a1ce6`+2 test commits; the last commit `6117fd8` adds one test file change, run separately: 28 passed)
Counted from the progress output (pytest printed no summary line): 5708 passed, 6 failed, 19 skipped, 1 xfailed (5734 tests), 0 errors.
Failing: exactly the 6 known ones (FINDINGS.md T), none mine:
test_chat_experience::test_tool_steps_are_one_closed_disclosure_even_for_one_step (T3), test_e2e_minor_defects_2026_11_24::test_every_ui_script_still_parses (T1),
test_ui_e2e_2026_11_25::test_u2_u8_u11_wiring (T5), test_ux9_skipped_pin_checks::test_ui_skip_mark_is_neutral_... (T2),
test_w2_round2::test_no_marks_no_correction_and_the_idea_page_lists_the_diagram_marks (T6), test_wave4_verify_fixes::test_every_stage_page_header_has_a_next_button (T4).
The earlier 3 failures in `test_altium_place.py` (from A3) are fixed. `node --check`: only `idea.js` (T1).

## Follow-ups from the orchestrator's check
1. `test_read_texts_give_no_notice` no longer patches its input: it asserts `finished-board.PcbDoc` gives `texts is not None`.
2. `test_altium_place.py::test_place_unread_designators_is_a_notice_not_a_problem_and_nothing_is_restored` runs the real `place_on` with `texts: None`: notice in warnings, no problem, `_restore` not called, `placed == ["R1"]`. Fails with the `verify_notices` line removed from `bridge.py` (shown: the notice assertion fails).
3. This suite run.
4. A1 arc convention, measured on real data:
   - Frozen 27/11 board: 25 arcs, ALL in components (silkscreen); copper non-component arcs: **0**, so 0 end points to compare. The golden test gets no assertion from it (nothing to assert).
   - finished-board.PcbDoc: 1 copper arc (layer 32, 12V, a1=225, a2=270), 2 computed ends: end 2 is on a track end of layer 32 (0.0 mm), end 1 is on a via at (75.2602, 90.0684) (0.0 mm; it is 1.05 mm from the nearest same-layer track end, which is why the earlier count said 1 of 2). With y mirrored neither end lands on anything. So 2 of 2 ends land on real copper with the A1 convention, 0 of 2 mirrored. This is one arc: thin, but it is real data and it separates y-up from y-down. Added as `test_a1_arc_angle_convention_matches_the_real_board`. The tolerance (0.01 mm) was not tuned: the real hits are at 0.0.
   - rules-board.PcbDoc has no copper arc. In-component arcs (silkscreen) do not join tracks, so they say nothing about the convention.
   - A via-covered corner is skipped by `covered()` anyway; the arc rule only matters for a track-to-track joint.
5. `unread` on the frozen 27/11 board is `[]` (Tracks6 1134 records of 49 bytes, Arcs6 25 of 60, both consumed exactly). Same for finished-board (45/56) and rules-board (49/60). The minimum lengths 33 and 45 are not file-format facts: they are the end of the last field `parse_tracks` (width at bytes 29-33) and `parse_arcs` (width at 41-45) read; a shorter record cannot be parsed, so it is called damaged. Real records are longer (45-49 and 56-60).

## Not verified
- Nothing here ran against Altium. The `bridge.py` line that adds `verify_notices` to `warnings` is covered only by the place-test fakes (no new assertion on it).
- A2 truncation was simulated, not a real damaged file written by Altium.
- No "needs live check" items remain (A4, BoundingRectangle, bridge 20-24 untouched; A5 withdrawn).
