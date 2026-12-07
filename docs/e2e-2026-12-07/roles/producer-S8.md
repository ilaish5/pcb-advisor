## Video highlights
S8-01-outputs-blocked.jpg | Outputs page: gerbers and CPL marked Out of date, gerber button blocked.
S8-02-make-again-blocked.jpg | "Make again" answers: board changed, nothing says the copper is complete.

# Producer S8 (row 2.3), project final-e2e-4l-1127 (title "Final-E2E-4L")

STATUS: PARTIAL. The JLC upload did NOT happen. The file_upload tool refused every path:
"Cannot upload ...: only files this session is allowed to read can be uploaded. Ask the user to share the file with this session, or to add its folder with /add-dir."
(tried the project exports folder and a copy in C:\Users\ilaish\pcb-e2e-1207\producer-upload\). I did not try to get around it (e.g. injecting file bytes with JavaScript). No sign-in, no cart, no order. jlcpcb.com quote page (https://cart.jlcpcb.com/quote) opened fine: "Add gerber file" box, price $0.00, nothing uploaded. No quote total, no DFM, no placement preview.
To finish: owner runs /add-dir C:\Users\ilaish\pcb-e2e-1207\producer-upload (already holds the 3 files) or uploads by hand.

## What the app did (Outputs page)
- [FRICTION] Gerber zip cannot be made: the row shows "Out of date" and a disabled button "Generate the outputs in Altium first". Banner, verbatim: "Not made yet: the board changed since its last check (that check counted DRC Un-Routed 0), so nothing on record says the copper is complete. Next: Route board, or route by hand in Altium and press Check board." (S8-01)
- [FRICTION] BOM and CPL "Make again" does nothing visible except change the banner to "Not made again yet: the board changed since its last check ..." (same text). Nothing regenerated. (S8-02)
- Layout page (before Outputs) shows "Board DRC: 424 violations, but the board changed since: check it again", findings F-001..F-005 open, and the chat note: "Altium: place parts applied with warnings: Placing again deleted the routing of the board (762 tracks, 157 vias and 2 pours); the earlier file is in the backup folder; Y1 is 8.9 mm from U1 pin 5 PH9-OSC_IN". So the board in the app is currently NOT routed; the "routed 27/11 copy" premise does not hold now.
- Files I would have uploaded (existing in exports folder, written 7/12 01:18, all flagged Out of date): Final-E2E-4L_gerbers.zip 53 KB, Final-E2E-4L_BOM_jlc.csv, Final-E2E-4L_cpl.csv.
- [WRONG?] The gerber zip contents are dated 27/11 07:23 (14 files: G1, G2, GTL, GBL, GTO, GBO, GTS, GBS, GTP, GBP, GM1, 3 hole TXT), older than the 7/12 zip date. They are the old routed board, not the current one. Unverified against the Altium board.

## BOM check (file read, not JLC)
31 lines, all with LCSC part numbers, columns Comment, Designator, Footprint, LCSC Part #. Same LCSC C19666 on C10 and C11 as two separate lines (not merged). Not checked on JLC.

## CPL orientation (file values only, JLC preview not seen)
CPL columns: Designator, Mid X, Mid Y, Layer, Rotation. Rotations: U1 0, J1 270, J2 90, U5 90, Y1 270 (all Top). Correct / wrong vs pin 1 and connector opening: UNKNOWN for all five, as it needs the JLC placement preview. Note the file only lists 9 rows (D2, F1, D4, D3, U5, Y1, U1, J1, J2); the CPL has no U2, U3, U4, D1, J3, SW1, SW2, passives although the BOM lists them. Possible cause: only parts in the BOM with matching rows are listed, or the CPL is cut short. Unverified. If real: JLC would not place those parts.

## Quote total
Not available (nothing uploaded).

## Summary
1. Row 2.3 not completed: JLC upload blocked by the Chrome tool's file permission, not by JLC.
2. App could not make the gerber zip; text recorded above (S8-01).
3. BOM/CPL "Make again" is blocked by the same text (S8-02).
4. Existing exports are Out of date; gerber content dates from 27/11.
5. The app's board is currently unrouted (placement redone, 762 tracks deleted).
6. CPL has only 9 rows against 31 BOM lines (unverified cause).
7. No cart, order, sign-in or payment was touched.
8. To continue: /add-dir C:\Users\ilaish\pcb-e2e-1207\producer-upload, then rerun the JLC part.

## JLC upload (round 2)
Files: Final-E2E-4L_gerbers.zip (53 KB, Gerber dated 27/11), BOM_jlc.csv, cpl.csv from producer-upload. file_upload worked this time.
- Gerber zip: ACCEPTED on cart.jlcpcb.com/quote, no error text. Detected, verbatim: "Detected 4 layer board of 45x60mm(1.772x2.362 inches)." Top and bottom preview rendered (outline, 4 mounting holes, pads, vias; looks sane). (S8-03)
- PCB price shown: $8.00 Web Price (5 pcs, 3-4 days), shipping estimate from about $2x (cut off on screen). No error or DFM warning on the page.
- PCB Assembly toggle: could be switched on without sign-in. Options shown: top side, Economic, qty 5, parts by customer (self-service). Assembly price rows (components, SMT, etc.) were empty. (S8-04)
- NEXT (the step that takes BOM/CPL) redirected to passport.jlcpcb.com Sign in page. SIGN-IN WALL. I stopped there: no sign-in, no cart, no order. (S8-05)
- BOM and CPL: NOT uploaded (behind the wall). So: placement preview NOT seen; orientation of U1, J1, J2, U5, Y1 = unknown (file values only: U1 0, J1 270, J2 90, U5 90, Y1 270). JLC complaint about parts missing from the 9-row CPL: not seen (needs the BOM step). Quote total with assembly: not available.
- Note: the sign-in page showed a prefilled email and password (browser autofill). I did not touch it.

### Summary
1. Gerber zip accepted by JLC: 4 layers, 45x60 mm, no error text.
2. PCB only quote: $8.00 for 5 pcs (web price), no warnings.
3. PCB Assembly can be toggled on without sign-in.
4. NEXT to BOM/CPL upload hits a JLC sign-in wall; stopped.
5. BOM/CPL not uploaded: orientation of U1, J1, J2, U5, Y1 unknown; CPL 9-row complaint not checked.
6. Nothing signed in, carted, ordered or paid.
