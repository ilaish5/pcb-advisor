# Module status map, 11/12/2026

Purpose: for each module, what it does, how it is tested, its latest live result, its open findings, its fix/break history across the E2E rounds, and a verdict for the B.Sc. submission.
Built only from the repo files and git. Nothing was run; this is read-only analysis of code, docs and history.

## How to read the verdicts

- **Ready** = live-checked PASS and no open finding. **No module reaches this today.**
- **Ready with known limits** = live PASS on the main path, open items listed.
- **Not ready** = a live FAIL or a false statement to the student that is still open.
- **Not checked live** = the last live result predates the fixes, or there is no live result. "Offline done" in FIX-STATUS counts here. P01-P03 were "offline done" and failed live today.

Sources of "live":
- 11/12 (today): `docs/e2e-2026-12-08/WIN-RUN-1211.md` (W1-W17) and `WIN-CHECKS.md` (the checks still to run). Altium 26.8.1, board WinChk-1211 (a copy of Final-E2E-4L-R3).
- The four E2E rounds: 27/11 (`docs/e2e-2026-11-27/REPORT.md`, ids W*, U*), 29/11 (partial: only `RUN-STATE.md`, no REPORT, stopped in S3), 7/12 (`docs/e2e-2026-12-07/REPORT.md`, ids A*, fixed as P01-P39), 8/12 (`docs/e2e-2026-12-08/REPORT.md` + `FIX-STATUS.md`, ids T/G/P/R/L/U).
- Cloud rounds (no Altium): `docs/cloud-2026-12-04/`, `docs/cloud-2026-12-05/` (ids H*, X*; VERDICT: "signed in part", Altium and Windows not checked).

## Summary table

| Module | Verdict | Top open findings | Reason in one line |
|---|---|---|---|
| 1 Idea / requirements | Not checked live | none open by id; T01-T04, U07, U09 fixed offline only | 8/12 live gate PASS came before the T-fixes; none re-run live |
| 2 BOM and parts | Not checked live | H24 (12-05, no later verdict), H25-H27, X12; W10 (manifest side) | T11/U14 offline or partial; no live check since the fixes |
| 3 Library | Not checked live | L01, L02 (offline done), U14 partial | Both live checks listed in WIN-CHECKS, not run today |
| 4 Schematic | Not checked live | none open by id (G09, G10, T08, T09 fixed offline) | 8/12 live: 2 sheets, ERC 0 errors; the fixes after it are not re-checked |
| 5 PcbDoc creation and stack | Not checked live | P06 (offline done), P07/R05 (win, undiagnosed) | Layer/size-from-Idea and Mid-Layer naming never live-verified |
| 6 Placement | Not ready | W15, W16 (P01, P02, P03 FAIL), G11 partial, W02 | Live re-check today failed the decap/ESD/load-cap/connector-cap placement |
| 7 Routing and planes | Not ready | W4 (route refused with a diff-pair extra rule); R01, R02, R06 planes not checked | Last good route was 8/12 (35/35); the new pair and plane code was never live-run |
| 8 Rules | Ready with known limits | W4, W5 | R03, R04, R06 width/gap live-fixed today; two false "missing/differ" lines remain |
| 9 DRC / Check board / JLC classes | Ready with known limits | W15 (Check board does not re-run placement practices) | T13 and R03 live PASS; classes depend on a JLC verdict never seen (sign-in wall) |
| 10 Findings ledger | Not ready | W12, W14 (stale false notes), W9 | G11 live PASS, but old notes survive on findings whose violations changed |
| 11 Outputs | Ready with known limits | W8, W9, W11, W13 | Files and a JLC-accepted zip were made live; viewer unreachable, gate chip wrong |
| 12 Order note and manifest | Not ready | W9, W10 (T14 FAIL live) | Manifest lists one part as both unverified and library-verified; counts wrong |
| 13 Chat / agent | Not checked live | U02 (cause found by test, real trigger unconfirmed), T01-T07 offline | Blank chat panel was the designer's worst item on 8/12; fix not seen on Windows |
| 14 UI shell | Not ready | W17 (owner: layout notices), W11 (U12), W13 | U05 live PASS; Layout notices cannot be collapsed and the drawing stays small |
| 15 Altium bridge and MCP | Ready with known limits | none by id | Live-used all day; W1 and W3 bridge bugs fixed live; limits below |
| 16 Setup / install | Not checked live | none | No run in these rounds touched install; CI workflow exists only |

Count: Ready 0, Ready with known limits 4, Not ready 5, Not checked live 7 (16 modules).

Main branch state: the live fixes for W1-W3 (commit 2280ba3) are on `main`. The fixes for W4, W5, W8-W14 are on `origin/claude/fix-win1211-portable-df785e` and the placer fix for P02/P03 on `origin/claude/fix-placer-p02p03-3b6202` (9f52437). Neither is merged into `main` and neither is re-checked live; the review brief is `docs/e2e-2026-12-08/REVIEW-BRIEF-1211.md`. So every "open" W-item below is still open on `main`.

