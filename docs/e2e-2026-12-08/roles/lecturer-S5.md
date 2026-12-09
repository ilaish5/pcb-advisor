## Video highlights
- S5-13-board-resized-square-no-message | Student sets the board to the required 50 x 50 mm before placing.
- S5-36-answer-5-findings-two-choices | Student asks for a full placement review: decoupling, crystals, ESD, connector edges.
- S5-41-answer-pin36-nothing-wrong | Student picks the BOM-correct mapping: C11/C19 belong to VDDA pin 9.
- S5-42-findings-full-height-move-in-altium | Lecturer verdict, round 1: GATE FIX. Good setup, but placement not yet routable.

# Lecturer S5 (Placement): the student's decisions only

Scope: board setup, which warnings the student accepted or left open, what they asked for. Evidence: student.md s5-01..s5-18,
confusions C144-C166, screens S5-05..S5-47, project data `board-facts.json`, `bom.json`, `idea.json` (read only).

## What the student decided well
- Board setup matches the requirements (idea.json:97 "4 layers, Top/GND/PWR/Bottom, 50 x 50 mm; USB-C on the left edge;
  4x M3 holes, one per corner"). Measured result in board-facts.json: size 50 x 50, outline 25.4..75.4, H1-H4 3.2 mm at 3.5 mm
  from each edge, J1 0.51 mm from the left edge, both requirements "met". The student chose "Set board to 50 x 50 mm" (S5-07)
  and accepted "placing adds the inner layers" (S5-14). Result: 4 copper layers (S5-25).
- Holes: the student followed "keep the holes, answer No in Update PCB" (S5-15). The holes survived (4 of 4 found). Correct.
- The student did not trust the placer's "applied with warnings" summary (S5-26). They asked for a review of decoupling, crystals,
  ESD and connector edges (s5-13). That review surfaced C18 VCAP1 at 15.95 mm, Y1/Y2 load caps placed farther out, and U6 about
  9 mm from J1. Those are real problems the placer did not report. This is exactly the right instinct.
- When the placer and the agent disagreed, the student chose "C11+C19 at pin 9 (VDDA)" because the BOM is the source (C158).
  bom.json confirms it: C11 = "U1 VDDA" (C7 group role) and C19 = "U1 VDDA bulk". The decision is correct. The placer's
  "pin 36 VDD, the part its BOM role names" is a system error (the engineer's scope).
- The student did not press "I did it" on F-013..F-019, because nothing was moved (C163). That keeps the record honest.
- The student did not act on "Un-Routed Net 155" before routing (C164). Correct: it is expected at this stage.
- The student stopped before Route board. Correct, because placement defects are still open.

## Findings (student decisions)
- [WRONG] Placement left with real defects open, and the student declares "Placement done as the app defines it" (s5-18, S5-47).
  Open placement defects: C18 VCAP1 15.95 mm from pin 22, pin 9 VDDA nearest cap 6.61 mm (S5-41), crystal load caps outside
  the crystals, and U6 ESD about 9 mm from J1. An F411 with VCAP1 that far away or loose HSE load caps is a board that may not
  start. I would not let it go to routing. The student did not try any in-app remedy. The system was a big part of this:
  it said "I can't move single parts" (s5-13), although its own Altium tool set includes component moves. Still, the student
  could have asked for a re-place with these parts as priorities, or used the "What should I place first?" chip, and did not.
- [WRONG] The student accepted "a cap is probably already within 3 mm" at pin 36 (S5-41), and the placer had flagged C11 at
  3.3 mm and C19 at 4.5 mm there (S5-26). The student logged "'Probably' doesn't help me" (C160) but did not ask for a measured
  value. The student also only asked about pins 9 and 36. The F411 UFQFPN48 has VDD on pins 24, 36 and 48 plus VBAT pin 1
  (C12), and idea.json:89 requires "each VDD, VDDA, VCAP1". A per-pin measured list was never asked for.
- [FRICTION] The student did not check the stack-up order. The requirement is Top / GND / PWR / Bottom. The page only shows
  "4 copper layers" (S5-25). The student never opened Layers or asked which inner layer is GND and which is PWR. This is
  unverified, not proven wrong.
- [FRICTION] F-021 "DRC Hole Size: 4" was left open with no question asked (S5-46). It is almost certainly the four 3.2 mm M3
  holes against the hole-size rule. The requirement fixes the holes, so the fix is the rule, not the holes. The student should
  have asked to note this for the Rules stage. As things stand it may get "fixed" by shrinking the holes, or be accepted blindly.
- [COSMETIC] J3 (SWD) is about 8 mm from the edge (S5-37). The student asked about it and then did not decide anything. This
  is not a requirement, so I accept it, but a one-line decision ("keep, cable reaches") would close it.

## Not the student's fault (left for engineer, designer and alti)
Placer misattributes C11/C19 to pin 36; placer warnings miss VCAP1, crystals and ESD; the agent "cannot move parts";
F-013 and F-018 duplicate each other; F-021 has no detail; unrouted nets show as JLC-reject before routing; no confirmation
after the resize.

GATE: FIX
1. In chat, ask the system to bring C18 within 3 mm of U1 pin 22, C11/C19 to pin 9, the Y1/Y2 load caps next to their
   crystals, and U6 beside J1, either by moving the parts or by running Place parts again with these as priorities. If the system
   refuses both, record it as a system limit (BLOCKER for the engineer), not as the student's fault.
2. Ask for a measured table: every U1 supply pin (1, 9, 22 VCAP1, 24, 36, 48), its nearest cap and the distance in mm. Accept
   only measured values, no "probably".
3. Open Layers, or ask the agent, to confirm the inner layers are GND (layer 2) and PWR (layer 3), as required.
4. On F-021, ask which holes break which limit, and record "keep the M3 3.2 mm holes, adjust the rule in Rules", without
   shrinking the holes.

Unverified: whether a re-place with priorities is possible in the app (item 1). Stack-up order (item 3).

## Round 2
Video: S5-75-measured-table-mid-layers-empty | The student gets measured cap distances and finds the inner layers are not GND/PWR.
Video: S5-81-hole-rule-accepted | The student keeps the M3 holes and records a rule change, not smaller holes.

Re-check of my four items (evidence: student.md s5-19..s5-26, S5-48..S5-83, engineer-S5.md, alti-S5.md):
1. Fix the placement defects: done as far as the app allows. The student asked for both a move and a priority re-place (S5-51).
   The system refused both ("I can't do either one"; only a whole-board re-place; move them in Altium), S5-55..S5-57, F-024.
   This is a system limit (engineer/BLOCKER). It no longer counts against the student. C18 VCAP1 (15.95 mm) and pin 9 VDDA
   (6.61 mm) stay open as findings, which is the honest state.
2. Measured table: done. Pins 1/24/36/48 are 2.26-2.64 mm (centre to centre), pin 9 is 6.61 mm, pin 22 is 15.95 mm (S5-64, S5-75).
   The student did not accept "<= 3 mm, not printed" and asked again until every row had a number. This is the right standard.
3. Stack-up: done. Layers showed no inner layers (S5-67), so the student asked the agent. It found L2/L3 are empty "Mid-Layer 1/2",
   NOT GND/PWR (S5-74, S5-75). alti-S5.md:45 confirms it. This is now a recorded open item (F-027/F-028) for the Rules/Routing stage.
   Good catch.
4. F-021: done correctly. The holes are 3.2 mm against a 2.54 mm max (S5-76). The student accepted the Idea proposal "keep H1-H4
   at 3.2 mm; raise the Hole Size rule ... instead of shrinking the holes" and saved it as version 5 (S5-80..S5-82).

Remaining (student, minor):
- [FRICTION] The Idea is now "changed since confirm", with "1 conflict between requirements" showing under "Needs you" and no
  "Confirm again" pressed (S5-82). The student must resolve the conflict and confirm at the start of Rules, or the hole-rule
  decision may not reach the rules. It is a carry-over to S6, not a placement fault.

GATE: PASS
(The open placement defects C18 VCAP1, pin 9 VDDA, the crystal load caps and U6 are system-limited, because the app cannot move parts.
They must still be solved, in Altium or by a system fix, before routing. That is for the orchestrator to decide, not a student item.)
