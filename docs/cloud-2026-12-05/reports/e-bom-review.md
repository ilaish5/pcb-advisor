# E: engineering review of the final BOM (W2)

Reviewer: E (hardware engineering). Date: 2026-12-05.
Inputs: `walks/w2-project/{bom.json, idea.json, temp-lamp_BOM_jlc.csv, proposals.jsonl, bom-log.jsonl, supply-log.jsonl, notes.md}`, `walks/w2-chat.md`.
No datasheet PDF was in the files (every proposal has `"sources": []`). Datasheet figures below are the
well-known published values for these parts, quoted from memory and not re-read in this session; they are
marked "(DS, not re-read)". Anything I could not establish is listed under "Not verified".

Confirmed requirements (idea.json `agreed`): 1S Li-ion/LiPo 3.7 V, no USB, 3.3 V regulator (confirmed by the
student); temperature sensor and one LED with resistor (agent assumptions, marked confirmed).
Usable cell range assumed: 4.2 V full, 3.0 V practical empty (2.5-2.75 V protection cut-off on protected cells).

## W2

| Line | Part as ordered | Verdict | Reason (with the number) |
|---|---|---|---|
| U1 | STM32G030F6P6, TSSOP-20, C724040, Extended | OK | VDD 2.0-3.6 V (DS, not re-read; agrees with proposal reason "2-3.6V"), so it runs from the LDO output over the whole cell range; 12-bit ADC, 32 KB flash is plenty; TSSOP-20 0.65 mm pitch is fine for JLC assembly. Stock 6719, $1.31 @10. |
| U1 decoupling (C3 only) | 1x 100 nF 0603 | RISK | ST asks for 100 nF at VDD **plus a 4.7 uF bulk** on VDD/VDDA (DS power-supply scheme, not re-read); the BOM has the 100 nF only. The single VDD/VDDA pin of the TSSOP-20 also feeds the ADC reference, so supply noise goes straight into the temperature reading. |
| U2 | TMP36GRTZ-REEL7, SOT-23-5, C129489, Extended | OK (with note) | Supply 2.7-5.5 V (DS, not re-read; matches proposal reason) covers 3.3 V. Output 10 mV/degC, 750 mV at 25 degC, so 100 mV at -40 degC to 1.75 V at 125 degC: inside a 0-3.3 V ADC range with margin; 3.3 V/4096 = 0.8 mV/LSB = 0.08 degC/LSB, far finer than the +-2 degC sensor accuracy. Note: the SOT-23-5 version has a SHUTDOWN pin that must be tied to V+ (DS, not re-read); DS asks for a 0.1 uF bypass at V+, which is not in the BOM. $1.74 is costly; the chat itself offers a UMW clone at $0.55. |
| U2 at low battery | — | RISK | At a 3.0 V cell the LDO is in dropout and 3V3 sits at about 2.9-3.0 V at this few-mA load; TMP36 still in spec (>= 2.7 V) but the MCU ADC reference (= VDDA) has moved by ~10 %, so a fixed-threshold firmware reads ~10 % high (25 degC reads ~27.5 degC) unless the firmware ratios against VREFINT. Below ~2.75 V cell the TMP36 is out of spec. |
| U3 | XC6206P332MR (UMW second source), SOT-23, C347376, Extended | RISK | VIN max 6 V > 4.2 V cell: OK. Iq ~1 uA: good for battery. Dropout ~250 mV at 100 mA (Torex DS, not re-read), only tens of mV at this ~5-10 mA load, so 3V3 regulates down to a cell of ~3.35-3.4 V and below that it tracks VBAT. For 3.0-4.2 V that is acceptable for this load, but it means roughly the lower third of the cell's capacity runs unregulated (see U2 low-battery row). Max output 200 mA: plenty. Part is UMW, not Torex; the UMW datasheet was not read. Extended fee for a 2-cent part when a Basic XC6206 3.3 V exists at JLC (not checked which code is Basic today). |
| C1 | 1 uF 0603, no part number | WRONG | XC6206 needs **1 uF on VIN and 1 uF on VOUT** (Torex DS, not re-read). The role says "LDO input/output caps", the chat says "C1 and C2 at 1 uF", the tool raised a count warning ("names 2 parts but there is 1"), and the student approved anyway: the BOM has qty 1. No voltage rating or dielectric given (needs X5R/X7R, >= 10 V). |
| C2 | — | MISSING | Announced in the chat, absent from bom.json and from the CSV (refs jump C1 -> C3). Without it the LDO has only one of its two required caps. |
| C3 | 100 nF 0603, no part number | OK (incomplete) | Right value for U1 VDD. Needs X7R, >= 10 V specified. See U1 decoupling row for the missing 4.7 uF. |
| D1 | "LED red" 0603, no part number | RISK | Value is a description, not a part. A red 0603 LED is a fine indicator, but the idea says "lamp": a single 0603 LED at ~5 mA is a status light visible on the desk, not a lamp. If the student means a real lamp (bulb, LED strip, 230 V) the design needs a MOSFET or relay driver and its own supply. The agent assumed LED and the student never chose. |
| R1 | 270 ohm 0603, no part number | OK | Assumed red LED Vf = 2.0 V at 5 mA (proposal reason). I = (3.3 - 2.0) / 270 = 4.8 mA; minus GPIO VOH drop (~0.1-0.3 V at 5 mA, DS not re-read) about 4-4.5 mA; at a 3.0 V cell (3V3 ~ 2.95 V) about 3.3 mA. Well under the STM32G0 GPIO limit (+-20 mA, DS not re-read). Dissipation 6 mW, any 0603 is fine. If the LED actually picked is green/blue (Vf 2.8-3.2 V) it will be barely lit or off at low battery. No tolerance given (1 % or 5 % both fine). |
| J1 | "Battery connector 2-pin", no footprint, no part number | WRONG | No footprint in the CSV (column empty) and no type. LiPo packs come with JST-PH 2.0 mm (most common), JST-SH 1.0 mm or JST-XH 2.5 mm, and the polarity on hobby LiPo packs is **not standardised**: a pack wired the other way puts -4.2 V on the LDO and MCU. The connector must be named (e.g. JST PH 2-pin, S2B-PH-SM4-TB or B2B-PH-K-S) and its pin 1 = + marked on the silkscreen. |
| Charging | — | MISSING | A rechargeable Li-ion cell with no charger on board and no USB: the student cannot recharge the board as designed. Either add a charger IC (TP4056 or MCP73831) plus a charge input connector (which brings back USB, the student only said "battery, not USB" for *power*), or state clearly that the cell is charged off-board in an external charger. Not asked by the agent. |
| Cell protection | — | MISSING | No over-discharge / over-current / short protection (DW01A + FS8205A, or a requirement "use a protected cell only"). With no power switch (below) the board drains the cell continuously; an unprotected LiPo over-discharged below ~2.5 V is damaged and is a fire risk when later recharged. |
| Reverse polarity | — | MISSING | Nothing protects against a reversed pack (see J1). A P-MOSFET in the + line (e.g. AO3401 with gate to GND) costs a few cents and ~10 mV drop; a series Schottky would cost ~0.3 V of the already small headroom. |
| Power switch | — | MISSING | No switch; the only way to turn the board off is unplugging the battery. A slide switch (SS12D07 style) or a jumper. Quiescent drain with MCU running ~1-3 mA (not checked) empties a 500 mAh cell in about 1-3 weeks. |
| Programming header | — | MISSING | STM32G030 has no USB bootloader and the BOM has no debug header: the board cannot be programmed as ordered. Needs SWD: 3V3, SWDIO (PA13), SWCLK (PA14), NRST, GND (e.g. 1x5 2.54 mm or Tag-Connect). Optional UART bootloader pins via PA2/PA3 (AN2606, not re-read). |
| NRST / BOOT | — | RISK | ST suggests 100 nF on NRST (DS, not re-read). BOOT0 shares PA14/SWCLK on this part; the default option bytes boot from flash, so no BOOT0 resistor is strictly required (not verified on this exact option-byte default). |
| Battery voltage sense | — | RISK | Not required by the idea, but a battery board with no low-battery indication will just dim and misread (U2 row). A 2-resistor divider to an ADC pin (high values, e.g. 2x 1 M, plus 100 nF) or VREFINT measurement in firmware. |
| Sensor bypass | — | MISSING | 0.1 uF at TMP36 V+ (DS, not re-read). |
| Export CSV | 8 lines, 5 without LCSC # | WRONG | D1, R1, C1, C3 and J1 have empty "LCSC Part #"; J1 also has an empty Footprint. JLC's BOM matcher will either leave those 5 designators unplaced or ask the student to pick each part by hand; "LED red", "270", "1uF" are not orderable descriptions (no MPN, no voltage/dielectric/tolerance). As exported, only U1-U3 would be assembled: an LDO with one or zero caps, no LED, no connector. All five have Basic-library equivalents at JLC (generic 0603 R/C/LED), which would also avoid the Extended fee. |
| Extended fees | U1, U2, U3 | RISK | All three placed parts are Extended (3 x the JLC per-part setup fee, about $3 each at the time of writing, not checked today). For a beginner board of this size the fees can exceed the parts cost. |