Test counts below: `grep -h "^def test_" <files> | wc -l`, top-level test functions only. They are approximate: the file-to-module mapping is mine, some files count toward two modules, and methods/parametrized cases are not counted (the whole suite is 4,460 by this count; the 6/12 CI run reported 6,082 collected with 20 skipped). Altium-live tests are marked and skipped off Windows (`-m "not windows and not altium"`).

---

## 1. Idea / requirements

- **Does:** turns the student's idea into confirmed requirements, constraints and a block diagram. Files: `scripts/store.py` (idea records), `scripts/idea_cites.py`, `idea_conflicts.py`, `idea_stale.py`, `scripts/constraints.py`, `ui/js/views/idea.js`, `ui/js/views/constraints.js`, `scripts/diagram_route.py`.
- **Tests:** about 211 tests (`test_idea_*`, `test_ux3_idea*`, `test_cloud_s3c_idea*`, `test_w2_idea*`, `test_ui_idea`, `test_constraint*`, `test_diagram*`, `test_r3_w3_*`, `test_r3_w4_*`).
- **Latest live:** 8/12 S1: 15 requirements v3, lecturer FIX -> PASS (REPORT section 2). Not in today's run.
- **Open findings:** none open by id in FIX-STATUS. T01 (false "diagram updated" + raw `idea.diagram.edit` error), T02 ("(assumed)" kept in confirmed rows), T03 (description shown "Accepted" early), T04 ("No source" tag) are "fixed" offline in `test_e2e1208_truth.py` (merge 7eaffd2). U07 (layer pick) and U09 (conflict not re-evaluated) fixed offline (1bfd73f). 12-05 cloud items X7, X10, X13-X24 (read from code, not fixed, quota) are not mapped to a module in the sources.
- **Fix-break history:** a recurring class. 27/11 top-15 #15 ("one source of truth on the Idea page", W2-W5, "assumed items cannot silently become confirmed") -> cloud 4-6/12 fixed H11, H13, H23 (155d7da, 76068f6, 79f6f75) -> 8/12 the same class again live (T01-T03: assumed marks kept, claim of an update that was refused) -> 9/12 offline fix (b23e1ff, 4630a56, 3cb0564, merge 7eaffd2). Pattern: fixed -> broken in a new form -> fixed offline; no live confirmation after the last fix. History on HEAD starts 5/12 (see evidence gaps), so 27/11 fixes are not traceable by commit here.
- **Verdict: Not checked live.** Last live PASS is before the T-fixes.

## 2. BOM and parts (LCSC/JLC data, datasheets, pin check)

- **Does:** proposes and approves parts, checks stock/price, links datasheets, decoupling and pin checks, exports the JLC BOM. Files: `scripts/bom_import.py`, `bom_decoupling.py` (new in T11), `part_checks.py`, `pin_model.py`, `pintable.py`, `pin_decisions.py`, `role_refs.py`, `jlc.py`, `jlc_live.py`, `sources.py`, `ui/js/views/bom.js`, `ui/js/views/pins.js`.
- **Tests:** about 664 tests (largest group: `test_bom_*`, `test_pin*`, `test_decap_*`, `test_sources*`, `test_r3_w13*`, `test_s4b1_bom*`, `test_jlc*`). Includes `test_pintable_real_datasheets.py` (real datasheets, offline).
- **Latest live:** 8/12 S2: 26 lines, 45 parts, $25.63/board, FIX -> PASS. Not in today's run. Stock and price correctness is a stated gap in the 5-6/12 verdict ("not checked").
- **Open findings:** H24 (BLOCKER 12-05: U1 pin numbers drawn from memory and reported as from the datasheet; the verdict says open, "seen once"); the sources show later work on the same area (A11/P07 dbb298a labels "from the agent") but no row says H24 was closed. H25-H27 (counts disagree, stale export, repeated refusal), X12 (lines with no MPN not looked up) open per 12-05 VERDICT. T11 (decoupling "nothing wrong") fixed offline; U14 partial (no pre-ticked cards; proposal does not auto-add missing refs). W10 (manifest lists D1, D2, J1, J2 twice) is the manifest side, see module 12.
- **Fix-break history:** pin evidence: 7/12 top-10 #2 (J3 "pins match" stored as datasheet evidence for a drawing with no signal names) -> P06 (8b5d677) and P26 (a9328dc) 7/12 -> 8/12 J3 reported honestly as unverified (FIX-PLAN section 0). Fixed and held, as far as the 8/12 text shows. Decoupling-vs-datasheet: 27/11 #10 -> 29/11 S2 engineer WRONG (RUN-STATE) -> 8/12 S2 T11 again ("nothing wrong") -> new `bom_decoupling.py` 9/12 (b23e1ff), offline only. Proposal shortfall: 29/11 -> 8/12 U14 (17 parts missing, all cards pre-ticked) -> 9/12 partial (065ce8e, d89e18b).
- **Verdict: Not checked live.** Evidence thin: no live run since T11, U14 and the pin fixes.

