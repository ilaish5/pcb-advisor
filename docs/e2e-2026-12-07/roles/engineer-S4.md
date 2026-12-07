## Video highlights
- S4-05-drawn-50-parts-a3-warning | Good result: 50 parts and 35 nets on 3 sheets, checked against the netlist.
- S4-13-chat-no-progress-189s | Says "No progress for 189 s" while the engine made 69 tool calls.
- S4-14-chat-answer | Power answer is correct, but real STM32 quotes are marked "file only, not read".
- S4-09-f004-details | The limits list says "no ERC step" right under a fresh Altium ERC result.

# Engineer review, S4 (Schematic), rerun 7/12

Scope: what the app drew, showed and claimed on the Schematic page and in chat, plus the project data behind it
(`netlist/{02,03,Main}.json`, `ledger.json`, `altium-log.jsonl`, `erc-log.jsonl`, `turns-log.jsonl`, `sources/*.txt`).
I did not open any Altium document (Alti covers that).

## What the system did right (checked)
- **Draw did what the student asked.** `altium-log.jsonl` 02:57:04 shows draw-schematic with replace=true: 50 parts, 35 nets, 3 sheets,
  `problems: []`, `footprint_errors: []`, and a backup in `.advisor-backup\20261207-025647` before the overwrite (S4-03). The 50 parts match
  the 50 BOM designators exactly. 36 nets in the JSON = 35 + the `NC` name, which matches the page header.
- **ERC is real and reported correctly.** `erc-log.jsonl` 02:57:53: complete, 0 errors, 5 warnings, all "Net has no driving source"
  (BOOT0, USB_CON_DP/DM, USB_DP/DM). These are the usual Altium pin-type warnings for nets that only have passive or I/O pins.
  They are not wiring faults.
- **The netlist the system drew is electrically correct.** Where a source line is given below, I checked it in `sources/*.txt`.
  Lines marked (own knowledge) were not checked against a source.
  - STM32F411CEU6, UFQFPN48. Checked against the pin table, first column (raw txt ~l.2300-2680): PB2/BOOT1 20, PB10 21, VSS 23/35,
    VDD 24/36, PB12 25, PA11 32, PA12 33, PA13 SWDIO 34, PA14 SWCLK 37, PB3 39, PB6 42, PB7 43, BOOT0 44.
    VBAT 1, NRST 7, VSSA 8, VDDA 9, VCAP1 22, VSS 47 and VDD 48 are from own knowledge, because the pinout figure text is garbled.
    The exposed pad (pin 49) goes to GND. The datasheet says "It is recommended to connect …" (raw txt l.6697).
  - VCAP1: C12 is 4.7 µF (CL10A475, X5R). This matches Table 16, "CEXT … single VCAP pin available 4.7 µF, ESR < 1 Ω" (raw txt ~l.3764-3769).
  - VDDA: C11 1 µF + C22 10 nF. This matches "1 µF // 10 nF" (Figure 43, printed p.115).
  - VDD: four 100 nF + one 4.7 µF (C13). This matches note 2: "The 4.7 µF ceramic capacitor must be connected to one of the VDD pin" (raw txt l.3414).
  - Pin functions: SPI1 is on PA5/6/7 and SPI2 (microSD) on PB13/14/15 with CS on PB12. I2C1 is on PB6 = SCL and PB7 = SDA.
    USB is on PA11 = DM and PA12 = DP. SWD is on PA13/PA14 with SWO on PB3. All are correct AF pins (own knowledge for the AF mapping).
    BOOT0 has a 10k pull-down, BOOT1/PB2 a 10k pull-down, and NRST a 100 nF cap plus the button to GND.
  - Crystals: Y1 25 MHz (CL 12 pF) with 18 pF caps gives 9 pF + 3-5 pF stray. Y2 32.768 kHz (7 pF) with 6.8 pF caps gives 3.4 pF + stray.
    Both are reasonable. The CL values come from the BOM values, and the stray value is own knowledge.
  - USBLC6-2SC6: pins 1/6 are I/O1 and pins 3/4 are I/O2, so the connector side is on 1/3 and the MCU side on 6/4. VBUS is on 5 and GND on 2.
    The pin numbers are from own knowledge. The txt only shows the "I/O1 I/O1 / I/O2 I/O2" labels (l.57-59).
    Both CC lines have 5.1k to GND. Correct.
  - AP2112K-3.3 (layout txt l.104-116): VIN 1, EN 3 tied to VIN, VOUT 5. GND 2 is own knowledge.
    Inputs are 4.7 µF + 1 µF and the output is 22 µF. The datasheet asks for ≥1 µF ceramic ("Stable with 1.0µF").
    About 5.7 µF on VBUS is under the USB 10 µF limit.
  - BME280: CSB to VDDIO selects I2C, as the datasheet says ("CSB must be connected to VDDIO to select I²C", l.1699). SDO to GND gives 0x76,
    and the pull-ups are 4.7k. The LGA pin numbers are own knowledge.
  - LSM6DSO: pin table l.228-262 matches pins 1-14. SDx/SCx go to GND ("Connect to VDDIO or GND"). OCS_Aux and SDO_Aux are left unconnected,
    as allowed. CS has a pull-up.
  - W25Q128 (l.266-274): pins 1-8 match. WP/HOLD are tied high.
  - microSD pin map in SPI mode and the J3 ARM 10-pin order: own knowledge only. There is no readable pin text in Sources, as the system itself said.
- **The "Check the power and ground connections" answer is right.** "Nothing to fix" is correct for power and ground. It honestly says J1 and J3
  were not checked against text. Its STM32 and AP2112K quotes are real.

