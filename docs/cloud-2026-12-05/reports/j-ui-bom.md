# J1 batch: BOM (`ui/js/views/bom.js`, 259 rows)

Captures read: `led-chaser-bom-default-1366/1024` (png+txt), `Empty-Board-bom-default-1366` (empty state), `led-chaser-bom-supplier-unreachable-after-2s/15s/37s`, `led-chaser-toast-details-open`, `led-chaser-export-after-bom-jlc`, `Import-Test-bom-import-*`, `Import-Test-bom-empty-altium-linked`. G-numbers = `GLOSSARY.md`.
Acceptance metrics searched for each failed wording (`tests/acceptance/metrics/`, `tests/acceptance/live/`): none reads a failed BOM text, with the one exception noted in the last column. The oracle reads `unverified|not checked|not verified` only on the Outputs card (`live_ui.py:154`), not on the BOM page.

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| bom-1769 | "The pins agree with the library model of the part, but no datasheet pin table was compared with them (W14): check them or accept them." | T1, T4 | "(W14)" is an internal finding id; "check them or accept them" uses two verbs for the one step the button names (G2/G3). | "The pins agree with the library model, but nobody compared them with the datasheet pin table. Confirm the pins." | no |
| bom-639a | "Also saved in the project: checks/bom-import.md" | T1, T5 | Names a file path the user cannot open from the page. | "A copy of this report is saved in the project." (the Open report button already opens it) | no |
| bom-6c8a | "Verify pins" (Status chip) | T4 | The same step is "Confirm pins" on the DFM page and "Confirm all" here (G3); "verify" is a third word. | "Confirm pins" | `Confirm pins` is read on the DFM page only (`live_themes.py:156`, `live_ff.py`); this chip is not that line |
| bom-fe48 | "Not reviewed yet: verify or accept it." | T4 | review, verify and accept for one step (G2/G8). | "Not confirmed yet: confirm it or fix it." | no |
| bom-82d5 / bom-9548 | "Not reviewed yet." / "To review" | T4 | "review" where the rest of the page says confirm/verify. | "Not confirmed yet" / "To confirm" | no |
| bom-6898 / bom-071f / bom-fc18 | "Symbol and footprint verified." / "to verify (library)" / "…nobody has confirmed yet…accept or fix it" | T4 | verified / to verify / confirmed / accept all in three neighbouring texts for one state. | one verb: "Symbol and footprint confirmed." / "{n} to confirm (library)" / "…accept or fix it" → "confirm or fix it" | no |
| bom-a197 | "12 not checked" (header chip; tooltip bom-a142 says "Lines with no stock answer yet") | T1 | In the same header "12 to verify (library)" and every Status chip say "not checked" about pins; the chip does not say that this one means stock (capture 1366/1024). | "12 stock not checked" | no |
| bom-d77f / bom-6a04 | "Ref" (BOM table head) / "Refs" (import report head) | T4 | G5: the page elsewhere says "designators" ("4 designators", chat "Designators"). | "Designator" / "Designators" | no |
| bom-4b37 | "You checked these pins against a datasheet page (the same list as the pin-risk section of the DFM page)." | T4 | "pin-risk section" is not a name that appears on the DFM page (its heading is "Accepted risks", pins-463b) and these pins are confirmed, not accepted risks (G3). | "You confirmed these pins against a datasheet page. They are listed on the DFM page under Confirmed pins." (check heading on the DFM batch) | no |
| bom-5f3e | "Add an MPN to check stock." (and the column/tag text "MPN", bom-e3dc "No supplier lists exactly this MPN") | T1 | "MPN" is never spelled out on the page for a beginner (G6 mini-case). | "Add the manufacturer part number (MPN) to check stock." | no |
| bom-367d | "{n} lines without a part number were not looked up." (banner after Check stock, capture `…after-37s-1366`: "10 lines without a part number were not looked up.") | T2, T4 | Says 10 lines were skipped but not what to do; "part number" is not a column the BOM shows (the Part column shows "5.1k") and it is "MPN" elsewhere (G6). | "10 lines have no manufacturer part number (MPN), so they were not looked up. Add the MPN to a line, or ask the agent to propose parts." | no |
| bom-5082 | ". No LCSC number for {miss} (run Check stock)" | T4 | "LCSC number" here, "LCSC code" in bom-a3b4, bom-e94a, bom-5829. | "No LCSC code for {miss} (press Check stock)" | no |
| bom-c606 | "Code is another part" (Supply tag) | T1 | Which code? The tag alone does not say; only the tooltip bom-a3b4 does. | "LCSC code is another part" (bom-eb01 already says it) | no |
| bom-aad6 | "No BOM CSV found in the Altium project. Export one from Altium (Reports, Bill of Materials), then look again." | T3 | In capture `Import-Test-bom-import-drawer-only-unreadable-csv` a BOM file exists but is unreadable; the page still says none was found (S report). | "No readable BOM file found in the Altium project{, only: Broken-BOM.csv could not be read}. Export a new one from Altium (Reports › Bill of Materials), then press Look again." | no |
| bom-6a64 / import report row | `source_error` in the Finding column; "Could not read Broken.SchDoc: /home/user/pcb-advisor/local/fake-altium/Broken/Broken.SchDoc: …" (capture `Import-Test-bom-import-apply-ragged-csv-1366`) | T1 | A raw code and a full file path in the sentence the user has to read; no action named. | "Could not read the schematic Broken.SchDoc (file not found). Check that it is in the Altium project folder." and show a plain label instead of `source_error` | no |
| bom-ddcf | "Download, convert and generate the models, compile the IntLib in Altium and install it" | T1 | "IntLib" is a file type the page never explains. | "Download and convert the models, build the library in Altium and install it" | no |
| bom-3d28 | "The library build made no model for this part." | T2 | States the problem, names no action. | "…no model for this part. Pick another LCSC code, or press Build library again." (confirm which one the code supports) | no |
| bom-227a | "The footprint has errors, so it is not drawn, placed or made." | T2 | No action; the action is only in the header tooltip bom-e94a. | add: "Pick another LCSC code or let the tool generate the footprint." | no |
| bom-506c | "Could not find a datasheet URL: {res.error}" | T1, T2 | "URL" jargon, raw error appended, no next step (bom-05d6 has one). | "Could not find a datasheet for this part. Download the PDF yourself and add it in Sources." | no |
| bom-e1f1, bom-7379, bom-6037, bom-5748, bom-635c, bom-fe08, bom-e3f1 | "Approve them to add them to the BOM." / "{n} waiting for your approval" / "you approve them here" / "Approve it in the chat." (×3) | T4 | Approve/approval for taking the agent's proposal; every other page says Accept (G2). | "Accept them to add them to the BOM." / "{n} waiting for you" / "you accept them here" / "Accept it in the chat." | no (`project.py` only names "Approved proposal cards" in a metric title) |
| bom-3816 / bom-b076 | "23 parts" next to "12 lines" and "4 parts wait for your confirmation J1, U1, U2, D1–D10" (pins bar, capture) | T3, T4 | "parts" means pieces (23) in the header and lines (4 lines, 13 pieces) in the bar (G4). | header "12 lines · 23 pieces"; bar "4 lines wait for your confirmation" | no |

