# Final E2E report, 12 Dec 2026

## Run
- Date: 12 Dec 2026. Project: Final-E2E-1212 (new, 4 layers, about 50x50 mm). Test board: an STM32F411 sensor hub (a test vehicle only).
- Stages S1-S8: idea, BOM, library, schematic, placement, routing, outputs, DFM.
- The student was a fresh user (a Claude agent) working only in Chrome at 1366x768, with no prior knowledge of the project. It logged 37 confusions (C1-C37).
- Altium's Sign In window was closed by hand each time the app said it was open (several times in every stage that runs Altium).
- RUN = the run folder outside the repo (protocol, state, role logs, 60+ screenshots). Screenshots are not copied here.
- Per-confusion fix table: STUDENT-CONFUSIONS.md in this folder.

## Result per stage
- S1 Idea: done. 2 questions answered, idea confirmed, 6 requirements. Confusions C1-C4.
- S2 BOM: done. 22 proposed cards, 24 lines and 32 parts, all priced, $43.74 per board. C5-C15.
- S3 Library: done. 24 of 24 lines built, IntLib installed (about 4 min). C16-C18.
- S4 Schematic: done. 32 parts and 32 nets on 3 sheets, ERC 0 errors and 2 warnings. C19-C24.
- S5 Placement: done after a resize. The first place was refused (50x50 too small), 60x60 worked: 32 parts, 8 warnings. C25-C29.
- S6 Routing: not finished. Two runs of 15 and 17 min ended with 31 of 32 nets, BOOT0 open, 3 JLC-reject items. C30-C33.
- S7 Outputs: files made only with "Make anyway", all stamped "Board unfinished". Downloads gave no sign. C34-C36.
- S8 DFM: stopped at the JLC website steps (they need a JLC sign-in). No JLC verdict. C37.

## Student verdict
"Would I use it for my final project? Not yet." Good up to the schematic, then a TA would be needed for layout.

Best moments:
1. Idea questions to accepted idea, clear and fast (S1-04-idea-questions, S1-06-idea-confirmed).
2. BOM proposal, check stock, "parts complete" (S2-02-proposed-22, S2-05-parts-complete).
3. Library built 24/24 with one click (S3-02-library-built).
4. Schematic on 3 sheets with the ERC result in plain words (S4-03-drawn-erc).
5. Outputs lists all 21 Altium files and the zip contents, DFM names every Gerber file (S7-02-outputs-made, S8-01-dfm).

Worst moments:
1. Routing: 15 min, "no tracks drawn" for one failed net, "Route the rest" restarted from 0 (+17 min), no Stop, no estimate (S6-01-routing-14min, S6-02-route-failed).
2. Dead end: "route BOOT0 by hand, enlarge the J1 pad in the PcbLib", and the app has no button for either (S6-04-not-ready).
3. Place refused on a 50x50 board that came from the student's own idea (S5-01-place-refused, S5-C27).
4. Sign In stopped steps, and a red toast stayed after success (S4-01-draw-signin, S5-C27).
5. Download gave no feedback, the zip was offered for an unfinished board, DFM is mostly outside the app (S7-C35, S7-C36, S8-C37).

