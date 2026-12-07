# E2E rerun 7/12 - final report

Run folder: `docs/e2e-2026-12-07/`. Stages covered: S3 Library to S8 Producer (S7 Outputs ran on the unrouted board; S8 reached JLC but stopped at the sign-in wall).
Board: Final-E2E-4L-R2 (50 x 50 mm, 4 layers, STM32F411 + sensors). Main base: 72c19b6, branch windows/altium-check-1206.

## 1. Verdict

The run did not reach a finished board. S3, S4 and S5 passed only by orchestrator ruling, after the lecturer said FIX at every gate. S6 ended with no copper on the board. The router routed 35 of 35 nets in 4.5 minutes, and the system then threw the result away. The stated cause was "346 silk problems". The real cause was 3 open connections. The system also hid the one button that keeps a partial route. Several statements by the system were false (J3 "datasheet evidence", "no ERC step", "routed count not on record", "constraint changed"). The generic tools of S3 to S5 mostly work: the library built 24 of 24 lines, the schematic is electrically correct, and the 50 parts were placed. But owner priority 1 (zero technical errors) is not met. S6 is a blocker for any run that wants Outputs.

## 2. Stage table S3-S6

| Stage | Student outcome | Lecturer gate | Engineer WRONG / BLOCKER | Alti findings | Orchestrator ruling |
|---|---|---|---|---|---|
| S3 Library | Library built 24 of 24 lines, IntLib installed. J1, J3, U5 pins confirmed. J2, Y1, D1/D2, SW1/SW2 confirmed. Y2 stuck at "Accepted risk". J3 checked from memory (no pin document). | FIX, FIX (2 rounds) | 5 / 0 | 1 WRONG (exposed pad named PAD), 3 FRICTION, 2 COSMETIC. 24 symbols, 18 footprints verified. | PASS by ruling 02:56. J3, "2 lines" banner and Y2 recorded as system findings. |
| S4 Schematic | Drew 3 sheets, 50 parts, 35 nets. ERC 0 errors, 5 harmless warnings. F-002 (J3 order) re-accepted from memory. F-004 left Open. J1 checked. | FIX, FIX (2 rounds); F-004 and J1 resolved, F-002 not | 2 / 0 | 0 WRONG, 3 FRICTION, 4 COSMETIC. U1 pin 49 is on GND. All cross-sheet joins proven by the ERC. | PASS by ruling 04:08. F-002 gap recorded. |
| S5 Placement | Board set to 50 x 50. 50 parts placed in 88 s on 4 layers. Two re-placements failed ("no room"). Constraints fixed on the Idea page (J1 top, J2 right, saved v6). Y2 and two decoupling caps still open. | FIX, FIX (2 rounds); ESD distance not tracked | 4 / 0 | 3 WRONG (microSD mouth likely faces inward, Y2 8.13 mm, caps at pins 24 and 9), 2 FRICTION, 1 COSMETIC, 1 UNVERIFIED | PASS by ruling 04:29. The system faults are recorded. Board keeps the first placement. |
| S6 Routing / DRC | Route board ran about 5.5 min and was rejected, board restored with 0 tracks. Check board: 287 DRC (158 un-routed). Student accepted nothing. | FIX (round 1) | 6 / 1 | 1 BLOCKER (0 tracks, 0 vias, 0 pours), 3 WRONG, 2 FRICTION, 1 COSMETIC, 1 UNVERIFIED | No ruling written. The run stopped at S6 (see section 5). |
| S7 Outputs | Exported BOM (JLC) and CPL, opened both files, checked C10/C11 by hand. Gerber refused on the unrouted board (Un-Routed 158); did not press "Make anyway (171 JLC-reject)". Generated the OutJob, did not copy it. Y2 accepted risk left in place. | PASS with notes (carry Y2 risk into the final report; say in the S8 hand-off that no Gerber/drill was made) | 3 WRONG (gate text "open nets: Constraint:.", Y2 record contradicts itself, ledger stores chat sentences and duplicates) / 0 | not run (no Altium document opened) | No ruling written. Roles: lecturer-S7, designer-S7, engineer-S7. |
| S8 Producer | Producer used the 27/11 copy (final-e2e-4l-1127). Round 1 upload refused by the Chrome file permission; round 2: Gerber zip accepted by JLC ("Detected 4 layer board of 45x60mm(1.772x2.362 inches)."), $8.00 for 5 pcs. NEXT for BOM/CPL leads to a JLC sign-in page: stopped. CPL orientation NOT RUN. | not run | - | - | PARTIAL. Evidence: roles/producer-S8.md, screens S8-01 to S8-05. The 27/11 copy's CPL has 55 data rows (56 lines with the header) and its BOM 31 data rows. Gerber contents are dated 27/11 (the Gerbers JLC accepted are the 27/11 exports, not files made in this round). |

