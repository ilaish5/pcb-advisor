## Video highlights
S3-12-j3-footprint.jpg | J3 footprint in the app: pin 1 square, marked, 1.27 mm pitch, matches the Altium library.
S3-08-library-built.jpg | Library built: 24 of 24 lines, and the PcbLib/SchLib really hold 24 symbols and 18 footprints.

# Alti S3 (Library) - read-only check of the built library in Altium
Checked with scripts\altium\dump.py on Final-E2E-4L-R2-Lib.SchLib and .PcbLib, the altium MCP read tools (list documents, get_footprint_primitives) and the app screenshots S3-*.jpg. The dumps are in `alti\s3-sch.json` and `alti\s3-pcb.json`. The lock was taken and released. Nothing was modified. The 3D views and the Altium-side images were not captured: the library documents are not open in Altium and the preview scripts only render SchDoc and PcbDoc.

## Verified OK
- Counts: 24 symbols and 18 footprints (17 parts plus MECH_HOLE_3p2). Every symbol has a footprint link, and for J1, J3, U5 and U1 pin numbers equal pad names exactly (no missing pins or pads).
- J3 (20021121-00010C4LF): 10 pins, 1..10 odd on the bottom, even on top. Pads 29.9x94.5 mil at 50 mil (1.27 mm) pitch in two rows, pin 1 marked with an arc, 3D body present (HDR-...step, 185 mil high).
- U-BME280: pins 1 GND, 2 CSB, 3 SDI, 4 SCK, 5 SDO, 6 VDDIO, 7 GND, 8 VDD. The pad pitch is 0.65 mm and the pad names match. Pin 1 mark and 3D body are present. The pin order matches my recollection of the datasheet, but I did not open the datasheet to confirm it (unverified).
- U1 STM32F411CEU6: 49 pins, pad names 1..48 plus EP 49. The pin names agree with the UFQFPN48 pinout I know (VBAT 1, NRST 7, VSSA 8, VDDA 9, VCAP1 22, VSS 23/35/47, VDD 24/36/48, BOOT0 44). Pad pitch is 0.5 mm, 35.4x11 mil pads, EP 216.5 mil with paste reduced to 65 % (-20.98 mil). Pad numbering runs counter-clockwise, and the 3D body is rotated 90 degrees.
- J1 USB-C (TYPE-C-31-M-12): 16 pins, A/B signal pads in the standard 16-pin order. The A1B12/B1A12 and A4B9/B4A9 power pads are 23.6 mil wide, the signal pads 11.8 mil. The 4 shell legs are plated slots, the 2 locating holes are unplated. The 3D body is embedded (3.25 mm high, -33 mil standoff, rotated 180).
- Course of action in Altium: the Final-E2E-4L-R2-Lib.LibPkg is open and unmodified.

## Findings
- [WRONG] STM32 exposed pad pin is named "PAD", not VSS/GND: SchLib STM32F411CEU6 pin 49 name PAD, type Power, while pins 23/35/47 are named VSS. A net-name based ERC/netlist or a student tying VSS pins to GND leaves the EP floating unless the schematic builder ties pin 49 explicitly. Check stage 4 that U1 pin 49 is on GND. Generic cause: EasyEDA symbol names are taken as they are, with no normalisation of EP to the ground pin.
- [FRICTION] J3 symbol has numbers only (pin names "1".."10"): SchLib 20021121-00010C4LF, pins named "1".."10", all Passive, no SWDIO/SWCLK/GND labels. The student cannot read the SWD signals on the sheet, and the app itself says the datasheet names no signals (C75, C79). Generic cause: for connectors the symbol is drawn from the pin numbers only. Suggest adding the net-role names after the pins are confirmed.
- [FRICTION] The STM32 symbol is partly grouped oddly and has an off-grid pin: NRST pin 7 at x=-750 while the other left pins sit at x=-700, and PB0..PB15, VDD and VSS are interleaved on one side. It works, but it is hard to read and the pin does not land on the 100 mil grid. All 40 GPIO pins are electrical type Passive, so ERC cannot catch a GPIO wired to a power net.
- [COSMETIC] The R0402/C0402/C0603/C0805 footprints have no Top Overlay outline at all (layers 69/71 only). The footprints are fine for assembly, but check_silkscreen and a student's silkscreen view will show empty parts. The LED and the other parts do have an outline.
- [COSMETIC] The library contains an extra footprint MECH_HOLE_3p2 with no symbol (it comes from TF-015 or a mounting hole). It is harmless, but the "24 symbols / 18 footprints" are not 1:1.
- [FRICTION] Unverified claim: the banner says "IntLib installed in Altium", and the IntLib file exists (Project Outputs...\Final-E2E-4L-R2-Lib.IntLib), but I did not check the Altium installed-libraries list. The J1 and J3 pin checks in the app are the student's, so the 3D alignment of the USB-C and UFQFPN bodies (rotation 180 / 90) is not checked visually here and should be viewed in the 3D tab at stage 5.
