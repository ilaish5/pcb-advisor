# Live E2E 16/12 - PCB Advisor main 7b6962d (student, Chrome "Browser 1", window 1034x580)
Project Final-E2E-1216, 4 layers, Claude Code (sonnet). Screenshots in screens\, confusions in student-confusions.md.
STATUS: complete. All stages walked; S8 stopped before the JLC site.

## Stages
| Stage | Result | Note |
|---|---|---|
| Start | PASS | opening with no project shows the last project (WinChk-1211); demo untouched (bom.json 7/12 00:50, usage-log 9/12, 13 files) |
| S1 Idea | done | "Accept all and save" works; then "Confirm all guesses (2)" appears in the same spot; size 50x50 taken from text |
| S2 BOM | done | first BOM: 6 wrong quantities, no self-correction; one click on "fix the quantity" fixed all 6 (37 parts); MPNs took 2 more chat requests; 24/27 lines in stock, 3 without MPN |
| S3 Library | done after a blocker | 2x create failed silently, got in via Link; build 171 s: 24/27 (3 lines had no MPN, agent had claimed C2's), after asking again 27/27 |
| S4 Schematic | done | agent's own draw step refused ("verbatim quote"); Draw in Altium: 37 parts/36 nets on 2 sheets; ERC 8 errors 1 warning; value change R1 5.1k->4.7k -> banner, Draw refused, preview, Apply, no stale notice: PASS |
| S5 Placement | done, 1 FAIL | 50.0x50.0 mm (1969 mil), 4 layers. a) R5 moved: one question, Keep: only R5 differs (36 identical) PASS. b) Y1 moved: Keep FAILED "designator R1 is over pad J1-3", nothing placed, no way on. d) Place everything again = first placement exactly; Back after page reload restored R5/Y1 positions: PASS |
| S6 Rules/Route/DRC | done | rules: 6 added 6 updated (98+117 violations -> 0); route 28/28, 415 tracks, 93 vias, 4 min 34 s, DRC 2 cosmetic; second run 4 min 25 s identical counts. Time is in the result text. Back-to-previous on routed board: not on the page (FAIL) |
| S7 Outputs | done with FAIL | 21 files in Altium; JLC BOM 23 lines all with LCSC; zip made although flash/IMU SPI nets are unconnected (after "Mark all 18 as NC"); C16-C19 absent from BOM though agent said C15 carries C15-C19 |
| S8 DFM | reached | page lists the steps up to "Open jlcdfm.com"; not opened, nothing uploaded |

## Check list
| Item | Result | Evidence |
|---|---|---|
| No `demo` project made or opened by itself | PASS | opens last project; demo files unchanged, 13 files (S0-01) |
| Notice row: one line, nothing cut | FAIL | chips cut to "S." / "Ac..." / "Cre...", wraps to 2-4 lines, once a ~10-line column (S1-07, S2-08, S3-11, S4-04) |
| Notice row: leading item is what to do next | FAIL | Idea "Saved - version 2"; Schematic "Outputs wait"; needed pins item hidden under "3 more" (S1-08, S4-05, S7-03) |
| Answer of a run shows in the line | FAIL | both failed Creates show nothing (S3-05); "Kept R5..." only inside the panel (S5-07/08) |
| After a refused run the way on is visible at once | FAIL | Create: nothing; Keep failure: panel has no button (S5-11); Draw refusal: panel closed, but top banner has Update (S4-08, PASS for Draw only) |
| "more" reachable and working | PASS | "1 more", "3 more" open and their buttons work (S7-03, S7-04) |
| S1 dock in one place, "Accept all and save" | PARTLY | works; then "Confirm all guesses (2)" appears in the same spot; size 50x50 follows text (S1-05/06) |
| S2 quantities/decoupling on first turn or self-correction | FAIL | 6 wrong quantities, no second turn; fixed only after student pressed fix (S2-03/04) |
| S2 stock / LCSC checks clear | PARTLY | "27 in stock, 0 short, 0 unknown" clear; 3 lines without MPN needed 2 extra requests |
| S2 alternates, "(part N of M)" | NOT REACHED | not asked / not seen |
| S3 library failure in plain words with way on | PASS | "No part number ... no footprint", "Find a part" (S3-10) |
| S4 Altium value change: notice, Draw refuses, preview, Apply, no stale | PASS | S4-07..10 (R1 5.1k->4.7k) |
| S5 new PcbDoc = Idea size + 4 layers | PASS after Place | 1969x1969 mil, 4 layers; before Place the page warned size/layers differ (S5-01) |
| S5a move resistor, one question, Keep | PASS | 36 of 36 other parts identical in mils; only R5 (1614,689 -> 1614,571) (S5-06..08) |
| S5b move crystal, Keep | FAIL | "designator R1 is over pad J1-3", placement rejected after 66 s, no way on (S5-09..11). R1 had not moved |
| S5c Keep again, same board | NOT REACHED | no successful second Keep |
| S5d Place everything again + Back, reload, forward | PASS | everything-again = first placement; Back restored R5/Y1, forward restored again; button buried under 9 log lines (S5-12..14) |
| S5e other reason before the question | NOT REACHED | |
| S5f resize: one question | NOT REACHED | quota |
| S6 route time shown, progress, stop | PARTLY | "in 4 min 34 s" in result; progress says nets and round, no usual time; Stop button present, pressed too late to judge |
| S6 second route: question, same result | PARTLY | same 28 nets/415 tracks/93 vias; question only after a ~13 s run that the server refused (S6-06/07) |
| S6 Back to previous placement on routed board | FAIL | button not on the page after routing (S6-10) |
| S6 hand route one net / Route the rest / autorouter | NOT REACHED | quota; no open nets |
| S7 outputs, zip, BOM with LCSC | FAIL | files and LCSC fine, but zip made with 8 unconnected flash/IMU nets (S7-07) |
| S8 DFM page to the JLC step | PASS | S8-01 |
| Now button does what it says | FAIL | "Decide 18 open pins" does nothing on Schematic (S7-02) |
| Plain "yes" after an agent question | NOT REACHED | |
| No stale or double notices | FAIL | app's own Place raises "Saved in Altium... as before" (S5-04/05); stale C16-C19 warning |

