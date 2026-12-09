## Video highlights
- S1-21-correction-typed.jpg | Good catch: the student moves the microSD to its own SPI bus.
- S1-25-correction-done-diagram-error.jpg | The diagram edit failed, but the student confirms anyway and the SPI split never appears.
- S1-28-show-all-confirm-hover.jpg | Seven agent guesses confirmed unchanged in about 35 s, with no power budget.
- S1-34-idea-confirmed.jpg | Lecturer round 1: GATE FIX. Missing: power budget, IMU interrupt, SD card-detect, RTC backup.

# Lecturer verdict, S1 (Idea + requirements), round 1

Scope: only the student's decisions in the confirmed requirements (`projects/Final-E2E-4L-R3/idea.json`, version 2, confirmed 2026-12-08T00:24:10).
`sources/` is empty, so there are no datasheets in the project yet. Any figures below are rough engineering values from general knowledge and are marked as such. The student must confirm them in S2.

## What the student got right
- **MCU and clocks.** STM32F411CEU6 in UFQFPN48, a 25 MHz HSE and a 32.768 kHz LSE. This is a standard, well-proven setup for this MCU. 25 MHz reaches a 48 MHz USB clock at a 96 MHz system clock.
- **USB-C sink.** 5.1k on CC1 and CC2, ESD on D+/D-, USB 2.0 data only. This is correct and complete for a USB-C sink.
- **SPI split.** The student decided this unprompted (chat line 5): microSD alone on SPI2, flash and IMU sharing SPI1, with a sound reason (an SD card that misbehaves during init cannot disturb the flash or IMU). This is the best decision of the stage.
- **Programming.** ST-Link over the 2x5 1.27 mm Cortex SWD header, with BOOT0 + USB DFU as a fallback. This is sensible and costs nothing extra because the BOOT0 button is already in the brief.
- **Board.** An exact 50 x 50 mm size (the student fixed "about 50 x 50" to an exact value), USB-C on the left edge, 4x M3 3.2 mm holes at 3.5 mm inset. This is consistent and leaves the centre of the left edge free for the receptacle.
- **Assembly.** JLC PCB + SMT, top side only, Basic parts preferred. This is right for a student build of about 70 parts.
- **Leaving the IMU open.** Choosing between ICM-42688-P and LSM6DSO by JLC stock is an acceptable decision to defer to S2.

## Findings (student decisions)
- [WRONG] **The regulator rating has no power budget behind it.** The student confirmed "3.3V LDO ... at least 300 mA output (assumed)" (`idea.json` Regulator row, S1-30-confirmed-regulator.jpg) as the agent guessed it, without listing what draws current: the MCU at 96 MHz, flash program/erase, IMU, BME280, the microSD write peaks (the largest load), LEDs, and the SD hot-insertion surge. All of these figures are unverified until the S2 datasheets. The heat also matters: (5 V - 3.3 V) × I is about 0.3 W at roughly 180 mA, which is too much for a SOT-23-5 LDO on a small board. Without a budget, S2 can pick a regulator in a package that cannot shed that heat, and nothing later will catch it.
- [WRONG] **IMU interrupt line missing.** The SPI devices row covers bus and chip selects only. Neither IMU candidate is used properly without at least INT1 to a GPIO (data-ready or FIFO watermark). This uses an MCU pin, so it must be decided before pin allocation in S4.
- [WRONG] **microSD card-detect not decided.** There is no yes/no on the socket's card-detect switch (a GPIO, and it changes the socket part chosen in S2), and no bulk capacitor at the socket against the supply dip when a card is inserted. The Decoupling row covers only "the microSD socket supply".
- [FRICTION] **RTC backup not decided.** The student asked for an LSE "for the RTC" but never said what happens to VBAT. If VBAT is tied to 3.3 V with no battery, the RTC loses the time on every unplug. That may be acceptable, but it has to be a stated decision (VBAT to 3.3 V, or a coin cell or supercap), because it changes the BOM and the schematic.
- [FRICTION] **Guesses confirmed without review.** All 7 rows tagged "assumed" were confirmed unchanged within about 35 s (`idea.json` ts 00:22:58 to 00:23:32). Power input and USB data were confirmed 0.2 s apart; that gap may be an artifact of how the system writes timestamps (unverified). The confirmed text still says "(assumed)" in four rows (USB data, Regulator, I2C 4.7k, UI). As written, those requirements are not the student's own decisions. Displaying the leftover word is a system issue for the designer and engineer; leaving the content unreviewed is the student's.
- [FRICTION] **Diagram confirmed although it contradicts the text.** The student saw that the diagram edit failed (S1-25) and confirmed anyway. The confirmed diagram still shows three identical "SPI" links and a frame titled "~50 x 50 mm" (`idea.json` diagram.connectors conn_7, conn_8 and conn_9, and frames f_board), while the text says SPI1/SPI1/SPI2 and exactly 50 x 50. The failed edit itself is the engineer's finding.
- [COSMETIC] **No VBUS protection decided.** There is no polyfuse or TVS on VBUS. This is optional for a bus-powered student board, but worth one line in the requirements.
- [COSMETIC] **Surface finish left at HASL** (`project.json` board.board_finish). With a 0.5 mm-pitch QFN48 and an LGA IMU, ENIG is the safer choice at JLC. The Idea page does not show this setting, so it was not the student's choice. It is noted here for S2 and S7, not as a gate item.

