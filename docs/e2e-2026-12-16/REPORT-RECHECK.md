# Re-check 16/12, main 77f8fa4 (Chrome "Browser 1", 1034x580). Confusions continue from C52 in student-confusions.md.
| Check | Result | Evidence |
|---|---|---|
| 1 Create Altium project, Altium closed (Final-E2E-1216b, Settings -> Create an Altium project, no chat) | PASS | one X2.EXE, ok in 156 s (POST /api/altium/create 200), project + PcbDoc + Main.SchDoc linked; no "second Altium" (failure path therefore not seen) |
| 1 Loading sign on a cold page | PASS | "Opening the project. The first start can take about 20 seconds." |
| 2-6 | NOT RUN YET | stopped at 91% of the 5-hour window |

## Round 2, main 2c41165 (app loaded in a 1034x580 frame)
| Check | Result | Evidence |
|---|---|---|
| 2 JLC zip refused in plain words | PASS | "The JLC zip was not made. 8 nets of the design have only one connected pin: FLASH_CS (only U3-1)... Connect the other end of each on the Schematic page (or ask the agent to), or mark the pin as NC..., then make the zip again." BUT DFM step 1 still says Done with the old zip from the unconnected board and its download icon |
| 3a Move Y1 118 mil, save, Place -> Keep | PASS with a finding | ok in 76 s; 36 others: only C3 moved (1063,531 -> 1220,413), stated "Moved C3: it overlapped Y1", routing removed (said twice in one text). Finding: the same result still warns "board check: C3 and Y1 overlap on the board (pads, 3D body or sil..." |
| 4a No "Saved in Altium" banner after the app's own Place | PASS | no banner after this Place |
| 4b Banner after a save by hand | PASS | "Saved in Altium: Final-E2E-1216.PcbDoc. The system still shows the board as it was before." |
| 3b Place -> Keep again, nothing changed | PASS, with a note | 7 s: "Kept Y1... Nothing else had to move, so the board was not changed"; "designator R1 is over pad J1-3" only a warning. Note: it still asks "You moved Y1 by hand..." though nothing was moved since the last Keep (C54) |
| 5 Notice row one line, 1034x580, chat closed (Idea, BOM, Schematic, Layout, Outputs; measured from the page) | PASS | one row on every page; long run answer is ellipsised ("Kept Y1 where you placed it by hand. Nothing...") |
| 5 Now / lead / black button agree | FAIL | header Now "Route the board" while the black button is "Next: BOM" (Idea) and "Build library" (BOM) |
| 5 Chat open; "Decide N open pins" opens the list | NOT RUN | quota; no open pins left in this project |
| 2 Bulk "Mark all as NC" no longer sweeps functional pins | NOT SEEN | pins of 1216 were already marked NC |
| 6, 7, 8 | NOT RUN | weekly quota 82% of the 83% limit |

Note: the red "JLC zip was not made" message stayed on Rules and Layout until closed by hand.
