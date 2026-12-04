# S7 — oracle trace (O2, O6, O8, O10; O9 not done)

Base `d725c3a`. No product file and no test changed. Server: `python pcb.py serve --port 56787` from a git worktree started
by the oracle (`live/server.py up --commit d725c3a`, PID 382, stopped by PID). Oracle runs:
`.venv/bin/python -I tests/acceptance/run.py --live http://127.0.0.1:56787 --live-project Final-E2E-4L --live-commit d725c3a --no-altium --only <ids>`
Probes I wrote (scratchpad, they use the oracle's own `live.driver.Page`, 1366x768) are marked "probe".
"read, not run" = concluded from reading code.

## O2 — F-C(c) "Unknown (inspect in Altium)"  → NOT A FAULT HERE
- Run: `--only "F-C(c)"` → `fail measured=2` (classes "Board clearance (7)" and "Silk to silk (1)").
- Probe (all four pages, `P.text()` = `body` inner text): the two lines are in `div.msg.agent.chat-part > ul > li`
  — an agent chat message, not a page element. Same text on pcb, rules, outputs, checks because the chat is in every page.
- Source of the text: `local/acceptance-fixtures/final-e2e-4l-1127/project/chats/2026-11-27-0103.jsonl`, line 129
  (`"role":"agent","engine":"antigravity","model":"gemini-4-hydrogen-high"`, ts 2026-11-27T06:40:38). The page replays the stored chat.
- `grep -rIn "inspect in Altium"` over `scripts/ ui/` (no tests/docs): no hit. No current code produces that string.
- What the current Layout page shows for the same violations (probe, main text): `F-004 DRC Silk to Silk: 1 violation Open`,
  `F-005 DRC Board Clearance: 7 violations Open`, each with Details and "Accept with a reason".
- Smallest fix: none in product. Oracle: the check should read `main`, not `body`, or ignore `.msg` chat text; it can pass only on a new E2E run.

## O6 — F-B  (the draw is random; I measured all 11 fields, probe `fb.py`)
```
bom.lines 31=31 OK | bom.parts 55=55 OK | bom.accepted_risks 3=3 OK | board.layers 4=4 OK | idea.requirements 21=21 OK
rules.extra 2=2 OK | sch.sheets 3=3 OK | outputs.files 4=4 OK
bom.unverified artifact=10 dom=2 MISMATCH | sch.nets artifact=40 dom=None MISMATCH | sources.documents artifact=23 dom=None MISMATCH
```
(The register's "requirements 21 vs none" no longer reproduces: it matches now.)

### sources.documents → ORACLE READS A REGEX THAT NEVER MATCHED THE WORDING (page is right)
- Page header (probe): `Sources` / `23 in this project` / `46 shared`. Artifact: 23 pdf/html in `sources/`. Equal.
- Oracle regex `(\d+)\s+(?:documents?|sources?|files?)\b` needs the word after the number; the page says "in this project".
- Wording from `ui/js/views/pages.js:179` (`{n: mine, label: 'in this project'}`); the same line exists at `2dcd691` (`git show 2dcd691:ui/js/views/pages.js`, line 167). So it is not a UX 1-15 change; the regex never matched this page.
- Fix: oracle only. Product: nothing.

### sch.nets → the product shows no net count on any page (field missing; the oracle counts "not shown" as a mismatch by design, `tb_fields.json` note)
- Probe over sch, rules, pcb, bom, outputs: no line `N nets`. Schematic header shows only `3 sheets`. Rules has 3 `data-net-amps` rows (net currents), no total.
- Smallest fix (proposal, owner's call whether the student needs it): add the count next to "3 sheets" on the Schematic header
  (`ui/js/views/pages.js`, the sch header meta line) as "40 nets", from the same netlist files the oracle reads.

### bom.unverified (10 vs 2) → PRODUCT: partly inconsistent, partly the oracle's stricter definition
- Oracle (`live/pins.py`): not_checked = no `pin_decision`, no matching evidence record on the line, not an unpolarised passive. Probe → 10 lines:
  U1, U3, F1, Y1, Y2, SW1, J1, J2, D3, D4.
- Product, same lines, `GET /api/state` (run): U1 `unverified`, U3 `unverified` ("checked before evidence records existed"), F1/Y1/Y2/SW1 `not_checked`
  ("no datasheet pin check exists for this kind of part"), J1/J2/D3/D4 `verified`, `pins_basis: library_model`.
- Page "Unverified parts (2)" = lines with `pins_status in ("unverified","mismatch")`: `scripts/store.py:3797` (`unverified_parts`, read, not run for the
  gate), via `pins_to_resolve`. So 2 + 4 not_checked + 4 library-model = 10.
- The 4 `not_checked` lines show amber "Pins not checked" on the BOM (`ui/js/views/bom.js:71`) but are not in the Unverified list or its count.
  That is an inconsistency the student can see: PRODUCT WRONG at `scripts/store.py:3797`: the filter should include `not_checked` (the status that replaced the old empty
  one, `store.py:3629 _silent_pins`). Fix: `in ("unverified","mismatch","not_checked")`, then the heading, Confirm-all and gate counts follow (`pin_counts`).
  Risk: it raises the gate for those 4 parts; the owner must confirm that is wanted.
- The 4 `verified` by `library_model` (no datasheet evidence) are a spec question: ACCEPTANCE W14 says verified needs an evidence record. Not changed here.

## O8 — U5(ui)  (`fail measured=7` = 6 manifest lines + 1 DRC control)
### (a) manifest accepted items with empty reason → NOT A FAULT HERE for the new code path; 3 old decisions stay empty
- The manifest the oracle reads is the frozen 27/11 file: sha256 `d23d400f…` in both the fixture and the server home; `generated: 2026-11-27T07:24:37`.
- Current code (probe: `pin_decisions.risks("Final-E2E-4L")` on a copy of that home): U2/U4/U5 → reasons "pins checked against <doc>, page 6"; D1 (polarity), D2 (polarity), J3 (blind) → `''`.
  So 3 of the 6 would be filled on regeneration, 3 stay empty: they are old decisions made with no reason and no evidence.
- A new empty accept is refused: oracle canary `POST /api/pins/accept {reason:""}` → 400 (`U5-canary.json`); code `scripts/pin_decisions.py:663-665`.
- Smallest fix (proposal): a stored decision with no reason and no evidence should count as no decision (like the legacy case at `pin_decisions.py:377`), so it returns to the gate instead of being listed as an accepted risk with an empty reason.

### (b) "DRC findings shown with no Accept-with-reason control" → ORACLE READS THE WRONG CONTAINER
- Probe of the oracle's own eval: elements it picked: `note bad "Board DRC: 424 violations… Dismiss"` (controls `['Dismiss']`) and five `div.lg-head` (F-001..F-005), controls `[]`.
- The control exists: page buttons list has `Done, check again`, `Accept with a reason` for each of F-001..F-005
  (`data-act="ledger-accept"`, `ui/js/views/ledger.js:34`). It sits in `div.acts`, a sibling of `div.lg-head` inside `li.lg-item`; the oracle's `closest('div,section,p')` stops at `lg-head`.
- `git grep ledger-accept 2dcd691 -- ui` → no hit; present at `d725c3a`. (`git log -S` points to bd4efba/75453a4, both 28/11; I could not pin a single commit through the merges.)
- Fix: oracle only (container = `closest('li,section')`). Product: nothing.

## O10 — the nine "ERROR" metrics
On this run **none ended in ERROR**; each completed with a status (`o10.log`). I cannot reproduce the ERROR; I report what each does now, one by one.
`P0-1 fail 2 · P0-2 fail 6 · P0-4 fail 5 · W11(a) fail 1 · W11(c) fail 1 · F-G fail 1 · U6 pass 0 · F-LIM(a) fail 1/5 · F-F(a) pass 0`

| id | what the oracle waits for / measured now | verdict |
|---|---|---|
| P0-1 | canary (a): the rule name in `P.text()` of Rules after reload; row = null. Canary (b): an event naming dropped requirement "Board": none. | (a) NOT PROVEN: rule rows may sit in a closed `<details>` (U6 opens them first, P0-1 does not; `innerText` skips closed content) → oracle stale for (a). (b) product: no event names the dropped requirement (`named_events: []`) = PRODUCT, not traced further. |
| P0-2 | `get_by_placeholder(/ask/i)` found (`Ask about this board`, `ui/index.html:72`). Measured: after 60 s of silence the page never says "no progress"; stock check has no end message. | PRODUCT: no "no progress" text in the running state (7 gaps, the status line is `Reading the project files · 4 s` with no step k/n). Selector is fine. |
| P0-4 | five non-Altium failures captured. Toast `Stock checked. 31 supplier lookups failed (LCSC: Network error: [Errno 111]…` weight 400, no Details control, gone before 15 s, shows `[Errno 111]`; "URL source 404": no Details, 6 lines, gone after reload. | PRODUCT WRONG: failure messages are toasts or notes without bold title / Details (`first_weight 400`, `details:null`). Not a selector problem. |
| W11(a) | chip regex `^(what is wrong\|review\|check the\|…)` over all visible `button`s: it clicked **"Check the board"**, a Layout/Outputs action button, not a chat chip → ledger.json changed, no answer. Chat chips are now in the Chat drawer (`Chat Ctrl J` button; texts from `ui/js/chat.js:758-790`, e.g. "What is still open?", "Review this sheet"). | ORACLE READS A STALE SELECTOR: matches a page action instead of a chip; chips live in the chat panel (`chat.js CHAT_PROMPTS`, UX 8/10 comments). Product: nothing. |
| W11(c) | end message "Changed in this turn: changed the description; added a requirement; wrote the netlist." Oracle items: description, requirement, **sheet Z31**; missing "sheet Z31". | PRODUCT (minor): the end message says "wrote the netlist", does not name the sheet. |
| F-G | 'New project' not visible in one click with 48 projects. Item sits after the full project list in the switcher menu (`ui/js/shell.js:177-181`: `...PROJECTS.map(...)`, `'sep'`, `New project`). | PRODUCT WRONG at `shell.js:177`: put "New project" above the project list (or keep the list scrollable and the action pinned). Read, not run for the layout; the metric run measured the miss. |
| U6 | pass; rule row says skipped, Rules dot `warn` (`data-nav="rules"` title "1 extra rule skipped (not written to the board)"). | NOT A FAULT HERE; selector `[data-nav="rules"] [class*=via]` matches (probe). |
| F-LIM(a) | 1 of 5 fails: "Make a README for JLC with the order notes": no artifact change and no refusal at the control (ledger item opened). | PRODUCT: that limit ends in a ledger item but no refusal visible at a control. Others pass. |
| F-F(a) | pass: Confirm pins on U4 opened page 6 of `W25Q128JVSIQ.pdf`, which names 8 pins. | NOT A FAULT HERE. |

The old ERRORs may have come from the missing Playwright (FINDINGS O: "34 of them the missing Playwright") or 1366x768 timing in the other
container; I did not run the metrics there. Hard rule kept: nothing was added to the product to make a selector match.

## O9 — NOT DONE
Not started (time and context). Nothing is claimed about the 274 / 49 split.

## Not verified
- The ERROR state itself (not reproduced here, 1 run each, seed 96823812).
- Which commit changed which selector, except where `git show 2dcd691:` shows the text unchanged (Sources) or absent (`ledger-accept`); `git log -S` is not decisive through the merges.
- The `store.py:3797` fix effect on the manufacturing gate (read, not run).
- P0-1(b), P0-2, F-LIM(a) README: the cause is stated at the level of what the page shows, not traced to a server function.
- The oracle's `--controls` red proof; the full suite (no product change).
