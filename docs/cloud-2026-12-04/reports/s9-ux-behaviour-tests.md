# S9 (R11): behaviour tests for UX 1, 3, 8, 9, 10, 12, 13

Branch `claude/cloud-s9-ux-behaviour-tests`. Test files only (`tests/test_ux_behaviour_<n>.py` plus the helper `tests/ux_node.py`); no product file touched, no existing test edited. One commit per UX number. Every test is: whole JS files in node (and a real `serve.py` where the server makes the data). No browser test was needed (no layout fix among the seven).

Proof method: the product commit's hunks reverted in the working tree (`git show <c> -- ui scripts | git apply -R`, or `git checkout <c>^ -- file`), test run, then `git checkout HEAD -- ui scripts` and run again. Outputs below are the real ones (first lines of the failure).

## UX 1 (commit 148ac7e (+ b098927 narrowed it))

**Behaviour:** With no Altium project linked, the student sees the not-linked banner only on Schematic..Checks (never Idea, BOM, Settings), the server's text says create or link in Settings, and Settings has no Open Settings button.

**Test:** `tests/test_ux_behaviour_1.py::test_unlinked_banner_text_offers_create_or_link, ::test_banner_shows_only_on_altium_stages_and_has_no_settings_button_on_settings`

**How:** Whole kit/core/ready.js in node + real serve.py /api/readiness. Reverted: ready.js to 148ac7e^ and the serve.py hunk.

Fail with the fix reverted:
```
E       AssertionError: assert ('create an Altium project or link the .PrjPcb' in 'Open Altium (Settings) and link the .PrjPcb file.')
E           AssertionError: settings
E           assert True is False
FAILED tests/test_ux_behaviour_1.py::test_unlinked_banner_text_offers_create_or_link
FAILED tests/test_ux_behaviour_1.py::test_banner_shows_only_on_altium_stages_and_has_no_settings_button_on_settings
```
Pass on current code:
```
..                                                                       [100%]
```

## UX 3 (commit cb7a875)

**Behaviour:** The agent's open questions (<=3) show on the Idea page with their choices; one Send answers click sends one chat message; the chat offers the choices as quick replies.

**Test:** `tests/test_ux_behaviour_3.py::test_open_questions_are_answered_in_place_and_sent_as_one_message`

**How:** Real /api/chat turn (faked engine) gives the record; whole kit/core/shell/chat/idea.js in node. Reverted: serve.py, then chat.js+idea.js, each fails.

Fail with the fix reverted:
```
E       KeyError: 'asks'
E       AssertionError: assert ['Yes', 'No'] == ['50 x 50', '60 x 40']
E         
E         At index 0 diff: 'Yes' != '50 x 50'
E         Use -v to get more diff
```
Pass on current code:
```
.                                                                        [100%]
```

## UX 8 (commit a84315a)

**Behaviour:** The Open-in-Altium button next to the project name is grey with a tooltip until a project is linked; a click POSTs /api/altium/open-project.

**Test:** `tests/test_ux_behaviour_8.py::test_button_is_grey_until_linked_and_click_posts_to_the_server`

**How:** Whole kit/core/shell.js in node, ACTIONS['open-altium'] run with a fake fetch. Reverted: shell.js to a84315a^. (Server route already covered by tests/test_altium_settings.py.)

Fail with the fix reverted:
```
E       AssertionError: /tmp/pytest-of-root/pytest-7/test_button_is_grey_until_link0/t.js:1431
E         await ACTIONS['open-altium']({});
E                                     ^
E       
E       TypeError: ACTIONS.open-altium is not a function
E           at /tmp/pytest-of-root/pytest-7/test_button_is_grey_until_link0/t.js:1431:31
```
Pass on current code:
```
.                                                                        [100%]
```

## UX 9 (commit 33bb03b)

**Behaviour:** A pin check that checked nothing is a neutral Skipped (no schematic yet) step, no green tick; the pins preview shows no raw status word and says when pins get checked.

**Test:** `tests/test_ux_behaviour_9.py::test_unchecked_pin_check_is_a_neutral_skipped_step_and_pins_preview_is_plain`

**How:** Server's own agent.real_tools chips drawn by whole chat.js; mpPins from whole modelpreview.js. Reverted: ui/js, then scripts/ separately; both fail.

Fail with the fix reverted:
```
E       assert ('ok-t' not in '<details cl...l></details>'
E         
E         'ok-t' is contained here:
E           ></details> and 'dim-t' in '<span class="dim-t" title="Skipped: nothing was checked"><svg class="i s" viewBox="0 0 24 24" aria-hidden="true"></svg></span>' and 'M5 12h14' in '<span class="dim-t" title="Skipped: nothing was checked"><svg class="i s" viewBox="0 0 24 24" aria-hidden="true"></svg></span>')
E       assert ([{'t': "Checking the part's pins against its datasheet", 'st': 'ok', 'raw': 'Running verify_part.py demo U1', 'script': 'verify_part.py', ...}] and 'ok' == 'skip'
E         
E         - skip
E         + ok)
```
Pass on current code:
```
.                                                                        [100%]
```

