# Edits in Altium: the banner, Update from Altium, and hand edits

The system reads the SchDoc and PcbDoc files from disk. A change exists for it only once you **save** in Altium; unsaved edits never
reach it.

## What it does

- **Banner, no reload.** The page polls the state every 4 s. When a linked SchDoc or PcbDoc was saved with content the system has not
  taken in, a banner says so ("Saved in Altium: ..."). Only the files' size and time are looked at each poll; a file is hashed only when
  they change. The tool's own writes (Draw, Place, Route, ...) are never shown: every Altium run takes in what it wrote
  (`scripts/altium_watch.py`, called from `bridge.run_commands`). Nothing shows while a step of ours is running.
- **Update from Altium.** The banner's button reads the saved SchDocs, joins their wires, labels and ports into a netlist, and shows what
  would change in the system's netlist sheets: pin connections, parts added, parts deleted, values that differ from the BOM. Apply writes
  the sheets (each write is undoable, `sheet-log.jsonl`, by `altium-sync`), proposes deleting the BOM line of a deleted part (a card to
  approve), and notes the update in the chat for the agent (`scripts/altium_sync.py`). Parts without a designator stop it: annotate first.
- **The agent knows.** While a saved change is not taken in, the agent's context says so and it is told not to answer from the old design.
- **Place again keeps hand moves.** After every placement the tool records where it put each part (`.advisor-placed-poses.json`
  beside the PcbDoc). A replace placement compares the saved board with that record: a part you moved or turned on the top side stays
  exactly where you put it and the others are placed around it (`bridge.hand_moved`). A part moved to the bottom side is placed on top
  again, with a warning. `ignore_hand` in the Place request places everything anew.
- **Draw again does not lose wiring.** A redraw of a sheet you edited by hand and saved, and did not take in, is refused, before any "replace?" question (the refusal comes first, the page offers Update from Altium and, as a second click, "Draw anyway (your changes are lost)"): press Update
  from Altium first. After the update the redraw keeps your wiring and parts (they are in the netlist) and lays the sheet out anew.

- **Route again keeps hand routing.** After every route the tool records the tracks, arcs and vias it drew, per net
  (`.advisor-routed-copper.json` beside the PcbDoc; a new placement removes it). A net whose saved copper differs from that record was
  routed, moved or deleted by hand (`bridge.hand_routed`). A full Route (and the rest run) keeps the complete hand-routed nets as they are:
  they are fixed obstacles and are never ripped up. Because Altium's script can only clear all copper or none, a full Route on such a board
  becomes a rest run: it routes the nets still open, adds to what is there, and says "kept as you routed them: N nets". A hand net that is
  still open is routed on like any open net. With nothing open it draws nothing and says so. Copper the tool cannot draw again (arcs,
  other layers) takes the add-only path, nothing is redrawn. The button "Route again, ignoring my hand routing" (and "Place again,
  ignoring my hand moves" for parts) routes or places everything anew; both buttons show only when hand work was kept.

## Test on Windows with Altium

1. Open a project that is drawn and placed. No banner shows.
2. In Altium move a part on the board, **do not save**. No banner after 10 s.
3. Save (Ctrl+S). Within about 5 s the banner shows the PcbDoc, with no reload.
4. Press Update from Altium, then Apply. The banner goes away; the chat has the note.
5. Press Place again (Replace the placement). The part you moved is where you put it; the result says "Kept 1 part ...".
6. In the schematic, move a wire of one pin to another net, add a resistor (annotate it), delete a part. Save. The banner shows the SchDoc.
7. Press Draw again before updating: it refuses and points at Update from Altium. Nothing changed in Altium.
8. Update from Altium: the preview lists the pin change, the added and the deleted part. Apply. The deleted part's BOM line has a delete card.
9. Ask the agent about the pin you rewired: it answers with the new net.
10. Altium's own autosave (Preferences > System > Backup) must not show a banner: it writes to the backup folder, not to the document.
    If a banner shows without a save, tell us.
11. Route the board. In Altium move or add a track of one net, **save**. Press Route again (replace): the answer says "kept as you routed
    them: 1 net", the track is where you put it, no open nets and the DRC is as before.
12. Press "Route again, ignoring my hand routing": the whole board is routed anew and your track is gone.
13. Place again after a hand move: the notice shows "Place again, ignoring my hand moves"; it places every part anew.
