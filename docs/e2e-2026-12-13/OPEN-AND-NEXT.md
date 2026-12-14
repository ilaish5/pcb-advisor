# Open confusions after B1-B4, and what to fix next

Read-only analysis of `main` at `8b4c938` (14/12/2026). Source: `student-confusions.md` (C1-C43), checked against the code and the diff `ffcd65e..main`, not only the commit messages.

**Limit of this check:** code reading only. No fix of B1-B4 has had a live run yet, so "fixed" below means "fixed in code, live check owed". C8, C25 and C27 were judged from the fact that B1-B4 changed nothing in their code and from the handoff; I did not trace their code paths.

## 1. Status of all 43

| State | Confusions |
|---|---|
| Fixed in code (live check owed) | C7, C11, C12, C15, C22, C23, C24, C26, C29, C30, C31, C32, C34, C35, C36, C37, C38, C39, C40, C41 |
| Not a problem | C1 |
| **Partly fixed** | C5, C6, C13, C17, C18, C19, C20, C28, C33, C42, C43 |
| **Not fixed** | C2, C3, C4, C8, C9, C10, C14, C16, C21, C25, C27 |

### Partly fixed: what is still missing

| C | What was done | What is still open (evidence) |
|---|---|---|
| C5, C6 | Prompt rules for quantity and for mandatory passives (`runtime/AGENTS.md`, `turn_effects.py` PARTS_TURN_NOTE); `qty_text.py` now reads "A/B", "A+B", "2 LEDs" | A wrong quantity is only a "Check qty" tag on the card (`chat.js` diffHTML): the student still has to see it and click. **Missing parts** (decoupling, load caps, strap resistors) are guarded by prompt text only; no server check compares the BOM with the ICs in it |
| C13 | The swap card says "Known to build" / "Build not known" (`store.propose_bom`, `partlib.build_known`) | A replacement with an unknown build is still proposed; the tag only informs. For package "SMD" the verdict is always "not known" |
| C17 | Skill text: split into sheets yourself, never ask "split?" | Prompt only. Nothing in the server stops a turn that asks instead of drawing |
| C18 | Save is tried twice (`bridge.save_open_sheets`) | After the second miss the student is still told to press Ctrl+S in Altium, and ERC still runs on unsaved files with a warning |
| C19 | First BOM prompt now names BOOT0 / NRST / load caps | Prompt only. The unused-pin decision ("Outputs wait: N pins to decide", `outputs.js:190`) still appears only after drawing |
| C20 | Agent rule: fix it yourself, no chores | Prompt only. A "fix this" turn that answers with only `ledger.track` items is accepted by the server |
| C28 | The chip explains why the warning count changed (`previews.js` n.diff) | The count itself still changes between two identical Place runs; it is explained, not stable |
| C33 | After 90 s without a new net: "improving the last N nets" (`pvStallWords`) | Still no remaining time. "usually X-Y min" exists only when earlier runs are on record |
| C42 | Pins chip lists each part with its own "Confirm pins" button; the header chip opens it (`pins.js`) | The header chip leads to the BOM page from every stage; the chip text still differs per page (see C9) |
| C43 | The DFM button flashes the zip button on Outputs and shows a toast (`outputs.js`) | The button named "Make it on Outputs" still only navigates: two clicks, and the label is not what the click does |

### Not fixed

| C | Evidence on main |
|---|---|
| C2, C3 | Idea page: `ideaTopHTML = notices + questions + draft bar` (`idea.js:263`) are stacked above the list and each appears and disappears; the bulk row (`idea.js:381`) is inside the scrolling list. Every change moves the buttons |
| C4 | Three separate controls remain: "Accept all", "Confirm all guesses", "Save" (`idea.js:269-271, 381`), then Confirm |
| C8 | Row click that opens the side drawer: untouched by B1-B4 |
| C9 | `bom.js:95-97` unchanged: "Pins not checked" on every IC with the reason only in a tooltip |
| C10 | The chat progress is one chip per script ("Searching JLC", `gateway/events.py:127`, `agent.py:536`) plus "Steps (n)" closed by default; no object, no count |
| C14 | `serve.py:580-587` still posts "Open Idea: ... click Still true" as chat text while the student is in another stage; no button, no action in place |
| C16 | `stages.py:180` Next label "Write the netlist" (`go:sch`) vs the page's primary "Ask the agent to write the schematic" (`previews.js:1128`): two names for one action, and the first only navigates |
| C21 | No font change in B1-B4. Numbers in `.m` use `--f-mono` = Atkinson Hyperlegible Mono (`base.css:32, 93`), whose zero is slashed |
| C25, C27 | Placer: the handoff itself lists "a load cap 6.6 mm from its crystal on the real board" as open; the popup still covers the board; a kept hand-moved part keeps its absolute spot while its neighbours move |

