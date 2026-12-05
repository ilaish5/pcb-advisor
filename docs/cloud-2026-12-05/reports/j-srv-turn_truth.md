# J2 batch `turn_truth.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/turn_truth.py`: 26. Failed: 6. Not on a page (agent prompt, regex, header, API-only validation): 0. Passed: 20.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-turn_truth-19d7 | [checked {len ev['texts']} text(s) against the BOM {str(ev.get('bom_sha256') or }] | T1 | Quotes a BOM hash in the line the user reads. | [checked {n} text(s) against the BOM as it is now] | yes: tests/acceptance/live/pins.py, tests/acceptance/live_altium/failview.py, tests/acceptance/metrics/altium_faults.py, tests/acceptance/metrics/altium_flim.py, tests/acceptance/metrics/altium_ops.py, tests/acceptance/metrics/altium_ui.py, tests/acceptance/metrics/board.py, tests/acceptance/metrics/live_design.py, tests/acceptance/metrics/live_fc.py, tests/acceptance/metrics/live_fd.py, tests/acceptance/metrics/live_flim.py, tests/acceptance/metrics/live_p0.py, tests/acceptance/metrics/live_themes.py, tests/acceptance/metrics/live_ui.py, tests/acceptance/metrics/outputs.py, tests/acceptance/metrics/project.py |
| srv-turn_truth-bdcc | (Correction: {price} for {mpn} is the price at a break of {got} pieces in the supply log, not at {asked}; the price at {asked} was not checked) | T1 | 'the supply log' and 'a break of N pieces' are not terms the page uses (0 hits in ui/). | (Correction: {price} for {mpn} is the price for {got} pieces, not {asked}; the price for {asked} pieces was not checked) | no |
| srv-turn_truth-9061 | no action was sent with this reply, so nothing ran; write again or press the button | T2 | 'press the button' does not say which button. | no action was sent with this reply, so nothing ran; ask again, or press the action button under the reply | no |
| srv-turn_truth-3d5a | follow-up replies do not run actions: {what} | T1, T2 | 'follow-up replies do not run actions' is internal wording and says nothing to do. | this reply was a follow-up, which cannot run actions: {what}. Ask for it again in a new message. | no |
| srv-turn_truth-6c63 | the denied command was not run again; no script ran in this reply | T1 | 'the denied command' and 'no script ran' are agent internals. | the agent asked for a command that was not allowed, and nothing was run in its place | no |
| srv-turn_truth-f9f9 | the follow-up that was to fix this could not start | T1, T2 | 'the follow-up that was to fix this could not start' names an internal step and no next step. | the agent could not start the second step that was meant to fix this. Press Retry, or ask again. | no |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-turn_truth-19d7 | [checked {len ev['texts']} text(s) against the BOM {str(ev.get('bom_sha256') or }] | fail | pass | Quotes a BOM hash in the line the user reads. |
| srv-turn_truth-bdcc | (Correction: {price} for {mpn} is the price at a break of {got} pieces in the supply log, not at {asked}; the price at {asked} was not checked) | fail | pass | 'the supply log' and 'a break of N pieces' are not terms the page uses (0 hits in ui/). |
| srv-turn_truth-9061 | no action was sent with this reply, so nothing ran; write again or press the button | pass | fail | 'press the button' does not say which button. |
| srv-turn_truth-3d5a | follow-up replies do not run actions: {what} | fail | fail | 'follow-up replies do not run actions' is internal wording and says nothing to do. |
| srv-turn_truth-6c63 | the denied command was not run again; no script ran in this reply | fail | pass | 'the denied command' and 'no script ran' are agent internals. |
| srv-turn_truth-f9f9 | the follow-up that was to fix this could not start | fail | fail | 'the follow-up that was to fix this could not start' names an internal step and no next step. |
