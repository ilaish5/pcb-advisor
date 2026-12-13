# Router research: finishing a partly routed 4-layer board (13/12/2026)

Branch: `claude/router-research-1213` (research only, nothing merged). Base: main at `e112d65` (0939a27 + the live run log).
Method: code reading plus offline Python experiments on the real board files of the 13/12 live run (`Final-E2E-1212`, its
`.advisor-backup/` copies). For Q1–Q4 Altium was not run. Q5, added at the owner's request, ran Altium on copies of the board
only. Every number below comes from a script run here; the scripts live in the session scratchpad and are described in the
appendix, so they can be run again.

## Summary

1. **The 4-layer refusal is a false positive.** `capability_check` refuses because of 8 *cut-out* regions (`kind` 1, no copper)
   that the tool itself draws on Mid-Layer 1 and 2 around the 4 unplated pegs of the J1 and J2 connector footprints. It does not refuse because of inner tracks
   (there were none), because planes are missing from the model, or because the negotiated engine uses `nl=2`.
2. **Removing the gate is not enough.** Three problems sit behind it, found by reading the code:
   - (a) The drawing step sends `ROUTEBEGIN <doc> 0`. Altium refuses that on a board that already has copper, so a rest run that
     closes a net cannot draw it.
   - (b) A rest run on a drawn board never rips anything up. `plan_rest` only runs on the kept in-memory plan; otherwise the open
     nets are routed around all the copper as fixed obstacles.
   - (c) Nothing is poured again, so a new via or Mid-Layer 2 track would sit inside the existing plane copper.
3. **The open net in the live run cannot be closed without rip-up.** The search covered every reachable cell and found no way
   from SW2-1 to U1-44 around the drawn copper. That held on 2 layers, on 3 layers (Mid-Layer 2 opened for signals), and with
   vias allowed inside the net's own pads. A neck is already used (the board's minimum is 0.127 mm), via-in-pad does not fit a
   0.5 mm-pitch LQFP pin, and an extra layer needs a via that the enclosed pin cannot reach. The one generic lever is **rip-up**:
   moving the tracks that wall the pin in.

   **Targeted rip-up closes it in seconds.** Ripping up only the net that the failure text names (SD_CD) together with the open net
   routed both in 13 s, with nothing lost and nothing on Mid-Layer 2. Ripping up all 5 signal nets that seal the pin routed all 6 in
   30 s. The live rest run instead ripped up 13 neighbours in a 4 mm ring, together with both planes, and closed nothing in about
   23 min. The same targeted set, with the planes replanned too, ran 18 min and lost a net. So the wide first ring and the plane
   replanning are the wrong first choice, not the idea of rip-up.
4. **Placement is the bigger lever.** The 60×60 placement that left the net open is *the same placement* that once routed 32/32
   (no part moved). The 70×70 placement that routed in about 7.5 min is *more compact* than the 60×60 one:
   - spread of the pads: 44×38 mm against 53×47 mm;
   - total signal wirelength (HPWL): 544 mm against 907 mm (40 % less);
   - distance between the open net's two pins: 19 mm against 35 mm.

   The result is consistent with the shorter wiring, not the extra room, doing it. Size and placement changed together, so one
   run cannot separate them.
5. **Altium's autorouter (Situs) works as a first pass when our planes are locked (Q5, live).** It is started from a script, and
   its dialog is pressed by a posted button message. Our plane copper (151 objects) was locked and Mid-Layer 1 and 2 were kept off
   routing, then Situs routed all 124 signal connections of the 60×60 board, BOOT0 included, in 5.6–7.3 min:
   - After the repour: 0 open connections, both planes poured in one piece, 0 vias on an SMD pad.
   - The result was the same in 2 runs.
   - It left 5 short circuits and 6 clearance errors around the crystals, and 47 % more signal wire than our router.

   **Ticking "Rip-up Violations After Routing" removes the shorts** (third test, 2 runs):
   - 0 short circuits and 0 clearance errors, in under 2 min per run.
   - Situs leaves 4 nets open instead. Our router closed them offline in 2 s.

   A hybrid works if our rest path finishes after it. See the integration plan in Q5.

**Recommendation:**
- Do steps 1–5 of the plan below (about 85 lines of Python in all, no new Pascal). With them, "Route the rest" on a 4-layer board:
  - first rips up only the nets that block the open net, then the wider rings;
  - redraws the whole route with `ROUTEBEGIN 1`;
  - pours the planes again, exactly as a full route does.
- Treat placement wirelength as the main fix for "at 60×60 one net stays open". That work belongs to the placer batch running in
  parallel; nothing here touches the placer.

---

## Q1. Why exactly does the rest path refuse 4-layer boards?

### Evidence

Backup `20261213-013342` is the 60×60 board, 31/32 routed with BOOT0 open, just before the 01:32 refusal. `read_pcbdoc` lists these
objects on inner layers (codes 2–31 and 39–54), outside any footprint:

