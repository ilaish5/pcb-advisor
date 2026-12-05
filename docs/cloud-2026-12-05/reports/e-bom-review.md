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
