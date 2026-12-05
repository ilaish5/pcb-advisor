# S: every page in every state

Branch `claude/ux-states`. Script: `docs/cloud-2026-12-05/tools/states.py` (modes `matrix`, `dialogs`, `duplicate`, `engine`, `supplier`, `altium`, `altium_outputs`).
Captures: `docs/cloud-2026-12-05/states/<project>-<page>-<state>-<width>.png|.txt` (full page, device scale 1, `document.body.innerText`).
Each name below exists at 1366 (768 high) and 1024 (700 high) unless marked. About 97 names x 2 widths = 194 files each of png and txt... see `ls states`.
Live-engine chat messages sent: 0 (the one chat message went to a server whose engine is missing).

## Setup used
- Main server 8931, `PCB_ADVISOR_HOME=local/ux-home`: `demo`, `led-chaser` (pcb.py init), `final-e2e-4l` (COPY of the frozen fixture), `Empty-Board` (made through the New project dialog), `Import-Test` and `Import-Test-1024` (made with `pcb.py new`, for the Altium/import states; one per width because Import fills the BOM).
- Missing engine: second home `local/ux-home2`, server 8932, `pcb.py config agent.providers.claude_code.command no-such-engine`.
- Supplier that does not answer: third home `local/ux-home3`, server 8933, started with `HTTPS_PROXY=HTTP_PROXY=ALL_PROXY=http://127.0.0.1:9` (dead port), project `led-chaser` copied in; pressed **Check stock** (a lookup, no cart/order).
- Altium on Linux and import: a fake Altium folder `local/fake-altium/Broken` (a minimal valid `.PrjPcb`, plus `Broken-BOM.csv` binary garbage, `Nodesignator-BOM.csv`, `Ragged-BOM.csv`, `Broken-BOM.xlsx` random bytes) and `local/fake-altium/Invalid/Invalid.PrjPcb` (empty file). Linked through Settings > Link a project > Browse path.
- All three servers stopped by PID (`server.pid` in each home).
- Revoke/Confirm/Approve never pressed. "Confirm all" was opened and cancelled (Escape) on `led-chaser`.

## Table of states
Project prefixes: E=`Empty-Board`, L=`led-chaser`, F=`final-e2e-4l` (copy), IT=`Import-Test`, IT2=`Import-Test-1024`, D=`demo`.

| State (file part after project) | Projects | Widths |
|---|---|---|
| `idea-default`, `bom-default`, `schematic-default`, `layout-default`, `rules-default`, `outputs-default`, `dfm-default`, `sources-default`, `settings-default` | E, L, F | both |
| `idea-chat-collapsed`, `bom-chat-collapsed`, `schematic-chat-collapsed` (Ctrl J; chat open is the default shots above) | E, L, F | both |
| `projectmenu-open` (project switcher) | E, L, F | both |
| `search-open`, `search-typed` (Ctrl K, then "res") | E, L, F | both |
| `newproject-dialog-empty`, `newproject-dialog-filled-duplicate-name`, `newproject-duplicate-name-answer` (typed "LED chaser": no duplicate found, see finding 1) | L | both |
| `newproject-exact-duplicate-exists-dialog` (typed "led-chaser": "Project exists" dialog) | L | both |
| `any-newproject-dialog-open` (the dialog used to create Empty-Board) | any | 1366 |
| `confirmpins-dialog-open` (cancelled) | L | both |
| `export-menu-open`, `export-after-bom-jlc` (toast "BOM (JLC) exported. No LCSC number for ... (run Check stock)" with Download) | L | both |
| `bom-supplier-unreachable-after-2s/15s/37s` | L (port 8933) | both |
| `toast-details-open` (Details of "Stock was not checked", raw text with Errno 111 and time) | L (8933) | both |
| `chat-engine-missing-before-send`, `-after-send`, `-after-reload` | D (port 8932) | both |
| `settings-altium-not-linked`, `settings-create-altium-project-clicked` (red toast "The Altium step did not run ... this computer is not Windows" + Details) | IT (1366), IT2 (1024) | both |
| `settings-link-menu-open`, `settings-link-dialog`, `settings-link-invalid-prjpcb-answer` (empty .PrjPcb refused) | IT, IT2 | both |
| `settings-altium-linked`, `bom-empty-altium-linked`, `outputs/schematic/layout/rules/dfm-altium-linked` | IT, IT2 | both |
| `bom-import-drawer-only-unreadable-csv` (only garbage CSVs in the folder) | IT | 1366 |
| `bom-import-drawer`, `bom-import-preview-ragged-csv`, `bom-import-apply-ragged-csv` | IT, IT2 | both |
| `outputs-altium-step-clicked-on-linux` (Generate OutJob: it worked, writes a file) | IT, IT2 | both |
| `outputs-generate-in-altium-clicked-after-3s/8s` (the Altium-needing button) | IT, IT2 | both |

