## Video highlights
- S4-09-schematic-request-typed | Student asks up front for EP, crystal pads, LED polarity and NC list: textbook request.
- S4-41-y1-pdf-page4-connection | Student reads the crystal drawing themself instead of trusting the agent.
- S4-51-agent-footprint-bar-reason | Agent refuses the D1 "fix"; student accepts it without seeing the footprint.
- S4-69-f012-accepted-1-open | F-012 closed with ERC net evidence: R5, SW2 and U1-44 on one net. Verdict round 1: GATE FIX (3 quick items).

# Lecturer S4 (Schematic): the student's decisions

Scope: only what the student asked for, left unconnected, closed or left open. I checked the student's calls against
netlist/Main.json, netlist/02.json, ledger.json, bom.json and the built footprints (read only). System faults are not counted here.

## What the student did well
- The request (S4-09) named the risky points before any drawing: U1 EP pin 49 to GND, Y1 pad mapping, D1/D2 polarity, and a list of NC pins.
  That is exactly what a lecturer wants to see. Main.json shows all four done (U1.49=GND, Y1 1/3=HSE, D1 K=GND, D2 K=LED_STATUS).
- NC review (s4-17): the student compared the X marks with the agent's list (19 pins). I checked the list: U1 PC13/PA2/PA3/PA9/PA10/PA15/PB4/PB5/PB8/PB9/PB10,
  U4 OCS_AUX/SDO_AUX, J1 SBU1/2, J3 7/8 (key/NC on the ARM 10-pin header). All are fine to leave open. U1 power, VCAP1, NRST,
  USB PA11/PA12, SWD and BOOT0 pins in Main.json match the STM32F411 UFQFPN48 pinout.
- F-010 (Y1): closed with a real primary source (7V25080026 p.4: pads 2/4 NC, crystal between 1 and 3). Tying the NC pads to GND is good practice. Correct.
- F-012 (BOOT0): the student did not trust the tool's own "BOOT0 floats" check and closed it with the Altium ERC net list
  (BOOT0 = R5-1, SW2-3, SW2-4, U1-44). 02.json confirms it. Best evidence of the stage.
- F-002 (J2 pads 10/11): closed with the Molex p.2 reading from S3 (same reading is in F-001 history). 02.json: pad 10 DET-SW -> SD_CD + R6, pad 11 -> GND. Acceptable.
- SW1/SW2 pairs checked against the TS-1187A drawing (S4-65): A-B / C-D pairs match 02.json. Correct.
- F-007 left open on purpose because C2 polarity could not be seen in the app. Right call: never close what you could not check.

## Findings on the student's decisions
- [WRONG] F-009 closed without the check it asks for: ledger.json F-009 says "check each footprint's cathode pad", and the student's own reason says
  "D1 footprint bar not seen by me" (S4-57). A verification item was closed on the agent's word. I checked LED0603-RD.kicad_mod myself:
  the triangle tip and the chamfered outline sit at pad 1, which is GND, so the board is right this time. The habit is still wrong,
  and the only item still tracking the check, F-011, is not shown on any page (C125).
- [FRICTION] PB2/BOOT1 tied straight to GND, accepted as "the agent's choice" (S4-17, s4-13). It works for DFU, but a GPIO tied hard to GND
  is shorted if firmware ever drives it high. A 10k pull-down costs one resistor from an existing BOM line (R 10k 0402) and should go in before Layout.
- [FRICTION] C2 rating conflict seen but not acted on: the label and the MPN say 10 V (TAJA226K010RNJ, bom.json:817-820), while the card's
  description line says "22uF tantalum 16V" (S4-70). The student also misread the MPN as "K016" (C127). They noted it in the confusion log but
  did not ask the agent or open a finding. JLC orders by LCSC C11366, so the student must know which rating that code really is.
  (Both ratings are fine on 3.3 V; the unresolved conflict is the problem.)
- [FRICTION] F-008 ("no pin numbers checked vs datasheet for U1-U6, J1, J3") was answered with "I'll compare the key pins myself" (C110),
  but the preview review covered only U1.49, Y1, J3, D1/D2. U1 is the part that matters most, and its datasheet text is already in the project.
  I spot-checked it and it is correct, but the student should have done this here, not left it for DFM.
- [COSMETIC] J2 DAT1/DAT2 left NC in SPI mode without asking about pull-ups (the SD spec recommends pull-ups on unused DAT lines). Low risk; worth one question.

## C2 polarity (for the record)
I checked the C2 footprint (CASE-A_3216): the silk band is at pad 1, and pad 1 is +3V3, so C2 is correct. The student could not see this
(the symbol pins are named "1"/"2" with no + mark), so keeping F-007 open was right.

## GATE: FIX
1. Reopen F-009, or close it again with "accepted on the agent's word, footprint check in F-011", so the open D1 check stays on record.
2. Ask the agent to put a 10k (existing 0402 10k line) between PB2 and GND instead of tying it straight to GND. Do this before Layout.
3. Ask the agent which rating LCSC C11366 really is (MPN says 10 V, the card says 16V) and have the label, BOM and card agree.
Recommended, not gating: check the U1 key pins against the STM32F411 datasheet table and note it on F-008 (the reviewers confirm the map is correct).

## After reading designer/engineer/alti S4 (written after my verdict)
- Alti (204/204 pins match, C2 "+" is in Altium, D1 footprint is correct) and the engineer agree with what I found in the files: the netlist has no electrical error.
  The student's calls on Y1, BOOT0, SW pairs and NC pins hold.
- These are system faults, not the student's: the false BOOT0 alarm F-012 (the student disproved it, which is to their credit), F-011 having no page,
  the preview dropping C2's "+" (so leaving F-007 open was the only honest choice), and the stage turning green early. I do not count any of them against the student.
- My F-009 finding stands. Two reviewers confirmed the agent was right, but the student did not know that when they closed it.
- No change to the gate.

## Round 2
Video highlight: S4-103-main-redrawn-r9-a3-boot0-again | R9 10k now pulls PB2 down; ERC still 0 errors. Verdict round 2: GATE PASS.

1. F-009: done. Student reopened it and closed it again with "Accepted on the agent's word ... footprint check in F-011" (ledger.json:264).
   The record is now honest, and F-011 stays open.
2. PB2: done. Main.json:341-343 PB2 = net BOOT1, and Main.json:493-503 R9 1 = BOOT1, 2 = GND. bom.json:1228-1235 adds R9 to the existing
   10k 0402 line (R5, R6, R9) with its role. The redraw ran, and the Altium ERC shows 0 errors and 3 warnings (S4-105), the same 3 as before. Nothing broke.
3. C2: settled. The card shows TAJA226K010RNJ, C11366, "22uF tantalum 10V" (S4-109). The round-1 "16V" was the card font's slashed zero
   read as a 6, by the student and by me in round 1. There was never a 16 V part. The student checked it instead of assuming, which was right.
Recommended item (U1 pins on F-008): not done, because F-008 is not reachable from the Schematic page (C143). That is a system fault and not counted. Alti and the engineer already confirmed the U1 map.

Not the student's (for the engineer): netlist/02.json:21 still carries the old note "PB2 tied to GND", and Main.json:505 R9 still shows
"bom_status": "pending" after the card was approved. The BOOT0 false alarm repeated twice more after F-012 was settled (C133, C139).

GATE: PASS