## Findings
- [WRONG] The limits list claims there is no ERC step, while the app just ran ERC: S4-08 and S4-09 show "What the tool does not do here: Compile and ERC in Altium.
  Not automated. There is no Compile or ERC step" directly under "Altium: Electrical rules check: 0 errors, 5 warnings", which came from the
  page's own "Check in Altium" (erc-log 02:57:53). This is a false statement by the system about itself. Cause: static text in
  `scripts/limits.py:57` (L11). It is already listed as X17 in docs/cloud-2026-12-05/FINDINGS.md and is still open.
- [WRONG] Limit L10 (F-005) says "a circuit that needs more than one sheet is refused with a plan", but the system had just drawn a 3-sheet schematic with nets
  that cross sheets (S4-09, ledger F-005). The text contradicts what happened, so the student cannot tell which statement to trust.
  Cause: `scripts/limits.py:53`. The text describes the case where ports or sheet entries are needed. It does not describe net labels that join sheets.
- [FRICTION] Real datasheet quotes are labelled "file only, not read": in S4-14 both STM32 citations (p.64 "VCAP1/VCAP2 operating conditions" and
  p.115 "1 µF // 10 nF") carry "file only, not read". The turn log shows the agent read that file with `sources.py text` more than 15 times,
  and both quotes are in the text verbatim on the printed pages 64/146 and 115/146. The AP2112K cite in the same answer got a ✓. The chip is false
  and makes a correct answer look unsupported. By `ui/js/core.js:169-182`, this label appears when the server did not confirm
  the quote on the cited page and gave no `found_page`. Why it failed is unverified. A possible cause is that the printed page differs from the
  page in the LCSC PDF (191 pages, against 146 printed), or the "µ" characters. The symptom is the same as C29 and engineer-S2 on 29/11.
- [FRICTION] The progress line is false on the Antigravity engine: S4-11 to S4-13 show "No progress for 64 s… 121 s… 189 s". In fact `turns-log.jsonl` (turn 02:59:33 to 03:02:43,
  189.9 s) records 69 tool calls a few seconds apart over the whole turn: datasheet greps, schematic.py and dump.py.
  The engine was busy the whole time, but the UI did not show any of its steps. Likely cause, not read in code: the Antigravity calls are not
  streamed to the progress feed. The turn also wasted effort. It read product code (`scripts/sources.py`), made 5
  failed `read_file` calls on truncated outputs, ran the same grep twice, and crashed `checks/schematic.py` on a guessed filename `02.SchDoc`
  (traceback, file not found). The answer for one chip took about 128k tokens and 190 s by the log (S4-13 shows 190 s).
  The student's "4 min 10 s" is not supported by the log.
- [FRICTION] A "nothing to fix" answer still opened a finding: the answer says "Nothing to fix" but opened F-006 (ledger.json, state open, kind hand_step), titled
  "Next: place the parts yourself in Altium, or tell me to place them. (J1, J3, U1, U2)". It asks the student to "Press Done there
  when you have done it". There is no defect behind it. The Findings list fills with chat sentences that need a click to clear.
  The same pattern left F-003 open since 29/11, with a chat sentence as its title, refs that are not parts ("PA10", "PB2", "S4"), and the
  29/11 test-run file paths (`docs/e2e-2026-11-29/roles/...`) in its detail. Likely cause, not read in code: the closing "Next:" line of an answer becomes a ledger item.
- [FRICTION] F-004 stays open although the system already had the evidence to close it. F-004 asks the student to Alt+Click 11 nets in Altium to prove they
  join across sheets. In the same session the ERC row for BOOT0 lists pins on two sheets (R7-1 and SW2 on 03, U1-44 on Main). The
  project-level `checks/schematic.py …PrjPcb` the agent ran at 03:02:15 (turn-log step 87) returned `single_pin_nets: []` over 59 nets,
  while the per-sheet run on Main (step 73) listed FLASH_CS, SPI1_* … as one-pin nets. Together these prove the joins (C93).
  The system does not use that evidence and keeps a manual gate.
- [FRICTION] The drawer's own drafting check disagrees with the offline check. `altium-log.jsonl` draw-schematic reports `draft: {"02": [], "03": [], "Main": []}`
  (clean), but right after the draw the offline check went from 2 to 6 drafting findings. All 6 are "net label SPI1_MOSI/SPI1_SCK sits 253-304 mil
  short of its wire's free end" on the newly drawn 02 and Main (S4-07). Either the drawer leaves labels it should place at the wire end,
  or the two checks use different rules. ERC shows no floating labels and the netlist check passed, so I count this as drafting, not connectivity.
- [FRICTION] The A3 sheet result is shown as a warning, but it is not a problem. "schematic drawn applied with warnings: sheet 02 is drawn on an A3 sheet (its parts do not fit
  on A4)" (S4-05) is in orange and offers no action. A3 is a normal schematic size, and it has no effect on the board or on JLC. It should
  be an info line ("drawn on A3 so the parts fit"), not a warning (C89).
- [FRICTION] The ERC warnings have no explanation. All 5 are "no driving source" on nets that have only passive or I/O pins. They are expected,
  but they appear in orange with no "expected / harmless" note (C92). The system could explain these known Altium warnings.
- [COSMETIC] The new draw did not refresh the ERC banner. After Draw, the "From Altium" banner keeps the 29/11 ERC with "The schematic changed since: check it again"
  until the student presses Check (C90). The data is correct (input hashes changed), but the system could run the check after a draw.

## Note (not a finding)
- Not a system error, and unverified as a gap: the microSD in SPI mode has no pull-ups on CMD/DAT0 and leaves DAT1/DAT2 floating. Common
  practice, and the SD spec, use 10-100k pull-ups. No system check flagged this. The power and ground question did not cover it, and nobody
  ran "Review this sheet", so it is listed only for the lecturer and later stages.
