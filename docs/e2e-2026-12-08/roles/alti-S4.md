## Video highlights
S4-23-drawn-2-sheets-warning.jpg | System split the schematic into 2 sheets; every one of the 204 pins matches the netlist.
S4-26-erc-0-errors-3-warnings.jpg | Altium ERC: 0 errors, 3 harmless "no driving source" warnings.
S4-61-answer-boot0-floats-f012.jpg | False alarm: the agent says BOOT0 floats, but R5 is drawn on pin 44.
S4-67-zoom-c2-no-plus-mark.png | The web preview drops C2's "+" mark, which is there in Altium.

# ALTI review, S4 Schematic (Final-E2E-4L-R3, 08/12)

Scope: what the system drew in Altium (Main.SchDoc + "02 Flash, IMU, BME280, microSD.SchDoc").
Method, all read-only: `bridge.py status` (executor ok), `dump.py` on Main, `preview_sch.py` (SVG in RUN/alti/S4-main.svg),
and RUN/alti/conn_check.py. That script reads both SchDocs with the system's own `scripts/altium/schdoc.read_schdoc`,
joins wires, labels and power ports, and compares each drawn pin's net with netlist/Main.json + 02.json.
The MCP tools (ERC, render) were not permitted in this session, so ERC is taken from the app's Altium run (S4-26/27).
I also read the EasyEDA source symbols and footprints in the project library for the polarity checks.
The Altium lock was taken as "alti" and released.

## Verified correct (evidence)
- Connectivity: 204 netlist pins on 45 parts. Drawn = netlist for all 204: 0 differences, 0 missing pins, 0 extra pins,
  and every NC pin is drawn unconnected. The 2-sheet split kept the cross-sheet nets (ERC lists BOOT0 = R5-1, SW2-3/4, U1-44 across both sheets).
- U1 STM32F411CEU6 (UFQFPN48): the pin map matches the F411 48-pin table. VDD 24/36/48 and VBAT 1 go to +3V3; VSS 23/35/47 and VSSA 8 go to GND;
  VDDA 9 has C11 + C19; VCAP1 22 has C18 4.7 uF to GND (the F411 value); NRST has C13 and SW1. **Pin 49 PAD goes to GND.**
- Crystals: Y1 1/3 = HSE_IN/HSE_OUT with C3/C4 6 pF, and Y1 2/4 go to GND (datasheet NC; the student accepted this as F-010).
  Y2 1/2 = LSE_IN/OUT on U1 3/4 with C5/C6.
- USB-C: CC1 to R1 5.1k to GND, CC2 to R2 5.1k to GND (C25905, 5.1k). DP and DN are paired across A6/B6 and A7/B7.
  U6 USBLC6-2SC6: 1/6 = USB_DP, 3/4 = USB_DM, 2 = GND, 5 = +5V (correct ST pinout). SBU1/2 are NC; shell EH goes to GND.
- U2 AMS1117 SOT-223: 1 GND, 2 and tab 4 VOUT +3V3, 3 VIN +5V. C1 is on the input and C2 on the output.
- D1/D2 polarity vs footprint: D1 symbol 1=K (GND), 2=A. In LED0603-RD the silk triangle points to pad 1 and pad 1 has the chamfered outline,
  so the cathode is at pad 1: consistent. D2 symbol 1=A, 2=K (PB1). In LED-SMD_L1.6-W0.8-R-RD the chamfer is at pad 2, so the cathode is at pad 2: consistent.
  The agent's claim in S4-50/51 (D1 cathode bar at pad 1, do not swap) is **correct**. The datasheet's pad 1 "+" refers to the
  maker's numbering, not this footprint's numbering. That is why it looked like a contradiction to the student (F-011 is still open, but it is answered here).
- C2 TAJA226K010RNJ: the Altium symbol carries a "+" cross next to pin 1 (graphics at 1351-1355,966), and pin 1 = +3V3.
  Footprint CASE-A_3216 has the polarity bar next to pad 1. Polarity is correct.
- SW1/SW2 (TS-1187A): A/B and C/D pairs are on separate sides of the switch. NRST/GND and +3V3/BOOT0 are correct. R5 10k pulls BOOT0 down.
- J3 SWD follows the Cortex 10-pin pinout (1 VTref, 2 SWDIO, 4 SWCLK, 6 SWO, 10 nRESET, 3/5/9 GND, 7/8 NC).
- ERC (Altium, S4-27): 0 errors and 3 warnings: "no driving source" on BOOT0, USB_DM and USB_DP. These are expected for nets that have only passive or input pins.

## Findings
- [WRONG] False "BOOT0 floats" alarm after the split: the agent's design check reports that U1 BOOT0 (pin 44) floats and opened F-012
  (S4-61). In the Altium sheets BOOT0 is drawn connected to R5-1, SW2-3/4 and U1-44 (conn_check: 0 differences; Altium ERC net list S4-27).
  The student had to disprove it by hand. Likely cause: a per-sheet check that does not join net labels across the sheets after the automatic split.
- [FRICTION] The web preview hides polarity marks that Altium has: C2's "+" (40 mil) does not show in the preview (S4-67), so the student
  recorded "C2 polarity could not be checked" and left F-007 open (log s4-22). The data is correct. The renderer drops or loses the small
  symbol graphics. (The preview also shows C2 vertical, but its orientation in Altium is 0/horizontal: unverified why.)
- [FRICTION] U6 USBLC6-2SC6 symbol (agent-made pins): the pins are named "1".."6" and all are typed Input. On the sheet nobody can see which pin is VBUS, GND
  or I/O, and the Input type adds the USB_DM/DP "no driving source" warnings. The library generator should copy the datasheet pin names and types.
- [FRICTION] The netlist note "D1/D2 polarity from library symbols only, confirm before ordering" (Main.json notes) plus F-009/F-011
  sent the student to check the polarity by hand. The system could have checked it itself: the footprint silk (triangle/chamfer) answers it, as shown above.
- [COSMETIC] The sheet split is not clean: sheet "02 Flash, IMU, BME280, microSD" also holds section D (LEDs, buttons), and section-B notes
  are copied into 02.json while the section-D note is in Main.json. The sheet title does not match its content.
- [COSMETIC] Offline drafting check: 8 info items (7 labels short of the wire end, GND port text overlaps USB_DM) (S4-28). The connectivity is not affected.

Note for the engineer (web, not my scope): the C2 card in S4-70 says "22uF tantalum 16V" while the MPN, the BOM and the Altium Comment say 10 V
(TAJA226K010RNJ). The student's log misread the MPN as K016.

## Verdict
The schematic in Altium is electrically correct and complete against the netlist (204/204 pins), ERC is clean, and all requested
special items are right (pin 49 to GND, crystals, CC 5.1k, ESD, D1/D2 and C2 polarity). Main issues: one false alarm and a preview that hides polarity marks.
