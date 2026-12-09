## Video highlights
S4-04-schematic-empty-next-layout-under-cursor | Next: Layout appears right under the cursor on an empty schematic.
S4-13-no-progress-82s-timer-165s | Netlist takes 4.5 min; the old red "no netlist" error is still shown.
S4-23-drawn-2-sheets-warning | Drawing splits into 2 sheets by itself, with an orange warning.
S4-54-mark-done-dialog-no-datasheet-option | "Mark it as done" has no "I checked the datasheet" option.

# Designer S4 - Schematic (UI/UX only, what the student sees)

## Answers to confusions C95-C127 (real? | severity | fix)
- C95 real (same as C104) | FRICTION | open the last project on its last stage, not demo/Settings.
- C96 real | FRICTION | add an "Attach datasheet" upload in the part panel and its ... menu.
- C97 real | FRICTION | make Ask prefill a placeholder, or select the prefill so typing replaces it.
- C98 real | FRICTION | add an upload control that saves into Sources; never tell a browser user to use a folder.
- C99 real | WRONG (UI count) | badge must count the open items the list shows; compute both from one source.
- C100 real | FRICTION | one project-wide findings list, or "+N on other pages" with a link.
- C101 real | FRICTION | link duplicate findings; accepting one shows/closes the other.
- C102 real | FRICTION | show "Tracked: F-x" only when a finding was actually opened in this turn.
- C103 real | FRICTION | the "Next:" line must match the current stage and its open items.
- C104 real (S4-01, S4-03) | FRICTION | reopen the last project at the furthest stage reached.
- C105 real (S4-03) | FRICTION | "Pins not checked" on every part after Build library reads as failure; say why or what to do.
- C106 real (S4-04: Next: Layout sits under the cursor, enabled on an empty sheet) | FRICTION, near-BLOCKER risk | keep Next disabled/secondary until drawn, or not in the same spot.
- C107 real (S4-07) | FRICTION | the empty schematic page should say "Step 1: ask the chat to write the schematic" with one button; the S3 answer must not say "press Draw".
- C108 real (S4-12/13: 168 s then 165 s; stale red error chip still on screen in S4-13) | FRICTION | timer that only counts up; step hint (block X of Y); clear old error chips when a run starts.
- C109 real (S4-16/18) | FRICTION | wrong mode text ("you're drawing it yourself"); answer must say "Netlist ready, press Draw in Altium".
- C110 real (S4-19) | FRICTION | a correction that sends the student to DFM 4 stages away is bad flow; show the "unverified pins" status on the Library/Schematic page with an action here.
- C111 real (S4-15, S4-29) | FRICTION | default zoom to readable width; "2 sheets 35 nets (..." header truncates when the side panel is open.
- C112 real (S4-20: progress box covers the preview and the Fit/zoom bar) | FRICTION | move the progress box into the notice area; say up front the sheet may split.
- C113 not a UI finding (sheet split content is the engineer's/alti's) | - | the UI could show each sheet's block list on the tab.
- C114 real (S4-29: "ERC 0 errors · 3 warnings" and "Altium: Electrical rules check: 0 errors, 3 warnings" side by side) | FRICTION | one ERC chip; each warning with "OK because..." or "fix".
- C115 real (S4-29, S4-32) | FRICTION | wheel = pan/scroll, Ctrl+wheel = zoom; readable start zoom.
- C116 real (S4-53 "What the tool does not do here" vs a working Check in Altium and 2 sheets) | WRONG (UI text) | the list must match what the page does; generate it from actual features.
- C117 real (S4-44: closing the PDF closes the chat; picker lists one doc) | FRICTION | PDF in its own tab beside chat; closing it returns to the chat.
- C118 real (S4-52) | FRICTION | the app should show a footprint picture; asking a browser user to open Altium breaks the flow.
- C119 real (S4-53 shows F-002/7/9/10 only) | FRICTION | same as C100: no finding without a page; list all on one view.
- C120 real (S4-54) | FRICTION | add "I checked the datasheet" option; typed reasons conflict with one-click gates.
- C121 real (S4-23 rail dot green right after drawing, S4-71 F-007 open) | FRICTION | stage done = drawn + ERC + findings settled, or show "N open, may wait".
- C122 real (S4-23 "34 nets drawn" vs header "35 nets (incl. NC)") | COSMETIC | use one number, or "34 nets + NC".
- C123 real (S4-44 vs S4-71: buttons shift with the panel; pointer lands near Next: Layout) | FRICTION | fixed button positions; Next at a stable spot away from the main actions.
- C124 real (S4-63) | FRICTION | same as C103: Next only after this page's findings, or list what is still open.
- C125 real (S4-62) | FRICTION | same as C100/C119: a finding with "no page set" is invisible; never allow it.
- C126 real (S4-61 vs S4-27) | WRONG (shown contradiction) | the two checks disagree on screen; engineer to judge the cause; the UI must not show both without saying which wins.
- C127 real (S4-67, S4-70: label "10V" vs card 16 V; no + mark) | WRONG (shown contradiction) | engineer/alti for the cause; label must come from the part data.

## Own S4 findings
- [FRICTION] Stale error chip during the run: S4-13 shows the red "There is no netlist sheet to draw..." chip while the agent writes the netlist. Old errors must clear when a new action starts (one notice area, current state only).
- [FRICTION] Too many chips, same fact twice: S4-29/S4-71 show three chips in two rows (ERC, Offline check 8 (info), Altium ERC). The ERC chip and the Altium chip say the same thing. Merge; hide "info" items under a link. Generic: each tool adds its own chip.
- [FRICTION] "ERC not run yet" stays next to "Altium: 45 parts ... checked against the netlist" (S4-23): it looks like a check was done and not done at once. Rename the chip ("Altium ERC not run yet").
- [FRICTION] Unexplained red dot on the stage rail (5th dot, red in S4-04 to S4-71) with no label; the student cannot tell which stage is red or why. Add a tooltip/label.
- [FRICTION] Settled findings take as much space as open ones: in S4-71 accepted F-002 with full text is on top, the only open item F-007 is below the fold. Collapse accepted items or sort open first.
- [FRICTION] Too much answer text and a wrong next step: S4-19/S4-62 answers are long, with corrections and links; the "Next:" line keeps pointing to other stages (C103/C109/C124). Generic: the closing next-step template does not read the page state.
- [FRICTION] Drawing preview wastes space: in S4-29 the drawing fills about 1/3 of the box width; the rest is empty. Against "drawing as large as possible".
- [COSMETIC] Header "2 sheets..." / "35 nets (..." truncates whenever the side panel is open (S4-20, S4-23, S4-62).

## Good
- S4-50/51: the agent refused a wrong change with a clear reason. Good behavior and good to show in the video.
- S4-54: the Mark-as-done dialog is clear and short (only the missing option).
- Findings panel with "Full height"/"Show drawing" switch works well (S4-53).
