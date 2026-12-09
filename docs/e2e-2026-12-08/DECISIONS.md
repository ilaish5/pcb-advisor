# Decisions - fresh E2E 8/12

## S5 gate, orchestrator ruling 9/12 00:14
- Lecturer PASS in round 2. The open placement faults are SYSTEM findings, recorded, not fixed during the run (not blocking: routing can proceed):
  - C18 (VCAP1) 15.95 mm from U1 pin 22: the placer does not treat VCAP1 as a supply net (engineer-S5: layout.py:57 supply-net regex), so no warning.
  - U1 pin 9 VDDA: nearest cap 6.61 mm; C11/C19 (BOM: VDDA) were placed at pin 36 and the warning names the wrong pin (layout.py:2111 decap_hints, nearest-pin check).
  - U6 USB ESD 7 mm from J1, off the data path; crystal load caps 6-8 mm out; C17 25 mm from J2: not checked by the placer.
  - No way to move one part or re-place with priorities from the app; the student is sent to Altium with an unverifiable "I did it".
  - Inner layers named Mid-Layer 1/2, empty, not GND/PWR as required, with no warning on Layout.
- The board keeps this placement. The run moves to S6 Routing + DRC.
