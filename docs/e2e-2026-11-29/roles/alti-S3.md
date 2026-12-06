## Video highlights
S3-14-library-built-24 | "24 of 24 built", yet two connectors' 3D bodies are millimetres off.
S3-19-j1-footprint | J1 pads match the datasheet; its 3D body sits 2.45 mm away.
S3-21-j1-details-panel | The warning blames placement point; the library 3D body itself is misplaced.

## Alti review, S3 (Library)

Method: the built `Final-E2E-4L-R2-Lib.SchLib` and `.PcbLib` read from disk with the system's own readers (`alti/read_libs.py`, `alti/slots.py`), STEP geometry with `partlib_land.step_points` (`alti/bodies.py`, `alti/legs.py`). Run from the repo root. No document opened or changed in Altium, nothing visually checked in Altium 3D, IntLib contents not read. `bridge.py status` (read only) ran once before I took the lock.

### Findings

- [WRONG] J2 (TF-015) 3D body is about 5.6 mm out of place: PcbLib footprint `TF-SMD_TF-015`, saved body outline x -7.05..8.95, y -4.0..11.25 mm. The STEP's two locating pegs are at (+-4.0, 0); the footprint's two NPTH holes (they match the datasheet, 1.0 mm, 8.0 mm apart) are at (3.1, -5.5) and (-4.9, -5.5). The model needs dx -0.9, dy -5.5 mm; `library/build/altium/attach3d.txt` applies 0, 0. Why it matters: card slot position, board-edge placement and 3D clearance would all be wrong.
- [WRONG] J1 (TYPE-C-31-M-12) 3D body is 2.45 mm out of place: footprint `USB-C_SMD-TYPE-C-31-M-12_1`, body outline y -2.6..5.3 mm while its own silk reaches y -5.09. With the applied 180 deg turn, the STEP's shield legs fall at y +4.17 / 0.0 and its pegs at +3.65; the slots are at +1.71 / -2.47 and the holes at +1.21. Needs dy -2.45 mm. A student placing the USB mouth at the board edge by the 3D model would place the connector wrong.
  - Generic cause: the STEP's own origin is taken as the footprint origin (the converted `.kicad_mod` says offset 0 0 0, and `attach3d.txt` passes 0, 0). Nothing matches legs or pegs to holes. The other 15 bodies have centred outlines of the expected size.
- [WRONG] The system saw the symptom and described it wrongly: "3D model's body is off the pad centre by 1.48 / 3.81 mm; the placement point can be wrong, check it in JLC's placement preview" (`manifest.json` J1, J2). The defect is the model position inside the library, and JLC's preview is not the place to fix it. The numbers are not the error either (2.45 and about 5.6 mm): a connector body is naturally off its pad centre. Both lines are still "Built" with a green 3D icon (S3-14, S3-21).
- [WRONG] U3 symbol `USBLC6-2SC6` has no pin names (1..6 only) and all six pins are electrical type Input, including pin 2 (GND) and pin 5 (VBUS). The stored datasheet gives I/O1, GND, I/O2, I/O2, VBUS, I/O1. A student cannot wire it by reading the symbol, and ERC gets wrong pin types. Cause: the downloaded `easyeda/C7519/lib.kicad_sym` already has names 1..6 and type input; it is taken as is, with no pin-name check against the datasheet.
- [COSMETIC] U6 pin 1 is literally named `~{CS}` in the built SchLib: KiCad overbar markup carried through (`lib.kicad_sym` -> `symbols_spec.txt`), which Altium will print as written instead of an overlined CS. Cause: pin names are not converted to Altium's notation.
- [COSMETIC] J1 shield slots differ from the maker's recommended layout (`sources/TYPE-C-31-M-12.pdf`, my reading of the drawing): built 0.8 x 1.5 and 0.8 x 1.2 mm in 1.2 mm wide pads, drawing about 0.6 x 1.7 and 0.6 x 1.4 mm in 0.9 mm pads. The STEP legs (0.3 x 1.05 and 0.3 x 0.8) fit, so it should assemble; the system does not say the land pattern differs.
- [COSMETIC] Symbol parameters are only MPN, Manufacturer, LCSC, Description, Comment: no datasheet link, package, voltage or tolerance. Comment is the value for passives but the MPN for Y1, Y2 and D1, so the schematic will not show 25 MHz, 32.768 kHz or red.

### Checked and correct

- 24 symbols; every symbol links to a footprint that exists. 18 footprints = 17 part footprints (each with one 3D body) + `MECH_HOLE_3p2` (3.2 mm non-plated hole, no body expected).
- J1: all 16 symbol pin numbers, including A1B12 and B4A9, have identically named pads; names match the datasheet pin table. Four plated slots are real slots in the PcbLib; two 0.6 mm locating holes are non-plated.
- J2: pins 1..8 names and order, CD pad position, pitch and locating holes match the datasheet.
- Pin number/name maps match the stored datasheets: U1 pins 1..48 (UFQFPN48 pinout figure, p.34), U2 (SOT25 column), U4 (Table 1), U5 (Table 35), U6 (section 3.3, SOIC 208-mil). U4 footprint numbering is correct, and its body is 3.0 x 2.5 like the pads (the swapped STEP file name is harmless).
- U1 exposed pad 5.5 x 5.5 mm with manual paste opening of about 65 % in the PcbLib, as claimed.
- J3: ten 0.76 x 2.4 mm pads, 6.3 mm span, 1.27 pitch, pin 1 and 2 positions match the recommended layout in its drawing; no post holes, correct for the no-post order code.
- SchLib has no hidden pins (`hide.txt` hides pin names only, on passives, crystals, D1, SW1 and U3); SW1 pins 1-2 and 3-4 are marked joined.
- Passive value labels agree with the MPN codes (my reading of the codes, not datasheets).

### Unverified

- D1 polarity (pin 1 = A, pin 2 = K in the library), SW1 internal pairing, passive/LED/crystal land patterns: no datasheet comparison made (none stored for D1, SW1 and the passives).
- Pin-1 rotation of the 3D bodies on symmetric-outline parts (ICs, LED).
- U1 pad 49 is named `PAD` in the symbol; the pinout figure I read does not mention the exposed pad, so what it must connect to was not checked (check at S4).
