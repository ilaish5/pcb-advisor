# Windows/Altium live run, 11/12/2026

Board: `WinChk-1211`, a copy of Final-E2E-4L-R3 (routed, 4 layers). PCB_ADVISOR_HOME `C:\Users\ilaish\pcb-home-1206`. Altium 26.8.1.
Server: `pcb.py serve --port 8931`, Chrome (Windows). Findings marked FIXED were fixed in this session (test first, live re-check).

## Findings

| # | Check | Result | What happened | State |
|---|---|---|---|---|
| W1 | R03/R05 | FAIL, then fixed | After Apply rules (mask expansion 2 -> 0 mil), DRC still showed 102 slivers at U1/U4 (0.5 mm pitch, 0.28 mm pads: 8.7 mil gap at 0 mil, so no sliver is possible). Cause: Altium caches each pad's rule-driven mask expansion; a scripted rule change does not refresh it (dominant rule 0 mil, `Pad.SolderMaskExpansion` still 0.0508 mm). Same cause as R05 (J1 rule "no effect"). No pad had a manual mask setting (0 of 215). Refreshing the pads dropped the DRC from 106 "OK at JLC" + 37 cosmetic to 4 + 17. | FIXED: bridge command `MASKSYNC` after the rules, before the save; live: pads at 0 after Apply rules |
| W2 | R04 | FAIL, then fixed | A mask expansion change gave no effect line at all (the expansion rule has no violations of its own). | FIXED: `rule_effect.DRIVES` judges it by the sliver and silk-to-mask counts |
| W3 | R06 | FAIL, then fixed | Apply rules with a Differential pair extra rule: "Altium refused a step: script exception at step 1: (last step: > RULE)". `MinGap/MaxGap/PreferedGap` do not exist; the gap is `MinLimit/MaxLimit/MostFrequentGap` (confirmed by reading the rule in Altium). Widths `MinWidth[L]` etc. are right. | FIXED: live, the board's rule reads gap 8 / width 6 mil on every layer |
| W4 | R06 | FAIL (open) | After the diff pair rule was written onto the board's own rule `DiffPairsRouting`, the Rules page says "1 missing from the PcbDoc: DiffPair_6_8" forever: the missing check looks for the extra rule's own name. | open, portable |
| W5 | Rules diff | FAIL (open) | `SolderMaskExpansion_Via` (preset 2 mil, tenting) is never written by the script on purpose (the tool tents its own vias, A50), yet the Rules page keeps "1 differ on your board" after Apply rules, with "direction cannot be judged". The student cannot clear it. | open, portable |
| W6 | R04 text | note | The first Apply rules said only "Worse: Silk To Solder Mask Clearance shows 33 violations (was 15)", which comes from the stale mask cache plus the 6 -> 7 mil silk rule; with W1 fixed it reads right. | - |
| W8 | Outputs chip | FAIL (open) | With 96 JLC-reject DRC items on a routed, checked board, the Outputs "Needs you" chip reads "Not made again yet: waiting for the board (route and check it)"; only its opened text says the real reason (96 violations JLC would reject) and offers Make anyway. | open, portable |
| W9 | G05/G06/G08 | PARTIAL | Make anyway (96 JLC-reject) then Generate: no refusal, files "Made with accepted risks" (PASS). Order note: "made anyway on the student's decision: JLC-reject items (time)" with no rule counts (manifest `made_anyway.open_by_rule` is `{}`); "Open DRC items" still says "119 open ... Minimum Solder Mask Sliver 96" (the made-anyway items are still counted); "Accepted risks" lists none. | open, portable |
| W10 | T14 | FAIL | Manifest: D1, D2, J1, J2 are under `unverified` AND `verified_by_library_model`. | open, portable |
| W11 | U12 | FAIL | No way to reach the Gerber viewer: View shows only for .GTL/.GKO files in exports/, but Altium writes the Gerbers to "Project Outputs for X/Gerber" (listed as a folder row, no View) and exports/ holds only the zip, which opens as "No preview for this file". | open, portable |
| W12 | Findings | FAIL (open) | F-030 "DRC Minimum Solder Mask Sliver: 96 violations" (now all at U1) still carries the old J1 note ("J1 USB-C library footprint: 0.098 mm dams; J1 mask rule had no effect ..."); F-032/F-033 still say the J1 pads have a manual mask setting, which is false (0 of 215 pads). A finding's earlier note is kept when the violations behind it change. | open, portable |
| W13 | Outputs layout | note | With the file preview open beside the list (1036 px window), the file names wrap one or two letters per line ("WinC / hk-1211 / _BOM"). | open, portable |
| W7 | U05 | PASS | "Still working... 5 s" pill during Apply rules; the step line also shows its own timer (two timers at once). | - |
