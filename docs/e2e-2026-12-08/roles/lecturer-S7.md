## Video highlights
- S6-80 (s6-23) | The chat confirms the planes: GND on MID1 is solid, +3V3 on MID2 is slotted by 9 nets.
- S7-05-make-anyway-recorded | The student passes 11 JLC-rejects knowingly, with F-030 accepted and F-034 open.
- S7-24-zip-11-gerbers-3-drill | The student checks the zip contents and the inner planes before upload.
- S7-35-manifest-warning-11-reject | Lecturer verdict: S6 round 2 PASS, S7 GATE: PASS. Plane check and J1 checks go to JLC.

# Lecturer S7 (S6 round 2 + Outputs): the student's decisions only
Evidence: student.md s6-22..s6-25, s7-01..s7-12; confusions C213-C225; screens S7-01..S7-35 (S7-26..S7-29 are cited by the
student but missing from RUN/screens); ledger.json F-028/F-034/F-035; exports/order_manifest.json (read only).

## S6 round 2 verdict: PASS (all 3 gate items done in the app)
- F-028 was reopened and re-accepted with the facts (ledger.json:1175): "per chat/PcbDoc only (inner preview shows no fill):
  GND pour on MID1, no signal tracks; +3V3 pour on MID2 slotted by 33 signal segments of 9 nets; 0 unrouted. Verify inner
  layers in S7 Gerbers." This is honest. It says where the evidence came from, admits the preview does not agree, and accepts
  the slotted +3V3 plane knowingly. My addendum finding is closed.
- F-034 "JLC DFM: check J1 mask dams (0.098 mm)" is open and says to keep it open until the JLC DFM result (ledger.json:1586).
  This is the carry-forward I asked for.
- F-035 records the USB decision (ledger.json:1611-1625): FS 12 Mbit/s, side by side, no impedance control, lengths not
  measured. Correct for USB 2.0 FS over a few cm.

## S7: what the student did well
- Make anyway (S7-04/05): the reason is right. The 11 rejects are exactly the J1 dams already accepted as F-030, the 0.1 mm
  limit has no source, and F-034 stays open so JLC's DFM decides. Holding the order for an unsourced limit would be worse.
- Checks after generating: BOM_jlc 25 lines with an LCSC# on every line, 46 designators, matching the board (s7-05). CPL has
  46 rows, all on Top (s7-06). The student asked the chat what is in the zip: 11 Gerbers and 3 drill files, G1 = GND, G2 = +3V3,
  both positive with filled regions (S7-24). They read order-note.md and the manifest, and caught the stale and wrong entries
  there (C222, C223).
- Resisted "Accept all (15) without checking" on the pins chip (S7-32) and left the pin check for DFM > Unverified parts.
  They also did not close the S1-S5 findings just to turn the page green (C219). Both are the right reflexes.
- Carry list to JLC (s7-12): gerbers.zip, BOM_jlc.csv, cpl.csv; stack-up JLC04161H-7628; G1/G2 fill in JLC's Gerber viewer
  (F-028); J1 dams in DFM (F-034); J1 in the placement preview (1.35 mm offset, C224); 12 parts with unverified pins.
  Complete and specific.

## Findings (student decisions)
- [FRICTION] The Make-anyway reason exists only in the student's log. The app asked for no reason (C216), and the manifest
  shows `accepted_risks: []` plus "board unfinished: 11 DRC violation(s)" (order_manifest.json:2-3). The student noticed this
  (C223) but did not tie the bypass to F-030/F-034 in the project, for example by asking the chat to add one line to F-034's
  detail. A JLC reviewer or a grader reading the order package sees an unexplained bypass. The main fault is the system's
  (the engineer's item). The student's part is only not closing the gap.
- [FRICTION] The F-028 promise "verify inner layers in S7 Gerbers" was not kept. The app has no Gerber viewer (C221). Moving
  the check to JLC's viewer is the right substitute. But unlike F-034, no open item tracks it, and F-028's reason still points
  at S7. The S8 producer must check G1/G2 coverage, especially the +3V3 plane, which has 9 nets cutting through it. Otherwise
  this requirement is never verified on real artwork.
- [FRICTION] The CPL check covered only J1 (the app's flag). With 46 SMT parts, the usual JLC assembly fault is rotation
  and polarity. The carry list should name a rotation check in JLC's placement preview for U1 (QFN48 pin 1), U2-U6, D1/D2,
  Y1/Y2 and the polarized C2, not just J1.
- [COSMETIC] F-027 "Raise Hole Size max" shows open on Outputs, and the student knows it was done in S6 (C219). That one
  finding is known to be done and could have been closed with a one-line reason. This is different from turning items green
  without checking, and leaving it open adds noise to order-note.md.

## System limits (not counted against the student)
- No reason prompt for Make anyway; accepted_risks stays empty; order-note says "Accepted risks: none / 138 open"
  (C216, C223). There is no in-app Gerber preview (C221). Outputs shows 23 open findings where Layout shows 8 (C219).
  The pins chip counts 15/16/12 (C220). The order-note shows HoleSize at 2.54 mm, which is stale (C222). These are the
  engineer's and designer's items.

## Carry into S8 (producer / student)
1. Close F-034 only from the JLC DFM result on J1's mask dams.
2. In JLC's Gerber viewer, check G1 = solid GND and G2 = +3V3 coverage around the slots, then update F-028's reason.
3. In JLC's placement preview, check J1's position (1.35 mm) and the rotation and polarity of every IC, diode, crystal and C2.
4. Pin check of the 12 unverified parts in DFM > Unverified parts, before any order.

GATE: PASS
