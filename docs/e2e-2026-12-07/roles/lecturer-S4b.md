## Video highlights
S4-17-f002-accepted-with-evidence.jpg | F-002 accepted again, reason still "from my own knowledge, no document"
S4-17-f002-accepted-with-evidence.jpg | F-004 correctly left Open; ERC not counted as proof
S4-18-j1-datasheet-table.jpg | Student checks J1 CC/D+/D- pins against the connector drawing table

Round 2 verdict: 2 of 3 points resolved, F-002 not.

## Findings (student decisions only)
Basis: student.md rows 13:05-13:15, screenshots S4-15..S4-19. I did not open Altium.

- [WEAK] F-002 (J3 SWD order) re-accepted, not resolved. The accept text on S4-17 says the pin order is "Arm 10-pin Cortex Debug order (reference from my own knowledge, no document in Sources); Amphenol drawing p.1-2 confirms pin 1/3 row numbering only". That is the same basis I rejected in round 1: memory, no document. The student did compare the J3 pin table to that order and wrote the evidence down honestly. That is better than before, but a wrong SWD order on a 1.27 mm header is a respin, and the project rule is to refuse rather than be wrong. Fix: add an ARM Cortex Debug connector document under Sources (S3 tried and cancelled), then accept; or leave it Open.
- [GOOD] F-004 resolved. Still Open (S4-17, student.md 13:10), the student did not use the ERC as join proof. The list itself says Compile/ERC is not automated.
- [GOOD] J1 check done (S4-18, S4-19). The student opened TYPE-C-31-M-12.pdf and compared A5/B5 CC, A6/B6 DP, A7/B7 DN to the app pins. The note was typed, the J1 badge reads "Checked by you". The student honestly records that the shield pins (EH 1-4) are not in the table. Caveat: the PDF shows "Text hard to read" and is a low-resolution drawing; the table in S4-18 is barely legible, so I take the student's reading as unverified, but the method is right.

GATE: FIX
1. F-002: re-open it until a Cortex Debug pin-order document is in Sources and cited in the accept text. Memory plus the Amphenol numbering is not evidence. (F-004 and J1 are resolved.)
