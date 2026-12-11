# Confusion backlog (student friction), checked against main 849be82

Goal (owner, until submission): a first-time student has minimum technical friction and always knows what the system wants from them now.

**Sources.** Student confusion logs of the E2E rounds: `e2e-2026-11-27/roles/student-confusions.md` (R27, C1-C137), `e2e-2026-11-29/...` (R29, C1-C70), `e2e-2026-12-07/...` (R07, C71-C124), `e2e-2026-12-08/...` (R08, C1-C225); `e2e-2026-12-08/FIX-PLAN.md` + `FIX-STATUS.md` (T/G/U/L/P/R ids); `cloud-2026-12-04/FINDINGS.md` (CL4: R/B/W/K/O ids), `cloud-2026-12-05/FINDINGS.md` (CL5: X/H ids); `FRICTION-AUDIT-2026-11-23.md` (FA; a pin-click reduction audit, no confusion log). `e2e-2026-11-25` holds screenshots only, no text.
Ids are quoted as `<round> C<n>`. About 450 raw log lines and findings were merged into 41 distinct points.

**Counts: total 41 = fixed 19 + open 12 + unclear 10.**
Rule used: "fixed" = I read the code that does it on main. Anything the repo's own FIX-STATUS marks "awaiting live check" is *unclear*, never fixed (owner, 11/12). Hashes are from `git log -S` (first commit containing the line; `c451119` is a large early commit, so for those rows the line is the evidence, not the hash).
Board- or part-specific points (one crystal, one connector) were left out: they are in the run reports, not system faults.

## Top open (ranked)

Ranked by how much it stops or confuses a first-time student: no clear next step first, then dead controls, then notices that do not say what to do.

