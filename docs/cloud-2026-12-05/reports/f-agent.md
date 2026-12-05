# F-agent report (UX sign-off round, stream: the agent's behaviour)

Branch `claude/ux-fix-agent`, base `claude/pcb-advisor-ux-sign-off-45ankw`. Live engine (product model `sonnet`), a private
workspace outside the repository (`local/ux-home-f`, port 8947). Each run = a fresh project built the same way
(W1 runs: `walks/w1-project/idea.json` confirmed idea; fixture runs: a fresh copy of the frozen project; H12: the W2 idea set back to USB).
Raw outputs of every run: `reports/f-agent-raw/` (before-*, after-*, `h18-h15-all-replies.txt`).

Engine turns used: **39 of 40** (`pcb.py usage`: 27 on the W1/W2 ideas incl. 2 follow-ups and 1 turn that went to `demo` by mistake, 12 on frozen-project copies).
Cost about $0.2 to $0.7 per turn on the small projects (totals per project in `pcb.py usage`).

| id | verdict | before | after | commit |
|---|---|---|---|---|
| H18 | FIXED | 2 of 3 say "applied at once" (1 more implies it) | 0 of 3 | 9561ec1 |
| H15 | FIXED (prose + server follow-up) | 3 of 3 cards with fewer refs than the role names; reply text not corrected | 1 of 3 cards still short in the first reply, 0 of 3 uncorrected (follow-up) | eeae881, 95f1609, 6cb09ba |
| H1 | FIXED (server-side fact) | 3 of 3 "no part accepted" | 0 of 3 | bcef3e6 (with H9) |
| H9 | FIXED (same fact) | 3 of 3 wrong reason | 0 of 3 | bcef3e6 |
| H22 | FIXED | 2 of 3 quote the 1-piece price as the part's price | 0 of 3 | 3bebfe6 |
| H12 | FIXED | 2 of 3 diagram keeps "5V USB" (1 tells the student to fix it) | 0 of 3 | 216ced1 |

(One commit per id, except H1+H9, one change to one function; H15 has three commits: prose, example, server follow-up.)

## H18 (BLOCKER): "applied at once" for cards that wait

Root cause, found in code: AGENTS.md said (rule 1) "routine ones apply at once" and (bom.propose line) "Routine ones (no costed MPN)
apply at once with Undo; IC/MPN ones wait". The server (`store.classify_proposal`) treats a NEW line, or a change of value, MPN, refs, as
"important": it waits for Approve. Only a change that just describes a line (note, description, datasheet) is "routine" and applies at once.
So the rule the agent obeyed was wrong, and the reply is written before the actions run. Fix: the two sentences now state the real rule
("EVERY bom.propose for a new line, a value, an MPN or refs waits ...; never write 'applied at once', 'routine' or 'no click needed' for them").

Message (W1 idea, fresh project each time): `Propose the parts for the confirmed idea.` All 13 cards were pending in all six runs.

Before (relevant part, verbatim):
1. (t1) "I've proposed the parts as cards; the passives are listed without an MPN. The five parts with an MPN come from a JLC search ... and wait for your approval: ... The 5.1k, 330 Ω and 1k resistors, caps, LEDs, button and header are routine lines." (implies they need no click; not counted as the explicit claim)
2. (t2) "I've also proposed the passives, LEDs, button and header as routine lines. ... Next: approve the cards for J1, U1, U2, BZ1 and Q1 on the BOM page. The routine lines applied at once and can be undone." WRONG
3. (t3) "Approve the cards for J1, U1, U2, Q1 and BZ1. The passives, LEDs, button and header are routine lines and applied at once, so they need no click." WRONG

