# J1 batch: Settings, library tags, update, usage (`ui/js/views/pages.js` minus the Sources rows = 186 rows, `ui/js/update.js` 40, `ui/js/usage.js` 1; 227 rows)

Captures read: `led-chaser-settings-default-1366` (txt), `Import-Test-settings-*` (not linked, link menu, link dialog, invalid .PrjPcb answer, create-Altium-clicked), `led-chaser-bom-default-*` (library tags). G-numbers = `GLOSSARY.md`. The oracle's pattern `Altium` / error reading in `altium_faults.py` and `altium_u4.py` is about the *behaviour* of the Altium refusal; no failed wording below is read as text by `tests/acceptance/metrics/` or `tests/acceptance/live/` (searched each).

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| pages-1032 + pages-dc02 | heading "Send to the developer" over "Download activity report (zip) … Nothing is sent anywhere; email the downloaded file to the developer." | T3, T5 | The heading says "send"; the text says nothing is sent, and the user must e-mail the file by hand (capture 1366). | heading "Report a problem"; keep the button; "Attach the downloaded file to your message to the developer." | no |
| pages-b499 | "Contains logs, your chat with the advisor, and what you clicked." | T4 | "advisor" is a third name for the agent (G1). | "…your chat with the agent…" | no |
| pages-71b1 / pages-fdea | "Setup" row with the button "Run checks" | T4, T1 | "Run checks" here checks the app's own setup (engine, Altium, folders), while "checks" on BOM/DFM mean board checks (G8); the chat also uses "Run checks" for the missing-engine case. | "Check setup" | no |
| pages-f419 | "Pins unverified: {issues} Verify them or accept them." | T4 | "accept" for a user decision about pins; the DFM page button is "Confirm pins" (G3). | "Pins unverified: {issues} Verify them against the datasheet, or confirm them yourself." | `Confirm pins` is read as a whole line on DFM only |
| pages-8b34 | "the converter could not keep it truthfully" | T1 | "converter" and "truthfully" are unexplained internals. | "The footprint could not be copied exactly from the vendor file" | no |
| pages-936c / pages-740e / pages-730f | "In the compiled IntLib" / "Not in the IntLib yet: build the library" / "Library built: … IntLib installed in Altium" | T1 | IntLib is a file type the page never explains (G18); the page's own install steps say "Integrated Library". | "In the compiled library" / "Not in the library yet: press Build library" / "…library installed in Altium" | no |
| pages-cb55 | "(no X2.EXE)" (Altium install list) | T1 | An executable file name in a list the user chooses from. | "(Altium program not found)" | no |
| pages-06cc | "The report could not be made ({r.status})" | T1, T2 | An HTTP status code in the sentence and no action. | "The report could not be made. Try again; if it fails again, restart the app." | no |
| pages-2ead / pages-2006 / pages-90af | "no answer from the server" / "the server sent nothing usable" (inside "Couldn't load the settings: …") | T1 | The user does not run "a server"; wording is vague. Retry button exists, so T2 passes. | "Couldn't load the settings. Press Retry; if it keeps failing, restart the app." | no |
| pages-eb09 | "Restore the default panel sizes and close the side sheet" | T1 | "side sheet" is a code word (also the aria label `index-2967`); the user sees a panel. | "…and close the side panel" | no |
| pages-a3ec + pages-ae5a | Dialog "Path to the .PrjPcb file or its folder" (menu item "Browse path…") | T5 | The user must type or paste a folder path; "Browse" opens a text box, not a file picker (captures `settings-link-menu-open`, `settings-link-dialog`). | list the Altium projects found on the computer in the menu; keep the text box as a fallback | no |
| capture `settings-link-invalid-prjpcb-answer` | "cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)" | T1, T2 | Broken grammar, internal section names, no action. (Server text shown by this page.) | "This file is not a usable Altium project (it is empty or damaged). Pick another .PrjPcb file." | no |
| capture `settings-default`, section "Skills" | e.g. "Sheets in the labels-and-short-stubs style, drawn from netlist/<sheet>.json and the BOM." / "exports/<project>_cpl.csv from the linked PcbDoc: Designator, Mid X, Mid Y, Layer, Rotation, in mm from the board origin." / "Compares a part's pin numbers and names with its datasheet text…" | T1 | File paths and layout vocabulary in a list the user never needs; heading "Skills" is not explained (pages-d740). | heading "What the agent can do"; one plain sentence each, no paths | no |
| capture `settings-default`, About | "Version 81bb714 (2026-12-05, claude/ux-states)" / "Branch claude/ux-states does not track a remote branch: update by hand." | T1, T2 | A commit id and a git branch name; "update by hand" gives no steps. (This is the developer checkout; a user install shows other text — see update-f8ff.) | "Version 2026-12-05. This copy cannot update itself." | no |
| update-97d5 | "The server did not come back. Start it again with start.bat." | T5, T1 | Asks the user to restart something by file name. | "The app did not restart. Close it and open it again." (if a file must be run, name the shortcut the user sees) | no |
| update-9a40 | "Updated to {r.to}. Restart the server to use it." | T5, T1 | Asks the user to restart "the server"; `{r.to}` is a commit id. | "Updated. Close and reopen the app to use the new version." | no |
| update-32ab | "The server restarts on the new version…goes back to {v.commit} by itself." | T1 | commit id in the main sentence. | "…it goes back to the old version by itself." | no |
| update-59d1 | "This install: {v.commit}{v.date}. Latest: {UPD.latest}." | T1 | commit ids. | "Your version: {date}. Newest: {date}." | no |
| update-719c / update-11ed / update-b7ba | "Engine time" / "Sourced" / "Scripts run" (About rows) | T1 | Three row names the page does not explain ("Sourced … cite a source or a script run"). | "Agent time" / "Answers with a source" / "Checks run" | no |
| update-5162 | "could not check: {u.error}" | T1 | raw error appended. | "Could not check for updates. Try again later." | no |
| update-dc27 | "Couldn't read the usage" | T1, T2 | "usage" is an internal word and there is no action. | "Couldn't load the usage figures. Press Check for updates to reload." (confirm what button exists) | no |
| pages-4599 | "Saved, shortened to fit" | T1 | Says the text was cut but not to what; user may lose words. | "Saved. It was longer than {n} characters, so the end was cut." | no |

