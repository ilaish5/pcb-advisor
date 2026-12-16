# Student confusions, live round 16/12 (main 7b6962d), window 1034x580
C<n> | stage | what I saw | what I expected | what I did | screenshot
C1 | S0 | (known) white page ~20 s after open and again after Create, no loading sign | a loading sign | waited | S0-03
C2 | S1 | New Idea page: the drawing toolbar covers the canvas hint "Double-click to add a block" | readable hint | ignored | S1-01
C3 | S1 | (known) header "+4 more" lists BOM / Place parts / Rules / DFM while I am on Idea | not clear more of what | closed it | S1-02
C4 | S1 | With the chat open the Idea page is a ~200 px scroll box, Confirm idea wraps onto its own row, toolbar wraps | page usable beside chat | scrolled / closed chat | S1-03
C5 | S1 | Dock shows "Accept all and save" + "Accept all (10)" + "Dismiss all (10)": two nearly equal accept buttons; a 4th item "D..." cut off at the right edge | one accept button | used Accept all and save | S1-05
C6 | S1 | Agent chat says "accept the 10 waiting proposals", page says 9 | same count | ignored | S1-05
C7 | S1 | After "Accept all and save" a black button "Confirm all guesses (2)" appears in the same spot: looks like one more required gate (and a double click would press it) | nothing left to press | left it, pressed Confirm idea | S1-06
C8 | S1 | Notice row beside the chat: chips cut to "S. >" and "Ac..." - unreadable | readable text or fewer chips | closed chat to read | S1-06/07
C9 | S1 | Leading notice is "Saved - version 2": not what I must do next | leading = next thing to do | used header Now | S1-08
C10 | S1 | Board size filled "50 x 50 from the idea text" with a "Set" button beside it: must I press Set? | clear that it is already used | did not press | S1-08
C11 | S1 | After Confirm, "Confirm all guesses (2)" stays as the only black button at the bottom, competing with "Next: BOM" | done page quiet | pressed Next: BOM | S1-09
C12 | S2 | First BOM answer ends in the chat with "(Done: 27 BOM cards proposed. Not done: what the reply promised next; say 'go on')" - internal check text | a plain next step | ignored | S2-02
C13 | S2 | "Changed in this turn: proposed a BOM change (U1); proposed a BOM change (J1); ..." 27 times, a wall of text in the chat | one line "27 parts proposed" | scrolled | S2-02
C14 | S2 | First BOM: 6 wrong quantities (R1 CC pull-downs qty 1, R6 I2C pull-ups 1, C3/C5 load caps 1, R3, D2 2 LEDs 1); the agent did not correct itself; "Approve all" not blocked | a correct BOM, or a clear stop | pressed "Ask the agent to fix the quantity" (fixed all 6, 27 lines / 37 parts) | S2-03, S2-04
C15 | S2 | 12 identical "Ask the agent to fix the quantity" buttons, in a tiny box that scrolls both ways | one button for all | pressed the first | S2-03
C16 | S2 | Two "Approve all" at once (page: 27 lines; chat card: 7 lines, 17 parts) | one | used the page one | S2-04
C17 | S2 | After approval 3 different "next": header Now "BOM approved... Next: BOM" (I am on BOM), notice "Create the Altium project first", chat "search JLC" + "Draw an example schematic?", header button "Build library" (26 lines have no part number) | one next step | followed the chat: search JLC | S2-05
C18 | S2 | A toast "Still working... 9 s (Altium actions can take minutes)" after Approve all, though no Altium action | nothing / true text | waited | S2-04
C19 | S2 | Part numbers came only for 11 of 27; passives and USB-C need a second request, nothing offers it | all lines, or a button "find the rest" | typed the request | S2-06
C20 | S2 | Notice row: one chip cut to "Cre..." beside a chip wrapped onto 4 lines | one calm line | waited | S2-08
C21 | S2 | The chat does not scroll to the new answer: it stays on the previous turn with "Jump to latest" | the new answer in view | noticed later | S2-08
C22 | S2 | 3 caps (load caps C3-C6 lines) end without a part number; the reply says "Not done" in a long text, the page shows only "3 not checked" | a button or clear question | went on | -
C23 | S3 | While Altium starts: "Altium is still starting. Wait until it is open, then click Check Altium again" AND "Opening Altium, creating the project. This can take a minute" at once | one instruction | waited | S3-03
C24 | S3 | 7 minutes of "Still working... (Altium actions can take minutes)" though the text says about a minute; page stops responding; no stop button | what is happening, how long | waited | S3-04
C25 | S3 | Create failed (POST /api/altium/create 400 after 424 s: "A second Altium was started ... close the extra Altium window") and the page shows NOTHING: same notice, same Create button, no error anywhere | the error and the way on in the line | read the server log (a student cannot) | S3-05, S3-06
C26 | S3 | Second "Create an Altium project": server says "already holds an Altium project; I never overwrite one. Link it instead." - again nothing on the page | the message in the notice line | guessed "Link a project" | S3-05
C27 | S3 | "Link a project" jumps to the top of Settings; the Altium section is at the bottom edge, one more "Link a project" to press, then pick from a list with other projects | link in place | scrolled list, picked my name | S3-07, S3-08
C28 | S3 | Library built "24 of 27 lines" - the 3 others (C2, C3/C4, C5/C6) have no part number although the agent said C1/C2 = C15850 | agent claim = table | asked the agent again | S3-10
C29 | S3 | Notice row beside the chat: "Stock checked..." chip becomes a narrow column ~10 lines tall that pushes the table down | one line | scrolled | S3-11
C30 | S3 | Stale red warning in chat "C16, C17, C18, C19 named in the reply but in no BOM line" after the lines carry them | no stale warning | ignored | S3-11
C31 | S4 | Page button "Ask the agent to write the schematic" -> agent says "Writing the schematic... then drawing it", then red "This step did not run: I could not match it to what you wrote. Say it again in the chat" and "your words must be a verbatim quote..." | the button's own request to be accepted | pressed Draw in Altium instead | S4-02
C32 | S4 | Also "sheet does NOT fit on A3 and cannot be drawn until it is split... 2 sheets" | split done silently | pressed Draw (it showed 2 sheet tabs) | S4-02
C33 | S4 | After drawing with chat open, notice chips are just ">" and "Altiu..." : the answer of the run cannot be read in the line | readable result | closed chat | S4-04
C34 | S4 | Drawn: leading notice is "Outputs wait: 18 pins..." while I am on Schematic; next should be Check / Layout | leading = next step | pressed Check in Altium | S4-05
C35 | S4 | ERC: 8 errors 1 warning; no leading "fix these" button in the line, just "ERC 8 errors" | what to do with errors | went on | S4-06
C36 | S4 | Draw refused after an Altium save: the reason chip is cut "...not taken in y..."; its panel does not open by itself (the top banner does carry Update from Altium) | full reason at once | used the banner | S4-08
C37 | S5 | "14 parts' pins to check" is the black primary button on Layout/Schematic; opens a tiny list with 14 separate "Confirm pins" buttons | one clear action, or not primary before outputs | left it, pressed Place parts | S5-02
C38 | S5 | Right after my own Place: banner "Saved in Altium ... the system still shows the board as it was before" + Update preview | no banner after the app's own save | Update + Apply | S5-04, S5-05
C39 | S5 | After Keep, the line says only "Place: 10 warnings..." ; "Kept R5 ... nothing else moved" is inside the panel, closed | the answer in the line | opened it | S5-07, S5-08
C40 | S5 | Keep after moving Y1 fails: "designator R1 is over pad J1-3 ... board file put back" (R1 did not move); no button, no way on in the panel; Altium's open board still showed C3 moved | plain words + a way on | pressed Place again, chose everything | S5-10, S5-11
C41 | S5 | "Back to the previous placement" is under 9 "Placed parts 1-4 4 s" log lines at the bottom of a scrolling panel | visible button | scrolled | S5-12, S5-13
C42 | S6 | Rules page: the black button is "Download .RUL" while Now says "Apply the rules" (the needed button "Apply rules in Altium" is plain) | the needed one black | pressed Apply rules in Altium | S6-01
C43 | S6 | On Layout the black button is "Decide 18 open pins" although the next thing is Route | black = next step | pressed Route board | S6-02
C44 | S6 | Second "Route board": "Routing... Starting" runs ~13 s, server refuses ("board already has 519 tracks"), only then the question appears | question at once | answered it | S6-06, S6-07
C45 | S6 | Progress "attempt 3 of 4: 26 nets open now (25 of 28 routed at best)" reads as if routing got much worse; no usual time | monotone progress, usual time | waited | S6-08
C46 | S6 | After routing, "Back to the previous placement" is nowhere | reachable undo | could not | S6-10
C47 | S7 | Outputs: leading notice "Not made yet: waiting for the schematic" although drawn (it is 18 undecided pins) | name the pins | opened it | S7-01
C48 | S7 | Black "Decide 18 open pins" only jumps to the Schematic page; header "Decide 18 open pins" does nothing there; the real item is under "3 more" | opens the list | found it by hunting | S7-02, S7-03
C49 | S7 | "Mark all 18 as NC" left the flash and IMU SPI unconnected; only the zip toast says so ("FLASH_CS has only one connected pin...") - a red wall of text titled "JLC zip made" | NC never offered for pins a part needs; stop before making Gerbers | stopped | S7-07
C50 | S7 | After the outputs, black "14 parts' pins to check" still waits; 14 separate confirms | - | left it | S7-06
C51 | S8 | The red 'JLC zip made' toast follows to DFM and covers steps 2-4 while step 1 says Done | toast gone / short | - | S8-01
C52 | recheck | Cold page: beside the loading sign the chat shows a red "The conversation could not be redrawn; what you see is the last good version. Retry" | no error while loading | ignored | recheck cold load
C53 | recheck | While creating: "Creating in Altium..." and "Altium is still starting. Wait until it is open, then click Check Altium again" at once (as C23); it finished by itself | one instruction | waited | recheck create
C54 | recheck | Place again with no new move still asks 'You moved Y1 by hand. Keep...?' | no question, or 'nothing changed' | chose Keep | -
