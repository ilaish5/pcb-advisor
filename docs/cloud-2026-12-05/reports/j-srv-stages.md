# J2 batch `stages.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/stages.py`: 107. Failed: 4. Not on a page (agent prompt, regex, header, API-only validation): 0. Passed: 103.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-stages-c119 | Resolve the blocker | T2 | A button label that names no object ('the blocker'); the same label opens Schematic, DFM or Layout depending on the case. | Open Schematic / Open DFM / Open Layout (name the page the click goes to) | no metric reads this wording |
| srv-stages-c7a8 | {_plural()} missing from the netlist | T1 | 'open pin missing from the netlist' uses 'netlist' and mixes two ideas. | {n} pin(s) of the drawn symbols are not in the connection list yet | no metric reads this wording |
| srv-stages-96c8 | {_plural()} naming a pad the footprint does not have | T1 | 'netlist pin(s) naming a pad the footprint does not have' is internal jargon in a stage reason. | {n} pin(s) point to a pad the footprint does not have | no metric reads this wording |
| srv-stages-62cc | Readiness could not be worked out | T2 | 'Readiness could not be worked out' (the exception fallback) names no action. | Readiness could not be worked out. Press Check the board, or save a diagnostic report (Settings > Save diagnostic report). | no metric reads this wording |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-stages-3037 | No parts yet | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-3037-2 | No parts yet | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-5eef | {wrong} with the wrong LCSC code | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-3b8d | No schematic yet | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-c7a8 | {_plural()} missing from the netlist | fail | pass | 'open pin missing from the netlist' uses 'netlist' and mixes two ideas. |
| srv-stages-96c8 | {_plural()} naming a pad the footprint does not have | fail | pass | 'netlist pin(s) naming a pad the footprint does not have' is internal jargon in a stage reason. |
| srv-stages-2d19 | {list:fp[:8]}{' ...' if len(fp) > 8 else '}: footprint in error | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-3459 | Routed, board check not run | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-7500 | No board linked, so nothing to compare | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-0994 | , {gone} missing from the PcbDoc | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-e8c1 | {_plural()} below the JLC minimum{f', {gone} missing from the } | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-9551 | {_plural()} missing from the PcbDoc | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-216f | Routing angle audit: not read (the board file could not be read). | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-62cc | Readiness could not be worked out | pass | fail | 'Readiness could not be worked out' (the exception fallback) names no action. |
| srv-stages-c119 | Resolve the blocker | pass | fail | A button label that names no object ('the blocker'); the same label opens Schematic, DFM or Layout depending on the case. |
| srv-stages-7259 | Nothing generated yet | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-8e68 | No reports yet | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-d779 | items must be a list of {sheet, ref, num} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-stages-32e1 | net other than NC is only for /api/nc/mark with the listed pins | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
