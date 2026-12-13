# End of session 13/12/2026: edits in Altium (banner, Update from Altium, hand edits kept)

Branch: `claude/ecstatic-mayer-w4jm4p` (pushed; no PR yet). Commits on top of main e112d65:
`13c63fbf` (the feature), `8c61ccfc` (Place button passes keep_hand only when asked).
Session: https://claude.ai/code/session_01TXY57qjnAX3tY4XzuxP3bJ (cloud, no Windows/Altium).

## Why
The owner asked: when a student fixes something in Altium by hand, the system must take it in, not repeat the old error, and say
by itself, without a reload, that something changed; unsaved Altium edits must never reach the system.
Found on the way: only the board checks read the PcbDoc. The schematic review, the BOM count and Place read the system's own
netlist sheets (netlist/<id>.json), so a hand edit of the schematic never reached them. "Update from Altium" closes that gap.

## What was built
- `scripts/altium_watch.py`: the saved SchDoc/PcbDoc files of the linked project vs what the system knows
  (`projects/<p>/altium-seen.json`; stat each poll, sha256 only on change). The tool's own writes are taken in after every Altium run
  (hook in `bridge.run_commands`). Silent while a run of ours is going on. `model.build` -> `altium_changes`.
- UI `ui/js/altiumsync.js` + host `#altium-changes` in `ui/index.html`: banner "Saved in Altium: ...", shown from the 4 s state
  poll; Update from Altium -> preview -> Apply.
- `scripts/altium_sync.py` + `GET/POST /api/altium/sync` (serve.py): joins the saved SchDocs (checks.schematic), maps drawn ASCII
  aliases back, diffs pins / added / removed parts against the drawn netlist sheets; Apply writes the sheets (sheet-log, by
  `altium-sync`, undoable), proposes BOM deletions (cards), syncs the baseline, writes a chat note for the agent. Unannotated parts stop it.
- Agent context (`scripts/agent.py`): `altium_saved_not_taken_in` while a saved change is not taken in.
- Place again (`bridge.place_on`, replace): parts moved/turned by hand on the top side are kept (`hand_moved` vs
  `.advisor-placed-poses.json` beside the PcbDoc, written after every good placement) and passed as `rules["fixed"]`.
  `ignore_hand` in the Place request opts out (server only, no UI button yet). Replace wording in previews.js updated.
- Draw again (`bridge.draw_schematic`): refuses a redraw of a sheet edited by hand and not taken in (`altium_watch.hand_edit`).
- `project.reset` also deletes `altium-seen.json`. Docs: `docs/ALTIUM-SYNC.md` (behaviour + Windows test list).

## Tests
- New: `tests/test_altium_watch.py`, `tests/test_altium_sync.py`, `tests/test_hand_edits.py` (20 tests, pass).
- Full suite `-m "not slow and not windows and not altium"`: the only failure left is
  `tests/test_e2e1212_j_ui.py::test_export_menu_gate_find_a_part_and_missing_refs_in_the_page`, which fails the same on e112d65
  (before this work): not caused here, not fixed.
- UI checked with Playwright in the cloud: the banner appears by itself after a file save and goes after Update.

## Not done / open
1. Not run against real Altium. The Windows test list (10 steps) is in `docs/ALTIUM-SYNC.md`. Key unknown: that Altium's
   autosave writes only to its backup folder (a banner without a save would mean it touches the document).
2. Route again still replaces hand-routed tracks (unchanged).
3. No UI button for "place everything anew, ignoring my hand moves" (`ignore_hand`).
4. Hand moves are detected only for parts the tool placed after this change (the poses record starts with the next Place).
5. Parts added in Altium on a SchDoc the system does not track are listed, not imported.
6. The Altium extension (in-Altium chat panel) was discussed and set aside: it needs Altium SDK access (Developer Center enrollment;
   the SDK may still be a closed beta). Not started.

## Next
Owner runs the Windows test list on a drawn and placed project; then merge the branch if it passes.
