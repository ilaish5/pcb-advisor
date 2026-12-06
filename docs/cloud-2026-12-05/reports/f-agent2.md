# F-agent2 report (UX sign-off round, stream: the agent's behaviour, owner decisions H20 and H19)

Branch `claude/ux-fix-agent2` (base `claude/pcb-advisor-ux-sign-off-45ankw`). Live engine, product model unchanged (`config/defaults.json`).
Private workspace outside the repo (`/tmp/.../home`, port 8961); no engine turn ran while I edited the repo.
Every run is a fresh project. W2 runs: the confirmed idea of `walks/w2-project/idea.json`, with only the Power block text set to
"Battery 1S -> 3.3V" (the stale "5V USB" is H12, fixed last round), message `Propose the parts for the confirmed idea.` (the text the page sends).
W1 run: `walks/w1-project/idea.json`, same message. Raw replies: `reports/f-agent2-raw/` (text only).

**Engine budget: 40 of 40 turns** (`pcb.py usage`, 27 projects: 40 engine turns, about $10.4 in total; a follow-up the server starts counts as a turn).
Spent: 3 + 3 before for H20 and H19, 18 H20 tuning/after turns, 1 W1 check, 3+3+3 H19, plus follow-ups.
That is why H19 has no third clean "after" round (see below).

| id | verdict | before | after | commit |
|---|---|---|---|---|
| H20 | FIXED (prose only) | header 0/3, charger 0/3, protection 0/3, C2 card 0/3 | header 3/3, charger 3/3, cell protection 3/3, reverse-polarity 3/3, C2 as its own card 3/3 | 4a2acd0 + the wrap commit after it |
| H19 | PARTIAL: rule written, 1 of 3 seen with the first wording, the final wording NOT proven; no agent turn follows an approval, server change proposed below | question asked 0 of 3 | 1 of 3 (first wording); 0 of 3 on the final wording but on seeds that were not complete BOMs, so inconclusive | 61a3502 |

## H20: the agent proposes the parts the board cannot work or be safe without

Files changed: `runtime/AGENTS.md` (one sentence in the BOM bullet of WORK ORDER) and `runtime/skills/parts-and-stock/SKILL.md` (new step 8a, the
checklist: that skill already had the "decoupling is per IC" note in step 9, so I extended it rather than adding a new skill). No code changed, so
there is no unit test: the behaviour is the live engine, measured below (a grep of AGENTS.md would not be accepted).
The final text in AGENTS.md: the first parts turn also proposes, as cards in the same turn with `role` starting "needed:" and one line of why, the MCU's
programming header; for a rechargeable cell a charger with its charge input connector AND cell protection (propose them, never ask instead: the student
rejects what the pack already has); reverse-polarity protection on a battery or supply connector; the input AND the output cap of every regulator, one card
each (C1, C2). The core parts keep their JLC search; the "needed:" cards need none first (value-only cards, never "still to propose"). Nothing else.

### Before (3 runs, base rules). Relevant parts, verbatim
1. "- **C1–C4, decoupling:** four 100 nF caps, one each for the regulator input, the regulator output, the MCU and the sensor. ... **J1, battery connector:** a 2-pin JST PH." Cards: U1 U2 U3 D1 R1 C1 J1; **C1 role "C1 LDO input, C2 LDO output, C3 MCU decoupling, C4 sensor decoupling", refs ["C1"]**; no header, no charger, no protection.
2. "**{{ref:C1}}** and **{{ref:C2}}** (100 nF) decouple the MCU and the sensor ... {{ref:U3}} HT7333-1 ... with {{ref:C3}} and {{ref:C4}} (1 µF) as its input and output caps." Cards C1, C3 (role "LDO input and output caps", refs ["C3"]), J1; then the server follow-up: "Correction: my last message said 9 lines and named C2 and C4 as parts. Only 8 cards exist, and C2 and C4 are not proposed yet." No header, charger, protection.
3. "**Caps, C1/C2/C3:** 1 µF at the LDO input and output, and 100 nF on the MCU supply. ... **Battery connector, J1:** a 2-pin JST-PH." **C1 role "C1 LDO input, C2 LDO output, C3 MCU decoupling", refs ["C1"]**; no header, no charger, no protection.
Seen: header 0 of 3, charger 0 of 3, cell protection 0 of 3, reverse-polarity 0 of 3, C2 as a card 0 of 3 (C2 named in 3 of 3 replies, in the refs of 0).

