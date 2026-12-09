# Engineer review, S6 (Rules / Routing / DRC), project Final-E2E-4L-R3

## Video highlights
- S6-31-routing-35of35.jpg | Router finishes 35/35 nets, planes checked in the saved file, no open nets.
- S6-51-rule-did-nothing-0p1-no-source.jpg | Agent disowns its 0.1 mm JLC limit, which the system sources (P1).
- S6-47-drc-still-11-to-fix.jpg | The J1 mask rule the agent prescribed changes nothing: still 11 to fix.
- S6-67-check-board-no-change.jpg | All findings accepted with "Make it anyway", but Outputs stays blocked.

## Verified OK (with evidence)
- HoleSize import correct: preset `HoleSize` Min 12 mil / Max 248.0315 mil (0.305-6.3 mm), `scripts/jlc_preset.py:174-177`; import log
  `altium-log.jsonl` 00:16:03 updated HoleSize plus 6 created and 7 updated, which matches S6-13. The 3.2 mm holes now pass (`board-facts.json` h1 "met").
- Route result is backed by data: `altium-log.jsonl` 00:21:49 lists 35 routed, `failed: []`, 663 tracks, 138 vias, `problems: []`, Un-Routed 155 -> 0.
  Plane copper is checked fail-closed in the saved file (`scripts/altium/bridge.py:3454-3461`), so with `problems: []` the plane claim stands.
  The log record has no `planes` field, so the "GND mid1 / +3V3 mid2" text has no audit trail in the project data (see below).
- The JLC-reject classification of the 11 J1 slivers is correct. The narrowest is 3.881 mil (0.0986 mm), between pads J1-A1B12 and A4B9 (`board-log.jsonl` line 5).
  The limit is 0.10 mm (`readiness.py:41,84-85`), taken from `shared/reference/jlc/pcb-capabilities.en.md:103` (P1, 1 oz green). Line 105 there adds
  that JLCDFM shows Danger below 4 mil, so 3.88 mil is a real reject.
- The agent was right to refuse plane and diff-pair rules: they are not in the preset or Extra rules (S6-11), and it said so instead of inventing a way to do it.

## Findings
- [WRONG] Agent says the sourced JLC limit has no source: S6-51 says "I gave you 0.1 mm earlier without a source, so JLC's real limit is unknown".
  The system holds that number with a source (`jlc_preset.py:204-209` fab_min 0.10, fab_basis "JLC mask bridge [P1]"; `pcb-capabilities.en.md:103,105`).
  So the agent made a sound fab-reject look doubtful at the moment the student was deciding to accept it. Owner priority 1 (no
  hallucination) also covers wrongly retracting a correct, sourced fact. Cause: the chat agent does not look up the preset's fab_basis or the reference
  before it rates its own earlier claim. The pages never show the limit with its source either (S6-64, C201).
- [WRONG] The system's own preset created the 11 rejects and did not warn. Before the preset the sliver count was 0 (rule 10 mil, `board-log` line 2). After
  `SolderMaskExpansion` 2 mil was applied to all pads it rose to 115, 11 of them JLC-reject (lines 3-5). `jlc_preset.py:187-191` itself says 2 mil is
  "the advisor's start value ..., not a JLC standard". Applying a non-JLC value to the whole board, without checking fine-pitch footprints, turned a
  clean USB-C footprint into a fab-reject. Apply rules said "Your board matches the preset" (S6-13) and did not mention it.
- [WRONG] The make-anyway decision made in Findings does not unblock Outputs. `ui/js/views/ledger.js:133-138` asks "Make it anyway" and sends
  `make_anyway: true`, but `scripts/ledger.py:551` only stores `accepted_anyway` on the finding. The Outputs gate reads only `outputs-override.json`
  (`readiness.py:315-343`), which is written only by the Outputs-page Make anyway (`readiness.py:346`, `serve.py:5632`), and that file does not exist in
  the project. So the student confirmed the same decision once, and the rail keeps "11 to fix" while Outputs stays blocked (S6-67, C205/C206). Two separate
  override paths with the same label. The rail and the gate (`readiness.summary`, `drc_open`) never read the ledger accepts.
- [WRONG] The agent's J1 fix was not checked before it was given and had no effect afterwards. The J1 rule was imported correctly (`rules.json`: InComponent('J1'),
  0.7874 mil, priority 1; `altium-log` 00:25:45 created) and the DRC ran after it (`board-log` line 4, 00:26). The count stayed 115/11. If the rule had worked,
  the arithmetic says the dam would be 0.0986 + 2(0.051-0.020) = 0.16 mm, so all 11 would clear, but nothing changed. The agent then guessed "mask expansion
  set by hand on the J1 pads ... unverified" (S6-51). Neither the agent nor Check board compares the targeted violations before and after a rule change. The real
  cause is for Alti to check in Altium (pad-level mask override on J1). Unverified here.
- [FRICTION] Three findings for one defect: F-030 (DRC sliver), F-032 and F-033 (added by the agent in chat) all cover the same 11 J1 dams (C200). There is no de-duplication
  against open DRC findings when the agent adds one.
- [FRICTION] The USB pair result is not reported. The route record (`altium-log` 00:21:49) has no coupling, gap or skew for USB_DP/USB_DM, only width 0.2032 mm.
  Before routing the app promised it would say whether the pair was coupled (C196). The router does not write the pair outcome into the record, so the
  agent can only answer "unknown" (S6-39). That answer is honest, but the requirement stays unverifiable.
- [FRICTION] The plane claim has no audit trail: the `route-pcb` log entry has no `planes` map. After Check board the route summary leaves the Checks chip (C201),
  so later the student cannot find what L2 and L3 are from the page or the project data.
- [COSMETIC] Empty "()" in the Outputs refusal (C205). `readiness.py:340` builds the rule list with `drc_class(k)` per rule name. "Minimum Solder Mask Sliver" is
  "unclassified" by name (it is a reject only per measured line, `line_class`), so the list is empty. The same mismatch is at `readiness.py:271`: `why`
  is hardcoded as "short circuits and unrouted nets", which is wrong for mask-sliver rejects.
- [COSMETIC] The second Check board did run (`board-log` line 5 at 00:33:03; `ops.json` drc history has 3 runs, 4.5 s), but S6-67 shows no progress.
  The student concluded "no visible run". The result is the same because the gate ignores accepts (see above).
- [COSMETIC] The +5V card is marked "No source" although it cites the Idea's 500 mA (C191). Every reply ends with "the denied command was not run again" although the student denied nothing.
  The internal tool-denial state leaks into the student's reply text.

## Counts
BLOCKER 0, WRONG 4, FRICTION 3, COSMETIC 3.
