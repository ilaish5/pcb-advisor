# J1 batch: Idea page (`ui/js/views/idea.js`, 171 rows)

Judged against T1-T6 and the glossary (G-numbers = cases in `GLOSSARY.md`). Captures read: `led-chaser-idea-default-1366/1024`, `Empty-Board-idea-default-*` (idea page empty state). No acceptance metric reads any text in the failed rows below (searched `tests/acceptance/metrics/` and `tests/acceptance/live/` for each current wording).

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| idea-527d | `{m.field}: {m.said} ({m.kind}) — now: {m.now}` (under "Diagram out of date") | T1 | `{m.field}` prints an internal id such as "diagram shape 3" (idea_stale.py builds `diagram shape {id}`), which the user cannot find on the diagram. | `On the diagram, "{m.said}" ({m.kind}) is now {m.now}.` and drop the field id (or show the shape's own text) | no |
| idea-9a92 | `changed since confirm` | T1 | Not a sentence: "confirm" is a verb, the status reads broken. | `changed since you confirmed` | no |
| idea-34b4 | "An agreed requirement changed after you confirmed the idea: confirm it again" | T4 | "agreed" and "confirmed" name the same step (G2). | "An accepted requirement changed after you confirmed the idea: confirm the idea again" | no |
| idea-2003 | "Mark the idea as agreed" | T4 | Disabled-button reason uses "agreed" for what the button calls "Confirm idea" (G2). | "Confirm the idea" | no |
| idea-1b79 | "Saves the draft and marks the idea as agreed" | T4 | Same (G2). | "Saves the draft and confirms the idea" | no |
| idea-b181 | "Agree to this requirement" (Accept button tooltip) | T4 | The button says Accept, the tooltip says Agree (G2). | "Accept this requirement" | no |
| idea-e2aa | "Agree to this description" | T4 | Same (G2). | "Accept this description" | no |
| idea-02d2 | "Nothing agreed yet. Describe your idea in the chat, or add a requirement yourself." | T4 | "agreed" where every button says Accept/Confirm (G2). T2 is fine (names the chat and "+ Add requirement"). | "No requirements yet. Describe your idea in the chat, or add a requirement yourself." | no |
| idea-7101 / idea-7101-2 | "Suggested by the agent" | T4 | The page calls the same thing "proposed" (tag "Proposed", idea-1671; G13). | "Proposed by the agent" | no |
| idea-a053 / -2 / -3 | "Couldn't reach the server" (every save/set on this page) | T2 | Says what failed but not what to do or whether the change was kept; "the server" is the app itself, which the user does not run. | "Couldn't save: the app did not answer. Your text is still in the box; press Save again." (check wording against what the code really keeps) | no |

Failures: 13 rows (10 distinct texts). T3, T5, T6 failures: none found on this page. At 1024 the page fits (shot read; Set/Copper layers/Show all 5 visible, no clipped text).

Passed: 158 of 171 rows (171 minus the 13 failed rows). Rows that are CSS class names or keys (e.g. `idea-93ee` "warn") count as pass.

## Failure texts (every toast, error, empty state, status on this page)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| idea-a053 | Couldn't reach the server | pass | FAIL | no next action; unclear whether the change was kept |
| idea-a053-2 | Couldn't reach the server (set board size) | pass | FAIL | same |
| idea-a053-3 | Couldn't reach the server (copper layers) | pass | FAIL | same |
| idea-bcc1 | A requirement needs a topic and some text | pass | pass | names the two fields to fill |
| idea-bcc1-2 | A requirement needs a topic and some text | pass | pass | same |
| idea-75de | Deleted "…" (+ Undo) | pass | pass | Undo offered |
| idea-0f1f | Dismissed "…" (+ Undo) | pass | pass | Undo offered |
| idea-8189 | The board size must be numbers in mm | pass | pass | says what to type |
| idea-652a | Give both the width and the height in mm | pass | pass | |
| idea-edf1 | Board size unchanged | pass | pass | nothing needed |
| idea-4a62 | Board size cleared | pass | pass | |
| idea-5402 | Board size set | pass | pass | |
| idea-b52a | Board set to {n} copper layers | pass | pass | |
| idea-fd28 | Idea confirmed. {n} possible conflicts between requirements are listed above the diagram | pass | pass | points to where to look |
| idea-73c4 | Saved | pass | pass | |
| idea-bc8e | Back to your last saved version | pass | pass | |
| idea-15e2 | Previous version is in the draft. Save it, or Revert. | pass | pass | names both buttons |
| idea-0bae | Diagram change undone | pass | pass | |
| idea-02d2 | Nothing agreed yet. Describe your idea in the chat, or add a requirement yourself. | pass | pass | T4 failure only (listed above) |
| idea-6431 | Answer a question first (disabled Send answers) | pass | pass | |
| idea-b607 | Add a requirement first (disabled Confirm idea) | pass | pass | |
| idea-5d95/idea-1f5d | "Diagram out of date" / "Conflict" tags | pass | pass | the line after the tag says what and now what is shown by idea-527d (failed) |

Not verified: the live state of every toast (read from code and from the idea captures only; no click was run). The text of `{m.message}` for a conflict comes from the server (`idea_conflicts.py`), judged by the server batch.