### After: the iterations (each 3 W2 runs; all quoted in `f-agent2-raw/`)
| round | change | header | charger | cell protection | reverse-polarity | C2 card |
|---|---|---|---|---|---|---|
| 1 | step 8a in the skill + a vague sentence in AGENTS.md | 3 | 0 (all three: "I did not add a charger ... assuming a pack with its own protection") | 0 | 3 | 0 (refs ["C1"] again) |
| 2 | 8a: charger and protection named, "one card per cap" | 3 | 3 | 1 | 0 | 3 |
| 3 | same | 1 | 1 | 1 | 1 | 1 (2 of 3 runs never used the skill) |
| 4 | the list moved INTO AGENTS.md | 1 | 3 | 2 | 1 | 2 (2 runs said "Still to propose: the LDO input and output caps, the programming header ..." / "I haven't searched JLC for the rest of the needed parts, so there are no cards for them yet") |
| 5 | + "need no JLC search first: value-only cards" | 3 | 3 | 3 | 3 | 3, but 2 of 3 runs also dropped the JLC search of the core parts ("I've proposed 11 value-only cards, with no part numbers yet") |
| **6 (final)** | + "the core parts keep their JLC search" | **3** | **3** | **3** | **3** | **3** |

Final round, relevant parts verbatim:
1. "I've proposed 14 cards, the core parts first. ... Charger, U4: TP4056 (UMW), 238168 in stock. The "needed:" cards have no MPN yet: Charge input connector, Battery connector, Cell protection, Reverse-polarity protection, Programming header, Regulator caps (input C1, output C2), Decoupling for the MCU and sensor." Cards: C1 "needed: LDO input cap" ["C1"], C2 "needed: LDO output cap" ["C2"], U4 "needed: Li-ion charger", J1 "needed: charge input connector", U5 "needed: cell protection (over-discharge, short)" ("A bare 1S cell needs protection; reject it if the pack already has it"), Q1 "needed: reverse-polarity protection on J2" ("A swapped cell would damage the board"), J3 "needed: MCU programming header".
2. "**"needed:" cards (no MPN yet):** UPDI programming header. Battery connector. Li-ion charger with its charge-input connector. Cell protection. Reverse-polarity protection. Regulator input cap C1 and output cap C2." Cards C1/C2 own cards, J1 UPDI header, U4, J3, U5 ("Protects the cell; reject if your pack already has it"), Q1 ("A wrong-way cell would damage the board"). Core parts with MPN: ATTINY412-SSNR, TMP235A2DCKR, HT7333-A.
3. "**Marked "needed:" because the board can't work or be safe without them:** Programming header (UPDI). Battery connector. Charge input connector (reject it if you charge the cell elsewhere). Cell protection. Reverse-polarity protection. Regulator input cap C1 and output cap C2." Cards J1 UPDI, J2, J3, U4 TP4056 ("Cell needs a charger"), U5, Q1, C1, C2.
Seen 3 of 3 for each of the five items (header is a UPDI header, the right one for an ATtiny; "SWD" would be wrong for it).

Cost of the change: the first parts turn proposes 13 to 15 cards instead of 7 to 9; in one final run the charge-current resistor R2 and the protection FET were added as part of the same item (justified by the charger and protection ICs). The student can reject each.
Not invented: no card for a power switch, connector keys, ESD or a battery-gauge appeared in the final 3 runs. In round 2 (run 1) a power switch (SW1, "Slide switch SPDT") and I2C pull-ups appeared before I narrowed the reverse-polarity row ("a power switch only when the idea says the board must be turned off").

