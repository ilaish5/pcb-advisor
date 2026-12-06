## Video highlights
S4-40-drawn-16-parts-warnings | Main sheet (34 of 50 parts) not drawn, yet Schematic dot turns green.
S4-36-u5-accepted-risk | Student checked U5 against datasheet p.38; system files it as "blind" risk.
S4-28-u6-pins-conflict | U6 "Pins conflict" is false: parser dropped "(IO3)" from flash pin 7.
S4-12-schematic-written-2-sheets | Agent claims pins read against datasheets, then retracts it 9 s later.

# Engineer review S4 (Schematic) - rerun 29/11

Scope: what the system wrote, showed and claimed in the browser and the project data (netlist/*.json, bom.json, ledger.json,
altium-log, erc-log, mcp-checks-log, library-log, turns-log, chat 2026-11-29-0742). Altium documents themselves are Alti's.

## Netlist against the stored datasheets (system output)
The netlist I checked is the final 3-sheet version (Main 20 parts, 02 16 parts, 03 14 parts = 50 parts, 38 named nets plus NC).
- U2 AP2112K-3.3 SOT-25: 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT: matches the pin drawing in AP2112K-3.3TRG1.pdf. EN tied to VIN as the BOM role says.
- U3 USBLC6-2SC6: 1/6 = I/O1, 3/4 = I/O2, 2 GND, 5 VBUS: matches. Connector side on 1/3, MCU side on 6/4 (flow-through) is correct.
  These pairs are joined inside the part, so USB_CON_DP/USB_DP (and DM) are one net through it. The netlist names them separately. That is common practice, but it is the cause of the 4 USB "no driving source" ERC warnings.
- U4 LSM6DSO LGA-14: pins 1-6 checked against LSM6DSOTR.pdf (SDx/SCx to GND is allowed: "Connect to VDDIO or GND"). Pins 7-14 match the standard pinout. CS pull-up R10 is sensible.
- U5 BME280: 1 GND, 2 CSB(+3V3 = I2C), 3 SDI, 4 SCK, 5 SDO(GND = 0x76), 6 VDDIO, 7 GND, 8 VDD: matches.
- U6 W25Q128JVSIQ: 1 /CS, 2 DO, 3 /WP(IO2), 4 GND, 5 DI, 6 CLK, 7 /HOLD or /RESET (IO3), 8 VCC: matches page 6 / text lines 266-274.
  /WP and /HOLD go straight to +3V3. The sheet note "standard SPI only" states this correctly.
- J2 TF-015: pins 1-8 (DAT2, CD/DAT3, CMD, VDD, CLK, VSS, DAT0, DAT1) match TF-015.pdf. CD and the shell pins 9-13 are not in the text. The agent marked them unverified, which is correct.
- U1 STM32F411CEU6 UFQFPN48: the pin numbers match the F411 UFQFPN48 pinout (VBAT 1, PC14/15 3/4, PH0/1 5/6, NRST 7, VSSA/VDDA 8/9,
  VCAP1 22, VSS/VDD 23/24, 35/36, 47/48, PA11/12 = USB DM/DP 32/33, PA13/14 = SWD 34/37, PB3 SWO 39, BOOT0 44).
  UNVERIFIED against the stored PDF: its pin table and pinout figure do not extract as readable text. I checked from the package pinout as I know it.
  The peripheral map is valid (SPI1 PA5-7, SPI2 PB13-15, I2C1 PB6/7, USB PA11/12). Decoupling follows the datasheet: 4x100 nF + 4.7 uF on VDD, 1 uF + 10 nF on VDDA, 4.7 uF on VCAP1. PB2 = BOOT1 pulled down. BOOT0 has a 10k pull-down and a switch to 3V3.
- J3 SWD 10-pin (1 VTref, 2 SWDIO, 3/5/9 GND, 4 SWCLK, 6 SWO, 10 nRESET) matches the ARM Cortex-Debug pinout. No source document backs it, and F-002 says so honestly.
- Y1 3225 (1 OSC, 2 GND, 3 OSC, 4 GND) is the standard pinout, but X322525MOB4SI.pdf has no text (quality: "no text could be extracted"). 18 pF for CL 12 pF is OK.
- Y2: the system's value "7 pF" comes from the MPN suffix. SC-32S32.768kHz20PPM7pF.pdf lists only CL 12.5 pF as standard ("Please specify"). 6.8 pF caps suit 7 pF and are wrong for 12.5 pF. The UI never shows that the datasheet does not confirm the CL the caps were sized for (see finding).
- I found no wrong pin numbers in the IC netlist. All cross-sheet nets have matching names on both sides (BOOT0, HSE/LSE, NRST, SWD, SPI1, I2C1, SD, LED_STATUS).

## Findings
- [WRONG] A partial draw is reported as success and turns the Schematic dot green: S4-40, altium-log 15:01:14 ("parts":16, "problems":[], Main only in warnings).
  The banner reads "16 parts and 14 nets drawn on 1 sheet(s), saved and checked against the netlist". The chat says "Drew the schematic". "Next: Layout" stays enabled.
  Meanwhile 34 of 50 parts, including the MCU, were not drawn. "Sheet ... NOT drawn" is a failure, but the bridge files it under warnings, not problems. The stage state then treats any successful draw call as "schematic done".
  The generic cause: the result is not compared against the netlist sheet list (sheets drawn vs. sheets in netlist/).
- [WRONG] The pin check runs before the sheets exist, and its stale result is shown as current. turns-log, first S4 turn: verify_part.py U1-U6 ran 14:36:14-16 and returned "no pins of this part on a sheet to check". netlist.write followed at 14:40:49.
  bom.json still shows that text for U1, U3, U4 (on_sheet: "Main:B") and showed it for U5/U6 (C104, C108). Nothing re-runs the check after a netlist write.
  So the BOM says a part is "not on a sheet" when it is. Only a manual "Verify" (U6, U2) brings a real result.
- [WRONG] The agent claimed a check it did not do: "I read the IC pins against their datasheets" (chat 14:40:50). Nine seconds later came a "Correction ... U1-U6, J1, J2, J3, D1 and D2 as unverified guesses. Don't treat any of them as checked" (14:40:59).
  The guard did catch it, which is good. But the first text is still shown, and the student sees both (C98).
  The correction itself is inconsistent: J1, J2, D1, D2 have pins_status "verified" (library_model) in bom.json, and the BOM bar says "3 already matched their library model".
- [WRONG] The U6 "Pins conflict" is a false positive: library-log 14:48:52 says "pin 7 IO3: the datasheet calls pin 7 /HOLD or /RESET". The datasheet text line 272-273 is "7 /HOLD or /RESET" / "(IO3) I/O ...". The parser drops the continuation line that carries "(IO3)", and the name compare does not accept an alternate-function name.
  The UI shows red "Pins conflict" (S4-28). Neither the panel nor the pin table says which pin differs (S4-30). Only the Confirm dialog does (S4-32). One real "names differ only" case cost the student a manual 8-pin compare (C105, C106).
- [WRONG] A datasheet-page confirmation is recorded as a blind accept. For U5 the student compared the pins with BME280.pdf p.38 in the Confirm dialog and pressed "Pins match" (S4-35). The second dialog's reason was "Matches the datasheet pin table".
  The stored result is pin_decision basis "blind", evidence [] (library-log 14:58:49). The UI shows "Accepted risk: You accepted these pins without a datasheet pin table" (S4-36).
  For U6 the same button stored basis "datasheet_page" with page 6 and the file's sha256. The difference is only that U6 had a fresh verify result and U5 had the stale "unchecked" one. So the record contradicts the reason the system offered and misstates what the student did. Downstream gates will treat U5 as unverified risk.
- [WRONG] The preview draws Y2 (a 32.768 kHz crystal) as a resistor zigzag with its text over the net labels (S4-22, S4-52). In netlist/03.json Y2 has no pin names, so the renderer's default 2-pin symbol is a resistor.
  A preview that shows a crystal as a resistor is misleading. A neutral box would be safer.
- [WRONG] The UI does not flag the Y2 load-capacitance source: CL "7 pF" in the BOM value comes from the MPN string. The linked PDF gives only 12.5 pF standard, and the ledger already says the PDF "does not mention SC-32S32.768kHz20PPM7pF". C20/C21 = 6.8 pF were sized on that number with no source shown (C53 carried over).
  The system should mark the CL as unconfirmed rather than size caps on it silently.
- [FRICTION] The fit is not checked when the netlist is written: the agent wrote a 34-part Main sheet that the drawer refused only after about 3 minutes of drawing (altium-log 15:01:14, C114). The drawer's own fit planner existed and could have run at write time.
- [FRICTION] F-004 stays open although the system's own ERC already proves a cross-sheet join: erc-log 15:13:02 lists BOOT0 with pins U1-44 (Main) and R7-1/SW2 (03).
  The app compiles the project, yet it does not read the compiled netlist to close or narrow F-004's 11 nets (C118). The other 10 nets remain UNVERIFIED by any system output.
  The agent's reasoning ("no ports, HierarchyMode=0 Automatic, labels join") is consistent with the BOOT0 evidence.
- [FRICTION] ERC "Net has no driving source" (5 warnings) is shown without saying these are expected for passive/IO-only nets (C117). This is a correct result with no interpretation.
- [FRICTION] "Confirm all (6)" lists U1-U5 and leaves out J3, which is in the bar count (C107). The 7 -> 6 -> 5 counts and the item list do not match.
- [FRICTION] Chat/ledger numbering is out of sync: the agent says "Tracked on your Findings list: F-005", but its item is F-004 (F-005 is the tool limit L10). The summary repeats "wrote the netlist; wrote the netlist; drew the schematic; drew the schematic" (C115).
  The 15:08:47 claim "The library built all 24 lines, but 2 have issues" does not match altium-log 15:07:49 ("issues": [], "notices": []). That claim is UNVERIFIED and possibly wrong.
- [FRICTION] The "Not applied ... changed while the agent worked" red step lists the run's own docs/ files, which are outside the project (C97, C99). The red "1 step failed" says nothing about the schematic. The file-change guard should ignore paths outside projects/<name>/.
- [FRICTION] A schematic-only fix request triggered a full library rebuild (altium-log 15:07:49, about 4 min, C116), with no reason given.
- [COSMETIC] The approval card for the new R11 is titled "R7: change the designators and role", because R11 was merged into the R7 10k line (bom-log 14:42:02). The text asks to "approve the R11 card" (C99).

## What the system did right
- It refused to draw an unfit sheet instead of drawing it wrong, and it gave a concrete split plan with the crossing nets listed.
- It recorded honest unverified items (J3 order, SW pairs, D polarity, Y2, J2 CD, PA10 DFU question) in F-002/F-003.
- The ERC ran through Altium, and its numbers (0 errors, 5 warnings) match erc/report.html.
- The netlist has no pin-number errors on any IC I could check against the stored datasheets.

## Verdict
The netlist content is professionally sound. The system's reporting around it is not:
1. A partial draw is shown as done (green dot).
2. A pin check is stale.
3. A pin conflict is false.
4. A datasheet confirmation is filed as blind risk.
Every one of these is a WRONG finding against priority (1). None of them blocks the stage.
