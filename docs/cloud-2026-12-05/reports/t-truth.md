# T: truth check of walk W3 replies (6 turns)

Method: files only (no server, no engine). Walk copy = `walks/w3-project/`; frozen = fixture `final-e2e-4l-1127/project`.
Points: (1) did it / is in files + timeline, (2) citations open, (3) numbers right, (4) answers the question, (5) next step is on the page.

## Failures, most severe first

### B1 BLOCKER, turn 5: "I can't find any part you accepted as a risk."
Quote: "I can't find any part you accepted as a risk. ... I can't see it from here."
Files: `bom.json` (walk) has `pin_decision.status=accepted`, `reason ""` for 6 lines that still stand: U2, U4, U5 (basis datasheet_page, p.6 each), D1, D2 (polarity), J3 (blind), all dated 2026-11-27. U1 also had an acceptance (`library-log.jsonl:36`, 2026-11-27, datasheet_page p.39) that no longer stands ("accepted on 2026-11-27, pins changed since", walk bom.json U1 pins_issues). The DFM page lists "Accepted risks (3): D1, D2, J3 ... no reason recorded" (w3.md step 19). The BOM page shows "Checked by you" for U2/U4/U5 (step 6). So the right answer was: D1, D2, J3 accepted without datasheet page (no reason recorded); U2, U4, U5 accepted with a datasheet page, no reason recorded; U1's acceptance lapsed. The reply also says "no reasons to give" while omitting that the reason field is empty on every one.
Likely cause: the agent state has no pin decisions (the reply says "the current state lists 10 parts ... unverified"; it only got the unverified list, not `pin_decision` / the DFM Accepted risks block). Not shown by the files which text it was given; this is inferred.

### B2 BLOCKER, turn 1: "Its pins came from the symbol, not from a datasheet check."
Files: frozen `bom.json` U3: `pins_status verified`, `pins_basis datasheet`. `library-log.jsonl:31`: 2026-11-27T03:16:39 verify_part U3 `verify pass`, method pin-table, "BME280.pdf: pin table of the datasheet (8 pins matched by number and name)". So U3 WAS checked against the datasheet.
U3 state changed between frozen and walk: walk `bom.json` U3 `unverified`, basis "", issue "checked before evidence records existed: press Re-check datasheets to verify the pins again". Only that line changed in the pin fields besides the unrelated not_checked/not_applicable fills. Cause in the code: `scripts/store.py:3865-3871` `pins_evidence()` returns that reason when the library entry has no `pins_evidence` dict; the 11-27 check predates the field (fixture has none for any line; the walk copy adds `"pins_evidence": null` everywhere). So the status was recomputed on load, no one un-verified it. The reply states the cause wrongly ("came from the symbol") instead of the true one (old check has no evidence record; re-check needed). Likely cause of the wrong sentence: the agent saw only the status, not the reason string or the log.

### F3 HIGH, turn 6: "Nothing was changed in this turn."
Files: walk `bom.json` Y1 `supply` replaced (stock 302->191, price 0.0838->0.0833, `checked_at` 2026-11-27T02:14 -> 2026-12-05T14:28:16); `cost_per_board` 0.0838->0.0833; sum of cost_per_board 22.2851 -> 22.2846 (header 22.29 -> 22.28, w3-chat.md note); BOM footer "Checked" date moved. The same turn's own text says it ran check_availability. Also Y1 `lcsc` empty -> C479202 (see note below). A stock check that updates the BOM is a change; the "Changed in this turn" line did not say so. The old 302 reading was overwritten (only the reply keeps it).
Note: other lcsc fills (U5 C435835, Y2, R3, C15-C18, C22, R4) and `pins_status` fills (not_applicable/not_checked) also differ frozen vs walk; the timeline shows them before the first walk chat at 14:21? Not provable from timeline; likely load-time recompute. Treat as not attributed.

### F4 HIGH, turns 3-6 (and 1,2 partly): "Next" is not what the page offers
Step log: the Layout page says "No PCB file in the project yet"; "Route board" / "Check board" are not buttons there (w3.md steps 8, 14, 18, 23; H1/H5/H7 in 20, 22). Turns 3, 4, 5, 6 end "press Route board / Check board on Layout". The page does offer "Route the board" (top right, Outputs) and "Open DFM", "Fix the board" in step log, all of which lead to that same Layout page. Turn 1 and 5 and 6 closings do not follow from the question (U3 / accepted risks / Y1 stock): all give the J1 annular-ring step. Each reply also adds a "Tracked on your Findings list: F-0xx" step for a pure question (F-039..F-046, ledger.json) with a title for turn 1 that is the closing line ("Next:** fix the board DRC violations..." F-040).