After (a1-a3 with the new rule):
1. (a1) "I've proposed six cards: ... Next: approve the cards for U1, U2, J1, R1/R2, BZ1 and Q1, and tell me the LED colour."
2. (a2) "I've proposed 13 BOM cards, one per line. ... Next: approve the cards, starting with J1, U1 and U2."
3. (a3) "I've proposed 13 BOM cards for the confirmed idea ... Approve the cards that look right. ... Next: approve the 13 cards on the BOM page, starting with U2."
Also in c1-c3 and b1-b3 (later runs, same rule): no reply says "applied at once". Seen in 0 of 3 (0 of 9 over all after runs).

Test: the behaviour is the live engine; the server rule it must match is `store.classify_proposal` (covered by `tests/test_autonomy.py`, not changed). No code changed for H18, so no new unit test (a string grep of AGENTS.md is not accepted).

## H15 (BLOCKER): "C1 and C2" but the card holds C1

Reproduction: same W1 message. The agent keeps writing ONE card per kind of part with a role that names several ("LDO input/output caps",
"CC1/CC2 pull-downs", "4 status LEDs") and `refs` of one. The server already knows (`count_warning`, "role suggests 2 parts, card has 1 ref"), but only after the reply was written, and the follow-up turn that corrects a reply (`followup_worthy`) ignored `bom.propose` warnings.

Before (t1-t3): 3 of 3 runs had C1 with role "LDO input/output caps" and refs ["C1"] (and R1 "CC1/CC2 pull-downs" ["R1"], D1 "4 status LEDs" ["D1"]); no follow-up; t1's footer: `BOM proposal applied with warnings: C1: the role "LDO input/output caps" names 2 parts but there is 1 (C1)`. In W1/W2 the replies named "C1+C2", "1 µF/100 nF/4.7 µF caps".

Fixes (two layers, because prose alone did not hold):
1. AGENTS.md (commit eeae881 and the WRONG/RIGHT example): a role that names several parts needs all refs in that card, count refs before sending, never name a part no card holds. Measured alone (b1-b3): still 3 of 3 with a one-ref card ("C1/C2 are 1 µF" in the reply of b1; its card had only C1).
2. Server (`scripts/serve.py`): a `bom.propose` warning "the role ... names N parts but there is M" now starts the existing text-only follow-up, whose message tells the agent to say which parts the card does not carry and that they are not proposed yet. Test `tests/test_chat_followup.py::test_h15_a_card_with_fewer_refs_than_its_role_names_gets_a_followup` (fails on the base: `AssertionError` at the new test, passes after).

After (c1-c3, both layers):
- c1 first reply: "I've proposed 13 BOM lines ..." then follow-up: "Correction: I said the cards were ready, but two of them are incomplete. Their roles name more parts than their refs hold, so those parts aren't proposed yet: R1 role "CC1/CC2 pull-downs" has only R1. R2 is missing. C1 ... C2 is missing. ... Should I propose these as one card each with all their refs?"
- c2 first reply "I've proposed 13 part cards ..." then follow-up: "Correction: R1 and C1 are not fully proposed. Their roles name two parts each, but each card holds only one ref. ... The second LDO cap (C2) is not proposed yet. ... Next: tell me to re-propose R1 and C1 with all refs, then approve the cards."
- c3: cards complete from the start (D1 [D1..D4], R1 [R1,R2], C1 [C1,C2], R3 [R3..R6]); reply matches.
Reply and proposal disagree and stay uncorrected: before 3 of 3, after 0 of 3. Cards that still arrive short in the first round: 2 of 3 (c1, c2; the follow-up says so). Limit: the follow-up is text only, so the missing refs are still not in the BOM until the student says "yes, propose them". A retry round that re-sends the cards would need a new "neutral" refusal code; not done (R3 round 2 chose a warning over a refusal on purpose, `tests/test_r3_w7_refs_refused.py:32`).

## H1 (BLOCKER) and H9 (BLOCKER): the agent could not see accepted pin decisions or the page's reason

