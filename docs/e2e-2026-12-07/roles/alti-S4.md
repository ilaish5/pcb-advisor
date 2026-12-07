## Video highlights
S4-07-offline-details-overlap.jpg | Altium ERC: 0 errors, 5 warnings, all on passive USB and BOOT0 nets.
S4-08-main-sheet-tab.jpg | The MCU sheet in Altium: the exposed pad (pin 49) is tied to GND, as the library check asked.
S4-09-f004-details.jpg | The Altium ERC already proves BOOT0 joins across sheets 03 and Main.

# Alti S4 (Schematic) - read-only check of the drawn SchDocs in Altium
Checked: Altium MCP (list_open_documents, get_erc_violations compile=false = last compile, check_schematic, check_hierarchy, render_sheet), scripts\altium\dump.py, bridge.py status, and the project netlists. Images: `alti\S4-Main.png`, `S4-02-sensors.png`, `S4-03-clocks.png` (from the SchDoc files, not live Altium) and the SVGs `alti\s4-*.svg`. The lock was taken and released. Nothing was modified.
Not done (unverified): no live Altium window screenshot and no fresh compile. The name-only screenshot target was refused because several documents are called Main.SchDoc. The ERC is the last compile on disk, the same as the student's 5 warnings.

## Verified OK
- ERC: 0 fatal, 0 errors, 5 warnings "no driving source": BOOT0, USB_CON_DM, USB_CON_DP, USB_DM, USB_DP. All are nets of passive pins, so they are expected. The sheet-entry and port check is clean (the project has no sheet symbols).
- Cross-sheet joins (F-004): the sheets join by global net labels. The ERC lists BOOT0 with R7 and SW2 (sheet 03) together with U1-44 (Main), and USB_DM with U1-32 and U3-4 together, so the join works in the compile. The same label names are on both sides in the renders for HSE_IN/OUT, LSE_IN/OUT, NRST, SWDIO/SWCLK/SWO, LED_STATUS, SPI1_*, IMU_CS, FLASH_CS, I2C1_*, SD_*.
- U1 STM32F411: VDD 24/36/48 and VBAT/VDDA on +3V3, VSS 23/35/47 and VSSA on GND, **pin 49 PAD on GND** (the S3 concern is closed), VCAP1 to C12 4.7uF, NRST to SW1 and C10 100nF, BOOT0 to R7 10k to GND and SW2 to +3V3, BOOT1 (PB2) to R11 10k to GND. Unused pins carry NoERC crosses.
- USB: J1 CC1/CC2 to R1/R2 5.1k to GND, D+/D- (A6/B6, A7/B7) joined, VBUS +5V, shell EH to GND. U3 USBLC6: pin 5 +5V, pin 2 GND, 1/6 DP, 3/4 DM, wired between J1 and PA11/PA12 (U1 pins 32/33). The ESD part sits between the connector and the MCU as it should.
- Power: AP2112K pin 1 and EN to +5V, GND, VOUT to +3V3 with 4.7uF/1uF in and 22uF out. Decoupling: 5 caps on VDD plus 4.7uF bulk, 1uF and 10nF on VDDA.
- Crystals: Y1 pins 1/3 to HSE_IN/OUT with C18/C19 18pF to GND, pins 2/4 GND. Y2 on LSE_IN/OUT with C20/C21 6.8pF to GND.
- Sensors and storage: LSM6DSO in 4-wire SPI (SDO to MISO, CS with 10k pull-up, SDX/SCX GND, AUX pins NoERC). BME280 in I2C (CSB +3V3, SDO GND = 0x76, 4.7k pull-ups). W25Q128 with WP and HOLD on +3V3 and a CS pull-up. microSD: DAT0 MISO, CD/DAT3 CS (pull-up), CMD MOSI, CLK on SD_SCK, DAT1/DAT2/CD marked NC.
- J3: pins 2 SWDIO, 4 SWCLK, 6 SWO, 10 NRST, 1 +3V3, 3/5/9 GND, 7/8 NC. This is the standard Cortex Debug 1.27 mm order, and the app now names the signals.
- The LEDs: +3V3 through 680R to D1 to GND, PB10 through R6 680R to D2 to GND.

## Findings
- [COSMETIC] Net labels sit short of the wire end: check_schematic reports 5 `label_not_at_end` (Main SPI1_MOSI/MISO, 02 SPI1_MOSI/SCK/MOSI, 250-300 mil short of the free end). The nets still join. Generic cause: the drawer places the label at a fixed offset, not at the free end. The app's offline check shows the same ("6 drafting findings", S4-07), but the student cannot fix them.
- [COSMETIC] Main: port text 'GND' overlaps the net label USB_CON_DM near J1 (check_schematic text_overlap at 4200, 8845 mil). On J1 the pin names and pin numbers overlap each other (A1B12, B4A9, ...) in the render, so the connector is hard to read. Cause: the symbol's name/number placement for the 16-pin USB-C, together with labels placed on the pin ends.
- [FRICTION] Decoupling caps are drawn as free-standing cells (Main C1-C4, C13, C11, C22 and the 02 sheet caps), each with +3V3 and GND ports, far from the part they serve. Electrically fine and the ERC passes, but a student cannot see which cap belongs to which VDD pin. The pin_tap check does not flag this. Suggest placing each cap next to its pin.
- [FRICTION] F-004 "check the join across sheets" stays Open and needs an Alt+Click, although the compile already proves it (BOOT0 and USB_DM nets span sheets, 0 hierarchy issues). Generic cause: the app does not use the ERC net membership for the join check (C93).
- [FRICTION] The ERC warnings are shown without an "expected for passive nets" note (C92). Cause: the ERC list is passed through without classification. The 5 warnings are legitimate, and they would hide a real one.
- [COSMETIC] There is no sheet symbol or port: "Main" holds the MCU, USB and power and is a flat peer of sheets 02 and 03, joined only by net labels. This works in Altium (Automatic mode) but it is not the usual top-sheet layout, and the name "Main" suggests a block diagram. Sheets 02 and Main are on A3 (the app warns about it).
- [COSMETIC] microSD DAT1/DAT2 are NC with no pull-up. This is acceptable in SPI mode, but a pull-up on them is common practice. Unverified against the TF-01A datasheet.
