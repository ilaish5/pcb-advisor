# Live E2E 13/12/2026 - PCB Advisor on main (student only)

Project `Final-E2E-1213`, 4 layers, STM32F411 USB-C sensor hub, Claude Code engine. Chrome only, plus Altium MCP for the hand edits. Screenshots: `RUN/screens/` (S1-S8). Confusions: `student-confusions.md` (C1-C43).

## Stage results
| Stage | Result | Note |
|---|---|---|
| S1 Idea | done | 3 gates (Accept all, Confirm all guesses, Save) then Confirm; layout jumps made clicks miss (C2-C4) |
| S2 BOM | done | agent's first BOM had wrong quantities and no decoupling/load caps; fixed in 3 chat rounds (C5-C6); 32 parts, stock checked |
| S3 Library | done 24/24 | J3 microSD failed with a raw easyeda2kicad error, swapped to TF-01A (C11-C13) |
| S4 Schematic | done | 2 sheets, 33 parts, 27 nets; ERC 0 errors, 1 warning at the end; agent asked "yes/no" twice (C22) |
| S5 Placement | done | 33 parts; 3 load-cap/decoupling distance findings |
| S6 Rules, Route, DRC | done | rules applied; routed 27/27 (409 tracks, 89 vias), DRC clean; routed 3 times |
| S7 Outputs | done | 21 files in Altium; JLC BOM has R7 without LCSC number and no check (C40) |
| S8 DFM | reached | stopped before any JLC site step; "Make it on Outputs" gave no zip/feedback (C41, C43) |

## Check list
| Item | Result | Evidence |
|---|---|---|
| Placement: block centred, no empty thirds | PASS (first placement, roughly centred) ; after "Only change the outline" it is off centre (expected) | S5-08, S5-21 |
| Crystal load caps next to their crystal | FAIL: C8 6.6 mm from Y1 pad 1, C11 4.6 mm from Y2 (limit 4 mm); app reports them as findings F-015/F-016 | S5-09 |
| ESD part near USB connector | PASS by eye (D1 beside J1); no finding raised, not measured | S5-08 |
| Library finding for 3D model away from its pads | NOT REACHED (no such finding appeared) | - |
| Resize on placed board: one question, 2 buttons | PASS: dialog "Resize the board" with "Place all parts again (removes routing)", "Only change the outline", Cancel | S5-19 |
| Route twice: same result | PASS: both runs 27 nets, 409 tracks, 89 vias, DRC clean (5m45 and 5m15) | S6-04, S6-06 |
| Route time said honestly | FAIL: result text gives no duration; only the live timer says "Still working... N min" | S6-04 |
| "Try Altium's autorouter on the N open nets" | NOT REACHED: every net routed | - |
| Hand move: banner | PASS "Saved in Altium: Final-E2E-1213.PcbDoc... [Update from Altium]" | S5-11 |
| Hand move: Place keeps part | PASS: R4 x 1555.118 -> 1705.118 mil after re-place, kept; but the rest of the block was re-shuffled | S5-15 |
| Hand route one net: Route keeps it, wording | PASS: "nothing to route... kept as you routed them: 1 net"; verified in Altium (LED2_A tracks still there). Button says "nets you routed by hand are kept" - wording close, not identical | S6-09 |
| Schematic value change: Draw refuses until Update | PASS: "Your saved changes in Altium are not taken in yet. Click Update from Altium first, or Draw anyway (your changes are lost)" | S6-11 |
| Update from Altium: preview, Apply | PASS, with a stale notice left after Apply (C38) and my C1 change hidden under "and 5 more" (C37) | S6-12,13 |
| Dot colour after resize: Layout amber, not red | FAIL: Layout dot was hollow/grey after the resize, green after Route; never amber | S6-01 |
| Extra: new PcbDoc has 4 layers and 50x50 from the Idea (P06) | FAIL: 152.4x101.6 mm, 2 layers; needed Set board + Place parts | S5-02 |

## Confusions
All 43 in `student-confusions.md` (C1-C43, same folder in the docs copy).

## Top 5 problems (what stops a student most)
1. Two-click buttons: Place / Route on a board that already has content show only a tooltip + notice on the first click ("Replace the placement...", "Route again..."); the first click looks dead or starts a short ghost "Routing" widget (C26, C35, C36).
2. First BOM is wrong and nothing warns: quantities contradict their own role (R1, D2, R3, R5), no decoupling or load caps, R7 without LCSC and "no checks open" in the order check (C5, C6, C40). A student could order a wrong board.
3. Library failure is a raw tool error ("[ERROR]... package 'SMD' is not one the tool generates") and the suggested fix (manual KiCad zip) is off-limits for a student (C12).
4. Agent chat does not take a "yes" and bounces to Altium chores (redraw "Answer yes/no" twice, Compile-and-read-Messages findings, 02.SchDoc not saved) (C20, C22, C18).
5. New PcbDoc ignores the Idea (152x101 mm, 2 layers) and placement misses its own limits (load caps 6.6 mm, decoupling 4.3 mm); the Layout dot never shows amber; routing takes ~5.5 min with no time in the result (C23-C25, C31, C33-C34).

## Not done / limits
- Autorouter button, 3D-model finding: not reached. JLC website steps: not started (by instruction).
- I used Altium MCP tools to edit; the first MCP calls hit another open board (`situs60e`, left open in Altium by an earlier test) until I refocused the project board by script; the app and my tools share Altium focus (C39).
- The R4 hand move and the LED2_A hand route plus the C1=2.2uF value edit remain in the project; the project is a test vehicle.