## 2. Open confusions by root cause

| # | Root cause (system level) | Confusions | Why the student is confused |
|---|---|---|---|
| R1 | **The agent's correctness rests on prompt text; the server accepts whatever the turn returns** | C5, C6, C13, C17, C19, C20 | The student becomes the reviewer of the agent: 3 chat rounds for a BOM, typing "split", typing a direct request after "fix this" |
| R2 | **A button's label is not what its click does; the real action lives on another page** | C16, C43, C14, C42, C9 | "Write the netlist", "Make it on Outputs", "Open Idea", "N parts' pins to check" all only move the student. C32 was fixed by matching the button's *text* (`PV_NEXT_RUNS` in `previews.js`), which is a patch for two labels, not a rule |
| R3 | **Controls are not in a fixed place and one decision is split over several gates** | C2, C3, C4, C8 | Blocks that appear and vanish above the buttons move them under the cursor; one "I agree" takes three clicks in three places |
| R4 | **A wait does not say what is being done, on what, or how long is left** | C10, C33, C18 | 60-90 s with a script name; a count that stands still; a save that silently did not happen |
| R5 | **The system reports its own rule violations instead of repairing them, and the same input does not give the same answer** | C25, C27, C28 | The tool places a load cap beyond its own 4 mm limit and then raises a finding against itself; pressing Place again changes the numbers |
| R6 | Small legibility items | C21 | Digits misread |

## 3. Top 5 fixes (one fixer session each)

### F1 (R1). A turn contract: the server checks the agent's turn and sends it back once, before the student sees it

Today each agent mistake is answered with one more sentence in the prompt. Replace that with one generic mechanism: a list of small deterministic checks that run on the turn's actions and the state after it. A failed check does not reach the student; the server sends the agent one automatic repair turn with the exact finding. Only a second failure is shown, as a card with one button.

Checks, all generic (no part names):
- **Count**: a card whose quantity disagrees with its own text (already computed: `role_refs.count_warning`, `store.role_findings`).
- **Completeness**: every IC supply pin has a decoupling line, every crystal has two load caps, every strap pin the datasheet record marks has its resistor. The placer already raises this at Place time (warning kind `needs_parts`, `layout.py:2216`); run the same rule at BOM time.
- **Asked to act, only talked**: the student's message was an action request (the "Ask the agent to fix this" and "Draw" buttons send `generated: true` texts) and the turn has no action of that kind, or only `ledger.track`.
- **Swap**: a swap card with `build_known == False` when a candidate with a known build exists.

Files: `scripts/turn_effects.py` (the contract and the repair note), `scripts/serve.py` (`_apply_actions`, one re-run), `scripts/role_refs.py`, `scripts/altium/layout.py` (expose the `needs_parts` rule), new `tests/test_turn_contract.py`.

Why a whole class goes away: any future "the agent should have..." becomes one check function, not a prompt sentence that may be ignored. C5, C6, C17, C19, C20 and C13 are the first six entries.

### F2 (R2). One record for "the next action", and a test that a label always does what it says

`stages.py` already returns `next_ = {label, act: "go:<page>"}`. Add a third field `run` (an action id such as `sch-ask-draw`, `altium-step:route`, `jlc-order-zip`). Then:
- The Next button on the previous page and the primary button on the target page are rendered from the same record, so they have the same words (C16).
- A click on Next navigates and then runs `run`. This replaces `PV_NEXT_RUNS` and its match on button text.
- "Make it on Outputs" becomes "Download for JLC (zip)" and runs `jlc-order-zip` from the DFM page (C43).
- A gate that belongs to another stage carries its action to where the student is: the "re-check" note in the chat gets "Still true" / "Open Idea" buttons through the existing `chat.ask` mechanism (C14); the pins chip opens the confirm dialog on the current page instead of sending the student to BOM (C42, C9).

Files: `scripts/stages.py`, `ui/js/shell.js` (stage-next, nowChip), `ui/js/views/previews.js`, `ui/js/views/checks.js`, `ui/js/views/pins.js`, `scripts/serve.py` (`_say_idea_recheck`).