## UX 10 (commit 7723386)

**Behaviour:** A superseded proposal reads Replaced; approving proposals runs one stock check for lines with no answer; the Check stock chip hides once all lines are checked.

**Test:** `tests/test_ux_behaviour_10.py::test_replaced_card_reads_replaced_and_a_student_rejection_reads_rejected, ::test_approval_runs_one_stock_check_and_the_chip_hides_when_all_are_checked`

**How:** Real server state for the superseded card; whole chat.js/bom.js click action with counted requests. Reverted: ui/js hunks of 7723386.

Fail with the fix reverted:
```
E       assert ('Replaced:' in '<div class="prop-done no"><span class=""><svg class="i s" viewBox="0 0 24 24" aria-hidden="true"><path d="M18 6 6 18M...="button" class="btn sm" data-decide="rejected" data-pid="p20261204171046197"><span>Reject</span></button></div></div>')
E       AssertionError: assert ['/api/proposals/batch'] == ['/api/propos... '/api/skill']
E         
E         Right contains one more item: '/api/skill'
E         Use -v to get more diff
```
Pass on current code:
```
..                                                                       [100%]
```

## UX 12 (commit 1e32ffd)

**Behaviour:** A role for two chips on one part is not auto-applied on the direct propose route; a part swap that un-verifies Idea requirements says so in chat; the Idea header says unverified.

**Test:** `tests/test_ux_behaviour_12.py::test_a_role_for_two_chips_on_one_part_waits_for_the_student_in_auto_mode, ::test_a_swap_that_unverifies_idea_requirements_is_said_in_the_chat_and_the_header_says_unverified`

**How:** Real serve.py (autonomy=auto, /api/bom/propose, /api/proposal) + whole idea.js header in node. Reverted: scripts + idea.js hunks of 1e32ffd; both tests fail.

Fail with the fix reverted:
```
E       AssertionError: assert 'approved' == 'pending'
E         
E         - pending
E         + approved
E       assert (0 == 1)
E        +  where 0 = len([])
FAILED tests/test_ux_behaviour_12.py::test_a_role_for_two_chips_on_one_part_waits_for_the_student_in_auto_mode
FAILED tests/test_ux_behaviour_12.py::test_a_swap_that_unverifies_idea_requirements_is_said_in_the_chat_and_the_header_says_unverified
```
Pass on current code:
```
..                                                                       [100%]
```

## UX 13 (commit f1b783e)

**Behaviour:** A files-changed note is a calm notice, not a failed step; warning chips use plain labels; the failed-step badge says which step and file; a bad quote chip says quote not found.

**Test:** `tests/test_ux_behaviour_13.py::test_chat_notices_warnings_failed_step_badge_and_bad_quote`

**How:** msgHTML/toolsHTML/chip from whole kit/core/chat.js in node. Reverted: ui/js hunks of f1b783e.

Fail with the fix reverted:
```
__________ test_chat_notices_warnings_failed_step_badge_and_bad_quote __________
    def test_chat_notices_warnings_failed_step_badge_and_bad_quote(tmp_path):
E       assert ('Other files changed while the agent worked' in '<div class="msg agent"><div class="acts"><span class="chat-act bad" role="note">Not all of this happened: 1 step fail...(nobody is blamed): docs/a.md, docs/b.md; left exactly as they are, nothing was reverted or deleted</span></div></div>')
FAILED tests/test_ux_behaviour_13.py::test_chat_notices_warnings_failed_step_badge_and_bad_quote
```
Pass on current code:
```
.                                                                        [100%]
```

## New findings

None. Every behaviour test passes on the current code, so no `xfail(strict=True)` was needed. Note: UX 1's commit 148ac7e was partly reverted by b098927 (last-project start and the first-open toast were removed on purpose); the test covers the behaviour that exists now, not the removed part.

## Full suite

`pytest -m "not windows and not altium"`: tests=5778, failures=0, errors=0, skipped=26 (junit).

## Not verified

- No real browser (Playwright) run: the seven fixes were checked by running the whole JS files in node with a stubbed DOM, so CSS/layout (e.g. the grey look of the Open-in-Altium button, Hebrew direction) is not covered.
- UX 8: the real `os.startfile` open is Windows-only; the server route is covered by the older tests/test_altium_settings.py, not by a new test here.
- UX 3 quick replies and Send answers were exercised against a record from a faked engine, not a live engine turn.
- UX 9 chips come from `agent.real_tools`, not from a live engine turn.
- The revert proofs undo only the commit's `ui/` and `scripts/` hunks; for UX 3 and 9 two separate partial reverts were shown (each fails), not one combined revert.
- `ux_node.py` stubs matchMedia and the observers on top of tests/ui_stub.js (which I did not edit).