| layer | object | polygon | kind | net | bbox (mm) |
|---|---|---|---|---|---|
| 2 (Mid-Layer 1) | region | yes | 0 (copper) | pour GND | 25.7–85.1 × 25.7–85.1 |
| 2 | region ×4 | no | **1 (cut-out)** | – | 1.8 × 1.8 and 1.5 × 1.5 squares, centred exactly on the unplated pegs of J2 (2 × 1.0 mm) and J1 (2 × 0.7 mm) |
| 3 (Mid-Layer 2) | region | yes | 0 | pour +3V3 | the same |
| 3 | region ×4 | no | **1 (cut-out)** | – | the same 4 squares |

There are no tracks, arcs, fills or vias on layers 2 or 3. All 483 tracks are on layer 1 or 32, and vias carry no layer code.

`route.inner_copper(doc, layers=4)` (`scripts/altium/route.py:2467`) exempts only regions with `polygon` true on the two plane
layers. The 8 cut-outs have `polygon` false, so it returns `[2, 3]`. `capability_check` then says "the board has copper on inner
layers (layer codes 2, 3): this router draws two copper layers only", which is the text seen live.

The cut-outs come from the tool itself. `route_commands` → `_pour_lines` sends one `CUTOUT` per keep-out before each `POLY`, and
`npth_keepouts` makes one keep-out per unplated hole. **Every 4-layer board with an unplated hole (a connector peg or a mounting
hole) is therefore refused**, from the first rest click on. The same refusal reaches the page through `stages.inner_copper` → `board_results._route_rest` → `no_rest`
(commit 52aac47), so the page now hides "Route the rest" on such boards rather than fixing the cause.

With one changed condition (a region of `kind` ≠ 0 is not copper) the same file gives `inner_copper(doc, 4) == []`. That was
checked on the real file.

### Are the other suspected causes real?

- **Inner-layer copper not read as fixed obstacles:** true, but it was not the cause here. `fixed_shapes` maps layers with
  `_both()`, and `_both(2) == _both(3) == ()`. Tracks, arcs and fills on Mid-Layer 2 are dropped, not treated as obstacles. That
  matters as soon as a full route has put signals on Mid-Layer 2 (`plane_signals`). On this board there were none.
- **Plane layers not modelled:** the planes are modelled in the planner (`planes`, drop vias, `pour_cut` / `solid_cut`). With
  `pour_fixed`, a pour on layer 2 or 3 is still dropped by `_both()`, so in a rest run the inner pours are not obstacles. That is
  right only if the planes are poured again afterwards, which the rest run does not do (see Q2 c).
- **negotiate working with `nl=2`:** not a cause. `negotiate.plan` with `layers=4` and a plane on mid2 first runs `nl=2`, then
  `nl=3` (Mid-Layer 2 for signals) when nets stay open (`negotiate.py:980`). The rest call passes `layers` through.

## Q2. What is the smallest sound change?

### What sits behind the gate (by reading; not seen live, because no 4-layer rest run has ever got past the gate)

- **(a) Drawing refuses to add copper.**
  - For a rest run `route_on` calls `route.route_commands(pcb, items, replace=False, …)`, which starts with
    `("ROUTEBEGIN", doc, "0")`.
  - `PcbRouteBegin` (`AdvisorBridge.pas:2326`) answers `ERR the board already has N tracks, vias or pours; nothing was changed`
    whenever the board has copper and replace is not 1.
  - `run_commands` turns any `ERR` into `BridgeError`, and `route_on` restores the backup. The same Altium text was seen in the
    5/12 cloud walk (`docs/cloud-2026-12-05/walks/w3-timeline.txt:563`), there from PCBCHECK.
  - So a rest run that *does* close a net would still end in "Altium refused a step". That holds on 2-layer boards too.
  - The rest runs seen live all closed nothing, so they returned before drawing ("a rest run that closed nothing draws nothing",
    `bridge.py:3986`). That is why the problem never showed.
- **(b) No rip-up on a drawn board.**
  - With `rest_nets` the cache key is `""` (`bridge.py:3952`), so the kept plan is never used and `plan_rest` is never called.
  - Instead `route.plan_routes(only=rest)` routes the open nets with every existing track as a fixed shape.
  - The rip-up that `plan_rest` does (rings of 4 mm, then 10 mm, then every net) exists only for "Route the rest and leave X open"
    right after a failed full route, when nothing is drawn yet.
  - There is also no "delete the copper of net N" command in `AdvisorBridge.pas`.
- **(c) No repour.**
  - The rest run sends `planes=None` and `pour_net=None` to `route_commands`, so no `POLY` is sent.
  - A new via of the rest net through Mid-Layer 1 and 2, or a new Mid-Layer 2 track, would sit inside copper that was poured
    before it existed: a short in the DRC, then a restore.
  - The `P.Rebuild` calls in the .pas follow `POLY` (`AdvisorBridge.pas:2470`) and `SETSHAPE`. There is no command that pours an
    existing polygon again.
- **(d) Mid-Layer 2 copper not seen as an obstacle** (`_both(3) == ()` in `fixed_shapes`, see Q1). `_violations` does know
  layer 3 (`lay = {1: TOP, 32: BOT, 3: 2}`), so the final exact check would catch a clash, but only by dropping the net.

### Recommended plan (smallest sound change)

