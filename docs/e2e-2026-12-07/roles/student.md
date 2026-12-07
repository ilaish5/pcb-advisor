# Student action log - rerun 7/12

| time | stage | action | result | screens |
|---|---|---|---|---|
| 10:30 | 3 | Opened project Final-E2E-4L-R2 from the project list (app started on "demo") | BOM page shown, 24 lines | S3-01-bom-start |
| 10:31 | 3 | Settings > Engine: chose Antigravity CLI | "Saved", model Gemini 4 Hydrogen (High); chat footer still old text | S3-02-settings, S3-03-engine-antigravity |
| 10:32 | 3 | Clicked BOM, then "Build library" | "Building..." with no progress; after ~70 s: "Library built: 24 of 24 lines, IntLib installed in Altium. 2 lines have library issues" | S3-04..S3-08 |
| 10:36 | 3 | Clicked J3 Pins icon, Symbol, Footprint tabs | Pins: datasheet may be another part; symbol 2x5 odd bottom/even top; footprint 10 pads pitch 1.27, pin 1 marked | S3-10..S3-12 |
| 10:40 | 3 | Opened J3 row panel, Pins of J3, datasheet link | Pins 1=3V3 2=SWDIO 3=GND 4=SWCLK 5=GND 6=SWO 7,8 none 9=GND 10=NRST (matches ARM 10-pin Cortex Debug); datasheet = Amphenol mechanical drawing | S3-13..S3-15 |
| 10:46 | 3 | Opened J1 panel, Pins of J1 | 16 pins: A5 CC1, B5 CC2, DP/DN pairs merged, VBUS, GND, SBU unconnected, shield EH to GND: matches USB-C | S3-17-j1-pins-table |
| 10:48 | 3 | Opened U5 panel, BME280.pdf, scrolled to page 38-39 | App pins 1 GND 2 CSB(3V3) 3 SDI(SDA) 4 SCK(SCL) 5 SDO(GND) 6 VDDIO 7 GND 8 VDD = Table 35 I2C column; SDO to GND = address 0x76 | S3-17..S3-20 |
| 10:55 | 3 | J3 panel > "Confirm pins": dialog with PDF + pin table; checked pin 1/3 marks and the Cortex Debug order; clicked "Pins match" | Toast "Pins confirmed", J3 "Checked by you" | S3-21, S3-22 |
| 10:58 | 3 | J1 row > "Confirm pins": datasheet table (A5 CC1, A6 DP1, A7 DN1, A8 SBU1, B5 CC2, B6 DP2, B7 DN2, B8 SBU2, VBUS, GND) equals app list; clicked "Pins match" | Pins confirmed | S3-23..S3-25 |
| 11:00 | 3 | Back to top of BOM | Banner still "2 lines have library issues"; 5 parts wait (J2,Y1,Y2,D1,D2,SW1,SW2); no red icon. BME280 left as "Accepted risk" (pins match Table 35). Did not press Confirm all, did not press Next: Schematic | S3-26 |
| 11:20 | 3 | Fetch datasheets (top), then J2 > Get datasheet, Confirm pins (13 pins; pads Cd 8..1; GND shell 10-13; 2 pegs not pins) > Pins match | J2 Checked by you | S3-27..S3-30 |
| 11:26 | 3 | Y1 > Get datasheet, Confirm pins; crystal #1/#3, GND #2/#4 equals app > Pins match | Checked by you | S3-31..S3-33 |
| 11:31 | 3 | Y2 > Confirm pins > "Accept on your word": typed reason; later Revoke and preset | Accepted risk both times | S3-34..S3-36, S3-48 |
| 11:36 | 3 | D1/D2 > Confirm pins, page 2: terminal 1 anode, 2 cathode = app > Pins match; SW1/SW2 (A-B, C-D pairs) > Pins match | Checked by you, note filled by app | S3-37..S3-41 |
| 11:42 | 3 | U5 > Revoke, Confirm pins at p.38/p.39 > Pins match | Checked by you | S3-42..S3-45 |
| 11:48 | 3 | Sources > Add > From URL (looked for ARM Cortex Debug doc), cancelled; Build library again | J3 reference not added; banner unchanged | S3-46..S3-50 |
| 11:55 | 4 | Clicked Next: Schematic (page shows 3 sheets from 29 Nov), Draw in Altium, "Replace the existing drawing" | Altium drew 50 parts, 35 nets, 3 sheets; warning A3 sheets | S4-01..S4-05 |
| 12:00 | 4 | Check in Altium (~50 s) | ERC 0 errors, 5 warnings (BOOT0, USB nets no driving source); offline 6 drafting findings (labels short of wires) | S4-06, S4-07 |
| 12:05 | 4 | Read sheets 02, 03, Main by eye | Crystals C18/C19 18pF for 12pF Y1 and C20/C21 6.8pF for 7pF Y2 reasonable with stray 3-5pF; NRST: SW1 to GND, C10 100nF, J3 pin 10; BOOT0: R7 10k to GND, SW2 3V3; BOOT1 R11 10k; R1/R2 5.1k on CC1/CC2; USBLC6 pins 1/3 to J1 side, 4/6 to MCU PA11/PA12, 5 to 5V; AP2112K EN to 5V, C15 4.7uF C16 1uF in, C17 22uF out; VDD C1-C4+C13, VCAP1 C12 4.7uF, VDDA C11 1uF+C22 10nF | S4-07, S4-08 |
| 12:10 | 4 | Clicked chat chip "Check the power and ground connections" | 4 min 10 s; answer: nothing to fix, all connections match datasheets, J1/J3 not checked against text; F-006 | S4-09..S4-13 |
| 12:20 | 4 | Left F-004 Open (needs Alt+Click in Altium), nothing else fixable on the page; did not press Next: Layout | Stage ends | S4-08 |
| 13:05 | 4 | Schematic > Findings > F-002 "Open it again", "I did it", typed evidence (J3 pin table vs Arm 10-pin order from memory; Amphenol drawing only numbering) | F-002 Accepted with that text | S4-15..S4-17 |
| 13:10 | 4 | F-004 left Open (no Altium Alt+Click done; ERC not counted as proof) | still Open | S4-17 |
| 13:15 | 4 | BOM > J1 panel > opened TYPE-C-31-M-12.pdf, checked table A5/B5 CC, A6/B6 DP, A7/B7 DN against app pins; wrote it in J1 Note | J1 Checked by you, Note filled; shield EH 1-4 not in table | S4-18, S4-19 |
| 07/12 S5 | S5 | Layout: Set board to 50x50 mm, then Place parts (about 2 min, Altium working) | "50 parts placed, outline kept, saved and checked against the netlist"; header now 4 copper layers; 3 warnings: Y2 8.1 mm from U1 pin 4 (limit 5), U1 2 of 5 supply pins no cap within 3 mm (pin 24 VDD, 9 VDDA), mounting holes H1-H4 not in schematic (answer No to Update PCB removal) | S5-01..S5-09 |
| 07/12 S5 | S5 | Tried to judge placement in the board preview | preview is a 40 px strip, unusable (C98) | S5-10, S5-13 |
| 07/12 S5 | S5 | Pressed Hold J1 there, Hold J2 there | rows vanished silently; preview became large; Fit shows 50x50 board, 4 corner holes, USB-C-like part at top edge, microSD at right | S5-14..S5-17 |
| 07/12 S5 | S5 | Place parts again after Hold J1/J2, chose "Replace the existing placement" | after ~1.5 min: "The parts cannot be placed: J1: no room for the connector on an edge of the board" (C103) | S5-18..S5-20 |
| 07/12 S5 | S5 | Asked the agent in chat what state the board is in; picked "Right edge" for J2 | agent: board still has earlier placement (J1 top, J2 right, 0.5 mm gaps), 50 parts, not routed; constraint chip "Save to confirm" with no Save button (C104) | S5-21..S5-24 |
| 07/12 S5 | S5 | Place parts again, "replace" | failed again with "J1: no room for the connector on an edge" (C105); stopped; first placement stays on the board (J1 top, J2 right, 50 parts, 3 warnings, not routed) | S5-25, S5-26 |
| 07/12 S5-fix | S5 | Asked the agent to place Y2 closer and caps within 3 mm of U1 pins 24 and 9 | agent: cannot move one part, move them in Altium and press Done; added F-009/F-010; F-007/F-008 stay Open (C106) | S5-27, S5-28 |
| 07/12 S5-fix | S5 | Collapsed "What the tool does not do", Fit + wheel zoom on preview | preview big enough; ESD U3 is about 6-7 mm below the USB-C pads with R6/R8 between; J1 on top edge | S5-29..S5-32 |
| 07/12 S5-fix | S5 | Asked agent to drop left-edge holds, hold J1 top and J2 right | agent put them in the Idea draft as proposals (not saved); also added requirement change "Cable edge" and F-012 (C107) | S5-34 |
| 07/12 S5-fix | S5 | Idea page: Accept J1 top, Accept J2 right, Save | Saved version 6; Layout no longer shows the left-edge block | S5-35..S5-39 |
| 07/12 S6 | S6 | Idea: Confirm again | confirmed 7 Dec, button became Next: BOM | S6-01, S6-02 |
| 07/12 S6 | S6 | Layout: Route board; watched progress about 5.5 min | JLC rules 6 added 7 updated; 1 of 35 nets round 1, 19 of 35 round 5, 24 of 35 round 8; then bare "Altium is working"; then "Route rejected: 346 new problems", restored from backup (C109, C110) | S6-03..S6-09 |
| 07/12 S6 | S6 | Opened F-013 details, asked the agent what the router completed and how to get the route accepted | F-013 lists silk-to-mask pairs + "3 un-routed connections"; agent: cannot see net count, silk is a job for me in Altium; added F-014..F-016 (C111) | S6-10..S6-13 |
| 07/12 S6 | S6 | Check board (~45 s) | DRC: 158 un-routed, 4 annular ring (J1), 115 mask sliver (J1), 4 silk-mask, 4 silk-silk, 2 board clearance (text H3/H4) = 287; 171 JLC-reject (C112-C114); findings F-018..F-023 | S6-14..S6-16 |
| 07/12 S6 | S6 | Not done: USB pair, power widths, GND/PWR planes check | board has no routing (route rejected and restored), so nothing to inspect | - |
| 07/12 S6-fix | S6 | Asked agent to route USB/power first | cannot set net order or silk clearance; Route board only router (C115) | S6-17, S6-18 |
| 07/12 S6-fix | S6 | Route board again (~6.5 min, segments, round 7) | rejected: 228 new problems, same cause, board restored (same hash) (C116); board still unrouted | S6-19..S6-23 |
| 07/12 S6-fix | S6 | F-019: Accept with a reason (ring 0.2 vs fab 0.15 from Rules page) | app asked "The fab may refuse... Make it anyway?"; I pressed Cancel; F-019/F-020 stay open (C117) | S6-24, S6-25 |
| 07/12 S6-fix | S6 | USB pair, power widths, GND/PWR plane connectivity check | not possible: board unrouted (second route also rejected) | - |
| 07/12 S7 | S7 | Outputs page: read gates | "Not made again yet: unrouted nets (DRC 158)"; DRC 287 (171 JLC-reject) with "Make anyway (171 JLC-reject)" which I did NOT press; 3 open conditions; Checked by you (12); Accepted risks (1) = Y2 (C119-C122) | S7-01 |
| 07/12 S7 | S7 | Export > BOM (JLC) | exported, file opened; C10 on the 100nF line (C1-C10,C24,C25), C11 on the 1uF line (C11,C16): different values, so correctly not on one line (C123) | S7-03..S7-05 |
| 07/12 S7 | S7 | Export > Pick and place (CPL) | exported with 2 s red notice (placement preview check); CPL and placement.json created; CPL opened (C123) | S7-06..S7-08 |
| 07/12 S7 | S7 | Export > Gerber zip for JLC | blocked: "Not made yet: the board has unrouted nets (DRC Un-Routed 158, 1 open)..."; drill and Gerbers not made | S7-09 |
| 07/12 S7 | S7 | Generate OutJob | OutJob made, "copy it into your Altium project folder" (C124); Generate outputs in Altium stays greyed | S7-10, S7-11 |
