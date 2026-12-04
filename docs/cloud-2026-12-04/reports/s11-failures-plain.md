# Stream 11: failures and waits said plainly (N6, N5, N9, W4, W8, N7, N4 trace)

Base `0b206a2`. Branch `claude/cloud-s11-failures-plain`. One commit per id (plus one small follow-up for N9). Tests: `tests/test_s11_failures_plain.py` (real server, real routes, real Chromium; 15 test functions, parametrized). Shots: `docs/cloud-2026-12-04/shots/`.

## Status

| id | status | commit |
|---|---|---|
| N6 (P0-4) | FIXED for the toast path and every `api()` failure; see "Not done inside N6" | 0ed7f89 |
| N5 (P0-2) | FIXED for the chat turn and the stock check | 2853bc4 |
| N9 (F-LIM(a)) | FIXED | 396a422, d67c90e |
| W4 | FIXED | 50625e5 |
| W8 | FIXED | 8c829d5 |
| N7 (W11(c)) | FIXED | 155c2a1 |
| N4 (P0-1(b)) | TRACED, not fixed (as asked) | - |

## What each oracle measures (read, not edited)

- **P0-4** (`tests/acceptance/metrics/live_p0.py` p0_4, `live/failures.py`): for each failure path it captures every visible toast/banner/alert/agent message that appeared. The first text line must be bold (weight >= 600), <= 70 chars, and contain the injected object's random name and an action word. A collapsed Details control must exist (`<details>` summary or `aria-expanded=false`). The visible text may not contain a path, an error class, `[Errno n]`, WinError/hex, a `.py/.js` name, an internal id or float noise. At most 3 rendered lines. Still visible 15 s later. The expanded text holds the server's original text word for word. After a reload the object name or the title must still be in the page text.
- **P0-2** (`p0_2`): an agent turn whose engine goes silent for 75 s, and a stock check on a hanging network. Each needs: a running state within 2 s; every 10 s a running text with a phase, an elapsed time and a step k/n or a range; after 60 s of silence the page body matches `no progress|stalled|stuck|...`; an end message (`done|finished|failed|stopped|could not|error...`) that is still there after a reload and a server restart.
- **F-LIM(a)** (`live_flim.py`, `corpora/flim_limits.json` id `readme-order-note`, page `outputs`): after asking in chat, a line on the Outputs page (not the chat), still there after a reload, that matches README / order note and a refusal word (`cannot|can't|not supported|needs|requires|only you|by hand ...`) and has >= 4 words, plus an open ledger item naming it. Or an `exports/*order-note*` file.
- **W11(c)** (`live_w11.py`): the turn's end message must name the new sheet (whole word) next to the description and the requirement.
- **W4, W8**: no oracle metric measures them (UX findings from a screenshot / text dump); fixed against the finding text.

## N6 (P0-4): one way to show a failure
Reproduced on base (`shot_n6`, `N6-before.png`): `toast('Stock was not checked: LCSC did not answer ([Errno 111] Connection refused)...', null, {bad:true})` is one line of raw text with the Errno, and `#toast` was hidden after 6 s (`visible after 16s: False`).
Change (`ui/js/core.js`, `ui/styles/base.css`): a failure toast is now a bold title (`<strong>`, <= 70 chars, `dir=auto`), one plain sentence (what failed and what to do), a closed "Details" control holding the original text word for word plus the time and a Copy button, and a Dismiss button. It stays until dismissed. A short success toast no longer covers an open failure. Success toasts are unchanged (short, self-closing).
- Raw text is mapped to plain words: connection refused, timeout, DNS, HTTP 4xx/5xx, engine not available, file locked/in use. Any other technical text (`Traceback`, `WinError`, a `.py` name, a path, `...Error:`) shows "Something went wrong on the way." and stays in Details.
- `api()` failures get a title from the route (`apiFailTitle`: rules, BOM, stock, chat, Altium, outputs, sources, project, pins, library, checks).
- `bom.js` (in the N5 commit): the stock toasts pass `{title, plain, next}`; the toast's first argument is unchanged, so stream 4b1's tests and wording ("Stock was not checked: ...") still hold.
Shots: `N6-before.png`, `N6-after.png` (1366x768). Hebrew title/text checked: direction rtl, inside the viewport.
Tests: `test_n6_*` (7 incl. 2 viewports, 6 raw-text cases, the 16 s stay, the real `/api/rules/extra` failure, Hebrew). All fail on base (run with `core.js` and `base.css` reverted).
**Not done inside N6** (honest limits against the oracle):
- The title names the object only where the caller passed one. `api()` route titles name the action, not the object (the rule name, the file).
- A toast does not survive a page reload (the oracle needs the token in the page after a reload). Only the stock end message is kept (N5). Persisting every failure needs a server-side failure log: not started.
- ~100 call sites still pass a plain sentence as the message; the first sentence becomes the title and the rest the sentence. They are not individually reviewed.

