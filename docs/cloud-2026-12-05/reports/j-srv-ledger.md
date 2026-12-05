# J2 batch `ledger.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/ledger.py`: 42. Failed: 10. Not on a page (agent prompt, regex, header, API-only validation): 4. Passed: 28.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-ledger-8a0b | The Findings list ({p.name}) cannot be read: {exc}. It was left as it is. | T1, T2 | The main sentence names a file and quotes the raw error, and gives no action. | Your Findings list cannot be read, so nothing was added and the list was left as it is. Save a diagnostic report (Settings > Save diagnostic report) and send it to the developer. | no metric reads this wording |
| srv-ledger-8148 | The Findings list ({p.name}) is damaged ({exc}). It was left as it is; copy the file somewhere safe and ask for help before adding anything, so no item is lost. | T1, T2, T5 | Names the file, quotes the raw error, and tells the user to copy a file and 'ask for help' without saying where or whom. | Your Findings list is damaged, so nothing was added and the list was left as it is. Save a diagnostic report (Settings > Save diagnostic report) and send it to the developer before adding anything. | no metric reads this wording |
| srv-ledger-fc3f | The Findings list ({p.name}) does not have the expected shape. It was left as it is. | T1, T2 | 'does not have the expected shape' is internal wording and there is no next step. | Your Findings list is not in a form this tool can read, so it was left as it is. Save a diagnostic report (Settings > Save diagnostic report) and send it to the developer. | no metric reads this wording |
| srv-ledger-52df | the design rule check could not run: {exc} | T2 | Ends with the raw exception and no action. | The board check could not run ({short reason}). Press Check board to try again. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-ledger-aeb2 | there is no board file linked to check | T2 | Says there is nothing to check but not how to get a board file linked. | No board file is linked, so there is nothing to check. Link an Altium project in Settings. | no metric reads this wording |
| srv-ledger-0513 | the design rule check report was not read in full | T2 | States the report was cut short, but not what to do. | The board check report was cut short, so the count may be too low. Press Check board again. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-ledger-f6b8 | re-checked on the file ({it['last_check']['sha256'][:}): {res['detail']} | T1 | A cut sha256 prefix in the visible history line is an internal id. | re-checked on the board file as it is now: {detail} | no metric reads this wording |
| srv-ledger-93f4 | a design rule check of the board file ({cur[:12]}) shows none left | T1 | Shows a 12-character hash as if it were a name. | a board check of the file as it is now shows none left | no metric reads this wording |
| srv-ledger-1e14 | the check did not run | T2 | 'the check did not run' gives no reason and no action. | The board check did not run. Press Check board to try again; if it fails again, save a diagnostic report (Settings > Save diagnostic report). | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-ledger-60a8 | Nothing in this reply was added to your Findings list. {exc} | T1, T2 | Appends the raw exception and gives no action. | Nothing in this reply was added to your Findings list ({short reason}). Ask the agent to add it again. | no metric reads this wording |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-ledger-0559 | No via in an SMD pad (ViasUnderSMD is Not allowed) | pass | pass | names the rule in words; the rule code in brackets is the Altium rule name |
| srv-ledger-67b7 | JLC makes via-in-pad only as filled and plated-over vias, which cost extra, and an open via in a pad wicks solder away. Put the thermal vias next to … | pass | pass | says what JLC does and what to do instead |
| srv-ledger-8a0b | The Findings list ({p.name}) cannot be read: {exc}. It was left as it is. | fail | fail | The main sentence names a file and quotes the raw error, and gives no action. |
| srv-ledger-8148 | The Findings list ({p.name}) is damaged ({exc}). It was left as it is; copy the file somewhere safe and ask for help before adding anything, so no it… | fail | fail | Names the file, quotes the raw error, and tells the user to copy a file and 'ask for help' without saying where or whom. |
| srv-ledger-fc3f | The Findings list ({p.name}) does not have the expected shape. It was left as it is. | fail | fail | 'does not have the expected shape' is internal wording and there is no next step. |
| srv-ledger-df48 | no finding {item_id} | n/a | n/a | n/a: raised in _find; only the agent's action or a hand-made API request calls it; no page control does |
| srv-ledger-e8ec | unknown kind {kind} | n/a | n/a | n/a: raised in add; only the agent's action or a hand-made API request calls it; no page control does |
| srv-ledger-72a3 | Changing a rule that has no violations clears nothing. The violations are in: {k} ({counts[k]}), …. | pass | pass | says why nothing clears and where the violations are |
| srv-ledger-52df | the design rule check could not run: {exc} | pass | fail | Ends with the raw exception and no action. |
| srv-ledger-aeb2 | there is no board file linked to check | pass | fail | Says there is nothing to check but not how to get a board file linked. |
| srv-ledger-0ba0 | no design rule check on the board file as it is now: press Check board | pass | pass | names the button 'Check board', which exists (previews.js) |
| srv-ledger-0513 | the design rule check report was not read in full | pass | fail | States the report was cut short, but not what to do. |
| srv-ledger-ca95 | the tool has no automatic check for this step. Accept it with a note of what you did, or leave it open. | pass | pass | says what to do (accept with a note, or leave open) |
| srv-ledger-c9cf | {item_id} is {it['state']}: nothing to check | pass | pass | plain; nothing to do |
| srv-ledger-2b1e | the board file has not changed since the last check: nothing to check again | pass | pass | nothing to do, said |
| srv-ledger-f6b8 | re-checked on the file ({it['last_check']['sha256'][:}): {res['detail']} | fail | pass | A cut sha256 prefix in the visible history line is an internal id. |
| srv-ledger-e9a0 | a reason is needed to accept a finding: say in a sentence why it is fine | pass | pass | says what is needed |
| srv-ledger-e0e3 | the fab may reject this: to accept it anyway, give the reason and confirm 'make anyway' | pass | pass | says why and what to confirm |
| srv-ledger-93f4 | a design rule check of the board file ({cur[:12]}) shows none left | fail | pass | Shows a 12-character hash as if it were a name. |
| srv-ledger-1e14 | the check did not run | pass | fail | 'the check did not run' gives no reason and no action. |
| srv-ledger-e31d | title required | n/a | n/a | n/a: raised in _post; only the agent's action or a hand-made API request calls it; no page control does |
| srv-ledger-1269 | ledger.track needs a title | n/a | n/a | n/a: raised in _action; only the agent's action or a hand-made API request calls it; no page control does |
| srv-ledger-60a8 | Nothing in this reply was added to your Findings list. {exc} | fail | fail | Appends the raw exception and gives no action. |