Note: S6 chat turns ran on Claude Code / sonnet, not Antigravity (engineer-S6). Agent behaviour in S6 was not tested on Antigravity.

## 3. Top 10 system defects (owner priorities: zero technical errors first, then effortless use)

| # | Defect | Evidence file | Screenshot |
|---|---|---|---|
| 1 | **A complete route is thrown away and the cause is wrong.** 35 of 35 nets routed, 0 new clearance/short/width, un-routed 158 to 3. The system rejects with "346 silk problems" and does not offer "Route the rest and keep it" because `route_outcome.py:96-97` ranks "drc" above "open_nets" (offer at `:170`). The bridge does not reject on silk at all. The 3 open connections are never named. Next-step text "Move the parts named above" names no part. | roles/engineer-S6.md, roles/alti-S6.md, roles/designer-S6.md (C109-C112) | S6-09-route-rejected-346.jpg, S6-10-f013-details.jpg |
| 2 | **J3 "Pins match" is stored as datasheet-page evidence for a mechanical drawing with no signal names.** The record says "matches the datasheet pin table, page 1". The SWD order was checked from memory. The app has no way to cite a standard pinout (F-002 stayed open across S3-S4). | roles/engineer-S3.md (WRONG 1, 2), roles/lecturer-S4b.md, DECISIONS.md | S3-21-j3-confirm-dialog.jpg, S4-17-f002-accepted-with-evidence.jpg |
| 3 | **Placer: invented requirement and false "no room".** The parser puts microSD on the left edge (`coverage.py:221-231`). Two connectors fit a 50 mm edge (about 24 mm needed) but the placer fails twice, 1.5 min each (`layout.py:886-935`). The error names no edge and no size. | roles/engineer-S5.md | S5-20-place-failed-no-room-J1.jpg, S5-26-place-failed-again-J1.jpg |
| 4 | **The agent states things the record contradicts.** S5: "two connectors can't fit one edge" (false) and "I'm changing J2 to the right edge" (only proposed). S6: "routed-net count is not on record" (it was: 35/35, 621 tracks, 139 vias). | roles/engineer-S5.md, roles/engineer-S6.md | S5-22-agent-answer-edges.jpg, S5-23-j2-right-edge-chip.jpg, S6-13-agent-cannot-see-nets.jpg |
| 5 | **The page contradicts itself about its own tools.** The limits list says "there is no Compile or ERC step" under a fresh ERC result (`limits.py:57`, X17 still open). L10 says multi-sheet circuits are refused right after a 3-sheet draw (`limits.py:53`). Real STM32 quotes show "file only, not read". | roles/engineer-S4.md | S4-09-f004-details.jpg, S4-14-chat-answer.jpg |
| 6 | **DRC classes and flags are wrong or disagree.** F-019 (4 J1 annular rings at exactly 0.2000 mm) is stored jlc_reject, the classifier says accept. F-020 is flagged reject for 115 lines of which 104 are accept. Silk text over the outline (H3/H4) counts as JLC-reject. The J1 footprint made by the library stage fails the imported JLC rules by itself (119 of 171 rejects). | roles/engineer-S6.md, roles/alti-S6.md | S6-15-drc-result-287.jpg, S6-16-drc-findings-details.jpg |
| 7 | **Stale or hidden risk state in the library.** BME280 kept a write-once "Accepted risk" (blind) although the datasheet proves the pins. Y2 cannot be marked as checked, only "Accepted risk". The banner "2 lines have library issues" names no line, stays after fixes and after rebuild (the data holds only J1 and J2 3D offsets, J2 is 3.81 mm off). | roles/engineer-S3.md, roles/lecturer-S3b.md | S3-08-library-built.jpg, S3-26-final-bom.jpg, S3-48-y2-redo-accepted-risk.jpg, S3-50-after-rebuild-banner.jpg |
| 8 | **Placement leaves known datasheet violations and cannot fix them.** Y2 is 8.13 mm from OSC32_OUT (limit 5). VDD pin 24 and VDDA pin 9 have no cap within 3 mm. The microSD mouth probably faces into the board (Alti, not seen visually). The ESD part U3 sits 6-7 mm from the USB-C pads. The tool warns honestly but moves nothing ("Not automated"). | roles/alti-S5.md, roles/engineer-S5.md, roles/lecturer-S5b.md | S5-08-placement-warnings.jpg, S5-32-zoomed-j1-esd-area.jpg |
| 9 | **Long waits without honest progress.** Library build 70 s with only "Building...". Chat "No progress for 189 s" while the log shows 69 tool calls. Route counter vanishes after round 8 (24/35) and shows "Altium is working" for about 1 more minute, while the final record says 35/35. A failed placement runs 1.5 min before an error that could be found in under a second. | roles/engineer-S3.md, roles/engineer-S4.md, roles/engineer-S6.md | S3-06-building-24-to-verify.jpg, S4-13-chat-no-progress-189s.jpg, S6-07-altium-working-no-count.jpg |
| 10 | **Findings ledger dead ends and duplicates.** One silk problem became 5 rows (F-013 to F-017). A "Nothing to fix" answer opened F-006. F-004 stays Open although the ERC already proves the join. The "Save to confirm" chip has no Save button on Layout (the save is on the Idea page). 115 slivers have 115 Accept buttons. | roles/engineer-S6.md, roles/engineer-S4.md, roles/designer-S5.md | S6-12-agent-answer-silk.jpg, S5-24-chip-click-nothing.jpg, S4-09-f004-details.jpg |

