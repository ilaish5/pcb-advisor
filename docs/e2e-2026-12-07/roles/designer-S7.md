## Video highlights
- `S7-01-outputs-start-not-made-again.jpg` | The gate says "open nets: Constraint:." and the Generate button is greyed with no reason.
- `S7-06-cpl-red-notice.jpg` | The CPL warning is cut off and vanishes after about 2 seconds.
- `S7-11-file-list-status.jpg` | BOM and CPL show a green "Current" although the board is unrouted, with 287 violations.
- `S7-10-outjob-generated.jpg` | "Copy it into your Altium project folder": a manual step with no button to do it.

## Entries (C119-C124; C98-C118 are in designer-S5.md and designer-S6.md)

- **C119** | Theme **A** | **FRICTION** | UI cause: the gate text comes from the server (`outBlockWhy`, `ui\js\views\outputs.js:19-22`) and is shown as is, so a missing name prints as "open nets: Constraint:." (`S7-01`). The greyed button gets the reason only as a `title` (`outputs.js:296`), which does not show on a disabled button, so the student sees a dead button. The Gerber item says "blocked" (`outputs.js:317`) and shows the reason only as a toast on click (`outputs.js:422`, `S7-09`). | Fix: print the reason as a visible line under the greyed button, and make the Gerber item show the same words ("needs a routed board") in the menu. Drop the open-nets clause when the server has no net names (the text is joined in `scripts\altium\bridge.py:3238`).
- **C120** | Theme **I** | **FRICTION** | UI cause: the row `outputs.js:110` prints `conds.count` plus `conds.why` verbatim as ids ("h1, edge-J1-1, edge-J2-1"). The ids are internal requirement keys, with no version and no plain wording. | Fix: map each id to the requirement's sentence ("J1 on the top edge: not measured, the board is unrouted") and show the Idea version it was measured against. Put the ids only in the tooltip.
- **C121** | Theme **B** | **FRICTION** | UI cause: `PIN_BASIS.blind` is "accepted without a datasheet" (`ui\js\views\pins.js:5`) and the list at `pins.js:23` appends the stored reason text next to it. The student's blind accept in S3 stored the preset "Matches the datasheet pin table", so the line contradicts itself (`S7-01`). | Fix: show the reason only as the student's own typed words. If the reason is a preset that claims a datasheet, show "no datasheet, accepted by you" and warn in the accept dialog that the preset text does not fit.
- **C122** | Theme **E** | **FRICTION** | UI cause: `ledgerCardHTML` (`ui\js\views\ledger.js:52-61`) lists every open finding of the project on Outputs ("Findings: 25 open") and uses the chat-written step text as the title, raw markdown asterisks included, cut off mid-sentence. Duplicates (F-009/F-011, F-015/F-017) have no merge. (Seen in the student's text; the Findings block is below the screenshots, unverified in the images.) | Fix: use a short generated title (cause + part) and keep the agent sentence in Details, strip markdown, merge rows with the same text, and on Outputs show only the open findings that block ordering.
- **C123** | Theme **C** | **FRICTION** | UI cause: the Status column (`outLineage`, `outputs.js:326`) says green "Current" when the file matches the design and does not look at the DRC gate. BOM and CPL show "Current" next to an amber "Not made again yet" banner (`S7-11`). The CPL warning is a bad toast built from `res.warnings` (`outputs.js:404`; source `scripts\skills\export_cpl.py:257`): it shows one cut line with `Details` closed and is replaced by the next toast, so the student cannot read it (`S7-06`). | Fix: add a chip "board unfinished" next to "Current" while the gate is closed. Keep export warnings in a persistent note under the file row (the whole "Check in JLC's placement preview" sentence) instead of a toast.
- **C124** | Theme **D** | **FRICTION** | UI cause: `outOutjobBtn` (`outputs.js:298`) only writes the file into exports/ and the toast (`outputs.js:399`) tells the student to copy it by hand. There is no button or path for that step, and "Generate outputs in Altium" stays greyed, so nothing on the page leads to a finished output. | Fix: after the OutJob is made, show the Altium project folder path with a "Copy path" button; and say once that the OutJob's Gerbers cannot run until the board is routed.

## Other findings (S7)
- [FRICTION] Theme G: the Outputs header stacks into a narrow column when the file viewer opens beside it (`S7-06`, `S7-10`): "Export" and "Generate outputs in Altium" sit on separate lines and the gate banner wraps into five lines. Fix: keep the header actions in one row and the banner to two lines when the viewer is open (`outHeader`, `outputs.js:299-311`).
- [FRICTION] Theme B: "Before you order" says "0 unverified parts: every part is checked" next to "Accepted risks (1)", and the DRC row offers "Make anyway (171 JLC-reject)" as a first-level link (`S7-01`). Fix: say "11 checked, 1 accepted without a datasheet" in the same row and move "Make anyway" under Details.
- [COSMETIC] Theme I: the status "No record" for order_manifest.json and placement.json (`S7-11`) is never explained. Fix: a tooltip "no earlier version to compare".
- [COSMETIC] `S7-01` says "1 file" and lists only order_manifest.json, so a student who has made nothing sees a file count. Fix: do not count the manifest as an output.

## Count per theme (C119-C124)

| Theme | Count | Entries |
|---|---|---|
| A Silent / long waits, no useful end message | 1 | C119 |
| B Page, chat and numbers disagree | 1 | C121 |
| C Green / "done" over unverified state | 1 | C123 |
| D Tool cannot do it, no tracked state | 1 | C124 |
| E Chat format / consent mismatch | 1 | C122 |
| F Agent contradicts itself | 0 | - |
| G Previews cannot be inspected | 0 | (other finding: header layout) |
| H Start-up, navigation | 0 | - |
| I Numbers that need explaining | 1 | C120 |
| J Missing output | 0 | - |
| **Total** | **6** | C119-C124 |
