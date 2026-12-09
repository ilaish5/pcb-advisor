## Video highlights
- S3-41-j1-dfm-3d-offset.jpg | The tool calls J1's reversed 3D body "a JLC placement point to check later".
- S3-20-j2-pads-zoom-9x4-10-11.png | microSD detect pads 10/11 sit where Molex p.2 puts them. Correct.
- S3-50-u1-footprint-ep49.jpg | STM32 UFQFPN48: 49 pads, 0.5 mm pitch, pinout matches the F411 datasheet.

# ALTI review, S3 (Library), project Final-E2E-4L-R3

Scope: what the system built in Altium: `C:\Users\Public\Documents\Altium\Final-E2E-4L-R3\Library\Final-E2E-4L-R3-Lib.{SchLib,PcbLib}`
(25 symbols, 20 footprints). I read them with `scripts/altium/dump.py` (read only) and compared them with the EasyEDA/KiCad sources in
`projects/Final-E2E-4L-R3/library/easyeda/` and the datasheet texts in `sources/`. Altium itself: `bridge.py status` only
(running, executor ok). The lock was taken and then released. The altium MCP tools (`get_footprint_primitives`, `get_screenshot`) were
not permitted in this session, so **I could not check any 3D view by eye**. Nothing was exported, because the shell could not write to RUN/alti.

## Findings
- [WRONG] J1 USB-C 3D body is reversed, but the tool reports it as a small offset to check later. Evidence: in the PcbLib footprint
  `USB-C_SMD-TYPE-C-31-M-12_1` the outline of the body runs from y -2.60 to +5.30 mm (centre +1.35). The signal pads are at y +2.47 and
  the receptacle mouth (front silk line) is at y -5.09. The source courtyard (`C165948/...kicad_mod:71-74`, KiCad y flipped) is
  -5.09 to +2.26. So the body is the courtyard turned 180°: it sticks out 2.8 mm behind the signal pads and stops 2.5 mm short of the mouth.
  The app shows this only as "3D body 1.48 mm off the pad centre... check in JLC's placement preview" (S3-41), and the student was told
  there was nothing to do now (C90). Why it matters: a wrong 3D model means wrong board-edge and overhang checks for the one connector that
  must sit at the edge, and possibly a wrong JLC CPL centroid. Generic cause, probably (not proven): the STEP that Altium uses is not
  oriented like the WRL that the KiCad `(rotate 0 0 180)` was written for. `partlib_convert.kicad_model` (lines 502-522) applies the
  WRL rotation to the STEP. The DFM check measures the offset but does not tell "offset" apart from "reversed".
- [WRONG] U6 USBLC6-2SC6 symbol: the pins are named only 1-6, the names are hidden, and all six are typed **Input**. Pin 2 (GND) and
  pin 5 (VBUS) should be Power, and I/O1/I/O2 should be Passive or I/O (SchLib dump, symbol `USBLC6-2SC6`). The datasheet was readable
  (`sources/USBLC6-2SC6.pdf.txt`), but the system kept the EasyEDA symbol as it was. Why it matters: in S4 the wiring depends on numbers
  without meaning. ERC cannot catch GND/VBUS wired to the wrong pin, and the typing is wrong. A plain pin swap on the USB ESD part is
  a classic board-killer.
- [FRICTION] J3 FTSH-105-01-L-DV-K symbol: pins 1-10 have no names (all Passive). This is acceptable for a header. But the student had
  to give the ARM 10-pin pinout in chat (C79), and the system did not offer to name the pins (VTref/SWDIO/SWCLK/SWO/nRESET/GND).
- [FRICTION] The Altium content contradicts the app's claim. The "What the tool does not do here" list says exposed-pad paste is not done
  (S3-52). But U1 pad 49 (5.5 x 5.5 mm) in the PcbLib has paste mode manual with expansion -0.533 mm, which gives one 4.43 mm aperture,
  about 65 % paste. That is a reasonable value, but the app tells the student the opposite and does not show it (S3-51, C92). No thermal
  vias in the EP. That is expected at library level, but it must not be lost in Layout (F-003).
- [COSMETIC] The names of the BME280 footprint `LGA-8_BME280_BL` and the U1 footprint say "BL" (bottom-left pin 1), but BME280 pad 1 is at
  top-right (+1.26, +0.98). The footprint is correct (see below); only the EasyEDA name is misleading. The BME280 silk lies only between
  the pad columns (x ±0.62 mm), so a pin-1 mark is not visible beside pad 1 (not verified by eye).

