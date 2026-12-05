# J1 batch: Outputs (`ui/js/views/outputs.js`, 153 rows)

Captures read: `led-chaser-outputs-default-1366/1024`, `final-e2e-4l-outputs-default-1366`, `Import-Test-outputs-altium-linked`, `…-altium-step-clicked-on-linux`, `…-generate-in-altium-clicked-after-3s/8s`, `led-chaser-export-menu-open`, `led-chaser-export-after-bom-jlc`. G-numbers = `GLOSSARY.md`.

**Oracle on this page (read before judging)**: `live_ui.py` U7 needs the nav dot not green with open items and a card "Before you order" listing each open count with a link; it matches `DRC`, `unverified|not (checked|verified)` and the count of unverified parts (`live_ui.py:154-160`); `live_themes.py:82` reads `accepted risks (N)`; `live_ui.py` F-I(f) needs the Outputs file table and the full export path visible at 1366x768 (the header path `…/exports` must stay). I did not propose changes to those words; rows where a proposal touches them say so.

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| outputs-8625 (capture `led-chaser-outputs-default-1366`) | "0 open conditions: every confirmed requirement is met on the measured board." | T3 | In the same screen "Not started yet: the board has not been placed, routed or checked": there is no measured board, so "met" is false. | "Requirements cannot be checked yet: the board is not placed." | The card must keep the word "open" count and a link (U7); the sentence is free |
| outputs-9d5e, outputs-d64a, outputs-9416 | "{n} open conditions: requirements not met or not measured on this board" | T4 | "conditions" is a new word for requirements and constraints (G11). | "{n} requirements not met or not measured yet" | `live_ui.py` U7 looks for the count and the link, not "conditions" (checked) |
| outputs-d466, outputs-29d0 (capture: "DRC: the board check is not checked. no design rule check of the PcbDoc is on record" / "…is stale. the PcbDoc changed since this check…") | "DRC: the board check is {state}. {why}" | T1 | "the board check is not checked" is circular; the second sentence starts lower-case; "PcbDoc" and "DRC" appear unexplained on the card. | "Board check (DRC): not run yet. Press Check board in Layout." / "…out of date: the board changed since." | U7 regex `\bDRC\b` must still match: keep "DRC" |
| outputs-7028, outputs-cd86, outputs-77c4, outputs-7a31 (capture `final-e2e-4l`: "Make anyway (99 JLC-reject)") | "{n} violations open (JLC-reject {a}, JLC-accept {b}, unclassified {c}, cosmetic {d})" / "Make anyway ({n} JLC-reject)" | T1 | "JLC-reject" and "JLC-accept" are not explained anywhere on the page. | "99 findings the fab would reject" / "Make anyway (99 the fab would reject)" | no |
| capture `led-chaser-outputs-default` + outputs-9998 | "Warning (this does not stop the outputs): 4 parts have (13 designators) pins nobody checked against a datasheet: J1, U1, U2, D1, D2, …. Check them in DFM > Unverified parts before you order: verify, fix or accept each." | T1, T4 | "4 parts have (13 designators) pins…" is garbled; "verify, fix or accept" adds two verbs next to the "Confirm all" button (G2/G3); list cut with "…" . | "4 parts (13 designators) have pins nobody checked against a datasheet. Open DFM, then press Confirm all, or confirm each part." | `Confirm pins` / `Confirm all` stay; `unverified` appears in the card below |
| outputs-87ce | "Approve {n}" (the NC proposal button) | T4 | Approve for the agent's proposal; the same card says Dismiss, the Idea page says Accept (G2). | "Accept {n}" | no |
| outputs-ebe1 | "Not started yet: the board has not been placed, routed or checked. The manufacturing files are made once it is routed and checked." | T4 | "manufacturing files" vs "outputs" (G7). | "The outputs are made once the board is placed, routed and checked." | no |
| outputs-4c18, capture `final-e2e-4l` (row "Not made again yet: …") | "…(that check counted DRC Un-Routed 0), so nothing on record says the copper is complete." | T1 | "DRC Un-Routed 0" is a raw Altium rule count in the sentence. | "…the board changed since its last check, so nothing says the routing is complete." | no |
| outputs-cdbb | "Marks these pins no-connect in the netlist (a No ERC cross when drawn)…" | T1 | "No ERC cross" and "netlist" unexplained. | "Marks these pins as not connected. The schematic shows a cross on them." | no |
| outputs-ebff | "Made by "{tool}", which this view can't run again." | T1 | "this view" is a code word and `{tool}` is a tool name the user never saw. | "This file was made outside the app, so it cannot be made again here." | no |
| outputs-18d3 | "No Make again" | T1 | Not a sentence. | "Can't make again here" | no |
| outputs-fdaf | "Make anyway recorded for this check: press Generate outputs now." | T2, T4 | Names a button "Generate outputs" that does not exist (the buttons are "Generate OutJob", "Generate outputs in Altium", "Make again"). | "Recorded. Press Generate outputs in Altium to make the files." | no |
| outputs-a595, outputs-5e0a, outputs-2a95, outputs-06af (and outputs-06af-2) | "Couldn't record it." / "Couldn't mark the pins NC." / "Couldn't set the net." / "Couldn't make the Gerber zip." | T2 | A failure with no reason and no next step. | "Couldn't make the Gerber zip: {reason}. Press Make again to retry." | no |
| outputs-fe34, outputs-5a58 | "{OutJob description} Copy it into your Altium project folder." / "OutJob generated. Copy it into your Altium project folder." | T5 | When an Altium project is linked the folder is known; the user is asked to copy a file by hand. (Captures: the OutJob is written under `exports/`, not in the Altium folder.) | "OutJob generated in the Altium project." (do the copy) | no |
| outputs-9a9a, outputs-94e8 | "The server sent no board check state." / "Readiness could not be worked out" | T1, T2 | Internal wording, no action. | "The board check state could not be read. Reload the page, or press Check board in Layout." (T5: avoid asking for a reload if the app can retry) | no |

