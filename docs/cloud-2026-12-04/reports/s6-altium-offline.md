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

## Suite
Full suite run once on the first 7 commits: 9 failures = the 6 known (T1-T6) + 3 in `test_altium_place.py` caused by A3 (fixed, see A3). After that I re-ran only the touched files (routing audit, A3, lint, altium_place, golden, stack tests): all pass. I did not re-run the full suite after the A5 revert and fake fixes. `node --check`: only `ui/js/views/idea.js` fails (known R1/T1).

## Not verified
- Nothing here ran against Altium. The `bridge.py` line that adds `verify_notices` to `warnings` is covered only by the place-test fakes (no new assertion on it).
- A2 truncation was simulated, not a real damaged file written by Altium.
- No "needs live check" items remain (A4, BoundingRectangle, bridge 20-24 untouched; A5 withdrawn).
