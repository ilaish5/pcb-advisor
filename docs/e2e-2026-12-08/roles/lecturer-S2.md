## Video highlights
S2-56-answer-cap-calc-lse-drive | Student demands a real crystal calculation; LSE high-drive need is found.
S2-57-answer-y1-drive-unfinished | Y1 check left unfinished; at datasheet worst case it misses F411's limit.
S2-76-zoom-tf01a-no-pin-names | Student checks the TF-01A drawing by eye: no card-detect pin is named.
S2-70-bom-final-stop | Lecturer verdict S2 round 1: GATE FIX (decoupling below the datasheets, two checks open).

# Lecturer review - S2 (BOM + stock + datasheets), round 1
Scope: only the student's BOM decisions, checked against idea.json v4 (16 confirmed requirements).
Evidence: bom.json (26 lines, 43 parts), sources/*.pdf.txt, roles/student.md s2-01..s2-31, screenshots named below.

## Good decisions (worth keeping)
- Every confirmed requirement has a BOM line: U1 STM32F411CEU6 UFQFPN-48 (C60420), USB-C 16P + USBLC6-2SC6 ESD,
  R1/R2 5.1k 1 % on CC, AMS1117-3.3 SOT-223 1 A (meets ">= 400 mA, SOT-223+"), W25Q128 + LSM6DSO on SPI1, TF-01A on SPI2
  with a 10k CD pull-up (R6) and 10 uF + 100 nF (C20, C17), BME280 with 4.7k pull-ups (matches BME280.pdf.txt:2345),
  2x5 1.27 SWD header, VBAT 100 nF (C12), NRST 100 nF, BOOT0 10k pull-down, 2 LEDs, 2 buttons.
- The student did not accept the agent's "caps can stay (assumed)" answer and asked for a calculation (S2-46 -> S2-56).
  C3/C4 15 pF and C5/C6 4.7 pF follow the F411 rule "use ~10 pF combined pin + board capacitance" (STM32F411CEU6.pdf.txt:4157).
- LSE choice is correct and well argued: Y2 is the 7 pF SC-32S. I re-did the math: gm_crit = 4 x 70k x (2pi x 32768)^2 x
  (1.0 + 7.35 pF)^2 = 0.83 uA/V, below the 1.50 uA/V high-drive limit and above 0.56 uA/V low-power (pdf.txt:4183-4188).
  ESR 70k and C0 1.0 pF come from the SC-32S standard sheet, which lists only CL 12.5 pF (SC-32S32.768kHz.pdf.txt:30-35),
  so it is not verified that they hold for the 7 pF variant. The 12.5 pF version would need about 2.2 uA/V and could fail
  to start, so 7 pF was the right part. Logging it as an idea requirement ("LSE drive") was the right thing to do.
- VCAP1 4.7 uF (C18) matches CEXT for a single VCAP pin (pdf.txt:3267); VDDA 1 uF + 100 nF (C19, C11) as in Figure 17.
- R7/R8 moved to a Basic 330 ohm (about 3.9 mA per LED), which removed one Extended fee ($39.70 -> $27.63, S2-49).
- The student checked stock on every line, fetched the datasheets, and looked at the TF-01A drawing by eye instead of trusting it.

## Findings
- [WRONG] MCU VDD decoupling does not match the datasheet: F411 Figure 17 note 2 says "The 4.7 uF ceramic capacitor must be
  connected to one of the VDD pins" (STM32F411CEU6.pdf.txt:2958). The BOM has no such cap: the only 4.7 uF (C18) is on VCAP1.
  Each VDD pin does have its 100 nF. The 4.7 uF bulk is what is missing, so the confirmed "Decoupling" requirement is not met.
  Side note: the BOM counts "U1 VDD x4 (C7-C10)", but the UFQFPN48 has 3 VDD pins (24, 36, 48: pdf.txt:2336, 2474, 2611).
  The 4th 100 nF is surplus, not harmful, but it shows the student did not check the line against the package.
- [WRONG] IMU and BME280 decoupling: both datasheets ask for two 100 nF caps, one on VDD and one on VDDIO
  (LSM6DSOTR.pdf.txt:1360 "C1, C2 = 100 nF"; BME280.pdf.txt:2345 "recommended value for C1, C2 is 100 nF").
  The BOM has one each (C15 for U4, C16 for U5). The requirement "Decoupling" names the IMU and the BME280.
- [WRONG] Y1 (25 MHz, CL 12 pF) breaks the F411 HSE start-up limit at the datasheet's worst case, and the student never checked it.
  The agent said "I couldn't finish it" (S2-57) and the student accepted that. But X322525MOB4SI.pdf is a picture that can be read
  by eye: it is a YXC YSX321SL page with "ESR 16~31 MHz: 50 ohm Max" and "Shunt Capacitance C0: 3 pF Max". The student
  opened TF-01A this way (S2-74) but never opened this file. Worst case: gm_crit = 4 x 50 x (2pi x 25 MHz)^2 x (3 + 12 pF)^2
  = 1.11 mA/V, which is above F411 Gm_crit_max = 1 mA/V (STM32F411CEU6.pdf.txt:4138). The HSE may not start on some boards,
  and USB needs the HSE. With CL 8 pF the same worst case gives about 0.60 mA/V.
- [WRONG] J2 TF-01A: the confirmed requirement "card-detect switch to an MCU GPIO" depends on a pin that nobody can identify.
  The datasheet is a scan, and the student's own look found "9 contacts", no pin names, "card-detect pin NOT found"
  (S2-74..S2-76, student.md s2-29). The agent's web search also failed (S2-68). The student stopped there and kept the part.
- [FRICTION] C2 output cap of the AMS1117: the datasheet's stability condition is "22 uF solid tantalum on the output will
  ensure stability for all operating conditions" (AMS1117-3.3.pdf.txt:426-430). C2 is a 22 uF X5R 0805 ceramic (CL21A226MAQNNNE).
  Its effective value at 3.3 V DC bias is much lower, and its ESR is far below a tantalum's (not verified from the cap datasheet).
  Many boards use it this way, but the student neither questioned it nor recorded a reason.
- [FRICTION] J3 SWD header (HX PZ1.27-2x5P TP): pin 1 is unknown (Chinese-only datasheet, S2-68) and the header is unshrouded.
  So the ST-Link cable can go on reversed. A keyed/shrouded 2x5 1.27 header with a readable datasheet would remove both problems.
  J1 (USB-C) and SW1 are also "Datasheet unreadable". Their pinouts are standard, so checking them by eye in S3 is acceptable.
- [COSMETIC] D1 kept as an Extended yellow-green LED ($3 fee). The agent offered only "green Extended or red Basic" (S2-45).
  The student did not ask whether a Basic green 0603 exists (I think one does, but this is not verified), even though "Basic parts preferred" is a requirement.
- [COSMETIC] Cost: $23.46/board, and BME280 alone is $11.76 (half the board). The requirement makes BME280 necessary, but the
  student never used "Compare prices" (S2-24) to check for a cheaper LCSC listing of the same MPN. U1 stock 1030 is "low" but enough
  for a prototype run.

## Counts
WRONG 4 | FRICTION 2 | COSMETIC 2 | BLOCKER 0

## Verdict
The part choices are sound and the crystal work was done well. But "decoupling per datasheet" (a confirmed requirement) is
not met for U1, U4 and U5. Two checks the student knew were open (Y1 drive, J2 card-detect pin) were left open at the gate.

GATE: FIX
1. In the BOM chat, add one 4.7 uF ceramic on a U1 VDD pin (F411 Figure 17 note 2) and approve the card.
   (Optional: fix the C7-C10 role text to the 3 VDD pins.)
2. Add 100 nF for the LSM6DSO VDDIO and 100 nF for the BME280 VDDIO (both datasheets: C1, C2 = 100 nF). Approve the cards.
3. Swap Y1 for a 25 MHz crystal with a lower CL (about 8 pF) whose datasheet gives ESR max and C0. Show the gm_crit
   calculation below 1 mA/V with margin (F411 Table 37), and recompute C3/C4 the same way as before (C = 2 x CL - 10 pF).
4. Replace J2 with a microSD push-push socket whose readable datasheet names the card-detect pins, or upload a readable
   TF-01A pin table. Then confirm which pin is CD before S3.
5. Decide C2: either change it to a 22 uF tantalum (as the AMS1117 datasheet says) or write the reason for keeping it
   ceramic in the BOM line. Optional in the same message: ask for a Basic green LED for D1 and a keyed SWD header with a known pin 1.

## Round 2
Video highlight: S2-100-zoom-y1-elec-spec | Student opens the new crystal's spec table and confirms gm_crit 0.72 mA/V.
Re-checked against bom.json and student.md s2r2-01..12.
1. VDD 4.7 uF: FIXED. C21 4.7 uF is on a U1 VDD pin (C18 line role, Figure 17 note 2). The C7-C9 role now says 3 VDD pins.
2. VDDIO 100 nF: FIXED. C10 is now on U4 VDDIO and the new C22 is on U5 VDDIO. U4 and U5 each have VDD + VDDIO (C15/C10, C16/C22).
   C10 was moved, not added (C62): the old 4th "VDD" cap had no pin on the UFQFPN48, so no other pin lost its cap.
3. Y1: FIXED. TXC 7V25080026, CL 8 pF, ESR 60 ohm max, C0 3 pF max. These values are read from the spec table (S2-100), and I checked
   them there too. gm_crit = 4 x 60 x (2pi x 25 MHz)^2 x (11 pF)^2 = 0.72 mA/V, below 1 mA/V. C3/C4 = 2 x 8 - 10 = 6 pF (C30274), which is consistent.
4. J2: ACCEPTED. Molex 502570-0893's drawing names the pins 1-8 and the "Detect switch" (CD) / "Detect lever" (GND) pads (S2-107).
   The card-detect function is now documented. Mapping those pads to footprint pad numbers belongs to S3 (library), and
   Finding F-001 tracks it. The student could not see the pad labels personally because the viewer was too narrow (C72).
   That is a UI problem, not a choice problem.
5. C2: FIXED. TAJA226K010RNJ, 22 uF tantalum rated 10 V on a 3.3 V rail, as the AMS1117 datasheet asks (stability text quoted).
   J3 is now a keyed Samtec FTSH-105-01-L-DV-K (6124 in stock). Its pin 1 is checked from the drawing in S3 (F-001). D1 stays Extended:
   the Basic green C72043 has 0 stock (S2-108), so this is now justified.
Nothing broke: 26 lines / 45 parts, all in stock. Cost went to $25.63 + $33.77 extended fees (Y1, C2, J3, J2 Extended).
Every one of those fees comes from a part a datasheet or a requirement asked for.
[COSMETIC] Y1 is rated -10..70 C (S2-100). There is no temperature requirement, so this is only a note.
Carry to S3 (not a gate item): F-001, J3 pin 1 and the J2 detect pads must be confirmed on the built footprint before wiring CD.

GATE: PASS
