# Stream 3b: chat cards and chips (B3, R4, B5, S4)

Branch `claude/cloud-s3b-chat-truth`, merged by the orchestrator as 7b73c63. Tests: `tests/test_s3b_chat_cards_chips.py` (node, whole `kit.js`+`core.js`+`chat.js`), `tests/test_s3b_turn_actions_line.py`.
Each new test was run once with the source fix reverted and failed. No assertion line of an old test was removed (`git diff <base> -- tests | grep '^-.*assert'` prints nothing).

## B3 - FIXED (commit 9876146)
- Reproduced in Chromium 1366x768 on a real project (real server, 3 BOM cards): a card whose parts are all Unverified starts with 0 ticked, so `btn()` draws "Approve selected (0)" with `aria-disabled`. Tick a row: the text becomes "(1)" and `.disabled` is false, but `aria-disabled="true"` stays; the capture handler in `kit.js` swallows the click. Request log after the click: no `/api/proposals/batch`.
- Fix: `kitSetDisabled(btn, off, why)` in `kit.js` keeps attribute, property and the reason together; `propSyncUI` uses it. After: tick, click, `/api/proposals/batch` is sent. Untick all: button disabled again, a click shows "Tick at least one change first."
- Other `.disabled` toggles (`chat.js` 1225 and 882, `update.js`, `pages.js`, `previews.js`, `diagram.js`) read, not clicked in a browser: they sit on buttons drawn enabled (or not by `btn()`), so a click on them is never swallowed.
- Test: `test_b3_tick_wakes_the_selected_buttons`. Shots: `shots/B3-before.png`, `B3-after.png`, `B3-after-none-ticked.png`.

## R4 - FIXED (9876146)
- Chips group by kind AND verb. Removed/changed constraints are "N constraints removed / changed (Save to confirm)", never "proposed"; a requirement the server kept unchanged is "N requirements already there, unchanged". Adds still read "N constraints proposed", so `test_u2_both_chat_places_draw_every_applied_action_as_a_chip` passes unchanged: no product-intent change to confirm.
- Test: `test_r4_chips_count_each_verb_on_its_own`. Shots: `shots/S4-R4-before.png` / `S4-R4-after.png`.

## B5 - FIXED (9876146)
- Mark "No source" (tooltip: figures given, no datasheet page listed) when `sources` is empty AND the reason holds a number with a unit (V, A, W, Hz, F, H, ohm, %, degC, dB, bit, pin, mm, ppm, kB/MB). In the group table the tag sits under the ref (the Why column scrolls out of sight at chat width); on a single card it sits before the reason.
- Tested: sourced card, unsourced with numbers, unsourced no claim, bare digit, no reason (`test_b5_mark_trigger`). Shots: `shots/B5-before.png`, `B5-after.png` (U1 marked, U2 sourced and C1 no claim not).
- Limit: the data trigger is the reason text; a figure written without a unit is not caught.

## S4 - FIXED (3d78735, 4197ea5, cf8ca44, 3e5f646)
History: (1) first trigger = any stage word in the reply: on the frozen chat it fired on 37 of 49 replies with nothing applied (35 with the whole-word version), "datasheet"/"output" included - noise. (2) Trigger = one sentence that states stage work as done (artifact word + completion form, no negation/future/instruction/question): 3 of 49, but all three were replies where the work was done elsewhere in the exchange (two approval decision records "U5/R5 is updated in the BOM...", one follow-up "The parts are placed, with 4 warnings"). (3) Final rule: the line "No action ran in this reply" (en + he) is added only to the FIRST reply of an exchange, when that turn applied nothing and one sentence states stage work as done; never to retries, follow-ups or decision records. Frozen chat evaluated like the server: 0 hits (orchestrator measured 56 first replies, 0 hits).
- The "Actions this turn: ..." list was dropped (orchestrator decision): the chips already say what ran. The only place a stored reply shows without its chips is the conversation-list preview (first 200 characters of the text); it is a preview, so it needs no line.
- `serve.py`: one change, the main-turn call of `turn_truth.closing_lines(...)` passes `first_reply=True`. The line never says the reply is wrong and never uses "Correction".
- Tests: always-run (en/he done, not-done sentences, same-sentence-only, retry path, route test with a stand-in engine for a fresh false "done" reply -> line, and a done reply after an applied action -> no line); fixture-gated tests on the frozen chat skip when it is not fetched. Hebrew checked in the browser (seeded chat): right-to-left, not clipped.

## Suite
The full suite never finished in this container: the pytest process vanished (no failure printed) 4 times, at 49% inside `tests/test_live_rp2040_routing.py`, then at 51% and 72% in the other heavy router files, also after being started detached. Excluding `tests/test_live_*`, the run got to 72% with every dot green and no F/E, but no junit file was written, so there are NO junit totals for the final tip. Not verified by me: the remaining ~28%, and the six `test_live_*` router files. The orchestrator's own run is the reference.

## Not verified
- Full-suite totals (see above); `tests/test_live_*` files.
- Browser shots only at 1366x768; not at 1024x700 or 1440x900.
- The S4 line on a live engine (only a stand-in engine and a seeded chat); the follow-up path is covered by a function-level test, not through the real follow-up route.
- Hebrew only in a seeded chat message, not a live Hebrew turn.
- Other `.disabled` toggles not clicked in a browser.
- Nothing here needs Windows or Altium.
