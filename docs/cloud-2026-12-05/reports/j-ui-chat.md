# J1 batch: chat (`ui/js/chat.js`, 268 rows)

Captures read: `demo-chat-engine-missing-before-send / after-send / after-reload` (txt and png, 1366), every page capture shows the chat column and its suggestion chips (`led-chaser-bom-default`, `…layout-default`, `…outputs-default`, `Empty-Board-bom-default`). No capture shows an agent reply (live-engine messages sent: 0 in the S report), so proposal cards, tool chips and reply footers are judged from code. G-numbers = `GLOSSARY.md`.

**Oracle on chat text**: `project.py` W8/W9 read the *stored* approval/chat records (`decision == "approved"`, destinations named in the stored text: BOM, schematic/sheet/label, library/symbol/footprint), not the button words, so renaming the displayed "Approve/Approved" to "Accept/Accepted" is safe as long as the stored value `approved` and the rule "a text names only a destination that changed" stay. `live_*` metrics use the words `engine` and `agent` as code identifiers (fake engine, faults); I found no metric matching the failed wordings below (searched `tests/acceptance/` for `Approve`, `Reject`, `advisor`, `not installed`, `R2/W22`).

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| chat-dde1, chat-7892, chat-5d6f (+2, +3), chat-42df (+2), chat-430d (+2), chat-5e51, chat-bfc9, chat-e8ff, chat-a99d, chat-c7db, chat-e93d | "Approve" / "Reject" / "Approved" / "Rejected" / "Approve selected ({n})" / "Reject selected" / "Approve all" / "Approve all ({n} unverified)" / "Approve {n} unverified?" / "Approve all {n}" / "…They are approved with the rest." | T4 | Taking the agent's proposal is "Accept" / "Dismiss" on the Idea, Rules and Outputs pages (G2); here it is "Approve" / "Reject". | "Accept" / "Dismiss" / "Accepted" / "Dismissed" / "Accept selected ({n})" / "Dismiss selected" / "Accept all" … | no (see above: stored `approved` stays) |
| chat-07d6 | "…important ones (parts, Altium, ordering) wait for your approval." (hint under every empty chat; in every capture) | T4 | G2. | "…wait for you to accept them." | no |
| chat-0133 | "Save the draft and mark the idea as agreed" | T4 | "agreed" vs the button "Confirm idea" (G2). | "Save the draft and confirm the idea" | no |
| chat-70e8 | "CPL rotation (added in pick and place)" | T1 | CPL not spelled out (same as core-8ada, inspector-4f44). | "Pick-and-place rotation" | no |
| chat-72a0 | "Interrupted: no answer was recorded for this message (the server stopped or failed while working on it). Check what changed before you send it again." | T1, T5 | "recorded" and "the server" in the main sentence; the user is told to find out what changed by hand. | "The reply was cut off. Press Retry, or Continue; the steps already done are listed below." | no |
| chat-5acf, chat-28a6 | "It tried a combined command; the advisor is asked to run the parts one by one. Retry if it does not." / "The advisor wanted to run:" | T1, T4, T5 | "combined command" is internal; "advisor" is a fourth name for the agent/tool (G1, G20). | "The agent tried to run several commands at once. Press Retry and it will run them one at a time." / "The agent wanted to run:" | no |
| chat-806c | tooltip "R2/W22" (chat reply footer) | T1 | An internal finding id as a tooltip. | remove; or "Not checked by a script" | no |
| chat-3928 + capture `demo-chat-engine-missing-after-send` | "Claude Code is not installed. See the install steps, or pick another engine." | T3 | The setup had the engine command set to `no-such-engine` (banner: "`no-such-engine` is not on PATH"); Claude Code itself may be installed. The two texts name different causes. | "The engine command `{name}` was not found. Open Settings › Engine to fix it." | no |
| chat-084b + chat-8c76 | "Claude Code is not signed in. Open a terminal, run `claude auth login`, then press Retry." | T5 | The user must open a terminal and type a command. (Unavoidable today: the sign-in is the engine's; the text is accurate.) | add a button that opens the login for them, or say where the terminal is | no |
| chat-8760, chat-2465 | "Done." / "Couldn't restore the system files." | T1, T2 | "Done." names nothing; the failure gives no reason or next step. | "System files restored." / "Couldn't restore the system files: {reason}." | no |
| chat-9f07 | "Couldn't allow it: {r}" | T2 | Raw reason, no next step. | "Couldn't allow it: {reason}. Press Retry." | no |
| chat-bbdf, chat-44a4 (+ -2 ids) | "no connection to the server" / "no answer" (inside "Couldn't send your message: …") | T1 | "the server" is the app itself (see pages-2ead); the reason line is a fragment. | "Couldn't send your message. The app did not answer; press Retry." | no |
| chat-1e90 | "Netlist written: sheet" | T1 | A fragment with an unexplained word and no sheet name. | "Netlist written for sheet {name}" | no |
| chat-de69 + chat-ce97 + capture "First conversation" | "Name this conversation" / "Conversation opened" | T4 | "chat" in the chat header ("New chat", "Rename this chat") and "conversation" for the same thing (shell/index batch). | "Name this chat" / "Chat opened" | no |

Failed rows: 34 ids. Not failing: T6 (the chat column at 1366 wraps its text; action buttons wrap under the message in the missing-engine capture, `demo-chat-engine-missing-after-send-1366.png`).
Passed: 268 − 34 = 234 of 268 rows. The tool-chip labels ("Library: part added", "Altium: schematic drawn", "Gerber zip made", "Order check", …) are short, true to the action and pass; the Hebrew label chat-8a96 ("מה נכתב בטיוטה (לא בוצע):") appears in a Hebrew chat only and was not judged.

## Failure texts (errors, toasts, empty states, statuses)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| chat-3928 (+ chat-b691, chat-00ca) | Claude Code is not installed. See the install steps, or pick another engine. | pass | pass | T3 FAIL (above) |
| chat-084b / chat-8c76 / chat-ef8d | Claude Code is not signed in. Open a terminal, run claude auth login, then press Retry. | pass | FAIL (T5) | |
| chat-00b4 / chat-1e94 / chat-3b94 | Your Claude plan limit is reached{; it resets at …}. [Switch engine] | pass | pass | |
| chat-bbdf / chat-44a4 | no connection to the server / no answer | FAIL | pass | Retry shown |
| chat-72a0 | Interrupted: no answer was recorded … | FAIL | FAIL | |
| chat-a536 / chat-8c19 / chat-12e9 / chat-f06f / chat-938f / chat-3a986 | No output for a while — stopped / No output for {n} s — stopped / Stopped after {n} s (time limit) / Stopped / Stopped after {n} s | pass | pass | with Continue / Retry |
| chat-fbab | No progress for {n} s. Still running{…}. You can keep waiting or press Stop. | pass | pass | |
| chat-5726 / chat-5921 | Stopping… / Working… | pass | pass | |
| chat-e7c1 / chat-b5b2 | Tick at least one change(first) | pass | pass | |
| chat-ede6 | Already decided | pass | pass | nothing needed |
| chat-d9d1 | {n} not applied: {names} | pass | FAIL | no next step |
| chat-7afc / chat-5e1d | {n} step(s) failed: {what} / Not all of this happened: {n} steps failed (red, below) | pass | pass | |
| chat-79bc | {ref} is not in the BOM and no proposal for it is waiting | pass | pass | |
| chat-2465 / chat-8760 | Couldn't restore the system files. / Done. | pass | FAIL / pass | |
| chat-9f07 | Couldn't allow it: {r} | pass | FAIL | |
| chat-6e69 | Skipped: nothing was checked | pass | pass | |
| chat-4109 | No messages yet | pass | pass | |
| chat-07d6 | (hint) Ask about parts, nets or rules… | pass | pass | T4 (above) |
| chat-02b1 | Undone. {n} pending change(s) for that line … dropped when it was deleted and … not back | pass | pass | not seen live |
| capture `demo-chat-engine-missing-after-send` (banner) | The AI engine is not available (`no-such-engine` is not on PATH)… | FAIL | pass | listed in the shell batch |
| capture `…after-send` (bubbles) | the user's message appears twice | — | — | T3 defect (shell batch) |

Not verified: every reply text of the agent (no live engine used; chat-truth is role T); the proposal card with real data (`kit.js proposalTable` rows seen only in code); the Hebrew chat; keyboard behaviour of Ctrl J; whether the engine-missing chat error and the banner are the only two failure surfaces.