## 3. Library (symbols, footprints)

- **Does:** builds the Altium IntLib (SchLib, PcbLib, 3D bodies) from LCSC/EasyEDA data, with 3D-offset and pin-type checks. Files: `scripts/partlib.py`, `partlib_convert.py`, `partlib_generate.py`, `partlib_land.py`, `partlib_mech.py`, `partlib_kicad.py`, `library.py`, `scripts/altium/lib.py`, `model_preview.py`, `ui/js/views/model3d.js`, `modelpreview.js`.
- **Tests:** about 241 tests (`test_partlib*`, `test_altium_lib*`, `test_library`, `test_land`, `test_e2e1208_schlib`, `test_p17*`, `test_model_preview`).
- **Latest live:** 8/12 S3: 26 of 26 built, FIX -> PASS. Alti found the J1 3D body rotated 180 deg and U6 USBLC6 pins unnamed and all Input. Today: nothing (L01, L02 are in WIN-CHECKS, not run).
- **Open findings:** L01 and L02 "offline done" (test_e2e1208_schlib, merge 550875d), live check pending. U14 partial. T08-T10, L03, L04 fixed offline.
- **Fix-break history:** 27/11 #9 (courtyards, origin, 3D offset, exposed-pad paste; W15, W17-W21) -> 7/12 library still had "2 lines have library issues" with no names and J1/J2 offsets (top-10 #7; fixed P17 55e4c52) -> 8/12 live: J1 body reversed but reported only as an offset, symbol pins unnamed (L01/L02) -> 9/12 offline (a2e77e6, d89e18b). Each round found a new library defect; the last two are not live-verified. Also 7/12 "Y2 cannot be marked checked" and the stale "Accepted risk" (BME280) show the status is easy to get wrong.
- **Verdict: Not checked live.**

## 4. Schematic

- **Does:** draws the schematic sheets in Altium from the netlist and BOM, runs ERC, offline review. Files: `scripts/altium/draw.py`, `schdoc.py`, `scripts/erc_results.py`, `schematic_review.py`, `preview_sch.py`, `validate_netlist.py`, `scripts/checks/coverage.py`, `ui/js/views/previews.js` (Schematic page).
- **Tests:** about 387 tests (`test_altium_draw*` x5, `test_schematic*`, `test_erc_*`, `test_preview_sch*`, `test_draft_schematic`, `test_schematic_review*`).
- **Latest live:** 8/12 S4: 45 parts, 34 nets, 2 sheets, ERC 0 errors, FIX -> PASS. Not in today's run. G09 (ERC finding and orange dot) and G10 ("Write the netlist") have WIN-CHECKS lines not run today.
- **Open findings:** none open by id. T08 (false "BOOT0 floats"), T09 (limits list "no ERC step"), G09, G10 are fixed offline (b013ca0, 55a447e, 57e4805).
- **Fix-break history:** limits text: 7/12 top-10 #5 and 12-05 X17 (open) -> 8/12 S4 same statement again (`limits.py:53,57`) -> 9/12 T09 (b013ca0); `limits.py` L11 now says ERC runs. That is three rounds before a fix. "Draw refused" / first draw: 5-6/12 -> P09 (b934833, 7/12) fixed. False BOOT0 warning: new in 8/12, offline fixed.
- **Verdict: Not checked live.** The 8/12 live pass is the best evidence; fixes since are offline.

## 5. PcbDoc creation and stack

- **Does:** creates the PcbDoc, board outline, layer count and stack from the Idea, and checks the stack. Files: `scripts/altium/pcbdoc.py`, `board_layers.py`, `stack_check.py`, `scripts/altium/bridge.py` (STACKINFO, ensure_stack), `scripts/altium/bridge/AdvisorBridge.pas`.
- **Tests:** about 84 tests (`test_pcb_layers`, `test_four_layer`, `test_w26_stack`, `test_w27_stack_write`, `test_board_fit*`, `test_altium_script_stage`, `test_w25_keepout`).
- **Latest live:** 8/12 S5: 50 x 50, 4 layers worked, but the first board was 152 x 101 mm 2 layers (P06 origin) and inner layers stayed "Mid-Layer 1/2", empty (P07). Not in today's run (WIN-CHECKS P06 not run).
- **Open findings:** P06 offline done (live pending; old projects without `layers_source` show a "default" note). P07 and R05-era naming of inner layers: "win" item W01, undiagnosed in the sources.
- **Fix-break history:** persistent stack: 27/11 #3 (persist the JLC04161H stack, W27) -> 7/12 REPORT still lists layer-count mismatch (C99, header "2 copper layers" on a 4-layer idea; fixed as a Layout chip b0a7ec7) -> 8/12 P06 (board created 152x101, 2 layers) -> 9/12 offline fix (ca8c5b2, f8e6c93). I did not find in the sources that the stack thickness/dielectric write (27/11 #3) was live-verified.
- **Verdict: Not checked live.**

