# Notes

Yours. Nothing derives from this file and nothing overwrites it.

## Decision Log

| Date | Decision | Who | Why | Source |
|---|---|---|---|---|
| 2026-11-27 | Add 10k pull-up (R15) on PA10 (USART1_RX) to +3V3; log USB DFU bootloader risks | advisor (student delegated) | AN2606 leaves PA10 floating in STM32F411 bootloader (Table 67) and warns floating RX can mis-trigger USART1 during DFU detection; 25 MHz HSE also has tighter HSI auto-detect margin than 8 MHz; ST-Link SWD remains primary | AN2606.pdf p.40, p.147, p.149; STM32F411CEU6.pdf p.77 |

## Firmware Bring-Up

1. **Pre-bus GPIO init:** Drive `IMU_CS` (`PA4`, no external pull-up) and `FLASH_CS` (`PB1`, `R14` 10k to `+3V3`) high before configuring or clocking `SPI1`.
2. **Disable IMU I2C/I3C before any flash access:** Talk to `U2` (`LSM6DSO`) first on `SPI1` and write `I2C_disable = 1` in `CTRL4_C` (`13h`) (`LSM6DSOTR.pdf` p. 17, p. 53) and `I3C_disable = 1` in `CTRL9_XL` (`18h`) (`LSM6DSOTR.pdf` p. 59) before the first `U4` (`W25Q128`) access.
3. **microSD card detect (`PB12` / `SD_CD`):** No external pull-up is on `SD_CD`; configure `PB12` with the STM32 internal pull-up enabled.
4. **Clocks, USB & unused pins:** Set LSE to high-drive mode for `Y2` (6 pF), disable USB VBUS sensing (`PA9` is `SDIO_D2`), and set unused MCU pins to analog or pull (`STM32F411CEU6.pdf` p. 77).
5. **Flash first over SWD (ST-Link, J3).** USB DFU is a backup only (AN2606 risks in the Decision Log).
6. **Tunable load caps:** If HSE (Y1) or LSE (Y2) frequency is off or start-up is marginal, tune the load caps (C15/C16 for Y1, C17/C18 for Y2) after measuring.
7. **RTC calibration:** Measure the LSE frequency and apply the RTC smooth calibration in firmware.

## Open Risks (2026-11-27)

- Altium DRC: 424 violations (252 mask sliver, 160 silk-to-mask, 7 board clearance, 4 J1 annular ring, 1 silk-to-silk). Fix before ordering.
- Decap/crystal distance (board check): C10 15.7 mm from U1-22, Y1 8.1 mm, C13 4.9 mm. Move closer.
- USB D+/D-: routed uncoupled at 0.203 mm, no 90 ohm diff-pair rule (USB FS, 12 Mbit/s, usually tolerant).
- U1 pins not checked against the datasheet (DFM > Unverified parts).
- Before ordering, confirm pinout/polarity: J1, J2, J3, Y1, Y2, D3, D4.
- Unverified: SD card hot-insert behaviour, LSM6DSO max current, PA9 as SDIO D2 (no VBUS sense).
- No coin cell: RTC time lost on unplug; records "time not set" until the PC sets it.
- VCAP1 path is 17.4 mm with 2 vias. At first power-up, measure VCAP1 (about 1.2 V) and its ripple.
- +3V3 tracks are only 0.127 mm wide.
- Y1 and Y2 have signals routed under them. Test HSE start-up and frequency, USB enumeration, and LSE start-up in high-drive mode.
- Inner GND and +3V3 pours are about 0.16 mm from the M3 holes (H1-H4).
- Vias are NOT tented in the board file.
- J3 pads are 0.30 mm from the board edge.

## JLC Order Note

- 4 layers, 1.6 mm, 1 oz outer / 0.5 oz inner, HASL, green mask, 5 boards, top-side assembly.
- Layer stack (planned): L1 signal, L2 GND plane, L3 +3V3 plane, L4 signal. Check it in Design > Layer Stack Manager.
- **The layer stack in the board file is the Altium default, NOT a JLC stack-up. On the JLC order page you MUST select JLC04161H-7628.**
- Stack-up options for reference: 4-layer 1.6 mm options: JLC04161H-7628 / -2116 / -3313 / -1080; the impedance calculator's first proposal is the cheapest and fastest (shared/reference/jlc/pcb-capabilities.en.md, Impedance control and stack-ups). Confirm the code on the order page.
- Tent vias (all vias 0.3048 mm hole, within JLC's 0.4 mm tented limit).
- Files: exports/Final-E2E-4L_gerbers.zip, _BOM_jlc.csv, _cpl.csv. Run lineage.py before upload.