### W1 check (USB-powered board, once, final rules)
`Propose the parts for the confirmed idea.` on the W1 idea: 13 cards: J1 USB-C, U1 CH32V003, U2 LDO, BZ1, Q1, R1/R2 CC pull-downs, R3, R7, D1, SW1, **J2 "needed: programming header (3V3, GND, SWIO, NRST)"**, **C1 "needed: LDO input cap", C2 "needed: LDO output cap"**. No charger, no cell protection, no reverse-polarity part, no battery connector: the USB board got exactly the header (it already got one in last round's W1 runs, "header" in `f-agent.md`) and the regulator's two caps (C2 is new, and justified: it is the LDO output cap). Nothing unjustified added.
The server follow-up then said "R1: the card holds only R1, but "CC1/CC2 pull-downs" needs R2 too" (the H15 behaviour from last round, still there for roles other than the regulator caps).

## H19: "Draw an example schematic?" after the BOM is chosen

Finding: **no engine turn happens after an approval.** `serve.py` `decide_and_note` (line ~514) and `/api/proposals/batch` (line ~4611) only write the server's own chat line ("Approved. U1 is added to the BOM.", "Approved N proposals: ...") with `say(...)`, role `agent`, no engine call. The next engine turn is the student's next message: in the page, the chip `Help me with the next step: <next of the BOM stage>` (`ui/js/chat.js:808`) or whatever they type.
So the agent can only ask in the reply to that next message. Rule written (AGENTS.md WORK ORDER, new bullet before "Schematic"): when the BOM has lines, `pending_proposals` is empty and `stages.sch` is not started, the next reply ends with the one `chat.ask` "Draw an example schematic?" (yes "Yes, draw it", no "Not yet"), once per conversation; any other question goes in the text; a yes is the student's word to draw (the label contains "draw", so `student_said` passes the existing guard).

Measurement (3 projects each, the chip text the page offers after approving all cards, `Help me with the next step: Review the BOM`; the BOM stage is "in progress / N not checked yet" because value-only lines are unchecked, so the page offers "Review the BOM", not "Next: Schematic"):
- Before (no rule), 3 runs: the reply asked a different question every time. (1) `ASK: "Search JLC for in-stock part numbers for the core parts now?"` (2) `ASK: "Search JLC for parts for the 10 lines without a part number?"` (3) `ASK: "Search JLC for in-stock part numbers for the BOM lines now?"`. "Draw an example schematic?": **0 of 3**.
- After, first wording (reply "ask in the reply after if it already asks another yes/no"), 3 runs on complete value-only BOMs: (3) `ASK: {"question": "Draw an example schematic?", "yes": "Yes, draw it", "no": "Not yet"}`, in a reply that ends "Next: on the BOM page, pick an MPN for each value-only line"; (2) `ASK: "Search JLC for the 10 lines without a part number and propose them?"`; (1) `ASK: "Should I search JLC for parts for the lines without an MPN?"` plus a follow-up correction. **1 of 3.**
- Final wording ("this is the reply's one chat.ask: any other question goes in the text"), 3 runs: **0 of 3, inconclusive.** I ran out of turns and the three seeds I had left were BOMs with parts still missing, so in all three the agent used the turn to propose more cards (R2/C4, C1/C2 and a header, J1-J3 and Q1/U5), which the rule's own condition ("nothing pending") does not cover. Replies in `f-agent2-raw/h19-after-v2-*.txt`. This wording is NOT measured on a complete BOM.
Evidence that the chip text is "Review the BOM" and not "Next: Schematic": `BOMSTAGE {"state": "in_progress", "reason": "13 not checked yet", "next": {"label": "Review the BOM"...}}` in every raw file.

Conclusion: a prose rule cannot make this reliable (1 of 3 at best, and the reply competes with the bom stage's own next step). **Smallest server change (not made: `serve.py` is out of my scope):** in `decide_and_note` and in the batch endpoint, after the last pending BOM proposal is approved (`_pending(...)` is 0), BOM lines exist and `sheets` is empty, `say(project, sess, {"ts": now(), "role": "agent", "text": "Parts chosen. Draw an example schematic?", "ask": {"question": "Draw an example schematic?", "yes": "Yes, draw it", "no": "Not yet"}})` once (skip when an earlier agent message in the chat already carries that question). The chat already renders `ask` as buttons (`chat.js` `chatSuggestionItems`), a click sends "Yes, draw it" as the student's message (a draw word, so `altium.draw_schematic`'s guard accepts it), and no engine turn is needed. If that is made, the AGENTS.md bullet should be reduced to "do not ask it again when the chat already did".

## Full suite and checks
- `pcb.py skills lint`: ok (after wrapping step 8a to the 160-character limit; first push had one 258-character line, fixed in a second commit with identical words).
- `docs/cloud-2026-12-05/tools` ruff: all checks passed.
- Tests that read `runtime/` or the skills (`test_skills`, `test_skills_lint`, `test_runtime_pack`, `test_agent_context`, `test_docs`, `test_diagram_agent`, `test_chat_experience`, `test_idea_description`, `test_u9_u11`): all pass (just run).
- Full suite (`pytest -m "not windows and not altium"`) finished after the first report commit: reached 100%, no FAILED or ERROR line, only skips and one expected failure (`x`). The summary count line was not written (output ends at the warnings summary), so there is no pass total. Run on the final commit 2ae4c8a (the report commit adds only docs).

## Not verified
- H19's final wording on a complete BOM; H19 after a real approval flow in a browser (I approved by the batch API, then sent the chip text by API, never clicked in the page).
- Seeds: W2 runs start from the confirmed idea file, not from replaying the W2 chat turns (idea, "I don't know", "battery instead of USB"); the walk's messages were not replayed (turn budget).
- 3 runs per condition, one engine, one day; the engine varies (parts chosen differently each run), "3 of 3" is not "always".
- Whether the extra cards (13-15 instead of 7-9) overwhelm a beginner; the BOM page shows each with its "needed:" role and why, I did not look at it in a browser.
- The BOM page's own count warning for roles that name two parts other than the regulator caps ("I2C pull-ups (SDA, SCL)" with refs ["R2"], "decoupling: C3 MCU, C4 sensor" with refs ["C3"]) still appears (H15, previous round); not touched.
- Nothing in `ui/`, `turn_truth.py`, `tool_guard.py`, `serve.py` was changed.
- JLC data in the runs is live data of 2026-12-06 ~00:02-00:12 (container clock).

## Addendum: the H19 server change (made at the orchestrator's request)
`scripts/serve.py` `schematic_question()` (called after `board_fit_note` in `decide_and_note` and at the end of the batch endpoint) says one agent line
"Parts chosen. Draw an example schematic?" with `ask` yes "Yes, draw it" / no "Not yet", when: BOM lines exist, no BOM card is pending, no sheet exists,
and no earlier chat message carries that question (either language). Language by `_lang_of`; texts in `turn_truth.MSG` (`schematic_ask*`, Hebrew "כן, תצייר" carries a draw word).
AGENTS.md bullet reduced to "the server asks it; do not ask again".
Tests `tests/test_h19_schematic_question.py` (real server, empty project): last single approval asks once and a later one does not repeat; batch approval with a card
left asks nothing, then asks once; a rejection asks nothing; a project with a sheet asks nothing; Hebrew chat gets the Hebrew question. The 3 positive tests fail on the base
(serve.py and turn_truth.py stashed) and pass after. Touched + `test_chat*`, `test_server`, `test_autonomy`, `test_bom_proposals_s4a`, `test_runtime_pack`, `test_skills_lint`,
`test_static_gates` and the 9 other files that mention approvals: all pass; ruff clean. Not checked in a browser. The prose-only H19 measurements above no longer describe the final behaviour.

## Addendum 2: the critic's corrections to H20 (orchestrator request)
Step 8a and the AGENTS.md BOM bullet now: reverse polarity is a P-FET for a cell or low-voltage rail (never a series diode ahead of an LDO or charger; polarized holders exempt); no programming header when firmware loads over a USB port on this board; regulator caps only for regulators on this board, values from the datasheet or "(assumed)"; protection IC and MOSFET are two cards; the list adds to the usual per-IC decoupling; the next parts turn searches JLC for the value-only lines. The AGENTS.md H19 bullet is reduced to "do not ask again when the chat already asked". **H20 was measured before the critic's corrections; the corrections are not re-measured** (engine budget spent). Skills lint and the runtime-pack tests re-run below.