## Top problems, ranked by how much they stop a student
1. Silent failure to create the Altium project (blocker, S3). Steps: Altium closed; new project; approve BOM; "Create the Altium project first" -> "Create an Altium project". 424 s, then log (12:24:53): "**A second Altium was started** ... X2.EXE process 3796, 6728, 10224 ... close the extra Altium window and run the step again." Page shows nothing; no extra window existed. Second click (12:32:53): "...already holds an Altium project; I never overwrite one. Link it instead." - again nothing on the page. Way out found by guessing: "Link a project" -> Settings -> "Link a project" -> pick the name. Machine: 8 GB, free RAM fell to 75 MB.
2. A board with flash and IMU not connected goes to JLC (S4/S7). The netlist left the IMU and flash SPI pins open ("I couldn't map them without the STM32F411 datasheet"). The offered one click "Mark all 18 as NC (no datasheet for 1)" marks them NC; outputs are "Current"; the zip is made with a red toast: "The board does not match the design (8 problem(s)): Net 'FLASH_CS' has only one connected pin (U3-1)... These Gerbers would be made without those connections."
3. Keep after moving a crystal fails (S5b). Steps: Place; move R5 3 mm, save, Place -> Keep (ok); move Y1 3 mm, save, Place -> Keep. "Placed 37 parts but the saved board does not check out: designator R1 is over pad J1-3 The board file was put back as it was before (backup kept)." No button. Altium's open board still showed C3 at the rejected spot.
4. BOM from the agent is wrong and its claims are not checked (S2). First turn: R1, R6, C3, C5, R3, D2 quantity 1; no self-correction; "Approve all" not blocked. Later it claimed C2 has C15850 (no MPN set) and "The card now carries C15-C19" (BOM has only C15); Place then reports 7 decoupling caps for 10 supply pins.
5. "What do I do now" disagrees with itself. After BOM approval: Now "Next: BOM" (while on BOM), notice "Create the Altium project first", chat "Draw an example schematic?", button "Build library". Black buttons: "Download .RUL" while Now says Apply the rules; "Decide 18 open pins"/"14 parts' pins to check" while the next step is Route/Generate. "Decide 18 open pins" only jumps pages; the pins list is under "3 more". 14 parts need 14 separate "Confirm pins".
6. Notice row is not one calm line at this window width (1034x580) and is unreadable beside the chat (see check list).
7. The app's own save is reported as the student's edit: "Saved in Altium: ...PcbDoc. The system still shows the board as it was before." right after the first Place.
8. The page's "Ask the agent to write the schematic" ends in red "This step did not run: I could not match it to what you wrote. Say it again in the chat" (verbatim-quote rule), after the reply said it was drawing.
9. Undo is hard to find: "Back to the previous placement" sits under the step log, and is gone after routing.

Known, not re-investigated: white page ~20 s after a cold open and after Create project; header "Now" and "+N more" repeated by the notice row.

## Not reached
Alternates and "(part N of M)", S5c, S5e, S5f resize, hand-routed net, Route the rest / autorouter, plain "yes", anything on the JLC site. Weekly quota 71% at the end (limit for this round 73%).

## Notes on the test itself
Hand edits by Altium MCP: R1 value 5.1k -> 4.7k (still in the project), R5 and Y1 moved. No code changed, nothing committed. Altium was left running (one X2.EXE, started by the app); no process was killed.

Confusions: 51 (C1-C51) in student-confusions.md.
