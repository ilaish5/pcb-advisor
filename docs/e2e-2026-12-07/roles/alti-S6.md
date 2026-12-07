## Video highlights
S6-09-route-rejected-346.jpg | Router ran 5 minutes, then the board was restored, still with zero copper.
S6-15-drc-result-287.jpg | Check board says 158 un-routed, so the stage ends with nothing routed.
S6-10-f013-details.jpg | The rejection reports 346 silk and mask problems and not one routed net.

# ALTI S6 (Routing and DRC), Final-E2E-4L-R2.PcbDoc (read from the file, 7/12; Altium not touched)
Method: dump.py --full on the PcbDoc (sha256 41442b1b32fc, equal to the hash in the "Route rejected" note and in the DRC log), board-log.jsonl, student shots S6-01..16. Altium MCP read tools were not used. The focused board is C6.PcbDoc (modified, active) and not ours, and get_unrouted_connections analyzes nets, which could change a document. I took no Altium screenshots (2D top/bottom, inner planes) because there is no routed board to show, and there are no Altium images in alti\. The saved DRC report was not re-run; its numbers come from the app log.

## What exists in the board
- Copper tracks: 0. The 534 tracks are all on overlay, mask or mechanical layers (33: 106, 57: 4, 69: 208, 71: 216), none with a net. Vias 0, polygons 0, regions 0, fills 0.
- So the board is exactly as before the route, which the rejection note claims (hash match). The restore claim is TRUE and verified.
- The six items the brief asked me to check cannot be judged. There is no routed copper, so there is no USB D+/D- coupling or length difference, no power track widths, no via count, no GND/PWR plane connectivity and no acid traps. This stage produced no routing to judge.
- DRC from the log: 158 un-routed (Altium counts 35 nets, 225 pads), 4 annular ring and 115 mask sliver (all J1), 4 silk-mask, 4 silk-silk, 2 board clearance (text H3/H4), total 287. Clearance, short-circuit and width rules show 0 because nothing is routed.

## Findings
- [BLOCKER] Route board produced no copper at all: 5 minutes of routing (24 of 35 nets at round 8) was thrown away, and the board has 0 tracks, 0 vias and 0 pours (file data above, S6-09). The student cannot reach Rules or Outputs with a routed board. The system rejects the whole run when the new-violation count is above a limit, and the cause is silk-to-mask checks that fail regardless of copper. It should keep the routed copper and report the silk issues separately, or ignore pre-existing silk problems when comparing against the baseline.
- [WRONG] The "346 new problems" are not caused by the router: the rejection lists Silk To Solder Mask items at the J1 and silk text coordinates, and the same silk-mask and silk-silk problems appear in the DRC of the unrouted board (4 and 4). The comparison against the baseline therefore mislabels placement and footprint silk as new problems from routing (S6-09, S6-15). It misleads the student into fixing silk by hand before routing.
- [WRONG] Plane and power setup is absent from the board the router ran on: no polygons, no power or ground net class, no differential pair object, and only the generic Width rule (5 / 8 / 40 mil, scope All). There is no 90-ohm differential rule for USB D+/D- and no wider rule for +3V3 or VBUS, and the app says this itself ("does not route differential pairs", S6-09). Routing would therefore give USB and power at the 8 mil default. The system should create the width and pair rules from the idea and board facts before routing, or refuse to call the board routable.
- [WRONG] J1 (USB-C) footprint breaks fabrication rules by itself: minimum annular ring 4 and mask sliver 115 on J1, counted as 119 of the 171 JLC-reject items (S6-15/16, board-log DRC). A footprint made by the system's library stage fails the JLC rules it imported at the start of S6. Library creation should check annular ring and mask expansion against the preset.
- [FRICTION] The progress bar dropped to a bare "Altium is working" for about 1 minute before the rejection (S6-07). No count and no reason is shown for the long wait.
- [FRICTION] After a rejection the system keeps no per-net result (the agent says it cannot read the completed-net count, S6-13), so the student gets neither partial routing nor information on what routed. Save the router result before restoring.
- [COSMETIC] Board Clearance F-023 flags text H3/H4 (hole designators near the edge). The placer should keep those labels inside the board.
- [UNVERIFIED] The note "3 un-routed connections" (F-013) versus "158 un-routed" in DRC (C112) was not reconciled. Altium's count is after restoring an unrouted board, so the 158 is right for this file. I did not recompute it.
