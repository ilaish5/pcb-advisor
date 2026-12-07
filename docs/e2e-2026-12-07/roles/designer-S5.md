## Video highlights
- `S5-20-place-failed-no-room-J1.jpg` | After 1.5 min: "J1: no room for the connector", with no edge or fix.
- `S5-13-preview-zoomed-strip.jpg` | The placement preview is a 40 px strip; a student cannot judge the board.
- `S5-24-chip-click-nothing.jpg` | "Save to confirm" chip has no Save button; clicking it does nothing.
- `S5-07-placed-result.jpg` | "Hold J1 there" / "Intended" buttons do not say what they change.

## Entries (C98-C105; C87-C97 are S4 entries and S3 ones were answered earlier)

- **C98** | Theme **G** | **FRICTION** | UI cause: the preview is `.pv-stage{flex:1;min-height:0}` inside `.pv{height:100%}` (`ui\styles\previews.css:7,23`); `pcbHTML` (`ui\js\views\previews.js:888-905`) puts the constraint card, steps note, routing notice and the Findings card (`ledgerCardHTML`, `previews.js:904`) in the same column, so the stage gets only what is left (about 40 px, `S5-13`). | Fix: give `.pv-stage` a `min-height:min(60vh,520px)` (and `.pv-note`, ledger card `flex:none`) so the page scrolls instead of squeezing the board; move "Findings on this page" below the board.
- **C99** | Theme **B** | **FRICTION** | UI cause: the meta line at `previews.js:896` reads `copper` from the old SVG `data-copper-layers` and falls back to `b.layers`; before Place parts the file still has 2 layers and the 152.4 x 101.6 board, while Idea says 4 layers and 50 x 50. The warning for size is a separate button, not in the header. | Fix: when the board in the file differs from the idea (layers or size), show the header meta as "File: 2 layers, 152 x 102 mm / Idea: 4 layers, 50 x 50 mm" in warn tone, and make "Place parts" the one filled button.
- **C100** | Theme **H** | **FRICTION** | UI cause: `viewHeader` always adds the "Side by side" icon (`ui\js\kit.js:141`, `act: 'side-open'`); on Layout it opens the last document (TYPE-C datasheet) with no label and a tooltip that appears only on hover. | Fix: label it by what it opens ("Datasheet"), hide it on the Layout page (`side: false` in `pcbHTML`), or make it open the part list for this board.
- **C101** | Theme **E** | **FRICTION** | UI cause: `ui\js\views\constraints.js:45-48` renders "Hold J1 there" and "Intended" with only a hover `title` for "Intended" and nothing for Hold; the heading "Requirements no constraint holds" (`constraints.js:49`) is a sentence fragment. | Fix: reword the heading "Your requirement says J1 and J2 on the left edge, but nothing enforces it", and the buttons "Enforce: keep J1 on the left edge (applies at next Place parts)" and "Not needed, hide".
- **C102** | Theme **G** | **FRICTION** | UI cause: `consSettle` (`constraints.js:53-56`) calls `refresh(true)` and the rows disappear without a toast or any line in the page; because the card height changes, `.pv-stage` height changes (same layout cause as C98), so the preview jumps from strip to large. | Fix: after Hold show a toast "J1, J2 held on the left edge. Press Place parts to apply" and keep a small "Held: J1, J2 (left edge)" line; fix the stage min-height (C98).
- **C103** | Theme **A** | **BLOCKER-LIKE FRICTION** | UI cause: the place step (`previews.js:335`, `PV_STEPS.place`) shows a bar with the raw Altium error "J1: no room for the connector on an edge of the board" (`S5-20`) after 1.5 min; the same bar still draws the old board, so the student cannot tell the file state; there is no "your board is unchanged" line. | Fix: on failure print "Board unchanged (previous placement kept). J1 and J2 cannot both be held on a 50 mm left edge" plus two buttons ("Release the hold", "Hold J2 on another edge"); and run a quick fit check when Hold is pressed, before the 90 s Place.
- **C104** | Theme **D** | **FRICTION** | UI cause: chat label at `ui\js\chat.js:546` says "Constraint changed (Save to confirm)", but the Layout page has no confirm control; the only place where proposals are saved is the Idea page (`chat.js:480,493`). The chip is a plain span with no click handler. | Fix: make the chip a button "Save constraint" that calls the same confirm API, or auto-save in the stage the page is in and say "Saved: J2 on the right edge".
- **C105** | Theme **A** | **FRICTION** | UI cause: same error text and bar as C103 (`previews.js:335`, `S5-26`); the message is shown twice in a row unchanged after the student changed the constraint, so it looks like the change was ignored; no timestamp, edge or needed size. | Fix: include the edge tried, the connector size and the free length ("J1 needs 9 mm on the left edge; 0.5 mm of 50 mm is free after J2"), and add a "Release J1 hold" button to the bar.

## Other findings (S5)
- [FRICTION] Theme B: the footer under the chat says "Claude Code CLI - sonnet" while the previous message is tagged "Antigravity CLI" (`S5-07`, `S5-20`); same cause as C71 (`ui\js\chat.js:1100`). Fix: label each message with its engine and update the footer on switch.
- [FRICTION] Theme B: the warnings banner "50 parts placed, outline kept, saved and checked against the netlist" is orange with "Show 3 warnings" (`S5-07`) and overlaps the preview strip, hiding the board; it needs a Dismiss to see anything. Fix: show it in the flow above the board, not on top of it; use info tone with "3 warnings" as a link.
- [FRICTION] Theme C: "Place parts" stays the plain button and the "Next: Rules" button is offered although 3 warnings and the held-edge failures are open (`S5-26`). Fix: show "Next: Rules (3 open)".
- [FRICTION] Theme I: warnings "Y2 8.1 mm from U1 pin 4 (limit 5)", "2 of 5 supply pins no cap within 3 mm" (`S5-08`) have no pointer to which part to move or whether it matters. Fix: add a "Show in preview" link that highlights the part, and one sentence on the rule.
- [COSMETIC] "Findings on this page / What the tool does not do here (3)" is large static text on every Layout view (`S5-07`), pushing the board out of view; collapse it by default.

## Count per theme (C98-C105)

| Theme | Count | Entries |
|---|---|---|
| A Silent / long waits, no useful end message | 2 | C103, C105 |
| B Page, chat and numbers disagree | 1 | C99 |
| C Green / "done" over unverified state | 0 | (other finding: Next: Rules) |
| D Tool cannot do it, no tracked state | 1 | C104 |
| E Chat format / consent mismatch | 1 | C101 |
| F Agent contradicts itself | 0 | - |
| G Previews cannot be inspected | 2 | C98, C102 |
| H Start-up, navigation | 1 | C100 |
| I Numbers that need explaining | 0 | (other finding: warnings) |
| J Missing output | 0 | - |
| **Total** | **8** | C98-C105 |
