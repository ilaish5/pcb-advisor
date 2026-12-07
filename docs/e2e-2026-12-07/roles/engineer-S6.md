## Video highlights
S6-06-routing-24-of-35.jpg | Router progress visible: 24 of 35 nets routed, round 8, no timeout.
S6-09-route-rejected-346.jpg | All 35 nets routed, only 3 connections open, yet rejected as "346 silk problems".
S6-13-agent-cannot-see-nets.jpg | Agent says the routed-net count is "not on record"; altium-log has it.
S6-15-drc-result-287.jpg | Unrouted board DRC: 287, "171 JLC-reject", 11 of them borderline mask slivers.

# Engineer review, S6 (Routing and DRC)

Scope: the system's behaviour in the browser and the project data behind it (board-log.jsonl, altium-log.jsonl, ledger.json,
turns-log.jsonl), plus the product code that produced the messages (read only). Altium documents were not opened (Alti covers them).

## What the system actually did (from the data)
- 04:29:21 import-rules: created MinimumAnnularRing_PTH, MinimumAnnularRing_Via, SilkToSolderMaskClearance_JLC, BoardOutlineClearance,
  HoleToHoleClearance_PTH, ViasUnderSMD; updated 7 (altium-log.jsonl). The UI said "6 added, 7 updated" (S6-08), which is correct.
- 04:33:21 route-pcb (altium-log.jsonl): **routed 35 of 35 nets, failed: [], 621 tracks, 139 vias**. Altium DRC before vs after the route:
  Un-Routed Net 158 -> **3**, Clearance 0 -> 0, Short-Circuit 0 -> 0, Width 0 -> 0. Its only problem was "Altium's design rule check
  reports 3 un-routed connections". keep_partial false, so the file was restored (sha256 41442b1b32fc, matching the board-log route and
  drc entries; the restore claim is true).
- 04:36:55 Check board on the restored, unrouted board: 287 = Un-Routed 158 + Annular Ring 4 + Mask Sliver 115 + Silk-to-Mask 4 +
  Silk-to-Silk 4 + Board Clearance 2. The banner (S6-15) matches the board-log exactly.
- Classes: 171 JLC-reject = 158 un-routed + 11 slivers below 0.10 mm (3.87 mil = 0.098 mm, J1) + 2 Board Clearance (text H3/H4);
  108 JLC-accept = 104 slivers at 0.118-0.148 mm (J1, U1, U4) + 4 J1 annular rings; 8 cosmetic = the silk lines. Arithmetic checked.

## Findings
- [BLOCKER] A routed board that met every electrical gate except 3 open connections was thrown away, and the student was not offered
  the partial result: altium-log 04:33:21 (35/35 routed, failed [], clearance/short/width 0 new, un-routed 158 -> 3) vs S6-09 (only
  "See the problems in Findings", "Route again", "Dismiss"). `scripts/route_outcome.py:96-97` ranks kind "drc" (any new DRC line,
  including silk) above "open_nets", and `route_outcome.py:170` offers "Route the rest and leave the failed nets open" only when the
  kind is open_nets, so the one useful action was hidden. The stage ends with no routing on the board; widths, USB pair and planes
  could not be checked. "Route again" was not tried by the student, so whether a second run differs is untested (same inputs, likely the
  same result).
- [WRONG] The rejection names the wrong cause. Title "Route rejected: 346 new problems", cause "Silk To Solder Mask ... and 331 more
  pairs" (S6-09, F-013 in ledger.json). The bridge does not reject on silk at all (`scripts/altium/bridge.py:3253-3261` checks only
  un-routed, clearance, short and width); the real rejecting problem was 3 un-routed connections, which appears only as an "also:" tail
  in the details (S6-10). The 346 are new silk-to-mask lines that the system's own classifier calls cosmetic
  (`scripts/readiness.py:23,35`) and that come from the 139 new vias and tracks meeting silk under the just-imported 6 mil
  SilkToSolderMaskClearance_JLC rule. The student and the agent both concluded "silk is the problem" (C110, C111, S6-13).
- [WRONG] The next-step text is wrong for this case: "Move the parts named above, then route again" (S6-10, F-013;
  `route_outcome.py:154`). No part is named, only coordinates, and moving parts does not fix silk over via openings or the 3 open
  connections.
- [WRONG] The 3 un-routed connections are never named. The route record has failed: [] and no saved_open list (altium-log 04:33:21);
  the UI, F-013, F-014 and the agent all say "3 un-routed connections" with no net or pads. The router said every net was done while
  Altium found 3 open connections, and the system does not report that disagreement.