| # | point | sources | current behaviour (file:line) | why it confuses | fix idea | offline / altium |
|---|---|---|---|---|---|---|
| 1 | "Confirm pins" is offered on parts whose pins are not wired yet; the click only toasts "Nothing to confirm yet" | R08 C42 C78 C88 C105; R07 C74 C78 C86; R29 C36 C45 C47; R27 C50 C76; CL5 X7 | `ui/js/views/pins.js:42-48` `pinsOpen_` does not test "wired"; `pins.js:143` toast when `!d.wired`; `bom.js:80` orange "Pins not checked" with no action | A dead button on every IC/connector, and the orange tag in the Library step cannot be cleared there: the student does not know if the stage is finished or what to do | Hide or grey the button until a pin is wired; the tag says "checked automatically once the part is on the schematic"; list what must be checked by eye | offline |
| 2 | No "BOM / library done" state: the rail goes green or stays orange regardless of the orange per-row pin tags; no label says "library built, N parts need your eye" | R08 C44 C57 C77 C89 C121 C166 C194 C206; R29 C45; R27 C49 | `scripts/stages.py:93-102` BOM is `clean` once stock/library are fine, pins are not counted; per-row tags stay orange (`bom.js:80-81`); the only hint is `shell.js:126` "Next: Build library" | After the build the page still reads "unfinished", the student cannot tell whether to press Next or keep fixing | One done-line per stage ("Library built: 26 of 26; 6 parts wait for your look") and the same text on the rail tooltip; the pin tags link to that list | offline |
| 3 | Idea changes the agent proposes from another page (BOM, Layout chat) wait on the Idea page with no sign anywhere else; the chat chip "Save on the Idea page" is plain text | R08 C51 C59 C107 C180 C26; R07 C104 C107; R29 C12 | `scripts/stages.py:46-53` a confirmed idea stays `clean` while draft proposals wait; `ui/js/chat.js:481,494` chip text only, no link; no badge in `shell.js` stage hint | The student keeps working while a requirement change waits, or hunts the right Accept buttons | Rail hint on the Idea step ("1 proposal waiting") and a link in the chat chip; the agent's note names the page | offline |
| 4 | After any idea edit "Confirm again" appears with no word on what it redoes; its place turns into "Next: BOM" (back to stage 2) | R08 C181 C185 C19 C30 C59; R07 C108; R29 C70 | `stages.py:49-52` ("An item changed after you confirmed the idea") gives only the reason, not the effect; `shell.js:128` Next label follows the stage | A student at Layout fears they must redo BOM/Schematic and may double-click into the earlier stage | Say "Saved; nothing downstream changes" or list what is affected; keep the Next button where it was | offline |
| 5 | "Mark it as done" offers three presets that fit no real case (checked the datasheet, accepted on the agent's word, checked the library); the student types a reason each time and the list jumps back to the top | R08 C87 C95 C120 C130 C204 C211 C163; R07 C95 C96 | `ui/js/views/ledger.js:145` `LEDGER_DID` = by hand in Altium / checked on the board / not needed; the dialog text says "The tool cannot check this step" | The honest answer ("I read the datasheet drawing") is not offered, so students type free text or pick a false preset | Add "I checked it against the datasheet or a standard" and "Accepted on the agent's word, still to verify" (kept visibly unverified); keep scroll position | offline |
| 6 | A placement/footprint problem the app itself raises can only be fixed by moving a part in Altium by hand; "I did it" cannot be verified | R08 C157 C163 C170 C104 C125 C118; R07 C106 | No move-one-part or re-place-with-priorities command in `scripts/altium/*` (grep: none); G11 gave one-click "Accept as designed" only (FIX-STATUS G11 "partial", W02 open) | A browser-only student is told to leave the app and edit PCB objects | Bridge command to move one part and a re-check that closes the finding | altium-needed |
| 7 | Server error notice points at "Help > Report a problem", which does not exist | CL5 X16 | `scripts/serve.py:4033` text; the control is "Save diagnostic report" in Settings (`ui/js/views/pages.js:259-268`) | A notice that names a missing button; "reload the page" is the only usable advice | Reword to "Settings > Save diagnostic report", add a link | offline |
| 8 | Long Altium actions show a timer, not progress (board resize 2.5 min, create project 45 s, library "step 1 of 4" for 95 s, route counter vanishes then "Altium is working") | R08 C76 C146 C147 C109 C108; R07 C73 C109 C116; R27 C77-C79 C85 C86 | Chat shows "No progress for N s. Still running" (`ui/js/chat.js:1155`); library only `libProg` text (`bom.js:~182`); U05 is an elapsed-time pill (FIX-STATUS U05) | The student cannot tell stuck from slow and may click twice | Bridge reports step k of n; the UI shows it and a rough estimate | altium-needed |
| 9 | Sources page: shared documents missing shows a shell command "python scripts/sources.py restore [Copy]" | CL5 X10 | `ui/js/views/pages.js:10` `PG_RESTORE` | A student without a terminal has no action | A "Restore" button that calls the same code | offline |
| 10 | "Generate OutJob" says "Copy it into your Altium project folder" and gives no way to do it | R08 C124; CL5 X24 | `ui/js/views/outputs.js:357,470` | A dead-end instruction at the last stage | Write the OutJob into the linked project folder | offline |
| 11 | "Build library" with no Altium project: nothing in the idea/BOM stages warns, the click only raises a chip; the button gives no feedback | R08 C75; R29 C20; R27 C41 C48 | Server refuses at `scripts/altium/bridge.py:1476`; the chip with "Create an Altium project" is built in `bom.js:182` (an action exists now, but only after the click) | First click looks broken | Offer "Create the Altium project" before or inside the Build click | offline |
| 12 | Datasheets the tool cannot read (scans, drawings): no single list "check these by hand before the schematic"; the viewer has no jump-to-page or fit-to-width | R08 C45 C53 C55 C58 C69 C72 C84 C91; R07 C75 C76; R29 C41 C59; R27 C59 C65 | Status text says what to do per row (`bom.js:78`) and "Choose file" exists (`inspector.js:212`); no combined list; viewer unchanged | Students decide pin-1 or detect pads from low-res images with no anchor | Group list on the BOM; open the PDF at the page the pin table is on (R07 C84 shows chips exist for the pin dialog only) | offline |

## Rows 2-4: the one `now` list (S1). Inventory of every consumer of a stage's primary / next / reason

Cause: each stage derived its own next step and "primary" was the first stage that is not clean. Consumers found by grep (before the change):

| consumer | reads | after S1 |
|---|---|---|
| `scripts/stages.py` `_mark_primary` | state of each stage | primary = the stage of `now[0]` (`stages.derive_now`) |
| `ui/js/shell.js` `stageStatus` (rail dot, tooltip, count) | state, severity, reason, open | unchanged fields; BOM state now carries the pins label |
| `shell.js` `nextStepOf` / `nextStepBtn` / `stageNextBtn` (page Next, header slot `.vh-next`) | `stage.next`, `primary` | same; `primary` now follows `now[0]` |
| `shell.js` `pageNextBtn`, `firstStepEnsure`; `previews.js` `vhNext`; `boot.js` first page | `primary` | same flag, now from `now` |
| `ui/js/chat.js` chips (`nextStepOf`, "Save on the Idea page" chip) and `payload.next_step` -> `serve.py chat_next_step` -> the agent's turn prompt | page's Next | the Next of the page; the server also adds the `now` head to the prompt (`agent.py` `_now`) |
| `scripts/agent.py` `_stages` (state context of the agent) | state, reason, next, primary | adds `now` (same record) and `current` from `primary` |
| `scripts/agent.py` `_outputs_gate`, `_pins_warning`; Outputs page and gate (`store.manufacturing_*`) | gate / store facts, not primary | untouched (gates do not read `now`) |
| `scripts/turn_truth.py`, `readiness.py` (`stages._pcb_read` only), ledger, order note | no stage next / primary / reason | nothing to change (cannot contradict `now`) |

What an idea edit does (code, not guesses): `store.save_idea_from_draft` sets `changed_since_confirm` when an agreed item changed and already re-reads the board size and the layer count (`board_from_text`, `sync_layers_from_idea`) at Save. `store.confirm_idea` accepts the proposed items, saves the draft, re-reads the same two values, stamps `confirmed_at` and clears the flag. Nothing there touches BOM lines, the library, the schematic or the layout: they are not redone and not re-checked. So the `now` text names that.

## Fixed (code read on main)

| point | sources | commit : code line |
|---|---|---|
| App opened on "demo" / not on the last project or stage | R27 C1; R29 C1; R07; R08 C22 C23 C32 C61 C74 C95 C104 C128 C183 C207; CL5 H5 | 9024b2d : `boot.js:42` (last project from localStorage), `shell.js:422` (stage restored) |
| "New project" hidden at the bottom of a long list | R27 C4; R29 C2 | `shell.js` project menu lists `New project` first (`c451119` first-seen) |
| Copper-layer choice not applied, no unit | R08 C4 C7 | 9024b2d : `core.js:458` radio fieldset "Copper layers" |
| Rail steps have no label or tooltip | R08 C33 C213 | `shell.js:~190` `title`/`aria-label` = "Stage: reason" (hash not traced) |
| Typed chat text lost | R08 C25 C50 C81 C168 C188 C208 | 9024b2d : `chat.js:1305-1308` draft kept in sessionStorage |
| Mouse wheel zoomed the preview instead of scrolling | R08 C115 C150 | 9024b2d : `previews.js:78` zoom only with Ctrl/Cmd |
| Accept all leaves guesses behind hover-only confirms | R08 C16 C17; R29 C16 | 9024b2d : `idea.js:385-387` "Confirm all guesses (N)" |
| Accept / Dismiss counts differ | R08 C13; CL4 R5 | `idea.js:134-139` one shared item set (hash not traced) |
| Chat, page and button gave three different "Next" lines | R08 C11 C18 C27 C103 C124 | 9024b2d : `shell.js:123-131` `nextStepOf`, used at `chat.js:895,1274` |
| Button changes under the cursor (Next: BOM / Next: Layout) | R08 C19 C30 C106 | 9024b2d : `core.js:288` busy guard (partial: the label still follows the stage) |
| Empty BOM had no action; Next: Schematic enabled with 0 parts | R29 C21 C22; CL4 B14 W3 | `bom.js:344,563` "Propose parts from the idea" sends to chat; `shell.js:125` blocked next |
| BOM Next skipped the library | R08 C33 C44 | `shell.js:126` "Next: Build library" |
| Draw in Altium offered with no netlist | R08 C107; R27 C68 | 57e4805 : `stages.py:143-144` "Write the netlist" instead |
| Black "not linked to Altium" banner on Idea/Settings | R29 C20; R27 C2 C29 | `ready.js:39-47` shown only on Altium stages (`c451119` first-seen) |
| Findings scoped to another page invisible | R08 C100 C119 C125; CL4 | 57e4805 : `ledger.js:128` "On other pages (N)" |
| Approval cards pre-ticked incl. wrong quantities | R08 C35; CL4 B3 | `chat.js:247` no card starts ticked (U14, partial: missing refs are not auto-added) |
| No upload where a panel says "attach a datasheet" | R08 C96 C98 | `inspector.js:212-218` "Choose file" (`c451119` first-seen) |
| "No source" tag unexplained | R08 C36 C191; R29 C24 | `kit.js:246` tooltip text `NO_SOURCE_TIP` |
| Make anyway / board-unfinished wording and counts | R08 C214-C217 C219 | `outputs.js:23,116-119` (G05/G07, tests in FIX-STATUS) |

## Unclear

| point | sources | why unclear |
|---|---|---|
| Chat panel blank / squeezed while answer streams | R08 C82 C169 C177 C189 C195; R07 | FIX-STATUS U02 "fixed" by a Playwright ancestor-scroll test (e9521e8, `chat.css:5`, `chat.js:77`), real Windows trigger unconfirmed: not counted fixed |
| Long-action progress, placement and router lanes (P01-P03 P06, R01-R04, L01 L02) | R08 C103 C109 C145 C149 C179 C186 C190 C196 | FIX-STATUS "awaiting live check": code exists, no live PASS |
| Idea conflict stays after the row is fixed | R08 C28 C184 | U09 listed fixed; only the view (`idea.js:184`) read, the server re-check not read |
| "(assumed)" kept after confirming; diagram error string in chat | R08 C14 C20 | T01/T02 fixed with tests per FIX-STATUS; code not re-read here |
| Blank white page while the app loads, no spinner | R08 C1 C5 C144 C183; R27 C5 | No loading state found by grep of `boot.js`; not confirmed either way |
| Two ERC chips / 3 "no driving source" warnings with no "expected" note | R08 C114 C118 C140; R07 C92 | CL5 X-items touch ERC; chips not traced |
| Preview too small: tiny schematic/board, no net highlight, planes not drawn | R08 C29 C111 C156 C175 C202 C203; R07 C98 | U11 "partial" in FIX-STATUS; current sizes not measured |
| Slashed zero in part numbers read as 6 | R08 C138 | CSS font not checked |
| Counts differ between pages (header parts vs lines, 15 vs 12 unverified, 23 vs 8 open) | R08 C39 C41 C219 C220; CL5 X18 X26 | G04 reported fixed; some CL5 X items still listed OPEN; not re-measured |
| Schematic "Couldn't draw: the sheet was not found [Try again]" when no sheet was drawn | CL5 X11 | `previews.js:942` still builds the "sheet was not found" text; whether a not-drawn state shows first not traced |
