# J1 batch: Rules + constraints (`ui/js/views/rules.js` 185 rows, `ui/js/views/constraints.js` 49 rows = 234 rows)

Captures read: `led-chaser-rules-default-1366`, `final-e2e-4l-rules-default-1366`, `Import-Test-rules-altium-linked-1366`, `led-chaser-idea-default-1366` (the "Board constraints" block is on the Idea page). No capture shows a rules diff with a linked board (no Altium), so the diff table texts are judged from code. G-numbers = `GLOSSARY.md`. I searched `tests/acceptance/` for each failed wording; none matched, except that `live_themes.py`/`live_ui.py` do not read Rules page text (the oracle's R-metrics read `.RUL` files and the rules JSON, not the page words).

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| rules-2170, rules-ba85 (capture: chip and banner both on the page) | "No board linked" / "No board linked. Link a project in Settings to compare its rules." | T4 | The same state is "No PCB linked" on Layout and "not linked to an Altium project" on Schematic (G10); here it also says "board" for what the button calls a project. | "No Altium project linked. Link one in Settings to compare its rules." | no |
| header of Rules, Layout (captures `led-chaser-rules-default`, `…layout-default`, `Import-Test-rules-altium-linked`) | "Review the BOM" / "Confirm the idea" shown beside "Next: Outputs" / "Next: Rules" | T2 | Two different next steps at the same time (the server's blocker and the page's own Next button), and "Next: Outputs" is offered while the idea is not confirmed. | show the one blocking step first ("Confirm the idea") and hide "Next: Outputs" until it is done | no (the oracle checks the Outputs nav dot, U7; not this button) |
| capture `led-chaser-rules-default`, Description column | "Copper to copper. JLC absolute minimum 0.1 mm (1-2 layer, 1 oz) [P1, P3] is the fab floor; JLCDFM flags Danger below 4 mil and Warning below 6 mil, so the preset is 6 mil." | T1 | "[P1, P3]" are internal citation ids, "JLCDFM" and "Danger/Warning" are not explained here; one sentence carries four numbers. (Not in `texts.tsv`: the text comes from the preset data at run time.) | "Copper to copper. JLC's minimum is 0.1 mm (4 mil); JLC's checker warns below 6 mil, so the preset is 6 mil. Source: JLC capabilities page." | no |
| rules-f700, rules-ee57 | "Keep as an open item" / "Added to the open items." | T4 | The same action is "Add to my list" in the Findings card (ledger-d6f5) and "Findings list" in its tooltip (ledger-c0ea): three names (G9). | "Add to my list" / "Added to your list." | no |
| constraints-4310 | "Agree to this constraint" (tooltip of Accept) | T4 | Accept button, Agree tooltip (G2). | "Accept this constraint" | no |
| constraints-5c36 | "Placement is blocked: {n} constraints name no one part" / "Requirements no constraint holds" | T1 | Broken wording ("name no one part"; the second is not a sentence). | "Placement is blocked: {n} constraint(s) do not say which part they are about. Pick the part for each." / "Requirements that no board constraint covers yet" | no |
| rules-4813 | "the server did not answer" (inside "Couldn't load the design rules: …") | T1 | "the server" is the app; no cause or action beyond the Retry button. | "Couldn't load the design rules. Press Retry." | no |
| rules-bdb4 | "No answer." (calculator error) | T1 | No subject; the sibling rules-6b48 says "The calculator did not answer. Try again." | "The calculator did not answer. Try again." | no |
| rules-2683 | "outside IPC-2221 range" | T1 | Cites a standard number as the whole message. | "Too large for the formula used (IPC-2221). Check the current." | no |

Failed rows: 10 rows (+1 capture-only row). Not failing: T6 (the Rules table at 1366 shows all five columns; the Description column wraps). Rule kind names that appear as data ("RoutingVias", "MinimumAnnularRing_PTH", "IsPad") are Altium's own rule and query names and appear next to the plain "Rule/Scope" headers; judged as acceptable for the Altium user the page targets, listed here so the orchestrator can decide.
Passed: 234 − 10 = 224 of 234 rows.

## Failure texts (errors, toasts, empty states)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| rules-3fbb + rules-4813 + rules-11ed | Couldn't load the design rules: the server did not answer [Retry] | FAIL (mild) | pass | |
| rules-3137 | Reading the design rules | pass | pass | |
| rules-ba85 | No board linked. Link a project in Settings to compare its rules. | FAIL (T4) | pass | Settings button present |
| rules-a135 | No rules found on the board. | pass | FAIL | no action ("Apply the rules in Altium") |
| rules-7106 | Every rule matches the JLC preset or is stricter. | pass | pass | nothing needed |
| rules-4510 | No extra rules yet. Rules you add here go into every .RUL you download. | pass | pass | |
| rules-ef17 | No supply nets in the netlist yet. Add a net below. | pass | pass | |
| rules-914c | No standards available. | pass | FAIL | no reason, no action |
| rules-683f | Not offered, because Apply rules in Altium cannot write them to the board: {kinds}. Add such a rule in Altium (Design, Rules). [Keep as an open item] | pass | pass | |
| rules-c8f9 | Enter a net and its current. | pass | pass | |
| rules-8246 | Enter a name for the rule. | pass | pass | |
| rules-0a00 | Tick at least one rule to add. | pass | pass | |
| rules-a4d1 | Added {n} rule(s) to the extra rules. | pass | pass | |
| rules-ee57 | Added to the open items. | FAIL (T4) | pass | |
| rules-8154 | Enter a number above zero in every field. | pass | pass | |
| rules-6b48 | The calculator did not answer. Try again. | pass | pass | |
| rules-bdb4 | No answer. | FAIL | FAIL | |
| rules-9d45 | Check this: (calculator warning) | pass | pass | what follows names the value |
| rules-522c | {n}: DRC and outputs use Altium's defaults for these. Apply the rules in Altium again. | pass | pass | |
| constraints-36b4 | Give the hole size and its distance from the corners in mm | pass | pass | |
| constraints-6dc7 | Holes added: Save the idea to keep them | pass | pass | |
| constraints-83a6 | Holes and keep-outs are placed as parts. When the Altium Update PCB offers to remove them, answer No. | pass | pass | T5 mild: the user answers a prompt in another program; unavoidable |
| constraints-5c36 | Placement is blocked: {n} constraints name no one part | FAIL | pass | |

Not verified: the diff table with a linked board (no Altium here); what the Description cites mean beyond the capture text ("[P1, P3]" are assumed to be the references listed under "Source" in the JLC chip); the Calculators tab results; any text in a state with an engine answer.
