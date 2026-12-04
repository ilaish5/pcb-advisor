# Stream 6b - A8 (four claims of the paused 27/11 run), branch `claude/cloud-s6b-layout-a8`, base `9445c40`

Frozen project: `local/acceptance-fixtures/final-e2e-4l-1127` (fetched, not committed). New tests: `tests/test_s6b_a8_layout.py` (8 tests; the frozen-data ones skip with a reason when the fixture is absent, the others always run). No `.pas`, `bridge.py`, `tests/acceptance/` touched.

| claim | result | commit |
|---|---|---|
| (a) J3 vertical header = edge connector | REPRODUCED + FIXED | f6b7e2b, 4d749f6 |
| (b) USB pair | REPRODUCED, NOT FIXED (a documented router limit, reported honestly) | - |
| (c) plane layer carrying signals | NOT A DEFECT of the current code: deliberate, tested design; owner decision | - |
| (d) C10/C11 on two BOM lines | REPRODUCED + FIXED | ab6d64c |

## (a) J3
Reproduce (`/tmp/.../repro_a.py`: parts built from the frozen PcbDoc pads, footprints from its PcbLib, `layout.plan_placement(parts, fps, [0,0,60,45], clearance_mm=0.2)`):
base: `J3 HDR-SMD_10P-P1.27-V-M-R2 ... x 30.08, y 41.55, rot 180` (flush on the top edge of a 45 mm board), warning "J3: cannot tell from its footprint which way the connector opens; it was turned ...". Cause: `is_connector(ref)` = any ref J/P/CON/TERM/USB.
Fix (layout.py): `is_vertical_header(fp, part)` (header word + "V"/vertical/straight in the footprint name or part text; right-angle, terminals, and the library's free-text description are ignored). In `_plan_placement` such a part is not in the edge-connector list unless the caller gave it `rules["edge"]`, `antenna` or `connector_dirs`. After: J3 at (39.5, 25.0) rot 0, no opening warning. J1 and J2 still go to edges.
Test: `test_a_*` (name unit test, small board, explicit-edge-still-wins, frozen board, description-only). Fails on base: 5 of the 8 tests (the 3 passing on base are the negative controls).
Footprints for which `is_vertical_header` is True (frozen library + 2 other PcbLibs in tests/fixtures, tested with ref J1): only `HDR-SMD_10P-P1.27-V-M-R2-C5-LS5.5_1`. (The first version also matched `TO-220AB` and a `..._V` crystal through the library description; fixed in 4d749f6, test added.) Names that appear in test sources: `HDR-SMD_10P-P1.27-H-M-R2` is False (checked by test); other HDR-TH names appear only as strings in tests, not as library footprints, not evaluated.
Side effect to know: with J3 off the edge list the connector side rotation shifts, so J1 and J2 landed on other sides than before (still on an edge).

## (b) USB pair
Command: `route.plan_routes(doc_without_copper, [25.4,25.4,85.4,70.4], rules_from_doc(doc), seconds=240, max_seconds=500, layers=4)` on the frozen board with its copper removed. `pair.find_pairs(doc)` finds `USB_DP/USB_DN`. Output (482 s): 36 nets routed, 3 failed (HSE_OUT, I2C1_SCL, SPI1_MOSI); pair report:
`coupled: false, length_p 35.989, length_n 29.374, mismatch 6.615 mm, via(s) on USB_DN, USB_DP, note "not routed as a coupled pair: ESD part in the pair (a third part is on the net; a series or ESD part is not routed as a coupled pair)"`.
So the claim stands on current code: the pair is not coupled and is 6.6 mm unequal, because the inline USBLC6 ESD part is a third part on the net; pair.py's docstring lists this as a reported fallback. The router says so (the note), it does not hide it. A real fix is coupled routing through an ESD part (two coupled segments), a router feature, not a root-cause bug fix; I did not start it. NOT FIXED.
Not run: the routing is single-run (about 8 min, one time, not repeated 3 times).

## (c) plane carrying signals
Data: frozen board has polygons GND on MID1 and +3V3 on MID2 (layer 3); copper tracks on layer 3: BOOT0, HSE_IN, I2C1_SCL, IMU_CS, IMU_INT1, LED2, SPI1_MOSI, SPI1_SCK, SWDIO, USB_DN (about 38 segments). That is the old board. Current code: `negotiate.py` lines 8-9, 967-968: for layers=4 "Mid-Layer 2 is a third routing layer (the plane on it is poured around the tracks); Mid-Layer 1 is never used", cost multiplier 1.8 so used only after top and bottom; covered by tests (`test_altium_route_negotiate.py` "the only way is Mid-Layer 2", `test_four_layer.py`). So signals on the supply layer are the intended behaviour; not a bug I can fix without changing the design. NOT REPRODUCED as a defect; if the owner wants MID2 to be a solid plane, that is a policy change in `negotiate.MID` use. I did not run the router with `planes=` on the real board.

## (d) C10/C11
Reproduce: `export_bom.table(..., "jlc")` on the frozen `bom.json` (store.bom patched to it): base rows `['4.7uF','C10','0603','C19666']` and `['4.7uF','C11','0603','C19666']`. After: `['4.7uF','C10, C11','0603','C19666']`. Fix in `scripts/skills/export_bom.py` (jlc only): lines with the same value, footprint and non-empty LCSC code are one row; lines without a code are never merged. Tests `test_d_*` fail on base (2 of 3).
Not changed: the BOM lines themselves (bom.json still has two lines with different roles), pcbway/generic formats, the Altium-side BOM.

## Fail-on-base proof
`git stash -- scripts` (tests kept): FAILED test_d_same_part..., test_d_frozen_bom..., test_a_is_vertical_header_names, test_a_small_board_vertical_header..., test_a_frozen_board_j3... Passing on base: the 3 negative controls.
`git diff 9445c40 -- tests | grep '^-.*assert'`: nothing (only a new file).

## Suite (tip before the last commit 4d749f6; junit)
5775 tests, 1 failure, 0 errors, 20 skipped, 994 s. The failure `tests/test_agent_retry.py::test_at_most_two_retry_rounds` (timing wait of 30 s, in a run that shared CPU with nothing of mine except the suite): re-run alone with the other touched files, passes. Not related to the diff. After 4d749f6 I re-ran only test_s6b_a8_layout, test_altium_place, test_skills, test_agent_retry: all pass; the full suite was not repeated.

## Windows check for A8a (owner, about 5 min)
On the real 27/11 board's project: Place (replace) from the UI, then open the PcbDoc. Expected: J3 (the 2x5 1.27 SWD header) is inside the board, not flush on an edge, no "cannot tell which way it opens" warning for J3; USB-C J1 and the TF slot J2 are still at an edge. Check J3's pads are more than 0.3 mm from the edge and that SWD pins are near U1. This changes only the coordinates sent; bridge.py is unchanged.

## Not verified
Nothing here ran against Altium. (b) one routing run only; (c) router with planes not run on the real board; whether the new J3 position is a good place electrically; the full suite was not repeated on the tip; 3D/real mating orientation of J1/J2 after their side change.
