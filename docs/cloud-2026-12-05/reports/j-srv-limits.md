# J2 batch `limits.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/limits.py`: 51. Failed: 7. Not on a page (agent prompt, regex, header, API-only validation): 4. Passed: 40.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-limits-63a2 | There is no Compile or ERC step: the tool cannot prove the drawn connectivity in Altium. | T3 | L11 says there is no Compile or ERC step, but the Schematic page has a 'Check in Altium' button (altium.run_erc, 'Altium is running its own electrical rules check (Compile)'). | Altium's Compile and electrical rules check run only from the Schematic page button Check in Altium; the tool cannot prove the drawn connectivity beyond what that check reports. | no metric reads this wording |
| srv-limits-7eed | In Altium run Project > Compile and read the Messages panel, then fix or accept what it lists. | T2 | Sends the user to Altium's menu when a button in the page does it (Check in Altium on Schematic). | Press Check in Altium on the Schematic page, then fix or accept what it lists. | no metric reads this wording |
| srv-limits-1ca6 | Choose the layer count in the Idea; Place and Route add the inner layers. | T2 | 'Place and Route' are not button labels; the buttons are Place parts and Route board. | Choose the layer count on the Idea page; Place parts and Route board then add the inner layers. | no metric reads this wording |
| srv-limits-b766 | The tool cannot make a README: the outputs do not include one. The order note IS generated: exports/<project>_order-note.md, beside the Gerber zip, listing the layer cou… | T1 | Shows a literal '<project>' placeholder and a file path in the main sentence. | The tool cannot make a README, but it does write an order note next to the Gerber zip (file ending _order-note.md), listing the layer count, the via mask state read from the Gerbers, and every finding, accepted risk, requirement and open board check item by id. | no metric reads this wording |
| srv-limits-0327 | Use the generated order note; a README you write yourself. | T1 | Broken sentence: 'a README you write yourself.' | Use the generated order note; write a README yourself if you need one. | no metric reads this wording |
| srv-limits-080f | The drawer does not draw ports or wires between sheets; a circuit that needs more than one sheet is refused with a plan. | T1 | 'The drawer does not draw ports…': on this page 'drawer' is the side panel (BOM import drawer); the sentence means the schematic drawing tool. | The tool does not draw ports or wires between sheets; a circuit that needs more than one sheet is refused with a plan. | no metric reads this wording |
| srv-limits-abe0 | Save the PDF from your browser and add the file with Add file. | T2 | The Ledger panel 'What the tool does not do here' shows this text without a button; the Sources page button is 'Upload file' (pages.js:183), 'Add file' exists only inside the refusal banner. | Save the PDF from your browser and add it on the Sources page with Upload file. | no metric reads this wording |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-limits-9449 | The server could not download the document (the site may block automatic downloads, ask for a sign-in, or be unreachable). | pass | pass | Limit L01: says the server could not download the document and three possible reasons; the 'instead' sentence gives the action. |
| srv-limits-abe0 | Save the PDF from your browser and add the file with Add file. | pass | fail | The Ledger panel 'What the tool does not do here' shows this text without a button; the Sources page button is 'Upload file' (pages.js:183), 'Add file' exists only inside the refusal banner. |
| srv-limits-b1de | These kinds go into the downloaded .RUL file, but 'Apply rules in Altium' cannot write them to the board yet. | pass | pass | Limit text: says the kinds go into the downloaded .RUL file and 'Apply rules in Altium' (a real button, previews.js:344) cannot write them yet. |
| srv-limits-b10f | plane ?clearance\|differential pair rule\|DiffPairsRouting\|kind of rule cannot be written | n/a | n/a | n/a: raised in module code; only the agent's action or a hand-made API request calls it; no page control does |
| srv-limits-115d | JLC shows its DFM verdict only after you sign in on their site, so the tool cannot fetch it. | pass | pass | Limit text: says JLC shows its verdict only after sign-in, so the tool cannot fetch it; the 'instead' row gives the steps. |
| srv-limits-1ca6 | Choose the layer count in the Idea; Place and Route add the inner layers. | pass | fail | 'Place and Route' are not button labels; the buttons are Place parts and Route board. |
| srv-limits-c8f0 | The pin checker cannot read this datasheet's pin table, so these pins stay 'not checked' until you confirm them. | pass | pass | Limit text: says the pin checker cannot read the pin table so pins stay 'not checked' until confirmed. |
| srv-limits-4211 | The placer places the whole board; it cannot put one part next to one pin or move a single part. | pass | pass | Limit text: says the placer places the whole board and cannot move one part; 'instead' says move it in Altium. |
| srv-limits-9151 | The tool cannot tent vias, edit a pad or its mask opening, move silkscreen, or delete a rule in Altium. | pass | pass | Limit text: lists what the tool cannot do in Altium (tent vias, edit pads, move silk, delete rules). |
| srv-limits-080f | The drawer does not draw ports or wires between sheets; a circuit that needs more than one sheet is refused with a plan. | fail | pass | 'The drawer does not draw ports…': on this page 'drawer' is the side panel (BOM import drawer); the sentence means the schematic drawing tool. |
| srv-limits-63a2 | There is no Compile or ERC step: the tool cannot prove the drawn connectivity in Altium. | pass | pass | L11 says there is no Compile or ERC step, but the Schematic page has a 'Check in Altium' button (altium.run_erc, 'Altium is running its own electrical rules check (Compile)'). |
| srv-limits-7eed | In Altium run Project > Compile and read the Messages panel, then fix or accept what it lists. | pass | fail | Sends the user to Altium's menu when a button in the page does it (Check in Altium on Schematic). |
| srv-limits-b766 | The tool cannot make a README: the outputs do not include one. The order note IS generated: exports/<project>_order-note.md, beside the Gerber zip, l… | fail | pass | Shows a literal '<project>' placeholder and a file path in the main sentence. |
| srv-limits-0327 | Use the generated order note; a README you write yourself. | fail | pass | Broken sentence: 'a README you write yourself.' |
| srv-limits-5ded | There is no incremental update: changing one part means redrawing the sheet, which replaces what is drawn. | pass | pass | Limit text: says changing one part means redrawing the sheet, which replaces what is drawn. |
| srv-limits-9af1 | no limit {lid} | n/a | n/a | n/a: raised in _post; only the agent's action or a hand-made API request calls it; no page control does |
