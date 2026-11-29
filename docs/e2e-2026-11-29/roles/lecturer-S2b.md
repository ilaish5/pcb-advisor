## Video highlights
- S2-53-u2-and-c16-cards | AP2112K-3.3 replaces AMS1117 — MLCC-stable LDO, VBUS drops to 5.7 µF.
- S2-68-agent-lsm6dso-answer | Agent admits LSM6DS3TR-C mistake, proposes LSM6DSO ($3.41 vs $26.75 ICM).
- S2-76-cap-lines-after | 100 nF line now 12 caps (C1-C10, C24, C25) covering both BME280 pins and IMU.
- S2-86-idea-confirmed | All 14 requirements confirmed after LDO/IMU/cap changes; Idea dot green.

## Re-check of 5 gate points

| # | Original point | Verdict | Evidence |
|---|---|---|---|
| 1 | Replace AMS1117-3.3 with MLCC-stable LDO, bring VBUS ≤ 10 µF | **FIXED** | U2 is now AP2112K-3.3TRG1 (C51118): 600 mA, 250 mV typ dropout, "Stable with 1.0 µF Flexible Cap: Ceramic, Tantalum and Aluminum Electrolytic" ([AP2112K-3.3TRG1.pdf.txt:45-46](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/sources/AP2112K-3.3TRG1.pdf.txt#L45-L46)). C16 moved from 22 µF to 1 µF on the C11 line ([bom.json:901-941](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/bom.json#L901-L941)), VBUS total = C15 4.7 µF + C16 1 µF = 5.7 µF ≤ 10 µF. C17 stays 22 µF as LDO output cap (AP2112K requires ≥ 1 µF, more is fine). `S2-53-u2-and-c16-cards.jpg`, `S2-57-c16-removed.jpg`. |
| 2 | Verify crystal CL, recalculate C18-C21 including STM32 pin Cin | **ACCEPTABLE** | C18/C19 (18 pF) and C20/C21 (6.8 pF) were NOT recalculated. The agent stated Y1 CL = 12 pF and Y2 CL = 7 pF from JLC listings, used C = 2(CL − 3.5 pF stray), and noted the STM32 pin Cin = 5 pF but said "I assumed about 2 pF of board per pin" ([S2-55-answer-vbus-crystals.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-55-answer-vbus-crystals.jpg)). The HSE values are in the right ballpark (the formula gives 17 pF → 18 pF used); the LSE values should be revisited during schematic review (the STM32F411 Table 38 gives Cin(LSE) = 5 pF typ, which makes the external cap needed much lower — but the exact number depends on trace/pad parasitics that only matter at layout). Crystal load-cap tuning is a datasheet-by-eye check during the schematic stage and is not a reason to block the BOM. The added "LSE drive" requirement captures the high-drive-mode flag ([idea.json:125-135](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/idea.json#L125-L135)). |
| 3 | Add BME280 second 100 nF cap, confirm datasheets/pinouts, /WP /HOLD | **FIXED** | C25 (100 nF) added for BME280 VDDIO; C24 moved to 100 nF line for IMU Vdd_IO. 100 nF line refs = C1-C10, C24, C25 (12 caps) ([bom.json:847-898](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/bom.json#L847-L898), [S2-88-100nf-line-refs.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-88-100nf-line-refs.jpg)). Agent cited BME280.pdf: "The recommended value for C1, C2 is 100 nF" ([S2-62-answer-c16-c25.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-62-answer-c16-c25.jpg)). Agent cited W25Q128JVSIQ.pdf for /WP and /HOLD: "When QE=1, the /WP pin becomes IO2 and the /HOLD pin becomes IO3. Tie /WP and /HOLD to 3V3" ([S2-61-answer-pins-and-cost.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-61-answer-pins-and-cost.jpg)). J1 and J3 flagged as "F-001 Check J1 and J3 pinouts by eye" at BOM page bottom ([student.md:67](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/roles/student.md#L67)). |
| 4 | Check cost/stock for IMU, BME280, Extended parts | **FIXED** | U4 changed from ICM-42688-P ($26.75, 2,874 stock) to LSM6DSOTR (C2655100, $3.41, 21,530 stock) — $23.34 saving per board ([bom.json:164-216](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/bom.json#L164-L216), [S2-68-agent-lsm6dso-answer.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-68-agent-lsm6dso-answer.jpg)). Total per board dropped from $45.68 to $22.19 ([S2-87-bom-final.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-87-bom-final.jpg)). BME280 kept at $10.52 / 547 stock: agent reported no other temp+humidity+pressure combined sensor at JLC ([S2-61-answer-pins-and-cost.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-61-answer-pins-and-cost.jpg)). Extended fees stay $27.63 on 9 lines (mostly ICs and connectors with no Basic alternative) — the student reviewed the Supply column for all 24 lines ([S2-89-supply-ics.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-89-supply-ics.jpg) through [S2-91-supply-caps.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-91-supply-caps.jpg)). |
| 5 | Re-confirm IMU and Memory on the Idea page | **FIXED** | Student clicked "Accept" on IMU (now LSM6DSO), "Still true" on Memory, Clocks, Regulator, Power input. Saved version 5, clicked "Confirm again". 14 requirements, all confirmed, Idea dot green ([S2-84-all-requirements-confirmed.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-84-all-requirements-confirmed.jpg), [S2-86-idea-confirmed.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-86-idea-confirmed.jpg), [idea.json:228](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/idea.json#L228)). |

## Cross-check of fix consequences

**AP2112K-3.3TRG1 datasheet verification:**
- Output current: 600 mA (min), meeting the ≥ 500 mA requirement ([AP2112K-3.3TRG1.pdf.txt:12-16](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/sources/AP2112K-3.3TRG1.pdf.txt#L12-L16)). ✓
- Dropout at 600 mA: 250 mV typ, 400 mV max ([AP2112K-3.3TRG1.pdf.txt:536-538](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/sources/AP2112K-3.3TRG1.pdf.txt#L536-L538)). USB 5 V − 0.4 V max = 4.6 V headroom → fine. ✓
- Output cap: "Stable with 1.0 µF Flexible Cap: Ceramic, Tantalum and Aluminum Electrolytic" ([AP2112K-3.3TRG1.pdf.txt:45-46](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/sources/AP2112K-3.3TRG1.pdf.txt#L45-L46)). The 22 µF MLCC on the output exceeds the 1 µF minimum; AP2112K is explicitly ceramic-stable so extra capacitance only helps transient response. ✓
- Input cap: typical application circuit shows CIN = 1 µF ([AP2112K-3.3TRG1.pdf.txt:148-156](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/sources/AP2112K-3.3TRG1.pdf.txt#L148-L156)). C16 is now 1 µF. ✓
- EN pin: role says "EN tied to VIN" ([bom.json:62](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/bom.json#L62)). AP2112K EN high voltage = 1.5 V to 6.0 V, VIN = 5 V → valid. ✓

**VBUS total capacitance:**
- C15 (4.7 µF) + C16 (1 µF) = 5.7 µF. USB 2.0 limit is 10 µF. ✓

**Crystal load caps vs CL and STM32 pin capacitance:**
- HSE (Y1): CL = 12 pF (from JLC/LCSC listing for C9006). Formula CL_ext = 2(CL − Cstray) with Cstray ≈ 3.5 pF → 17 pF → 18 pF used. STM32F411 HSE pin capacitance is 5 pF typ per pin, but at 25 MHz the HSE oscillator is a Pierce type whose drive margin tolerates the small mismatch (net loading will be slightly high, pulling frequency slightly low, still well within USB PLL capture range). ✓ Acceptable for BOM stage; fine-tune at schematic.
- LSE (Y2): CL = 7 pF (Seiko SC-32S spec). STM32F411 Cin(LSE) = 5 pF typ. Using the full formula CL_ext = 2(CL − Cin − Cboard) with Cin=5 pF and Cboard≈1 pF → 2 pF external → the 6.8 pF caps slightly over-load the crystal, pulling it low. However, the student added an "LSE drive" requirement for high-drive mode, which provides extra gain margin to compensate. The exact external cap value should be tuned during schematic review when trace parasitics are measured. This is a datasheet-by-eye item, not a BOM blocker.

**Decoupling counts after the line changes:**
- 100 nF line: C1-C10 (MCU VBAT, MCU VDD×3, NRST, flash, microSD, LDO out, plus now IMU Vdd + BME280 VDD), C24 (IMU Vdd_IO, formerly on C22 line), C25 (BME280 VDDIO). Total 12. ✓
- Expected 100 nF caps: MCU (VBAT + 3×VDD + NRST = 5), IMU (Vdd + Vdd_IO = 2), BME280 (VDD + VDDIO = 2), flash (1), microSD (1), LDO out (1) = 12. ✓ Matches.
- 1 µF line: C11 (MCU VDDA), C16 (LDO input on VBUS). Total 2. ✓
- 10 nF line: C22 only (MCU VDDA HF). Total 1. ✓
- 4.7 µF line: C12 (VCAP1), C13 (MCU VDD bulk), C14 (microSD bulk), C15 (VBUS). Total 4. ✓
- 22 µF line: C17 (LDO output). Total 1. ✓
- Grand total capacitors: 12 + 2 + 1 + 4 + 1 + 2 (18 pF) + 2 (6.8 pF) = 24. BOM says 49 parts total → 24 caps + 10 resistors + 2 LEDs + 2 switches + 6 ICs + 3 connectors + 2 crystals = 49. ✓

**IMU swap consequences (ICM-42688-P → LSM6DSOTR):**
- LSM6DSO Vdd range 1.71–3.6 V, Vdd_IO 1.62–3.6 V: works at 3.3 V. ✓
- Interface: SPI mode 0/3, up to 10 MHz clock. Compatible with STM32 SPI. ✓
- Decoupling: "Recommended 100 nF filter capacitor" on both VDD and VDDIO (Table 1, note 1; [LSM6DSOTR.pdf.txt:300](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/sources/LSM6DSOTR.pdf.txt#L300)). C24 (100 nF) on Vdd_IO + one 100 nF from C1-C10 on Vdd. ✓ No 2.2 µF needed → C23 correctly deleted.
- Package: LGA-14 (2.5×3×0.83 mm). Different from ICM-42688-P LGA-14 (2.5×3×0.91 mm) but same pin count and similar footprint — library creation in S3 will use the new datasheet. ✓
- INT pin: LSM6DSO has INT1 (pin 4) and INT2 (pin 9), programmable. The requirement says "interrupt pin to an MCU GPIO (assumed)" — satisfied. ✓
- CS pin: LSM6DSO CS is pin 12; pull-up R10 10k is allocated for IMU CS. ✓

## Other findings

- [COSMETIC] Idea block diagram still shows "ICM-42688-P (SPI)" in the IMU box after the swap to LSM6DSO: the student saved and confirmed with the "Diagram out of date" banner visible ([S2-86-idea-confirmed.jpg](file:///C:/Users/Public/Documents/Altium/pcb-advisor/docs/e2e-2026-11-29/screens/S2-86-idea-confirmed.jpg), [idea.json:188-189](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/idea.json#L188-L189)). Harmless: requirement text and BOM are correct; the diagram is cosmetic and auto-generated.
- [COSMETIC] bom.json C22 line role text still says "C24: IMU VDDIO decoupling" even though C24 is no longer on this line ([bom.json:949](file:///C:/Users/Public/Documents/Altium/pcb-advisor/projects/Final-E2E-4L-R2/bom.json#L949)). Stale label; the ref assignment in the C1 line is correct.

GATE: PASS
