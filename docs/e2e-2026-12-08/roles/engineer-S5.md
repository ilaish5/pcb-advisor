## Video highlights
- S5-30-placement-zoom | J1 on left edge, M3 holes at corners: placer met the edge/hole requirements.
- S5-40-answer-c18-vcap-7-findings | C18 VCAP1 sits 15.95 mm from pin 22; the placer never checked it.
- S5-45-check-done-drc-167-11-findings | Check board on an unrouted board: 155 unrouted nets counted as "JLC-reject".
- S5-36-answer-5-findings-two-choices | Placer says C11/C19 belong to pin 36; BOM says VDDA pin 9.

# Engineer review, S5 Placement (system's work only)

Sources: altium-log.jsonl:11-12, board-log.jsonl:1-2, bom.json:949-1065, netlist/Main.json, ledger.json, screens S5-05..S5-47,
scripts/altium/layout.py. Read only. Not verified in Altium (that is Alti's job).

## What was right
- Outline 50x50 mm (altium-log:11 box 25.4..75.4), 4 copper layers after placing, 46 parts, all parts inside the outline, no problems.
- J1 (USB-C) on the left edge as the idea asks; H1-H4 centres at 28.9 mm = 3.5 mm in from each edge (board-log:2 pad coords
  1137.795 mil), as the idea asks (S5-31, S5-30). J2 microSD on the bottom edge, J3 SWD on the right.
- The placer reported its own decap misses honestly instead of hiding them (altium-log:12 warnings).

## Findings
- [WRONG] C18 (VCAP1) never treated as a decoupling cap, placed 15.95 mm from U1 pin 22, no warning from the placer:
  netlist/Main.json:611 net "VCAP1"; the rail regex `_RAIL` (layout.py:57) has VCC/VDD/VBAT/VDDA... but not VCAP, so
  `_cap_pad` (layout.py:1991) returns None -> C18 is not in `caps` (layout.py:983), gets no pin-near placement and no check
  (decap_role_findings and the per-pin check only see rail caps). The supply-PIN regex (layout.py:96) does include VCAP, so the
  code intends VCAP to count; the net side does not. On an STM32 VCAP is a must-be-close cap (regulator stability). Generic cause:
  supply nets are recognised by net name only; any non-standard rail name (VCAP1, VREF, V_CORE, 1V2_CORE) silently escapes
  decoupling placement and checking. Found only because the student asked twice (S5-40).
- [WRONG] Placer warning names the wrong pin for C11/C19: "C11 is 3.3 mm from U1 pin 36 VDD, the part its BOM role names"
  (altium-log:12) while the BOM role says "U1 VDDA (C11)" and "U1 VDDA bulk" (bom.json:965, :1055) and the schematic note says
  "C11 + C19 at VDDA" (netlist/Main.json:25). Cause: `decap_hints` (layout.py:2111) returns ALL of U1's supply pins on +3V3 for a
  cap whose role names U1, and `decap_role_findings` (layout.py:2253, 2275) measures to the nearest one; the pin-specific
  `decap_pin_prefs` (layout.py:2132) knows pin 9 but is "only a preference ... no finding is made of it". Result: a measured
  claim tied to the wrong pin, which then contradicts the agent (C158) and makes the agent answer "probably ok at pin 36" (C160).
- [WRONG] The placer did not put C11/C19 at their own pin even though it knew the pin: pin 9 VDDA has no cap within 3 mm
  ("none could be placed within 3 mm of that pin", altium-log:12) while C11/C19 ended above U1 (S5-30), 3.3/4.5 mm from pin 36.
  The preference from `decap_pin_prefs` (layout.py:986) lost to the general "smallest cap first / one per pin" pass
  (layout.py:984, PIN_SHARE_MM :39). Exact losing step not traced (unverified); the outcome is a VDDA pin with no local cap
  while its two named caps sit elsewhere. The "error"-level lines arrive in a `warnings` list (altium-log:12), not as findings (C154).
- [WRONG] Check board on a placed, unrouted board reports 167 violations with "155 JLC-reject" (S5-45; board-log:2
  "Un-Routed Net Constraint": 155). Unrouted connections are expected before routing; calling them fab rejects is false. Also
  "Hole Size 4" = the system's own M3 holes (125.984 mil) against Altium's default Max=100 mil rule (board-log:2), and Width
  10/10 mil default: the check runs on default rules because "Next: Rules" has not run, so the tool flags its own holes as
  violations (F-021, S5-46, with no hole names or limit shown). Cause: the board check classifies every DRC rule the same
  regardless of stage; it should skip/label Un-Routed before routing and not judge against untouched default rules.
- [FRICTION] Agent claim "I can't move single parts ... the placer places the whole board; it cannot put one part next to one pin"
  (chats/2026-12-08-0018.jsonl:73, S5-37). True of the in-app tool set as far as I see (no per-part move or pin constraint in
  layout.py; only previous/poses re-use, layout.py:683, 992-998), but the system then files F-013..F-019 as "Move ... in Altium"
  + "I did it" which the tool cannot verify (S5-42). The altium MCP server in this environment exposes move_components /
  set_component_position, so a part move is technically available; whether the app agent may use it is unverified. Net effect:
  the system's own placement errors are handed to the student as manual Altium work.
- [FRICTION] Board resize ~2.5 min with no progress (S5-07..S5-13): click about 23:48, backup folder 20261208-234955,
  log 23:50:16 (altium-log:11). The Altium operation itself took ~20 s; ~1.5-2 min went before it started (Altium start/queue,
  unverified which), with no status line, and no "done" message after.
- [FRICTION] Placer checks only decaps: crystals Y1/Y2 ~4 mm from OSC pins with load caps further out, U6 ESD ~9 mm from J1
  (S5-37) were not reported by the placer; they surfaced only on request. Within XTAL_NEAR_MM 5 (layout.py:43), so not an
  error by the tool's rule, but ESD-to-connector distance has no check at all.
- [FRICTION] Duplicate findings: F-013 and F-018 are the same job (C11/C19 to pin 9) (S5-40, S5-42, C162).
- [FRICTION] Board created at 152.4x101.6 mm / 2 layers although the idea says 50x50 / 4 layers (S5-05); two separate fixes
  needed, the layer one only via Place parts (C145, C149).

## Not findings
- Holes as parts and the "keep the holes" Update-PCB note: correct and useful.
- C21 4.7 uF at VDD and C18 4.7 uF at VCAP1 in the BOM: values are the student's/S2 decision, not judged here.