The idea is to rebuild the kept plan from the board's own copper and reuse the full-route drawing. A rest run on a drawn board then
becomes: read the copper as a plan → `plan_rest` (rip-up, accepted only if no routed net is lost) → if better, redraw everything
with `ROUTEBEGIN 1` and the plane `POLY`s, exactly as a full route draws. No new Pascal. The repour problem disappears because the
planes are poured fresh.

**Step 1 – gate** (`route.inner_copper`, about 4 lines):
- Ignore regions whose `kind` ≠ 0 (cut-outs are not copper), on every layer.
- With `layers == 4`, also accept tracks and arcs on code 3 that carry a net. The router drew them, and step 2 reads them.
- Keep refusing anything else on inner layers (copper on Mid-Layer 1, layers 4–31, internal planes 39–54).
- The page-side check (`stages.inner_copper`) uses the same function, so the button comes back with no further change.

**Step 2 – Mid-Layer 2 copper as an obstacle** (`fixed_shapes`, `negotiate._layers_of` / `_build_fixed`, `Router`; about 8 lines):
- Map layer 3 to the negotiated engine's layer index 2 (`MID`).
- In `Negotiator`, skip any layer index ≥ `self.L`. In the `nl=2` round that layer does not exist; this is the same rule
  `negotiate._plan` already applies to fixed *items* on mid2.
- In the greedy `Router`, skip shapes on layer 2. It routes top and bottom only.

**Step 3 – kept plan from the board** (new `route.plan_from_board(doc, rest, planes)`, about 30 lines):
- Make route items from the doc:
  - tracks on 1, 32 and 3: `kind="track"`, layer, `x1…y2`, `width`, `net`;
  - vias: `x`, `y`, `dia`, `hole`, `net`.
- Fill in the plan fields:
  - `routed` = nets with copper that the board check does not list as open;
  - `failed` = `[(n, "open on the board") for n in rest]`;
  - `widths` from the tracks; `planes`; `pairs = []`; `stats`.
- Pass `plan_rest` the doc *without* routing copper, as `replace=True` builds it (`bridge.py:3870`). The board's copper then exists
  only as `kept["items"]`, so `plan_rest`'s `fixed` decides what stays and what is ripped up.
- Refuse the rip-up path, and fall back to the add-only path, when the board holds copper the router could not have drawn: arcs,
  fills, or copper regions outside footprints and polygons. That is hand-drawn work which `ROUTEBEGIN 1` would remove.

**Step 4 – draw like a full route** (`bridge.route_on` rest branch, about 15 lines):
- When `plan_rest` returned a better plan, send `route_commands(pcb, plan["items"], replace=True, planes=planes,
  pour_net=pour_net, …)`, the same lines as a full route, after the same `REVERT`.
