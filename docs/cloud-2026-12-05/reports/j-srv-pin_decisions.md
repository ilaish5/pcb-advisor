# J2 batch `pin_decisions.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/pin_decisions.py`: 26. Failed: 0. Not on a page (agent prompt, regex, header, API-only validation): 8. Passed: 18.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

_none_

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-pin_decisions-4ac4 | no pin of this part is wired yet: there is nothing to confirm | pass | pass | Pin accept refusal: says no pin is wired yet so there is nothing to confirm. |
| srv-pin_decisions-5fb1 | you marked pin {pins} as wrong against the datasheet | pass | pass | Pin decision issue: says the user marked pin N as wrong against the datasheet. |
| srv-pin_decisions-11be | that is not the decision that was revoked | n/a | n/a | n/a: raised in restore; only the agent's action or a hand-made API request calls it; no page control does |
| srv-pin_decisions-d902 | line required | n/a | n/a | n/a: raised in _get; only the agent's action or a hand-made API request calls it; no page control does |
| srv-pin_decisions-d397 | no BOM line {key} | n/a | n/a | n/a: raised in _get; only the agent's action or a hand-made API request calls it; no page control does |
| srv-pin_decisions-f781 | no BOM line {body.line} | n/a | n/a | n/a: raised in _post; only the agent's action or a hand-made API request calls it; no page control does |
| srv-pin_decisions-5187 | a reason is needed to accept a risk: say in a sentence why it is fine | n/a | n/a | n/a: raised in _post; only the agent's action or a hand-made API request calls it; no page control does |
| srv-pin_decisions-b819 | confirm required: this accepts every remaining part at once | n/a | n/a | n/a: raised in _post; only the agent's action or a hand-made API request calls it; no page control does |
| srv-pin_decisions-d902-2 | line required | n/a | n/a | n/a: raised in _post; only the agent's action or a hand-made API request calls it; no page control does |
| srv-pin_decisions-f781-2 | no BOM line {body.line} | n/a | n/a | n/a: raised in _post; only the agent's action or a hand-made API request calls it; no page control does |
