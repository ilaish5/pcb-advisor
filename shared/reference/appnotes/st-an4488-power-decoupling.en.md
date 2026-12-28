# ST AN4488 STM32F4 power supply decoupling (summary)

> Source: ST application note AN4488, "Getting started with STM32F4xxxx MCU hardware development", Rev 7 (October 2018), 50 pages, downloaded by the owner from st.com 2026-11-28. Summary in our own words; the note itself is copyrighted and is not copied. A newer revision may exist and this file was not checked against it. Pages of this file (form-feed breaks) are numbered like the PDF pages they summarize: page 9 here is PDF page 9, and so on.

## Sources
| ID | Page | URL | Read |
|---|---|---|---|
| A1 | AN4488 Rev 7, PDF | https://www.st.com/resource/en/application_note/an4488-getting-started-with-stm32f4xxxx-mcu-hardware-development-stmicroelectronics.pdf | downloaded by the owner 2026-11-28 |
(Nothing from this PDF page is used.)
(Nothing from this PDF page is used.)
(Nothing from this PDF page is used.)
(Nothing from this PDF page is used.)
(Nothing from this PDF page is used.)
(Nothing from this PDF page is used.)
## Regulator OFF mode (A1 PDF page 7-8, section 2.1.2, Figure 1)
- Only with the internal regulator switched off (BYPASS_REG tied to VDD) the two VCAP capacitors change to two 100 nF decoupling capacitors; with one VCAP pin, a single 100 nF. This is not the normal case and is not used for the table.
## Power supply schemes (A1 PDF page 9, section 2.2)
- VDD pins: one tantalum or ceramic capacitor for the whole package, at least 4.7 uF (typical 10 uF), plus one 100 nF ceramic capacitor on each VDD pin.
- VDDA pin: two capacitors, 100 nF ceramic and 1 uF (tantalum or ceramic).
- VBAT: with no battery, tie it to VDD through a 100 nF ceramic capacitor (conditional on the battery, so not used for the table).
- VREF+: a separate reference voltage needs 100 nF and 1 uF on that pin; otherwise it follows VDDA (optional, not used for the table).
- VCAP1 and VCAP2 with the regulator enabled: 2 x 2.2 uF low-ESR (under 2 ohm) ceramic, one on each pin; on packages with only VCAP1, a single 4.7 uF low-ESR (under 1 ohm) ceramic instead.
## Figure 2 notes (A1 PDF page 10)
- The footnotes of Figure 2 repeat the VREF+ pair (100 nF and 1 uF) and the single 4.7 uF on VCAP1 when VCAP2 is absent.
