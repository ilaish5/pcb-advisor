## Video highlights
- S7-03-blocker-11-reject-make-anyway-text | Gate names 11 JLC rejects but lists "()" and gives no Make anyway button
- S7-08-outputs-made-21-files | Altium wrote 21 files: 11 Gerbers incl. G1/G2, 3 drill, BOM, CPL
- S7-29-order-note-138-open-drc-risks-none | Order note: "138 open" DRC although all 5 rules were accepted
- S7-30-outputs-findings-23-open-F001 | Outputs lists 23 open findings, many stale or duplicated

# Engineer S7 (Outputs), read only. Sources: project exports/, outputs-check.json, outputs-override.json,
# Altium "Project Outputs for Final-E2E-4L-R3", screens S7-*, student.md s7-01..s7-12, confusions C213-C225.

## What the system got right (checked)
- BOM_jlc.csv: 25 lines, 46 designators. They match bom.json 1:1 (every LCSC number the same, C1+C20 merged on C15850, which is correct).
  No H1-H4 (correct: they are not assembled).
- CPL: 46 rows, the same 46 designators as the BOM, all Top (meets "parts on top only"), mm units, Mid X/Y. Rotations are 0/90/180/270.
  Whether the rotations match JLC's footprints can't be checked here (it needs JLC's placement preview in S8).
- J1 CPL warning (S7-14): the CPL point is the pad bounding-box centre; the 3D origin is 1.35 mm away. Flagging it is professionally right.
  The system does not claim it can fix it. Correct conduct.
- Gerber set (outputs-check.json:22-42, zip answer S7-24): GTL, G1, G2, GBL, GTS, GBS, GTP, GBP, GTO, GBO, GM1 plus drill files
  for plated round holes, non-plated round holes and plated slots, 14 in all. Nothing is missing for a 4-layer JLC order. G2 is positive
  with 201 G36 regions; the chat said 197 (small mismatch, see below).
- Drill: the NPTH file has 4 holes of T04 0.1260 in = 3.2 mm (M3 holes H1-H4, as required) plus 2 holes of 0.6 mm (J1 pegs).
  Plated round holes use 0.3 mm vias only; the J1 shell goes in the slot file. Correct.
- Tenting line: 138 vias are read from the GTS/GBS files, not assumed. The stack is checked against JLC04161H-7628. Good, sourced claims.

## Findings
- [WRONG] Order note says "Open DRC items: 138 open" although the student accepted all 5 rules (F-022, F-023, F-029, F-030, F-031 are shown
  [accepted] higher up in the same file): exports/..._order-note.md:70 vs :51-60. Cause: readiness.drc_open
  (scripts/readiness.py:144-179) counts Altium's raw report and never subtracts the ledger acceptances. order_note.py:163 prints it as
  "open". The order document contradicts itself, and a fab or lecturer reading it sees 138 open defects.
- [WRONG] The same cause after Make anyway: Outputs still shows "DRC: 11 to fix" and offers "Make anyway (11 JLC-reject)" again, and every
  file is tagged "Board unfinished" (S7-33, S7-34, C217). Code: ui/js/views/outputs.js:109 and :114 ignore outputs-override.json and the
  accepted F-030. The manifest still says "the board is unfinished: 11 DRC violation(s) JLC would reject"
  (order_manifest.json:2), next to F-030 accepted_anyway=true (:43). There is no "made, with N accepted rejects" state.
- [WRONG] The gate text lists "()" where the rules should be (S7-03, C214). readiness.py:340 keeps only rules whose whole class is
  JLC-reject. The 11 rejects are a per-violation split inside "Minimum Solder Mask Sliver" (11 reject + 104 accept), so the list comes
  out empty. outputs-override.json:6 has "open_by_rule": {} for the same reason, so the Make anyway record doesn't name what it leaves open.
- [WRONG] The gate says "press Make anyway", but the gate note has no such button (S7-03 shows only "Open Layout"). The button is
  inside the "Before you order" chip (C215). outputs.js:155 builds rejBtn only when g.reject is set; it is apparently not set for this
  gate (unverified which server field). The chip title is also wrong: "waiting for the board (route and check it)", but the board was
  routed and checked.
- [WRONG] Make anyway is recorded with one click: no confirm, no reason, a toast only (S7-05, C216). The decision lets 11 JLC rejects into an
  order, and the record (outputs-override.json) has no reason field. An accept with a reason exists elsewhere (F-030), so the system
  is not consistent about how much it asks before a risk.
- [WRONG] Outputs shows 23 open findings where Layout showed 8 (C219). By design Outputs lists every stage (ui/js/views/ledger.js:97-107), but the
  list has stale and junk items: F-013/F-018/F-024/F-025/F-026 are one placement action 5 times; F-006 "It does not block the outputs, so you
  need to check it yourself" and F-017 "Placing a part next to a pin, or moving one part" are sentence fragments made into findings;
  F-002 and F-012 stay [open] with "Matches"/"R5 is on pin 44" resolution text; F-027 is open though F-021 (the Hole Size DRC) is
  [closed]. Cause: ledger seeding from agent text, with no dedupe and no auto-close when the resolving evidence is recorded.
- [WRONG] Pin check status contradicts itself in the manifest: J1, J2, D1 and D2 are "unverified" (order_manifest.json:133-211) and also
  "verified_by_library_model" (:224 ff). U2-U6 are unverified because "no pins of this part on a sheet to check" (:90-130), but the
  schematic with these parts exists (S4). That is a lookup failure in the pin check, reported as a property of the part.
- [FRICTION] Pins warning: "15 parts have (16 designators) pins nobody checked" lists only 12 names and "...", and the big button is
  "Accept all (15) without checking" (S7-32, C220; manifest :2). The grammar is broken and the unsafe bulk action comes first. This is a known
  text (srv-store-552e, scripts/store.py pins_warning) and is still open.
- [FRICTION] Order note Requirements prints the agreed text as written: "Hole Size rule maximum (now 100 mil = 2.54 mm)" (order-note.md:27),
  while the rule is now 6.3 mm (C222). The note says "every line below is read from a file or a record", and that is true, but it is
  stale state inside a requirement. The note should mark time-bound text, or the requirement should not hold the current value.
- [FRICTION] Counts disagree: the header says "2/4/6 files" but the status says "Altium wrote 21 files" (C218), and the zip says "14 files" next to the Altium
  folders "Gerber 14, NC Drill 4" (C221). No contents list of the zip is shown in the app; the student had to ask the chat. The chat's
  "197 regions in G2" does not match 201 G36 in the file (it may count differently; unverified). The F-028 plan, "verify inner layers in S7
  Gerbers", can't be done in the app (no Gerber view). The system accepted that plan in S6 without saying so.
- [COSMETIC] F-020 "Un-Routed Net: 155 violations: 155 below JLC's minimum" (order-note.md:49): unrouted nets are not a "minimum".
  The classifier label is reused for a class it doesn't fit.
- Not a finding: C223 "F-030 number missing" is the cursor covering "11" (S7-28). The file has "11 below JLC's minimum".
- Not a finding: "Accepted risks: none" (order-note.md:66-67) is literally correct (the section covers pin decisions, and the student
  accepted none). The heading "Accepted risks" next to accepted DRC findings misleads, though (fold into the 138-open item).

## Verdict
The files are complete and match the board (BOM = CPL = 46 designators, 4-layer Gerbers with G1/G2, correct drill). The order RECORDS
are wrong: the note and the manifest ignore the student's acceptances (138 open, "board unfinished"), the gate text is broken, and the findings list
is inflated with duplicates and fragments.
