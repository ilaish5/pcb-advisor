## Video highlights
S5-26-placement-warnings-full | Placer says C11/C19 belong to pin 36; BOM says VDDA pin 9.
S5-40-answer-c18-vcap-7-findings | VCAP1 cap C18 sits 15.9 mm from pin 22, and the placer never flagged it.
S5-45-check-done-drc-167-11-findings | The system's own 3.2 mm mounting holes break its own 2.54 mm Hole Size rule.

# Alti - S5 Placement (read only)
Source: saved `Final-E2E-4L-R3.PcbDoc` (23:53), read with `scripts/altium/dump.py --full`, the Board6 stack from the PcbDoc,
`.advisor-placement-records.json`, `bom.json`, board-log DRC. bridge.py status: Altium running, executor ok.
Live Altium objects were NOT read: the altium MCP tools are not permitted in this session. Any unsaved change after 23:53 is unverified.
Coordinates are board mm, outline origin (25.4, 25.4).

## What is right
- Outline: a closed 50.0 x 50.0 mm square (25.4-75.4 on both axes) on the outline layer. OK.
- Copper stack: 4 layers in the chain Top -> Mid-Layer 1 -> Mid-Layer 2 -> Bottom. OK (see naming below).
- 46 parts + H1-H4. All on Top. No pad-box overlaps < 0.25 mm between any two parts, so no gross overlaps.
- Holes: H1-H4 are 3.2 mm, centred 3.5 mm from each corner. Good for M3.
- J1 USB-C (TYPE-C-31-M-12): on the left edge. Shell pegs are at x 28.5/32.7 and the signal pads at x 33.47 point inward, so the mouth faces the left edge. OK.
  The exact body overhang vs the edge was not measured (no body outline in the dump).
- J2 microSD: on the bottom edge. Pads end 0.54 mm from the edge, the contact row (1-8) is inward at y 38.1, and the shell/CD pads are at the edge,
  so the mouth most likely faces out. This was inferred from pads only, not checked against the 502570 drawing (unverified).
- Good decaps (pin -> cap pad): pin 48 C12 2.26 / C7 2.93; pin 36 C9 2.30; pin 24 C21 2.55 mm. U3, U4 and U5 caps are 2.3-3.0 mm (records).

## Findings
- [WRONG] VCAP1 cap far from its pin: C18 (4.7 uF, BOM role "U1 VCAP1 cap") pad 1 is 15.94 mm from U1 pin 22 (C18 at 44.0,70.5).
  The F411 regulator needs this cap right at the pin. C18 is missing from `.advisor-placement-records.json`, so the placer never treated it as a decap.
  Cause: VCAP1 is not on a supply net the placer recognises; the role text "VCAP1 cap" is not used.
- [WRONG] No VDDA decoupling at pin 9: the nearest cap to U1 pin 9 is C12 at 6.60 mm (and C12 is counted for pin 48).
  The BOM names C11 = "U1 VDDA" and C19 = "U1 VDDA bulk", but the placer bound both to pin 36 (records: C11 3.34 mm, C19 4.46 mm).
  Its warning then says pin 36 is "the part its BOM role names" (S5-26), which is false.
  Cause: caps are bound by net (+3V3) and nearest pin, not by the pin named in the BOM role. This is behind the contradiction in C158/C160.
- [WRONG] Placer warnings are incomplete. They cover C11, C19 and pin 9 only. All of these were missed, and some surfaced only when the student asked the agent:
  C18 VCAP 15.9 mm, crystal load caps C3-C6 at 6.3-8.2 mm from their OSC pins (further out than the crystals themselves), U6 off the USB path, and C17 (below).
- [WRONG] USB ESD U6 is not on the J1 -> U1 path. J1 D+/D- pads are at (33.47, 49.6-51.1) and U1 USB pins 32/33 are at (43.3-43.8, 56.95), up and right.
  U6 sits 7 mm DOWN at (34.5, 42.0), so both data lines must detour about 8 mm away and come back past J1. That is a stub/loop on the USB pair.
  ESD should sit in-line, next to J1, on the way to U1. The system did not flag it.
- [WRONG] C17 (BOM role "J2 supply") is placed at (34.25, 60.5) next to U3, about 25 mm from J2 at (50.2, 33.8).
  The records file binds it to U3 pin 8. Same cause as the VDDA error: the BOM role is ignored.
- [WRONG] Own rule vs own parts: the Hole Size rule is max 100 mil (2.54 mm, an Altium default) while the system placed 3.2 mm H1-H4.
  This gives 4 DRC errors (board-log: 125.984 mil > 100 mil), which the student saw as F-021 with no detail (C165).
  The system should set Hole Size max >= 3.2 mm when it adds mounting holes, or should not report them as errors.
- [FRICTION] Crystals: Y1 (25 MHz) is 3.9/4.6 mm and Y2 (32 kHz) 3.9/4.9 mm from the OSC pins, which is acceptable.
  But the load caps sit beyond the crystals (6.3-8.2 mm), which enlarges the oscillator loop. Nothing reports it.
- [FRICTION] "Check board" after placement runs the full DRC including Un-Routed Net (155) and silk rules, so a placed board looks broken (C164).
  Silk-to-mask hits (C14, C16, C22, C12 near U1 47/48) come from the placer's own designator placement.
- [COSMETIC] Stack layers are named "Mid-Layer 1 / Mid-Layer 2", not the GND / PWR the requirements fix. No plane nets were seen in the saved file.
  It is unverified whether S6 assigns them; check in S6.
- [COSMETIC] J3 SWD is 6-8 mm in from the right edge. That is fine for a probe header and is not an error.

## Not checked
Courtyard/body overlaps (pad boxes only, no 3D/courtyard read), live Altium state, J1 body overhang, J2 drawing orientation.
