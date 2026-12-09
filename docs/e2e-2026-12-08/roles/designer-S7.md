## Video highlights
S7-03-blocker-11-reject-make-anyway-text | Chip says "waiting for route"; real reason hidden inside, with empty "()".
S7-05-make-anyway-recorded | Make anyway: instant toast, main button turns black "Fix the board".
S7-08-outputs-made-21-files | Outputs made, yet header "2 files" against "Altium wrote 21 files".
S7-32-pins-not-checked-accept-all-15 | Primary action is "Accept all (15) without checking": risky default.

# Designer S7 (UI/UX only, from screenshots)

## Confusion entries C207-C225
- C207 real, FRICTION: a new tab opens on "demo" Settings. Fix: open the last-used project on its current stage.
- C208 real, FRICTION (repeat, lost work): text typed in the chat is lost on Enter. Fix: keep the draft until the send succeeds and show an error if it did not send.
- C209 real, FRICTION: the inner-layer preview shows no pours while the chat says they are poured. Fix: draw the pours, or label the preview "pours not drawn".
- C210 real, FRICTION: "record my decision" becomes an open to-do. Fix: a Decision/Note type that does not count as open work.
- C211 real, FRICTION: the Findings list jumps back to the top after each action. Fix: keep the scroll position and focus on the item.
- C212 real, FRICTION: "Next:" does not know about the accepted F-030, and closing the chat collapses Findings. Fix: build Next from live state, and keep panel state.
- C213 real, FRICTION: the stage dots have no labels, and the last dot is DFM. Fix: a label on hover and an optional expanded rail with names.
- C214 real, WRONG (the UI states a false reason): the chip says "waiting for the board (route and check it)" on a routed board, and the inner text has an empty "()". Fix: the chip shows the real reason ("11 JLC rejects"), and drop the empty parens.
- C215 real, FRICTION: the text says "press Make anyway" with no button nearby. Fix: put the Make anyway button inside that blocker panel.
- C216 real, FRICTION: Make anyway works with one click and a toast, unlike accepting F-030, and the main button becomes "Fix the board". Fix: one confirm with an optional reason, the same as accept. After that, "Generate outputs" is the primary action.
- C217 real, FRICTION: after Make anyway everything still reads unfinished (DRC line, Make anyway link, red dot, "Board unfinished" tags with no tooltip). Fix: an "Made with 11 accepted rejects" state, an amber or done dot, and a tooltip on the tag.
- C218 real, FRICTION: the "2/4/6 files" header against "Altium wrote 21 files". Fix: one count, e.g. "6 export files + 21 Altium files".
- C219 real, WRONG (the page contradicts Layout): Outputs shows "23 open" and Layout shows "8 open", and old S1-S4 items and items already done show as open. Fix: one findings source and one count across all pages, with a per-stage filter.
- C220 real, WRONG plus FRICTION: "15 parts (16 designators)" lists 12 names, and the primary button is "Accept all without checking". Fix: matching counts and the full list. Make "Open DFM" the primary action and demote Accept all to a secondary link.
- C221 real, FRICTION: no list of the zip contents and no Gerber/inner-layer view. Fix: show the zip's file list (layer → file) in the preview pane. A layer image is a nice-to-have.
- C222 real, WRONG for the engineer to confirm: the order note shows a stale Hole Size of 2.54 mm. Status "No record" on a generated file is unclear. Fix: "Generated" status, and values read live.
- C223 real, WRONG for the engineer to confirm: "Accepted risks: none" and "138 open" ignore the accepted items, and "115 violations:  below" is missing a number. Fix: split accepted from open, and fill the template value.
- C224 real, FRICTION: the CPL message offers two paths and no recommendation, and one path (fix in Altium) the app cannot do. Fix: recommend one action ("check rotation/offset in JLC preview; expected offset X").
- C225 real, COSMETIC: file names wrap one character at a time when the sheet is open. Fix: truncate with an ellipsis and show the full name on hover, or set a min-width on the Name column.

## Own findings
- [FRICTION] A stack of contradictory notices: S7-08 shows "Needs you", "Checks", the Altium chip and a grey DRC panel at once, and the panel says "6 open conditions: all 2 confirmed requirements are met". The two counts in one sentence contradict each other, and there are four notice styles on one screen. Cause: each check renders its own chip or panel instead of one grouped notice area.
- [FRICTION] With the side sheet open the header breaks (S7-14): the buttons stack vertically and the Altium chip is cut off ("OutJob a..."). The responsive header needs wrapping or overflow.
- [FRICTION] The DRC line "11 to fix · 108 OK at JLC · 19 cosmetic … 138 violation(s) in all" (S7-05) is dense jargon on one line. Show the headline number (11 JLC rejects) and put the breakdown in an expander.
- [FRICTION] Before Make anyway, the main button "Generate outputs in Altium" is greyed out with no reason next to it (S7-03). The reason is only in the panel above. Disabled buttons need an inline reason.
- [COSMETIC] The status "Current" sits next to "Board unfinished" on the same row (S7-15). The two tags send mixed signals; merge them into one status.
- [GOOD] The chat answer in S7-23 is short and well structured (Upload / Next / "Nothing was changed"), and the suggested follow-up chips fit the stage.
- [GOOD] The progress states S7-06 and S7-07 (timer and "Altium working") give clear feedback during generation.