Other observations (tool, not parts):
- idea.json `blocks[pwr].role` and the diagram still say "5V USB -> 3.3V" although the confirmed requirement is battery: the block diagram contradicts the requirement.
- `availability: "low"` is set on U3 with 1,187,584 in stock and on U1/U2 with 5-7 k: the label does not follow the stock number.
- Chat prices ($1.49, $2.05) differ from bom.json ($1.31, $1.74): different quantity breaks, not explained to the student.
- The chat asked "which battery?" and the battery card disappeared on the next unrelated turn (Turn 4); the BOM was built on "1S Li-ion" without capacity or connector type ever answered.
- Every proposal has `"sources": []` and pins "not_checked": nothing in the BOM is backed by a fetched datasheet.

## Severity for the user

BLOCKER (the board would not work, or is unsafe, as ordered):
1. No programming header: the MCU cannot be flashed, so the board does nothing.
2. Exported BOM: 5 of 8 lines have no LCSC part number (and J1 no footprint): as ordered at JLC, the LED, resistor, caps and connector are not placed.
3. LDO has 1 cap instead of the 2 its datasheet requires (C2 announced but missing): regulator may oscillate.
4. Li-ion safety: no charger, no protection, no reverse-polarity protection, no power switch, undefined connector polarity. A reversed or over-discharged LiPo is a damage and fire risk; this is a beginner who will not know to buy a protected cell.