## Main findings and fixes, by batch
Merge commits on main:
- K (754bb15): Place waits through Sign In, Stop text, Reload from disk. Also the Sign In cause (below).
- L (54306f4): Sign In toast fades by itself, the probe runs on every tick of a run, the advice names the real cause. Fixes C27, C16 and C19 in part.
- M (6977d4a): M1-M10, S1-S2 confusions. The Altium notice sits next to the gated buttons, one count wording, "Stock checked" line, Find a part says when the agent is busy, findings dock inline, BOM has one end state, findings with a checkable BOM condition close themselves, a plain "No source" label, the requirements list gets room.
- N (d37b220): N1-N9, S3-S4. Sign In line clears at once, one Next rule ("Wait for <step>"), one click per warning row, one Sign In message, a button to write the schematic, datasheet check for open pins, one-line answers from the agent, plain ERC meanings, Next follows the real stage order.
- O (a1115f7): O1-O8, S5-S6. Kept route plan for "Route the rest", plain failure line, longest routing time shown, one board-size rule with a resize button, fab-minimum class for unknown pairs, warnings with an agent button, plated holes keep the fab's annular ring, open nets worded as a broken board.
- O2 (439cf7c): footprint action on the hole-to-copper line (the two O8 FAILs from the live run), the agent is given the system's board size and told to use it.
- P (0a7095f): P1-P3, S7-S8. Every Download says "Downloaded <file>", Make anyway says what it means, the DFM page of an unfinished board says what to do now.
- Q (cf3e62c): simplicity. Counts come from the server only, no repeated Now chip, the Gerber zip is made only on Outputs, DFM step list always shown.
- R (7091733): simplicity. One next step (header chip, "+N more" and Next button read the same item), an action's result lands in the page's one notice area, findings are one chip, the Check board chip colour follows the worst class.
- S (8f22773): BOM quantity check. A card whose quantity disagrees with its own text (pair, x2, "one per pin of N") gets one warning and one "ask the agent" action; the agent rule says a line's quantity is the count the requirements and the card's note describe. Fixes C7.
- O3 (e64de2a): resizing is refused at once when routing lies outside the new size, one board-coverage function on the file's outline, the Check board chip has the same tone after a reload.

## Live-verified after the fixes
- K (live 12/12): Place PASS (3 plain runs, 1 across Sign In), Route PASS (90 s), Stop text PASS, resize refusal PASS. FAIL: K3, the Sign In text can arrive up to 35 s late. Reload only PASS in part.
- M, N and O (live 12/12 on a1115f7, project Final-E2E-1212): PASS for O7, O6, O1-O3 run text, O5 (DRC 0 reject / 0 accept / 4 cosmetic), N4, M5. A full route on 70x70 reached 32 of 32 nets in about 11 min. Two FAILs (O8 footprint button, O4 contradicting size text) went into O2.
- O2, P, Q, R (live 12/12 on 7091733): PASS for the footprint button on both "0.19 mm to unplated hole" rows, the agent quoting the system's board size, P1 (one Download shows "Downloaded <file>" and the notice stays), Outputs after Generate (21 files, "Make again" made the zip), Q (the same count on Layout, BOM and DFM; DFM step 1 links to Outputs), R (one next step in chip, list and button; findings as one chip; DFM steps 2-3 tagged as outside the app). At 60x60 all 32 nets routed in about 16 min.
- Found in that run and fixed in O3: resizing a routed board silently did nothing, and the Check board chip dot changed after a reload.
- O3 (live 12/12 on e64de2a): F1 PASS (resize refused in about 2 s with a red notice that stays, board unchanged). F3 PASS (the chip is grey before and after a reload). F2 PARTIAL: the chat and the Place warning now agree (50%, try 70x70), but the basis named is "library footprints", the size chip shows no percent, and the agent first repeated an old 37% before correcting itself.
- Not checked live (no natural occasion): M2, M4, M7, M9, N5, N8.

## NOT live-verified
- The partial "Route the rest" path: every net routed at 60x60 and at 70x70, so the failure line, the first-line text and the instant re-run never appeared. Tests cover it.
- P2: the unfinished-board texts on Outputs ("Make files for an unfinished board", the zip warning). The board was finished in every later run. The DFM top line for an unfinished board was not seen either.
- The S quantity check in a real agent proposal. It was merged, and the app ran on it in the O3 run, but no BOM proposal with a wrong quantity was made.
- A Stop in an early step (K2), "Reload" as the active document, and whether a downloaded file lands in the Downloads folder (P1 file not confirmed).

