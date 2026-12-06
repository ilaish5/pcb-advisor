## Video highlights
S4-52-final-sheet03-crystals-j3 | The app preview shows a resistor; Altium actually drew a crystal.
S4-41-main-not-drawn-warning | The MCU sheet was refused, yet the banner opens like a success.
S4-44-three-sheets-drawn | After the split, all 50 parts and 217 pins match the netlist.

## Alti review, S4 (Schematic)

Verdict: the final three SchDocs are electrically faithful to the project netlist. The problems are in what the system says about them (to-do list, notes stamped on the sheets, preview) and in readability.

### Findings

- [WRONG] F-004 asks the student to check only 11 of the 22 signal nets that cross sheets. Missing, all Main to 02: SPI1_MISO, SPI1_MOSI, FLASH_CS, IMU_CS, IMU_INT1, SD_CS, SD_SCK, SD_MISO, SD_MOSI, I2C1_SCL, I2C1_SDA (netlist/*.json, ledger F-004). A student who finishes the list believes the joins are checked. Likely cause (code not read): the list covers only the nets of the last sheets written; sheet 02 was already drawn.
- [FRICTION] Sheet 02 stamps U5 and U6 alike, "pins accepted by student, not verified", although U6 was confirmed against datasheet page 6 (bom.json basis datasheet_page; S4-32) and U5 was accepted blind. Cause: store.py:3733 marks every "accepted" status as pins_source "student" whatever its basis; draw.py:1043 prints that one wording.
- [FRICTION] The note on sheet 03 is stale: it still says "pins not checked against a datasheet: J3, D1, D2", while netlist/03.json now marks D1 and D2 "library" (J1, J2 with that basis are not listed). The netlist file was re-marked at 15:18:55 (U2 verify), after the 15:08 draw. Nothing says the sheet needs a redraw. D1/D2 still have no datasheet behind them.
- [WRONG] The app preview is not what Altium holds: Y2 is a zigzag resistor in the app (S4-22, still so in S4-52) and a crystal symbol in the SchDoc and in Altium (alti/S4-altium-s03.png). The preview labels it "32.768 kHz 7 pF"; Altium shows the MPN. The student cannot see the Altium sheets in the app (C120). Cause in the preview renderer (code not read).
- [FRICTION] ERC "0 errors, 5 warnings" proves little and the warnings are library noise: of 217 pins 187 are Passive, 23 Power, 7 Input. The 7 Inputs are U3's six pins and U1 BOOT0, and they produce all 5 "no driving source" warnings. U3 is the S3 pin-type defect carried into the sheet (GND and VBUS typed Input). The app gives no explanation (C117).
- [FRICTION] Readability: no wire joins two parts on any sheet. Every connection is a stub with a net label or power port, so crystal and load caps, LED and resistor, USB to ESD to MCU read only by matching names. Correct, but hard for a student or lecturer to review.
- [FRICTION] Main.SchDoc: the GND symbol on U3 pin 2 runs into the label USB_CON_DM and reads "USB_CON_DMGND" (alti/S4-altium-main-j1-u3.png). The system's own offline check found it, plus 5 labels sitting 253-304 mil short of their wire ends (2 on Main, 3 on sheet 02), and the drawing was left that way.
- [COSMETIC] Y1, Y2, D1 and D2 show the MPN instead of 25 MHz, 32.768 kHz, 12/7 pF or red (S3 carry-over). U6 pin 1 prints literally as ~{CS}.
- [COSMETIC] Title blocks on all three sheets have empty Title, Number, Revision and sheet count (alti/S4-altium-*.png).
- [FRICTION] The first draw produced only sheet 02 and refused Main (MCU, USB, power) after about 3 minutes (S4-41). Refusing was right; the netlist should have been fit-checked when written (C112, C114).

### Checked and correct (SchDocs read from disk with scripts/altium/schdoc.py)

- 50 parts, same set and sheet as the netlist and BOM; 217 of 217 pins on the netlist's net; no shorted names, no dangling label or power port. The comparison is my own geometry check (alti/s4_nets.py).
- 24 NC pins in the netlist, 24 No-ERC crosses, exactly on those pins.
- Passive values on the sheets match the BOM; every part has a footprint.
- U1 pad 49 is drawn to GND (closes the S3 open item on how it is connected; not rechecked against the datasheet).
- The text-frame separators show correctly as "|" in Altium.

### F-004: do the nets join across sheets?

Very likely yes. BOOT0 is shown by Altium itself; the other nets are not proven net by net.
- Altium ERC lists BOOT0 with R7-1 and SW2 (sheet 03) together with U1-44 (Main).
- No ports or sheet symbols on any sheet, HierarchyMode=0, so net labels should have project scope.
- Altium compile: 217 pins, 59 nets, no unsaved sheets. This equals 35 named nets + 24 NC pins, consistent with all joins if each NC pin counts as its own net (not confirmed; I could not locate the saved snapshot to compare pin by pin).
- The app could compare Altium's compiled netlist itself and close F-004 (C118). Its mcp-netlist-snapshots file comes from the offline SchDoc reader, not from Altium's compile.

### F-002: stays open

- J3: pins 1-10 are +3V3, SWDIO, GND, SWCLK, GND, SWO, NC, NC, GND, NRST. This matches the ARM 10-pin debug order from my own knowledge only; no document in Sources confirms it.
- SW1/SW2: not proven. The sheets rely on 1-2 and 3-4 being the internally joined pairs (library marks them so; no datasheet stored). In the footprint, pads 1 and 2 share one row and 3 and 4 the other, which does not by itself show what is joined inside. If the real pairing differs, NRST would sit permanently on GND, or BOOT0 permanently on +3V3.
- D1/D2: pin 1 = A, pin 2 = K in the downloaded EasyEDA model, and the netlist follows it. Physical polarity not proven, no datasheet stored.

### Unverified

- IC pin maps against datasheets were not redone here (S3 covered the library names); U3, U4, J3 and the design choices were not rechecked.
- The first-draw and redraw behaviour is taken from altium-log.jsonl and the screenshots, not observed.

### Method

- Held C:\Users\Public\altium.lock from 15:23:58 to about 15:36:50 local, then removed it. bridge.py status (read only) ran once before the lock. Used the already running Altium; started and killed nothing there.
- Altium actions (altium MCP): offline check_schematic on 3 sheets; 3 screenshots (focus switched, then restored to the home page); one in-memory compile (compare_netlist, snapshot "alti-s4" kept in the MCP server's own store). Nothing saved: SchDoc and PrjPcb times are still 15:01-15:08.
- Scripts and exports are in alti/ (s4_*.py, S4-*.svg from preview_sch.py, S4-altium-*.png). The PNGs carry a Chrome taskbar thumbnail over the bottom edge.
- One slow file search of mine ran past its time limit and I stopped it.
