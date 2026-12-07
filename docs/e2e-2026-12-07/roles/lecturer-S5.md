## Video highlights
S5-08-placement-warnings.jpg | Three real placement warnings appear: crystal 8.1 mm away, 2 supply pins without a cap.
S5-14-hold-j1-clicked.jpg | Student holds J1 and J2 on the left edge, a poor call on a 50 mm edge.
S5-20-place-failed-no-room-J1.jpg | Re-place fails: no room for the connector. Student's own request caused it.
S5-22-agent-answer-edges.jpg | The agent spots the cause: two connectors can't share one 50 mm edge.

Verdict S5 (round 1): the student never acted on the placement warnings and wasted two failed runs on a self-made constraint.

## Findings (student decisions only)

- [WRONG] Crystal warning left unresolved: Y2 is 8.1 mm from U1 pin 4 (limit 5 mm, ST AN2867). S5-08, student.md row 07/12 S5. The student dismissed the warning (S5-09) and never tried to move the crystal or ask for it. A crystal 8 mm from the MCU is a real fault on a 25 MHz or 32 kHz oscillator and should have been fixed or consciously accepted with a reason. The student accepted it silently.
- [WRONG] Decoupling warning left unresolved: U1 has 2 of 5 supply pins (pin 24 VDD, pin 9 VDDA) with no cap within 3 mm. S5-08. The datasheet asks for one cap per supply pin. VDDA is the analog supply and the one most sensitive to noise. The student did not ask for these two to be moved, and did not add the warning to their own list.
- [WRONG] Held J1 and J2 both on the LEFT edge of a 50 x 50 mm board (S5-14, S5-15, student.md). The first placement had already put J1 (USB-C) on top and J2 (microSD) on the right, both outward-facing, and this was acceptable. The student chose to change it to match the stale text in the requirements. The result was two failed 1.5 min runs (S5-20, S5-26) with the same error. The student should have judged the first placement first, then decided whether the left-edge rule still made sense on a board this small.
- [FRICTION] The student retried the same failing action after the agent had already explained the cause (S5-22): they chose "Right edge", pressed Place parts, and it failed again (S5-26). That is a student mistake only in part. The chip "Save to confirm" had no Save button (C104), so the student could not tell that the constraint was not applied. The student reasonably stopped after two failures, which was the right call.
- [FRICTION] The student never checked ESD placement. There is no ESD part named in the S5 rows, and no look at where it sits relative to the USB-C connector. This is a requirement from the brief (USB-C with ESD protection), and the lecturer cannot confirm it from the evidence. Unverified.
- [FRICTION] Placement was not reviewed by eye: the preview was a 40 px strip (C98), so the student did not read it until Fit, and then only noted "USB-C-like part at top edge, microSD at right" (S5-16). The student did not check the crystal, decoupling or the keep-outs on the big preview. That was a missed step, even if the tool's preview made it hard.
- [OK] Student set the board to 50 x 50 mm to match the idea before placing (S5-02 to S5-04), and did not touch the mounting-holes prompt (answered No as the page said). They asked the agent when stuck (S5-21), and stopped after two identical failures instead of looping. They kept the first placement, which has both connectors on outward-facing edges.
- [Note for the engineer, not a student finding] The "no room" message does not say which edge or what size, and the first placement being kept after a failed run is unverified by the tool (C103, C105).

## Gate

Connector edges: acceptable in the end (J1 top, J2 right) but reached by luck, not by judgment. Crystal and decoupling: two real placement warnings were left open with no decision. ESD: unverified.

GATE: FIX
1. Resolve or explicitly accept, with a reason, the Y2 crystal warning (8.1 mm vs 5 mm). Ask for the crystal to be placed closer, or add it to the findings list.
2. Resolve the VDD pin 24 and VDDA pin 9 decoupling warning (a cap within 3 mm of each pin), or say why it is acceptable. Check it again in the preview at Fit zoom.
3. Confirm the ESD part sits next to the USB-C connector, and drop the left-edge hold on J1 and J2 (or move it to the top and right edges) so the constraint agrees with the board.
