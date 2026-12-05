# J1 batch: DFM page + pins + findings ledger (`ui/js/views/checks.js` 227 rows, `ui/js/views/pins.js` 73, `ui/js/views/ledger.js` 46 = 346 rows)

Captures read: `led-chaser-dfm-default-1366`, `final-e2e-4l-dfm-default-1366`, `led-chaser-confirmpins-dialog-open-1366` (the dialog itself is not in the txt: only the page behind it; the dialog texts are judged from code), `final-e2e-4l-outputs-default-1366` (Checked by you / Revoke block), `led-chaser-bom-default-1366` (Findings card). G-numbers = `GLOSSARY.md`.

**Oracle on these texts** (searched before proposing): `live_ff.py` F-F(a) clicks a `Confirm pins` button on the DFM page and expects a datasheet page; `live_themes.py:156` counts lines equal to `Confirm pins` (each part row must keep that exact label) and `:82` reads `accepted risks (N)` on Outputs; `project.py` W36/U5 read accepted risks and the ledger by id from the exported README/order manifest (data, not these labels). I did not touch `Confirm pins`, `Accepted risks`, `Revoke`.

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| pins-7663, pins-775b, pins-7c54, pins-9747, pins-1347, pins-87e7 (capture: "Confirm all (4)" over "4 parts wait for your confirmation J1, U1, U2, D1–D10") | "Confirm all (4)" / tooltip "Accepts the pins of every part named here as they are drawn. Each stays listed as an accepted risk" / toast "Pins confirmed", "{n} confirmed" | T3, T4 | The button and the toast say "confirm(ed)", but pressing it without a datasheet check creates accepted risks (the tooltip and the Outputs list say so); "confirmed" over-states what was checked (G3). | button "Accept all (4) without a datasheet check"; toast "{n} accepted as risks"; keep "Confirm pins" for the per-part button that opens the datasheet page | `Confirm pins` is read; "Confirm all" and the toasts are not (searched `Confirm all`, `Pins confirmed`: no match in `tests/acceptance/`) |
| pins-44cf, pins-8b57, pins-8b57-2 | "Accept {refs} on your word?" | T1 | An idiom; does not say what is accepted (the pins) or what follows. | "Accept the pins of {refs} without a datasheet check?" | no |
| pins-c39f | "Decision revoked: the pins are unverified again; the order gate counts this part again" | T1 | "the order gate" is an internal term. | "Decision revoked: the pins are unverified again and count in the Before you order card." | no (the oracle's U7 reads the card's counts, not this toast) |
| pins-5f50, pins-0b04 | "Couldn't put the decision back." / "Could not verify the pins" | T2 | Failure with no reason and no next step. | "Couldn't restore the decision: {reason}. Press Revoke again, or confirm the pins." / "Could not check the pins against the datasheet: {reason}. Open the datasheet and confirm them yourself." | no |
| pins-ca70 | "…its file is not on this computer, so there is no page to compare with. Attach the file on the Sources page." | T4 | "Attach" where Sources says "Upload file"/"Add" (G6). | "Upload the file on the Sources page (Add › Upload file)." | no |
| checks-3253, checks-3974, checks-e32b, checks-5bcb, checks-7318 (+ constraints-38ed, constraints-b4e4 in the rules batch) | "By design" (verdict) vs "Intended" (button), "Marked intended", "hide it until the finding changes" | T4 | One decision, two names on one page: the DFM table says "By design", the Design review list says "Intended" (G2). | "By design" everywhere ("Mark by design", "Marked by design") | no |
| checks-f7ee, checks-8cea, checks-8d49 | "…waiting for approval" / "Waits for your approval in the BOM" / "…approve or add each part in the BOM." | T4 | Approve (G2); the BOM button wording would become Accept. | "waiting for you to accept" / "Waits for you in the BOM" / "…accept or add each part in the BOM." | no |
| checks-d4a3, checks-7b93, checks-0078 | "The advisor never asks for your password." / "The advisor looks there when you come back to this window." / "The advisor prepares the files and picks up the report…" | T4 | "advisor" is a fourth name for the program next to agent, tool and app (G1, G20). | "This app never asks for your password." / "This app looks there…" / "This app prepares the files…" | no |
| checks-7e09, checks-2324 | "The finding could not be marked." / "The report could not be made." | T2 | No reason, no next step. | "…could not be marked: {reason}. Try again." | no |
| checks-a595 | "Not checked for mask webs, copper to NPTH and copper to the edge: {list}." | T1 | PCB-fab jargon (mask webs, NPTH) in the main sentence. | "These checks were not run: solder-mask slivers, copper to non-plated holes, copper to the board edge." | no |
| checks-f963 | "The folder {r.folder} does not exist. Add the report from a file instead." | T2, T4 | No button called "from a file"; the button is "Upload report". | "…does not exist. Press Upload report and pick the file." | no |
| checks-d141, checks-782e, checks-fe5f | "Get the zip" / "Get the Gerber zip" / "Make it again" | T4 | Outputs uses "Make again" and "Gerber zip"; the same file is "get", "make", "write" (G7). | "Make the Gerber zip" / "Make it again" | no |
| srv-store-60f2 + srv-store-1186 (capture `led-chaser-dfm-default`, under "Get the Gerber zip") | "Not made yet: the board was never checked: no route or design rule check of the PcbDoc is on record. Next: press Route board, or route by hand in Altium and press Check board." | T2 | Names buttons "Route board" and "Check board" that are on the Layout page, not this one, and does not say so. | "…Next: open Layout and press Route board (or route in Altium and press Check board)." | no |
| srv-store-0e5b (capture `final-e2e-4l-dfm-default`, U3) | "checked before evidence records existed: press Re-check datasheets to verify the pins again" | T1 | "evidence records" is an internal term; the button on the page says "Check datasheets" in other rows (checks-a3da) and "Re-check datasheets" in this one (checks-13e8). | "checked by an older version: press Re-check datasheets" | no |
| srv-pintable-520f (capture `final-e2e-4l-dfm-default`, U1) | "accepted on 2026-11-27, pins changed since: STM32F411CEU6.pdf is linked, but its pins could not be checked against it: U1: no pin table of the datasheet lists this part's pins (the best names 6 of its 49): a pin diagram, a function table or a partial list is not compared" | T1 | One 60-word sentence with file name, designator and "best names 6 of its 49". | "Pins accepted on 2026-11-27 have changed since. STM32F411CEU6.pdf has no pin table the tool can read, so the pins were not compared." | no |
| ledger-a2bd, ledger-bcac | tooltips "Say in a sentence what you did…" / "You say in a sentence why this is fine." | T2 | The dialog that follows is a pick list ("Pick what you did", ledger-0ccf; "Pick why it is fine", ledger-c397), not a sentence. | "Pick what you did; it is kept with the outputs." | no |
| ledger-a8f5, ledger-b78e | "JLC may refuse or change the board because of this finding. Make it anyway?" / "Make it anyway" | T4 | The action is accepting a finding with a reason; "Make anyway" means generating files on Outputs. | "Accept this finding anyway?" / "Accept anyway" | no |
| ledger-ebed | "The check could not run: {e.message}" | T2 | Raw message, no next step. | "The check could not run. Press Done, check again to retry." | no |
| ledger-c0ea | "Keeps this on your Findings list so it is not forgotten" (tooltip of "Add to my list") | T4 | "my list" vs "Findings list" vs rules-f700 "open item" (G9). | "Keeps this on your list so it is not forgotten" | no |