Other items below the top 10: the board preview is a 40 px strip (C98); header says "2 copper layers" on a 4-layer idea (C99); J3 symbol has numbers only, no signal names (alti-S3); decoupling caps are drawn far from their pins (alti-S4); the draw check says "clean" while the offline check finds 6 label findings (engineer-S4).

## 4. Student confusion is gold

Source of the entries: `roles/student-confusions.md`. The file ends at **C124** (C115-C118 from the S6 fix round, C119-C124 from S7; S8 added none). Entries C71-C124 = 54.

Classification: the designer reviews classified C71-C80, C87-C94, C98-C105, C109-C114 and C119-C124 (themes and severity as they wrote them). The designer files did not cover C81-C86, C95-C97, C106-C108 and C115-C118. Those 16 were classified by this report (marked *). Theme letters follow `docs/e2e-2026-11-27/roles/designer-SUMMARY.md`: A silent waits, B page/chat/numbers disagree, C green over unverified, D tool cannot do it, E chat format/consent, F agent contradicts, G preview not inspectable, H start-up/navigation, I numbers need explaining, J missing output.

| Id | Stage | What | Theme | Severity |
|---|---|---|---|---|
| C71 | S3 | Chat footer still says Claude Code after switching to Antigravity | B | FRICTION |
| C72 | S3 | Nav green dot and "3 sheets" at S3; "7 parts wait" despite "Checked by you" | B | FRICTION |
| C73 | S3 | Build library 70 s, no progress; "24 to verify" flashes | A | FRICTION |
| C74 | S3 | "2 lines have library issues" without naming them | B | FRICTION |
| C75 | S3 | J3 datasheet "may be another part"; unreadable mechanical drawing | G | FRICTION |
| C76 | S3 | PDF viewer has no go-to-page or search (190 wheel ticks) | G | FRICTION |
| C77 | S3 | BME280 stale "Accepted risk" although datasheet now readable | B | FRICTION |
| C78 | S3 | Banner not updated after confirmations; "Confirm all (5)" is a blind accept | B | FRICTION |
| C79 | S3 | "Pins match" is one click for a drawing with no signal names | C | WRONG |
| C80 | S3 | Datasheet pane squeezes the BOM; two close buttons | H | FRICTION |
| C81* | S3 | "Fetch datasheets" gives no sign it did anything | A | FRICTION |
| C82* | S3 | J2 panel says both "check them" and "nothing to confirm" | B | FRICTION |
| C83* | S3 | Y2: only "Accept on your word", status stays "Accepted risk" | D | FRICTION |
| C84* | S3 | U5 re-confirm dialog with page chips works well (positive) | none (positive) | - |
| C85* | S3 | No source for a standard connector pinout; "Add from URL" needs a PDF | D | FRICTION |
| C86* | S3 | "2 lines" banner stays after fixes and rebuild | B | FRICTION |
| C87 | S4 | Schematic page opens on the 29 Nov drawing and ERC | B | FRICTION |
| C88 | S4 | Replace prompt does not say hand edits are lost; "Keep it" is the default | E | FRICTION |
| C89 | S4 | Orange A3 warning, no action, not a problem | I | FRICTION |
| C90 | S4 | Banner "changed since: check it again" until Check is pressed | B | FRICTION |
| C91 | S4 | Details open: findings and tabs print over the table | G | FRICTION |
| C92 | S4 | 5 ERC "no driving source" warnings with no "expected" note | I | FRICTION |
| C93 | S4 | F-004 needs Alt+Click although the ERC proves the join | D | FRICTION |
| C94 | S4 | Chat "No progress for 64-189 s" on a 4-min answer | A | FRICTION |
| C95* | S4 | "I did it" has no preset "checked against datasheet/standard" | D | FRICTION |
| C96* | S4 | Typed evidence for F-002 cannot link to a document | D | FRICTION |
| C97* | S4 | Chat "J1 not checked" disagrees with the BOM "Checked by you" | B | FRICTION |
| C98 | S5 | Board preview is a 40 px strip | G | FRICTION |
| C99 | S5 | Header "2 copper layers" and 152 x 102 mm vs idea 4 layers, 50 x 50 | B | FRICTION |
| C100 | S5 | Unlabelled icon opens a datasheet pane on Layout | H | FRICTION |
| C101 | S5 | "Hold J1 there" / "Intended" do not say what they do | E | FRICTION |
| C102 | S5 | After Hold the rows vanish, no message; preview jumps in size | G | FRICTION |
| C103 | S5 | Place fails after 1.5 min "no room", board state unclear | A | BLOCKER-LIKE FRICTION |
| C104 | S5 | Chip "Save to confirm" with no Save button | D | FRICTION |
| C105 | S5 | Second identical "no room" failure; no edge or size named | A | FRICTION |
| C106* | S5 | One problem exists as F-007/F-008 plus F-009/F-010 | D | FRICTION |
| C107* | S5 | "Save" means the Idea page; proposals buried far down the list | D | FRICTION |
| C108* | S5 | After Save the Idea goes back to "changed since confirm" | B | FRICTION |
| C109 | S6 | Route 4.5 min; counter vanishes; ends in bare rejection | A | FRICTION |
| C110 | S6 | Rejection gives hash and coordinates, not new vs existing | I | FRICTION |
| C111 | S6 | No routed-net count, no un-routed list; 4 findings for one problem | D | FRICTION |
| C112 | S6 | "3 un-routed" vs DRC "158 un-routed" | B | FRICTION |
| C113 | S6 | 119 of 171 JLC-reject items are the J1 footprint; no way back to Library | D | FRICTION |
| C114 | S6 | Hole labels H3/H4 too near the edge; manual fix only | D | COSMETIC |
| C115* | S6 | Agent cannot set net order (USB/power first) or silk clearance; "Route board" is the only router | D | FRICTION |
| C116* | S6 | Second route run (6.5 min) ends in the same rejection and same file hash (228 vs 346); "Route again" still offered | A | FRICTION |
| C117* | S6 | Rules page says ring 0.2 mm is above the fab minimum, Findings says JLC-reject ("Make it anyway?") | B | FRICTION |
| C118* | S6 | 12+ findings for one unrouted board; preset accept reasons do not fit a written reason | E | FRICTION |
| C119 | S7 | Gate text "open nets: Constraint:."; greyed Generate button shows no visible reason | A | FRICTION |
| C120 | S7 | "3 open conditions (h1, edge-J1-1, edge-J2-1)": bare internal ids | I | FRICTION |
| C121 | S7 | Y2 "accepted without a datasheet" followed by the reason "Matches the datasheet pin table" | B | FRICTION |
| C122 | S7 | Findings "25 open": chat sentences as titles, raw markdown, duplicates (F-009/F-011, F-015/F-017) | E | FRICTION |
| C123 | S7 | Green "Current" next to "Not made again yet" on an unrouted board; CPL warning only in a 2 s toast | C | FRICTION |
| C124 | S7 | OutJob "Copy it into your Altium project folder": manual step, no button | D | FRICTION |

