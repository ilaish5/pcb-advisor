## Video highlights
S5-28-agent-cannot-move-parts.jpg | Student asks for the crystal and caps to be closer; the tool says move them in Altium.
S5-32-zoomed-j1-esd-area.jpg | Zoomed preview: ESD part U3 sits 6-7 mm from the USB-C pads, resistors between.
S5-39-layout-after-constraints.jpg | Left-edge holds gone after Accept and Save (version 6); J1 top, J2 right.

Verdict S5 (round 2, re-check): points 1 and 2 are handled by tracking, point 3 is half done. One small step is left.

## Findings (student decisions only)

- [OK] Y2 crystal (my point 1): the student asked the agent to place it closer (S5-27, S5-28). The agent said one part cannot be moved by the placer, so F-007 stays Open on the findings list and a manual step (F-009) was added. That is the "add it to the findings list" route I accepted. Not fixed on the board, but it is no longer silent.
- [OK] VDD pin 24 / VDDA pin 9 caps (my point 2): same route, F-008 Open and F-010 added (S5-27, S5-28). The student then looked at the preview at Fit and wheel zoom (S5-29 to S5-32). The caps are still not within 3 mm, so this must be closed by hand in Altium before Check board. Acceptable to carry forward only because it is tracked.
- [OK] Left-edge holds (part of point 3): the student asked the agent to switch to J1 top and J2 right, accepted both proposals on the Idea page and saved version 6 (S5-34 to S5-38). The Layout page no longer shows the left-edge block (S5-39). The student also noticed the stale "Cable edge" requirement. Good call.
- [FRICTION] ESD next to USB-C (rest of point 3): the student measured U3 about 6-7 mm below the USB-C pads with R6 and R8 between (student.md, S5-32). That is not "next to the connector". The student wrote it as a note but did not ask the agent to track it or flag it. Datasheet practice puts the ESD diode at the connector, before any series part.

## Gate

Constraints are fixed. Crystal and decoupling are open but visible on the list. The ESD distance was seen and not acted on.

GATE: FIX
1. Add the ESD placement (U3 about 6-7 mm from the USB-C pads, with R6/R8 between) to the Findings list, or ask the agent to. After that the stage can pass, with F-007, F-008 and the ESD item closed by hand in Altium before routing.