The test is the real fix: one test walks every stage state, and fails when a button whose label is a verb other than "Open ..." has no `run`. A navigation-only button with an action name cannot be merged again.

### F3 (R3). One fixed action dock per page, and one click for one decision

A single slot with a reserved height at the bottom of the centre pane (same place on every page). It holds the page's bulk buttons and its draft state. Content above it may grow, shrink or vanish; the dock never moves.
- Idea: "Accept all", "Confirm all guesses" and "Save" become one primary button "Accept all and save" (the guesses stay marked as guesses; today's panel already says "They do not stop you"); the three old buttons stay in a small menu. This is C4 in one click and C2, C3 by construction.
- BOM proposals: the sticky row added in B3 moves into the dock, so the page has one rule instead of a sticky special case.
- The drawer opens only from the reference cell or a chevron, not from the whole row (C8).

Files: `ui/js/views/idea.js` (`draftBarHTML`, `ideaTopHTML`, the bulk row), `ui/js/views/bom.js` (`bomPendingBox`, the row click), `ui/js/shell.js` (a `dock()` helper next to `noticeArea`), `ui/styles/base.css`, `ui/styles/idea.css`.

Why a class: the question "where is the button now" is answered once for every page, also for pages added later. An e2e_js test can assert that the dock's position is the same before and after a notice appears.

### F4 (R4). One progress line format for every wait: what, on what, how far, how long

Every long operation (agent turn, Altium step, save) fills the same four fields: `what` (verb), `on` (the object, safe words only), `done/total`, `usual_s`.
- Agent turn: `events.human` already maps a script to words; add the object from the command's own argument through a whitelist ("Searching JLC for 100 nF 0402, part 4 of 12"). The count comes from the BOM lines the turn was asked about.
- `usual_s` for agent turns: keep the durations of past turns per kind (first BOM, stock check, draw), the same way step runs already show "usually 12-17 min".
- Router: show "usually ... left" from the history plus the existing stall words; never a bare count.
- Save: when the second save misses, the app shows one button "Save in Altium and check again" (the pattern `altium-save-board` already has for the board) instead of telling the student to press Ctrl+S (C18).

Files: `scripts/gateway/events.py`, `scripts/agent.py` (~line 536), `ui/js/chat.js` (~line 1191), `ui/js/views/previews.js` (`pvRunWords`, `pvSaveOffer`), `scripts/serve.py` (turn durations in the run log).

Why a class: a new long operation cannot show a bare timer, because the renderer has only this one format, and a test rejects a progress event without `what` and `on`.

### F5 (R5). Place repairs what its own checks find, and the same board gives the same answer

After the placement and before the answer, run the placer's own findings as a work list. For each proximity finding (a group member beyond its limit) try a local repair: move the member to the nearest free slot inside the limit, or swap it with a neighbour that has no limit of its own; keep it only if no other finding gets worse. A finding that survives says why in the student's terms ("no free place within 4 mm of Y1: the area is full; a larger board or a smaller package frees one") with the one button that helps.
- Determinism: sort every candidate list by a stable key and fix the seed, then record a hash of the input (netlist, outline, hand-moved parts). The same hash must give the same positions and the same warning count; a test places twice and compares (C28).
- A hand-moved part that is kept becomes the anchor of its group: its group members are placed relative to it, not to the block (C27).
- The result popup becomes a chip in the notice area, so the board stays visible (second half of C25).

Files: `scripts/altium/layout.py` (repair pass after the final positions, near `decap_role_findings`), `scripts/checks/board.py` (same rule), `ui/js/views/previews.js` (result chip), a new offline test on the stored project data, as brief `docs/handoff-1213-briefs/2-placer-real-data.txt` asks.

Why a class: every present and future distance rule is repaired by the same loop, so "the tool breaks its own rule" cannot be a finding type any more. This one is the largest of the five; if it is too big for one session, cut it to the repair pass and the determinism test, and leave the anchor rule.

## 4. Suggested order

1. F2 and F3 (pure UI plus `stages.py`, no Altium, fit cloud sessions; both touch `previews.js` or `shell.js`, so run them one after the other).
2. F1 (server only).
3. F4.
4. F5 (touches `layout.py`: never beside another placer task).
5. C21 as a one-line change inside any UI batch: counts in `--f-ui` with `tabular-nums`, or a mono font without the slashed zero.
6. Then one live round for B1-B4 and F1-F5 together.
