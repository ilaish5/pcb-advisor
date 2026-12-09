## Video highlights
- S6-47-drc-still-11-to-fix | The student applies the agent's J1 mask fix, re-checks, and sees nothing changed.
- S6-51-rule-did-nothing-0p1-no-source | The student's challenge makes the agent admit that the "JLC 0.1 mm" limit had no source.
- S6-55-inner-only-no-plane-fill | The inner layers show no plane fill, yet the student closes F-028 as "planes made".
- S6-69-final-stop-7-open-placement | Lecturer verdict, round 1: GATE FIX. Planes unverified; the DFM check is not carried forward.

# Lecturer S6 (Rules / Routing / DRC): the student's decisions only
Evidence: student.md s6-01..s6-21, confusions C183-C206, screens S6-01..S6-69, project `ledger.json`, `rules.json`,
`board-facts.json`, `idea.json` (read only). The S5 placement faults (F-005, F-013..F-019) are already ruled in DECISIONS.md
(the placement is kept), so they are not judged again here.

## What the student did well
- Rules set: the student re-confirmed the Idea first (S6-07), so the "raise Hole Size max" requirement applied. They read the
  preset table before applying it (S6-08..S6-11) and applied the JLC 4L preset (6 added, 7 updated). HoleSize is now 0.305-6.3 mm,
  so the 3.2 mm M3 holes are kept and the rule was changed instead (S6-14). That is correct.
- Before routing, the student asked for the two things the stack-up and USB need: GND/PWR planes and the USB pair (S6-17).
  They approved +5V at 0.5 A, which matches the Idea "USB-C sink, max 500 mA" (S6-23). That is the only routed supply.
  +3V3 rides a plane, so no other current entry is needed.
- After routing, DRC shows 138 items: Mask Sliver 115, Silk-Mask 15, Annular 4, Silk-Silk 2, Board Clearance 2 (ledger F-022..F-031).
  None are clearance, short or unrouted. The copper is clean. The student re-ran Check board before judging (S6-46/47).
- F-030 (11 "JLC-reject" slivers, all on J1): this is the best work of the stage. The student located the slivers (S6-37). They
  tried the agent's fix: an InComponent('J1') mask rule at 0.02 mm, rules.json:3-10. They re-checked and saw no change (S6-47).
  They challenged the agent and got it to admit the 0.1 mm "JLC limit" was unsourced (C199, S6-51). They then accepted with a
  specific, honest reason: "J1 USB-C library footprint 0.098 mm dams; J1 mask rule had no effect; app cannot edit pads; JLC limit
  unsourced - verify at JLC DFM" (ledger.json:1292). For a 0.5 mm-pitch USB-C, accepting and checking at DFM is a professionally
  defensible call. It is far better than swapping the connector at stage 6.
- The student stopped before Outputs, as instructed (S6-69).

## Findings (student decisions)
- [WRONG] F-028 "Set Mid-Layer 1 to GND and Mid-Layer 2 to PWR" was closed on unverified evidence. The student's own check
  contradicts it. The reason says "Route board made the planes: route result says GND on Mid-Layer 1, +3V3 on Mid-Layer 2"
  (ledger.json:1175). Before that, the student opened Layers > Inner and saw no plane fill, only signal tracks on the inner
  layers (S6-55, S6-56, C202). They recorded this as a confusion and then closed the item anyway. I found no plane or pour
  record in board-log.jsonl or altium-log.jsonl. The only evidence is one line of route text. The 4-layer requirement
  (Top/GND/PWR/Bottom) is the reason the board has 4 layers. A requirement must not be closed with "the tool said so" when your
  own look says otherwise. At most it is "accepted, not verified".
- [FRICTION] The DFM check for F-030 is not carried forward. "Verify at JLC DFM" exists only inside an accepted reason. The
  student also closed F-032, the one open item about the J1 dams, as "same as F-030" (ledger.json:1530). Nothing open now tells
  S7/S8 to look at J1 in the JLC DFM report. Compare F-005, which the student kept open as "check before ordering".
- [FRICTION] USB pair: the student asked for a 90 ohm coupled pair (S6-17). The answer was "not impedance-controlled". After
  routing, gap and lengths were "unknown" (S6-39, C196). The student moved on and left no record. This is not a requirement miss.
  idea.json asks only for USB 2.0 full-speed with ESD, and at 12 Mbit/s over a few cm, impedance control is not critical. But the
  student's own request was silently dropped. The decision ("FS, no impedance control needed") should be written down.
- [COSMETIC] F-022, F-029 and F-031 were accepted with the stock reason "The fab accepts this" (S6-61, S6-63). This came after the
  student had found that the app's JLC limits are unsourced (C199). For silk on pads (F-022) and silk text at the edge (F-031),
  it is true in practice, because the fab clips silk. For F-029 (J1 annular ring), it relies on the same unsourced JLC table.
  F-023 (R4/U6 designators overlapping) was accepted as "not critical". That is fine for a prototype, but the overlap makes the
  silk unreadable for debugging.
- [COSMETIC] The J1_USBC_MaskExpansion rule, which had no effect, stays in the PcbDoc with the comment "Custom rule"
  (rules.json:3-11). A later reviewer would assume it works.

## System limits (not counted against the student)
- No diff-pair rule or plane assignment in the app (S6-11, S6-21), and no footprint pad editing (S6-37).
- No USB pair numbers in the route result (S6-39). The J1 rule was "applied" with no effect and no warning (C198).
- F-033 is still open in ledger.json:1554 with page "" and is not shown on Layout. The student counted 7 open (S6-69) and could
  not see it. This is the engineer's item.

## GATE items (all doable in the app)
1. F-028: ask the chat for the plane evidence: are GND on Mid-Layer 1 and +3V3 on Mid-Layer 2 poured and connected, and which
   signal tracks sit on those layers? Then press "Open it again" and re-accept with an honest reason: either the confirmed facts,
   or "per route report only, not seen in preview - verify inner layers in the S7 Gerbers".
2. Carry the J1 sliver check into S8: re-open F-032, or ask the chat to add a finding "JLC DFM: check J1 mask dams", and leave it
   open until the producer's DFM result.
3. USB pair: record the decision in the Idea USB item or by asking the chat for a finding, e.g. "USB 2.0 FS: D+/D- routed side by
   side, no impedance control (not needed at 12 Mbit/s); lengths not measured".

Addendum 9/12, written after reading the other S6 reviews. The verdict above is unchanged.
- alti-S6.md:18-19,34-37 confirms the planes exist. GND is on MID1 as one clean pour, and +3V3 is on MID2. But MID2 carries 33
  signal segments from 9 nets, so it is slotted. F-028 therefore drops from WRONG to FRICTION: the claim was true, but the student
  never checked it. Item 1 stays: re-accept F-028 with the real facts, "GND plane solid; +3V3 plane slotted by 9 signal nets",
  as a decision the student knowingly makes.
- engineer-S6.md:40-43 agrees that the USB pair has no record and that F-030/F-032/F-033 are duplicates. Items 2 and 3 are unchanged.

GATE: FIX