Total failed rows: 33 rows (the multi-id rows counted per id). Not failing on T5/T6: at 1024 the header chips and Status column fit (shot `led-chaser-bom-default-1024`); the Details block of the stock toast carries "Errno 111" but is not the main sentence (T1 judged on the main sentence only).

Passed: 259 − 33 = 226 of 259 rows (rows that are CSS classes, keys or one-word headings such as "Qty", "Models", "Supply", "Status" count as pass).

## Failure texts (toast / error / empty state / status / anything shown when something failed or is missing)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| bom-e05a | Checking stock… | pass | pass | progress toast |
| bom-b1d9 + bom-afe5 | "Stock was not checked" / "Check your connection, then press Check stock again." (toast, capture `toast-details-open`: "LCSC did not answer. Check your connection…") | pass | pass | Details carries "Network error: [Errno 111] Connection refused (1:40:52 PM)" but only after "Details" |
| bom-8fcc | Stock was not checked: {errs} did not answer ({errs}). Check your connection, then press Check stock again. | pass | pass | |
| bom-ba24 | {errs} did not answer. | pass | pass | |
| bom-751c / bom-2918 | "Some stock lookups failed" / "Press Check stock again to retry." | pass | pass | |
| bom-285c | Stock checked. {n} failed ({errs}: {errs}) | pass | pass | pair of counts not verified |
| bom-a67a | {errs} did not answer for {n}; the other answers are in the table. | pass | pass | |
| bom-a8db | Stock checked | pass | pass | |
| bom-43b2 | Stock was not checked: the lookup did not finish. Press Check stock to try again. | pass | pass | |
| bom-80b1 | Stock was not checked: no supplier answered for {n}. | pass | pass | next step is in the toast |
| bom-7eb2 | Stock check finished: {k} of {n} got an answer. | pass | pass | |
| bom-e121 | {failed} did not answer. | pass | pass | |
| bom-367d | {n} lines without a part number were not looked up. | FAIL (T4 "part number") | FAIL | see table above |
| bom-4e43 | No progress for {s} s. Still running: waiting for the suppliers to answer about {n}. You can keep waiting, or press Check stock again later. | pass | pass | |
| bom-775f | Checking stock: {n} sent to the suppliers, {s} s so far. | pass | pass | |
| bom-e2c7 + bom-5082 | "{name} exported. No LCSC number for X (run Check stock)" | FAIL (T4) | pass | "LCSC number" vs "LCSC code" |
| bom-89f9 | Download | pass | pass | |
| bom-635c / bom-fe08 / bom-e3f1 | Proposed … Approve it in the chat. | FAIL (T4) | pass | |
| bom-4280 + bom-13b1 | "Couldn't load alternatives: no answer" + Retry | pass | pass | "no answer" is vague but Retry is there |
| bom-5ac0 | Couldn't check the order: no answer | pass | pass | with Retry |
| bom-ba1b | Couldn't compare prices: no answer | pass | pass | with Retry |
| bom-f584 | No in-stock alternatives found. | pass | pass | nothing needed |
| bom-aad6 | No BOM CSV found in the Altium project… | pass | pass | T3 FAIL (see above) |
| bom-83d0 | Pick a BOM file first | pass | pass | |
| bom-05d6 | Couldn't download the datasheet ({res.error}). Open the link, save the PDF and add it in Sources. | risk: depends on `{res.error}` | pass | not checked what `res.error` holds |
| bom-506c | Could not find a datasheet URL: {res.error} | FAIL | FAIL | |
| bom-d381 + bom-d010 | "No parts yet" / "Or import the BOM you exported from Altium." | pass | pass | with "Propose parts from the idea" button |
| bom-d698 (capture `Empty-Board-bom-default`) | Confirm the idea first. The agent proposes the parts from it. | pass | pass | "Confirm the idea" is the button in the header; good |
| bom-5748 | The idea is confirmed. The agent proposes the parts from it, and you approve them here. | pass | pass | T4 "approve" (listed above) |
| bom-df6e | The last library build was interrupted when the app restarted. Altium may hold a half-built library: build again. | pass | pass | |
| bom-d8fc / bom-cf46 | "The library is not built yet… Press Build library." / "No symbol or footprint yet. Press Build library." | pass | pass | |
| bom-3d28 | The library build made no model for this part. | pass | FAIL | |
| bom-227a | The footprint has errors, so it is not drawn, placed or made. | pass | FAIL | |
| bom-5a6d | The linked datasheet could not be read by the tool, so the pins are not checked… confirm them, or attach a datasheet that can be read. | pass | pass | |
| bom-e3dc / bom-fa09 | No supplier lists exactly this MPN / No exact match | FAIL (MPN, see above) / pass | pass | |
| bom-b3ed / bom-1303 | No stock / No supplier has {q} in stock | pass | pass | |
| bom-5642 | No alternative | pass | pass | |
| bom-d1fa (×6) | "no answer" (error value in order/alts/compare) | pass | pass | shown inside "Couldn't X: no answer" with Retry |
| Capture: import report finding | `source_error` / "Could not read Broken.SchDoc: /home/user/pcb-advisor/local/fake-altium/Broken/Broken.SchDoc: …" | FAIL | FAIL | raw code and full path; no action |

Not verified: the texts of the stock toast in the success path (no live supplier); `{res.error}` content for datasheet fetch (server text, not read); whether "order-only swap" (bom-6e70) and "Alternative part proposed…" (bom-cee0), which are written as the reason of a ledger record, are visible to the user on any page (not looked for on the DFM/ledger captures here).
