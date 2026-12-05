# J2 batch `stages.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/stages.py`: 107. Failed: 4. Not on a page (agent prompt, regex, header, API-only validation): 2. Passed: 101.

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
| srv-stages-3037 | No parts yet | pass | pass | Stage reason 'No parts yet' beside the next-step chip 'Propose the parts'; true on a new project. |
| srv-stages-3037-2 | No parts yet | pass | pass | Same reason when the idea is not confirmed; the chip says Confirm the idea. |
| srv-stages-5eef | {wrong} with the wrong LCSC code | pass | pass | Stage count '{n} with the wrong LCSC code': counts lines whose supplier match is another part; the BOM page shows the same lines. |
| srv-stages-3b8d | No schematic yet | pass | pass | Stage reason 'No schematic yet' with the chip 'Draw in Altium'. |
| srv-stages-c7a8 | {_plural()} missing from the netlist | fail | pass | 'open pin missing from the netlist' uses 'netlist' and mixes two ideas. |
| srv-stages-96c8 | {_plural()} naming a pad the footprint does not have | fail | pass | 'netlist pin(s) naming a pad the footprint does not have' is internal jargon in a stage reason. |
| srv-stages-2d19 | {list:fp[:8]}{' ...' if len(fp) > 8 else '}: footprint in error | pass | pass | Draft summary: lists the parts whose footprint is in error (first 8) and says so; the matching fix text is in store fb95. |
| srv-stages-3459 | Routed, board check not run | pass | pass | Stage reason 'Routed, board check not run' beside the chip 'Check the board' (button label on the page is 'Check board'). |
| srv-stages-7500 | No board linked, so nothing to compare | pass | pass | Rules stage reason 'No board linked, so nothing to compare': the Rules page shows the same with a Settings button (rules.js:401). |
| srv-stages-0994 | , {gone} missing from the PcbDoc | pass | pass | Fragment ', N missing from the PcbDoc' of e8c1; N equals the 'missing from the PcbDoc' count on the Rules header (rules.js:84). |
| srv-stages-e8c1 | {_plural()} below the JLC minimum{f', {gone} missing from the } | pass | pass | Rules stage reason: counts rules below the JLC minimum and rules missing from the PcbDoc; matches the Rules page tiles. |
| srv-stages-9551 | {_plural()} missing from the PcbDoc | pass | pass | Rules stage reason: counts rules missing from the PcbDoc; matches rules.js:84. |
| srv-stages-216f | Routing angle audit: not read (the board file could not be read). | pass | pass | Routing-audit notice: says the audit was not read because the board file could not be read; informational, nothing the user can do beyond the board check. |
| srv-stages-62cc | Readiness could not be worked out | pass | fail | 'Readiness could not be worked out' (the exception fallback) names no action. |
| srv-stages-c119 | Resolve the blocker | pass | fail | A button label that names no object ('the blocker'); the same label opens Schematic, DFM or Layout depending on the case. |
| srv-stages-7259 | Nothing generated yet | pass | pass | Stage reason 'Nothing generated yet' with the chip 'Generate outputs'. |
| srv-stages-8e68 | No reports yet | pass | pass | Stage reason 'No reports yet' with the chip 'Add a DFM report'. |
| srv-stages-d779 | items must be a list of {sheet, ref, num} | n/a | n/a | API only: /api/nc/mark is posted by the Mark NC buttons (pins.js) with items built from the listed pins. |
| srv-stages-32e1 | net other than NC is only for /api/nc/mark with the listed pins | n/a | n/a | API only: same endpoint; the buttons never send a net other than NC. |
