# Report w1-after (blind walk, first-time student, "USB-C desk timer")

Files: walks/w1-after.md (30-step log + summary), walks/w1-after-chat.md (agent replies verbatim), walks/w1-after-timeline.txt, walks/w1-after-usage.txt, walks/w1-after-project/ (project folder without the 3 MB datasheet PDF), shots/w1-after-*.png.

## Result
A student without Altium gets: confirmed idea, a 16-line approved BOM, a JLC BOM exported (complete with part numbers), and a planned schematic (1 sheet, 22 nets, rendered preview). She cannot get a drawn schematic, layout, manufacturing files or a DFM report: every one of those pages points to Altium / a Windows machine. The agent's own words: "Next: on the Windows machine, link the Altium project". I stopped there.

## Hesitations (count of log rows by kind)
H1 14, H2 17, H3 1 (likely my click tool), H4 0, H5 2, H6 14, H7 8, H8 1 (exported BOM goes stale with no notice; reload/Stop not tested).

## Time and clicks (first message 05:12:03)
- First exported BOM: 05:17, 5 min, but incomplete (11 lines without a part number, toast "run Check stock", which did not help).
- Finished BOM (all part numbers): 05:19, 7 min, about 17 clicks + 3 typed messages. Re-exported after the schematic fix at 05:24 (16 lines).
- Planned schematic (no open pins): 05:23, 11 min.
- Engine: 15 turns (pcb.py usage), 4.0 min engine time, $3.37, 0 failed. Only 3 of 8 replies with numbers cite a source or script run.

## Decisions asked of me
2 questions (programming route, buzzer type), 2 yes/no from the agent (re-propose with all refs; add reset cap and BOOT0 pull-down), 4 approval gates (Accept all, Approve 14, Approve 11, Approve 2) plus Confirm idea. None asked for voltage or package. I was never told which option the agent recommends in the two first questions.

## Three worst moments
1. Wrong claims about pins: turn 7 "Pins I took from the STM32 datasheet pinout" and "Creating the Altium project ... and drawing it", with 3 red internal errors (`altium.draw_schematic: not run. student_said must be a verbatim quote...`); turn 10 "U1's pin numbers are a guess, not from the datasheet". DFM shows U1 "Pins conflict" and, beside U2/SW1/BZ1/Q1, the name STM32C071KBT6.pdf as their datasheet.
2. My USB-C answer: the agent said "I changed '5 V only, no data'" and "I also updated Power input"; the Idea page still shows "5 V only, no data" and an extra "Power input (2)"; plus red "Not all of this happened: 3 steps failed". The BOM was then proposed with R1 holding one ref for "two pull-downs" and one LED for "four LEDs"; the agent corrected itself only a turn later.
3. First export said "No LCSC number for C1, C2, SW1 +8 (run Check stock)". Check stock finds nothing for them. The page has no button to find the missing part numbers; I only got them by asking in the chat.

## Other findings worth fixing
- Schematic page: banner "nothing can be drawn" next to button "Ask the agent to draw the schematic"; bar "Not made again yet" when it was never made; "Open Schematic" link on the Schematic page; "Mark all 2 as NC" offered for NRST/BOOT0 while the agent advises cap/pull-down.
- Counts disagree: "14 parts in 14 lines" / "22 parts in 14 lines" / chat "12 parts in 4 lines"; "Approved: 4 BOM lines" after approving 14; "Stock check ... 10 of 10 lines" with 16 lines; unverified parts 6 vs 7 vs 9 vs 10 designators across Outputs and DFM; Findings F-005 = F-006, F-003/F-004 still Open after the pins were wired.
- Outputs shows an internal folder path (/tmp/...), not a download.
- Good: every wait had streaming text (no H4), stock check ran by itself after approval, the "why this part?" answer was clear and honest about cost and beginner trade-offs.

## Not verified
Contents of the exported CSV (not opened); whether the schematic is electrically right; any price/stock number; Settings, Sources, Ctrl K search; reload, Stop and return-to-page behaviour (H8); 1024x700; the Download link; anything needing Altium; whether "Confirm all (6)" does anything sensible (I did not press it); the first click on "Over USB-C" not registering may be my tool.
