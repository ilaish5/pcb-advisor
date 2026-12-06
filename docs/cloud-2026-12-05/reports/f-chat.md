# F-chat report (branch claude/ux-fix-chat)

| id | verdict | test (tests/test_f_chat_h8.py unless noted) | commit |
|---|---|---|---|
| H8 + H14 first part | FIXED | test_foreign_files_are_one_plain_notice_not_a_not_applied_paragraph, test_the_same_files_are_not_announced_again_in_the_next_reply, test_a_picture_nobody_wrote_through_a_call_is_not_announced_at_all; tests/test_ux13_chat_notices.py::test_new_file_notice_is_neutral_and_follows_the_reply_language | 3b3aee7 |
| H14 second part | FIXED | test_a_button_message_is_a_marker_in_the_conversations_language | 44ea3d3 |
| X8 | FIXED | test_the_chat_does_not_repeat_the_pages_own_next_step | 1a624d7 |
| X4 | NOT REPRODUCED | - | - |
| X9 | FIXED (chat card; the banner is shell/server, untouched) | test_a_missing_engine_card_..., test_the_card_finds_the_command_when_the_message_lost_its_backticks | 608de6f + follow-up commit |

## What I did
- H8: reproduced first through the real chat route with the guard reporting a foreign file: the stored reply ended with "(Not applied: changed while the agent worked ... nobody is blamed ...)" plus a "Did not run: ..." line. Now: no such text in the reply; one chip "Other files changed while the agent worked (not part of your board) ... nothing is needed from you" (Hebrew under a Hebrew reply), the paths open on a click; the same files are announced once per chat; only code/notes files (tool_guard.CODE_SUFFIX) are announced, a picture/log/data file nobody's call names stays in the server log. Files under docs/ are still watched (they are the tool's notes), the screenshots the walkers saved no longer trigger anything.
- Old tests changed on purpose (wording only, same facts): test_w1_round2 line 62, test_w1_guard_attribution lines 74 and 110.
- H14: chosen fix = a `generated: true` message renders as a small action marker (not a student bubble), in Hebrew when the last typed messages are Hebrew; the text sent to the engine is unchanged. Covers all four senders (BOM, Schematic, two DFM). The Hebrew labels are mine: please have them read.
- X8: chip dropped when `stageNextBtn(stage)` exists (every stage page but DFM).
- X4: ran the capture's steps on a clean chat: 1 bubble. The "two bubbles" capture already had the message twice in its before-send state (states/demo-chat-engine-missing-before-send-1366.txt), i.e. two earlier sends. Sending the same text twice gives two bubbles by design.
- X9: card names the command ("The AI engine command X was not found ... Correct it in Settings > Engine, then press Retry."), one button + Retry; for the default `claude`: "Claude Code was not found ... Install it, then press Retry."

## Proof
- New tests fail on the base chat.js (4 failed, run with chat.js from 7f061cb); the H8 tests failed on the base as shown by the first reproduction (stored text contained the paragraph).
- Shots (1366x768, scale 1): shots/H14-X9-before.png / -after.png (Hebrew conversation, marker, card), shots/X8-chat-before.png / -after.png (led-chaser Layout chips: "Help me with the next step: Place parts" gone).
- Full suite once: 3 failures, all mine: UI files may not hold Hebrew letters (test_docs, test_ui_chat: now \u escapes) and ruff on my test file; fixed, those files re-run green, ruff clean, node --check clean. The full suite was NOT re-run after that last fix (the pytest summary line was not printed in the log; only the three failures were listed).

## Not verified
1024x700 layout; the Hebrew marker/notice direction beyond the one shot; a live engine; H8 "once per chat" in a real browser (tested through the real route only); full suite after the last fix.