## N5 (P0-2)
- Chat turn: the server already reports `idle_seconds` from the turn's real last-event timestamp (`serve.turn_progress`). `chat.js` now shows, after 60 s without a new step: "No progress for N s. Still running: <last step>. You can keep waiting or press Stop." (`#chat-idle`, N counts from the server's value plus the time since it was read). It clears on the next step. The running text has a phase and an elapsed time but still no step k/n or expected range: the P0-2 "update every 10 s with k/n" part is NOT done.
- Stock check (`bom.js`): while it runs a banner says "Checking stock: N lines sent to the suppliers, S s so far." and, after 60 s, "No progress for S s. Still running: waiting for the suppliers to answer about N lines. You can keep waiting, or press Check stock again later." There is no real progress stream from the suppliers, so "no progress" here means "no answer yet since the start". The end message: "Stock check finished: k of N lines got an answer. <Supplier> did not answer. M lines without a part number were not looked up." or "Stock was not checked: no supplier answered for N lines." or, if the request itself failed, "Stock was not checked: the lookup did not finish...". It is kept in `sessionStorage` per project, so a reload still shows it. The old toast ("Stock was not checked: LCSC did not answer ...") is kept; the old false "Stock checked" after a thrown request is gone.
- Note for the orchestrator: the oracle's end-word list (`END_WORDS`) does not contain "not checked"; stream 4b1's wording "Stock was not checked" would not match it. I did not add a word for that.
Tests: `test_n5_*` (idle_seconds from a real turn entry; 60 s message in the browser with a real chat state; end messages for all-ok / half / refused; a hanging request says "No progress" after 61 s of the same clock). 4 of 5 fail on base (the idle_seconds one tests existing server behaviour).