## 6. Placement

- **Does:** places parts by role: decaps at supply pins, crystals with load caps, ESD at connectors, connectors on edges, holes. Files: `scripts/altium/layout.py` (largest and most patched), `scripts/altium/crystal.py`, `scripts/constraints.py`, `scripts/checks/board.py`, `ui/js/views/previews.js`.
- **Tests:** about 201 tests (`test_altium_layout*`, `test_altium_place`, `test_p37*`, `test_p38*`, `test_e2e1208_placer`, `test_e2e1208_placedecide`, `test_e2e1208_xtal`, `test_live_stm32_placement`).
- **Latest live (today):** P05 PASS (no Hole Size violation; HoleSize Max 248 mil), G11 PASS (placement warnings become Findings items; Check again closes or keeps them), U05 PASS. **P01 first half PASS** (C18 VCAP1 placed 2.9 mm from pin 22), but W15, W16 FAIL.
- **Open findings:** W15 (after a hand move, Check board does not re-run the placement practices; "Check again" exists only on already-open findings), W16 (P02/P03: C11/C19 VDDA caps 6.7/7.3 mm from pin 9 with room 2 mm away; ESD U6 10-12 mm from J1, limit 5; C3/C4/C5 load caps beyond crystals; C17/C20 22-26 mm from J2; warnings and "was N mm" lines name different targets). G11 partial (moving a part from the app needs W02, not built). Placer fix 9f52437 is on an unmerged branch and is partial (VDDA caps and crystal load caps still open). FIX-STATUS: "Load caps (dense STM32 fixture): not fixable on that geometry" (0130a13).
- **Fix-break history (worst module):** 27/11 #7 pin-aware decoupling (W23, W24, W31) -> 7/12 P25 bf3c091, P29 018df68, P30 035cbe0, P34 86424b8, P37 2f8494e (decaps within 3 mm, crystals within 5 mm), P38 efc70d0 (A53, A54) -> 8/12 live S5 again: C18 15.95 mm, VDDA cap 6.6 mm at the wrong pin (P01-P03) -> 9/12 "offline done" ca8c5b2, c1540fe, f8e6c93, 1345fcf -> **11/12 live FAIL** (W15, W16). Three rounds of fixes on the same function, none ever live PASS; the 7/12 REPORT also had a placer false "no room" (P02/A28, 9f81dd2) that did not recur on 8/12.
- **Verdict: Not ready.** Blocks: W16 (the decoupling and ESD/connector/crystal placement is the thing the student's board depends on) and W15.

## 7. Routing and planes

- **Does:** routes via the Altium bridge (negotiated rounds), pairs, plane pours on inner layers, keeps a partial route. Files: `scripts/altium/route.py`, `pair.py`, `negotiate.py`, `pourcheck.py`, `netcurrent.py`, `scripts/route_outcome.py`, `trace_width.py`, `diagram_route.py` (not a router), `ui/js/views/previews.js` (plane selects, GET/POST `/api/board/planes`).
- **Tests:** about 282 tests (`test_altium_route*` x4, `test_altium_pourcheck*`, `test_route_segments`, `test_routing_audit`, `test_e2e1208_router`, `test_e2e1208_planes_ui`, `test_live_*routing`).
- **Latest live:** 8/12 S6: 35 of 35 nets, 0 open, planes GND Mid1 and +3V3 Mid2, but USB D+/D- not a pair and the +3V3 plane cut by 33 tracks. Today: **not checked** (R01/R02/R06 planes): Route drew nothing on the test board (C11 had been moved by script), and Route refused while a diff-pair extra rule existed (W4).
- **Open findings:** W4 blocks Route whenever the Rules page has a diff-pair extra (fix on the unmerged portable branch d42d801). R01, R02, R04 offline done; R06 partial (plane nets: UI select added, Altium property names only partly confirmed). Not verified live: pair metrics, "signals off plane layer", plane-choice warning.
- **Fix-break history:** 7/12 top-10 #1 (a complete 35/35 route thrown away, wrong cause "346 silk") -> P01 1d95448 (A20-A22) -> 8/12 live: 35/35 kept, first-try success (a real fixed). Then new issues: pair routing and plane signals (R01, R02) -> 9/12 offline (414f0e0, ca706a7, 28ba6ef). Also P31 (105e2d0, plane polygons pile up), P35 (031567a, crystal courtyard) 7/12, P32/P33 (vias, slivers). Good: the 7/12 blocker did not return on 8/12.
- **Verdict: Not ready.** The new pair/plane logic has had no live run, and W4 can stop a route outright.

## 8. Rules (JLC preset, extras, .RUL, Apply)

- **Does:** applies the JLC rule preset and extras to the PcbDoc, imports a `.RUL`, compares rule values, reports before/after DRC effect. Files: `scripts/jlc_preset.py`, `rules.py`, `rule_kinds.py`, `rule_effect.py`, `mask_rules.py`, `scripts/altium/rul.py`, `ui/js/views/rules.js`, `ui/js/views/constraints.js`.
- **Tests:** about 80 tests (`test_rules*`, `test_w30_zero_rule`, `test_w32_rules`, `test_ui_rules_dfm`, `test_altium_settings`; much rule logic is also in `test_e2e1208_router`).
- **Latest live (today):** R03 FIXED live (W1: pad mask cache refresh, bridge command MASKSYNC, DRC 106 "OK at JLC" + 37 cosmetic -> 4 + 17), R04 FIXED live (W2: effect judged by sliver and silk-to-mask counts), R06 width/gap FIXED live (W3: gap 8 / width 6 mil on every layer). Those fixes are in commit 2280ba3 on `main`.
- **Open findings:** W4 (the Rules page says "1 missing from the PcbDoc: DiffPair_6_8" forever), W5 (`SolderMaskExpansion_Via` shows "1 differ" after Apply; the student cannot clear it). Both fixed on the unmerged branch (d42d801). W6 and W7 are notes, not defects.
- **Fix-break history:** mask/silk: 27/11 #5 (W29) -> 7/12 P32 2feeb3d + P33 ece9a6d (vias, tenting) -> 8/12 live S6 still 115 slivers (11 rejects at J1, "J1 rule had no effect") -> R03/R04 9/12 offline (414f0e0) -> 11/12 live **FAIL** (W1: stale cache) -> fixed live same day (2280ba3). Fixed -> broken -> fixed again. Net-class rules: 7/12 P23 5d1df50. Agent retracting a sourced 0.1 mm JLC limit (8/12 T05) fixed offline.
- **Verdict: Ready with known limits.** Limits: W4, W5 (false status text, plus W4 can block Route); all three live fixes were made today and each was re-checked only on one board.

## 9. DRC, Check board and JLC classes

- **Does:** runs Altium DRC, classifies violations into JLC-reject / JLC-accept / cosmetic / not routed yet, feeds findings and the order note. Files: `scripts/board_results.py`, `violation_pairs.py`, `scripts/checks/board.py`, `dfm.py`, `gerber_check.py`, `ui/js/views/checks.js`, `ui/js/views/previews.js` (Check board line).
- **Tests:** about 109 tests (`test_board_checks`, `test_one_drc_classification`, `test_drc_summary_time`, `test_dfm*`, `test_checks_ui`, `test_silkscreen_checks`, `test_e2e1208_gate2`).
- **Latest live (today):** T13 PASS ("0 JLC-reject, 4 JLC-accept, 4 cosmetic, 155 not routed yet" on the unrouted board). R03 effect seen in DRC counts (module 8).
- **Open findings:** W15 (Check board does not re-run placement practices). The JLC class verdict itself is checked only against a local classifier: the JLC DFM viewer and assembly preview are behind a sign-in (8/12 and 7/12 not covered; W04 is for the owner by hand).
- **Fix-break history:** classes: 7/12 top-10 #6 (F-019 flagged reject but the classifier said accept; 104 of 115 slivers wrongly reject) -> P14 d0d31bd (7/12) -> 8/12 S6 "DRC 138 (11 JLC-reject)" classed correctly, but T13 (unrouted called JLC-reject, 155) -> 9/12 + 10/12 (57e4805, 745965e, 8336682) -> 11/12 live PASS. Fixed -> broken in a new case -> fixed, live-confirmed this time.
- **Verdict: Ready with known limits.** Limits: W15; JLC's own DFM verdict never obtained (F-034 J1 mask dams and CPL rotations "not verified", REPORT section 4); only one board has been through.

## 10. Findings ledger

- **Does:** one list of findings (open, accepted, made-anyway), with Check again, Accept, dedupe and gate input. Files: `scripts/ledger.py`, `scripts/readiness.py`, `scripts/stages.py`, `ui/js/views/ledger.js`, `ui/js/views/inspector.js`.
- **Tests:** about 84 tests (`test_ledger_lifecycle`, `test_ledger_titles`, `test_ui_findings`, `test_e2e1208_ledger`, `test_ux12_recheck`, `test_unchecked_make_anyway`, `test_applied_warnings`); readiness and gate tests are also in `test_readiness*` / `test_e2e1208_gate2` (counted in Outputs).
- **Latest live (today):** G11 PASS (placement warnings are items F-037..; the four U6/J1 warnings became one item F-040; Check again keeps or closes by measurement; Accept as designed is one click).
- **Open findings:** W12 (F-030 "Minimum Solder Mask Sliver: 96" still carries the old J1 note; F-032/F-033 claim a manual mask setting that is false, 0 of 215 pads), W14 (reopened F-020 says "155 below JLC's minimum (the fab rejects these)" on an unrouted board), W9 part (made-anyway items still counted). Fixes on the unmerged branch (953bcb0). FIX-STATUS G01-G10 are all "fixed", but see below.
- **Fix-break history:** 27/11 W35-ish duplicates -> 7/12 top-10 #10 (one silk problem became 5 rows; 115 slivers had 115 Accept buttons) -> P14/P15 -> 8/12 S7 (23 open on Outputs vs 8 on Layout; ghost F-002; chat sentences as findings) -> G01-G10 (9/12, 57e4805) + G05/T13 (10/12) + G11 (10/12) -> 11/12 live: an earlier note is kept when the violations behind a finding change (W12, W14, same mechanism). The count problem is fixed; the "stale text" problem is the live residue. Three rounds in a row of ledger defects.
- **Verdict: Not ready.** W12 and W14 are false statements to the student (zero-technical-errors rule).

## 11. Outputs (OutJob, Gerbers, BOM/CPL, zip, viewer)

- **Does:** generates the OutJob, Gerber/drill, JLC BOM and CPL, zip, "Make anyway" with accepted risks, and a Gerber viewer. Files: `scripts/outjob.py`, `outputs_check.py`, `gerber_check.py`, `gerber_geometry.py`, `scripts/skills/export_cpl.py`, `readiness.py`, `ui/js/views/outputs.js`, `gerbview.js`, `ui/js/viewer.js`.
- **Tests:** about 144 tests (`test_outjob`, `test_outputs_*`, `test_gerber*`, `test_export_cpl`, `test_viewer`, `test_readiness*`, `test_stages*`, `test_p15*`).
- **Latest live (today):** G05 PASS ("Made with accepted risks", no refusal after Make anyway on 96 JLC-reject items). 8/12 S7: 21 files made, BOM_jlc 25 lines/46 parts, CPL 46, Gerber 11 layers + 3 drill; S8: JLC accepted the zip as 4 layers 50 x 50 mm, $8.00 / 5 pcs.
- **Open findings:** W8 (the "Needs you" chip says "waiting for the board" instead of the 96 JLC-reject reason), W11 (U12 FAIL: the viewer cannot be reached; Gerbers sit in "Project Outputs for X/Gerber" as a folder row with no View, and the zip has no preview), W13 (file names wrap one or two letters per line), W9 (see 12). FIX-STATUS U12 "partial": own RS-274X viewer, no macros/step-repeat. CPL orientation (27/11 #8, W34) never verified at JLC (BOM/CPL upload behind sign-in, 7/12 and 8/12).
- **Fix-break history:** gate: 27/11 #11 ("Before you order" card) -> 7/12 P15 8c61ce8 -> 8/12 S6/S7 ("accepting in Findings does not unblock Outputs", "Board unfinished" after Make anyway; G05) -> 10/12 745965e, 2b0bf4b, 8336682 -> 11/12 live G05 PASS but W8 shows the chip text still wrong. Round trip: broken -> fixed -> a smaller break. Zip content dates: in 7/12 the S8 Gerbers accepted by JLC were the 27/11 export, not made in that round (REPORT S8 note); 8/12 used newly made files.
- **Verdict: Ready with known limits.** Limits: W8, W11, W13; viewer partial; JLC's BOM/CPL assembly preview never seen.

## 12. Order note and manifest

- **Does:** writes the order note and manifest: stack, finish, tenting, unverified parts, accepted risks, made-anyway decisions, open DRC items. Files: `scripts/order_note.py`, `order_check.py`, `order_options.py`, `readiness.py`, `store.py` (`order_manifest`).
- **Tests:** about 103 tests (`test_order_check`, `test_w35_order_note`, `test_w35_round2`, `test_manufacturing_block`, `test_project_report`, `test_golden_frozen_1127`, `test_w33_fh_checks`).
- **Latest live (today):** W9, W10 FAIL (below). 8/12 S7: order note "138 open" after every DRC rule was accepted (G06), fixed 9/12.
- **Open findings:** W9 (made-anyway note has no rule counts: manifest `made_anyway.open_by_rule` is `{}`; "Open DRC items" still counts the made-anyway 96; "Accepted risks" lists none), W10 (T14 FAIL live: D1, D2, J1, J2 are under `unverified` AND `verified_by_library_model`). Fix for W10 on the unmerged branch (5b54ffa, 0a76ef3); it **reverses the earlier W14/N2 decision** (a library-verified part still waits) and edits `tests/test_pin_waiting.py`, so the Outputs page may count that part as waiting while the manifest does not (open question in REVIEW-BRIEF-1211).
- **Fix-break history:** T14: seen 8/12 S7 -> "fixed" 9/12 (57e4805, 55a447e) -> live FAIL 11/12 -> second fix on a branch reversing an older decision. G08 (Make anyway in note): 9/12 fixed -> 11/12 live PARTIAL (reason text yes, counts no). Orders at 7/12 (P15 8c61ce8, P06) also fixed false descriptions. Never a live PASS for the manifest's pin lists.
- **Verdict: Not ready.** W10 and W9 are wrong facts in the document the student hands to the lecturer and JLC.

## 13. Chat / agent

- **Does:** the agent turn loop (Claude Code or Antigravity), consent, tool guard, truth correction of claims, proposal cards and chips, usage. Files: `scripts/agent.py`, `turn_truth.py`, `turn_effects.py`, `tool_guard.py`, `scripts/gateway/`, `scripts/skills/`, `ui/js/chat.js`, `markdown.js`, `usage.js`.
- **Tests:** about 657 tests (`test_chat_*`, `test_agent_*`, `test_consent_*`, `test_e2e1208_truth`, `test_s3a_*`, `test_s3b_*`, `test_gateway*`, `test_skills*`, `test_evals`, `test_step_stop*`, `test_tool_*`). `docs/BRAIN-EVAL-*` hold agent evals (not counted).
- **Latest live:** 8/12: the full S1-S8 run used Claude Code at every stage (Antigravity not tested; its quota was out until 14/12). The chat blank panel and lost typed text were the designer's worst UX items. Not in today's run.
- **Open findings:** none "open" by id, but U02 is "fixed (cause found by ancestor-scroll test)... real trigger on Windows still to confirm" (FIX-STATUS). T01-T07 fixed offline. 12-05 VERDICT: H24 (pins from memory) open, "agent said false things" re-measured 3x and not seen. Antigravity untested in 7/12 S6 and 8/12.
- **Fix-break history:** agent claims vs records: 27/11 #1 (claims from applied results) -> 7/12 P04 f31024d (A29, A24) -> 7/12 REPORT #4 (the agent said "two connectors can't fit one edge", "routed count not on record": both false) -> 8/12 T01-T07 -> 9/12 offline. Blank chat: U02 fixed 9/12 (9024b2d) then again 10/12 (ba8f31e, e9521e8) because the first cause was wrong; confirmed only by a Playwright test. Fixed -> found wrong cause -> fixed again, not live.
- **Verdict: Not checked live.** Evidence thin: agent behaviour is measured by lecturer/engineer reviews on one board per round; no live run after the T-fixes.

## 14. UI shell (rail, notices, layout preview)

- **Does:** rail/stage dots, notice area, page headers and next-step, Layout preview (wheel/zoom, layers, net highlight), plane selects. Files: `ui/js/shell.js`, `core.js`, `kit.js`, `boot.js`, `ready.js`, `palette.js`, `ui/js/views/pages.js`, `previews.js`, `ui/js/views/ledger.js`, `scripts/stages.py`, `scripts/preview_pcb.py`.
- **Tests:** about 433 tests (`test_ui_*` incl. `test_ui_notice_area`, `test_ui_resize`, `test_ui_pan`, `test_e2e1208_ux`, `test_e2e1208_u02`, `test_ux_behaviour_*`, `test_step_buttons`). Browser cases in `tests/e2e_js` (not counted).
- **Latest live (today):** U05 PASS ("Still working... 5 s" pill during Place and Apply rules; two timers show together in Apply rules, W7 note). U12 FAIL (W11). **W17 FAIL**: the Layout screen shows a long uncollapsible list of notices after Place and the board drawing stays small. U11 (wheel/Ctrl zoom) and U02 not run today.
- **Open findings:** W17 (owner finding, needs a Chrome screenshot check), W13, W11. FIX-STATUS: U11 partial, U12 partial, U05 "elapsed-time pill, not real Altium progress".
- **Fix-break history:** notices: 7/12 one notice area per screen (5a8b4ec) -> 8/12 U10 (notices in many places) -> 9/12 U10 fix -> 11/12 W17 (notices pile up on Layout again, after Place). Layout preview: 7/12 "board preview is a 40 px strip" (C98, fixed bfaeedc) -> 8/12 U11 "diagram too small" -> 9/12 partial -> 11/12 W17 "drawing stays small". Three rounds on the same complaint. Chat/Next: three "Next" lines (U03) fixed 9/12 (9024b2d, 31d46cc).
- **Verdict: Not ready.** The owner-visible Layout screen failed today.

## 15. Altium bridge and MCP

- **Does:** the Delphi-script bridge into Altium (commands such as PLACE, ROUTE, RULE, MASKSYNC, STACKINFO), the MCP port and checks, foreground/dialog/lock/watchdog handling. Files: `scripts/altium/bridge.py`, `scripts/altium/bridge/AdvisorBridge.pas`, `foreground.py`, `winproc.py`, `registry.py`, `ole.py`, `scripts/mcpcheck/`, `scripts/oscompat.py`.
- **Tests:** about 200 tests (`test_altium_bridge`, `test_bridge_resume`, `test_mcp_port_*` x8, `test_mcpcheck`, `test_altium_registry`, `test_altium_readers`, `test_delphiscript_lint`, `test_altium_live` which only runs on a Windows/Altium box).
- **Latest live (today):** used by every live step (Apply rules, Place, Check board, Generate). Two bridge defects found and fixed live: W1 (pad mask expansion cache not refreshed by a scripted rule change: new command `MASKSYNC`, 2280ba3), W3 (diff-pair rule property names: `MinLimit/MaxLimit/MostFrequentGap`, not `MinGap/MaxGap/PreferedGap`; confirmed by reading the rule in Altium).
- **Open findings:** none by id. Known limits: (a) 8/12: the nested alti sessions were not granted the MCP tools, so "live Altium view" came from saved files and the system's scripts; (b) the `.pas` code cannot be unit-tested offline beyond `test_delphiscript_lint`; (c) the pattern "Altium caches a derived value and a scripted change does not refresh it" produced W1 and may hide other cases; (d) Windows paths (P19 54f3b96, legal long path) fixed 7/12, re-check not seen.
- **Fix-break history:** `bridge.py` and `AdvisorBridge.pas` carry most changes of every round (STACKINFO 27/11 #3, vias/tenting P33 7/12, planes R06 10/12, G11 10/12, W1/W3 11/12). No fixed -> broken cycle on the bridge itself in the sources; the bridge is where each round's fixes land, and today's two bugs were found only live.
- **Verdict: Ready with known limits.** The path was exercised live all day; the limits above stand.

## 16. Setup / install

- **Does:** installs the app and runtime, doctor and update checks. Files: `install.bat`, `install.ps1`, `install.sh`, `INSTALL-AGENT.md`, `SETUP-PROMPT.md`, `start.bat`, `start.sh`, `scripts/doctor.py`, `update.py`, `runtime_pack.py`, `ui/js/update.js`, `.github/workflows/install.yml`.
- **Tests:** about 181 tests (`test_install_scripts`, `test_doctor`, `test_update*`, `test_runtime_pack`, `test_workspace`, `test_pcb_cli_errors`, `test_first_run_fixes`, `test_project_guard`, `test_static_gates`). CI `install.yml` exists (workflow only; I did not read its results).
- **Latest live:** none. All rounds ran on an already-installed `PCB_ADVISOR_HOME` (`C:\Users\ilaish\pcb-home-1206`). The only install-area fix on this history is P19 (54f3b96).
- **Open findings:** none known; none tested live. The 5-6/12 cloud round tested a new user without Altium and signed in part (VERDICT).
- **Fix-break history:** `install.*` and `doctor.py` have no commits after 5/12 in this history. Nothing to compare.
- **Verdict: Not checked live.**

---

## Evidence gaps

- **Git history on HEAD starts 5/12** (first commit c451119 is an import, 231 commits in all). The 27/11 and 29/11 fixes are visible only on other branches (for example 3247254, ca6578a) and through docs; so "fix-break across 4 rounds" before 7/12 comes from report text, not from `git log` of the files.
- **No FIX-STATUS for the 27/11, 29/11 and 7/12 rounds.** Only `docs/e2e-2026-12-08/FIX-STATUS.md` exists. For 7/12 the proxy is the commit subjects P01-P39 (A-ids) on 7/12. The 29/11 round has only `RUN-STATE.md` (it stopped in S3: quota and reboot), no REPORT.
- **Today's run is on one board** (WinChk-1211, a copy of Final-E2E-4L-R3) and covers only: rules, place, check board, outputs, a few ledger checks. Not run today: L01, L02, P06, R01, R02, R06 planes, G09, G10, U02, U11, and every WIN-CHECKS line for Idea/BOM/Library/Schematic/Chat.
- **The portable fixes (W4, W5, W8-W14) and the placer branch are unmerged and unreviewed** at the time of this map; their verdicts here are "open on main". The W10 reversal (earlier W14/N2) is an open decision.
- **Test counts are approximate** (top-level `def test_` only, module mapping mine, overlaps). Tests passing offline do not substantiate live behaviour; I did not run the suite today. The 6/12 suite result (6,082 passed, 20 skipped) is the last full-suite number I saw, from `docs/cloud-2026-12-05/VERDICT.md`.
- **JLC-side verdicts are missing:** the DFM viewer and BOM/CPL upload are behind a JLC sign-in, so CPL rotations (27/11 #8), J1 mask dams (F-034) and the assembly preview have never been verified.
- **Antigravity engine** was not tested in 7/12 S6 or in 8/12 (quota). All agent evidence is Claude Code.
- **Stock and price correctness** and **Hebrew chat labels read by a Hebrew speaker** are listed as "not checked" in the 5-6/12 cloud verdict and not covered since.
- **H24, H25-H27, X12 (12-05)**: no later doc says they were closed or still open; I left them as "open, no later verdict".
- **Install/setup** has no live or CI result in the files I read.
- **Hidden-board acceptance** (`tests/acceptance`) was not used or read, by design.
