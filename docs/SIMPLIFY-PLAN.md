# SIMPLIFY-PLAN: ranked candidates to remove or unify (read-only survey, 2026-12-12)

Surveyed ui/js (shell, core, kit, chat, views/*) and scripts/serve.py, stages.py, ledger.py, doctor.py with `git grep`, focused reads and `git log`, against the final student E2E (C2-C24, C34-C37; batches M, N, P) and the verdict (worst: routing dead ends, Sign In, outputs/DFM).
Method: for each confusion, find the *structure* that let it happen (two producers of one fact, two places for one action), rank by confusion removed per line of risk. No new features.
Not covered: routing confusions C25-C33 are not in this repo and the router/placer/bridge route code belongs to batch O; nothing below touches it.

## Candidates (rank order)

### 1. One next step: the header renders `now[0]`, nothing else computes "next"
- **Remove/unify:** the browser's own next-step logic: `shell.js:nextStepRaw` special cases (empty BOM, library open, no sheets), the `nextStepOf` relabel patch, `bomNextBtn`, `pageNextBtn`, `firstStepEnsure` (injects a second filled button), `previews.js:vhNext` (hides Next when the injected one shows), `idea.js` `.idea-nextstep` line, and the next-step fallback in `chat.js:chatSuggestionItems`. The header shows `now[0]` as one button (label `what`, target `page`, disabled with `why` when it blocks); the stage cases move into `stages.py:derive_now`/the stage `next_` where most of them already exist.
- **Evidence:** C11/C15 (BOM end state), C17 (Next beside Building), C24 (red "Apply the rules" beside an enabled "Next: Layout"), C37 (DFM top line). N2, N9, M7 each patched one of these producers; 16 commits on main mention "next step / Next:". Today up to five renderings of one fact: `nowHeaderHTML`, `stageNextBtn`, `kitWhyNote`, `firstStepEnsure`, chat chip.
- **Files:** ui/js/shell.js, kit.js (`viewHeader`), views/previews.js, idea.js, checks.js, outputs.js, rules.js, chat.js; scripts/stages.py.
- **Risk:** med: every page header changes; many UI tests assert button labels. Server logic is already the source, so behaviour mostly moves, not changes.
- **Test:** for a matrix of stage states (fixture models), every page's header has exactly one `.vh-next` button whose label and target equal `S.now[0]`; `git grep nextStepRaw\|firstStepEnsure\|vhNext` is empty.
- **Altium live check:** no.

### 2. One Altium availability state, said in one place
- **Remove/unify:** three Sign In "say" paths in serve.py (`_run_gate` for button runs, the chat agent's `_RunGate` at the apply path, the library build's `_RunGate`) plus the client's gate line (`shell.js:altiumGateApply`), the text-regex classification of failures (`altiumFailPlain`/`ALTIUM_FAIL_DOWN`) and three pollers (`altiumPollSync` 4 s, `pvPoll` 1.5 s, `open-altium` 3 s). One server record (bridge reach + the active run's wait) is read by all; the page shows it in one slot: the run line if a run is live, else the line beside the first gated button. Chat rows reference it instead of re-deriving it from error text.
- **Evidence:** C5, C16, C19; Sign In has been patched in batches G, H, I, J, K, L, N (`git log --oneline | grep -i "sign in"`: 12+ commits), each fixing one producer drifting from another (N1 = clear lag, N4 = two messages).
- **Files:** scripts/serve.py (run gate, `/api/altium/reach`, step-status), ui/js/shell.js, views/previews.js, chat.js, views/bom.js (library live line).
- **Risk:** high: live Altium timing; the wait/Stop semantics of K/J must survive. Do it as a pure refactor behind the existing chatty-log mock tests first.
- **Test:** with the chatty-log mock: appear/clear within one tick in all three contexts (button run, chat apply, library build); exactly one element with the Sign In sentence on the page at any time.
- **Altium live check:** yes.

### 3. Action results land in the page's notice area, not a 3.6 s toast
- **Remove/unify:** success `toast()` calls (~130 call sites; `core.js:toast` hides success after 3600 ms) become one "last result" chip of the page's `kit.js:noticeArea` (replaced by the next result, kept across redraws). `toast` stays only for failures (Details/Copy) and for results of a page the student has left.
- **Evidence:** C10 (Check stock silent), C14 (Find a part did nothing visible), C35 (Download: "no message"); M2/M3/P1 each added a page-specific message. Two mechanisms for one job today.
- **Files:** ui/js/core.js (`toast`), kit.js (`noticeArea`), callers in views/*.js (mechanical).
- **Risk:** low-med: mostly mechanical; do it inside `toast()` (route a success to the current page's area) so call sites need not change in one go.
- **Test:** Playwright: Check stock, Find a part, Download, Export each leave a visible chip in `.pv-status` after 5 s; no success `#toast` remains.
- **Altium live check:** no.

### 4. Counts come from the server only (drop the browser fallbacks)
- **Remove:** `shell.js:sheetCounts` fallback computation (keep reading `S.stage_sheets`), `idea.js:ideaOpenCount` fallback to `ideaBulkCounts`, `checks.js:dfmTotals`/`dfmUnverifiedCount` if the server sends them; `bom.js:bomCountNote` reads `S.totals`. `kit.js:lineCountText` stays as the formatter only.
- **Evidence:** C8 (22 / 28 in 22 / 9 lines 15 parts); M5 unified BOM counts but the "server says, else browser counts" pattern remains elsewhere and can drift the same way.
- **Files:** ui/js/shell.js, views/idea.js, views/bom.js, views/checks.js; scripts/stages.py (send any missing count).
- **Risk:** low: fallbacks only run when the state lacks a field.
- **Test:** a state fixture without the server count renders "—"/nothing, never a browser-made number; a grep test that the named fallbacks are gone.
- **Altium live check:** no.

### 5. On its own page, the Now item is said once
- **Remove:** `shell.js:nowTopChip` (used at `previews.js:648`) and `nowChip(...)` duplicates where the header already says the same item on the same page; keep a chip only where it carries its own panel/actions (BOM proposals, pins) and then drop the header text for that page.
- **Evidence:** C11/C24 (header and body disagreed or repeated); `noticeArea` already de-duplicates by `fact`, but not against the header.
- **Files:** ui/js/shell.js, views/previews.js, views/idea.js.
- **Risk:** low.
- **Test:** on every stage page, the text of `S.now[0].what` occurs at most once in the main column.
- **Altium live check:** no.

### 6. The Gerber zip is made in one place (Outputs); DFM only shows its state
- **Remove:** DFM step 1's own maker (`checks.js:dfmMakeZip`, act `dfm-zip`, `dfmZipBody` buttons); Outputs `gen-gerber-zip` stops borrowing `dfmMakeZip` from checks.js. DFM shows "Gerber zip: made <time>" (done) or a link to Outputs.
- **Evidence:** C34/C36/C37 (DFM showed a made zip as to-do; "Make anyway" meant two things in two places). Three entry points call `/api/jlc/gerber-zip` (outputs Export menu, outputs remake via `outRunExporter`, DFM step).
- **Files:** ui/js/views/checks.js, views/outputs.js.
- **Risk:** low-med: cross-view state (`dfmZip`) is read by Outputs today.
- **Test:** `git grep "/api/jlc/gerber-zip"` POST appears in outputs.js only; DFM fixture with a zip shows the step as done.
- **Altium live check:** no.

### 7. One download path for every file row
- **Unify:** exports rows (`outputs.js:outRow`, `/api/export/<name>`) and Altium-folder rows (`outAltFileRows`, `/api/altium/outputs/file?...&download=1`) use one route shape and one `serve._disposition("attachment", ...)` call; one `<a download>` helper.
- **Evidence:** C35 (no file in Chrome). Two mechanisms, two header paths (serve.py ~4428 vs ~4533). Weak-moderate: P1 may already have fixed the symptom; the duplication remains.
- **Files:** ui/js/views/outputs.js, scripts/serve.py.
- **Risk:** low.
- **Test:** headers test on both routes (attachment, filename, filename*); Playwright `waitForEvent('download')` on one row of each kind.
- **Altium live check:** no.

### 8. Findings: one surface per page, never a second dock
- **Unify:** `ledger.js:ledgerAppendCard` appends a folded Findings dock to every page (inside the drawing frame or under the BOM table) next to the page's notice area. Make it one chip of `noticeArea` ("N findings open") that opens the list in the chip panel; drop the auto dock.
- **Evidence:** C12 (manual "mark as done" findings), C13 (findings panel over the BOM table); two notice surfaces on every page. Moderate.
- **Files:** ui/js/views/ledger.js, shell.js (`renderItem`), kit.js.
- **Risk:** med: ledger UI tests and pages with drawings (`.pv`).
- **Test:** each page has zero `[data-ledger-auto]`; the chip count equals `S.ledger.counts.open`; nothing overlaps `.bom-view` table (bounding boxes).
- **Altium live check:** no.

### 9. DFM page: the step list is the page, not a toggle
- **Remove:** the `dfm-guide` toggle and "How to check at JLC" menu item (`checks.js:dfmGuide`, `dfmHeader` More menu); always show the one step list with done/to-do/"on the JLC website" states (P3 rules). Drop `outputs.js` lineage label "No record" (P2) in favour of no tag.
- **Evidence:** C37; the same steps exist as an empty-page guide and as a hidden guide above findings.
- **Files:** ui/js/views/checks.js, views/outputs.js.
- **Risk:** low.
- **Test:** DFM fixtures (no report / report / unfinished board) render one `.dfm-step` list; no `data-act="dfm-guide"`.
- **Altium live check:** no.

### 10. Settings: what a student needs first, the rest folded
- **Unify:** fold Engine, Model, Approvals, Memory (with Rewrite), Skills list, Output folder and Install into one "Advanced" details (`pages.js:settingsBody`, `setAgentHTML`, `setAltiumHTML` already folds two fields); visible: Theme, Language, name, linked Altium project.
- **Evidence:** weak: no C-number names Settings; it is the "settings a student never needs" survey item. Do last or skip.
- **Files:** ui/js/views/pages.js.
- **Risk:** low.
- **Test:** Settings renders the four visible rows; every former field still reachable inside `details.adv`.
- **Altium live check:** no.

## Not recommended (looks duplicated, keep)
- `kit.js:banner` vs `noticeArea`: banner is the primitive for panels and failures (`errorLine`); the notice area is the per-page row. Different jobs.
- Failure `toast` with Details/Copy: a failure must persist and carry raw text; only successes move (candidate 3).
- `chat.js:propCounts` vs `stages.proposed_counts`: the chat card counts one turn's group, a subset; same rule, different set.
- `kit.js:lineCountText` vs `stages.count_words`: same words on both sides for locally scoped counts; keep both, they are tested together.
- BOM page Export menu and Outputs Export menu: one renderer (`bom.js:exportBomItems`), placed where the student meets it.
- `doctor.py` vs `/api/altium/reach`: install-time readiness vs runtime reach; different questions.
- `ledger.py` lifecycle vs `stages.py` state: stages read the ledger (`_erc_all_accepted`); no second source.
- stage `next_` on the server: it is the input to `derive_now` (candidate 1 keeps it, removes only the client copies).
