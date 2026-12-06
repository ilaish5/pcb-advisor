## Video highlights
- S3-14-library-built-24 | "2 lines have library issues, see their status", but no status names them.
- S3-22-j1-dfm-no-datasheet | J1 shows "None stored" although its PDF was downloaded at 08:09.
- S3-25-j3-footprint | J3 footprint matches the Amphenol land pattern: pin 1, 1.27 pitch, 6.30 span.
- S3-30-bme280-p39-top-view | BME280 pin map and pad positions match the datasheet top view.

# Engineer review, S3 (Library)

Scope: what the system built, claimed and showed on the BOM page during S3, and the project data behind it. Altium documents are out of scope (Alti covers them).
Data read at about 11:13-11:22 local. The student kept working after the first STOP row (S3-36 to S3-45, student.md 11:16 rows, C88-C90). Those are included here.
Files: `projects/Final-E2E-4L-R2/library/manifest.json`, `library/build/*`, `library/easyeda/*/lib.kicad_sym`, `bom.json`, `bom-log.jsonl`, `library-log.jsonl`,
`altium-log.jsonl`, `ops.json`, `ledger.json`, `usage-log.jsonl`, `sources/*`.
No agent turn ran in S3. The last chat entry is 09:49 (S2), and the library build is deterministic. So the Antigravity engine was not exercised in this stage, and there are no chat claims to judge.

## Verdict
The system did what the student asked. It created the Altium project (altium-log 11:01:23) and built the library from EasyEDA/LCSC data for all 24 lines.
It reports 24 symbols, 18 footprints and 154 pads, with the IntLib built and installed (altium-log 11:04:22, 126 s, ops.json).
Every pin map I compared with a stored datasheet matched: J1, J3, U2, U3, U4, U5, U6 and J2.
The built symbol spec (library/build/symbols_spec.txt) equals the EasyEDA kicad_sym pin maps for all 11 non-passive lines I diffed, so the previews show what went into Altium. The weak points are status and traceability, not geometry.
The banner points at issues the table does not show. Stale or wrong per-line reasons remain in the data. Downloaded datasheets are still not linked to their lines.
The stage also turns green although the system checked no pinout against a datasheet in S3.

Checked and correct:
- J1 TYPE-C-31-M-12: the symbol pin names match the datasheet table (A1/B12 GND, A4/B9 VBUS, A5 CC1, B5 CC2, A6/B6 DP, A7/B7 DN, A8/B8 SBU).
  The footprint pad order A1B12, A4B9, B8, A5, B7, A6, A7, B6, A8, B5, B4A9, B1A12 matches the "Recommend PCB layout" drawing (TYPE-C-31-M-12.pdf, read as an image), with 4 shell slots.
- J3 20021121-00010C4LF: pin 1 at the bottom-left, odd and even rows, 1.27 pitch, and pads span 5.84 x 6.30 mm (datasheet p.2: 6.30 +/-0.05, pad 0.76).
  There are no post holes, which is right for the "-0" (without post) code. Verified against the PDF drawing.
- U5 BME280: the symbol is 1 GND, 2 CSB, 3 SDI, 4 SCK, 5 SDO, 6 VDDIO, 7 GND, 8 VDD (datasheet 7.1, Fig. 17).
  The footprint pitch is 0.65 mm (pad y +/-0.98 / +/-0.33 mm, footprints_spec.txt:147-154), with pins 1-4 on the right in the top view. The pad size (0.36 x 0.77 mm) was not compared with Fig. 21, which is an image only: unverified.
- U4 LSM6DSO: symbol pins 1-14 equal the datasheet pin table (LSM6DSOTR.pdf.txt:214-285).
- U2 AP2112K: the symbol is 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT, matching the SOT25 column (AP2112K-3.3TRG1.pdf.txt:55-70).
  U6 W25Q128JV is 1 /CS, 2 DO, 3 IO2, 4 GND, 5 DI, 6 CLK, 7 IO3, 8 VCC (W25Q128JVSIQ.pdf.txt:266-274).
  J2 TF-015 is pins 1-4 and 7-8 = DAT2, CD/DAT3, CMD, VDD, DAT0, DAT1 (TF-015.pdf.txt:67-74).
- U1 STM32F411CEU6 has 48 pins + EP: VBAT 1, VCAP1 22, VDD 24/36/48, VSS 23/35/47, VDDA 9, BOOT0 44, NRST 7. This matches the UFQFPN48 column as I know it. Not re-read against the pin table: unverified.
  Y1 (scan), Y2, D1 and SW1 were not compared: unverified.
- 18 footprints for 24 lines is right. The passives share R0402, C0402, C0603 and C0805 (library/build/links.txt).
- The U1 exposed-pad paste note is honest: "about 65 % ... general knowledge; the datasheet's stencil recommendation was not read" (manifest U1.paste).
- The "Pins not checked" chips are honest. Every IC and connector line has `pins_status: not_checked`, and the reason ("no pin wired on a sheet yet") is true.
- F-001 ("Check J1 and J3 pinouts by eye") was correct to ask: both PDFs are drawings with no usable text. It was closed with the student's own note (ledger.json).

## Findings
- [WRONG] The banner claims "2 lines have library issues, see their status", but no status shows them. The banner is in S3-14 and usage-log 11:10:00.
  The manifest has J1 and J2 as `status: warn` (3D body off the pad centre by 1.48 / 3.81 mm). bom.json has `library: "ok"` for both, and the altium-log build entry says `issues: []`.
  The table shows "Built" or "Pins not checked" only (S3-15, S3-16). The issue reaches the student only in the J1 side panel as a DFM note (S3-22).
  So the summary and the per-line data disagree, and the claim cannot be traced from the page (C77).
  These two "issues" are an inherent property of USB-C and microSD connectors (the body overhangs the pads). They are a placement caution, not a library defect, and the wording overstates them.
