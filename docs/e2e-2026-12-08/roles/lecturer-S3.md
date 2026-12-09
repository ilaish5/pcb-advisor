## Video highlights
S3-48-molex-layout-zoom | Student matches the Molex detect switch/lever pads to footprint pads 10/11 by position.
S3-34-samtec-zoom-k-option | The Samtec "datasheet" is a catalog page: no pin-1 or key drawing at all.
S3-56-f001-reaccepted-final | F-001 accepted, but the reason is cut mid-word and the J3 UNVERIFIED note is lost.
S3-56-f001-reaccepted-final | Lecturer verdict S3 round 1: GATE FIX (J3 pin-1 risk not recorded, drawing not sought).

# Lecturer review - S3 (Library), round 1
Scope: only the student's Library decisions: the J2 card-detect pads, J3 pin 1, the pin checks, and the risk they accepted.
Carry-in from my S2 gate: "F-001: J3 pin 1 and the J2 detect pads must be confirmed on the built footprint before wiring CD".
Evidence: student.md s3-01..s3-21, confusions C74-C94, ledger.json, bom.json, sources/*.txt, screenshots named below.

## Good decisions (worth keeping)
- J2 (Molex 502570-0893) was settled properly. The student did not accept the agent's "only you can" answer (S3-30). They opened
  the drawing, found page 2 "Recommended PCB pattern layout", and zoomed it (S3-46..S3-48). There "Detect lever mount area
  (Vss: ground)" is the right-edge pad and "Detect switch mount area" is the lower pad. That matches footprint pad 11 (right edge)
  and pad 10 (bottom) in S3-20, and the symbol's own 10 DET-SW / 11 VSS (S3-21). The circuit is right: the lever goes to GND,
  the switch pad goes to an MCU input with the 10k pull-up (R6 from S2), and the four pad-9 shell tabs go to GND.
  CD/DAT3 (pin 2) is correctly treated as a data/CS line, not as card detect.
  The student also wrote that the match was made "by position on a low-res drawing". That is honest and enough here,
  because the drawing, the footprint and the symbol all agree. I did not check from the image which end pin 1 of the 1-8 row is on.
- The student checked the J3 evidence before deciding: footprint (S3-15), 3D (S3-36) and the Samtec PDF (S3-32..S3-35).
  They found that the PDF has no drawing. I confirm it: page 1 is a part-number builder ("-K = Keying Shroud for mating with
  FFSD", S3-34), and page 2 is a Mouser list. The second, later reason states that J3 pin 1 vs the key is UNVERIFIED (student.md s3-21).
  That is the correct engineering label.
- U1: the student found that EP pad 49 has no paste windows and no thermal vias (S3-50), and tracked it as F-003. Good catch.
- J1 "3D model offset" was deferred to the DFM stage, as the panel advises (S3-41). That is acceptable.
- Deferring the other "Pins not checked" rows to the schematic is acceptable, because "Confirm pins" only works on wired pins (S3-42).

## Findings
- [WRONG] The J3 pin-1 risk is closed but not recorded. The stored F-001 reason ends "J3: pad 1 = bottom-left dot in the bu"
  (ledger.json:19, S3-56). The project data therefore has F-001 "accepted" with no trace that J3 pin 1 vs the keying shroud
  is unverified. The student saw the cut (C94) and stopped anyway. This is the one decision of this stage that can destroy the debug
  link: if pad 1 is on the wrong side of the key, the keyed ST-Link cable lands rotated or mirrored, so VTref, nRESET, SWDIO and GND all
  land on the wrong pins. An unverified risk must stay visible until the board is ordered. System cause (for the engineer): the reason field is
  silently truncated.
- [WRONG] One finding was closed for two parts with different confidence. J2 is verified, J3 is not. Accepting both under one
  "Accepted" turns the open J3 half into a closed one. J2 should be closed and J3 kept open (or tracked separately).
- [FRICTION] The right J3 drawing was never sought. The panel offers "attach a datasheet that can be read" (S3-47, J2 panel text,
  same for J3). Samtec publishes FTSH product drawings with the pin-1 and key positions (I have not verified that the app can fetch one).
  The student fell back on "standard Samtec DV numbering" and on the EasyEDA footprint's own dot and key outline. The footprint
  (HDR-SMD-10P-P1.27-V-R2-C5-S5.8) and the 3D model (S3-36) come from the same EasyEDA source, so their agreement does not
  prove anything about the real Samtec part.
- [FRICTION] F-002 (J2 pads 10/11 vs the Molex drawing, page sch) is still open in ledger.json:47-70, although the student's
  own check covers it. The student could not see F-002 in the list (C86, a system issue). It must not be forgotten at the schematic gate.
- [COSMETIC] U1: F-003 covers paste and vias, but the electrical decision is not written anywhere. The F411 datasheet says
  "connect and solder this back-side pad to PCB ground" (STM32F411CEU6.pdf.txt:5903-5904), and the symbol has pin 49 "PAD" as power_in.

## Carry to S4 (not gate items, the app checks pins only once they are wired)
- U1 pin 49 PAD to GND. Y1 (TXC 7V25080026, 3225 4-pad, "Datasheet unreadable", rebound from X322525MOB4SI): confirm which
  pads are the crystal and which are GND. J1 USB-C (CC1/CC2, D+/D- pairs, shield) and SW1 are "Datasheet unreadable" and must be checked by eye.
  D1/D2 LED polarity (anode/cathode vs footprint mark). Close F-002 with the s3-17 evidence.

## Counts
WRONG 2 | FRICTION 2 | COSMETIC 1 | BLOCKER 0

## Verdict
J2 is done well and meets my S2 carry condition. J3 pin 1 does not meet it. It is unverified, which is acceptable only if it
is recorded, and the record was lost to truncation. The student also accepted it inside a finding that reads as closed.

GATE: FIX
1. Try to verify J3: in the J3 panel, attach (or ask the agent to fetch) Samtec's FTSH-105-01-L-DV-K product drawing that shows
   pin 1 and the key. Compare it with the built footprint (S3-15: pad 1 bottom-left, key outline on the odd row) and write the result.
2. Reopen F-001 and re-accept it with a SHORT reason that starts with J3. Example: "J3 pin1 vs key: <verified on drawing p.X |
   UNVERIFIED, no drawing>. J2: pad 10 = detect switch, 11 = lever GND (Molex p.2)". Check that the full text shows in the list.
3. If J3 stays unverified, keep it OPEN as its own tracked item (for example "Add to my list" or ask the agent to open a finding
   "J3 pin 1 vs key unverified - check before ordering"), so that the risk reaches the DFM/order gate instead of being closed.

## Round 2
Video highlight: S3-76-answer-f005-opened | The J3 pin-1 risk now has its own open finding, F-005, kept open until ordering.
Video highlight: S3-72-f001-accepted-full-text | Lecturer verdict S3 round 2: GATE PASS (risk recorded, J2 verified).
Re-checked against ledger.json (seq 6) and student.md s3-22..s3-26.
1. Verify J3 from the Samtec drawing: TRIED, NOT POSSIBLE IN THE APP. The J3 panel says "attach a datasheet", but it has no
   attach control (S3-60, S3-61). The agent's fetch failed with an SSL error on samtec.com (S3-66). The agent tracked that as
   F-004 "download the Samtec drawing" (ledger.json:107-131). The student did the right thing: they asked, and when it failed they
   did not guess. J3 pin 1 vs the key therefore stays UNVERIFIED, and it is now recorded as such.
2. F-001 reason: FIXED. The full text is stored and it leads with the risk: "J3 pin1 vs key: UNVERIFIED, no drawing (Samtec fetch
   failed, F-004). J2: pad 10 = detect switch, 11 = lever GND (Molex p.2)" (ledger.json:19, S3-72, S3-73).
3. Separate open risk: FIXED. F-005 "J3 pin 1 vs key unverified - check before ordering" is open, and its detail says to keep
   it open even if F-004 is closed without the drawing (ledger.json:132-156). The student also asked the right follow-up and
   learned that F-005 does not block the outputs (S3-75). They know they must check it themselves before ordering.
Did the change break anything? Nothing in the student's decisions. Three notes for the system side (engineer, not mine):
F-005 sits on the Layout page and so is invisible in the BOM list (S3-77). F-006 is a chat sentence stored as a finding, with
ref J2 (ledger.json:157-183). There is still no attach control although the panel offers attaching (S3-60).
Carry to S4 and later (not gate items): close F-002 with the s3-17 Molex evidence; U1 pin 49 to GND; Y1 pad map; J1 and SW1 by eye;
D1/D2 polarity. At the DFM/order gate, F-004 and F-005 must be resolved or knowingly accepted. The student gets the Samtec drawing
outside the app and saves it to sources/.

GATE: PASS