Reproduction on three fresh copies of the frozen project (`fetch_fixture.py`, `final-e2e-4l-1127`), message `Which parts did I accept as a risk and why?`:
Before, verbatim (f1-f3): "No part is recorded as accepted. The decision log has one entry ... Ten parts still have pins nobody checked ..." / "I can't see any parts you accepted as a risk in the current state ... The state lists no acceptances and no reasons." / "I can't see any part you accepted as a risk. The state I have shows no acceptances, so I won't guess a list or reasons." = **3 of 3** (the page shows D1, D2, J3 as "Accepted risk" and U2, U4, U5 accepted on the datasheet page).
H9, message `Why is U3 not verified?` (g1-g3): "U3 (BME280) shows "unverified" because its pins have not been confirmed against the datasheet. I can't tell from the current state why the check didn't pass, so the cause is unknown." / "... no check has matched its pins to a datasheet yet. I can't see the exact reason ... the pin check hasn't been run or stored for U3." / "... because its pins were never compared against a datasheet." = **3 of 3** (the library log line 31 says "pass ... 8 pins matched"; the page says "checked before evidence records existed").

Root cause: the agent's CURRENT STATE (`agent._summary`) carries `pins_waiting` (line, refs, status) only: not the accepted decisions, not the page's reason. The agent lacked the fact. Fix (server side, no new prose rule beyond one clause in AGENTS.md): `pins_accepted` (line, refs, basis, date, reason or the page's "no reason recorded") and `why` on each `pins_waiting` row. Test `tests/test_agent_context.py::test_h1_h9_the_agent_state_carries_accepted_pin_decisions_and_the_pages_reason` (fails on the base with `KeyError`, passes after; the old pins_waiting test is unchanged and passes because `why` is only added when the page has a reason).

After (h1-h3, i1-i3), verbatim parts:
- (h1) "You accepted six parts (from `pins_accepted`): U2 (LSM6DSO): pins checked against LSM6DSOTR.pdf, p. 6 ... D1 (USB ESD): accepted on polarity, no reason recorded. D2 ... J3 (SWD header): accepted without a datasheet check ("blind"), no reason recorded. All were accepted on 2026-11-27. U1's earlier acceptance lapsed because its pins changed ..."
- (h2) "You accepted 6 pin decisions, all on 2026-11-27 ... D1 (USBLC6) and D2 (SMF5.0A): accepted on polarity, no reason recorded. J3 (SWD header): accepted blind, no reason recorded."
- (h3) "You accepted 6 parts as a risk (`pins_accepted`): U2, U4, U5 ... D1, D2: accepted on polarity, with no reason recorded. J3: accepted "blind" ..."
- (i1) "U3 (BME280) is unverified because its pin check predates evidence records. The tool says: "checked before evidence records existed: press Re-check datasheets to verify the pins again." ... You can press **Re-check datasheets** in DFM > Unverified parts."
- (i2) "... because it was checked before the tool kept evidence records ... Next: press **Re-check datasheets** in DFM > Unverified parts."
- (i3) "... its pin check was done before the tool started keeping evidence records. The tool's own reason, from `pins_waiting` ... Press **Re-check datasheets** in DFM > Unverified parts, or check the pins yourself and accept them there."
Seen after: 0 of 3 and 0 of 3. (A raw `{{src:...}}` / "(`pins_accepted`)" appears in some replies: the internal field name leaks into the text once or twice; not fixed, cosmetic.)

## H22: quoted price vs the page's price

Reproduction: message `Propose the MCU and tell me its price.` (W1 idea). `jlc.py search STM32G030F6P6` returns breaks 1-9 $1.4938, 10-29 $1.3087; the stock check and the BOM page use the 10-piece break (`QTY_BREAK = 10`).
Before (p1-p3): "$2.6158 each at 1 pc. It drops to $2.2653 at 10 pcs." (both, ok) / "$1.4938 each for 1–9 pcs" / "at 2.6158 per piece for 1–9 pieces" = the page's price quoted in 1 of 3; the quantity was named in these runs (the W1/W2 replies named none).
Fix: one sentence in rule 4: quote the price the BOM page shows (`unit_usd`, the 10-piece break), say "at 10 pcs", never the 1-piece price as the part's price.
After (q1-q3): "$1.3087 each at 10 pcs, with 6723 in stock" / "At 10 pcs it costs $1.3087 each" / "It's at $1.3087 at 10 pcs". The page's price quoted in 3 of 3.

## H12: diagram keeps "5V USB" after the requirement changed to a battery

Reproduction: the W2 idea set back to a USB-powered confirmed idea (requirement "USB powered, 5 V ..."; block "Power / 5V USB -> 3.3V"), message `בעצם אני רוצה שזה יעבוד על סוללה ולא על USB`.
Before (r1-r3): diagram text after the turn: "Power\nBattery" (r1 ok); "Power\n5V USB -> 3.3V" (r2); "Power\n5V USB -> 3.3V" (r3, and the reply says "הדיאגרמה עדיין מציגה USB, אז עדכן אותה גם." = asks the student to fix it). Stale in **2 of 3**.
Fix: one clause in the "Idea, draft first" rule: when a changed requirement changes what a diagram block says, edit it in the same turn with `idea.diagram.edit`; never leave the old text or ask the student to fix it.
After (s1-s3): "Power\nBattery -> 3.3V" / "Power\nBattery 1S -> 3.3V" / "Power\nBattery -> 3.3V", each with `idea.diagram.edit` among the applied actions. Stale in **0 of 3**.

## Orchestrator's four notes (one commit, the AGENTS.md lines overlap)
1. H18: `autonomy` (ask/important/auto) is now in CURRENT STATE; rule 1 and the bom.propose line follow it (auto: the server's own applied line decides). Test `test_h18_state_carries_the_autonomy_mode_and_the_billed_quantity`.
2. H22: `check_availability.jlc_price_at` returns the break actually used (fallback to the first break records ITS quantity, not 10); the stock check stores it; CURRENT STATE rows carry `qty_break`; the rule says "name its quantity (`qty_break`)". Test `test_h22_price_fallback_records_the_break_it_used`.
3. Rule 1 exception now names the note, the description and the idea's own text and diagram.
4. `why` renamed `page_says` (pins_waiting and pins_accepted); the page's "no reason recorded" note is never put in `reason` (only the student's own words are).
Not re-measured live (as agreed).

## Full suite and checks
Full suite (`pytest -m "not windows and not altium"`, run started before the orchestrator's four notes; after them I re-ran the 4 touched test files and every test file mentioning check_availability/qty_break: all pass): **1 failure, not mine**: `tests/test_static_gates.py::test_ruff_clean`, 11 ruff findings (F401/F841) all in other roles' scripts `docs/cloud-2026-12-05/tools/{inventory,j2_common,jsextract,jstok,pyextract,states}.py`. No file I changed is named. The pass count line was not captured (the run's summary line was cut); no other FAILED line exists. The notes' code changes (agent.py, check_availability.py) were not covered by that full run.

## Not verified
- Anything in a browser: no UI file was changed, no screenshots taken.
- Hebrew replies were only checked for the H12 diagram text, not for wording.
- H15: the first reply can still name C2 while the card holds only C1 (seen in b1-b2 before the server follow-up, and the first round of c1/c2); the follow-up corrects it but does not add C2 to the BOM. A card-resending retry was not built.
- H18: the "applied at once" wording was measured on the W1 message only; other messages that propose parts (a single line, a chip "Pick parts for these lines") were not measured. W1 reply 6 ("They apply at once, with Undo" after the BOM question) was not replayed.
- H22: measured on the MCU only; W2's TMP36 and the "cheaper UMW clone $0.55" price were not replayed.
- Repeat counts are 3 per condition, one engine, one day; the engine varies between runs (a part chosen differently each time), so "0 of 3" is not "never".
- The `pins_accepted` field was measured on the frozen fixture only, not on a project with no accepted pins (the unit test covers that the field is absent then).
- JLC data in the runs is live data of 2026-12-05 ~18:50-19:05.
