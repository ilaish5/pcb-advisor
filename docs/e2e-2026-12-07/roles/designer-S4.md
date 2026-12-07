## Video highlights
- `S4-07-offline-details-overlap.jpg` | Opening Details makes Findings text print over the findings table: unreadable.
- `S4-01-schematic-page-existing.jpg` | Fresh stage opens on a 29 Nov schematic and ERC, looking finished.
- `S4-05-drawn-50-parts-a3-warning.jpg` | Draw ends in an orange A3 warning, while the top banner still says "check it again".
- `S4-12-chat-no-progress-121s.jpg` | Chat shows "No progress for 121 s" for a four-minute answer.

## Entries (C87-C94; C81-C86 are S3 entries and are not answered here)

- **C87** | Theme **B** | **FRICTION** | UI cause: `ui\js\views\previews.js:716-732` (`schHTML`) draws the 3 sheets, 36 nets and the dated ERC banner (`previews.js:695-702`) from the old 29 Nov data with no "from an earlier run" marker, and the nav gives a green Schematic dot (`ui\js\shell.js:101-128`). | Fix: when the schematic files predate the current BOM or library build, put a warn line at the top of `schHTML` ("Drawn 29 Nov, before today's library") and label the primary button "Redraw in Altium".
- **C88** | Theme **E** | **FRICTION** | UI cause: `ui\js\views\previews.js:333` (`PV_STEPS.draw.ask`) is one long sentence that never says that hand edits are replaced, and the safe "Keep it" is the dark default button. | Fix: reword to "Replaces every drawn sheet. Hand edits in Altium are lost; a copy is kept in .advisor-backup." Show the backup path inline, not behind "Show details", and make "Replace" the plain button and "Keep it" the default.
- **C89** | Theme **I** | **FRICTION** | UI cause: the orange draw note (`ui\js\views\previews.js:500-502`, warnings from `r.warnings` at `previews.js:620`) repeats the raw Altium text "its parts do not fit on A4" in two places (a banner over the sheet and in the chat), with no meaning and no action. | Fix: add one explanatory sentence to the A3 warning ("A3 is fine for fabrication; it only changes the print size") and show it once, as an info line, not in orange.
- **C90** | Theme **B** | **FRICTION** | UI cause: `ui\js\views\previews.js:701` appends "The schematic changed since: check it again" to the ERC banner after a Draw (`e.stale`), while the draw note over the sheet says "saved and checked against the netlist" and the chat says "Altium run erc: ... 0 errors". Three messages disagree, and `PV_STEPS.draw` (`previews.js:333`) does not chain `erc`. | Fix: chain the `erc` step after a successful `draw` (it is the same Altium session), or at least show "Check in Altium" as the primary button while `e.stale`.
- **C91** | Theme **G** | **FRICTION** | UI cause: `ui\styles\previews.css:7` makes `.pv` a fixed-height flex column (`height:100%`), and `.pv-note` (`previews.css:29`) has no `flex:none`, so with Details open the stacked notes and the Findings card (`ui\js\views\ledger.js:55-64`) shrink and overflow onto each other, and the schematic stage (`previews.css:23`) is squeezed out. | Fix: make the page a normal scrolling column: `.pv-note, .lg-card {flex:none}` and `.pv{height:auto}`, so the sheet gets its own minimum height and the notes stay in the flow.
- **C92** | Theme **I** | **FRICTION** | UI cause: `ui\js\views\previews.js:683-686` (`ercDetailsHTML`) lists each warning as "Net X has no driving source" with the tag "Warning" only; the footer line at `previews.js:687` talks about levels, not about meaning. | Fix: add a plain-language column or a one-line hint under the table for "no driving source" ("normal for passive nets such as USB D+/D-; no action") and show "5 expected" in the banner title.
- **C93** | Theme **D** | **FRICTION** | UI cause: `ui\js\views\ledger.js:38-47` shows F-004 "Open" with detail text asking for Alt+Click in Altium; the page already shows the same nets on several sheets in the ERC rows (`previews.js:683`), but nothing connects the two, and the only way to close the finding is a manual "I did it". | Fix: when the ERC rows or the netlist show a net with pins on more than one sheet, offer "Mark as joined (evidence: ERC rows)" in the F-004 card, or at least list that evidence in its Details.
- **C94** | Theme **A** | **FRICTION** | UI cause: `ui\js\chat.js:1033` shows the generic "No progress for N s. Still running" with no current step in the Antigravity case (`cur` is empty, `S4-12`) and the warning color implies a fault, when the answer arrives after 4 min 10 s. | Fix: show what the engine is doing ("reading the netlist", "reading datasheets") in `cur`, or the usual time ("this question takes about 3-4 min on Antigravity"), and drop the orange tone below about 240 s.

## Other findings (S4)
- [FRICTION] Contradiction on the same page (Theme B): `S4-09-f004-details.jpg`, "Compile and ERC in Altium ... Not automated: there is no Compile or ERC step" (`ui\js\views\ledger.js:64` from the limits list) sits right beside the green "Altium: Electrical rules check: 0 errors" banner and the working "Check in Altium" button (`previews.js:341`). Fix: remove or reword that limit once the ERC step exists.
- [FRICTION] Chat footer and history mix engines (Theme B): `S4-01`, old messages are tagged "Claude Code CLI - sonnet" while the footer says "Antigravity CLI" (same cause as C71, `chat.js:1100`). Fix: label each message with the engine that wrote it, and say so once when the engine changes.
- [FRICTION] "Next: Layout" is offered as an outlined button with `J3 pins unverified` and F-004 still open (Theme C): `S4-01`, `ui\js\shell.js:124-127`. Fix: show how many open findings are left on the button ("Next: Layout (2 open)").
- [COSMETIC] The ERC details table is a small nested scroll box inside a scrolling page (`S4-07`, `.tbl-wrap` `ui\styles\base.css:205`). Fix: let it grow to the page, or add a "Show all" link.

## Count per theme (C87-C94)

| Theme | Count | Entries |
|---|---|---|
| A Silent / long waits | 1 | C94 |
| B Page, chat and numbers disagree | 2 | C87, C90 |
| C Green / "done" over unverified state | 0 | (other finding: Next: Layout) |
| D Tool cannot do it, manual in Altium | 1 | C93 |
| E Chat format / consent mismatch | 1 | C88 |
| F Agent contradicts itself | 0 | - |
| G Previews cannot be inspected | 1 | C91 |
| H Start-up, navigation | 0 | - |
| I Numbers that need explaining | 2 | C89, C92 |
| J Missing output | 0 | - |
| **Total** | **8** | C87-C94 |
