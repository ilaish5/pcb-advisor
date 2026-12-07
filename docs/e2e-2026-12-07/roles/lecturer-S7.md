## Video highlights
S7-09-gerber-blocked-message.jpg | Student asked for Gerbers; the app refused: 158 unrouted nets
S7-01-outputs-start-not-made-again.jpg | "Make anyway (171 JLC-reject)" left unpressed: the right call
S7-05-bom-c10-c11-lines.jpg | Student checked the BOM lines by hand: 100nF and 1uF kept separate
S7-10-outjob-generated.jpg | OutJob made, but the student noted it cannot make Gerbers from the app

Lecturer verdict S7: the student's decisions were correct and disciplined. Gate is PASS, with notes.

## Findings (student decisions only)

- [GOOD] Refused to force Gerber/drill output: S7-01, S7-09, student.md rows 07/12 S7. The board has 158 unrouted nets and 171 JLC-reject violations. Gerbers from this board would be a broken fab package. Not pressing "Make anyway (171 JLC-reject)" is the professionally correct decision. Zero technical errors comes before a complete output set.
- [GOOD] Exported only what is valid on an unrouted board: BOM and CPL. Both depend on the BOM and on placement, not on routing. S7-03, S7-07. The BOM (23 lines, all with LCSC numbers) was opened and read, and the C10/C11 lines were checked by hand (C123).
- [GOOD] Opened both exported files instead of trusting the "exported" toast (S7-04, S7-08). The CPL check against JLC's placement preview is flagged as a later step (S7-06 red notice). Correct to defer it to S8.
- [OK] The accepted risk on Y2 (C119-C122) was left in place and not revoked (C121). It is a decision from S3 (the student accepted Y2 without a datasheet). It is visible at Outputs and the student read it. It is weak as a design practice: a 32.768 kHz crystal with no datasheet means the load capacitance (C20/C21 6.8 pF) is unverified. It is acceptable for a student project only because the page shows it. The student should name it in the final report as an open risk, not bury it.
- [OK] The student did not copy the OutJob into the Altium folder (C124). That is the safe choice, because the OutJob would only emit Gerbers of an unrouted board.
- [NOTE] The student has not yet reported the stage as incomplete. Stage 7 is partial: 2 of 4 JLC outputs exist (BOM, CPL). Gerber and drill are missing because routing (S6) is not finished. The student should say this plainly in the S8 hand-off, so the producer does not expect a Gerber zip.
- [NOTE] The student did not try to repair routing at this stage. Correct: that belongs to S6, and the rule set says non-blocking findings are recorded, not fixed here.

## Not my findings (for other roles)
C120 (edge-J1-1 / J2-1 names), C122 (duplicate findings), C123, the garbled "open nets: Constraint:." text and the OutJob copy step (C124) are system and UI issues. They are for the designer and engineer.

GATE: PASS
1. Carry the Y2 accepted risk (crystal without a datasheet) into the final report as an open item.
2. State in the S8 hand-off that no Gerber/drill was made, so only BOM and CPL are available to upload.
3. Do not press "Make anyway" in any later stage.
