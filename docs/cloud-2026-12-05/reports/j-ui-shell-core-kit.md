# J1 batch: shell, core, kit, palette, boot, ready, markdown, index.html (`ui/index.html` 25, `ui/js/shell.js` 64, `ui/js/core.js` 94, `ui/js/kit.js` 31, `ui/js/palette.js` 39, `ui/js/boot.js` 4, `ui/js/ready.js` 4, `ui/js/markdown.js` 1 = 262 rows)

Captures read: every page capture shows the shell (nav, project switcher, chat header): `led-chaser-projectmenu-open-1366`, `led-chaser-search-typed-1366`, `led-chaser-newproject-*`, `demo-chat-engine-missing-after-send-1366` (png and txt), `led-chaser-idea-default-1024` (nav collapsed to dots; each dot has a `title`, so no loss of names), `led-chaser-toast-details-open-1366`. G-numbers = `GLOSSARY.md`. No failed wording below is read by the oracle (searched `tests/acceptance/` for each); the nav words `Outputs`, `Idea` etc. stay as they are.

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| palette-86dc, palette-06d6, shell-87f8, shell-80ed, shell-b284, shell-b866, shell-1976, index-2967 | "Close side sheet" / "Open side sheet" / "Choose what the side sheet shows" / "Swap the two sheets" / "{item} is already open in the main sheet" / "Open on the left" | T4 | "sheet" already means one page of the schematic (G16); here it names a panel, so "main sheet" next to a schematic sheet is ambiguous. | "side panel" / "main panel" throughout | no |
| capture `demo-chat-engine-missing-after-send` (banner, served by `serve.py` `readiness()` text) | "The AI engine is not available (`no-such-engine` is not on PATH). Chat and the agent will not answer. Open Settings, then Engine, and follow the setup there. [Open Settings]" | T1, T4 | "PATH" and a backticked command in the main sentence; "AI engine" is a fourth name for the agent's engine (G1). T2 is fine. | "The agent's engine is not installed ({name}). Chat will not answer until you set it up. Open Settings › Engine." | no (`live_p0`/`live_themes` use the word `engine` in code; the oracle measures that this banner and the chat error exist, not their words: checked `live/faults.py`, `fake_engine.py`) |
| capture `demo-chat-engine-missing-after-send` (chat error) | "Claude Code is not installed. See the install steps, or pick another engine." + three equal actions "Run checks", "Open Settings › Engine", "Retry" | T2, T4 | Four ways out with no clear primary; "Run checks" is the setup check here and the board check elsewhere (G8). | one primary: "Open Settings › Engine"; rename "Run checks" to "Check setup" | no |
| capture `demo-chat-engine-missing-after-send` (chat bubbles) | The sent message "Hello, can you help me start a small LED board?" appears twice as separate bubbles (innerText has three copies) | T3 | The page shows more copies of the user's message than were sent. (A defect rather than wording; it makes the state untrue.) | show the message once | no |
| core-a934, core-aaf7 | "Error {r.status}" / "bad response" | T1, T2 | An HTTP status or a code word as the whole message; no next step. | "Something went wrong. Try again; if it keeps happening, open Settings › Run checks." | no |
| core-6dfb | "Already {data.error}" | T1 | Grammar broken: the server's message is glued after "Already". | "{message}" (use the server's own sentence) | no |
| core-6f41 | "Something went wrong on the way." | T2 | Generic fallback with no next step. | "Something went wrong. Press Retry; if it fails again, press Download activity report and send it." | no |
| core-f0c7, core-a1d5, core-d60d | "The other side answered with an error." / "The service did not answer." / "Try again later, or use another source." | T1 | "the other side" and "the service" do not say which (LCSC, JLC, the engine); "another source" conflicts with Sources (G6). | name the supplier or engine: "LCSC answered with an error. Try again later." | no |
| core-0f50 | "The agent engine is not available." | T4 | G1. | "The agent's engine is not available." | no |
| core-3e36, core-4e57, core-b169 | "File only, claim not verified: {reason}" / "file only · quote is on p. {n} of the file" / "file only, not read" (citation chip states in chat) | T1 | "file only" does not say what was and was not checked. | "The file is in Sources but the quote was not checked: {reason}" / "Quote is on page {n}" | no |
| core-ce62, core-4263 | "In library · to review" / "In library · verified" | T4 | review/verified where the BOM page now says to confirm (G8; same family as bom-9548). | "In library · to confirm" / "In library · confirmed" | no |
| core-8ada | "CPL rotation (added in pick and place)" | T1 | CPL not spelled out. | "Pick-and-place rotation" | no |
| kit-385e (3 ids) | "Not available right now." (reason of a disabled button/menu item) | T2 | No reason and no way to make it available. | "Not available yet: {what is missing}" | no |
| kit-f144, kit-aa8c, kit-aa8c-2 | "…listed no datasheet page. Check them before you approve." / "The agent could not confirm this part number. Check it before you approve." | T4 | Approve (G2); "part number" (G6). | "…before you accept." / "…could not confirm this MPN or LCSC code." | no |
| kit-89e7 | "Ref" (proposal table head) | T4 | G5. | "Designator" | no |
| shell-daaf, shell-6437, shell-cc2a | "Could not archive the project" / "Could not restore the project" / "Could not create the project" | T2 | No reason, no next step. | "Could not create the project: {reason}. Try another name." | no |
| shell-9f17 + pages-27a0 | "Layout reset to default" / button "Reset layout" (Settings) | T1, T4 | "Layout" is also the name of the PCB page; this resets panel sizes (the tooltip eb09 says so). | "Panel sizes reset" / "Reset panel sizes" | no |
| index-7f22 | "Ask about this board" (chat box) | T4 | The chat knows the whole project (G10). | "Ask about this project" | no |
| index-dc5d + index-f336 + capture "First conversation" | "Conversations" / "Conversation" / default title "First conversation" vs "New chat", "Rename this chat" | T4 | chat and conversation for the same thing. | "Chats" / "First chat" | no |