Failed rows: 40 ids. Not failing on T6: DFM header chips fit at 1366 (`final-e2e-4l-dfm-default-1366`); the "Change datasheet" dropdown lists every file (22 names) on every part row, which is noise rather than a clipping failure. The "Real issue" verdict (checks-28ce, checks-7b53) is the one place the word issue is used for a verdict and the chat uses it the same way: judged consistent, not a T4 failure (the glossary G9 note is adjusted accordingly).
Passed: 346 − 40 = 306 of 346 rows.

## Failure texts (toasts, errors, empty states, blocked/missing states)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| checks-8a63 | Couldn't reach the app. Check that it is still running. | pass | pass | (T5 mild: the user checks the app) |
| checks-4f60 (×5) | no answer (inside "Couldn't load …: no answer" + Retry) | pass | pass | |
| checks-1d93 / checks-d7d1 / checks-9ff4 | Couldn't load the findings / the report slices / make the zip | pass | pass | with Retry |
| checks-2324 | The report could not be made. | pass | FAIL | |
| checks-7e09 | The finding could not be marked. | pass | FAIL | |
| checks-6c41 | Datasheets checked: nothing new was found. | pass | pass | |
| checks-3146 | The datasheet check did not answer. Try again. | pass | pass | |
| checks-f963 | The folder … does not exist. Add the report from a file instead. | pass | FAIL | wrong button name |
| checks-c35c | That report is already added. | pass | pass | |
| checks-5dba / checks-7b39 | No new JLCDFM report in Downloads (yet). | pass | pass | nothing wrong |
| checks-11ac + checks-82bc + checks-71fd | Nothing is listed for this report yet. / No findings listed yet / Ask the agent to list them | pass | pass | |
| checks-7c75 + checks-9267 | No {kind} report yet / Upload the {kind} report from jlcdfm.com, or one report that covers both. | pass | pass | |
| checks-4f6d + checks-1c10 | JLC's own verdict needs your sign-in. The tool cannot fetch it. Upload the Gerbers … add that PDF here with Upload report. | pass | pass | T5 unavoidable (sign-in), button named |
| checks-9128 / checks-7318 / checks-427e | Removed … (Undo) / Marked intended / Shown again | pass | pass | T4 on "intended" |
| pins-447c | Nothing to confirm yet: no pin of {refs} is wired. It is asked about once a pin is connected. | pass | pass | |
| pins-ecdd | Page {n} is past the last page of {doc} ({m} pages): pick a page inside the datasheet | pass | pass | |
| pins-105c | Marked pin {pins} as wrong: the part stays in the list | pass | pass | |
| pins-87e7 + pins-1347 | Pins confirmed / {n} confirmed | pass | pass | T3 FAIL when no datasheet (above) |
| pins-c39f | Decision revoked: … the order gate counts this part again | FAIL | pass | |
| pins-5f50 | Couldn't put the decision back. | pass | FAIL | |
| pins-0351 | Decision restored: the part is checked again | pass | pass | |
| pins-0b04 | Could not verify the pins | pass | FAIL | |
| pins-47c0 / pins-efcf | The text of this datasheet cannot be read by the tool / {why}. Look at the page yourself. | pass | pass | |
| pins-ca70 | The datasheet {name} is linked but its file is not on this computer… | pass | pass | T4 "Attach" (above) |
| ledger-3b42 | {id} closed: the file was checked again. | pass | pass | |
| ledger-ebed | The check could not run: {message} | FAIL (raw message) | FAIL | |
| ledger-aa61 | Do not do this: it breaks a rule of this tool ({rule}). {why} | risk: `{rule}` may be an id | pass | not seen in a capture |
| ledger-611d | No more detail. | pass | pass | |
| capture `final-e2e-4l-dfm-default` (U3) | checked before evidence records existed: press Re-check datasheets… | FAIL | pass | |
| capture `led-chaser-dfm-default` | J1: no datasheet linked, the pin numbers and names were never verified / …the pins are from the agent until the datasheet is fetched and checked, or you confirm them | pass | pass | |

Not verified: the Confirm-pins dialog body (not in the txt capture); the "Both in one report" / "Find my report" flows (need a JLC report); the order (Boards, assembly checkbox) texts beyond the code; ledger text for `{it.conflict.rule}`; the DFM table with real findings (the frozen project has no triaged rows in these captures).