Failed rows: 22 ids. T6: at 1366 the Outputs table, Status column and the export path fit (`final-e2e-4l-outputs-default-1366`); at 1024 the capture was only checked in text.
Passed: 153 − 22 = 131 of 153 rows.

## Failure texts (toasts, errors, empty states, statuses, blocked states)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| outputs-d762 + outputs-0c88 / 82f9 | "Nothing exported yet" / "Generate the OutJob for Altium, or export the BOM and the pick and place file." | pass | pass | buttons "Generate OutJob" and "Export" are on the page |
| outputs-ebe1 | Not started yet: the board has not been placed, routed or checked… | pass (T4 fail) | pass | |
| outputs-1cf6 + outputs-da4a | "The automatic run needs a linked Altium project. The Altium outputs and the Gerber zip are refused until the blocker above is fixed." | pass | pass | the "blocker above" is not shown in the led-chaser capture (T3 risk) |
| outputs-44c3 / outputs-97a8 | Link an Altium project in Settings first: Altium has to write the Gerbers. | pass | pass | |
| outputs-2995 / outputs-4c18 / outputs-936e | Zips the newest… / The board was saved after these Gerbers were generated… / Make again | pass | pass | |
| outputs-831d | (button) Generate the outputs in Altium first | pass | pass | |
| outputs-a595 / outputs-5e0a / outputs-2a95 / outputs-06af | Couldn't … (four failure toasts) | pass | FAIL | no reason, no next step |
| outputs-fdaf | Make anyway recorded for this check: press Generate outputs now. | pass | FAIL | names a button that is not there |
| outputs-42a7 | Routing stays "not checked" in the order note and manifest. | pass | pass | |
| outputs-8df7 / outputs-3342 | No pin was ticked: the proposal is dropped / Dropped the NC proposal | pass | pass | |
| outputs-f3f3 | {ref} pad {n} is on {net} | pass | pass | |
| outputs-68e8 / outputs-27b3 | Made again / Made {n} files again | pass | pass | |
| outputs-5055 / outputs-5916 | Gerber zip written, {n} files | pass | pass | |
| outputs-9a9a / outputs-94e8 | server/readiness failure | FAIL | FAIL | |
| outputs-7590 | Can't tell which BOM format {file} is. Export it from the Export menu. | pass | pass | |
| outputs-ea4e | No record of what made this file. | pass | pass | |
| outputs-0ab6 | No record (Status of the manifest file) | pass | pass | |
| outputs-8625 | 0 open conditions: every confirmed requirement is met on the measured board. | pass | pass | T3 FAIL (above) |
| capture `outputs-altium-step-clicked-on-linux` | click on "Generate outputs in Altium": the page shows the "Not started yet…" note (button is aria-disabled); a red toast was not captured on this page | pass | pass | S report: "Not made yet: the board was never checked" |

Not verified: the Gerber-zip and Make-again paths (need Altium); the "Checked by you … Revoke" block texts (judged in the pins batch); the narrow 1024 layout row by row; every text of the Export menu items (only `Export` seen in `led-chaser-export-menu-open`).
