## Video highlights
- S2-09-26-parts-proposed | 26 parts proposed, chat buried under a wall of "proposed a BOM change (Xn)".
- S2-12-chat-7-cards-missing | Agent says hold 7 cards, yet "Approve selected (26)" still ticks all.
- S2-50-typed-text-vanished | Student's typed message silently vanishes from the chat box, second stage in a row.
- S2-70-bom-final-stop | BOM finished but the page still shows orange everywhere: no "done" signal.

# Designer review - S2 (BOM + stock), fresh E2E 8/12
Scope: only what the student sees. Evidence: screens S2-*, student-confusions C22-C60. Read only.

## Answers to the confusion log (C22-C60)
- C22 | real | FRICTION | Reopening lands in "demo"/Settings; remember the last project + stage (same as C32).
- C23 | real | FRICTION | Opened on BOM though the student stopped on Idea; reopen on the last-visited stage and give rail steps labels.
- C24 | real | FRICTION | Stale red "1 step failed" from an old turn heads the chat; collapse resolved/old errors or allow dismiss.
- C25 | real | BLOCKER-grade UX (recorded FRICTION, workaround exists) | Typed text lost silently; never clear the input unless the message was sent (see C50, repeats).
- C26 | real | FRICTION | Chat "7 proposed" vs page "3 proposed"; edited rows auto-accepted. One count source; edited rows wait for Accept like new ones.
- C27 | real | FRICTION | Chat "Next" contradicts page "Next" (again); let the chat point to the page's Next line, not invent its own.
- C28 | real | FRICTION | Conflict stays word for word after the fix; re-check on save, or give "Mark resolved".
- C29 | real | FRICTION | Diagram at 26% under a long list, splitter does nothing; make the splitter work or put the list in its own scroll.
- C30 | real | FRICTION | Confirm button turns into "Next: BOM" under the cursor (repeat of C19); keep Next in a separate place or disable for ~1 s.
- C31 | real | COSMETIC | Board size still "from the idea text" + "Set" after confirm; show a plain stored "50 x 50 mm".
- C32 | real | FRICTION | Same as C22 (third time across runs); top reopen complaint.
- C33 | real | FRICTION | Rail steps have no label/tooltip; grey header "Next: Schematic" while the stage after BOM is Library. Add tooltips and name the real next stage.
- C34 | real | FRICTION | "Propose parts" button stays idle while chat works (S2-06); turn it into "Proposing parts..." with the same progress line.
- C35 | real | FRICTION (system cause is the engineer's) | All 26 lines ticked by default although the agent itself says 7 are incomplete; cards flagged "Check qty" must start unticked.
- C36 | real | FRICTION | "No source" tag has no tooltip and is unclear (S2-11); say what is missing ("no datasheet link") and how to fix.
- C37 | real | FRICTION | Same approve table in page and chat (S2-13); keep it only on the page, chat shows a one-line link.
- C38 | real | FRICTION | "·" in MPN/LCSC with no hint; show "to be picked" and say whether approving now is OK.
- C39 | real | FRICTION | "26 proposed parts" vs "43 parts in 26 lines" vs chat "Approved: 15 BOM lines"; use "26 lines / 43 parts" everywhere.
- C40 | real | FRICTION | "Draw an example schematic?" right after approval skips Library; offer the stage's next step (Build library) instead.
- C41 | real | FRICTION | "25 of 25 lines" when BOM has 26; say "25 of 26, X not checked: reason".
- C42 | real | FRICTION | Orange "Pins not checked" + a "Confirm pins" button that can only answer "nothing to confirm yet" (S2-25/31); show neutral "checked at schematic" and hide the button.
- C43 | real | FRICTION | No "Get all datasheets"; panel jumps to top after fetch (S2-29). Add a batch action and keep scroll.
- C44 | real | FRICTION | No clear "BOM done" state; chips "Yes, build it/draw it" don't say they leave the stage. See D1 below.
- C45 | real | FRICTION | Unreadable J2 datasheet not shown on the row at that moment; status appeared only later (C53).
- C46 | real | FRICTION | 3 min with "Steps (12)" frozen; show the current step text ("reading STM32F411 datasheet...") and keep it moving.
- C47 | not designer scope (answer quality) | - | Ambiguous technical verdict is the engineer's; UI-wise: answers that end with no proposal should say "no change proposed".
- C48 | real | FRICTION | D1 question chips vanish when another card is approved (S2-49); keep unanswered question chips until answered.
- C49 | real | FRICTION | Chat scrolls under the cursor just before a click; do not auto-scroll when the user's pointer is inside the panel.
- C50 | real | BLOCKER-grade UX (recorded FRICTION) | Typed text vanishes again + input jumps to mid-panel (S2-51, empty area below); top UX bug of S2, fix with C25.
- C51 | real | FRICTION | Agent adds an Idea proposal from the BOM chat with no badge on BOM/rail; add "1 idea change waiting" to Needs you + a dot on the Idea step (= C59).
- C52 | real | FRICTION | "2 proposed changes" box is a small scroll inside a page with its own scroll (S2-58); show cards in a list without nested scroll.
- C53 | real | FRICTION | "Datasheet unreadable" status with no action; add "Find another / Upload" button on that status.
- C54 | real | FRICTION | "(assumed)" stays after the agent confirmed values; drop the tag when a value is confirmed or say why it remains.
- C55 | real | FRICTION | Five parts leave the stage with unknown pins, no summary; show a "check by hand before schematic" list in Findings.
- C56 | real | FRICTION | Partial re-check "2 of 2 lines" replaces the full-BOM stock line; price $23.46 unchanged after swaps. Keep the whole-BOM status, show partial runs as "2 re-checked". (Price correctness: engineer.)
- C57 | real | FRICTION | Final state all orange (S2-70): "26 to verify (library)", "Pins not checked", "Not built yet" are next-stage items shown as warnings. See D1.
- C58 | real | FRICTION | App tells the student to "look at the pins on the datasheet page" when the PDF has no pin names; the instruction must fit the case ("no pinout in this file - pick another source").
- C59 | real | FRICTION | Idea proposal waiting with no rail badge; click-trap again on Confirm (C19/C30). Same fixes as C51 and C30.
- C60 | real | FRICTION | List shifts when a popover closes -> wrong row opened (S2-71/72); keep row positions stable on popover close.

## Own findings (S2)
- [FRICTION] D1 No "stage done" state on BOM: evidence S2-70, S2-81 - after all approvals the header shows orange "26 to verify (library)", every row orange/red status, and the only primary button is "Build library". Statuses that belong to the next stage (pins, library build) are styled as warnings in the current one. Generic cause: status colors are stage-agnostic. Fix: one green "BOM done: 26 lines chosen, in stock" line; next-stage statuses neutral grey.
- [FRICTION] D2 Chat "Changed in this turn" is a wall of text: S2-09, S2-17 - "proposed a BOM change (U1); proposed a BOM change (U2); ..." ×26 plus a chip per card. The student must scroll past it to find the answer. Fix: one line "26 BOM proposals - see page" (owner priority: short answers).
- [FRICTION] D3 Chat input is unreliable: C25 + C50 lost text twice, S2-51 input box jumps to the middle of the panel. Highest-impact UI bug in S1-S2; the chat is the main tool.
- [FRICTION] D4 Count mismatch is systemic: C13, C17, C26, C39, C41 - every list shows different counts in chat, header and buttons. Generic cause: chat and page compute counts separately. One count source.
- [FRICTION] D5 Two "Next" voices (chat vs page): C11, C18, C27; in S2 the chat chips also propose "draw schematic" (C40). The page should own Next; the chat should repeat it, not invent.
- [FRICTION] D6 Proposal table is small with nested scrolls: S2-09/S2-17 - table about 40% of the page height, horizontal + vertical scrollbars inside the page, descriptions wrap under each row. Owner wants content as large as possible: let the table fill the page.
- [FRICTION] D7 Part column truncated with chat open: S2-70 "STM32F411...", "LSM6DSO I..."; the Part name is the key column. Shorten the Models icon column or wrap the name.
- [FRICTION] D8 Notices spread over three lines: "Needs you" / "Checks" / "Good to know" chips plus a separate Findings box at the bottom plus the orange header count (S2-58, S2-62). Owner rule: one uniform notice area per screen. The "Needs you" line is good; merge the rest into it.
- [COSMETIC] D9 Stage rail icons: done/current dots have no labels (C33), and the current stage dot (orange) looks like a warning color.
- [COSMETIC] D10 Before approval, Check stock / Build library are greyed with no tooltip why (S2-06); add "approve parts first".

## Good
- "Needs you" line with a count and dropdown (S2-58) is clear and clickable.
- Part side panel (S2-25) is clean: MPN, LCSC, stock, price, library status in one view.
- Undo link on approved cards in chat (S2-49) is a good safety net.

## Counts
BLOCKER 0, WRONG 0, FRICTION 45 (37 confusion answers incl. C25/C50 flagged BLOCKER-grade UX + 8 own D1-D8), COSMETIC 3 (C31, D9, D10). C47 out of scope (engineer). All 39 entries C22-C60 answered; 38 are real problems.
