## Video highlights
S3-04-build-click-needs-altium-project | "Build library" press only spawns a red chip; no feedback on the button.
S3-27-chat-squeezed-layout | Chat collapses to a strip after an answer; only a page reload fixes it.
S3-31-answer-next-f002 | Agent says "Tracked: F-002", but the Findings list never shows it (S3-37).
S3-53-f003-added-badge-unchanged | F-003 is Open, yet the badge reads "3 not automated here".

# Designer review, S3 (Library), run 1208
Scope: only what the student SEES. Evidence: screenshots S3-01..56, student-confusions C61-C94.

## Confusion entries (one line each: real? | severity | fix)
- C61 (S2) real | FRICTION | New tab must reopen the last project and page (keep last-opened per browser); 3rd repeat, see C74.
- C62 (S2) real | FRICTION | Change cards for re-used parts need a before/after "role" line (C10: VDD -> U4 VDDIO).
- C63 (S2) real | FRICTION | Proposed-changes box: no nested scroll, grow to content; table goes blank on inner scroll (render bug).
- C64 (S2) real | FRICTION | "Jump to latest" must scroll to bottom and then hide; button stays and view does not move.
- C65 (S2) real | WRONG | Source label "file only, not read" next to numbers taken from that file: the label contradicts the answer. One provenance label per number; page links must land on the cited table.
- C66 (S2) real | FRICTION | Each swap card needs a cost-delta line (+$12 Extended fee) before Approve.
- C67 (S2) real | FRICTION | Closing the PDF viewer must not close the chat panel (repeats as C85).
- C68 (S2) real | FRICTION | "1 step failed" needs a one-line plain cause + "affects cards: yes/no".
- C69 (S2) real | WRONG | "No text in this file" while the agent quotes pins from it: label must say "read from drawing image" (same root as C65/C84).
- C70 (S2) real | FRICTION | "Choose X here" must render option buttons (owner priority: one-click gates).
- C71 (S2) partly UI | FRICTION | When a request cannot be met, say so on the card before Approve; deferral to F-001 was only visible in chat.
- C72 (S2) real | FRICTION | Viewer needs fit-to-width and pan (drag) at zoom; wide drawings are cut off (repeats C91).
- C73 (S2) real | FRICTION | Cost delta per card (C66) + status chips not refreshed after the student checked drawings (no "I checked it" path).
- C74 real | FRICTION | Opens "demo" Settings again (S3-01). Fix as C61; this is the 4th occurrence across the run.
- C75 real | FRICTION (high) | "Build library" with no Altium project should offer "Create Altium project and build" inline in one click, not a silent chip (S3-04).
- C76 real | FRICTION | Progress frozen on "Step 1 of 4" for ~95 s then jumps to done; show part x/26 or a moving step.
- C77 real | FRICTION (high) | After "Library built 26/26" nothing says what is left or when S3 is done; 11 "Pins not checked" + 6 "Datasheet unreadable" chips look like open work (S3-11). Add a short "Library: done / N items left" line.
- C78 real | WRONG | Panel text tells the student to "confirm them" now, Pins tab says not checkable until wired (S3-14 vs S3-16). Contradictory instruction; say "checked after Schematic" in the library stage.
- C79 real | FRICTION | Preview says "Drawn from the KiCad symbol file", panel says "Source: EasyEDA": two sources on one part; pin names missing on a header symbol (content is Alti/engineer's, the mismatch is visible UI).
- C80 real | FRICTION | Pad/pin names (DET-SW, VSS) differ from datasheet words ("Detect switch", "Detect lever"); show the datasheet term as a tooltip/alias.
- C81 real | FRICTION | Typed text lost on first focus (S3-24): input reset on re-render; must never drop typed text.
- C82 real | FRICTION (high, near BLOCKER) | Chat layout collapses after an answer (S3-27); only a reload fixes it, and the reload also drops the "Library built" notice (S3-29).
- C83 real | FRICTION | "Only you can confirm" with no side-by-side drawing vs footprint; F-002 opened without stating what it is; F-001 title stale ("after the first draw").
- C84 real | WRONG | Viewer header "Text extracted" while row says "Datasheet unreadable" for the same PDF; and the linked file has no drawing but nothing tells the student. One status per file.
- C85 real | FRICTION | Same as C67.
- C86 real | WRONG | Agent claims "Tracked on your Findings list: F-002" (S3-31) and the list shows only F-001 (S3-37). A visible claim the UI contradicts.
- C87 real | FRICTION | Mark-done options lack "I checked the library and decided"; title not updated after accept; badge text (see C93).
- C88 real | FRICTION | "Confirm pins" button active but useless in S3 (S3-42); disable with a tooltip "available after wiring".
- C89 real | FRICTION | Rail has no Library step; red "Rules 8" unexplained in this stage (S3-43). Add "Library" under BOM (or a sub-line) and a hover reason for the red 8.
- C90 real | COSMETIC | J1 "Check: 3D model offset" chip in S3 is a DFM-stage item; tag it "later: DFM" (S3-41).
- C91 real | FRICTION | Same root as C72 + C80: show the detect-pad region of the drawing next to the footprint.
- C92 real | FRICTION | Paste/Mask toggles produce no visible change on the EP (S3-51); either draw the layers or disable the toggle when there is no separate data; U1 needs an on-part note "EP paste/vias by hand".
- C93 real | WRONG | Badge "3 not automated here" while F-003 is Open (S3-53); F-002 numbering gap visible. Badge must count Open items.
- C94 real | FRICTION | Accepted reason truncated mid-word with no expand (S3-56); add "more" or wrap fully.

## Own S3 findings
- [WRONG] Phantom finding F-002: S3-31 shows "Step added to your list: F-002", S3-37/S3-53 never show it and the next item becomes F-003. The UI states an item exists that the student cannot see. Cause: the agent's finding-add path and the Findings panel are not the same source.
- [WRONG] Findings badge does not count open items: S3-40/S3-53 read "3 not automated here" while F-003 is Open; before, "1 open finding". The status text changes meaning with content. Cause: the badge picks one category label instead of an open count.
- [WRONG] Contradictory part status in one view: "Datasheet unreadable" chip + "Text extracted" viewer header (C84); "confirm them" + "not checkable yet" (S3-14/S3-16). The owner's top rule is no contradictions; these read as the tool being wrong.
- [FRICTION] Good news in the "Needs you:" slot: S3-11 shows "Library built: 26 of 26 ..." under "Needs you:" with an orange dot, plus the same text again in a grey banner below. One notice, wrong group, shown twice (against the one-notice-area rule).
- [FRICTION] Chat panel layout collapse (S3-27/S3-28) needs a reload; the reload also loses the build notice. Most disruptive UI bug of the stage.
- [FRICTION] No stage end in S3: no Library page/step, "Next: Schematic" appears at once, and the 26 rows keep warning chips. The student cannot tell "done" from "not done" (C77/C89).
- [FRICTION] Mark-done dialog (S3-38) offers only board/Altium wording; for a library check the student had to type a reason (owner: no typed reasons). Add a context option per finding type.
- [FRICTION] Build library needs an extra hidden step (Altium project) found only via a chip (S3-04/S3-05); make it one click.
- [FRICTION] Viewer closes the chat (C67/C85), lost typed text (C81): small, but each breaks the reading flow during a check that needs both open.
- [COSMETIC] Findings item titles are not updated after the decision ("...after the first draw" after accept, S3-40).
- [COSMETIC] Accepted reason truncated mid-word without expand (S3-56).

## Positive (keep)
- Footprint preview is clear: pin 1 marked blue, scale bar, Fit/zoom (S3-51).
- The "What the tool does not do here" list with "Add to my list" is honest and one click (S3-53).
- The Mark-done dialog is a 1-click choice when an option fits (S3-38).

## Counts
Confusions C61-C94: 34 answered; 34 real (C71 partly). WRONG 6 (C65, C69, C78, C84, C86, C93), FRICTION 27, COSMETIC 1.
Own findings: WRONG 3, FRICTION 6, COSMETIC 2.
