# J1 batch: schematic + layout + previews + viewers (`ui/js/views/previews.js` 201, `ui/js/viewer.js` 71, `ui/js/views/modelpreview.js` 49, `ui/js/views/model3d.js` 5 = 326 rows; `ui/diagram.js` is in `j-ui-diagram.md`)

Captures read: `led-chaser-schematic-default-1366`, `Empty-Board-schematic-default-1366`, `led-chaser-layout-default-1366`, `Empty-Board-layout-default-1366`, `Import-Test-schematic-altium-linked-1366`, `Import-Test-layout-altium-linked-1366`, `Import-Test-settings-create-altium-project-clicked`. No capture shows a schematic after an Altium step succeeded (no Altium on Linux): the Altium step texts are judged from code. G-numbers = `GLOSSARY.md`. The oracle's `altium_faults.py`, `altium_u4.py`, `altium_ui.py` measure behaviour of the Altium steps and the end note (new button, count of buttons); I did not find any of the failed wordings below in `tests/acceptance/` (searched `.advisor-backup`, `IntLib`, `Not yet:`, `Close Altium and retry`). `Close Altium and retry`, `Dismiss`, `Route again`, `Stop` stay as they are (U4 reads the buttons of the end note: `altium_u4.py`).

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| srv-serve-4ba4 (capture: top banner of Schematic, Linux/no Altium) | "This project is not linked to an Altium project, so nothing can be drawn or read from Altium. In Settings, create an Altium project or link the .PrjPcb file." | T3 | On the same page the schematic IS drawn ("Sheet 01 LED chaser … 20 nets"), so "nothing can be drawn" is false; what is missing is the Altium copy. | "This project is not linked to an Altium project, so the schematic is not drawn in Altium. The drawing below is made by this tool. Link one in Settings to draw in Altium." | no |
| srv-stages-211b + header (capture `led-chaser-layout-default`) | Layout header shows "Review the BOM" and "Next: Rules" together; chat chip says "Help me with the next step: Place parts" | T2 | Three different next steps at once on one page. The user cannot tell which is the one. | One next step in the header; the server's "Review the BOM" and the page's "Next: Rules" should not both show | no |
| previews-fbd4, previews-c8a2, previews-d093, previews-44e9, previews-3a4e, previews-3c48, previews-b5ec | "…each file as it is now is copied to .advisor-backup first." (replace confirmations and tooltips of Draw / Place / Route / Apply) | T1 | A folder name in the main sentence; the user should know there is a backup, not its folder name. | "…a backup copy is kept in the project first." | no |
| previews-e7a9 | "{name} is linked but has no .PcbDoc. In Altium: File > New > PCB, save it in the project, then come back here." | T5, T1 | The tool can add a PcbDoc itself (op `altium.add_pcb`, label previews-2330 "added a PcbDoc", and Place parts / Create an Altium project exist); the user is told to do it by hand and `.PcbDoc` is a file extension. | "{name} has no PCB yet. Press Place parts to add one." (confirm Place parts adds it) | no |
| previews-e50d (capture `layout-default`: shown under "No PCB linked") | "Not yet: the router is for small 2- and 4-layer boards (inner planes for ground and power), with no differential pairs or length matching." | T1 | Starts with "Not yet:" with no subject and sits under an empty-state sentence about linking a project, so it reads as an answer to something else. Jargon not explained. | "Limits of the router: small 2- and 4-layer boards only; no differential pairs or length matching yet." | no |
| capture `Import-Test-schematic-altium-linked` | "Couldn't draw the schematic: the sheet was not found" [Try again] | T2, T3 | Header says "1 sheet" and "Draw in Altium" is next to it; nothing was ever drawn, so "Try again" cannot work: the action is "Draw in Altium". The message calls a never-drawn state an error. | "No schematic drawn yet. Press Draw in Altium." | no |
| previews-3669 | "Board DRC: the report gave no violation count, so nothing says the board is clean" | T2 | Says why it cannot call the board clean but not what to do. | add: "Press Check board again." | no |
| previews-7dcf / previews-eaf4 / previews-eaf4-2 / previews-379c | "no answer from the server" / "the server answered {status}" / "the sheet was not found" | T1, T2 | An HTTP status in the sentence (`{r.status}`), "server" for the app itself, no action. | "Couldn't draw the schematic. Try again; if it fails again, restart the app." | no |
| previews-eced | "{u.file}: not read ({u.reason})" | T1 | A file name leads the sentence. | "Sheet {name} could not be read ({reason})" | no |
| previews-f829 | "Drafting" / "Hierarchy" / "Netlist diff" (names of the offline checks) | T1 | "Drafting" and "Netlist diff" mean nothing to a new user. | "Drawing quality" / "Sheet structure" / "Netlist vs drawing" | no |
| previews-532a | "Pick the part of each constraint listed on the Layout page first" | T1 | "the part of each constraint" is unclear; the user cannot tell what to pick. | "Choose a part for each placement constraint on the Layout page first" (confirm meaning) | no |
| previews-0db9 | "The board could not be resized" | T2 | No reason, no action. | "The board could not be resized. {reason}. Check the board size on the Idea page and try again." | no |
| modelpreview-0041 | "Download, convert and generate the models, then compile the IntLib" | T1 | IntLib not explained (G18). | "…then build the library" | no |
| modelpreview-3acf | "silkscreen. Mask opening is the pad plus {n} mm each side and paste is the SMD pad (an exposed pad: its reduced opening): defaults, not the board's rules. {d.source}" | T1 | A dense legend: starts in lower case, mixes terms, and ends with a raw source field. | "Silkscreen. Mask opening: pad + {n} mm. Paste: the pad (reduced for an exposed pad). These are defaults, not your board's rules." | no |
| viewer-800e / viewer-7adb | "sha256" and tooltip "The start of the file's sha256" | T1 | A hash name and its tooltip. | "File id" / "A short code that identifies this exact file" or remove | no |
| viewer-5690 + viewer-9f97 | "The server answered {res.status}." / "The server did not answer." | T1, T2 | HTTP status; no action; the viewer has a Download button but does not point to it. | "The file could not be opened. Try again, or Download it." | no |
| model3d-d68a / model3d-3803 / model3d-e1aa / modelpreview-62ea / modelpreview-8609 | "The 3D file could not be loaded" / "The STEP file could not be read" / "The 3D file holds no shape" / "The 3D model could not be shown" / "The preview could not be shown" | T2 | State the failure; none says what the user can do (the library Build/Download buttons exist). | "The 3D model could not be shown. Press Build library to make it again." (for the model) | no |

