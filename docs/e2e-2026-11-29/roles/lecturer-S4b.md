## Video highlights

S4-58-sw-diagram-zoom | Student fetches the switch datasheet and reads which pins are joined inside
S4-59-sw-footprint-pads | Footprint pads 1,2 / 3,4 matched to datasheet pairs A-B / C-D
S4-65-u1-checked-j3-left | U1-U4 confirmed against datasheet pages; only J3 left, on purpose
S4-76-f002-accepted | F-002 closed with page numbers and an honest "J3 order from memory"

Verdict line, round 2 (re-check): both FIX points are closed. Point 1 FIXED, point 2 ACCEPTABLE (J3 cannot be confirmed from any document in Sources). Point 3 was dropped (DECISIONS.md 15:46).

## Point 1: SW1/SW2 pin pairs and D1/D2 polarity: FIXED

- The student pressed "Get datasheet" for both lines. `sources/TS-1187A-B-A-B.pdf` (19:34) and `sources/KT-0603R.pdf` (19:37) are now stored in the project (S4-56, S4-60).
- SW1/SW2: the datasheet is image-only (`TS-1187A-B-A-B.pdf.quality.txt`: "no text could be extracted"), so the student read the drawing itself (S4-58). The switch symbol on p.1 shows A-B as one terminal and C-D as the other, with the contact between them. The app footprint (S4-59) has pads 1,2 in one row and 3,4 in the other, 7 mm apart along the row. That is the usual layout, where each stamped terminal runs across the body. Netlist `netlist/03.json`: SW1 1,2=NRST and 3,4=GND; SW2 1,2=+3V3 and 3,4=BOOT0. These agree. The risk that NRST or BOOT0 is hard-shorted is closed, with the evidence I asked for: a page number and the pairs.
- Residual: the PCB-layout view on the datasheet page carries no letters that can be read at the stored resolution, so "pads 1,2 = A,B" rests on the footprint and the standard construction, not on a printed letter. I accept that for a 4-pad tactile switch. It should be checked once with a meter on the first assembled board.
- D1/D2: `KT-0603R.pdf` p.2 marks terminal 1 + and terminal 2 − with the mark at end 2. The netlist has D1/D2 pin 1=A (LED_*_A) and pin 2=K=GND. Correct. `bom.json` D1 pins_status is "verified" and the student's note is stored.
- The student also wrote the page and the finding into each BOM line's Note (S4-72, S4-74) and into F-002 (`ledger.json` F-002 "accepted", 19:59:39, reason quoted).
- Context, not a student point: the SW1/SW2 line still shows "Pins not checked" (`bom.json` pins_status "not_checked"), because the Pins popup has no confirm control for it. This is the system's, for the designer and engineer.

## Point 2: U1-U4 and J3 pins: U1-U4 FIXED, J3 ACCEPTABLE

- U1-U4 now carry `pin_decision` "accepted", basis datasheet_page: U1 at 19:44, U2 at 19:42, U3 at 19:43 and U4 at 19:43 (`bom.json`). The student's rows show real reading, not clicking through:
  - U1: all 48 pins against UFQFPN48 Figure 10, and pad 49 to GND. Afterwards the student read the UFQFPN48 column of the pin table, pp.38-46. That covers every row I asked for: power, OSC, NRST 7, BOOT0 44, PA11/12, PA13/14 and PB3.
  - U2: SOT25 pinout, plus the ordering code p.12 (K = SOT25). This was the right extra step, because the app warned that the table has several package columns.
  - U3: the flow-through figure on p.1.
  - U4: all 14 pins against pp.6-8.
- J3 is still unconfirmed (S4-66, `bom.json` J3 pins_status "unverified"). Judged against the sources:
  - `sources/20021121-00010C4LF.pdf.txt` holds only a title block. The app itself flags it: "does not mention 20021121-00010C4LF: it may be the datasheet of another part". The drawing numbers the pads and names no signals.
  - The signal order of a debug header is a design choice taken from the ARM Cortex Debug 10-pin standard. It is not in a connector datasheet, and that standard is not in Sources. So no document in the project can back a "Pins match" click. Refusing to sign it was the correct call under the owner's rule "rather refuse than be wrong".
  - The order itself is right: 1 +3V3, 2 SWDIO, 3 GND, 4 SWCLK, 5 GND, 6 SWO, 7/8 NC, 9 GND, 10 NRST (`netlist/03.json`). The student checked the pad numbering against the drawing (1 and 3 in one row, 2 opposite 1, 1.27 mm pitch). The gap is recorded honestly in F-002.
- Context: U1's stored evidence is "page 48" (the dialog's default page), but the student read p.34 and pp.38-46. The recorded page is not the page that was read. This is the engineer's, not a student point.

## Still open, not gate points

- Before ordering, add the ARM Cortex Debug (or J-Link 10-pin) pinout to Sources so J3 can be confirmed from a document.
- Before ordering, close the DFU/PA10 question from round 1 (AN2606 is not in Sources).
- F-004 (cross-sheet nets) belongs to Alti/the orchestrator.

GATE: PASS
