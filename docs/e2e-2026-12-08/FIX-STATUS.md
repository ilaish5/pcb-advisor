# Fix status: cloud round for FIX-PLAN.md (9/12/2026)

> Legend (owner, 11/12): "awaiting live check" never counts as fixed; only a live PASS does.

Branch: `claude/blissful-rubin-6p21wk` (all six lanes merged here, then into `main` at 090266b; CI green: run 48307010401).
Process: one Sonnet fixer per lane (own worktree, branch `fix/e2e1208-<lane>`), Opus review, at most two review rounds, then an orchestrator check (lane tests, special-case and leak scan) before merge.
Windows/Altium checks: `WIN-CHECKS.md` (plus FIX-PLAN section 7).

| Item | Lane | State | Merge | Test | Review | Notes |
|---|---|---|---|---|---|---|
| T01 | A | fixed | 7eaffd2 | test_e2e1208_truth.py | 2 rounds, CHANGES, last pass checked by orchestrator | frames editable; refusal sentence chosen by cause; claim corrected |
| T02 | A | fixed | 7eaffd2 | test_e2e1208_truth.py | as above | |
| T03 | A | fixed | 7eaffd2 | test_e2e1208_truth.py | as above | agent description waits as "proposed" |
| T04 | A | fixed | 7eaffd2 | test_e2e1208_truth.py (node) | as above | Idea citation counts as a source (case-sensitive "Idea") |
| T05 | A | fixed | 7eaffd2 | test_e2e1208_truth.py | as above | agent rules cite jlc_preset / pcb-capabilities with qualifiers |
| T07 | A | fixed | 7eaffd2 | test_e2e1208_truth.py | as above | cause inferred ("don't see" read as stop); not reproduced from the original turn |
| T11 | A | fixed | 7eaffd2 | test_e2e1208_truth.py | as above | new scripts/bom_decoupling.py; partial datasheet data -> "not checked" |
| T12 | A | fixed | 7eaffd2 | test_e2e1208_truth.py | as above | unfinished check -> open Findings item |
| G01 G02 G04 G06 G07 G10 | B | fixed | 8fe1f76 | test_e2e1208_ledger.py | 2 rounds + orchestrator check | |
| G03 | B | fixed | 8fe1f76 | test_e2e1208_ledger.py | as above | stable key; reworded repeat keeps earlier wording |
| G05 | B+H | fixed | lane H commit | test_e2e1208_ledger.py, test_e2e1208_gate2.py | board_state gives text and kind; the tag says "Made with accepted risks" when only Make anyway items remain, "Board unfinished" only for really open items | none |
| G08 | B | fixed | 8fe1f76 | test_e2e1208_ledger.py | as above | Make anyway written into the order note |
| G09 | B | fixed | 8fe1f76 | test_e2e1208_ledger.py | as above | one ERC finding per run, one-click accept -> "done"; only Schematic has "done" |
| T06 T14 | B | fixed | 8fe1f76 | test_e2e1208_ledger.py | as above | |
| T13 | B+H | fixed | lane H commit | test_e2e1208_ledger.py, test_e2e1208_gate2.py | drc_open moves Un-Routed of a copper-less board out of JLC-reject into not_routed (gate, summary item, order note, rail); unknown boards unchanged | none |
| G11 | - | partial | - | - | - | placement warnings (distance, crystal load caps, ESD, connector caps) are Findings items on Layout: deduped by kind+parts, closed when a later placement no longer reports them, one-click "Accept as designed" (default reason), listed in the order note, never blocking. Moving a part from the app still needs W02 (Windows) |
| T08 T09 T10 L03 L04 | C | fixed | 550875d | test_e2e1208_schlib.py | 2 rounds + orchestrator check | |
| L01 L02 | C | awaiting live check | 550875d | test_e2e1208_schlib.py | as above | live check in WIN-CHECKS |
| U14 | C | partial | 550875d | test_e2e1208_schlib.py | as above | count warning + no pre-ticked cards; proposal does not auto-add missing refs |
| P01 P02 P03 P06 | D | awaiting live check | b908c27 | test_e2e1208_placer.py | 2 rounds + orchestrator check | live check in WIN-CHECKS; P01 has no power-port input (none in netlist data); P06 old projects without layers_source show "default" note |
| P04 | D | fixed | b908c27 | test_e2e1208_placer.py | as above | |
| P05 | D | awaiting live check | b908c27 | test_e2e1208_placer.py | as above | placement run writes HoleSize rule; live check |
| U01 U03 U04 U06 U07 U08 U09 U10 U13 | F | fixed | 1bfd73f | test_e2e1208_ux.py | 2 rounds + orchestrator check | U07 has no size inputs (endpoint takes none) |
| U05 | F | fixed | 1bfd73f | test_e2e1208_ux.py | as above | elapsed-time pill, not real Altium progress |
| U02 | F | fixed (cause found by ancestor-scroll test) | - | test_e2e1208_u02.py | node Playwright ancestor-scroll check | cause: scrollIntoView()/focus() scrolled the overflow:hidden .chat pane (scrollTop 252 in the repro, header out of view), which looks like S6-19/S3-27; fixed with overflow:clip, preventScroll on chat focus calls, own-scroll for the flash row, scrollTop reset safety; real trigger on Windows still to confirm |
| U11 | F | partial | 1bfd73f | test_e2e1208_ux.py | as above | wheel scroll + Ctrl zoom, bigger diagram; net highlight/inner layers pre-existed |
| U12 | F | partial | 1bfd73f | test_e2e1208_ux.py | as above | own RS-274X viewer; no macros/step-repeat, one layer at a time |
| R01 R02 R04 | E | awaiting live check | 69fe346 | test_e2e1208_router.py | 2 rounds + orchestrator check | generic diff pairs (power nets excluded), measured pair metrics, signals off plane layer unless needed (then said once), DRC before/after a rule import; live check |
| R03 | E | awaiting live check | 69fe346 | test_e2e1208_router.py | as above | mask expansion 0 mil (source cited), silk-to-mask 7 mil; live check |
| R06 | E | partial | 69fe346 | test_e2e1208_router.py | as above | diff-pair rule writable (Altium property names unconfirmed: live check); plane nets set by agent action board.plane_nets, UI control added (lane I): per inner layer select on Layout, 4-layer only, GET/POST /api/board/planes, router's plane-choice warning shown; test_e2e1208_planes_ui.py |
| P07 R05 | - | win | - | - | - | FIX-PLAN section 7 |
| Load caps (dense STM32 fixture) | J | not fixable on that geometry | 0130a13 | test_e2e1208_xtal.py | orchestrator check | crystal within 5 mm leaves no free cap place on the IC side (searched 400 crystal poses); clearing it puts the crystal 7-8 mm out and placement 12 s -> 112 s; honest role_near warning kept |