Out of scope here (designer and engineer): the layer dropdown that did not take the value (C4), the `f_board not found` string (C14), the Save/Confirm instructions that contradicted each other (C11, C18), and the "6 vs 7 guesses" count (C17).

GATE: FIX
1. Edit the Regulator row: add a current budget per load (MCU, flash, IMU, BME280, microSD write peak, LEDs), set the required LDO output current with margin, and state that the LDO package must dissipate (5 V - 3.3 V) × that current on this board.
2. Add a requirement: IMU INT1 (and INT2 if the chosen part has one) to MCU GPIOs.
3. Add a requirement: microSD card-detect (yes or no, and to a GPIO if yes), plus a bulk capacitor at the socket supply for hot insertion.
4. Add a requirement for RTC backup: either VBAT tied to 3.3 V (no battery, time is lost on unplug) or a coin cell or supercap on VBAT.
5. Rewrite the four rows that still say "(assumed)" as your own decisions, and relabel the diagram's SPI links as SPI1 (flash, IMU) and SPI2 (microSD) with a "50 x 50 mm" frame title (in the diagram or through the chat).

## Round 2

Video highlight: S1-61-confirmed-v3-stop.jpg | Lecturer round 2: GATE PASS. All five fixes are in version 3.

I checked against `idea.json` (15 requirements, confirmed 2026-12-08T00:35:43, version 3) and S1-46, S1-54 and S1-61. The S1-55 and S1-59 diagram screenshots are not in `screens/` yet, so I checked the diagram labels in `idea.json` instead.

1. **Regulator: fixed.** The row now carries a load budget (MCU ~50, flash 25, IMU ~2, BME280 ~1, microSD peak 150, LEDs 10, total ~240 mA). It asks for at least 400 mA and requires SOT-223 or bigger, sized for 0.68 W. The budget is conservative: the 0.68 W is worked out at the full 400 mA, and at the real ~240 mA the LDO dissipates about 0.41 W. It stays within the 500 mA "Power input" row. The figures come from the student, not from datasheets (unverified until S2), but they err on the safe side.
2. **IMU interrupts: fixed.** INT1 and INT2 go to two GPIOs on separate EXTI lines. "Separate EXTI lines" is the right wording for STM32, because two pins with the same pin number cannot both have an interrupt.
3. **microSD: fixed.** Card-detect goes to a GPIO with a pull-up, and there is a 10 µF + 100 nF capacitor at the socket supply for hot insertion.
4. **RTC backup: fixed, and better than asked.** VBAT is tied to 3.3 V with 100 nF and no battery (the time loss is accepted), and the PC sets the RTC over USB CDC after each plug-in. The "Clocks vs RTC backup" conflict is still shown (S1-54, S1-61) even though the row now answers it. That is a system issue (C28) for the engineer and designer, not a student gap.
5. **"(assumed)" rows and diagram: fixed.** USB data (full-speed CDC device + DFU via BOOT0), I2C 4.7k, UI (green power LED + GPIO status LED) and Regulator no longer contain "(assumed)". The diagram links read "SPI1", "SPI1 + INT1/INT2" and "SPI2 + card detect", and the frame is titled "50 x 50 mm". The agent wrote and auto-accepted the four rewrites (C26); the student read them and they match what the student asked for.

Nothing broke: the description (goal) agrees with all 15 rows, the board size is still 50 x 50, the 4 layers are unchanged, and the pin count still fits UFQFPN48 (about 24 GPIOs needed).
To carry into S2 (not gate items): check the budget figures against the real datasheets, and the surface finish (`project.json` is still HASL, while ENIG is advisable for the 0.5 mm QFN and the LGA IMU).

GATE: PASS
