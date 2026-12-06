# Lecturer review – S4 (Schematic)

## Video highlights

S4-19-flash-wp-hold-zoom | Student checks flash IO2/IO3 tied to 3V3: correct for the -IQ part (QE=1)
S4-35-confirm-u5-p38 | Student matches BME280 pins to datasheet p.38 one by one: good diligence
S4-41-main-not-drawn-warning | Student catches the Main sheet missing behind a green "drawn" banner
S4-50-final-sheet03 | Stops before Layout: U1-U4, J3 pins and SW1/SW2 pairs still unconfirmed

Verdict line, round 1: the circuit choices are sound; the verification is unfinished, so the gate is FIX before Layout.

## Findings

Scope: the student's design decisions and verification only. These are system issues, mentioned only as context: Y2 drawn as a resistor (C101), the false U6 conflict (C106), "Accepted risk" shown after a datasheet match (C109), the Main sheet not drawn under a green banner (C112), and F-004 asking for Alt+Click in Altium (C118). They belong to the engineer, designer and Alti.
Source of the checks below: `projects/Final-E2E-4L-R2/netlist/{Main,02,03}.json` and the datasheets in `sources/`.

### Crystal load caps: correct
- Y1, 25 MHz, CL 12 pF (X322525MOB4SI): C18/C19 are 18 pF. 18/2 + 3..5 pF stray gives 12..14 pF. OK, at the low end, which is the right side for STM32 HSE start-up.
- Y2, 32.768 kHz, 7 pF: C20/C21 are 6.8 pF, giving 6.4..8.4 pF. OK, and a 7 pF LSE crystal is the right family for the F411's low-drive LSE.
- The student's own caveat is right. In `sources/SC-32S32.768kHz20PPM7pF.pdf.txt` the "Load Capacitance CL" row has no readable value (lines 18-19), so 7 pF rests on the part name and the JLC listing (C53). Acceptable, and correctly recorded as conditional.
- [FRICTION] The student did not ask for Y2's symbol to be fixed. It is drawn as a resistor (S4-22). The netlist (Y2 1=LSE_IN, 2=LSE_OUT) is electrically right, but a lecturer would reject a crystal drawn as a resistor in the submitted schematic. The fix is the tool's; asking for it is the student's.

### BME280: correct
- CSB=+3V3 selects I2C. SDO=GND gives address 0x76. VDD and VDDIO are on +3V3 with C6/C25 100 nF. R3/R4 are 4.7k pull-ups on I2C1 (PB6/PB7). The student verified the pins against datasheet p.38 (S4-35). Good work.

### Flash /WP and /HOLD: correct, and the student's open assumption is confirmed
- W25Q128JVSIQ.pdf lines 891-893: "QE bit is set to a 1 (factory fixed default for part numbers with ordering options 'IQ /IN' & 'JQ')". On this part, pins 3 and 7 are IO2/IO3 and /WP and /HOLD are disabled.
- Tying IO2/IO3 to +3V3 with standard SPI only is therefore safe. The F411 has no QSPI, so nothing is lost. The student logged the QE assumption as unchecked (15:22 row), which was honest. The datasheet now confirms it.
- Style note, not an error: 10k pull-ups instead of a hard tie would protect against a stray quad command. R8 CS pull-up and C7 are good.

### Decoupling: correct
- U1: C1-C4 100 nF on the four supply pins (VBAT 1, VDD 24/36/48) plus C13 4.7 µF bulk. VDDA has C11 1 µF and C22 10 nF. VCAP1 has C12 4.7 µF (X5R, low ESR).
- LDO (AP2112K): C15 4.7 µF and C16 1 µF on +5V, C17 22 µF and C9 100 nF on +3V3. The input/output values meet the datasheet minimum of 1 µF.
- VBUS capacitance is 5.7 µF, below the USB limit of 10 µF.
- Every IC has its own 100 nF. The microSD has C8 and C14 4.7 µF.