FRICTION (works but surprises the student, or costs more than it should):
5. Missing 4.7 uF MCU bulk cap and 0.1 uF sensor bypass: noisy temperature readings.
6. Temperature threshold drifts by ~10 % once the cell is below ~3.4 V (ADC reference = unregulated VDD) unless firmware uses VREFINT.
7. "Lamp" = one 0603 LED at ~4.5 mA; the student never confirmed that an indicator LED is what they meant.
8. Three Extended parts (fees) where Basic alternatives exist for the LDO, and a $0.55 sensor clone was mentioned but not used.
9. Battery capacity / connector type never answered; diagram still says USB.

COSMETIC:
10. Ref gap C1 -> C3; "availability: low" on a part with 1.19 M stock; chat vs BOM price mismatch.

## Not verified

- No datasheet was read in this session; all datasheet figures (STM32G030 VDD range, decoupling scheme, GPIO current; TMP36 supply range, SHUTDOWN pin on SOT-23-5, bypass; XC6206 dropout, cap values, VIN max) are the published values quoted from memory. The UMW XC6206 clone datasheet in particular was not read.
- Pinouts of U1, U2, U3 (tool also reports `pins_status: not_checked`).
- Which XC6206 / LED / R / C codes are currently Basic at JLC, and the current Extended fee amount.
- MCU run current and therefore battery life (estimate given only as an order of magnitude).
- STM32G030 default option bytes for BOOT0/nBOOT_SEL on this exact part.
- Whether JLC's matcher fills empty-LCSC lines automatically or rejects them (described from general JLC behaviour, not tested with this CSV).

---

# E: engineering review of the final BOM (W1)

Reviewer: E (hardware engineering). Date: 2026-12-05.
Inputs: `walks/w1-project/{bom.json, idea.json, Desk-timer_BOM_jlc.csv, supply-log.jsonl, library-log.jsonl, notes.md, project.json}`, `walks/w1-chat.md`.
No datasheet PDF is in the files (bom.json has only `datasheet_url`s; one attempt to fetch the buzzer PDF returned an
HTML shell, not the PDF). Figures marked "(DS, not re-read)" are published datasheet values quoted from memory.
Part data cited from bom.json / supply-log.jsonl (stock, price @10, Basic/Extended, package) is as recorded at 16:30-16:34.

