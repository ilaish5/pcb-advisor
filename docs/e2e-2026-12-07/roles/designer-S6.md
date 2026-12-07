## Video highlights
- `S6-07-altium-working-no-count.jpg` | The routing counter vanishes; only "Altium is working" remains for a minute.
- `S6-09-route-rejected-346.jpg` | "Route rejected: 346 problems" says nothing about nets routed or whose fault the 346 are.
- `S6-15-drc-result-287.jpg` | DRC says 158 un-routed; the rejection said 3. Two numbers, no explanation.
- `S6-16-drc-findings-details.jpg` | 115 JLC-reject items on one connector, each with its own Accept button.

## Entries (C109-C114; C98-C108 are S5 entries, answered in designer-S5.md)

- **C109** | Theme **A** | **FRICTION** | UI cause: `pvStepNote` (`ui\js\views\previews.js:486-489`) shows the per-net line only while `pvRun.steps` has more than one entry; the last step then falls back to the generic `PV_STEPS[pvBusy].busy` text ("Altium is working", `S6-07`) with the hint "This step cannot be cut short". The routed count (`pvStepText`, `previews.js:516`) is dropped, and the end is the bare rejection (`S6-09`) with no routed total. | Fix: keep the last known count in the status line ("24 of 35 nets routed, now checking the result with Altium's DRC, up to 1 min"); a rejection title that opens with the count: "Route rejected: 24 of 35 nets routed, but 346 new problems".
- **C110** | Theme **I** | **FRICTION** | UI cause: `pvOutcomeHTML` (`previews.js:1051-1060`) prints the title, "Restored from backup ... sha256 41442b1b32fc" (hash noise for a student) and the cause as raw coordinate pairs from `o.causes` (`S6-09`: "track at (1901.575, 1842.52) (4)"). It never separates "new because of the route" from "already on the board", and it names the objects only by coordinates. | Fix: replace the hash with "Board file is exactly as before the route"; show "346 new (route) / 0 were there before" or "N of them already existed" next to the title; name the cause by designator or text ("silk text of J1, R5"), with coordinates only inside Details.
- **C111** | Theme **D** | **FRICTION** | UI cause: the "What the tool does not do here (3)" card (`S6-09`, `S6-13`) plus the ledger give "Not automated ... Add to my list" and the chat adds F-014, F-015, F-016 for the same silk problem next to F-013, so one problem has 4 rows and the only action is "I did it" in Altium. The partial-route button exists in code (`previews.js:493`, `1055`) but was not offered in `S6-09`, so there is no way to keep the routing that worked. | Fix: one finding per cause (merge the chat-added steps into F-013, `ledger.js`); always show "Route the rest and keep it" on a rejected route; add a "Tool-fixable: move silk text off pads" button, or say plainly that the fab clips silk, and offer "Accept silk-to-mask as cosmetic" with one click.
- **C112** | Theme **B** | **FRICTION** | UI cause: the route note (F-013 "3 un-routed connections") and the DRC banner (`S6-15`: "Un-Routed Net 158") are written by two different code paths with different wording and no link; after the restore the board has no tracks, which the page never says. | Fix: under the DRC banner add "Board is unrouted since the route was rejected (the 3 un-routed after routing no longer applies)"; mark F-013 text as "result of the rejected run" and close it when the restore is shown; use one phrase ("connections not routed") in both.
- **C113** | Theme **D** | **FRICTION** | UI cause: `ledger.js:32-35` gives every DRC row the same two buttons, "Done, check again" and "Accept with a reason"; 115 slivers on J1 are shown as F-020 with a long unreadable pad-pair list (`S6-16`), and nothing says that the cause is the library footprint (S3) or links back to the BOM row of J1. | Fix: group by component ("J1: 119 of 171 JLC-reject items, from its footprint") with a "Fix the part in Library" link to the J1 BOM row; collapse the pair list to the first 3 plus "112 more"; for JLC-reject groups show "Accept" as a secondary link with a bulk confirm, not 115 separate decisions.
- **C114** | Theme **D** | **COSMETIC** | UI cause: F-023 (`S6-16`) is a DRC row ("Board Clearance: text H3 (1)") and the ledger offers only "Done, check again" or "Accept with a reason"; the page does not say that only text moving in Altium fixes it, nor that the placer produced the labels. | Fix: add the same "Not automated: move text in Altium" label used elsewhere (`S6-13`) on such rows, with "Add to my list" removed because it already is a row; ask the placer step to keep hole designators inside the outline.

## Other findings (S6)
- [FRICTION] Theme B: the chat footer still says "Claude Code CLI - sonnet" (`S6-09`, `S6-16`) although stage 6 runs on Antigravity; same cause as C71 (`ui\js\chat.js:1100`). Fix: update the footer on engine switch and label each message with its engine.
- [FRICTION] Theme G: the board preview is the floating bar over a strip (`S6-09`, `S6-15`): the rejection banner sits on top of "Findings on this page" and the zoom controls, hiding the heading and the first rows; nothing shows the board before or after routing. Fix: show banners in the page flow above the board, and give the preview `min-height` as in S5 (C98).
- [FRICTION] Theme A: the rejection text and DRC banner both end with no "what next" for the main goal (a routed board); "Route again" will most probably give the same 346 again. Fix: label it "Route again (same result expected until silk is moved)" or disable until a finding changes.
- [COSMETIC] The DRC banner is red but contains ordinary numbers ("171 JLC-reject, 108 JLC-accept, 8 cosmetic") in a single long sentence (`S6-15`); show it as three counted chips.
- [COSMETIC] Nav shows "Layout 1" while the ledger lists 8+ open findings (`S6-16`); the badge counts something else, unexplained. Fix: count open findings, or title the badge.

## Count per theme (C109-C114)

| Theme | Count | Entries |
|---|---|---|
| A Silent / long waits, no useful end message | 1 | C109 |
| B Page, chat and numbers disagree | 1 | C112 |
| C Green / "done" over unverified state | 0 | - |
| D Tool cannot do it, no tracked state | 3 | C111, C113, C114 |
| E Chat format / consent mismatch | 0 | - |
| F Agent contradicts itself | 0 | - |
| G Previews cannot be inspected | 0 | (other finding: preview/banner overlap) |
| H Start-up, navigation | 0 | - |
| I Numbers that need explaining | 1 | C110 |
| J Missing output | 0 | - |
| **Total** | **6** | C109-C114 |