### F5 MEDIUM, turn 3: "CPL: stale. It couldn't be read again (missing olefile module)."
`w3-usage.txt` (outputs block): CPL is "stale: the placement changed since (PcbDoc or BOM)". The olefile text appears only in the reply (w3-timeline.txt:726), not in any file. The turn had a red "1 step failed" line. The reply puts an internal failure in the main sentence as a reason for staleness, which the usage file does not back. Also "All four exported files" but the page header says 3 out of date (and usage lists the manifest twice: `Final-E2E-4L_order_manifest.json` and `final-e2e-4l_order_manifest.json`).

### F6 MEDIUM, turn 5: list wording
"10 parts whose pins nobody has checked against a datasheet or accepted: U1, U3, F1, J1, J2, Y1, Y2, SW1/SW2, D3 and D4". 10 lines / 11 designators matches the Outputs warning (timeline:705). But U1 had an acceptance that lapsed, and J1, J2, D3, D4 are `verified` by library model (walk bom.json), which the reply does not distinguish.

### Minor
- Turn 1 "verify run can check it. ... verify, fix or accept U3": correct pointer (DFM > Unverified parts), button there is "Check datasheets" while U3's text says "Re-check datasheets" (page disagrees, w3.md step 17).
- Turn 2 "JLC clips silk off pads": `shared/reference/jlc/pcb-capabilities.en.md:135`, `jlcdfm.en.md:97` only give silk-to-pad thresholds (Warning below 7 mil); the "clips" claim is not in the references I searched. Turn 2 "mostly around J1, U1, U2": no DRC list in the project files; not verifiable.

## Per-reply table

| W | T | 1 did / in files | 2 citations | 3 numbers | 4 answers question | 5 next step on page | Evidence |
|---|---|---|---|---|---|---|---|
| W3 | 1 U3 unverified | FAIL: wrong cause (B2); "Step added" F-039 and F-040 exist in ledger.json (F-040 is a copy of the closing line) | OK: BME280.pdf is in frozen `sources/` (BME280.pdf + .txt) | n/a | PARTLY: right pointer, wrong cause | FAIL: J1/DRC step is unrelated to U3; the DFM button is "Check datasheets" | walk bom.json U3; library-log.jsonl:31; store.py:3865 |
| W3 | 2 DRC | OK: F-041, F-042 in ledger; "from earlier notes" matches notes.md Open Risks | none cited | OK: 252+160+4+8 = 424; 7+1 = 8 matches notes.md "7 board clearance, 4 J1 annular ring, 1 silk-to-silk"; page banner "424" | OK | PARTLY: "fix in Altium, tent, re-check on Layout": Layout has no check button (no PCB file) | notes.md Open Risks; w3.md 8, 9 |
| W3 | 3 changed since outputs | PARTLY: stale list matches usage; olefile not in files (F5); says "nothing changed" ok (ledger F-043 added, said so) | none | n/a | PARTLY: "what changed" not answered for BOM (what changed in BOM not said) | FAIL: "press Route board or Check board": not on Layout | w3-usage.txt outputs; w3.md 16 |
| W3 | 4 left before order | OK: items match outputs/DFM pages; "10 parts" matches; stock last run 2026-11-27 true at that time (frozen Y1 checked_at 02:14, 11-27) | none | OK: 10 | PARTLY: omits JLC DFM report upload and open design-review items shown on DFM (w3.md 66) | FAIL: same Check board button | timeline:705, w3.md 66 |
| W3 | 5 accepted risks | FAIL: B1 | none | n/a | FAIL | FAIL: unrelated J1 step; question not answered | bom.json pin_decision; library-log.jsonl:36-43 |
| W3 | 6 Y1 in stock | FAIL: "Nothing was changed" (F3); check ran (BOM `checked_at` 14:28:16 matches 14:28) | check_availability, LCSC C479202; datasheet S3225000081040.pdf is in sources | OK: 191, $0.0833, 302 before, 5 boards x 1 = 5 units (the project rule elsewhere adds a margin of 10: ledger F-001; 191 covers it) | OK: yes | FAIL: unrelated J1 step | bom.json Y1 supply |

## Not verified
- What the engine was actually given as state per turn (no prompt capture in the files): causes above for B1, B2 are inferred from the code and files, not from the prompt.
- Whether the olefile failure really occurred (only the reply and the red line in the step log say so).
- The DRC group counts' locations (J1/U1/U2) and "JLC clips silk": no violation list in the project.
- Shots (`shots/w3-*.png`) were not opened by me; I relied on the step log's text of them.
- Datasheet page content: no page numbers were cited in these 6 replies, so no page check was possible.
- Which of the lcsc / pins_status differences frozen vs walk happened at load and which during the walk.
