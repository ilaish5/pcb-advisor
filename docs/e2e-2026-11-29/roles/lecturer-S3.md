# Lecturer review – S3 (Library)

## Video highlights

S3-30-bme280-p39-top-view | Student opens BME280 datasheet p 39 and matches every pin to the symbol — solid check
S3-35-f001-accepted | F-001 pinout finding closed with a typed note, good closure discipline
S3-14-library-built-24 | "2 lines have library issues" but no line says which — student scrolls the whole table in vain
S3-09-no-altium-project | First "Build library" blocked by missing Altium project; student had to create one with no progress bar

## Findings

### Student's pin-verification decisions

- The student checked the three parts the system flagged (J1 USB-C, J3 SWD header, U5 BME280) against their datasheets and recorded MATCH for all three. The evidence is consistent:
  - **J1 (TYPE-C-31-M-12):** symbol shows 16 pins (A1B12 GND … B1A12 GND, plus CC1/CC2, SBU1/SBU2, VBUS, D±), footprint 18 pads (16 signal + 2 or 4 shield tabs). Student compared pin order A1–B12 and shield slots against the datasheet pin table. MATCH reported (S3-17, S3-19, S3-23).
  - **J3 (20021121-00010C4LF):** 2×5 1.27 mm SMD header, pins 1–10, odd/even rows, pin 1 at the same corner as the datasheet recommended layout, pitch correct, no post holes (matching the -0 no-post suffix). MATCH reported (S3-24, S3-25).
  - **U5 (BME280):** symbol shows 8 pins: 1 GND, 2 CSB, 3 SDI, 4 SCK, 5 SDO, 6 VDDIO, 7 GND, 8 VDD. Student opened BME280.pdf page 39 (Table 35 and Figure 17 top view) and confirmed every pin name and pad position. MATCH reported (S3-26, S3-27, S3-29, S3-30).

  **Verdict:** All three checks are competently done. The student compared the right datasheet pages and reported the right fields (pin name, number, pad position). This is exactly the diligence the assignment requires.

### F-001 closure

- The student found F-001 ("Check J1 and J3 pinouts by eye") at the bottom of the BOM page, clicked "I did it", typed a note ("Compared J1 and J3 symbol and footprint pin numbers with their datasheet drawings: they match"), and the finding is now "Accepted" (S3-32 through S3-35).
- **Verdict:** Properly closed. The note is specific enough to show real work was done.

### Library issues left open

- The build reported "2 lines have library issues" (S3-14). The manifest confirms J1 (status `warn`, body-to-pad-centre offset 1.48 mm) and J2 (status `warn`, body-to-pad-centre offset 3.81 mm). These are DFM/CPL placement notes, not pin errors.
- The student found the J1 DFM note in its detail panel (S3-22) but not J2's, and noted that the table itself does not mark which two lines have issues (C77 in the confusion log).
- **Verdict:** Acceptable for this gate. The DFM offset warnings are production-stage items (JLC placement preview), not library correctness issues. The student correctly identified that every symbol/footprint/3D icon was green and that the two "issues" were not pin errors. Not investigating J2's note is a minor gap but does not block the schematic stage.

### Items the student did NOT do (and should not have)

- Pins are "not checked" on 13 lines. This is correct: the system explains they cannot be checked until pins are wired on a schematic sheet. The student did not force-close these, which is the right call.
- Rules sidebar shows a red "8" badge. The student did not open it. This is not a gate requirement for S3 and can be reviewed at the schematic stage.

## GATE: PASS

1. Pin checks for J1, J3, and BME280 were done correctly against the datasheets and all three match.
2. F-001 was closed with a specific, accurate note.
3. The two library warnings (J1/J2 body-offset DFM notes) are production-stage items, not blockers for entering the schematic stage.