- [FRICTION] The library stage turns green with no pinout checked by the system: after the build, the BOM dot went green and "24 to verify (library)" disappeared (S3-14 vs S3-08).
  Yet all 13 IC, connector, crystal, LED and switch lines are `not_checked`. The only datasheet check in S3 was the student's own (J1, J3, U5).
  F-001 asked for J1 and J3 only. Y1 has the same problem: its PDF is a scan, and its library_entry says "confirm the pins against the page instead", but it was not in the to-do.
  D1 (LED polarity) and SW1 have no datasheet at all. The Pins tab, where such a check would live, shows only "Not checked not_checked" and no pin list (S3-36, S3-44, C88). A "Built" library of unchecked EasyEDA symbols should not read as done (C78). The cause is visible: the pin check is tied to sheet wiring (S4), not to the library build.
- [FRICTION] Build library stopped at "No Altium project" and did not resume after the system created one. The first press (usage-log 10:59:44) showed the red banner (S3-09).
  "Create an Altium project" ran (altium-log 11:01:23 new-project + skeleton), then the banner vanished. The build ran only after a second press at 11:02:16, and finished at 11:04:22 (126 s) (S3-11, C74, C75).
  The student asked for one action and got half of it.
- [FRICTION] The U3 USBLC6-2SC6 symbol has pins named only "1"-"6" (lib.kicad_sym C7519). The datasheet names them 1 I/O1, 2 GND, 3 I/O2, 4 I/O2, 5 VBUS, 6 I/O1 (USBLC6-2SC6.pdf.txt:55-60, the SOT23-6L pin-out drawing: rows "1 6 / 2 5 / 3 4" over "I/O1 I/O1 / GND VBUS / I/O2 I/O2").
  The build accepted it with `status: ok` and no note. Wiring GND and VBUS by bare numbers in S4 is error-prone. The system had the datasheet and could have named them or flagged it.
  (J3 numbers-only is fine for a generic header. W25Q pins 3 and 7 are named IO2/IO3, not /WP and /HOLD. That is valid, but it hides the S2 advice to tie /WP and /HOLD high.)
- [FRICTION] "Rules 8" appeared with the project creation (S3-11) with no message. The student did not open it, and I did not find its source in the project data: unverified.
- [COSMETIC] The J1 footprint caption says "18 pads" (S3-19), while the symbol has 16 pins. The extra 2 are the unnamed locating holes (`(pad "" thru_hole` x2 in the C165948 kicad_mod). The caption could say "16 pads + 2 holes" (C89).
- [COSMETIC] The previews say "Drawn from the KiCad symbol file of the part" (S3-17, S3-26), while the line says "Source: EasyEDA" and the banner says the IntLib is installed (C83).
  The data supports the preview: the symbol pin maps in library/build/symbols_spec.txt, which the Altium build reads, equal the kicad_sym maps (11 of 11 non-passive lines diffed). But the page does not say that the two are the same.

## Carried from S2 (still present after the build; not new S3 findings)
- [WRONG, carried from S2] Stale and wrong per-line verify reasons survived the build: `bom.json` library_entry still says U5 "BME280.pdf is not in the library; run scripts/sources.py restore".
  The PDF is there and opens in the app with "Text extracted" (S3-29), and BME280.pdf.txt exists from 09:39.
  J1, J3 and Y2 still say "does not mention `MPN`: it may be the datasheet of another part", although each file is the LCSC datasheet for that exact part.
  The library build did not re-run verify_part, so these reasons date from 08:10 (library-log.jsonl). The S2 causes are verify_part.py:48-49 and the sources.py:280 quality gate.
  The browser panel shows `pins_issues` instead (S3-21, S3-28), so this is data-level today. It would become student-facing if any view or agent reads library_entry. Carried from S2, still present after the build.
- [FRICTION, carried from S2] Downloaded datasheets are still not linked to their lines, and the J1 panel said "None stored" (S3-22).
  TYPE-C-31-M-12.pdf has been in sources/ since 08:09, F-001 names it, and verify_part read it. bom.json J1 `datasheet` stayed null until the student pressed Get datasheet
  (bom-log:45, "by": "student", 11:06:53). J2, Y1 and Y2 are still unlinked, and J3 was linked only at 11:14 by the student (bom-log:46).
  For J3 the Pins tab also said "No datasheet linked" (S3-40, S3-41, C90). The step the system asked for (check J1/J3 "by eye") therefore required the student to find and link the files first (C81). New in S3: the Get datasheet button does link the stored copy at once.

Hand-off to Alti (Altium side, not judged here):
- The J1 locating holes are exported as plated `thru_hole` with no number. The datasheet shows them as plain ø0.60 holes, so check NPTH in the PcbLib.
- attach3d.txt raw rows: U1 and U3 `...|0.0|0.0|90.0|0.0|0.0|1`, J1 `...|0.0|0.0|180.0|0.0|0.0|0`, J2 `...|0.0|0.0|0.0|0.0|0.0|0` (last column 0 only for J1/J2, the two DFM-offset parts). altium-log counts 17 bodies and 17 models for 18 footprints.
- The U4 footprint is named L3.0-W2.5 while its STEP is L2.5-W3.0. Check the body orientation against the pads.
