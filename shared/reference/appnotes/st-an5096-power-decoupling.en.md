# ST AN5096 STM32G0 power supply decoupling (summary)

> Source: ST application note AN5096, "Getting started with STM32G0 MCUs hardware development", Rev 4 (December 2025), 35 pages, downloaded by the owner from st.com 2026-11-28. Summary in our own words; the note itself is copyrighted and is not copied. Pages of this file (form-feed breaks) are numbered like the PDF pages they summarize: page 3 here is PDF page 3, and so on.

## Sources
| ID | Page | URL | Read |
|---|---|---|---|
| A1 | AN5096 Rev 4, PDF | https://www.st.com/resource/en/application_note/an5096-getting-started-with-stm32g0-mcus-hardware-development-stmicroelectronics.pdf | downloaded by the owner 2026-11-28 |
(PDF page 2 of AN5096 is the table of contents; nothing from it is used.)
## Power supply scheme, STM32G0 (A1 PDF page 3, Figure 1 and its note)
- Figure 1 "STM32G0 Series power supply" marks the VDD supply with "1 x 100 nF + 1 x 4.7 uF": one 100 nF ceramic and one 4.7 uF capacitor.
- The note under the figure: each supply pin pair (VDD/VDDA with VSS/VSSA) must be decoupled with ceramic capacitors, placed as close as possible to the pins, or below them on the underside of the PCB.
- The figure also draws "100 nF" and "1 uF" next to the VDDA / VREF+ area; which pin each belongs to is not stated in the text, so it is not used here.
- VBAT range 1.55 V to 3.6 V is given; no decoupling value is stated for VBAT.
- Sec. 5.4 (PDF page 25) repeats it: a supply pair is decoupled with 100 nF ceramic and about 4.7 uF.
- The reference design BOM (PDF page 29) lists one 4.7 uF "used for VDD" as a mandatory part, which is why the 4.7 uF is entered once per device.
## Power supply for devices with VDDIO2 (A1 PDF page 4, Figure 2 and its note)
- Figure 2 "STM32G0 Series power supply for devices supporting VDDIO2" repeats Figure 1 and adds a 100 nF capacitor on VDDIO2.
- The note: the VDD/VDDA/VDDIO2 pairs (with VSS/VSSA) must be decoupled with ceramic capacitors close to the pins.
- VBAT: if no battery is used, connect VBAT to VDD (no capacitor value stated).
