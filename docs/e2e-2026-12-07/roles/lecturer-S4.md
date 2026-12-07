## Video highlights
S4-07-offline-details-overlap.jpg | Student reads the clock, reset and USB nets by eye: caps sized right
S4-09-f004-details.jpg | Student leaves the cross-sheet join open instead of ticking it without proof
S4-05-drawn-50-parts-a3-warning.jpg | A3 warning shown; student asks whether it matters for a JLC board
S4-14-chat-answer.jpg | Chat says J1 and J3 were not checked against a datasheet; honest answer

Round 1 verdict: student decisions are sound overall; one weak spot (F-002 accepted from memory).

## Findings (student decisions only)
Basis: student.md rows 12:05-12:20, confusions C87-C94, S4-01..S4-14. I did not open Altium or the netlist, so the net-level facts below are the student's reading and are marked unverified where I could not confirm them.

- [GOOD] Crystal load caps. Y1 (25 MHz, CL 12 pF) with C18/C19 = 18 pF gives 9 pF in series plus 3-5 pF stray = 12-14 pF, which is right. Y2 (32.768 kHz, CL 7 pF) with C20/C21 = 6.8 pF gives 3.4 pF plus stray = about 6.5-8.5 pF, which is acceptable. The student checked this against the crystal's CL and allowed for stray capacitance, not just copied a typical 22 pF value.
- [GOOD] NRST/BOOT0/BOOT1. NRST has a button to GND, 100 nF and the SWD header pin 10. BOOT0 has 10k to GND, with SW2 to 3V3. BOOT1 has 10k to GND on PB2. This is the standard arrangement and the safe default boots from flash. (Unverified: I did not see the BOOT1 net myself.)
- [GOOD] USB. R1/R2 = 5.1k on CC1/CC2 is correct for a UFP/sink. The ESD part (USBLC6 style) sits between connector and MCU, with the VBUS pin on 5V. D+/D- go to PA11/PA12, and no external D+ pull-up is needed on the F411. A student who knows this has understood the design.
- [GOOD] Decoupling. VDD has 100 nF x4 plus bulk, VCAP1 has 4.7 uF, VDDA has 1 uF plus 10 nF, and the LDO has 4.7 uF/1 uF in and 22 uF out. All are consistent with the datasheet pattern. (Unverified: VBAT and VSS/exposed-pad handling were not mentioned.)
- [GOOD] F-004 left Open (C93). Leaving the cross-sheet join unconfirmed is honest: the student did not press "I did it" without doing the Alt+Click. The ERC listing pins of BOOT0 on both sheets is good circumstantial evidence, but it is not the Compile check the list asks for. Not confirming was right, and the student noticed the page could use that evidence (a system improvement, not a student fault).
- [WEAK] F-002 "Check J3 SWD signal order" was marked Accepted with the reason "from my own knowledge of ARM 10-pin, no document". The chat later says J3 (20021121-00010C4LF) has no readable pin table. Accepting a pin order from memory goes against "rather refuse than be wrong"; a wrong SWD pin order on a 1.27 mm header is a real board error that costs a respin. The student should have left it Open until the pin table was checked, as was done for F-004.
- [MINOR] The student judged the 5 ERC "no driving source" warnings (BOOT0, USB_DM/DP, USB_CON_DM/DP) harmless themselves. That is correct for passive-only nets, but nobody recorded the reasoning anywhere for later review.
- [MINOR] The student pressed Draw -> Replace without knowing whether manual edits would be lost, but read Details and found the backup first. Good habit.
- [MINOR] The student waited 4 min 10 s for the chat check and did not press Stop (C94). Acceptable patience, and the answer itself was correct and honest about what was not checked (J1, J3).

## What the student did not do
- Did not press Next: Layout, so the stage ended at a gate with F-004 and F-006 open. That is acceptable only if F-002 is reopened.

GATE: FIX
1. Reopen F-002 (J3 SWD pin order): do not accept it from memory. Check the J3 pin table (or the manufacturer drawing) against SWDIO/SWCLK/NRST/SWO/GND/VTref, then accept it with that evidence.
2. Keep F-004 open until the Alt+Click or Compile check is done in Altium; do not count the ERC as the join proof.
3. Check J1 (USB-C) pins A5/B5 (CC), A6/A7 (D+), B6/B7 (D-) and the shield against the connector datasheet, since the chat said they were not checked against text.
