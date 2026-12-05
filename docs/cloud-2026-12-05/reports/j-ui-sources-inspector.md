# J1 batch: Sources page + inspector (`ui/js/views/inspector.js` 75 rows, the Sources part of `ui/js/views/pages.js` 65 rows = 140 rows)

Captures read: `led-chaser-sources-default-1366`, `Empty-Board-sources-default-1366` (empty project: the list shows 46 shared documents, "Next: Idea"), `led-chaser-bom-default-*` (inspector opens from a BOM row; no separate capture of the inspector panel exists, so inspector texts are judged from code). G-numbers = `GLOSSARY.md`. None of the failed wordings is searched by the oracle (`tests/acceptance/live/failures.py` and `README.md` mention the word "Sources" as a page name only: keep the nav/page name `Sources`).

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| pages-9ad1 + pages-ae07 + pages-2460 + pages-42f5 | "{n} missing. Run `python scripts/sources.py restore` [Copy]" (banner on Sources, copy button "Copy" with tooltip "Copy the command") | T1, T5 | Asks the user to open a terminal and run a command; shows a script path. | "{n} documents are listed but not on this computer. [Restore]" (a button that does it) | no |
| pages-6368 | "Couldn't copy. Select the command and copy it." | T5 | Same: manual copying of a command. Disappears with the fix above. | remove with the command | no |
| pages-d7b8 | "Listed by a sidecar but not on this machine" | T1 | "sidecar" is an internal file term. | "Listed in the project but the file is not on this computer" | no |
| pages-33bf + pages-68fc | "Save the PDF from your browser and add the file with Add file." / button "Add file instead" | T4, T2 | The menu button is "Upload file" (pages-c969) under "Add" (pages-47fd); no "Add file" exists, so the sentence names a button that is not on the page (T2). | "…and add it with Upload file." / button "Upload file instead" | no |
| inspector-82bb / inspector-5f0f / pages-c969 | "Choose datasheet file" / "Choose file" / "Upload file" | T4 | Three names for adding a file from this computer (G6). | "Upload file" everywhere | no |
| inspector-d252 / inspector-6d0b | "Remove {refs} (not on any sheet)" / "Delete from BOM" | T4 | Same action named Remove and Delete in neighbouring buttons (G2). | "Delete {refs} from BOM" for both | no |
| inspector-d69a / inspector-4f44 | "+{n}° added in the CPL" / "CPL rotation" | T1 | CPL is never spelled out in the inspector; Outputs explains it as the pick-and-place file. | "+{n}° added in the pick-and-place file" / "Pick-and-place rotation" | no |
| pages-7a8d | "No extracted text" (tooltip of a source row) | T1 | The user does not know a text is extracted; says nothing about the consequence (the agent cannot quote this file). | "The agent cannot read this file's text, so it cannot quote it" | no |
| pages-2d49 | "could not fetch: {err}" (add from URL) | T1 | Appends the raw error text (can hold an HTTP code or exception name) after a lowercase fragment. | "Could not download from this address. {plain reason}" | no |

Failures: 12 ids. Not failing: T6 (the Sources table fits at 1366; Name column shows the folder and file name on separate lines; no clipping seen in the txt order), T3.
Passed: 140 − 12 = 128 of 140 rows.

## Failure texts (empty states, errors, statuses)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| pages-454a + pages-445e | "No documents yet" + "Add a datasheet or a guide with Upload file or From URL. The agent can quote what is in here." | pass | pass | names both buttons that exist under "Add" |
| pages-72cd | No shared documents. | pass | pass | nothing needed |
| pages-ae07 | {n} missing. Run [command] | FAIL | FAIL (T5) | see table |
| pages-2955 | Not on this machine | pass | pass | |
| pages-d7b8 | Listed by a sidecar… | FAIL | pass | |
| pages-6368 | Couldn't copy. Select the command and copy it. | pass | FAIL (T5) | |
| pages-2fe6 | Fetching the document | pass | pass | progress |
| pages-33bf + pages-f6fa | "The server could not download the document." / "Save the PDF from your browser and add the file with Add file." | pass (the word "server" is mild) | FAIL (names "Add file") | |
| pages-2d49 / pages-3029 | "could not fetch: {err}" / "no answer" | FAIL (raw err) / pass | pass | |
| pages-376b | The document at this address could not be added. | pass | pass | with "Add file instead" and Dismiss |
| inspector-0999 / 4c72 / d356 | "Reading the schematic" / "Reading the pins" / "Reading the layout" | pass | pass | progress |
| inspector-e81f | Not checked yet (stock) | pass | pass | |
| inspector-1fed | No supplier has enough stock | pass | pass | |
| inspector-d155 | None stored (datasheet) | pass | pass | "Get datasheet" button beside it |
| inspector-73f9 | Not in Sources (tooltip) | pass | pass | |
| inspector-173c | No connected parts found | pass | pass | |
| inspector-4d10 | Not in the BOM | pass | pass | "Ask" button beside it |
| pages-9c62 + pages-29a8 | "{name} is not linked to a part yet." / "Which part is this for?" | pass | pass | |

Not verified: the inspector panel was never captured (no capture of the side sheet); its texts are judged from code only. The 46 shared files' own names (e.g. "m19-pcb-rules-and-panels.en.md") were not judged as texts (content, not UI). Not checked whether "Restore" exists as a button server-side (`scripts/sources.py restore` exists; an endpoint was not looked for).
