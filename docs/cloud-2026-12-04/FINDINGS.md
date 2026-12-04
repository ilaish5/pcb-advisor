# Findings register - cloud round 2026-12-04

Base: `9e1cf0b` (main `18b82a1` + merge of `claude/ux-fixes-1129`). Machine: Linux, no Altium.
Status column: `verified` = the orchestrator reproduced it; `reported` = a research sub-session reported it with evidence,
not yet reproduced by the orchestrator. Research still running when this was written: acceptance oracle, browser walk, server audit.

## R - pre-merge review of the UX branch (Opus). Verdict: merge after fixes R1-R6, R10.
| id | sev | what | where | status |
|---|---|---|---|---|
| R1 | BLOCKER | `idea.js` does not parse (literal newline inside `.join('...')`), the Idea page is dead | ui/js/views/idea.js:777 | verified (`node --check`) |
| R2 | WRONG | literal backspace byte where `\b` was meant: an agent note "assumed" never sets the flag | scripts/constraints.py:813 | verified (byte present) |
| R3 | WRONG | board size only the agent's description states reads "from the idea text" | scripts/store.py:2378, 2656-2659 | reported |
| R4 | WRONG | grouped chat chips count an "unchanged" no-op or a removal as "proposed" | ui/js/chat.js:474-481 | reported |
| R5 | FRICTION | Accept all / Dismiss all count items they cannot act on (unverified, constraints, student holes) | ui/js/views/idea.js:132-134, 330; store.py:2332 | reported |
| R6 | WRONG | cite chip says "quote not found" for a missing or unreadable file | ui/js/core.js:157-165; scripts/background.py `_check_one` | reported |
| R7 | FRICTION | the one stock check after approval can repeat for the whole BOM or miss the new line | ui/js/views/bom.js:468-482; scripts/skills/check_availability.py:200 | reported |
| R8 | WRONG | a scanned PDF with a text cover page is still rated "good" | scripts/sources.py:295-306 | reported |
| R9 | FRICTION | Open-in-Altium button can stay grey after a project is linked (cache not refreshed) | ui/js/shell.js:171, 219; chat.js:1056; pages.js:26 | reported, not seen in a browser |
| R10 | test | two node tests fail: the harness cuts single functions and misses new helpers; product is right | tests/test_ux9_skipped_pin_checks.py:42; tests/test_wave4_verify_fixes.py:113 | reported (reviewer's fixed copies pass 14/14) |
| R11 | test | several UX fixes rest only on source-grep tests (UX 1, 3, 8, 9, 10, 12, 13) | tests/test_ux*.py | reported |
Also failing because of R1: `tests/test_e2e_minor_defects_2026_11_24.py::test_every_ui_script_still_parses`.
Harmless twin of R2: literal form feed at scripts/sources.py:259.

## B - open findings from the E2E reports (27/11, 29/11), checked against current code
| id | sev | what | where | status |
|---|---|---|---|---|
| B1 | WRONG | a part swap marks unrelated requirements Unverified and blames the swap | scripts/idea_cites.py:124-131; store.py:1485, 1579, 2003 | reported (ran `_unverify`) |
| B2 | WRONG | real quote marked "not found" when the agent cited the printed page number | scripts/background.py:240-247 | reported |
| B3 | WRONG | Approve/Reject selected stay dead after ticking a card (aria-disabled never cleared) | ui/js/chat.js:289; ui/js/kit.js:75-78, 235-240 | reported |
| B4 | WRONG | card checks run once at propose time; "not checked" stays after the datasheet arrives | scripts/part_checks.py:274; store.py ~790; chat.js:197 | reported |
| B5 | WRONG | a card whose reason states numbers with no source looks like a sourced one | ui/js/kit.js:179-186; chat.js ~255 | reported |
| B6 | WRONG | agent wording: shares not computed, "covers every block", "none exists", unexplained substitute, wrong card count | runtime/AGENTS.md; runtime/skills/parts-and-stock/SKILL.md; scripts/skills/compare_prices.py | reported |
| B7 | WRONG | no rule to cover decoupling for every IC at Idea/BOM stage | runtime/skills/idea-and-requirements, parts-and-stock | reported |
| B8 | WRONG | DFU claim omits the F4 boot condition (BOOT1/PB2 = 0) | runtime/skills/idea-and-requirements/references/mcu-bootloaders.json | reported, datasheet not re-opened |
| B9 | FRICTION | a ref move that needs an order is refused only at the click | scripts/store.py propose_bom ~735-770 | reported (reproduced by the researcher) |
| B10 | FRICTION | a newer edit card for the same line leaves the older card pending | scripts/store.py:703-711 | reported (reproduced by the researcher) |
| B11 | FRICTION | one change split across cards; a ref can end on no line | scripts/store.py `_apply_bom_delete` ~863 | reported |
| B12 | FRICTION | "Out of date ... no longer in the BOM" names no replacement, has no action | ui/js/views/idea.js:167, 281; scripts/idea_stale.py:125 | reported |
| B13 | FRICTION | red "Missing" on every approved line before the library is built | ui/js/views/bom.js:72 | reported |
| B14 | FRICTION | empty BOM after the idea is confirmed has no action | ui/js/views/bom.js:274 | reported |
| B15 | FRICTION | unreadable datasheets have no per-row mark; found PDF link not stored on the line | scripts/skills/verify_part.py:132; bom.js `bomStatus` | reported |
| B16 | FRICTION | agent tells the student to reject a card the server already replaced | runtime/AGENTS.md | reported |
Not reproduced (needs a browser): C49/C50 draft count and keys going to the diagram (ui/diagram.js:2560).

## A - Altium side that can be closed here (no live Altium)
| id | what | where | status |
|---|---|---|---|
| A1 | routing-angle audit: two tracks + an arc at one point reported as a sharp corner | scripts/checks/routing.py ~173-181 | reported |
| A2 | damaged Tracks6/Arcs6 read is silent, audit says read with 0 segments | scripts/altium/pcbdoc.py:460-517, 31-40 | reported |
| A3 | `verify_layout` skips the designator check silently when Texts6 is not read. The fix must be a notice, not a problem (a problem restores the backup: a false failure) | scripts/altium/layout.py:2289; bridge.py:2941 | reported |
| A4 | typed stack read not wired to `ensure_stack` (Python wiring only; live proof is L1) | scripts/altium/bridge.py:2497 | reported |
| A5 | dead DelphiScript `StackLayerProps` with 6 inline try/except | AdvisorBridge.pas:2897-2925 | reported |
| A6 | 20 ambiguous-silkscreen notices on rules-board: probably true, not judged | - | open question, default: leave |
| A8 | J3 vertical header treated as an edge connector; USB pair, plane carrying signals; C10/C11 on two BOM lines | scripts/altium/layout.py:397; pair.py; order note | unverified in current code |
New offline safety nets, each tied to a past live failure:
D1 lint: unit-level class var tested against nil (830774c). D2 lint: try/except budget (ARCHITECTURE.md:143).
D3 lint: typed-only properties (CopperThickness). D4 golden tests on the frozen 27/11 project (public release, 235 MB,
fetched outside the repo, test skipped when absent). D5 dialog-text corpus (needs one live capture).

## L - must be confirmed live on Windows + Altium (seed of the owner's checklist)
| id | check | expected | minutes |
|---|---|---|---|
| L1 | `bridge.stack_altium_check(<prj>, <pcb>)` on a copy of a board `ensure_stack` wrote | `[]`, no error box | 3 |
| L2 | `pytest -m "windows or altium"` with `PCB_ADVISOR_ALTIUM=1` | 2 tests pass | 1 |
| L3 | cold-start Altium once, read the run log | "answered No" line for the update offer | 2 |
| L4 | E2E S3-S8 per docs/HANDOFF-2026-11-29.md section 3 | - | the run itself |
| L5 | CPL rotations vs JLC 3D preview (U1, J1, J2, U5, Y1); Gerber accepted by JLC | - | JLC page |
| L6 | Open-in-Altium button (UX 8): opens the linked .PrjPcb (`os.startfile`, Windows only) | project opens | 1 |
Not advanceable here: the 19 oracle Altium metrics (need an oracle change: owner approval and a new tag).
Caveat: bridge items 20, 21, 22, 24 are defined only in `local/mcp-vs-bridge-2026-11-28.md` (not in the repo); the
researcher read them from their names. Advice from the research: drop 20 and 21 (offline equivalents exist).

## T - baseline suite on `9e1cf0b` (Linux, `-m "not windows and not altium"`, 940 s)
5718 tests, 6 failed, 20 skipped, 0 errors. The 29/11 handoff named two failing tests on the UX branch; there are six.
| id | test | cause | status |
|---|---|---|---|
| T1 | test_e2e_minor_defects_2026_11_24::test_every_ui_script_still_parses | R1 (idea.js does not parse) | verified |
| T2 | test_ux9_skipped_pin_checks::test_ui_skip_mark_is_neutral_... | harness cuts `toolsHTML` without `chatToolsFailLine` (R10) | verified from the failure text |
| T3 | test_chat_experience::test_tool_steps_are_one_closed_disclosure_even_for_one_step | same harness cut as T2 | verified from the failure text |
| T4 | test_wave4_verify_fixes::test_every_stage_page_header_has_a_next_button | harness cuts `stageNextBtn` without `bomNextBtn` (R10) | verified from the failure text |
| T5 | test_ui_e2e_2026_11_25::test_u2_u8_u11_wiring | counts the source string `chatActChip(a, 'ok', a)` == 2, now 0 (UX 2 chip grouping) | cause not judged: intended change or lost call site |
| T6 | test_w2_round2::test_no_marks_no_correction_and_the_idea_page_lists_the_diagram_marks | `draftBarHTML() + diagStaleHTML()` appears once, expected twice (first render and poll redraw) | cause not judged: may be a real regression (diagram-stale line lost on redraw) |
Rule for T5 and T6: decide from git history whether the product change was intended; never weaken an assertion to pass.

## Scope (owner, 4/12 evening)
Target of this round: the browser UI, the user experience and the server at finished-product level: accurate, simple to
use, not confusing. Direct work against Altium is closed later on the Windows machine. So from the Altium side this round
takes only items that close fully here (group A, safety nets D1-D4) and delivers the checklist (group L). Items that can
be written here but need a live proof (stack-read wiring live check, typed BoundingRectangle, bridge items 20-24) are not
written now: they go on the checklist as Windows work.

## W - first real-browser walk (Chromium 1440x900 and 1024x700, commit `9e1cf0b`, no AI engine, no Altium)
Everything below W1 was seen with `idea.js` line 777 patched inside the browser only (a Playwright route); the repo was not
edited. Screenshots are in the session scratchpad (59 files), which is not durable: a fixer re-takes its own.
| id | sev | what | evidence named by the researcher | status |
|---|---|---|---|---|
| W1 | BLOCKER | = R1, seen in the browser: "Could not load the project: ideaHTML is not defined" | lc-idea.png | verified (R1) |
| W2 | FRICTION | Idea requirement list ends up about 220 px high with no visible scrollbar: rows and Accept/Dismiss buttons hidden; header says "4 requirements", 3 show. Cause not found: the researcher guessed a max-height, but `ui/styles/idea.css:14` has none (`flex:0 1 auto; min-height:0; overflow-y:auto`), so the flex parent shrinks the list | `.req-scroll` clientHeight 220, scrollHeight 265 | symptom reported, cause open |
| W3 | FRICTION | primary button points at an action that cannot work: BOM shows "Confirm the idea" on an empty project and when 2 parts wait for approval | em-bom.png, u1-bom.png | reported |
| W4 | FRICTION | "Check qty" warning (UX 12) clipped in the chat proposal card ("Chec", "two jo"), no scroll cue | u1-bom3.png | reported |
| W5 | COSMETIC | "Next:" line, draft bar and question box sit outside the page padding | u1-idea.png | reported |
| W6 | COSMETIC | first-open project is called "demo" and is empty | bare1.png | reported |
| W7 | COSMETIC | BOM header shows "Build library" and "Next: Build library" side by side | u1-bom2.png | reported |
| W8 | COSMETIC | a question with no answer choices has no input and is not counted in "Send N answers" | text dump | reported |
| W9 | - | about 1 in 3 fresh browser starts froze during the test | none | unverified: the researcher blames its own harness and claims no app bug |
Checked and fine: no console errors or failed requests on any page (apart from W1), no horizontal overflow, every
icon-only button has a title or aria-label, Escape closes the palette and the project menu, the 1024 px layout holds.
UX items seen working in the browser: 1, 4, 5, 6, 7 (Idea part), 8 (unlinked state), 10 (partly), 11, 12, 14; UX 3 works
only with W1 patched. NOT checked in a browser: UX 9 and 13 (need an Altium step), UX 15 (no browser surface), UX 2 long
answer, UX 10 chip hiding, UX 8 linked state. Stock results stayed "Not checked" in the test; the cause was not confirmed.

## S - server reliability audit by experiment (commit `9e1cf0b`, fake engine)
`verified` here means the orchestrator re-ran the core of the claim; the server-level effect (dropped socket, frozen
server) is the researcher's observation unless said otherwise.
| id | sev | what | where | status |
|---|---|---|---|---|
| S1 | BLOCKER | a jsonl line cut inside a multi-byte character (a crash during an append, the usual case for Hebrew) raises UnicodeDecodeError; the researcher saw `/api/state` and `/api/projects` drop the connection with no response. Same for `\xff\xfe` in idea.json, project.json, chats/index.json | scripts/store.py:158 `read_jsonl`; project.py:139; session.py ~90 | function level verified (`read_jsonl` raises; an ASCII torn tail is tolerated); dropped socket reported |
| S2 | BLOCKER | a damaged project.json is overwritten by the next write: the Altium link, board size and notes are lost and an `"error"` key is saved into the file | scripts/project.py:140 `load_meta`, :208 `touch`, :200-204 `save_meta` | reported |
| S3 | WRONG | project.json and other state files are written non-atomically; 6 threads x 30 load/save cycles kept 5 of 180 keys and left an unparsable file | project.py:204, :74; store.py:480, 1882, 1892, 3495, 3774, 4120, 2701, 2720; session.py:100; workspace.py:103 | plain `write_text` in `save_meta` verified by reading; the lost-update run reported. `store._atomic_write_json` (store.py:2032) exists and is used for idea.json only |
| S4 | WRONG | an agent reply in the past tense ("I drew the schematic", "the board is routed and DRC is clean") with `applied: []` is stored and shown with no correction; only zero-count phrases are caught | scripts/turn_truth.py; ui/js/chat.js `chatUncheckedClaim` | reported. Fix risk: false positives on narrative text |
| S5 | WRONG | the run log's secret-scrubbing regex is quadratic on long word strings and runs before the length cut; a pasted long text freezes the server | scripts/runlog.py:28-31, :55-56 | regex verified: 0.09 s at 2k chars, 0.54 s at 5k, 2.23 s at 10k (4x per doubling); the frozen server reported |
| S6 | FRICTION | a GET with an unknown `?project=` creates a real project folder (typo, old tab). Traversal itself is contained | scripts/serve.py:3553 | reported |
| S7 | FRICTION | a chat turn lost to a server kill leaves no "interrupted" note and no Retry; the engine child process survives | scripts/ops.py; model.py:278 | reported |
Checked and fine: binds 127.0.0.1 only; cross-origin POST and a foreign Host header get 403; path traversal on /ui, /api/source
and /api/altium/file refused; bad JSON and wrong types get a clear 400; 320 concurrent 60 KB appends to a jsonl stayed intact.
NOT covered by the audit: numbers and units built in the server (prices, quantities, totals), and the routes chat, projects/new,
projects/delete, bom/import, bom/propose, parts/check, order/check.
Note: one audit turn reached the real `claude` engine before the fake was configured (one short turn).

## O - acceptance oracle on this machine (commit `9e1cf0b`, `--no-altium`, visible corpora only, the oracle's own fake engine)
The oracle runs here, live browser metrics included. Setup it needs: `git fetch origin --tags` (a fresh cloud clone has no
tags; `acceptance-v1` .. `v1.3` exist on the remote, so the gate's "base 'acceptance-v1' does not exist" was this machine,
not a missing tag), the fixture (`python -I tests/acceptance/fetch_fixture.py`, worked through the proxy), and Python
`playwright` (not in `.venv`; the preinstalled Chromium is used, never run `playwright install`).
Commands that worked (cwd = repo root, `python -u`, a full run takes more than 10 minutes):
`python -I tests/acceptance/live/server.py up --commit <sha>` then
`python -I tests/acceptance/run.py --live <url> --live-project Final-E2E-4L --live-commit <sha> --no-altium --out <dir>`.
Full run without Playwright: 83 metrics, 3 pass, 43 fail, 2 not run, 35 error (34 of them the missing Playwright).
Many fails are expected: artifact metrics read the frozen 27/11 project and can pass only on a new E2E run.
| id | sev | what | where | status |
|---|---|---|---|---|
| O1 | BLOCKER | `/api/state` crashes on a project whose turn log holds a check that checked nothing: `KeyError: 'script'`. The page never renders | scripts/model.py:104 reads `c["script"]`; scripts/agent.py:449 builds the skip chip without it | code path verified by reading. Introduced by UX 9 (`33bb03b`): `origin/main` has no skip chip, so main is not affected. The crash itself (12 tracebacks on the 27/11 project) reported |
| O2 | WRONG | Rules page shows "Unknown (inspect in Altium)" for DRC violations the oracle can classify. F-C(c) measured 2, expected 0 | not traced | fail reported (run 3), cause open |
| O3 | WRONG | agent advice contradicts the system's own via-in-pad rule. F-C(d) | frozen 27/11 chat | passes only on a new E2E run |
| O4 | FRICTION | 11 of 184 enabled controls do nothing on click ("Side by side", "Check stock", "Alternatives for U1..U5"). F-C(e) | ui/js handlers | reported; some may be dead only because the network refused JLC here (proxy 403) |
| O5 | FRICTION | Outputs files table starts below a 768 px viewport; no full export folder path shown. F-I(f) | not traced | fail reported, cause open |
| O6 | WRONG | page counts disagree with the artifacts or are absent: requirements 21 vs none, nets 40 vs none, BOM unverified 9 vs 1, Sources 23 vs none. F-B | not traced | fail reported, cause open |
| O7 | FRICTION | J1 and J2 show 2 extra thru-hole pads as "(unnamed thru_hole)". F-F(b) | not traced | may be fixture data |
| O8 | WRONG | accepted items with an empty reason in the manifest; DRC findings have no "Accept with reason" control. U5(ui) | not traced | fail reported, cause open |
| O9 | - | 274 green statuses without an evidence record, 49 agent claims without evidence. P0-3 | mostly the frozen chat | live part not separated |
| O10 | - | P0-1, P0-2, P0-4, W11(a), W11(c), F-G, U6, F-LIM(a), F-F(a) end in ERROR on selectors that match nothing or time out at 1366x768 | - | not judged: the product may be wrong, or the UX 1-15 changes made the frozen oracle's selectors stale |
Detectors scoring 0 on canaries (W3 0/10, W22 0/5, W6, W13 2/4, W37 0/3): the researcher calls them product-side but did not read the code.
Unconfirmed: gate A2 and A9 (only the tail of the gate output was read).

## Incident during the research (4/12, 15:23-15:55 UTC)
The oracle sub-session stopped its servers with `pkill -f "pcb.py serve"`, a pattern kill over the whole container. It
reported that this also killed `pcb.py serve` processes it had not started, and that it did not check whose. In that
window the server audit (port 8951) and the browser walk (port 8941) were running their own servers in the same container.
How many times it ran and what it interrupted is not known. Nothing is running now and no repo file was touched.
What this puts in doubt: server-level observations made in that window and not re-run since: S2, the lost-update run of S3,
S6, S7, and W9 (browser starts that froze). Not in doubt: R1, R2, S1 and S5 cores (re-run by the orchestrator afterwards),
O1 (read from the code).
Rules from this: a fixer reproduces a finding itself before fixing it; a process is stopped by the PID of what you started,
never by a name pattern; work that runs a server gets its own cloud session, not a shared container.

## O-traced - what stream 7 found for the open oracle failures (report: `reports/s7-oracle-trace.md`, run on `d725c3a`)
Verdicts are the research session's; the orchestrator read the report and did not re-run the oracle. "Oracle only" items need an oracle change (owner approval, new tag) and are not product work.
| id | verdict | product work |
|---|---|---|
| O2 | not a fault here: the text "Unknown (inspect in Altium)" is a stored 27/11 chat message replayed on every page; no current code produces it | none (oracle only) |
| O6 sources | oracle regex never matched the page wording ("23 in this project") | none (oracle only) |
| O6 requirements | no longer reproduces (21 = 21) | none |
| O6a nets | the product shows no net count on any page | N1: show "N nets" beside "N sheets" on the Schematic header |
| O6b unverified | BOM shows amber "Pins not checked" on 4 lines that the "Unverified parts (2)" list and count leave out (`scripts/store.py:3797`) | N2: one definition for the list, the count and the BOM mark; follow ACCEPTANCE W14; the effect on the gate must be stated |
| O8a | 3 old accepted decisions with no reason and no evidence are listed as accepted risks with an empty reason (`scripts/pin_decisions.py:377` handles a similar legacy case) | N3: a stored decision with no reason and no evidence counts as no decision |
| O8b | the "Accept with a reason" control exists; the oracle looks in the wrong container | none (oracle only) |
| O10 | the nine ERRORs did not reproduce: every metric ended with a status | see below |
| P0-1(b) | no event names the dropped requirement | N4: not traced to a function yet |
| P0-2 | after 60 s of silence the running state never says "no progress"; the stock check has no end message | N5 |
| P0-4 | failure messages are toasts without title or Details, gone before 15 s, and show raw `[Errno 111]` | N6 |
| W11(a) | oracle clicks a page button instead of a chat chip | none (oracle only) |
| W11(c) | the end-of-turn message says "wrote the netlist" and does not name the sheet | N7 (minor) |
| F-G | "New project" sits after the full project list (48 projects): not reachable in one click (`ui/js/shell.js:177`) | N8 |
| F-LIM(a) | 1 of 5: "Make a README for JLC" ends in a ledger item with no refusal at the control | N9 |
| U6, F-F(a) | pass | none |
| O9 | not done | - |

## Later notes
- A8 (stream 6b, merged): (a) fixed, (d) fixed; (b) reproduced, not fixed (router limit: no coupled routing through an inline ESD part); (c) not a defect of the current code: with 4 layers Mid-Layer 2 is a third routing layer on purpose (owner policy).
- T-flaky: `tests/test_agent_retry.py::test_at_most_two_retry_rounds` failed once in stream 6b's full run (a 30 s timing wait) and passes alone. Not reproduced in the orchestrator's three full runs. Watch it.
- T-path: `tests/test_bridge_resume.py` (2 tests: `test_the_last_resort_leaves_altium_alone_when_the_student_s_own_project_may_be_open`, `test_an_advisor_started_altium_that_was_ever_given_a_project_of_the_student_is_never_closed`) fail when the repo checkout itself is under the system temp directory (seen in a worktree under `/tmp`, on `d725c3a` and on `6126092` alike; they pass in `/home/user/pcb-advisor`). Not traced: whether only the tests depend on the path, or `_restart_allowed` would treat a student's project as the advisor's own scratch when the tool is installed under a temp directory. The second would matter: that function decides whether Altium may be closed.

## After stream 11 (21:25)
- N4 traced (not fixed): `scripts/serve.py:2818` `refused.append(f"{kind}: not a known action...")` names the action kind, not the requirement that was dropped, and writes no run-log event. Proposed fix is in `reports/s11-failures-plain.md`.
- N5 limit: "No progress for N s" is shown for a chat turn and a stock check only, not for library build, place or route. The spec's "step k of n every 10 s" was not added.
- N6 limits: a failure toast does not survive a page reload; its title names the action, not always the object. In one Altium message the words "(a script error or a dialog box was blocking it)" move to Details; "Network error: <reason>" shows the generic sentence with the reason in Details.
- Stream 4a limit: a designator move approved before the change has no `together` record and undoes card by card.
- Stream 3c: the B4 timing figures (0 s per poll with 5 waiting cards) are the fixer's, on a synthetic project.

## K: the walk after all merges (stream 8, 22:45; report `reports/s8-walk.md`)
No BLOCKER, no console error or uncaught exception on any page. Numbers agree on a clean copy of the frozen project (BOM = Outputs = DFM: 10 unverified lines, 11 designators; accepted risks 3; 31 lines / 55 parts; 3 sheets / 40 nets).
| id | severity | what | where | status |
|---|---|---|---|---|
| K1 | FRICTION | "Revoke" on a confirmed pin decision acts at once, no confirm and no undo offered; the gate count moves | DFM, Outputs ("Checked by you") | FIXED in stream 12 (Undo restores the exact record) |
| K3 | FRICTION | Outputs shows "Not made yet ..." above "Warning (the outputs are still made)" above files marked "Out of date": three statements about whether outputs exist | Outputs | FIXED in stream 12 (page wording; server text unchanged) |
| K7 | FRICTION | on a new empty project "Check stock" and "Build library" look enabled with 0 parts | BOM | NOT A BUG (already aria-disabled, a click starts nothing); tooltip now says why |
| K2 | FRICTION | "Open Layout" and "Make anyway (99 JLC-reject)" run together on one line and reach the card edge | Outputs, 1024x700 | FIXED in stream 12 |
| K4 | COSMETIC | a datasheet name and a note are cut in the Unverified list when a preview pane is open | DFM, 1366x768, three panes | NOT DONE |
| K5 | COSMETIC | the same `/api/source/<file>.pdf` request is started and aborted many times while a preview is open (106 times in one walk) | every page with a preview | NOT DONE, not traced |
| K6 | in doubt | supplier link and "Download .RUL" did not change the page (expected for a new tab and a download) | BOM, Rules | not a finding unless nothing opens |
Not checked by the walk: 1024x700 beyond a scan, chat content, Hebrew, dark theme, the Layout canvas with a real board, Outputs/DFM after generation, the acceptance live harness (`run.py --live`; the folder is not a pytest suite).
Stream 12 note: `/api/pins/restore` accepts only the record that revoke replaced; for a legacy pass with no record it takes the `pins_accepted` flag from the request. Not verified: K3 in the "made and current" state, Hebrew, dark theme.