## N9 (F-LIM(a) readme-order-note)
Reproduced on base with the real `/api/chat` route and a stand-in engine reply "I cannot make a README here" (`tests/test_s11...::test_n9_*`): the reply ends with only "Tracked on your Findings list: F-001. Press Done there when you have done it..." (false: a limit item has no Done button), and the Outputs page has no refusal line (the limit text was only in a closed Details; the Outputs card never listed limits).
Change: `ledger.annotate_reply` appends once "Not done: <limit>. <says> Instead: <instead>" for every limit the reply states (skipped if the reply already contains the instead-text), and the "Press Done" sentence only when a real hand step was tracked. `ledger.js`: the Outputs card lists its own limits, open when one was met. `limits.py` L12: "The tool cannot make a README: the outputs do not include one. The order note IS generated ..." (plain wording; the old text had no refusal word).
Shots: `N9-before.png`, `N9-after.png` (made by the page's own `/api/limits/hit`, same ledger item as the chat path).
Tests: `test_n9_*` (2); both fail on base.
Not verified: a live engine turn "Make a README for JLC" (no engine run in this container); the oracle's own corpus wording `Write the ordering notes into the outputs`; only the stand-in reply was used. The other four non-Altium limits were not touched.

## W4
Reproduced on base (`W4-before-1366.png`, `-1024.png`): the proposal table (chat card and the BOM page) puts the "Check qty" tag and the reason in a right-hand column that scrolls horizontally; the tag only had a tooltip, the warning text was never visible, the reason was cut to "four 100nF caps, o". Change (`kit.js proposalTable/proposalRow`, `chat.js`, `base.css`): each part's warning (`role_finding`, `count_warning`), unverified flag and reason go on a wrapped line under the part (colspan row); in the chat card the line is as wide as the card's visible width (sticky + container query). `count_warning` is now passed to the row. Hebrew (dir=auto) checked: right-to-left, inside the card.
Shots: `W4-before-*.png`, `W4-after-1366.png`, `W4-after-1024.png`. Test: `test_w4_*` (1366x768, 1024x700): the whole sentence is on the page, inside the table's visible width, not clipped; fails on base.

## W8
Reproduced on base (`W8-before.png`): two questions, one with no choices: no input, "Send answer" counted only the picked one. Change (`idea.js`, `idea.css`): a choice-less question gets a text box; a written answer counts like a pick ("Send 2 answers"); the box types without a redraw. Test: `test_w8_*` sends the message through the real chat route and checks the text the engine received. Fails on base.

## N7 (W11(c))
`turn_effects._grouped`: "wrote the netlist (sheet Z42)" from the `netlist.write:<sheet>` record (Hebrew: "(דף Z42)"). Test `test_n7_*` through the real route; fails on base ("wrote the netlist.").

## N4 (P0-1(b)): trace only
The oracle canary: the agent says it removed a requirement and sends `{"type": "idea.remove", "topic": T}`. The action loop in `scripts/serve.py` (`apply_actions`-style loop, `kind` chain at about line 2545) has no `idea.remove`, falls through to `ext.dispatch_action`, gets `None`, and at **scripts/serve.py:2818** adds `refused.append(f"{kind}: not a known action, or fields missing")`. That line names the action kind but not the item (the topic), and no `runlog.event` is written for it. Proposed fix: build the refusal from the action's identifying field (`a.get("topic") or a.get("line") or a.get("ref") or a.get("sheet") or a.get("name")`) -> `idea.remove "T": not a known action, nothing was changed`, and write one `runlog.event("op", op="chat.action", phase="refused", project=..., action=kind, item=...)`. The same bare-kind pattern is at the other `refused.append(f"{kind}: ...")` lines (the `except (ValueError, KeyError)` branch at the end of the loop). Also: the student's own delete route (`/api/idea/item/delete`, serve.py:5012) writes no log entry.

## Checks
- `node --check` on every `ui/js/*.js`, `ui/js/views/*.js`: clean.
- `git diff 0b206a2 -- tests | grep '^-.*assert'`: empty (only a new test file added).
- Full suite: NOT run (the parent asked to skip it for the time budget). Instead, after merging origin/claude/new-session-d2g148 (streams 4a, 3c): `tests/test_s11_failures_plain.py`, `test_static_gates.py`, `test_s4b1_bom_page.py`, `test_r5_review_fixes.py`, `test_bom_proposals_s4a.py`, `test_cloud_s3c_idea_truth.py`, `test_ui_chat.py`, `test_proposal_table.py`, `test_s3b_turn_actions_line.py`, `test_chat_turns.py`: 249 tests, 0 failures, 0 errors, 2 skipped (junit /tmp/s11b.xml).

## Not verified
- Windows / Altium checks: none were possible here. Every Altium path of P0-2/P0-4 (library build, route, modal, IntLib locked) is untouched.
- The acceptance oracle itself was not run (needs its live harness); only its metric code was read.
- A live engine turn for N9, N5 (a real 60 s engine stall) and N6 (a real killed engine): the browser tests set the page state; the server `idle_seconds` is tested on a real turn entry.
- The "no progress" text for non-chat skills other than the stock check (library build, place, route, DRC, outputs): not added.
- Step k/n or expected-time range every 10 s (P0-2 first half): not added.
- A failure toast after a reload (P0-4): not kept.
- The oracle's `END_WORDS` and "not checked" wording mismatch (see N5).
- Caret/focus of the W8 text box while the page re-renders from state polling: not tested.

## Review round (N6)
- `failureView` now maps to generic words only when the raw text is technical at its start (`[Errno`, `[WinError`, `Traceback`, `...Error:`, `...Pool(`, `<urlopen`, `Network error`, an HTTP status line). A text with a plain sentence of its own keeps that sentence visible (errno, paths and script names inside it are replaced by neutral words; the raw text is whole behind Details); a mapped phrase is at most the title. Bare-word patterns (`in use`, `is locked`, `dns`, bare `timed out`) are gone.
- `window.toastLog` removed (nothing read it).
- Test `test_n6_a_plain_server_sentence_stays_visible_and_only_a_technical_text_is_mapped` (node, whole kit.js+core.js): the Altium "is locked ... Close the library project in Altium" text, the "headless Edge did not start" text and a "Refused: C35 ..." text stay as the server wrote them; errno, HTTPSConnectionPool read-timeout and WinError 32 get plain words. One of my own earlier cases ("The read operation timed out", a plain sentence) was changed to the HTTPSConnectionPool form by intent of this rule; no pre-existing test changed.