- Drop `pour_fixed` on this path, because the pours are made again.
- The checks after drawing (our `unrouted()` and Altium's DRC against `drc_before`) stay as they are; a failure restores the backup.
- When nothing improved, draw nothing (as today).

| step | files | lines (est.) | new Pascal |
|---|---|---|---|
| 1 gate | route.py | 4 | no |
| 2 mid2 obstacles | route.py, negotiate.py | 8 | no |
| 3 plan from board | route.py | 30 | no |
| 4 rest draw = full draw | bridge.py | 15 | no |
| 5 targeted first ring + plane cut check | route.py, negotiate.py | 25 | no |
| total | | **≈ 85** | **none** |

**Step 5 – a targeted first ring** (`plan_rest`, `negotiate`; about 15 lines):
- Before the 4 mm, 10 mm and all-nets rings, try a ring of only the nets that block the open net. Take them from two sources:
  - the names `_crossed()` already computes for "no way … without crossing the tracks of X", kept in the result as data (for
    example `res["blockers"] = {net: [names]}`), not only as text;
  - the nets with copper within 1.5 mm of each open net's pads, the distance used in `e4_flood.py`.
- Run this ring without the plane nets. Their drop vias stay fixed, as in runs A and C (Q3); run B (planes replanned) took 18 min and lost a net. Then run the plane cut check (Risks). If it closes nothing, fall through to
  the existing rings, which include the planes.
- The acceptance rule stays: keep the retry only when no routed net is lost.

### Risks

- **Time.** `plan_rest` negotiates the open net and its ripped neighbours with `REST_BUDGET` = 4× the full-route cell budget per
  retry. Live, retry 1 (13 neighbours) ran about 23 min and closed nothing (WIN-RUN-1211, line 321). The plan should:
  - cap the rest run at one `SECONDS_MAX` in all, as now;
  - say at the start "this can take up to N min".
- **Redraw cost.** Drawing about 480 tracks and 100 vias again takes the same time as after a full route (minutes in Altium). The
  student sees the same progress rows.
- **Lost hand work.** Covered by the refusal in step 3. The test below proves it.
- **Mid-Layer 2 signals and the +3V3 plane.** When the rest net ends up on Mid-Layer 2, the plane is poured around it
  (`plane_signals` notice). That is the same behaviour as a full route.
- **Plane cuts.** `plan_rest` always adds the plane nets to the nets it rips up, so `_plan` replans their drop vias and runs
  `solid_cut` / `pour_cut` on them, and `_merge` takes `res["planes"]` from that run. The add-only path (`plan_routes(only=rest)`)
  does not: `_plan` drops every plane that is not in `only`. A new via could then cut a plane off from one of its pads, and only the
  post-draw check (`unrouted()` and DRC, then a restore) would catch it. Replanning the planes is not the answer: Q3 run B shows
  it costs 18 min and lost a net. Instead, run the cheap check alone: `solid_cut` / `pour_cut` for each plane net, with its drop
  vias as they are and the new vias as holes. Reject the retry if a plane pad is cut off. That is about 10 more lines in step 5.
- **Not proven here:** that `ROUTEBEGIN 1` followed by `POLY` gives the same planes as the first full route. It is the full-route
  path, but it needs **one live check** on a 4-layer board with unplated holes (connector pegs or mounting holes).
- **Determinism.** The same placement gave 32/32 once and 31/32 four times (WIN-RUN-1211, lines 266, 275, 287, 308, 316), although
  `plan_routes` says "the result is the same for the same board". The segment clock (wall-time stall and segment ends) is the
  likely source. A rest run inherits this. It does not block the plan, but the report of a rest run should not promise
  repeatability.

### Simpler alternative (add-only, no rip-up)

- Step 1 plus a Pascal `ROUTEBEGIN <doc> 2` ("add, remove nothing") plus a `REPOUR` command that runs `Rebuild` on every polygon,
  about 25 lines of Pascal.
- It closes only nets that already have a free way. The 13/12 net had none (Q3), so this alternative would not have helped the
  live case. It is worth having as the fallback for boards with hand-drawn copper.

### Tests that prove it

**Synthetic tests (pure Python, CI):**
1. `inner_copper` on a doc with polygon pours plus `kind` 1 cut-out regions on layers 2 and 3, with `layers=4`, returns `[]`. A
   copper region of `kind` 0 on layer 2 that is not a polygon still refuses. A track on layer 5 still refuses.
2. `fixed_shapes` with a layer-3 track gives a shape on the `MID` layer. A `Negotiator` with `L=2` built from it does not fail,
   and with `L=3` it blocks those cells for other nets.
3. `plan_from_board`:
   - the items round-trip (count and nets);
   - a board with a fill or arc outside footprints returns "has hand copper" and the bridge takes the add-only path.
4. Rest on a drawn board (bridge test with stubbed `run_commands`, like `tests/test_route_rest_pour.py`):
   - the commands are `ROUTEBEGIN … 1`, then every kept plus new item, then the plane `POLY`s;
   - with a plan that loses a routed net, nothing is sent;
   - with no improvement, nothing is sent.
5. A small synthetic board where one 2-pad net is walled in by another net's track: the add-only route fails, and `plan_rest` with
   rip-up closes it with both nets routed. A 10×10 mm grid with two parallel pads keeps this fast.

6. Targeted ring: a synthetic board where net B's track seals net A's pad, with other nets nearby:
   - the failure of A carries `blockers == ["B"]`;
   - `plan_rest`'s first retry rips up only A and B and closes A;
   - the wider rings are not tried.

**One live check** (owner's Altium run):
- On a 60×60 4-layer board with unplated holes and one open net: "Route the rest" draws, the DRC count does not grow, and both
  planes are poured.

## Q3. Would via-in-pad, a narrower neck or one more signal layer have closed the open net?

Setup: on `20261213-013342` (60×60, 31/32), BOOT0 (SW2-1 at (60.75, 40.58) → U1-44 at (71.75, 73.55); U1-44 is a 0.9 × 0.28 mm
LQFP pin) was routed alone by `negotiate._plan` with every drawn track and via fixed. The rules match `route_on`'s rest run:
`pour_fixed`, NPTH keep-outs, planes GND mid1 and +3V3 mid2. Not mirrored: the student's own keep-outs (`python_keepouts`) and the
current and estimate inputs (BOOT0 has none).

| variant | result | cells searched | time |
|---|---|---|---|
| top + bottom (nl=2) | open: "search limit reached … blocked by fixed copper" | 2,174,976 | 16 s |
| + Mid-Layer 2 for signals (nl=3) | open, same reason | 3,256,320 | 27 s |
| nl=2 + via allowed in BOOT0's own SMD pads | open | 2,174,976 | 16 s |
| nl=3 + via in pad | open | 3,256,320 | 27 s |

The cells searched are about (grid cells × layers × 3 width options), so each search **exhausted the reachable area**. It did not
run out of budget.

A flood fill (`e4_flood.py`) shows where the net is shut in. It uses the narrowest width (0.127 mm), the same blocked cells as the
search, and steps across layers wherever a via may stand:

| pad | cells reached (top / bottom / Mid-Layer 2) | via sites reached | other nets' copper within 1.5 mm |
|---|---|---|---|
| SW2-1 (switch) | 283,266 / 319,998 / 340,609, almost the whole board | 737,625 | none |
| U1-44 (MCU pin) | **26 / 0 / 0, the pad's own cells only** | **0** (with via-in-pad also 0) | SD_CD 3, I2C_SDA 6, I2C_SCL 4, GND 4, LED2 2, SPI2_SCK 2 |

So the MCU pin is sealed **at the pin itself**. The tracks of its neighbours, among them the SD_CD track that the live failure text
names, pass right at the end of the pin, and not one cell outside the pad is free for a 0.127 mm track.

What each lever is worth here:
- **Narrower neck:** already in use. The board's `width_min` is 0.127 mm (`NECK_MIN`), and BOOT0's options already include
  `(0.2032, neck 0.127)`. No lever is left.
- **Via-in-pad:** no effect in the experiment. A 0.61 mm via plus 0.152 mm clearance needs 0.457 mm from the via centre to the
  next pin. The next LQFP pin edge is 0.36 mm from the pin centre (0.5 mm pitch, 0.28 mm pins), so a through via cannot sit in
  such a pin. The flood fill confirms it: 0 via sites at U1-44 with via-in-pad allowed. It would need a laser microvia, which is a
  cost step at JLC (HDI) and outside a student board. At the switch end it would fit, but that end was already open.
- **One more signal layer:** no effect. A track reaches Mid-Layer 2 only through a via, and the walled-in pin has no via site it
  can reach. More layers help only where congestion is between pins, not at a pin's own exit.
- **Rip-up (moving the tracks that wall the pin in):** the only lever that acts here. Evidence: with *no part moved*, the full
  route of 20:27 (`20261212-202208`) routed BOOT0 in 9 tracks with 2 vias, 36.9 mm on top and bottom. The way exists; the other
  nets took it.

**Targeted rip-up (experiment `e5_rip.py`):** the routing copper was stripped from the doc (as `replace` does), the open net plus
the named nets were negotiated again with `negotiate.plan(layers=4)`, and every other drawn track and via was fixed. The budget was
120 M cells; the engine's own exact check ran on the result.

| run | nets ripped up | result | lost | time | cells |
|---|---|---|---|---|---|
| C | BOOT0, SD_CD (the net the failure text names) | both routed, 0 Mid-Layer 2 tracks | none | 13 s | 0.49 M |
| A | BOOT0 + the 5 signal nets within 1.5 mm of U1-44 | all 6 routed, 1 Mid-Layer 2 track | none | 30 s | 1.95 M |
| B | A + both plane nets (GND, +3V3), replanned | BOOT0 routed, but I2C_SCL lost ("crossing the tracks of I2C_SDA"): rejected | I2C_SCL | 1067 s (18 min) | 88.8 M |
| live rest retry 1 | BOOT0 + 13 neighbours in a 4 mm ring + planes | closed nothing | – | about 23 min | – |

Run B is the same idea as the live retry: the planes are ripped up with the signals. It is 80 times slower and loses a net. The
cost is in replanning every GND and +3V3 drop via, not in the signals.

In A and C the planes were not replanned: their drop vias stayed fixed, and Mid-Layer 2 was open to signals (`planes=None`). On the
real board a Mid-Layer 2 track is poured around, as after a full route.

**Most important generic lever: rip-up of the walling tracks in the rest run, i.e. steps 1–5 above, with the targeted ring of
step 5 first.** A second, cheaper one for
the full route is to give a fine-pitch pin's escape priority: lay the first few cells out of each fine-pitch pin before long
nets, so a long net cannot seal a pin off. That is a change to the order of the full route, not to the rest run, and it is not
sized here.

## Q4. Is placement density the bigger lever?

| board | pads | pad spread | share of the board | pads per third of the height (bottom, middle, top) | signal HPWL | BOOT0 pin distance | route |
|---|---|---|---|---|---|---|---|
| 60×60 (`20261213-013342`) | 189 | 53 × 47 mm | 69 % | 18 / 29 / 142 | 907 mm | 34.8 mm | 31/32 after 23–29 min (4 of 5 runs); 32/32 once |
| 70×70, resized, same placement (`20261213-013515`) | 189 | 53 × 47 mm | 50 % | 22 / 36 / 131 | 907 mm | 34.8 mm | not routed |
| 70×70, placed again (now) | 189 | 44 × 38 mm | 34 % | 167 / 22 / 0 | **544 mm** | **19.1 mm** | 32/32 in about 7.5 min |

HPWL is the half-perimeter wirelength of every net except GND and +3V3. Thirds run from the board's lower y edge.

What the numbers show:
- The 60×60 and 70×70 placements are two different placements. The one that routed fast needs **40 % less wire** and fits in a
  44 × 38 mm area, which is smaller than the 53 × 47 mm the 60×60 placement spread over.
- Both placements crowd one side: three quarters of the pads in one third of the board. At 60×60, the long nets run from that dense
  band to the far third. At 70×70 the band is compact and the nets are short.
- The placement of 202208 and 225136 is identical (0 of 32 parts moved; also 0 between 225136 and 013342). So "60×60 cannot route"
  is wrong: that placement is *on the edge*, and the outcome depends on the search order and the clock.

**Conclusion:**
- Placement quality, measured as total wirelength, is the bigger lever: about 40 % less wire turned a 23–29 min, 31/32 route into
  a 7.5 min, 32/32 one.
- A placement as compact as the 70×70 one would very likely route at 60×60 too. That is not proven here, because it would need a
  placer run.
- The router change in Q2 makes the edge cases recoverable without a bigger board. It does not make up for a long-wired placement.
- A cheap generic hint for the placer batch: report HPWL after placing, and prefer the candidate with the lower HPWL.

## Q5 (added at the owner's request). Can Altium's own autorouter (Situs) do the first pass?

Live test, 13/12 09:46–10:20, on a copy of the 60×60 31/32 board (`20261213-013342`). The copy lives in
`C:\Users\Public\Documents\Altium\situs-test-1213\`. The project files were not touched, and the Altium lock was held for the
whole test.

**How it ran:**

1. `RunProcess('PCB:AutoRoute')` with `Action=All`, from a sandbox script. It opens the modal `TSitusSetup` dialog ("Situs
   Routing Strategies") and waits. This confirms the 23/10 note.
2. `BM_CLICK` on the dialog's "Route All" button does nothing, because `TXPBitBtn` ignores it.
3. A posted `WM_LBUTTONDOWN` / `WM_LBUTTONUP` addressed to that button works. This is the same way the MCP server's `run_drc`
   presses "Run" (`altium-mcp/server/drc.py`). No real mouse is used, and nothing outside Altium is touched.
4. Situs routed for about 2 minutes. `RunProcess` then returned, and the script ended normally.

**Result:**

| check | result |
|---|---|
| Signal nets | all routed, BOOT0 included (13 tracks). `get_unrouted_connections` reported 0 before the repour |
| Clearance, short circuit, width (Altium DRC) | 0, 0, 0 |
| Vias inside SMD pads | 0. No via touches a pad edge either |
| Vias | 39, down from 96 |
| Tracks per layer | top 280, bottom 28, **mid1 (GND plane) 7, mid2 (+3V3 plane) 5** |
| Plane nets after the repour | **51 open connections**: GND 33, +3V3 18. The +3V3 pour on mid2 poured 0 regions |
| Silk to solder mask | 16 hits, from new vias and tracks near reference designators |

**Why the plane nets break:** "Lock All Pre-routes" is off by default, so Situs ripped up the drop vias that join the GND and
+3V3 pads to their planes; only 2 GND and 0 +3V3 vias are left. It treats the unrepoured pours as if they still connected those
pads, and it routes signal tracks through both plane layers. Until the pours are repoured, the board looks complete
(`get_unrouted_connections` = 0). After the repour, the planes are cut off.

**What this means:**

- Situs can be started from a script, using the same dialog press the MCP server already uses for DRC. The claim that it
  "cannot run from a script" no longer holds. It does need a modal dialog pressed from outside, which is less robust than our own
  router.
- It closed the net our router could not close, at the same placement, in about 2 minutes, with clean clearances and no via in a
  pad.
- It does not respect our plane model. A first pass by Situs would need, before it runs:
  - the planes kept off the routing layers, either as plane layers in the stack or with a routing-layers rule that excludes mid1
    and mid2;
  - the drop vias locked as pre-routes.
  
  After it runs, our own steps would follow: repour, check that every plane still reaches all its pads (`solid_cut` /
  `pour_cut`), add missing drop vias, then run DRC.
- **Not tested yet:**
  - a run from a board with no copper;
  - a run with mid1 and mid2 kept off the routing layers;
  - how stable the result is from run to run;
  - whether Situs ever puts a via in a pad on denser boards.

  These are the next live checks, if this path is taken.

### Second test: the hybrid (our planes and drop vias locked, Situs routes the signals)

13/12 11:40–12:17. Two fresh copies (`situs60b`, `situs60c`) of the same 60×60 board, each prepared by a sandbox script:

- All signal tracks, arcs and vias deleted (428 objects).
- Every GND and +3V3 track and via locked (`Moveable := False`, 151 objects). The two pours were kept.
- The `RoutingLayers` rule set to top and bottom only (`SetState_RoutingLayers(eMidLayer1/eMidLayer2, False)`).

Then `PCB:AutoRoute` with `Action=All` ran, the dialog was pressed by posted button messages, the pours were repoured, and the
board was saved and checked.

| check | run 1 (`situs60b`) | run 2 (`situs60c`) |
|---|---|---|
| Situs time (RunProcess) | 339 s | 436 s |
| Signal connections routed (Messages panel) | 124 of 124 | 124 of 124 |
| Un-routed (Altium DRC after the repour) | **0** | **0** |
| Planes after the repour | GND 1 piece, +3V3 1 piece | same |
| Locked plane copper kept | 151 of 151 | 151 of 151 |
| Tracks on mid1 / mid2 | 0 / 0 | 0 / 0 |
| Vias (signal) | 85 (26) | 85 (26) |
| Vias on or touching an SMD pad | 0 | 0 |
| Short circuit / clearance (DRC) | **5 / 6** | **5 / 6** |
| Width / hole-to-hole / mask sliver | 0 / 1 / 1 | 0 / 1 / 1 |
| Silk to solder mask | 33 | 33 |
| Signal wire length | 1174 mm | 1174 mm |

**Reading the table:**

- **The planes survive.** GND and +3V3 are complete after the repour. Our open-connection check on the read-back file (signal nets,
  pours not read) is empty as well.
  - `solid_cut` / `pour_cut` are methods of the planner and run on a plan, not on a drawn board. The equivalent check on a drawn
    board is Altium's un-routed count after the repour, together with the number of poured pieces per plane. Both are clean here.
- **Situs closes the pin our router could not reach.** BOOT0 is routed, at the same placement.
- **Not clean on its own.**
  - The 5 shorts and 6 clearance errors are all between crystal and reset nets beside U1, Y1 and Y2 (NRST × HSE_OUT,
    OSC32_IN × OSC32_OUT, NRST × OSC32_OUT). They include a 27 mm straight OSC32_OUT track. "Rip-up Violations After Routing" was
    off (the default), so Situs left the conflicts in place.
  - Signal wire is 1174 mm against 801–822 mm from our router, at fewer vias.
  - Silk-to-mask hits rise from 16 to 33.
- **Stable.** The two runs gave identical counts, lengths and violations. Only the time varied, 339 s against 436 s.
- **Altium stayed slow after run 2.** For about 15 minutes after `RunProcess` returned, the MCP could not start a script. Its log
  shows requests picked up late ("No request file found"). The window still answered window messages, and the next try worked.
  An integration must wait for Altium to come back, not treat this as a failure.

### Third test: the hybrid with "Rip-up Violations After Routing" ticked

13/12 16:23–16:32, at the owner's decision. Altium had been restarted, so it ran as a fresh instance (PID 8280). Two fresh copies
(`situs60d`, `situs60e`) of the same 60×60 board were prepared exactly as in the second test: 428 signal objects deleted, 151
plane objects locked, and the plane layers switched off in `RoutingLayers`.

In run 1 the presser clicked the "Rip-up Violations After Routing" check box (posted button messages, as for "Route All"),
captured the dialog, then pressed "Route All". The capture shows the box ticked, with the strategy "Default Multi Layer Board" and
"Lock All Pre-routes" off. Altium keeps that choice, so run 2 only captured the dialog and pressed "Route All": the box was still
ticked.

| check | run 1 (`situs60d`) | run 2 (`situs60e`) | second test, for comparison |
|---|---|---|---|
| Situs time (RunProcess) | **117 s** | **113 s** | 339 / 436 s |
| Short circuit / clearance (DRC) | **0 / 0** | **0 / 0** | 5 / 6 |
| Un-routed (DRC after the repour) | 5 connections | 5 connections | 0 |
| Open signal nets (our `unrouted`) | HSE_OUT, NRST, OSC32_IN, OSC32_OUT | same | none |
| Net antennae (dangling stubs) | 9: 7 on the 4 open nets, 2 on locked GND copper | 9 | not recorded |
| Planes after the repour | GND 1 piece, +3V3 1 piece | same | same |
| Locked plane copper kept | 151 of 151 | 151 of 151 | 151 of 151 |
| Tracks on mid1 / mid2 | 0 / 0 | 0 / 0 | 0 / 0 |
| Vias (signal) | 84 (26) | 84 (26) | 85 (26) |
| Vias on or touching an SMD pad | 0 | 0 | 0 |
| Width / hole-to-hole / mask sliver | 0 / 1 / 1 | 0 / 1 / 1 | 0 / 1 / 1 |
| Silk to solder mask | 33 | 33 | 33 |
| Signal wire length | 1157 mm | 1157 mm | 1174 mm |

**Reading the table:**

- **The shorts are gone.** With the box ticked, Situs takes up the routes that break a rule instead of leaving them. The 4 nets
  that had been shorted around U1, Y1 and Y2 are now open, with leftover stubs: 7 of the 9 net antennae are on them. The other 2
  are GND tracks of our locked plane copper (one top, one bottom, near x 2034–2068 mil), which a rip-up of signal nets does not
  touch. Step 5 must therefore count net antennae too.
  - An open net is a safe state: our rest path knows how to finish it. A short is not safe: it has to be found and taken up first.
- **Our router closes the rest at once.** Offline, on `situs60d`, the 4 open nets were ripped up (their stubs too) and
  negotiated again with `e5_rip.py`, with all other Situs copper and the locked planes fixed. All 4 routed in 2.0 s, using 0.1 M
  expansions and nothing on Mid-Layer 2, and no net was lost.
  - This was planned offline only, not drawn. It was not passed through `_violations` or Altium's DRC.
- **Stable and faster.** The two runs gave identical results, and each took under 2 minutes instead of 6–7.
  - Part of the speed-up may come from the fresh Altium instance; the earlier runs were in an Altium that had been open for hours.
- **Same cost as before.** About 41–44 % more signal wire than our router (1157 mm against 801–822 mm; approximate, as it counts the stubs and misses the 4 open nets), and 33 silk-to-mask hits.
- **Side effect.** The check box stays ticked in this user's Altium. That is the better setting, but the system must set it on
  purpose, not inherit it.

### Conclusion and integration plan

**Conclusion:** a hybrid works.
1. Our planner lays down the planes and drop vias.
2. They are locked, and Situs routes the signals on top and bottom only, with "Rip-up Violations After Routing" ticked.
3. Our rest path closes the few nets Situs leaves open.

With the box ticked, Situs left no short and no clearance error in two runs. On this board, the 4 nets it left open were closed
by our router in 2 s, offline. It is still not a replacement for our router, because of the wire length and because it leaves
nets open. It is worth having as the recovery when our router leaves nets open, which is the case of the live run.

**Steps:**

| # | step | file | size |
|---|---|---|---|
| 1 | `SITUS` command: lock the plane-net copper, switch the plane layers off in `RoutingLayers`, `RunProcess('PCB:AutoRoute')`, put the rule back, repour, save. Answer `OK <seconds>` | `bridge/AdvisorBridge.pas` | ~45 |
| 2 | Dialog presser: a thread that waits up to 60 s for `TSitusSetup` of the Altium process. It makes sure "Rip-up Violations After Routing" is ticked and "Lock All Pre-routes" is off; both are toggles whose state Altium remembers, so it reads them first and clicks only to change them. Then it posts `WM_LBUTTONDOWN` / `WM_LBUTTONUP` to "Route All". On a timeout it closes the dialog (WM_CLOSE = Cancel) and reports "not started" | `bridge.py` (new helper, same pattern as altium-mcp `drc.py`) | ~60 |
| 3 | `route_on(..., engine="situs")`: plan and draw the planes and drop vias first (the existing planes-only path), then send `SITUS` with the presser running and a timeout of ~15 min. The UI shows elapsed time every 10 s, as the 120 s segment rule asks | `bridge.py` | ~60 |
| 4 | Cleanup: read the board back and list the open signal nets with our `unrouted`. Run the rest path on them: their leftover stubs are ripped up and they are rerouted by our router, with all other copper fixed (Q2 steps 1–5). Any short or clearance pair Altium's DRC still reports is mapped to its nets and treated the same way, as a safety net | `bridge.py`, `route.py` | ~40, on top of Q2 steps 1–5 |
| 5 | Accept only when Altium's DRC shows 0 un-routed, 0 short circuits, 0 clearance errors and 0 net antennae, each plane is one piece after the repour, and no via sits on an SMD pad. Otherwise restore the backup and fall back | `bridge.py` | ~25 |
| 6 | Offer: "Route with Altium's router" only for a board our router left open, or as an engine choice. Never silently | `stages.py`, UI | ~20 |
| 7 | Tests (stubbed `run_commands` and presser): dialog found and pressed; dialog not found, so Cancel and fall back; shorts handed to the rest path; acceptance gate | `tests/test_route_situs.py` | ~120 |

That is about 250 lines of Python and 45 of Pascal, on top of the Q2 plan, which step 4 needs.

**Risks:**

- **The dialog press is UI automation.** Altium's dialog, its class name (`TSitusSetup`) or its button text could change in
  another version. The fallback: if the dialog is not seen within 60 s, or Situs does not return within the limit, close the
  dialog with WM_CLOSE (Cancel), restore the backup and run our own router. No dialog is ever left open.
- **Situs settings are per user.** The strategy, "Lock All Pre-routes" and "Rip-up Violations" come from the user's last choice in
  the dialog. The tests used the default strategy, "Default Multi Layer Board". The third test showed that ticking "Rip-up
  Violations" by a posted click removes the shorts.
  - The check box is a toggle. Reading its state (`TXPCheckBox`) without a capture is not tested yet.
  - If its state cannot be read reliably, the acceptance gate in step 5 still catches a short, and step 4 treats it as an open net.
- **Run time.** 2 min with a fresh Altium, 6–7 min in one that had been open for hours. It runs in one blocking `RunProcess`, so
  it cannot be split into 120 s steps, and progress can only be elapsed time. Altium can then stay slow for minutes, so the next
  command has to wait and retry.
- **Wire length and silk.** About 45 % more signal wire, and double the silk-to-mask hits. For a student board that is
  acceptable but not good, and our router's result should be preferred when both finish.
- **Not yet tested:**
  - a 2-layer board with a bottom GND pour;
  - a denser board, where a via in a pad could appear;
  - a student's custom strategy left in the dialog.

**Fallback order:** our router, then targeted rip-up (Q2), then Situs (this plan), then the student.

## Appendix: experiment scripts (not committed)

Copies are in the shared notes folder of this group of sessions, under `router-research-1213-scripts/`, with the JSON outputs of
`e2.py`. Run them from the repository root.

- `survey_layers.py`: object counts per layer and `inner_copper(doc, 2|4)` for every backup.
- `files.py`: board size, routed nets and tracks per backup; finds the 60×60 31/32 and 32/32 copies.
- `e1.py`: the inner-layer objects of `20261213-013342`, the patched `inner_copper`, the rules, the placement diff and the BOOT0 pads.
- `e2.py <board> nl2|nl3 0|1`: the open nets routed alone against the drawn copper with `negotiate._plan` (Q3 table).
- `e3.py`: placement density and HPWL (Q4 table).
- `e4_flood.py <board> 0|1`: flood fill of the open net's reachable cells per layer, with and without via-in-pad.
- `e5_rip.py <board> <M cells> <nets> 0|1`: targeted rip-up of the open net plus the named nets (plus the planes with 1), all other
  copper fixed.

All are read-only. They read the board files with `altium.pcbdoc.read_pcbdoc` and write nothing to the project.
