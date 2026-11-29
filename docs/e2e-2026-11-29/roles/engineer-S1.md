## Video highlights
- S1-12-draft-ready | One message became 13 requirements and a block diagram in about 35 s.
- S1-15-divider-dragged | Board size reads 50 x 50 "from the idea text": it was the agent's guess.
- S1-23-accept-all-7-left | "Accept all" leaves 7 assumed rows and gives no reason.
- S1-34-idea-confirmed | The confirmed idea covers every part asked for; some guesses are now marked as decided.

# Engineer review, S1 (idea and requirements)

Scope: what the system wrote and claimed on the Idea page and in chat, and the project data behind it. Not the student's choices.
Files: `projects/Final-E2E-4L-R2/idea.json` (read 07:58), `project.json`, `chats/2026-11-29-0742.jsonl` (cited below as chat:N, the line number),
`turns-log.jsonl`, the product code where a cause is named.

## Verdict
The system did what the student asked. Every part and interface in the student's message (chat:1) is in the 13 confirmed
requirements (idea.json:5-113): 4 layers Top/GND/PWR/Bottom, about 70 parts, STM32F411CEU6 UFQFPN48, 25 MHz HSE + 32.768 kHz LSE,
USB-C 2.0 + ESD + 5.1k on CC1/CC2, 3.3 V LDO from VBUS, W25Q128, SPI IMU, BME280 on I2C, microSD on SPI, 2x5 1.27 mm SWD, 2 LEDs,
RESET and BOOT0. It applied all three of the student's answers (chat:3 -> chat:4). It fixed the "or LSM6DSO" left in the description when asked (chat:5-6, S1-35).
Copper layers 4 agrees between the page and project.json.
Facts checked and correct: USB FS on PA11/PA12 (F411 OTG_FS), W25Q128 = 128 Mbit = 16 MB, F411 ROM bootloader with USB DFU
(ST AN2606, also the skill's table `mcu-bootloaders.json` row STM32F411), 3.2 mm hole for M3, 2x5 1.27 mm = Cortex Debug header.
Most of the agent's guesses are marked "(assumed)", but not all of them (see findings). No BLOCKER.

## Findings
- [WRONG] An assumed board size was labelled as read from the idea: S1-15-divider-dragged shows Board size 50 x 50 mm "from the idea text". At that point the
  description had no size, and the Board row next to it said "(size and holes assumed)". The size was the agent's own guess, but the
  label reads like the student's input. The student agreed later (chat:3), so the stored 50 x 50 is now right (idea.json:638 "source": "text").
  In a project where the student does not answer, the label would be wrong.
  Cause (verified): `store.board_from_text` (scripts/store.py:2624-2638) reads the size from the whole idea, including proposed and assumed
  rows, and ui/js/views/idea.js:261 shows "from the idea text" without checking the assumed flag.
- [WRONG] An agent guess was confirmed with no assumed mark (mounting-hole inset): in chat the agent said the 3.5 mm inset "is my assumption" (chat:4).
  The page shows "Mounting holes 3.2 mm (BL BR TL TR, 3.5 mm in)" with only a "proposed" tag and no "(assumed)" (S1-32).
  Save confirmed it with no click on that item (S1-33). The record is idea.json:620-623 h1, "by": "agent", "status": "confirmed", and it has no
  assumed field. An assumed requirement row needs its own click, but an assumed constraint does not, so later stages see the
  inset as decided. The value itself is reasonable.
- [WRONG] Some agent design choices are shown as decided: these were not in the student's message and are not marked "(assumed)":
  ESD on VBUS ("ESD protection on USB D+/D- and VBUS", idea.json:23-29), and the Cortex Debug pinout (Flashing and debug, idea.json:56-62).
  The ESD scope also disagrees with the description, which says ESD "sits on the data lines" (idea.json:2). So two texts of one
  confirmed spec differ, and the BOM stage may pick a 2-line TVS only. The system's own turn log also flags these turns as
  `"numbers": true, "sourced": false` (turns-log.jsonl lines 1-2).
- [WRONG] Decoupling was narrowed from "the datasheets" to the MCU: the student asked for "decoupling caps as the datasheets say" (chat:1, every part).
  The only decoupling requirement is in the MCU row, "decoupling caps as the datasheet specifies" (idea.json:40-46). No requirement
  covers decoupling for the IMU, BME280, W25Q128 or microSD, or the LDO's input and output caps.
- [WRONG] The DFU claim cites a source but leaves out a boot condition (unverified against the PDF): chat:2 says the F411 loads firmware over USB DFU
  "(BOOT0 held high)", citing ST AN2606. The "Flashing and debug" requirement says "via BOOT0 button" only (idea.json:56-62). On the
  STM32F4, booting into system memory also needs BOOT1 = PB2 low at reset; this is from my reading of the F4 boot-mode table, and I did not
  re-open the PDF. The product already knows this: scripts/boot_straps.py:3,18-19 checks PB2 at the schematic stage. So the risk is lower,
  but a cited claim at S1 is incomplete. Cause: `mcu-bootloaders.json` stores only "usb_dfu_rom: yes" per family, with no boot-pin conditions.
- [WRONG] The block diagram places the host PC on the board: in the idea.json diagram, frame "f_board" (idea.json:603), titled
  "Custom 4-Layer PCB (USB sensor hub)", spans x 56-1718, y 56-544. The block "USB host (PC)" (idea.json:214, at x 80, y 80) sits inside it,
  as S1-12 shows. The PC is off-board, so the diagram is technically wrong about what is on the PCB. Cause: unverified. The agent drew the
  frame around every block.
- [FRICTION] "Accept all" skips assumed rows and does not say so: the button tooltip says "Agree to everything the agent proposed"
  (ui/js/views/idea.js:281), but `store.accept_all_proposed` leaves every assumed row proposed (scripts/store.py:2326). Clicking it took
  11 rows to 7 (S1-23). A second click changed nothing and showed no message (S1-24). The student then needed 7 single clicks. The student had already
  written "The other assumptions look OK to me" (chat:3), and the agent did not act on it. A gate on assumptions is right, but the
  button's text and the silence are wrong for that design.
- [FRICTION] Confirmed rows still say "(assumed)": after Save and Confirm, rows such as "BME280 on I2C, 4.7k pull-ups on SDA/SCL (assumed)" keep
  the word (S1-34; idea.json:74-80 "status": "confirmed", "assumed": true). Later stages and the student cannot tell whether 4.7k
  is now decided or still open.
- [COSMETIC] project.json lags the confirmed idea: project.json:9 "status": "draft" and project.json:5 "brief": "", while the idea is
  confirmed (idea.json "confirmed_at": 07:50:53). The board size is stored only in idea.json, not in project.json "board". The page reads
  idea.json, so what it shows is consistent. Whether this affects later stages is unverified.
- [COSMETIC] The chat change list does not name the changes: chat:2 ends with "added a requirement" 13 times without naming any.