Confirmed requirements (idea.json `agreed`, all `confirmed`): USB-C 5 V only with 5.1k on CC1/CC2; 5 V -> 3.3 V LDO;
MCU >= 6 GPIO at 3.3 V; **active** buzzer switched by a transistor from one GPIO (user choice); four LEDs each with
its own resistor and GPIO; one button to GND with MCU pull-up; 4-pin programming header (3V3, GND, two programming
pins) (user choice). notes.md is empty (template only).

Final BOM: 13 lines, 22 placements (U2, J1, U1, Q1, R1-R2, R3, R4-R7, D1-D4, C1-C2, C3, C4, SW1, J2, BZ1),
7 Extended (U2, J1, U1, Q1, SW1, J2, BZ1), 6 Basic.

## W1

| Line | Part as ordered | Verdict | Reason (with the number) |
|---|---|---|---|
| J1 | TYPE-C-31-M-12, C165948, Extended, 360,461 stock | OK | 16-pin USB 2.0 receptacle, adequate for a 5 V sink; D+/D- simply left unconnected. Has shell tabs that need plated slots in the footprint (DS, not re-read); library entry is "review", pins `not_checked`. |
| R1, R2 | 5.1k 0603, 0603WAF5101T5E, C23186, Basic | OK | One Rd per CC pin (R1 = CC1, R2 = CC2), as USB-C requires; 5.1k +-1 % is inside the Rd window (5.1k +-20 %). A single shared 5.1k would fail with e-marked cables; this BOM has two, good. With Rd only, a PD charger stays at 5 V, which protects the 6 V-max LDO. |
| ESD / fuse on VBUS | — | RISK (minor) | No TVS on VBUS/CC and no polyfuse. USB hosts and chargers are current-limited and the board draws < 100 mA, so it works; for a desk gadget plugged and unplugged daily, a 5 V TVS (e.g. SMF5.0A or ESD on CC) is cheap insurance. Not a requirement in the idea. |
| U1 | ME6211C33M5G-N, SOT-23-5, C82942, Extended | OK | VIN max 6 V, 500 mA, dropout ~100 mV at 100 mA (DS, not re-read): 5 V -> 3.3 V with large margin; load is ~10-15 mA (MCU a few mA + 4 LEDs 5.2 mA). EN (pin 3) must be tied to VIN on the schematic; no part needed. A Basic 3.3 V LDO would avoid one Extended fee (not checked which is Basic today). |
| C1, C2 | 1 uF 0603, CL10A105KB8NNNC, C15849, Basic | OK | ME6211 asks for 1 uF ceramic on VIN and 1 uF on VOUT (DS, not re-read); both are present (fixed in turn 6). Code reads X5R, 50 V, 10 % (Samsung part code "A ... K B"), so DC-bias loss at 5 V is small. 1 uF on VBUS is well under the 10 uF USB inrush limit. |
| U2 | STM32G030F6P6, TSSOP-20, C724040, Extended, 6,719 stock, $1.31 @10 | OK | VDD 2.0-3.6 V; ~17 usable I/O on the 20-pin package (DS, not re-read). Needs 6 GPIO (4 LED + buzzer + button) plus PA13/PA14 for SWD: fits with margin. The chat (reply 5) left the GPIO count "unverified"; it is sufficient. TSSOP-20 0.65 mm pitch is routine for JLC SMT. |
| C3, C4 | 100 nF X7R 50 V (C14663) + 4.7 uF X5R 16 V (C19666), 0603, Basic | OK | Matches ST's scheme for the single VDD/VDDA pin of the TSSOP-20: 100 nF close to the pin plus 4.7 uF bulk (DS, not re-read). |
| NRST | — | RISK (minor) | NRST has an internal pull-up; ST recommends an optional 100 nF to GND for noise (DS, not re-read). Not in the BOM; the board will normally work without it. More important: NRST is not on J2 (see J2 row). |
| BOOT0 | — | OK (not verified) | On the 20-pin G030 BOOT0 shares the PA14/SWCLK pin; boot source is chosen by option bytes (nBOOT_SEL / nBOOT0), so no BOOT0 resistor is needed and PA14 stays free for SWD. An erased part may enter the system bootloader via the empty-flash check until programmed (DS, not re-read); harmless with SWD. |
| J2 | A2541WV-4P, C5346656, Extended, "Plugin,P=2.54mm" | RISK | (a) The part is a real, orderable 4-pin 2.54 mm part, but A2541WV is a CJT **wafer** connector (vertical, latched housing, KF2510-style), not a plain pin header (series naming, not re-read). Female Dupont leads from a cheap ST-Link clone usually fit but can be tight or loose; a plain 1x4 or 1x5 pin header (Basic codes exist) is what the beginner's programmer expects. (b) It is through-hole: JLC standard SMT assembly will not place it unless THT assembly is paid or the user solders it. (c) Only 4 pins: 3V3, GND, SWDIO (PA13), SWCLK (PA14) per the role; **no NRST**. SWD "hot-plug" works on a fresh chip, but once firmware reuses PA13/PA14, enters Stop/Standby, or disables debug, the ST-Link cannot "connect under reset" and the user needs a wire to NRST. A 1x5 (3V3, SWDIO, SWCLK, NRST, GND) is the usual minimum. (d) Pin order on the header is not defined anywhere. |
| Q1 | MMBT3904, SOT-23, C84104 (ST(Semtech)), Extended | OK | Ic max 200 mA, Vce 40 V (DS, not re-read) vs buzzer current <= ~40 mA. Extended: the common MMBT3904 at JLC (CJ, C20526) is, from memory, Basic (not checked today): one avoidable fee. |
| R3 | 1k 0603, C21190, Basic (base resistor) | OK | Ib = (3.3 - 0.7) / 1k = 2.6 mA from the GPIO (well under the STM32G0 +-8 mA standard sink/source, DS not re-read). For Ic ~30-40 mA forced beta = 12-15, deep saturation (hFE min 100 at 10 mA, DS not re-read). Value is right. |
| Q1 base pull-down | — | RISK (cosmetic) | No 10k-100k from base to GND. During reset/boot the GPIO is high-Z; a floating base through 1k rarely turns on, but a pull-down guarantees a silent power-up. |
| BZ1 | FUET-9650B-5V, SMD 9.6x9.6 mm, C391033, Extended, **1,595 stock** | RISK | Rated 5 V, so driving it from VBUS through Q1 is right (it would be weak on 3.3 V). Current ~30-40 mA max (DS, not re-read). Two open points: (1) the BOM and supply log carry no field that says "internally driven"; the agent called it "active" (reply 7) without a datasheet (`pins_status: not_checked`, no source). Several 9.6 mm SMD magnetic buzzers are sold as **external-drive transducers** (need ~2.7 kHz from the MCU). If this one is external-drive, an on/off GPIO gives only a click, contradicting the confirmed "on/off, no tone from the MCU" requirement. Must be checked on the LCSC page ("Driving method") before ordering. (2) Stock 1,595 is the lowest of the BOM; fine for 5-10 boards. |
| Flyback diode across BZ1 | — | MISSING | A magnetic buzzer is a coil. Switched by a bare NPN from 5 V, turn-off produces an inductive spike on Q1's collector. For an internally driven buzzer the internal driver absorbs most of it, but the standard and cheap practice is a small diode (1N4148W / BAS16, Basic) across the buzzer, cathode to 5 V. For an external-drive transducer (see BZ1 row) it is required. One line, < 1 cent. |
| R4-R7 | 1k 0603, C21190, Basic | OK | Assumed Vf of the red KT-0603R = 2.0 V at low current (DS, not re-read; red 0603 typ. 1.8-2.2 V). I = (3.3 - 2.0) / 1k = 1.3 mA per LED (1.1-1.5 mA over the Vf range), 5.2 mA for all four. Clearly visible indoors on a desk, not bright in sunlight; GPIO load trivial. 330-470 ohm would give 3-4 mA if brighter is wanted. |
| D1-D4 | KT-0603R red 0603, C2286, Basic | OK | Four identical red LEDs; the idea did not ask for colours. |
| SW1 | "HX 5.2x5.2x2.0H" tactile, C49234134, Extended, **no datasheet URL** | RISK | Button to GND with the MCU internal pull-up (~40 kohm, DS not re-read) is fine; debounce in firmware. But bom.json has `datasheet_url: ""` and the MPN is a description string, so the footprint/pin pairing cannot be checked (4-pin tactile switches have 2 pairs internally shorted; wrong pairing = button always pressed). Extended for a part where Basic 5.1x5.1 tactile switches exist at JLC (not checked today). |
| USB data / ESD on D+/D- | — | OK | Not used (power-only sink, header programming chosen); no parts needed. |
| Export CSV vs bom.json | 13 lines | OK | Every line has an LCSC # and matches bom.json: designators U2, J1, U1, Q1, R1-R2, R3+R4-R7 (merged into one line, same C21190: correct for JLC), D1-D4, C1-C2, C3, C4, SW1, J2, BZ1 = 22 placements; no ref gaps. JLC derives quantity from the designator list (there is no qty column, which is normal for the JLC template). Footprint column holds LCSC package names ("SMD", "Plugin,P=2.54mm"), not CAD footprints: cosmetic. |
| Promises in the chat | — | OK (one gap) | Everything replies 2-7 promised is in the BOM: active buzzer (BZ1), 4-pin header (J2), 5.1k CC pair, 1 k base, four 1 k LED resistors, four LEDs, 1 uF/100 nF/4.7 uF caps, button. Gaps: reply 2/3 said "exact [programming] pins depend on the MCU you pick later"; after U2 was picked, no reply named them (PA13/PA14) and J2's role names them only generically; reply 4 "please confirm the USB-C and header pinouts" was never followed up. Reply 4 "the caps are not yet checked against [the datasheets]": still unchecked in the files (they happen to be right). |
| Extended fees | 7 lines | RISK | U2, J1, U1, Q1, SW1, J2, BZ1 are Extended: 7 x the JLC per-part loading fee (~$3 each at the time of writing, not checked today) ~ $21 per order, more than the whole parts cost (~$2.2 per board from `cost_per_board`). Q1, SW1, J2 (and possibly U1) have Basic alternatives. |
| Libraries | 9 lines `library: missing`, 4 `review` | RISK | No symbol/footprint exists for R, C, LED, SW1, J2, BZ1; every pin is `not_checked`. Not a BOM error, but nothing in the BOM has been checked against a pinout yet. |

