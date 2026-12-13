# Router research 13/12 (branch claude/router-research-1213, head d3df0d6, not merged)
Report: docs/router-research-2026-12-13.md on that branch. Scripts + JSON outputs: router-research-1213-scripts/ here.
- 4-layer "Route the rest" refusal = false positive: inner_copper counts the tool's own CUTOUT regions (kind 1) on mid1/mid2 around NPTH pegs (J1, J2). No inner tracks existed.
- Behind the gate (by reading): rest draw sends ROUTEBEGIN 0 -> Altium ERR on any board with copper (2-layer too); rest_nets path never calls plan_rest (no rip-up); no repour; mid2 tracks not fixed obstacles (_both(3) == ()).
- BOOT0 at 60x60: U1-44 sealed at the pin (26 cells, 0 via sites); nl3 / via-in-pad / neck do nothing.
- Targeted rip-up (BOOT0 + SD_CD): 13 s, closed, nothing lost. + 5 sealing nets: 30 s. With planes replanned: 18 min, lost I2C_SCL.
- Same placement routed 32/32 once; 70x70 placement has 40% less HPWL (544 vs 907 mm).
- Plan: 5 steps, ~85 lines Python, no Pascal; needs one live check.