Failed rows: 33 ids. Not failing: T6 (nav, project switcher, Search and chat header fit at 1366; at 1024 the nav is dots with `title` tooltips, `led-chaser-idea-default-1024`). The month names (core-a889… 12 rows), "Mouser", "Description/Manufacturer/Package…" column words, the palette group names (Go to, Parts, Nets, Files, Actions) and the keyboard hints pass.
Passed: 262 − 33 = 229 of 262 rows.

## Failure texts (toasts, errors, empty states, statuses)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| core-8d08 … core-654f (11 titles) | Stock was not checked / The BOM was not changed / The rule was not saved / The Altium step did not run / The agent could not answer / The outputs were not made / The pin change was not saved / The project step failed / The source was not added / The check did not run / The library step did not run | pass | pass (the body gives the action from FAIL_WORDS) | titles say what did not happen; "The source was not added" uses "source" (G6) |
| core-4519 / core-56a8 | That did not work / The app hit a problem | FAIL (vague) | pass | fallback titles; the body decides |
| core-a1f2 | Check that it is running and your connection is up, then try again. | pass | pass | |
| core-4a59 / core-dcf2 | Check your internet connection, then try again. / The address could not be found. | pass | pass | |
| core-8f79 / core-eadf | It took too long and was stopped. / Try again in a moment. | pass | pass | |
| core-6c06 + core-0879 | A file is in use by another program. Close the program that holds it (Altium, Excel, a PDF viewer), then try again. | pass | pass | T5 unavoidable |
| core-600e | Restart the app. If it keeps happening, check the engine setup in Settings. | pass | pass | |
| core-a934 / core-aaf7 / core-6dfb / core-6f41 | Error {status} / bad response / Already … / Something went wrong on the way. | FAIL | FAIL | |
| core-ea07 / core-fe1d | Accepted / Verifying… | pass | pass | |
| kit-385e | Not available right now. | pass | FAIL | |
| shell-daaf / shell-6437 / shell-cc2a | Could not archive / restore / create the project | pass | FAIL | |
| shell-d13f | Couldn't open {name}: {message} | pass | pass | |
| shell-d844 | No Altium project linked yet - link it in Settings | pass | pass | |
| shell-8757 | Add parts to the BOM first. | pass | pass | |
| shell-52c5 + shell-d057 | Project exists: A project named "{name}" already exists. [Open it] [Create a copy] [Cancel] | pass | pass | capture `newproject-exact-duplicate-exists-dialog`; case-different names are not caught (S observation 1: `LED chaser` vs `led-chaser` made `LED-chaser`) — T3 for the case-insensitive disk |
| shell-2b78 | Archived "{name}". Restore it from the project menu, under Archived. | pass | pass | |
| boot-2065 + boot-6cb6 + boot-cfdd + boot-99fa | This project could not be opened / Nothing was deleted or changed. / Reload / Open another project: {others} | pass | pass | no cause given but two ways out |
| palette-db62 | No results for {query} | pass | pass | nothing needed |
| core-dd3b / core-eb66 | File not in Sources / Not in Sources | pass | pass | |
| capture `toast-details-open` (Details) | "Stock was not checked: LCSC did not answer (Network error: [Errno 111] Connection refused). Check your connection, then press Check stock again. (1:40:52 PM) [Copy]" | pass (Errno only in Details) | pass | the main toast is clean |

Not verified: dark theme and the Hebrew language setting (no capture); the toast stacking when several toasts appear; the project switcher with many projects; keyboard focus order.
