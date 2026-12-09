# Fix plan from the fresh E2E 8-9/12/2026

Source: `REPORT.md` and `roles/*.md` in this folder (every item below cites the report that holds the evidence).
Rule (owner, 9/12): fix only what comes from the SYSTEM and would hit every user. Board-specific items are listed in section 0 and are NOT fixed.

Columns: **Env**:
- **cloud** = code fix + offline test, any Linux machine.
- **cloud+win** = code fix in the cloud, then one live check on the Windows/Altium machine.
- **win** = needs Altium to diagnose or to fix.

## 0. Board-specific: not system faults, no fix
These were the student's design calls or facts of this one board. They stay in the run reports only.
- Regulator current budget, IMU INT lines, microSD card-detect, VBAT/RTC choice, extra VDDIO/VDD caps the lecturer asked for (lecturer-S1, S2).
- Y1 crystal part with gm_crit above the F411 limit; AMS1117 output cap ceramic vs tantalum; D1 green LED Extended because the Basic one was out of stock (lecturer-S2).
- J3 Samtec pin 1 vs key unverified; J2 card-detect pad numbers (lecturer-S3; the system was honest about both).
- D1/D2 polarity (system was right), C2 "16V" (a slashed zero read as 6), PB2 to GND via 10k (lecturer-S4).
- Which caps the student accepted as risk at placement; the USB full-speed / no impedance control decision (lecturer-S5, S6).
- Samtec site SSL failure when fetching the drawing (external site).

## 1. Truth: the system says things that are false (priority 1, zero technical errors)
| ID | Defect | Evidence | Cause (file:line) | Env |
|---|---|---|---|---|
| T01 | Chat claims the diagram was updated after the edit was refused; raw error "idea.diagram.edit: shape f_board not found" shown | engineer-S1 WRONG 1, C14 | `scripts/store.py:3243` looks only in shapes, not frames; `store.py:3089` rejects the whole batch; `scripts/turn_truth.py:195` does not correct the claim | cloud |
| T02 | Confirmed rows keep "(assumed)" in their text | engineer-S1 WRONG 2, C20 | `store.py:2524` clear_assumed only strips a trailing mark | cloud |
| T03 | Agent's description shown "Accepted" before the student accepted it | engineer-S1 WRONG 3 | `store.py:2595`, `ui/js/views/idea.js:331` | cloud |
| T04 | Agent invented the meaning of the "No source" tag; tag shown on a card that cites an Idea requirement | engineer-S2, designer-S6 | tag logic `ui/js/kit.js:231-234` ignores Idea citations; agent has no description of the tag | cloud |
| T05 | Agent retracted a sourced limit ("JLC 0.1 mm has no source") | engineer-S6 WRONG 1 | the agent context lacks `scripts/jlc_preset.py:204-209` / `pcb-capabilities.en.md:103` sources | cloud |
| T06 | "Tracked: F-006" followed by "Nothing was changed in this turn"; chat sentences saved as findings | C102, engineer-S7 | ledger add path from chat | cloud |
| T07 | Agent read "yes, replace" as no | C135 | consent parser in the chat turn | cloud |
| T08 | False "BOOT0 floats" on a multi-sheet design, repeated after it was closed | engineer-S4 WRONG 1, alti-S4 | `scripts/checks/coverage.py:330-331` checks each sheet alone; closed findings not suppressed | cloud |
| T09 | Limits list contradicts the page: "no ERC step", "multi-sheet refused", "does not fix EP paste" | engineer-S3 WRONG 5, engineer-S4 | `scripts/limits.py:35,53,57` | cloud |
| T10 | "Datasheet unreadable" stays after the datasheet is replaced; "unreadable" next to "Text extracted" | engineer-S3 WRONG 1, designer-S3 | `store.py:2180` flag not reset on rebind | cloud |
| T11 | BOM review answers "nothing wrong" while datasheet decoupling (F411 VDD 4.7 uF, VDDIO caps) is missing | engineer-S2 WRONG 1 | BOM check has no per-IC datasheet decoupling rule | cloud |
| T12 | An unfinished check (Y1 drive) vanishes with no record | engineer-S2 | agent turn: unfinished checks are not written to the ledger | cloud |
| T13 | Check board on a placed, unrouted board calls 155 un-routed nets "JLC-reject" | engineer-S5, C164 | DRC classifier does not know the stage | cloud |
| T14 | "Pins checked" and "unverified" for the same part in the order manifest | engineer-S7 WRONG 5 | `order_manifest` builder | cloud |

