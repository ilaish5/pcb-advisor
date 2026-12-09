## Video highlights
S6-21-answer-cant-do-either | System promises USB D+/D- "side by side"; in Altium they are not.
S6-32-routed-138-drc | Router result: 35 nets, 662 tracks, 138 vias, GND/+3V3 planes, 0 open.
S6-47-drc-still-11-to-fix | The J1 mask rule the agent prescribed changes nothing: still 11 slivers.

# ALTI review, S6 (routing + DRC), Final-E2E-4L-R3

Method: saved PcbDoc `C:/Users/Public/Documents/Altium/Final-E2E-4L-R3/Final-E2E-4L-R3.PcbDoc`, read with the system's
`scripts/altium/dump.py --full` (read only). The analysis script is `RUN/alti/s6_analyze.py`. `bridge.py status` reports Altium
running and the executor ok. The altium MCP tools were not permitted in this session, so I did NOT run a live DRC or pour report.
DRC counts below are the app's (S6-32/S6-47). Everything else is from the saved file.

## What checks out (verified in the PcbDoc)
- Routing: 35 nets, 662 routed track segments (Top 472, Bottom 157, Mid-2 33) plus 24 arcs, and 138 vias. This matches the app's
  "663 tracks, 138 vias" (the 663rd is presumably a no-net outline segment). All 35 nets carry copper. I did not verify "unrouted 0"
  live (no MCP), but every net has tracks or vias.
- Vias: all 138 are the same, 0.61/0.30 mm (24/12 mil), and all are tented on both top and bottom. That fits JLC.
- Planes: one polygon per net. `Mid-Layer 1-GND` on MID1 and `Mid-Layer 2-+3V3` on MID2, each poured as one piece
  (one region with holes). MID1 GND has no signal tracks. GND reaches the plane through 46 vias and +3V3 through 35.
- Power width: +5V is 0.30 mm everywhere (21 segments, Top and Bottom, 3 vias). By IPC-2221 that is about 1 A at 1 oz
  external, so it is fine for the approved 0.5 A. +3V3 is 0.30 mm except 4 segments at 0.2032 mm (pad entries; acceptable).
  Signals are 0.2032 mm (8 mil). The Clearance rule is 6 mil and the Width rule is 5-40 mil.

## Findings
- [WRONG] USB D+/D- are not routed together, and the system said they were (S6-21: "side by side"). Before routing it also promised
  "coupled, or two nets and says why" (C196). In the PcbDoc, USB_DM runs entirely on Top (27 segments, 0 vias). USB_DP drops to
  Bottom for most of its run (14 of 25 segments on Bottom, 3 vias). Where both are on Top, the centre gap is 1.4-1.9 mm, not
  coupled. Lengths: DP 26.56 mm, DM 24.75 mm, a 1.8 mm mismatch. The board has a DiffPairsRouting rule (10 mil), but there is no
  differential-pair class/object for USB_DP/DM, so the router treated them as two ordinary nets. The route record reported none of
  this. The agent's answer "gap/lengths unknown" (S6-39) was honest, but the system could have measured it from the PcbDoc as above.
  Electrical impact is small (the STM32F411 is USB Full-Speed, 12 Mb/s), but a false claim about the user's stated requirement
  is the worst kind of finding here.
  Generic cause: the router has no diff-pair mode, and the route summary has no per-pair geometry check.
- [WRONG] The +3V3 "plane" on MID2 carries 33 signal track segments from 9 nets (SPI1_SCK 6, IMU_INT1 5, SWDIO 4, SPI1_MOSI 4,
  IMU_INT2 4, BOOT0 3, SPI2_MOSI 3, SPI1_MISO 2, SD_CS 2). The pour is still one piece, but it is slotted by these routes. The
  student asked for a PWR plane, and the system reported "planes GND/+3V3" without saying the router also uses L3 as a signal layer
  (C202 saw the purple tracks and was not told why). Generic cause: the router counts the inner plane layer as a routing layer and
  does not report it.
- [WRONG] The J1 mask fix the agent prescribed did nothing, and the system did not catch that (C198). The PcbDoc does hold
  `J1_USBC_MaskExpansion`: InComponent('J1'), 0.7874 mil = 0.02 mm, priority 1, ahead of the global `SolderMaskExpansion` 2 mil at
  priority 2. On paper that is correct: J1 signal pads are 0.30 mm wide on a 0.50 mm pitch, so 0.20 mm of copper gap minus
  2 x 0.0508 mm gives the 0.098 mm dam DRC reports. With 0.02 mm it would be 0.16 mm, which passes the 6 mil
  MinimumSolderMaskSliver rule. DRC is unchanged, so most likely the J1 pads carry a manual (pad-level) mask expansion that
  overrides rules. I could not verify this: dump.py does not export per-pad mask expansion. The system applied the rule, said
  "1 added", and never checked whether it worked.
  Generic cause: there is no before/after DRC delta when a rule is added, and the importer probably keeps library pad mask overrides.
- [WRONG] The "11 JLC-reject" label rests on an unsourced limit (C199). The rule the DRC actually fails is the board's
  MinimumSolderMaskSliver of 6 mil (0.152 mm). The 0.1 mm "JLC minimum" the agent quoted has no source (the agent admitted this
  in S6-51). The slivers are real (0.098 mm, 11 dams between J1 A5-B8 / A1B12-B1A12 pads). Whether JLC actually rejects them is
  unverified, so the S8 producer should check them in JLC DFM. The global 2 mil expansion that creates them came from the app's
  own JLC preset (S6-13).
  Generic cause: the preset applies a blanket expansion with no fine-pitch (0.5 mm) exception.
- [FRICTION] Layer names stay MID1/MID2. The student's stackup was Top/GND/PWR/Bottom, and the system said it cannot rename layers
  (S6-21). Gerber layer names will read Mid-1/Mid-2, so the fab notes must map them.
- [FRICTION] The rule `J1_USBC_MaskExpansion`, which has no effect, now stays in the PcbDoc (no effect, but it adds clutter and
  misleads). The system did not offer to remove it.
- [COSMETIC] Three findings (F-030, F-032, F-033) cover the same J1 slivers (C200).

## Not verified (no live Altium/MCP in this session)
A live DRC run, a live unrouted count, a repour plus pour report (islands/slivers after the latest DRC), and per-pad mask on J1.
The app reports DRC 138: 11 sliver, 15 silk-mask, 2 silk-silk, 4 annular ring, 2 board clearance. I did not check them individually.
The 2 board-clearance hits are probably the J1 shell at the left edge (J1 sits at x 28.5-33.5 mm, board edge at 25.4 mm); unverified.

## Process note
I created `C:/Users/Public/altium.lock` ("alti"), but this session's permissions blocked deleting it. The orchestrator must
delete it. I sent no commands to Altium besides `bridge.py status`.