### Count per theme, this run (C71-C124, 54 entries)

| Theme | Count | Entries |
|---|---|---|
| A Silent / long waits | 8 | C73 C81 C94 C103 C105 C109 C116 C119 |
| B Page, chat, numbers disagree | 15 | C71 C72 C74 C77 C78 C82 C86 C87 C90 C97 C99 C108 C112 C117 C121 |
| C Green over unverified | 2 | C79 C123 |
| D Tool cannot do it, no tracked state | 13 | C83 C85 C93 C95 C96 C104 C106 C107 C111 C113 C114 C115 C124 |
| E Chat format / consent | 4 | C88 C101 C118 C122 |
| F Agent contradicts itself | 0 | - |
| G Previews cannot be inspected | 5 | C75 C76 C91 C98 C102 |
| H Start-up, navigation | 2 | C80 C100 |
| I Numbers that need explaining | 4 | C89 C92 C110 C120 |
| J Missing output | 0 | - |
| Positive (no theme) | 1 | C84 |
| **Total** | **54** | 53 in A-J, 1 positive |

### Comparison with earlier runs

| Run | Entries | Themes A-J | B | A | D | F | G | E | H | I | C | J |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 27/11 (S0-S7) | 138 | 106 (77 %) | 19 | 15 | 14 | 13 | 13 | 10 | 7 | 7 | 6 | 2 |
| 29/11 (S1-S2, C1-C70) | 70; 48 classified by designer (C1-C48) | 48 | 23 | 0 | 1 | 3 | 1 | 8 | 9 | 2 | 1 | 0 |
| 7/12 (S3-S7, C71-C124) | 54 | 53 | 15 | 8 | 13 | 0 | 5 | 4 | 2 | 4 | 2 | 0 |

