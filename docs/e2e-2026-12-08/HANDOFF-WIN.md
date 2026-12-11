# Handoff: from the cloud fix round to the Windows/Altium session (11/12/2026)

Start point: `main` at a4ddcae or later (`git pull` first). The cloud work is all on `main`; CI (portable set) is green (run 48560157719).
This file is the work list for the local session. Tick items here as you go, and commit after each item, so a later session can continue from where you stopped.

## 1. Read first (in this order, nothing else up front)
1. This file.
2. `docs/e2e-2026-12-08/WIN-CHECKS.md`: one line per live check (what to run, what to expect). This is the main work list.
3. `docs/e2e-2026-12-08/FIX-STATUS.md`: state of every FIX-PLAN item (fixed / partial / offline done / win), with notes.
4. `docs/e2e-2026-12-08/FIX-PLAN.md` section 7 (W01-W04) and section 0 (board-specific: never fix these).
Evidence for any item: `docs/e2e-2026-12-08/roles/<role>-S<n>.md`, screenshots in `screens/`.

## 2. What the cloud round did (do not redo)
- Lanes A-F (truth, ledger/gate, sch-lib-bom, placer, router-rules, ux), each with Sonnet fixer, Opus review (up to 2 rounds) and an orchestrator check, merged to main.
- Follow-up: G05/T13 rest (Make anyway never passes unrouted nets on a board without copper; "not routed yet" everywhere), R06 Layout control for plane nets, U02 chat-pane fix, placement warnings as student decisions (G11 part).
- Every Altium-dependent change was written offline with fixtures only. None of it has run against a real Altium. That is what this session is for.

## 3. Owner decisions already made (do not reopen)
- Board-specific items (FIX-PLAN section 0) are not fixed.
- Crystal load caps that do not fit on the IC side: the student decides. The placer does not force it. Each placement warning is a Findings item on Layout with one-click "Accept as designed" (no typed reason) and "Check again" (re-measures from the saved PcbDoc; closes only when measured and fixed; "not checked" never passes).
- Placement gets time: the offline test hang guard is 600 s. Never fail a correct board on speed.
- Low friction: one click, no typed reasons, no new blocking without a one-click way forward, one notice area per screen.
- Zero technical errors: rather "not checked" than a false claim.
- Merging to `main` is allowed. CI is manual: `gh workflow run tests --ref main`, then watch it.

## 4. Work list (in this order)

### 4.1 Live checks of the cloud fixes (W03)
Run every line of `WIN-CHECKS.md` on a fresh board (a new project through S1-S7, or a copy of the Final-E2E-4L-R3 project for S5-S7). For each line write the result at its end: `PASS`, or `FAIL: <what happened>` with a screenshot name. Group them so Altium runs only once per step:
- [ ] Library build: L01 (3D body turned 180 deg), L02 (nameless pins: types, names shown).
- [ ] Schematic: G09 (one ERC finding, one-click accept, rail dot), G10 (no netlist: "Write the netlist").
- [ ] New PcbDoc: P06 (4 layers and 50x50 outline from the Idea, notes shown to the student).
- [ ] Place parts: P01, P02, P03, P05 (HoleSize rule after the holes), G11 (Findings items, Accept as designed, move a part by hand in Altium, then Check again closes it), U05 (Still working pill).
- [ ] Check board before routing: T13 ("not routed yet", 0 JLC-reject).
- [ ] Rules: R03 (0 mil mask expansion: slivers at the fine-pitch connector should drop to 0), R04 (before/after per rule), R06 (diff-pair rule: the Altium property names `MinWidth[L]`, `MaxGap`, `PreferedGap` are UNCONFIRMED. Check them first. If they are wrong, fix `scripts/altium/bridge.py` RULE_PROPS for DiffPairsRouting), plane nets from the Layout control.
- [ ] Route: R01 (pairs on one layer, measured gap and via counts in the note, no power nets paired), R02 (no signals on the plane layer unless stated once).
- [ ] Outputs: G05/G06/G08 (Make anyway in the order note, accepted risks), T14, U12 (Gerber viewer).
- [ ] UI in the real browser: U11 (wheel/zoom, inner layers), U02 (see 4.3).
A FAIL: fix it (generic, test first), or if it is large, add a row to FIX-STATUS.md and go on. Do not stop the whole list for one item.

### 4.2 Windows/Altium-only items (FIX-PLAN section 7)
- [ ] W01 / P07: inner layers named "Mid-Layer 1/2" and empty after placement, stack not GND/PWR, no warning. Diagnose in the PCB setup (.pas or Python), then name the layers and warn when they are empty.
- [ ] W01 / R05: why the extra J1 mask rule had no effect (suspected per-pad manual mask setting). Diagnose first. The fix must be generic: detect per-pad overrides and tell the student.
- [ ] W02: move one part / re-place with priorities from the app (a bridge command in Altium; altium-mcp `move_components` / `set_component_position` show it is possible). When done, a placement Findings item can offer "Move it for me", then re-check through the existing Check again. Closes the rest of G11.
- [ ] W04: JLC DFM viewer and assembly preview (behind the JLC sign-in): by hand, by the owner. Not for the agent.

### 4.3 U02 (chat panel blank / squeezed)
- Found in the cloud: an ancestor of the chat (`.chat`) was scrolled by `focus()` / `scrollIntoView()`. That reproduces S3-27 exactly. Fixed with `overflow: clip`, `focus({preventScroll:true})`, the thread scrolling itself, and a reset listener. Regression test: `tests/test_e2e1208_u02.py`, which runs `tests/e2e_js/*.js` with node Playwright.
- Not proven: S6-19 (the whole pane white, header included). Check it live with the WIN-CHECKS U02 line: a long session, proposal chips that scroll to a card, switching chats, sending during a long answer, 900 px wide. If it still goes white, measure `scrollTop` of every ancestor of `#msgs` at that moment.

### 4.4 Then: a short E2E S3-S7 (end of W03)
On a fresh board, to confirm the flow end to end after the fixes. Use the same roles and protocol as `docs/e2e-2026-12-08/PROTOCOL.md`, but keep it short. Record the result in a new `docs/e2e-<date>/REPORT.md`.

## 5. Open, not for Windows (cloud or later)
- U14 rest: the BOM proposal does not add missing refs by itself, only warns. The owner has not decided. The recommendation is to keep the warning.
- U12 rest: the Gerber viewer has no aperture macros or step-and-repeat, shows one layer at a time, and has no zoom.
- U07: no board size in the New project dialog (the endpoint takes none).
- P06: projects whose layers were set before this round have no `layers_source`, so they show a "default" note. Fix this by setting the layers once in the Idea.
- U03: the agent's own written "Next:" sentence is not tied to the page's next step (the chat context carries it, but the model writes the text).
- A browser E2E on the stages that need no Altium (Idea, BOM) with the real engine would catch UI regressions. It can also run in the cloud.

## 6. Rules for this session
- Fix the system, never one board: no special cases for STM32, USB-C, J1, BOOT0, Final-E2E-4L-R3 or any part or net name.
- Do not touch `tests/acceptance/`, `shared/reference/`, engine model files, or any hidden corpus. No JLC cart or order code paths. No secrets or personal data in commits.
- Tests: targeted tests while working. Windows-only and Altium tests: `python -m pytest -q -m "windows or altium" < NUL`. At the end, one CI run on main.
- After each item: update its line in WIN-CHECKS.md (PASS/FAIL) and its row in FIX-STATUS.md, commit, push.
