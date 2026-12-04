# S8 walk: whole product after the 12 merges (tip ef3aa2d)

Project: frozen Final-E2E-4L (downloaded fine), a copy served by `pcb.py serve` on a scratch home; Chromium via Playwright 1.63.0.
Sizes: 1366x768, then 1024x700 (every page, full-page screenshots at scale 1). Time limit overrun: the first two walk scripts hung/timed out
(a click-every-button loop reloading the page per click), so the walk was redone in a lighter form. Everything below is what was actually seen.

**Walk side effect (mine, important for reading the numbers):** the click loop pressed "Revoke" on 4 pin decisions (U2, U4, U5, D1) and "Check stock",
because my filter did not exclude those words. Two walks ran at once on one project, so their DFM numbers differed (13 vs 11 unverified, 2 vs 3 accepted).
All number comparisons below were re-read on a fresh copy with no clicks (`clean.py`), at 1366x768 only.

## Findings (most severe first)

| id | sev | page | size | what I did | what I saw | expected | shot | sure |
|---|---|---|---|---|---|---|---|---|
| K1 | FRICTION | DFM, Outputs ("Checked by you") | both | Pressed "Revoke" on a datasheet-page decision (U2, U4, U5, D1 revoked in the log with `revoked_at`) | One click revokes a student's confirmed pin decision at once: no confirm step seen, and the unverified count jumps (10 -> 12-13) | Either a confirm, or an obvious undo; "Revoke" next to "Confirm pins" is easy to hit | a-checks.png (state after the walk) | reproduced twice (both walks; bom.json diff shows 4 revoked) |
| K2 | FRICTION | Outputs | 1024x700 | Read the "Before you order" list | The DRC line ends "Open Layout Make anyway (99 JLC-reject)" with the two controls jammed together on one line, the right one reaching the card edge | Controls separated and inside the card | b-outputs.png | seen once (both sizes use the same markup; 1366 not inspected for this) |
| K3 | FRICTION | Outputs | both | Read the banners | Top banner says "Not made yet ... nothing on record says the copper is complete"; the banner below says "Warning (the outputs are still made)"; the table lists files as "Out of date" | One statement of whether outputs exist | b-outputs.png | seen once |
| K4 | COSMETIC | DFM | 1366x768 | Opened DFM with a file preview pane open (3 panes) | In the Unverified parts list a datasheet name is cut ("S3225000081040.p", "Change datas") and a note cut ("the pins agree with the library model of the LCSC part, but...") | Names wrap or show ellipsis with a tooltip | a-checks.png | seen once |
| K5 | COSMETIC | all pages | both | Hid nothing, listed failed requests | Every page opening a datasheet preview aborts the same `/api/source/*.pdf` request many times (STM32F411CEU6.pdf 106 times in one walk, ERR_ABORTED). No console errors or exceptions on any page | Each file requested once | (log only) | reproduced twice |
| K6 | COSMETIC | BOM, Rules, PCB, Settings | both | Clicked the supplier link "www.lcsc.com" and Rules "Download .RUL" | State of the page did not change (a link that opens a new tab, and a download, are expected to do that; I could not tell either apart from a dead click) | n/a | none | in doubt, not a finding unless it opens nothing |
| K7 | FRICTION | BOM (empty project) | 1366 | New empty project, BOM page | "Check stock" and "Build library" are enabled with 0 parts | Disabled, or a sentence that there is nothing to check yet | e-bom.png | seen once |

No BLOCKER seen. Failure-toast flow (Check stock with no supplier access): title "Stock was not checked", sentence "LCSC did not answer. Check your connection, then press Check stock again.",
"Details" (shows the technical text) and "Copy"; still on screen about 28 s later and after the Details click; a red banner on the BOM page repeats it (f-toast-details.png). Passes.

## Numbers that should agree (clean copy, 1366, no clicks)
- BOM: 31 lines, 55 parts. "10 parts wait for your confirmation" (U1 U3 F1 J1 J2 Y1 and 4 more).
- Outputs: "10 parts (11 designators) ... pins nobody checked"; DFM: "Unverified parts (10) ... (11 designators)": same 10 and 11 as the BOM. Agree.
- Accepted risks (3) on both Outputs and DFM. Agree. (Outputs also lists "Checked by you (3)", U2 U4 and another: a different list, not a mismatch.)
- Schematic: 3 sheets, 40 nets (NC explained). Outputs: 4 files; DFM mentions "14 files, written 27 Nov 2026" (a different thing: the report, not the outputs folder). The two "files" counts are on different objects but the same word.
- After my accidental revokes the BOM/Outputs/DFM counts stayed consistent with each other apart from the in-flight mismatch between concurrent walks (not product).

## Per page
- Idea: clean (no errors; text-clip scan hits only screen-reader spans). 1024: clean.
- BOM: K5, K7 (empty). Row inspector, Export menu, "Next:", "Extended fee" chips clicked: all changed the page. Stock check once: toast passes.
- Schematic: clean. Layout: K5 only (no board image in the frozen state was not checked, see below).
- Rules: clean ("Download .RUL" see K6). Outputs: K2, K3. DFM: K1, K4 (page text is ~39k characters, very long at 1366). Sources: clean ("All" tab click did nothing visible; it is the active tab). Settings: clean (System/Light/Dark did not change the DOM signature; theme may be a CSS-only change, not verified).
- Project menu, Search (Ctrl K, typed "U1"), chat open and collapsed: rendered, no errors (screenshots b-*/a-projmenu, search, chat-toggle).
- Empty new project "S8 Empty" (made through New project dialog, name + layers + Create): Idea says "Describe your idea in the chat, or add a requirement yourself" with "Confirm idea"; BOM "Confirm the idea first. The agent proposes the parts from it." (filled button "Confirm the idea" is shown); Schematic "No schematic yet" + link banner with Open Settings; Layout "No PCB linked" with "Link a project"/"Create an Altium project"; Rules "No board linked" + Download .RUL; Outputs "Not started yet" with Place parts; DFM says Upload report; Sources lists the 46 shared files; Settings fine. Each states what to do next. The filled-button action (Confirm the idea) was NOT clicked (it starts an agent turn).

## Acceptance suite
`pytest tests/acceptance --co` collects nothing (rc 0, no output): the folder is not a pytest suite (README says so). Its live harness (`run.py --live`, per-commit worktree servers, fake engine) was not run: no time.

## Not checked
- Full 1024x700 click-through beyond the first screenshot/clip scan; only run b (concurrent with a) results were read, and only K2 was looked at as an image.
- Chat panel content, Hebrew direction/clipping, dark theme, theme buttons' effect.
- Anything that starts an Altium step, agent turn, order, delete: not clicked. "Confirm all", "Confirm pins" not clicked (my loop could have; state changes seen were only Revoke and Check stock).
- Side-by-side, Details/expanders on every page individually; the loop clicked buttons by text and only recorded "changed / unchanged".
- Layout board canvas with a real PCB (no Altium here); Outputs/DFM after generation.
- Acceptance live harness, full suite.
- Screenshots exist for 1366 (a-*) and 1024 (b-*), taken during the walk that also did the Revokes: the DFM/Outputs screenshots show post-revoke state.