Reading: B (disagreeing state) is still the top theme in all three runs. D (tool cannot do it, no tracked state) is now second (11), close to the 27/11 level (14 in 8 stages) with only 4 stages here. F (agent contradicts itself) fell to 0 as a student confusion, but the engineers still found 3 false agent statements (top defect 4). The student did not catch them. The 29/11 numbers cover only C1-C48 (S1 and S2); C49-C70 have no designer classification. The 27/11 run covered stages 0-7 and is not comparable per stage.

## 5. What was not covered and why

- **S7 Outputs and S8 Producer:** S7 ran on the unrouted board: BOM and CPL exported, Gerber refused (correct), no Altium document opened. S8 evidence is `roles/producer-S8.md` and screens S8-01 to S8-05. The producer worked on the 27/11 copy, not R2: the Gerber zip was accepted by JLC (4 layers, 45x60 mm, $8.00 for 5), but NEXT for BOM/CPL leads to a JLC sign-in page, so the JLC placement preview, CPL orientation (U1, J1, J2, U5, Y1) and the quote with assembly were NOT RUN. The 27/11 copy's CPL has 55 data rows (56 lines with the header) and its BOM 31 data rows. Nothing was signed in, carted or ordered.
- **S6 beyond the rejected route:** the USB 90 ohm pair, power track widths and GND/PWR planes were not checked. The board has 0 tracks, 0 vias and 0 pours after the restore (alti-S6). "Route again" was not tried; the engineer expects the same result.
- **Antigravity engine:** the agy quota ran out at about 03:30 ("Resets in 167h"). From the S4 reviews on, lecturer and designer ran as Claude Sonnet. S6 chat ran on Claude Code, so the app's Antigravity engine was not tested in S5 (partly) and S6.
- **Altium visual checks:** the Altium MCP was bound to another board (C6.PcbDoc) during S5 and S6. No 3D, 2D or live screenshots of the PcbDoc exist. The microSD mouth direction, silkscreen and J3 orientation are unverified visually. S3 and S4 Altium images come from the files, not from the live window.
- **No fixes during the run:** by the owner's rule nothing was fixed. Every system defect above is open. The gates were closed by orchestrator ruling, not by repair. No S6 gate ruling was written.
- **Not checked by anyone:** J3 pin order against a document (no standard pinout source exists), microSD pull-ups (note in engineer-S4), and whether a second route run differs.