## Checked and correct (evidence)
- **Symbols ↔ footprints:** every one of the 25 symbols has a footprint, and in all 25 the pin numbers equal the pad names exactly
  (no extra and no missing pins, including J1 A/B pins + 4 shell pads, J2 1-11, and U1 1-49).
- **Courtyard:** present in all 20 footprints (Mech 15, 4 tracks). The system rebuilt it where the source was wrong. Example: the J3
  source courtyard is ±1.72 mm against pads that reach ±3.4 mm; the built one is ±3.65 mm. **3D:** a STEP body in 19/20 (all but the
  mounting hole).
- **U1 STM32F411CEU6, UFQFPN48:** 48 pads + EP 49, 0.5 mm pitch, pads 0.28 x 0.9 mm. Pad 1 is bottom-left with a silk mark beyond it
  (silk to y -4.5 mm), numbered counter-clockwise. Symbol pinout matches F411 UFQFPN48: 1 VBAT, 7 NRST, 8 VSSA, 9 VDDA, 22 VCAP1,
  23/35/47 VSS, 24/36/48 VDD, 44 BOOT0, 49 PAD (power). 3D rotation (KiCad 270 → Altium 90): the body is symmetric, so the side of the
  pin-1 chamfer is **unverified**.
- **J1 TYPE-C-31-M-12 (C165948):** 12 SMD signal pads at 0.5 mm pitch (A1B12, B8, A5, B7, A6, A7, B6, A8, B5, B4A9, A4B9, B1A12).
  Shell pads 1-4 are plated oval slots 0.8x1.5 / 0.8x1.2 mm (`partlib_convert.py:357` keeps `drill oval`). The two pegs are unplated
  0.6 mm. Only the 3D body is wrong (finding above).
- **J2 Molex 502570-0893 (C429846):** pads 1-8 at 1.1 mm pitch (0.8 x 1.5 mm). Four shell tabs, all named "9". Pad 10 is on the lower
  edge (-0.71, -7.24) and pad 11 on the right edge (6.56, -2.51). This matches the Molex p.2 "detect switch" (lower) and
  "detect lever, Vss" (right) as the student matched them by position (S3-48). Symbol: 9 EH, 10 DET-SW, 11 VSS. Correct.
- **J3 Samtec FTSH-105-01-L-DV-K (LCSC C5155080):** 10 pads, 1.27 mm pitch, rows 4.4 mm apart, pads 0.76 x 2.4 mm. Pad 1 is
  bottom-left with a dot; odd row 1-9, even row 2-10 (standard Samtec DV numbering). **Unverified:** the land pattern against Samtec's
  own drawing, and pin 1 against the -K key in the 3D (S3-36). The linked PDF has no footprint drawing (C84), so neither the system
  nor I could check it, and the system said so honestly (S3-30).
- **Y1 25 MHz 3225 (7V25080026):** 4 pads 1.4 x 1.2 mm at 2.2 x 1.7 mm, pin 1 bottom-left with a silk mark, symbol 1/3 OSC, 2/4 NC.
  Correct. **Y2 32.768 kHz (OSC-SMD 3.2x1.5):** 2 pads 0.85 x 1.7 mm, 2.3 mm apart. Plausible; I did not check it against the
  SC-32S land drawing.
- **U4 LSM6DSO LGA-14 2.5x3:** 0.5 mm pitch, pads 0.28 x 0.675 mm, pin 1 top-left, counter-clockwise (1-4 left, 5-7 bottom,
  8-11 right, 12-14 top), silk mark on the left. Pin names match the datasheet (1 SDO/SA0, 4 INT1, 5 VDDIO, 6/7 GND, 8 VDD, 12 CS,
  13 SCL, 14 SDA).
- **U5 BME280 LGA-8 2.5x2.5:** 0.65 mm pitch. The numbering runs **clockwise from top**, and that is correct: Bosch states "pin
  numbering... untypical clockwise direction when seen in top view" (`BME280.pdf.txt:2233`). Pin names 1 GND, 2 CSB, 3 SDI, 4 SCK,
  5 SDO, 6 VDDIO, 7 GND, 8 VDD. Correct.
- 3D bodies against pad centre: all footprints centred within 0.01 mm except J1.

## Not done / limits
- I did not look at any 3D view in Altium (MCP tools not permitted). The J1 finding is based on the body outline that Altium stored
  in the PcbLib, not on a picture. The U1 and J3 3D pin-1 orientation is open.
- No exports in RUN/alti (the shell could not write there).
