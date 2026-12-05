# J2 batch `readiness.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/readiness.py`: 25. Failed: 4. Not on a page (agent prompt, regex, header, API-only validation): 5. Passed: 16.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-readiness-2c0d | Board check {drc['state']} | T1 | Builds 'Board check stale' and 'Board check partial'; the capture shows 'DRC: the board check is stale. the PcbDoc changed since this check…' (stale and partial are internal states, and the second sentence starts in lower case). | Board check out of date (the board changed after it ran) / Board check incomplete (the report was cut short) | yes: tests/acceptance/canaries/project.py, tests/acceptance/live/controls.py, tests/acceptance/live/pins.py, tests/acceptance/metrics/live_p0.py, tests/acceptance/metrics/live_themes.py, tests/acceptance/metrics/project.py |
| srv-readiness-e59b | the PcbDoc changed since this check: it says nothing about the file as it is now | T1, T2 | Followed after 'stale.' with a lower-case sentence and no action; 'says nothing about the file as it is now' is vague. | The PcbDoc changed after the last board check, so the check no longer applies. Press Check board. | no |
| srv-readiness-90c5 | the check report was not read in full, so the counts are a lower bound | T2 | Says the counts are a lower bound but not what to do. | The check report was cut short, so there may be more violations than counted. Press Check board again. | no |
| srv-readiness-e577 | the check gave no total | T2 | 'the check gave no total' with no action and no cause. | The board check did not report a violation count, so the board cannot be called clean. Press Check board again. | no |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-readiness-e59b | the PcbDoc changed since this check: it says nothing about the file as it is now | fail | fail | Followed after 'stale.' with a lower-case sentence and no action; 'says nothing about the file as it is now' is vague. |
| srv-readiness-90c5 | the check report was not read in full, so the counts are a lower bound | pass | fail | Says the counts are a lower bound but not what to do. |
| srv-readiness-e577 | the check gave no total | pass | fail | 'the check gave no total' with no action and no cause. |
| srv-readiness-2c0d | Board check {drc['state']} | fail | pass | Builds 'Board check stale' and 'Board check partial'; the capture shows 'DRC: the board check is stale. the PcbDoc changed since this check…' (stale and partial are internal states, and the second sentence starts in lower case). |
| srv-readiness-acba | the requirement rows could not be read: {conds[0].why} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-readiness-782d | Not made yet: the board check has {n} violation(s) JLC would reject ({rules}){part}. Fix them on the Layout page, or press Make anyway: the files are… | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