### USB: correct
- J1 has CC1/CC2 with R1/R2 5.1k to GND, so it is a proper UFP. DP1/DP2 and DN1/DN2 are joined. SBU is NC. The shield is on GND.
- U3 USBLC6-2SC6 is in flow-through use (pin 1 to 6 on D+, pin 3 to 4 on D-, pin 5 on VBUS). Its datasheet labels pins I/O1/I/O1 and I/O2/I/O2 (lines 57-59), so the data path through the part is intended.
- The 5 ERC warnings ("no driving source" on USB_* and BOOT0) are normal for passive and IO-only nets. The student was right to treat them as harmless (C117).
- PA9 (VBUS sense) is NC. That is fine for a bus-powered device if firmware disables VBUS sensing (STM32F411 datasheet line 6073). The student should know this when writing firmware.

### BOOT0 and reset: correct, with one open question
- BOOT0 has R7 10k to GND and SW2 to +3V3. BOOT1/PB2 has R11 10k to GND. BOOT0=1 with BOOT1=0 selects System memory, which is the DFU path the requirements ask for (idea.json: "Firmware goes in over USB DFU (BOOT0 button)").
- NRST has C10 100 nF to GND, SW1 to GND and J3 pin 10. This is standard.
- The agent's question "does DFU also need a pull-up on PA10" was left open. PA10 is NC. Unverified here: no bootloader document (AN2606) is in Sources. DFU is a stated requirement, so this should be closed before the PCB is ordered. It does not block Layout.

### SWD order: correct
- J3: 1 +3V3, 2 SWDIO, 3 GND, 4 SWCLK, 5 GND, 6 SWO, 7 and 8 NC, 9 GND, 10 NRST. This matches the ARM Cortex Debug 10-pin pinout. SWO is on PB3, the correct pin.
- The student checked it from their own knowledge, because the header drawing only numbers pins. That is acceptable for a standard pinout, but F-002 is still open on the page.

### Open findings and unconfirmed pins: not finished
- [WRONG, risk] SW1/SW2 internal pin pairs are unverified. The netlist assumes 1+2 are one side and 3+4 are the other (SW1: 1,2=NRST and 3,4=GND; SW2: 1,2=+3V3 and 3,4=BOOT0). There is no TS-1187A datasheet in `sources/`, and the EasyEDA symbol pins carry no pairing. If the real pairs are 1+3 and 2+4, NRST is hard-shorted to GND (the MCU never runs) and BOOT0 to +3V3. This is the one open item that can make the board dead. The student listed it as not checked (15:12 row) but did not resolve it.
- D1/D2 polarity is unverified (F-002). A reversed LED only means a dark LED, but it is cheap to check now.
- [WRONG, process] U1-U4 and J3 pins are still unconfirmed, and U1 (49 pins, pins_source "agent") is the most important part on the board. Against the datasheets I see no error: the UFQFPN48 order, AP2112K pins 1-5, USBLC6 and LSM6DSO pins 1-14 all match. LSM6DSO SDx/SCx go to GND and OCS_Aux/SDO_Aux are NC, as the datasheet allows (lines 227-248). But this is my check, not the student's. The assignment requires the student to confirm their own pins. U5 and U6 were done properly.
- F-004 (cross-sheet nets): the ERC shows BOOT0 with pins from Main and 03 joined, so global net labels do work in this project. The other 10 nets are not proven. The student cannot Alt+Click in Altium from the browser, so this is a note for the orchestrator and Alti, not a student FIX point.
- F-003 is a stale agent message; closing it is housekeeping.
- Not my finding, but worth noting: the microSD DAT1/DAT2 (pins 1 and 8) are NC. SD SPI mode usually pulls them up. Unverified against an SD spec here, and the TF-015 drawing says nothing about it.

## GATE: FIX

1. Close F-002 for SW1/SW2 and D1/D2. Open the TS-1187A-B-A-B datasheet from its BOM link (C318884) and confirm which pins are joined inside the switch. The evidence I accept is the page number plus "1-2 / 3-4 common" (or a corrected netlist). Do the same for the KT-0603R cathode mark.
2. Confirm the pins of U1-U4 and J3 in the BOM pin dialog against their datasheet pages, at least U1's power, OSC, NRST, BOOT0, PA11/PA12 and PA13/PA14/PB3 rows. Only the five parts left unconfirmed in S4-50 need to be done.
3. Ask the agent to redraw Y2 with a crystal symbol (S4-22), so the submitted schematic shows the parts correctly.
