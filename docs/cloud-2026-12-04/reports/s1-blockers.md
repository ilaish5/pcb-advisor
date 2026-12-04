# Stream 1 report: blockers and failing tests (branch `claude/cloud-s1-blockers`, base 56080f2)

## Needs orchestrator confirmation (T5, T6: product change judged intended; each test rewrite is its own commit)
- **T5** (commit f3e3286). Product change: `35ba2ab` UX 2, 29/11, message line "chat collapses repeated turn-log items and chips". Its diff replaces both `chatActChip(a, 'ok', a)` call sites with `chatActsGrouped(...)` + `chatActGroupChip`, which still ends in `chatActChip(g.a,'ok',g.a)` for a lone action.
  - Old: `assert js.count("chatActChip(a, 'ok', a)") == 2 and "tr.ptr.flash" in ui_css()`
  - New: `assert "tr.ptr.flash" in ui_css()` plus a new test `test_u2_both_chat_places_draw_every_applied_action_as_a_chip` that runs the real `msgHTML` from the whole chat.js for the agent reply and the button note: 2 chips each (lone action + repeats with a count).
- **T6** (commit f4b5f94). Product change: `cb7a875` UX 3, 29/11, moved `draftBarHTML() + diagStaleHTML()` into `ideaTopHTML()`, used by both `ideaHTML` (first render) and `updateIdeaContent` (poll redraw). NOT a regression: in Chromium (1440x900, 1024x700, 1366x768) on a led-chaser copy with a real stale diagram mark, the "Diagram out of date" line is there on first render and after `updateIdeaContent` with a cleared signature (count 1, 1).
  - Old: `assert js.count("draftBarHTML() + diagStaleHTML()") == 2`
  - New: node run of whole kit/core/shell/chat/idea.js: first render and redraw both contain `data-stale="diagram"`, and it is gone when marks clear. Mutation check: replacing `ideaTopHTML()` with `ideaNextHTML()` in `updateIdeaContent` makes it fail.
- `git diff 56080f2 -- tests | grep '^-.*assert'` prints exactly those two lines. No other assertion line changed.

## Per id
- **R1 / T1: FIXED** bc18911. `idea.js:777` had a real newline in `.join('\n')`. Before: `node --check` fails; in Chromium the Idea page is dead (pageerror "Invalid or unexpected token", `ideaHTML` undefined). After: loads. Shots `docs/cloud-2026-12-04/shots/R1-{before,after}-{1440,1024,1366}.png` (led-chaser, run with `scripts/serve.py led-chaser <port> --no-browser`). Tests: `test_every_file_under_ui_js_parses[...]` (one per file under ui/js, so the old 6-file `test_every_ui_script_still_parses` is not duplicated, it covers more now). Failing on base: yes (idea.js case).
  - Corruption scan of `ui/` and `scripts/` for chars < 0x20 except tab/CR/LF (.py .js .html .css .json .md .sh .ps1): `ui/` is clean apart from idea.js. In `scripts/`:
    - `constraints.py:813` backspace in regex: R2, fixed.
    - `store.py:3626` two backspaces in `_POLARISED_WORDS` (`\bE-?cap\b`): same class and behaviour-changing (E-cap never matched); fixed in the R2 commit.
    - `sources.py:259` and `decap_requirements.py:60` literal form feed in a string: harmless, verified `'\x0c' == '\f'` and every consumer (`head_of`, page split) splits on `"\f"`; left as is.
    - `altium/route.py:534,665` and `altium/negotiate.py:230` literal 0x01 in `b"\x01"`: same byte, harmless, left.
  - Guard: `test_no_literal_control_character_where_an_escape_was_meant` (backspace in any .py/.js under scripts, ui).
- **R2: FIXED** eefa64c. Test `test_an_agent_constraint_note_that_says_assumed_ends_with_the_assumed_flag` runs the registered `idea.constrain` action and reads the saved idea: note "Assumed from the idea text" gives `assumed: True`, a plain note does not. Fails on base.
- **O1: FIXED** 219786d. `/api/state` returned KeyError 'script' (test through a real HTTP server: `test_state_survives_a_turn_that_ran_a_check_which_checked_nothing`, failing output on base: `scripts/model.py:104 KeyError: 'script'`). Fix in `backfill_check_chips`: only chips with `check` and `script` are added (a skip chip is never a check or a tick), and each message is guarded so one bad chip cannot take the state page down (`test_one_malformed_chip_cannot_take_the_state_page_down`, fails on base). Also ran a real `serve.py` on a led-chaser copy with such a turns-log: `/api/state` 200, no traceback, the skip chip not added as a check. The public fixture (`fetch_fixture.py`) was not used.
- **T2, T3, T4: FIXED** (commits 4 of the list below, in order T2, T3, T4). New `tests/ui_whole.py` (+ `tests/ui_stub.js`, a permissive browser stub) loads whole files in index.html order.
  - T2 loads kit.js, core.js, chat.js; T3 loads kit.js, core.js, chat.js; T4 loads kit.js, core.js, shell.js, views/bom.js. T4 dropped its `var S = null` because shell/core declare `S`. T2 sets `icon = n => '<i '+n+'>'` after loading (the old harness did the same; the real icon draws an svg path so the unchanged `'minus' in ...` assertion needs the name). No assertion changed. All three fail at base with `ReferenceError` (chatToolsFailLine / bomNextBtn) and pass now.
- **T5, T6**: see the first section.
- **Safety net**: added `test_every_file_under_ui_js_parses` (node --check on every .js under ui/js, recursive); the older `test_every_ui_script_still_parses` checks only 6 views, kept as is.

## Suite
`pytest -m "not windows and not altium"` on this branch before the final report commit: 5729 passed, 19 skipped, 1 xfailed, 0 failed, 0 errors (counted from the progress dots; pytest printed no summary line). `node --check` over ui/js/*.js and ui/js/views/*.js prints nothing. `ruff` clean on touched files.

## Not verified
- The suite was not re-run after adding screenshots and this report (no code changed since).
- Real Windows/Altium, the public fixture, a real AI engine.
- T6 poll redraw: forced via `updateIdeaContent`, not waited for the timer poll.
- Pre-existing 3 `\x01` / 2 form-feed literals were judged harmless by reading, not by tests.