## 2. Findings ledger and the Outputs gate (blocks users from finishing)
| ID | Defect | Evidence | Cause | Env |
|---|---|---|---|---|
| G01 | Findings scoped to one page or no page are invisible (ghost F-002, F-005, F-011) | engineer-S3 WRONG 4, engineer-S4 | `ui/js/views/ledger.js:103` filters by page; `scripts/ledger.py:874` writes page "" | cloud |
| G02 | Student's reason cut silently at 400 chars | engineer-S3 WRONG 2 | `scripts/ledger.py:549` | cloud |
| G03 | One defect becomes several findings (J2 check twice, J1 slivers 3x, placement moves 5x) | engineer-S3 WRONG 3, engineer-S7 | dedupe by title hash `ledger.py:853` | cloud |
| G04 | Counts disagree: badge vs list, 23 open on Outputs vs 8 on Layout, "6 guesses" vs 7 rows, Accept 12 vs Dismiss 10 | C13, C17, C99, C219 | `ledger.js:72` badge; per-page counting | cloud |
| G05 | Accepting a finding ("Make it anyway") does not unblock Outputs; rail stays "11 to fix"; "Board unfinished" after Make anyway | engineer-S6 WRONG 2, engineer-S7 WRONG 2 | `ledger.js:133-138` vs `scripts/readiness.py:315-343` (separate file); `ui/js/views/outputs.js:109` | cloud |
| G06 | Order note "138 open" after every DRC rule was accepted; stale HoleSize; "accepted risks: none" | engineer-S7 WRONG 1 | `readiness.py:144-179` does not subtract accepted findings | cloud |
| G07 | Gate text shows "()" and says "press Make anyway" where no such button is | engineer-S7 WRONG 3, 4 | `readiness.py:340`; button lives in another chip | cloud |
| G08 | Make anyway recorded with no reason and not carried into the order note | engineer-S7 WRONG 5 | keep one click (low-friction rule), but write the decision into the order note | cloud |
| G09 | Stage turns green before ERC with findings open; no "stage done" state; rail dots stay red after the work is done | engineer-S4 WRONG 3, C44, C166, C205 | `scripts/stages.py:141-144` and rail logic | cloud |
| G10 | "Draw in Altium" offered when there is no netlist | engineer-S4 WRONG 2 | `stages.py:107,143`, refusal at `scripts/altium/bridge.py:2126` | cloud |
| G11 | No way for the student to close a placement finding except an unverifiable "I did it" | C157, C163 | needs W02 (move one part) and a re-check that closes it | cloud+win |

## 3. Placement (the placer leaves known datasheet violations)
| ID | Defect | Evidence | Cause | Env |
|---|---|---|---|---|
| P01 | VCAP1 cap 15.95 mm from its pin, no warning: non-standard supply names are not seen as supply nets | engineer-S5, alti-S5 | `scripts/altium/layout.py:57` supply regex | cloud+win |
| P02 | Decap for VDDA placed at another pin; warning names the wrong pin | engineer-S5, alti-S5 | `layout.py:2111` decap_hints returns all supply pins; check measures the nearest pin, not the BOM-role pin | cloud+win |
| P03 | ESD part not on the connector-to-MCU data path; crystal load caps further out than the crystal; a "J2 supply" cap 25 mm from J2 | alti-S5 | placer has no role-based "near X" for ESD, load caps, connector supply caps | cloud+win |
| P04 | Placement warnings incomplete (only some decaps checked); the rest surface only when the student asks | alti-S5, C159 | warning set in `layout.py` | cloud |
| P05 | The system's own M3 holes (3.2 mm) break its own Hole Size rule (Altium default 2.54 mm) | alti-S5 | rules preset does not cover the holes it places | cloud |
| P06 | New board created 152x101 mm, 2 layers, though the Idea says 50x50, 4 layers | engineer-S5 | board creation ignores confirmed Idea values | cloud+win |
| P07 | Inner layers named Mid-Layer 1/2 and empty after placement, no warning; stack not GND/PWR | alti-S5, alti-S6 | layer naming in the PCB setup (.pas or Python) | win |

