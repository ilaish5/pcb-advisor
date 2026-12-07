## Video highlights
S5-08-placement-warnings.jpg | The tool itself warns: Y2 is 8.1 mm from the MCU, over the 5 mm limit.
S5-16-preview-fit.jpg | 50 parts placed on 50x50 mm, 4 layers, USB-C on the top edge.
S5-26-place-failed-again-J1.jpg | Re-placing fails with "no room on an edge", while the first placement is fine.

# ALTI S5 (Placement), Final-E2E-4L-R2.PcbDoc (read from the file, 7/12; Altium not touched)
Method: pcbdoc.py read (geometry), dump.py, .advisor-placement-records.json, student shots. The altium MCP read tools (check_placement, stackup, render_pcb) work on the FOCUSED board, which was C6.PcbDoc (not ours), so they were not used for judging. render_pcb on our file draws only designators (no footprints), so there is no Altium picture of the board; the 3D/2D screenshots were not taken, so as not to change the Altium focus. Unverified visually.

Verified OK (file data):
- 54 parts (50 + H1-H4), all on Top, inside the outline 50x50 mm (25.4..75.4), 0 outline-box overlaps between any two parts.
- Stack: 4 copper layers (Top 0.04, Mid1 0.015, Mid2 0.015, Bottom 0.04 mm), FR-4 0.21/1.065/0.21 mm, about 1.5 mm total. ensure_stack result is correct.
- Mounting holes 3.2 mm at 3.5 mm from the corners, 1.6 mm of material to the edge.
- Decoupling pad distances (system's own records): all caps 2.35-3.04 mm from their supply pin, within the 3 mm rule (C15 3.04, C5/C25 about 3.0 are borderline).
- Crystals: Y1 (HSE) 4.9 mm from U1 pin 5, inside the 5 mm limit; Y2 (LSE) 8.13 mm from pin 4: over the limit and reported honestly as a warning.
- J1 (USB-C): on the top edge, shield and mouth side toward the edge (pads of the signal row at y 67.3, shield pins at 72.3, edge at 75.4). Faces out. Gap to edge about 0.5 mm.

## Findings
- [WRONG] microSD J2 mouth probably faces into the board, not out: J2 is "on the right edge" (x 65.96, rot 0) but its contact row (pads 1-9) runs along X at y 54.5 and the shield pins 11/12 are at y 44.35, so the card slides along Y and the opening is on the low-Y side (toward J3 and the board centre). A student cannot insert the card from the edge. Placer treats "on the edge" as position only and does not check the insertion direction for card sockets. Needs a visual check in Altium (not done), confidence medium-high.
- [WRONG] Y2 (32.768 kHz) placed 8.13 mm from U1 pin 4 although room exists; the placer knows the limit (warning shown) but does not fix it, and there is no one-click way to improve it. Placer should optimise crystal distance as a hard goal or say "cannot".
- [WRONG] U1 supply pins 24 (VDD) and 9 (VDDA) have no cap within 3 mm (warning S5-08). Same cause: warn only, no retry; the board then goes to routing with a known violation of the system's own rule.
- [FRICTION] Re-place after "Hold J1 / Hold J2 there" fails twice (about 1.5 min each) with "J1: no room for the connector on an edge" (C103, C105): two connectors held on one 50 mm left edge, the system lets the student hold both, then fails late with no hint. The first placement stays, which is safe.
- [FRICTION] Board outline was 152.4x101.6 mm and the header said 2 copper layers before placement (C99); stack/size only matches the idea after Place parts.
- [COSMETIC] USB-C body leaves 0.5 mm to the board edge; a receptacle normally sits flush or slightly overhanging, a 0.5 mm gap may block the plug with a thick enclosure. Unverified.
- [UNVERIFIED] Silkscreen (overlaps with pads, designators readable), 3D view, and J3 header orientation were not checked in Altium: MCP is bound to another board.
