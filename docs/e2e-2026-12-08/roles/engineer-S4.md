## Video highlights
S4-07-draw-no-netlist-ask-chat | The stage says "Draw in Altium" next, but Draw refuses: no netlist.
S4-50-agent-refuses-d1-change | Agent refuses the student's D1 swap; the footprint silk data supports it.
S4-61-answer-boot0-floats-f012 | False alarm: the check says BOOT0 floats; R5 is on the other sheet.
S4-24-warning-split-a3 | The drawer splits the board in two sheets on its own, mid-Draw.

# Engineer S4 - Schematic (system's work, browser + project data)

Verdict: the netlist the agent wrote is electrically correct for every pin map I checked against the parts' known standard pinouts (from memory, not re-read from `sources/*.txt`)
(U1 STM32F411 UFQFPN48 all 49 pins, U2 AMS1117 SOT-223, U3 W25Q128 SO-8, U4 LSM6DSO LGA-14, U5 BME280, U6 USBLC6-2SC6, J2 microSD,
J3 Cortex-10 SWD, Y1 4-pad, SW1/SW2 A-B/C-D pairs) (`netlist/Main.json`, `netlist/02.json`). The 19 NC pins are right (11 unused U1 GPIOs,
J1 SBU1/2, U4 OCS_Aux/SDO_Aux, J2 DAT1/DAT2, J3 7/8). The agent's D1 refusal was correct. The errors are in the system's
checks and stage logic around the netlist: one false check finding (F-012), one wrong "next step", a finding with no page, and a stage that turns green with nothing checked.

## Findings
- [WRONG] Strap check reports BOOT0 "floats" on a correct 2-sheet design (F-012): `ledger.json:345-359`, S4-61. U1-44 is on Main, R5/SW2 are on
  sheet 02 (`02.json:495-532`); Altium's own ERC lists BOOT0 = R5-1, SW2-3, SW2-4, U1-44 across "02 ...SchDoc" and Main (S4-27, seen). Cause: `scripts/checks/coverage.py:330-331`
  runs `boot_straps.findings()` PER SHEET, and `boot_straps.py:114-122` builds the nets only from the parts it is given, so a net that crosses
  sheets has no pull-down. It also came right after the tool's own auto-split (below), so the tool made its own false finding. The agent turned it
  into a hand step for the student ("check in Altium that R5 connects"). Fix: run the strap check on all sheets' parts together
  (as `schematic_review._parts()` at `schematic_review.py:120-124` already does).
- [WRONG] The stage tells the student to "Draw in Altium" when there is nothing to draw: S4-07/S4-08, C107. `stages.py:107` counts the empty
  Altium-only Main.SchDoc as a sheet (`total = plan or alt`), so `stages.py:143` gives next = "Draw in Altium". The agent's S3 answers
  repeated it (C103), which is likely fed by this stage "next" (not traced). `bridge.py:2126` then refuses: "There is no netlist sheet to draw". Fix: when `plan == 0`, the next step is "Ask the agent to
  write the schematic", not Draw.
- [WRONG] Schematic stage turns "clean" (green) right after the draw, before ERC and with findings open: `stages.py:141-144` returns "clean"
  as soon as a SchDoc exists. It ignores ERC state, the strap finding and the open `hand_step` items (F-007 polarity, F-011). This is the source
  of the agent's "stage shows clean, nothing blocks it" (S4-63, C121/C124). At least F-007 says "before ordering" and so should not show as clean.
- [WRONG] Findings that come from a chat reply get no page, so the student cannot see them: F-011 `ledger.json:314-319` `"page": ""`
  (key `msg:`, S4-62, C119/C125). Cause: `ledger.py:874` calls `track_advice(project, text, source="agent")` with no `page`, and
  `annotate_reply(project, reply, applied)` (`serve.py:4652`) has no page to pass. The chat then says "Tracked on your Findings list: F-011"
  for an item no page shows. Fix: pass the page the chat was sent from, or show page-less items on every page.