## Sign In cause
Sign In is Altium's own retry timer, not something the app triggers. With the app stopped and Altium started alone (plain X2.EXE, no script), Sign In opened by itself about 30 s after launch, and after each close it came back 1:59 to 2:03 later (five times), also while the app was idle. A run of 1-2 min therefore often spans one cycle and a longer one always meets it. The earlier guess (a new X2.EXE per step) was wrong. The app now waits through Sign In and says so once. The lasting fix is Altium's own "Work offline" or a one-time sign-in (Preferences > Data Management > Servers).

## Open items
- C1 and C4 left by decision.
- A failed net still cannot be hand-routed from the app (C33). The J1/J2 "3D model offset" note has no button (C18).
- Routing time: a clean run took 11-16 min and runs can last 15-17 min. There is no Stop that keeps the routed part (C30).
- N9 (chip vs "+4 more" list) was seen again in the live run; R made them read the same item and the 7091733 run showed them consistent.
- The board-size text: the size chip popup shows no percent or recommendation, and the basis is "library footprints" (O3 F2 partial).

Closing note: batch T (one Altium/Sign In state) was dropped. The second review found two regressions in the Sign In display, and fixing them would grow the code, so main keeps the live-verified Sign In behaviour. Final CI on main 1356b59: green.
Final CI after batches U-AB: the first run on 69d4a08 had 32 failures (one real bug: the schematic draw shadowed its progress object; the rest were tests of designs that W-AB changed on purpose). Fixed in claude/local-ci-fix; CI on it (run 49046689128): green; merged to main.

## Batches U to AB (12-13/12): run progress, Route the rest, end of the student path
The owner asked that the student see every heavy Altium run as a bar with a live count and a history of what went well and what failed. They also asked that the student be aware of each routing round.
- U: a resize after Place works again (the U1 regression of O3 is removed). Generate outputs closes an unmodified .OutJob. The Layout dot is green when only cosmetic items are left. "Jump to latest" no longer hides the composer. Quantity cards say "quantity A to B".
- V (live PASS): after a resize leaves parts outside, the header says in red "N parts lie outside the board: place the parts again", and Route refuses at once.
- W, W4, Y (live PASS):
  - Place, Draw and Route show one row with a bar and a count ("Placed 12 of 32 parts", "Routed 28 of 32 at best"), updated every 10-30 s.
  - Details lists each segment, round and retry with ✓ / ↻ / ✗.
  - The history stays in the result notice. Stop is offered on Place and Route.
- X, Z, Z3, AA: "Route the rest".
  - It is offered from the board's own check, with no saved file needed, and survives a restart.
  - It routes only the open nets around the existing copper (pour included) and never deletes copper. A retry is kept only if no routed net is lost.
  - "Route board" on a partly routed board asks once (Route the rest / Route all again / Keep it) before any run.
  - Where the rest run cannot work (4 layers with inner planes), the primary action is "Set board to … mm".
  - An unroutable net is named with its reason and the next step.
- Live (13/12, Final-E2E-1212):
  - At 60x60, BOOT0 stayed open after a full route (~23-29 min) and after a 23 min rest run, and the board stayed at 31/32 with no net lost.
  - The student path that worked: "Set board to 70 x 70", Place again (~1.5 min), Route (~7.5 min), giving 32/32, 452 tracks and 99 vias.
  - Check board then showed 1 cosmetic item and the Layout dot was green. Generate outputs wrote 21 files, the zip was made again in the same step (AA), and the .OutJob was closed.
- AB (merged, not yet seen live): a size change updates the system's own size words. A student's requirement text gets a notice naming it, with a one-click "Update the text" that changes only the old board-size words. The DFM zip problems are re-read when the zip is made again.
- Still open:
  - The rest run cannot rip up on 4-layer boards with inner planes (it sends the student to a bigger board instead).
  - Place left the top third of the 70x70 board empty.
  - One cause, "14 parts' pins to check", shows on 3 nav dots.