Failed rows: 7 + 7 other ids in the first row group counted per id => 33 ids (rows listed: 1 + 1 + 7 + 1 + 1 + 1 + 1 + 4 + 1 + 1 + 1 + 1 + 1 + 2 + 2 + 5 = 31 rows from `previews/viewer/modelpreview/model3d`, plus 2 server rows).
Not failing: T6. Layout/Schematic header fits at 1366; the 1024 capture of the schematic was not opened row by row.
Passed: 326 − 31 = 295 of 326 rows of this batch (the 2 server rows are counted in the server batches).

## Failure texts (every error, empty state, toast, status, "nothing here" text)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| previews-f8f0 + previews-4c4b | "No schematic yet" / "The agent draws the sheets once the parts are chosen." (Empty-Board capture) | pass | pass | says what must happen first |
| previews-d0b4 | No PCB file in the project yet | pass | pass | with buttons Link / Create |
| previews-d941 + previews-415f | "No PCB linked" / "Link an Altium project that has a PcbDoc to see the layout here." | pass | pass | with buttons Link a project / Create an Altium project |
| previews-e7a9 | {name} is linked but has no .PcbDoc. In Altium: File > New > PCB … | FAIL | FAIL (T5) | see table |
| previews-fbae / previews-1940 / previews-24e7 | "Couldn't draw the schematic: …" / "Couldn't draw the layout: …" + Try again | pass | pass | |
| capture Import-Test schematic | Couldn't draw the schematic: the sheet was not found | pass | FAIL | wrong action offered |
| previews-ac0a | Lost contact with the server while Altium was working… look at the board in Altium, and at the chat… | pass | pass (T5 mild: asks the user to look) | acceptable: the system cannot know |
| previews-6282 | The step ended while this page was loading… | pass | pass | |
| previews-7dcf | no answer from the server | FAIL | FAIL | |
| previews-c952 | This step cannot be cut short. It ends by itself. | pass | pass | nothing needed |
| previews-98ab | Ends the run before its next step. The step Altium is working on finishes first. | pass | pass | |
| previews-0db9 | The board could not be resized | pass | FAIL | |
| previews-b902 / previews-6cd7 | Board resized to {w} × {h} mm / Board resized. {warnings} | pass | pass | |
| previews-3eb0 | Board DRC: not run yet | pass | pass | button "Check board" beside it |
| previews-a1e1 | Board DRC: the report was incomplete, run it again | pass | pass | |
| previews-3669 | …nothing says the board is clean | pass | FAIL | |
| previews-0982 | Altium's own check of the schematic (Compile / ERC) has not run yet. Check in Altium shows what it says. | pass | pass | |
| previews-ff42 | Electrical rules check could not be read: the schematic is not counted as checked | pass | FAIL | no action |
| previews-f021 / previews-7178 | "{n} more are in Altium's report." / "{n} more findings in the log." | pass | pass | |
| previews-d8c1 | Altium: … done. (fallback when the answer has no summary) | pass | pass | T3 risk: "done." is shown when `r.summary` is empty and no error; fine unless the step did nothing |
| viewer-1752 | This file is not a valid PDF (it may be empty or damaged). Upload it again. | pass | pass | |
| viewer-8cce / viewer-c084 | It is not in this project (or the shared sources). | pass | FAIL | no action |
| viewer-5690 / viewer-9f97 | The server answered {status} / did not answer | FAIL | FAIL | |
| viewer-3a9a + viewer-fb50 | No preview for this file / Download it to open it in another program. | pass | pass | |
| viewer-edf8 | This file is empty. | pass | pass | |
| viewer-caf6 + viewer-decc | No text in this file / Nothing could be extracted (a scan or an image-only file): the agent cannot quote it | pass | pass | |
| model3d-* / modelpreview-62ea / 8609 | 3D / preview could not be shown | pass | FAIL | |
| modelpreview-7252 / 0425 / c954 | This line has no symbol / footprint / No 3D model yet | pass | pass | |
| srv-serve-4ba4 | This project is not linked to an Altium project, so nothing can be drawn… | pass | pass | T3 FAIL (above) |
| capture `create-altium-project-clicked` | The Altium step did not run: The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows. | pass | FAIL | no next step ("Use a Windows computer with Altium, or keep the schematic from this tool") |

Not verified: every Altium step text on a success path (no Altium); the schematic and layout at 1024 beyond the header; what `{r.status}` / `{u.reason}` / `{r.error}` contain (server texts); whether Place parts adds a PcbDoc; the behaviour of "Review the BOM" vs "Next: Rules" with a live engine.
