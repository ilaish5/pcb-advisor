# Fresh E2E 8-9/12/2026 - final report

Run folder: this folder (copied from C:\Users\ilaish\pcb-e2e-1208). Main at start: 672d203. Project: Final-E2E-4L-R3 (new, from S1), PCB_ADVISOR_HOME C:\Users\ilaish\pcb-home-1206.
Engines in the app: Claude Code at every stage (Antigravity not tested: its Gemini quota was out until 14/12).
Roles: student Sonnet (Chrome); lecturer Opus (S1-S6), Sonnet (S7); designer Sonnet; engineer Opus (S1-S2), Sonnet (S3-S7); alti Sonnet (S3-S6); producer Sonnet (S8). Reviews were moved to Sonnet from S3 to fit the weekly quota.

## 1. Verdict
The whole flow S1-S8 was completed through the browser, for the first time in these runs: idea -> BOM -> library -> schematic -> placement -> routing -> outputs -> JLC upload.
- The router routed 35 of 35 nets on the first try, with 0 open, planes on the inner layers and tented vias. JLC accepted the Gerber zip as a 4-layer 50 x 50 mm board, $8.00 for 5 pcs.
- Every stage passed the lecturer gate, each after one FIX round.
- Owner priority 1 (zero technical errors) is NOT met. The placer leaves supply pins without decoupling and says nothing about some of them. USB D+/D- are not routed as a pair. Ledger counts and the order note contradict the student's decisions.
- Owner priority 2 (effortless use) is NOT met: 225 confusion entries, and the chat panel loses typed text and goes blank.

## 2. Stage table
| Stage | Result | Lecturer | Main system findings |
|---|---|---|---|
| S1 Idea | 15 requirements, v3 | FIX -> PASS | layer pick in New project did not take; raw error "idea.diagram.edit: shape f_board not found" while the chat claimed the diagram was updated (store.py:3243); "(assumed)" stays in confirmed rows (store.py:2524); Accept all still leaves 7 per-row confirms |
| S2 BOM | 26 lines, 45 parts, $25.63/board | FIX -> PASS | first proposal missed 17 parts, every card pre-ticked; decoupling short of datasheets (F411 VDD 4.7 uF, IMU/BME280 VDDIO) with the agent saying "nothing wrong"; invented explanation of the "No source" tag; Y1 gm_crit never checked |
| S3 Library | 26 of 26 built | FIX -> PASS | J1 3D body rotated 180 deg, reported only as a 1.48 mm offset; U6 USBLC6 symbol pins unnamed, all Input; "Datasheet unreadable" flag not cleared after a datasheet swap (store.py:2180); reason silently cut at 400 chars, losing "UNVERIFIED" (ledger.py:549); ghost F-002 (page-scoped ledger, ledger.js:103); no attach button where the panel says "attach a datasheet" |
| S4 Schematic | 45 parts, 34 nets, 2 sheets, ERC 0 errors | FIX -> PASS | false "BOOT0 floats" (per-sheet check, coverage.py:330), repeated after it was closed; "Draw in Altium" offered with no netlist (stages.py:107); stage green before ERC; limits list says "no ERC step" next to an ERC result (limits.py:53,57); agent read "yes, replace" as no |
| S5 Placement | 50 x 50, 4 layers, 46 parts | FIX -> PASS (ruling in DECISIONS.md) | C18 VCAP1 15.95 mm from pin 22, not seen as a supply net (layout.py:57); U1 pin 9 VDDA nearest cap 6.6 mm, C11/C19 placed at pin 36 and the warning names the wrong pin (layout.py:2111); U6 ESD 7 mm from J1; no way to move one part or re-place with priorities; inner layers empty Mid-Layer 1/2 with no warning; board resize 2.5 min with no progress |
| S6 Rules/Route/DRC | 35/35 nets, 0 open, 662 tracks, 138 vias, GND Mid1, +3V3 Mid2; DRC 138 (11 JLC-reject) | FIX -> PASS (in S7) | USB D+/D- not routed as a pair (D+ on Bottom via 3 vias, 1.4-1.9 mm apart); +3V3 plane cut by 33 signal tracks unannounced; the preset's 2 mil mask expansion makes the 115 slivers incl. 11 rejects at J1; agent retracted a sourced 0.1 mm JLC limit (jlc_preset.py:204); extra J1 mask rule had no effect and nothing checked it; accepting in Findings does not unblock Outputs (readiness.py:315-343) |
| S7 Outputs | 21 files via "Make anyway": BOM_jlc 25 lines/46 parts, CPL 46, Gerber 11 layers + 3 drill | PASS | order note says "138 open" after every DRC rule was accepted (readiness.py:144-179); empty "()" in the gate text (readiness.py:340); "Board unfinished" after Make anyway; 23 open findings on Outputs vs 8 on Layout (duplicates, chat sentences as findings); no Gerber viewer |
| S8 JLC | Gerber zip accepted: 4 layers, 50 x 50 mm, $8.00 / 5 pcs | - | DFM viewer and BOM/CPL upload are behind the JLC sign-in / cart: F-034 (J1 mask dams) and the CPL rotations are NOT verified |

## 3. Student confusions
225 entries (C1-C225): S1 31, S2 42, S3 30, S4 40, S5 39, S6 30, S7 13. The designer answered every entry (roles/designer-S1..S7.md); almost all are real, most are FRICTION. Recurring themes:
1. Chat panel: typed text lost (C25, C50, S5), panel goes white while the agent answers (S5-S6, designer: worst UX item).
2. Three different "Next" instructions (chat, page line, button); the chat "Next" points to the wrong stage.
3. Counts that disagree (6 vs 7 guesses, Accept 12 vs Dismiss 10, findings badge vs list, 23 vs 8 open).
4. Findings scoped to a page or to no page, so the student cannot see them; duplicates of one defect.
5. No clear "stage done" state; rail dots stay red/orange after the stage's work is done.
6. Long Altium actions with no progress (board resize, first build).
7. Internal error strings and unsourced claims shown to the student.
8. Buttons that change under the cursor (Confirm idea -> Next: BOM).

## 4. Not covered
- Antigravity engine (quota out). Hidden-board acceptance. JLC DFM viewer and assembly preview (sign-in wall). A live Altium view by alti (MCP tools not granted to the nested sessions; alti worked from saved files and the system's scripts).

## 5. Files
roles/ (student log, confusions, actions jsonl, every reviewer report per stage), screens/ (S1-S8), prompts/, DECISIONS.md, RUN-STATE.md, producer-upload/.