## 4. Rules, routing, DRC
| ID | Defect | Evidence | Cause | Env |
|---|---|---|---|---|
| R01 | USB D+/D- not routed as a pair (D+ on Bottom through 3 vias, 1.4-1.9 mm apart) while the system said "side by side"; no pair data in the route record | alti-S6 WRONG 1, engineer-S6 | `scripts/altium/pair.py` / `route.py` / `negotiate.py`: pair not detected or not enforced for USB nets; route record lacks pair metrics | cloud+win |
| R02 | Signals routed on the +3V3 plane layer (33 segments, 9 nets) without telling the student | alti-S6 WRONG 2 | router allows plane layers for signals | cloud+win |
| R03 | The JLC preset's 2 mil mask expansion on every pad creates slivers (0 -> 115, 11 "rejects" at J1) | engineer-S6 WRONG 3, alti-S6 | `scripts/jlc_preset.py` mask expansion | cloud+win |
| R04 | A rule change is not checked against the violations it targeted (J1 rule had no effect) | engineer-S6 WRONG 4, alti-S6 | no before/after compare after import-rules | cloud+win |
| R05 | Why the J1 rule had no effect (likely a per-pad manual mask setting) | alti-S6 | needs Altium | win |
| R06 | Agent says planes and a diff-pair rule cannot be set from the app | student S6, lecturer-S6 | no rule-writer for diff pairs / plane nets | cloud+win |

## 5. Library (Altium output)
| ID | Defect | Evidence | Cause | Env |
|---|---|---|---|---|
| L01 | USB-C 3D body rotated 180 deg, reported only as "1.48 mm offset, check at JLC later" | alti-S3 WRONG 1 | 3D placement check compares offset only, not orientation (library builder) | cloud+win |
| L02 | USBLC6 symbol pins named 1-6, names hidden, all typed Input (GND, VBUS too) | alti-S3 WRONG 2 | symbol builder default pin type/name when the source has none | cloud+win |
| L03 | No "attach datasheet" button where the panel says to attach one; agent tells the student to put a file in a folder the browser cannot reach | C96, C98 | UI + upload endpoint | cloud |
| L04 | Exposed-pad paste reduction is done but not shown in the preview | engineer-S3 WRONG 5 | footprint preview | cloud |

## 6. UX that blocks or confuses every user (priority 2)
| ID | Defect | Evidence | Env |
|---|---|---|---|
| U01 | Chat loses typed text (newlines, during agent work) | C25, C50, S5 | cloud |
| U02 | Chat panel goes blank/white while the answer streams; recovery hidden | designer-S6 BLOCKER, C82 | cloud |
| U03 | Three different "Next" instructions (chat, page, button); chat Next points to the wrong stage | C11, C18, C103, C124 | cloud |
| U04 | Buttons change under the cursor (Confirm idea -> Next: BOM; Next: Layout on an empty schematic) | C19, C106 | cloud |
| U05 | Long Altium actions with no progress (board resize 2.5 min, first build, second Check board) | C146, engineer-S5 | cloud |
| U06 | App opens on the "demo" project, or on BOM instead of where the student stopped | C2, C23, C95 | cloud |
| U07 | New project dialog: layer choice not applied, no unit | C4, C7 | cloud |
| U08 | Accept all still leaves per-row confirms behind hover-only buttons | C16 | cloud |
| U09 | Idea conflict not re-evaluated after the row is fixed | C28 | cloud |
| U10 | Notices in many places and styles; repeated chips (two ERC chips) | designer-S4, S7, owner rule "one notice area" | cloud |
| U11 | Preview: mouse wheel zooms instead of scrolling; diagram too small; no net highlight; inner layers not drawn | C111, C150, designer-S6 | cloud |
| U12 | No Gerber viewer in the app | C221 | cloud |
| U13 | "Make it anyway" in Findings reads like "make Gerbers" | designer-S6 | cloud |
| U14 | First BOM proposal short by 17 parts (cards with 1 ref while roles name 2-11); every card pre-ticked | engineer-S2 | cloud (`scripts/role_refs.py:180`) |

## 7. Windows/Altium-only work
W01. P07, R05 (diagnose in Altium).
W02. Feature: move one part / re-place with priorities from the app (bridge command in Altium; the altium-mcp `move_components` / `set_component_position` tools show it is possible). Closes G11.
W03. Live check after the cloud lanes merge: L01, L02, P01-P03, P06, R01-R04 on a fresh board, then a short E2E S3-S7 to confirm.
W04. The JLC DFM viewer and assembly preview (sign-in): owner, by hand.
