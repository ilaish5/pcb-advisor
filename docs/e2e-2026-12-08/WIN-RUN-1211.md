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
| W7 | U05 | PASS | "Still working... 5 s" pill during Apply rules; the step line also shows its own timer (two timers at once). | - |
