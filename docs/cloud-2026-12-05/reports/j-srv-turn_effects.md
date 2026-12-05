# J2 batch `turn_effects.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/turn_effects.py`: 51. Failed: 0. Not on a page (agent prompt, regex, header, API-only validation): 0. Passed: 51.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

_none_

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-turn_effects-ab25 | {kind}: not run. You asked a question, so nothing was changed; say what you want done and it will be done then | pass | pass | refusal for a question turn: says nothing was changed and what to say (the kind prefix is replaced by a plain label by _not_run before the page) |
| srv-turn_effects-e009 | not run | pass | pass | fallback when no reason is given; the line before it says what did not run |
| srv-turn_effects-48cd | Nothing was changed in this turn. | pass | pass | plain: states nothing changed |
| srv-turn_effects-99e9 | Did not run: | pass | pass | plain; names each action in words |