Other observations (tool, not parts):
- `availability: "low"` on J1 (360,461 stock) and U1 (263,747): the label follows Extended, not the stock number (same as W2).
- Chat price for U2 $1.49 vs bom.json $1.31 @10 (same mismatch as W2).
- supply-log.jsonl writes `"lcsc": ""` for the 16:33 lines although `code`/`source` hold the C number; bom.json and the CSV are correct.

## Severity for the user (W1)

BLOCKER (the board would not work or is unsafe as ordered): none confirmed. Conditional:
1. If BZ1 turns out to be an external-drive transducer (not established from the files), the alarm only clicks: the timer's main output does not work as the confirmed requirement says. Check "Driving method" on C391033 before ordering.

FRICTION (works but surprises the user or costs more than it should):
2. J2 has no NRST, is a latched wafer rather than a plain pin header, and is through-hole (not placed by standard JLC SMT): the beginner may not be able to recover a board whose firmware disables SWD, and must solder J2 themselves.
3. No flyback diode across the magnetic buzzer.
4. 7 Extended parts, ~$21 in fees per order vs ~$2.2 of parts; Q1, SW1, J2 have Basic equivalents.
5. SW1 has no datasheet: footprint pin pairing unverifiable.
6. Programming pins (PA13/PA14) and header pin order were never told to the user, though the replies promised them "once the MCU is picked".

COSMETIC:
7. No Q1 base pull-down; no NRST 100 nF; no VBUS TVS/fuse.
8. LEDs at ~1.3 mA are fine indoors but dim; "availability: low" on high-stock parts; chat vs BOM price; CSV Footprint column holds package names.

## Not verified (W1)

- No datasheet was read: ME6211 cap values/VIN max/dropout, STM32G030 decoupling, GPIO count, GPIO current, NRST/BOOT0/empty-flash behaviour, MMBT3904 ratings, KT-0603R Vf, buzzer current and voltage range are quoted from memory.
- Whether FUET-9650B-5V (C391033) is internally driven (active) or an external-drive transducer: the one fetch of its LCSC datasheet URL returned an HTML page, not the PDF.
- A2541WV-4P being a latched wafer (from the CJT series name) and whether Dupont leads fit it.
- Which MMBT3904 / LDO / tactile / header codes are Basic at JLC today, and the current Extended fee.
- TYPE-C-31-M-12 shell-tab footprint and JLC placement of it (commonly assembled, not checked here).
- Pinouts of all parts (tool: `pins_status: not_checked` everywhere); no schematic exists yet.