## Failures caused for real, what the page showed
- Missing engine: banner on every page "The AI engine is not available (`no-such-engine` is not on PATH). ... Open Settings"; after a message: the message shown, then "Claude Code is not installed. See the install steps, or pick another engine." with buttons Run checks / Open Settings > Engine / Retry. Note: the sent text appears 3 times in `innerText` of the after-send capture (check the png whether it is 3 bubbles or hidden duplicates).
- Supplier not answering: toast "Stock was not checked / LCSC did not answer. Check your connection, then press Check stock again." Details: "... (Network error: [Errno 111] Connection refused) ...".
- Altium on Linux: red toast "The Altium step did not run: The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows." The "Generate outputs in Altium" button is aria-disabled until the board is checked; a click shows "Not made yet: the board was never checked ...".
- Broken BOM file: a binary-garbage CSV and a CSV without a Designator column are not offered at all: the drawer says "No BOM CSV found in the Altium project. Export one from Altium ..." (no mention that a file was found and unreadable). A readable but ragged CSV (`Ragged-BOM.csv`) previews and imports, with "1 error ... Could not read Broken.SchDoc: ... file not found". The real parse errors exist only on the API: garbage CSV -> "no Designator column found"; .xlsx -> "The BOM file must be a .csv" (API call only; the page cannot pick an .xlsx).
- Duplicate project name: exact folder name -> dialog "A project named "led-chaser" already exists." Open it / Create a copy / Cancel.

## Observations seen while capturing (for the judges, not judged here)
1. Typing the project's title "LED chaser" in New project created a second folder `LED-chaser` (toast: The project folder is named "LED-chaser") instead of the "Project exists" dialog. Two folders differing only in case (breaks on a case-insensitive disk).
2. At 1024 the red Altium toast stays and covers the "Browse path..." menu item of the Link menu (capture `settings-link-menu-open-1024`).
3. An empty `.PrjPcb` link error reads "cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)".

## States not reached
- A real Altium step running to the end: no Altium on Linux; only the refusal is reachable.
- Broken `.xlsx` on import through the page: the page only lists `.csv` files with "bom" in the name; `.xlsx` is reachable only by API (the error text is quoted above, no capture).
- Garbage-CSV error message on the page: the page hides unreadable files (see above), so no error text can be shown there.
- Confirm pins accepted / Revoke / Approve: not pressed by rule; the Confirm dialog was captured and cancelled.
- Toast Details for the Altium toast at 1024 beyond the toast itself, and any state needing the live engine to answer (budget kept at 0 messages).
- Full-page screenshots equal the viewport on these pages (the app scrolls inside its panes, the page itself does not); the long content is in the `.txt`.
- Cart/order on JLC: never touched.

## Not verified
- That every `.txt` equals what a user sees (hidden-but-in-DOM text can appear in `innerText` only if rendered; not checked per file).
- The count of bubbles for the missing-engine message (3 copies in the text).
- Behaviour on a real Windows machine with Altium; behaviour with a working network for Check stock (that server was only started with a dead proxy).
- Dark theme, other languages, any width other than 1366 and 1024.
- That the main server (8931) with the real proxy would have reached LCSC (never pressed Check stock there).