- [WRONG] The chat agent told the student the routed-net count "is not on record" (S6-13; F-015 detail: "I looked for both and neither is
  on record"). The 04:35 turn (turns-log.jsonl) ran only `introspect.py outputs` and `introspect.py errors 3`, never the route record,
  which lists 35 routed nets, 0 failed, 621 tracks and 139 vias. Its claim that the clashes are "designators and outlines over pads"
  is also unsupported: the new lines are silk against new route tracks and vias (S6-09 pairs: "track ... and via at ..."). It refused
  rather than invented numbers, but a refusal the record contradicts is still wrong.
- [WRONG] DRC class: Board Clearance on silk text (text H3, text H4, F-023) is counted as JLC-reject (by measured 0 mm < 0.2 mm,
  `readiness.py:78-79`). Silk text crossing the outline is a cosmetic issue (the fab clips silk); the same file classes every other silk
  rule as cosmetic. It inflates the 171 and will block "ready" for a silk label. The text placement itself comes from the system's
  own hole placer (H3/H4 placed as parts by the tool).
- [WRONG] Ledger flags disagree with the classifier: F-019 (4 J1 annular rings, 7.874 mil = 0.2000 mm) is stored with
  jlc_reject: true (ledger.json), while the classifier puts all 4 in JLC-accept (0.20 mm >= the 0.15 mm multilayer minimum,
  `readiness.py:41`). F-020 is likewise flagged jlc_reject for 115 lines of which 104 are JLC-accept. The banner says 108 accept, and
  the findings treat them as rejects. The student read it as "119 JLC-reject items on J1" (C113).
- [FRICTION] The imported "JLC rules" are the JLCDFM warning preset (annular ring 8 mil, mask sliver 6 mil, `jlc-limits.md:21,26`),
  stricter than the minimums the classifier uses, so 108 lines the system itself calls JLC-accept appear as open findings with
  "Done, check again / Accept with a reason" (S6-15, S6-16). The 4 annular-ring lines fail by 0.0032 mm (0.2000 mm vs 0.2032 mm),
  on the vendor's own EasyEDA footprint for C165948. The 11 J1 slivers at 0.098 mm are on the same vendor footprint; a footprint-origin note
  ("library footprint, at the fab limit") is missing (C113).
- [FRICTION] One problem became five ledger items: F-013 (route rejected), F-014 (silk clashes), F-015 and F-017 (the same "Next: hide
  or move the silk text" sentence, F-015's detail holds raw chat text), F-016 (not-automated limit) (ledger.json; S6-11, S6-12).
- [FRICTION] Progress: router rounds and net counts were shown (S6-04 1/35, S6-05 19/35, S6-06 24/35), then after round 8 the bar showed only
  "Altium is working" for about 1-1.5 min with no count (S6-07, C109). Nothing timed out (good, about 4 min of routing). The last
  router count (24/35) contradicts the final record (35/35); the student never learned that routing actually finished.
- [FRICTION] Two un-routed counts with no explanation: the route says "3 un-routed connections", Check board says 158 (C112). Both
  are correct (after routing vs the restored board), but the page does not say which board each number describes.
- [COSMETIC] Coordinates in F-013/F-014 and the rejection banner are mils with no unit, e.g. "(1901.575, 1842.52)" (S6-09, S6-11).

## Correct and verified
- The restore claim is true: the same sha256 41442b1b32fc in the route and later drc records, and un-routed returned to 158.
- The Check board banner counts and class totals match board-log.jsonl line for line (checked above).
- "Importing the JLC rules: 6 added, 7 updated" matches the bridge log.
- "90 ohm / differential pair routing: Not automated" is said before routing (S6-03); the route log shows USB_DP/DM/CON_DP/CON_DM
  drawn as ordinary 0.2032 mm tracks, consistent with that statement.

## Not verified (nothing reached the board)
- Track widths vs current: only in the discarded route record (+5V and +3V3 0.3 mm, others 0.2032 mm). For the 500 mA (assumed) VBUS
  requirement, IPC-2221 external 1 oz with a 10 C rise gives about 1.0 A for 0.3 mm, so it looks adequate. The tracks were never on the board.
- GND/PWR inner planes: the route record has no planes key and lists GND as routed with 0.2032 mm tracks; whether the planes were
  drawn and joined cannot be told from the web data (Alti).
- USB pair length/skew and plane connections: nothing to inspect after the restore.

## Run note (not a system finding)
- S6 chat turns ran on engine claude_code / sonnet (turns-log.jsonl 04:24-04:35; footer in every S6 screenshot), not Antigravity as
  the stage plan says. No Settings switch is logged at the S6 start. Agent behaviour in S6 was not tested on Antigravity.
