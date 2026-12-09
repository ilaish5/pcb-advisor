## Video highlights
S5-08-13s-no-progress | "Set board" button just greys out; no progress for 2.5 minutes.
S5-25-placed-46-parts-4-layers | 46 parts placed; warnings only in a chat bubble, not Findings.
S5-36-answer-5-findings-two-choices | Agent: "move them yourself in Altium" plus two one-click choices.
S5-47-final-state-stop-before-routing | Unrouted-net DRC shown as 155 "fab rejects", with 11 findings.

# Designer review, S5 (Placement), what the student sees

## Confusion entries C144-C166
- C144 real | FRICTION | a cold tab shows a blank white card with no spinner (S5-01). Show a loading skeleton or "Loading project..." at once.
- C145 real | FRICTION | two separate "Needs you" chips for the size and layers that the idea already defines (S5-05). Offer one "Set up board from idea" action, or do it automatically when the layout opens.
- C146 real | FRICTION (high) | the resize button only greys out, with no timer or status line, while Placing has a full progress box (S5-07/08/11/12). Use the same progress box as Placing for every Altium action.
- C147 real | FRICTION | the result is silent: the chip disappears and nothing confirms it (S5-13). Show a one-line "Board set to 50 x 50 mm" in the notice area.
- C148 real | FRICTION | holes and connector edges are never shown as decided. The "keep the holes" chip says nothing about where the holes are. List the hole count and positions taken from the idea on the board-setup chip.
- C149 real | FRICTION | the header shows "2 copper layers" until placing runs, and the chip text puts the fix inside another action. Give it its own "Set 4 layers" button, or fold it into C145's single setup action.
- C150 real | FRICTION | the wheel zooms the preview while the page is scrolling, a scroll trap. Zoom only after a click into the preview, or with Ctrl+wheel.
- C151 real | FRICTION (high) | a consequence of C150 plus missing state: the click landed on another element and the page did not say "not running". Fix C150, and keep the "Place parts" button in one fixed spot.
- C152 real | COSMETIC | the progress box wraps "A. · Altium is working" over 3 lines when the chat is open (S5-24). Make it a one-line status, or truncate the "A." label.
- C153 real | FRICTION | red rail dots are used for "not started/blocked" stages, so red reads as error (S5-25). Make not-started stages grey, and keep red for real errors.
- C154 real | FRICTION (high) | placement errors appear only in a chat bubble and the Checks chip; Findings says "1 open" (S5-25/28). Every warning that needs action must be a Finding at once.
- C155 real | FRICTION | the orange chip has a success-sounding title (S5-27). Name the chip after the problem: "3 placement warnings".
- C156 real | FRICTION | the refdes are unreadable at the preview size and there is no hover info (S5-29/30). Add a hover tooltip (refdes + BOM role), and let the preview use the full width.
- C157 real | FRICTION (high) | the app raises the warning but gives no browser action to fix it; the answer is "move it in Altium" (S5-36). At least offer "re-place with these constraints", or say before placing that fine moves are manual.
- C158 real | WRONG (as shown) | the placer chip and the agent give different cap-to-pin mappings, and the student must choose without the data. One source of truth: show the BOM role in the choice chips. (The engineer owns the correctness.)
- C159 real | FRICTION | crystal, ESD and edge issues appear only when the student asks (S5-37). Whatever the system knows to check, it shows unasked, in Findings.
- C160 real | FRICTION | "probably within 3 mm" contradicts the measured 3.3/4.5 mm on the same screen. The chat must quote the measured number or say "not checked".
- C161 real | FRICTION | the VCAP cap is reported late, in a second answer. Same fix as C159. The student loses trust in the first check.
- C162 real | FRICTION | F-013 and F-018 duplicate each other, and the count disagrees with the visible list (S5-42). Merge findings about the same parts; the count must match the items shown.
- C163 real | FRICTION (high) | "I did it" asks for a typed promise on something the tool cannot verify, and against the owner's rule of no typed reasons. Let "Check board" re-measure the placement rules and close these findings automatically.
- C164 real | FRICTION (high) | "Check board" before routing shows a red chip and "155 below JLC's minimum (the fab rejects these)" for unrouted nets (S5-45/47). Hide Un-Routed Net before routing, or label it "expected - routing comes next". The "fab rejects" wording is false for unrouted nets.
- C165 real | FRICTION | F-021's details say only "Hole Size: hole (4)" (S5-46). Name the objects, the size against the limit, and one fix line.
- C166 real | FRICTION | there is no "Placement done / N left" state, and the rail state "Placed, not routed" exists only in the aria-label (S5-47). Show the stage state visibly on hover and in the page header.

## Own findings (S5)
- [FRICTION] Altium actions give inconsistent feedback: Placing has a progress box with a timer (S5-22..24), but Set board has none (S5-08..12) and Check board shows only "Checking" (S5-44). The cause is that each action has its own UI path. One shared progress or result component would fix all three.
- [FRICTION] The notice area overflows: the Checks chip line is truncated mid-word ("155 JLC-reje...", S5-45/47). It holds raw DRC text, which goes against "one uniform notice area, fewer notices". Show "DRC: 167 (155 unrouted, expected)" plus a link.
- [FRICTION] The title is truncated: "4 copper l..." and "2 copper layer..." appear whenever the chat panel is open (S5-24/25/36). The header loses its key fact. Wrap the action buttons, or shorten the label to "4L".
- [FRICTION] Findings use mixed button sets: "I did it" (F-005, F-013..) versus "Done, check again / Accept with a reason" (F-020+), with no visible rule for which is which. Use one pattern: Check again + Accept.
- [COSMETIC] The layer legend above the preview ("Top / Bottom / Through-hole") is unreadably small (S5-25/36).
- [COSMETIC] After placement the chat shows an S4 message ("Next: press Check schematic, then Place parts") above the result (S5-25). The guidance is stale, and the newest result is hidden below it.
- [GOOD] The two one-click choice chips in the agent answer (S5-36) follow the low-friction rule well. Placing's progress box explains that the step cannot be cut short and ends by itself.
