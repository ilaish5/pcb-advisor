# J2 batch `readiness.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/readiness.py`: 25. Failed: 5. Not on a page (agent prompt, regex, header, API-only validation): 5. Passed: 15.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-readiness-2c0d | Board check {drc['state']} | T1 | Builds 'Board check stale' and 'Board check partial'; the capture shows 'DRC: the board check is stale. the PcbDoc changed since this check…' (stale and partial are internal states, and the second sentence starts in lower case). | Board check out of date (the board changed after it ran) / Board check incomplete (the report was cut short) | no metric reads this wording |
| srv-readiness-e59b | the PcbDoc changed since this check: it says nothing about the file as it is now | T1, T2 | Followed after 'stale.' with a lower-case sentence and no action; 'says nothing about the file as it is now' is vague. | The PcbDoc changed after the last board check, so the check no longer applies. Press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-readiness-90c5 | the check report was not read in full, so the counts are a lower bound | T2 | Says the counts are a lower bound but not what to do. | The check report was cut short, so there may be more violations than counted. Press Check board again. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-readiness-e577 | the check gave no total | T2 | 'the check gave no total' with no action and no cause. | The board check did not report a violation count, so the board cannot be called clean. Press Check board again. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-readiness-acba | the requirement rows could not be read: {conds[0].why} | T2 | 'the requirement rows could not be read: {why}' shows a raw reason and no action. | The requirement conditions could not be read ({short reason}). Open the Layout page and press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-readiness-e59b | the PcbDoc changed since this check: it says nothing about the file as it is now | fail | fail | Followed after 'stale.' with a lower-case sentence and no action; 'says nothing about the file as it is now' is vague. |
| srv-readiness-90c5 | the check report was not read in full, so the counts are a lower bound | pass | fail | Says the counts are a lower bound but not what to do. |
| srv-readiness-e577 | the check gave no total | pass | fail | 'the check gave no total' with no action and no cause. |
| srv-readiness-2c0d | Board check {drc['state']} | fail | pass | Builds 'Board check stale' and 'Board check partial'; the capture shows 'DRC: the board check is stale. the PcbDoc changed since this check…' (stale and partial are internal states, and the second sentence starts in lower case). |
| srv-readiness-acba | the requirement rows could not be read: {conds[0].why} | pass | fail | 'the requirement rows could not be read: {why}' shows a raw reason and no action. |
| srv-readiness-782d | Not made yet: the board check has {n} violation(s) JLC would reject ({rules}){part}. Fix them on the Layout page, or press Make anyway: the files are… | pass | pass | Outputs refusal: says N violations JLC would reject, lists the rules, and names 'the Layout page' and 'Make anyway' (a real button, outputs.js). |