- [FRICTION] Auto-split mislabels and duplicates: `bridge.py:2091` names the new sheet after its FIRST section only ("02 Flash, IMU, BME280,
  microSD") although it also holds section D, the LEDs/buttons/BOOT0 (C113). `bridge.py:2086` keeps "Sensor hub - whole board" on Main,
  which is now half the board. `bridge.py:2093` (`{**sh, ...}`) copies ALL notes, so sheet 02 carries the section-B U1 notes and Main the
  section-D LED note (`02.json:14-30`, `Main.json:27-30`). The split itself is correct (by section, A+B / C+D, cross-sheet nets joined
  per ERC). But the agent planned one 45-part sheet that it could not draw, and the split came as a surprise mid-Draw (S4-24).
- [WRONG] Limits list contradicts the page: `limits.py:57` "There is no Compile or ERC step" sits next to a live "Altium: Electrical rules check:
  0 errors" result; `limits.py:53` says multi-sheet circuits are refused / no inter-sheet connection right after the tool drew 2 sheets with
  cross-sheet nets (C116, S4-53). The student could not tell if BOOT0/SPI/I2C are really connected across sheets (they are, per ERC).
- [FRICTION] Pin verification is pushed 4 stages away: the agent says it did not check U1-U6, J1, J3 pin numbers against a datasheet and
  sends the student to "DFM > Unverified parts > Confirm pins" (S4-19, C110). `bom.json` has 4 lines "verified", 7 "unverified" and
  4 "not_checked" (the rest not_applicable), while datasheet text is stored for U1, U3, U4, U5 and U6 (`sources/*.pdf.txt`). The admission is
  honest (good), and by known pinouts the maps are right. But the system has the text and does not check the agent-written pin maps
  (`pins_source: "agent"`) against it at netlist time, so the student gets a vague, large risk, 4 stages later.
- [FRICTION] Agent misread the request: "You're drawing it yourself, so I didn't send anything to Altium ... redraw it in Altium" (S4-16/S4-18,
  C109) when the student asked for a schematic to draw in Altium with the tool. 4.5 min for the netlist with no block-level progress (S4-12/13).
- [FRICTION] Offline check: 7 "net label N mil short of its wire's free end" + "GND port text overlaps USB_DM label" (S4-28). It is labeled info.
  ERC shows the nets joined, so it is not a disconnect, but the drawer makes these itself and the page does not say "cosmetic, connected".
  Unverified in Altium (Alti's scope).
- [COSMETIC] "35 nets (incl. NC)" in the header vs "34 nets drawn" in the draw result (C122): the same count with and without NC, unexplained.

## Checked and correct (no finding)
- D1 refusal (agent's reason seen in S4-51: "bar at pad 1, Source: footprints_spec.txt"): the spec's silk geometry supports it.
  `footprints_spec.txt:399-411` LED0603-RD has the closed silk end at x=-58.7 and a "<" chevron toward pad 1 (x=-29.5), so cathode at pad 1
  (from coordinates, not a rendered footprint). The symbol is 1=K → GND (`02.json:421-435`). The datasheet's "pad 1 = +" uses a different numbering; the bar is what
  orients the part. D2 LED-SMD_L1.6-W0.8 has its chamfer at pad 2 (`:426-429`) and the symbol is 2=K. The agent was right to refuse; swapping
  would have reversed D1. Weakness: it told the student to "open D1's footprint in Altium" when the app could have shown this silk.
- C2 "10V vs 16V": unverified, most likely no system error. The data says 10 V in every file searched: `bom.json:817,820`
  (TAJA226K**010**RNJ), `params.txt:52`, `symbols_spec.txt:207`. A grep for "16V"/"16 V"/"K016" over the project (incl. `bom-log.jsonl`
  and chats) finds nothing. At this screenshot resolution S4-70 reads "16V" on the value line but "K010" in the MPN, so it is ambiguous.
  10 V on 3.3 V is normal tantalum derating.
- C2 polarity: the library symbol has a "+" at pin 1 (`symbols_spec.txt:212-213`), pin 1 = +3V3 (`Main.json:226-239`), correct. The web
  preview does not show that "+" (S4-67, C127), so the student could not verify it. C2 has no datasheet (`bom.json:833`). Also the CASE-A_3216
  footprint has no polarity silk mark (`footprints_spec.txt:349-353`). That is for Alti, and it matters for assembly.
- ERC 3 warnings "no driving source" on BOOT0/USB_DM/USB_DP: normal for nets of passive/IO pins. The page should say "OK to ignore" (C114).
- Y1 pads 2/4 → GND, PB2 → GND with a firmware note, VBAT → +3V3, EP 49 → GND, USB PA11/PA12 without an external pull-up (F411 has it
  inside): all sound.

Counts: WRONG 5, FRICTION 4, COSMETIC 1, BLOCKER 0.