Failed rows: 24 rows. T6: none (Settings at 1366 shows no clipping in the text order; the 1024 capture was not opened for every row).
Passed: 227 − 24 = 203 of 227 rows.

## Failure texts (toasts, errors, empty states, statuses on these pages)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| update-299f | An update is available ({n}). [See what is new] | pass | pass | |
| update-77d5 | Updating. This takes a few seconds. | pass | pass | |
| update-9a40 | Updated to {r.to}. Restart the server to use it. | FAIL | FAIL(T5) | |
| update-0f84 | Updated to {r.to}. Restarting… | FAIL (commit id) | pass | |
| update-97d5 | The server did not come back. Start it again with start.bat. | FAIL | FAIL(T5) | |
| update-a8ce | Up to date. | pass | pass | |
| update-9d1b | This install cannot update itself. | pass | FAIL | no next step (acceptable if nothing to do: say so) |
| update-5162 | could not check: {u.error} | FAIL | FAIL | |
| update-dc27 | Couldn't read the usage | FAIL | FAIL | |
| update-74b8 | none recorded in this project yet | pass | pass | |
| pages-2ead / pages-2ead-2 | no answer from the server | FAIL | pass | |
| pages-9ca3 | Couldn't load the Altium settings (+ Retry) | pass | pass | |
| pages-90af + pages-2006 | Couldn't load the settings: the server sent nothing usable (+ Retry) | FAIL | pass | |
| pages-9ecc | Couldn't read the project: {…} (+ change/unlink) | pass | pass | |
| pages-d98a1 | The project file is not on this machine. Change the link or unlink it. | pass | pass | |
| pages-ee61 | {n} missing: {names} | pass | pass | |
| pages-e3a3 | {engine} can't run now{reason}. | pass | pass | depends on `{reason}` (server) |
| pages-8cf5 / c5f6 | Preparing the report… / Report downloaded: {file} | pass | pass | |
| pages-06cc / pages-138f | The report could not be made ({status}) / …: {err} | FAIL | FAIL | |
| pages-722e / pages-722e-2 | Copied | pass | pass | |
| pages-8478 | Creating the Altium project. Altium may take a minute and flash while it works. | pass | pass | |
| pages-199b | Altium project created: {name}{warning} | pass | pass | |
| capture `create-altium-project-clicked` (red toast) | "The Altium step did not run: The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows." | pass | FAIL | no next step ("use a Windows computer with Altium, or skip this step") |
| pages-24fd / pages-ff4b | Memory not rewritten: {reason} / nothing to do | pass | pass | |
| pages-12e4 | Loading | pass | pass | |
| pages-0580 | Reading the Altium settings | pass | pass | |
| pages-ff29 / pages-6b81 | Not linked / No Altium Designer found | pass | pass | |
| pages-8df8 | Pins are checked after you build the library and draw the schematic. | pass | pass | |
| pages-16f7 | no datasheet pin table was compared with this part | pass | pass | |

Not verified: Settings at 1024 (the txt was only compared at 1366); the real About text on a non-git install (update-f8ff "not a git install"); what `{r.to}` holds (a commit id is assumed from the name); that an endpoint exists to restore sources or to list Altium projects; the Hebrew UI language ("עברית" option) was not exercised.
