## Video highlights
S6-19-chat-panel-blank | Chat goes pure white mid-answer; student must hunt "Jump to latest".
S6-32-routed-138-drc | Route board finishes 35/35, but the result is one truncated grey line.
S6-53-swap-usbc-or-make-anyway | Agent says the 0.1 mm limit had no source; "11 the fab rejects" stays on screen.
S6-65-F030-make-it-anyway | "Make it anyway" dialog during DRC: the student fears it starts the Gerbers.

# Designer S6: what the student SEES (UI/UX only)
Evidence checked: S6-07, -13, -19, -22, -29, -32, -53, -55, -59, -65, -66, -69 + confusion log. Scope: clarity, flow, feedback, consistency. Board and engineering truth are left to engineer/lecturer.

## Confusions C167-C206 (real? | severity | fix)
- C167 real | FRICTION | the DRC chip should say who ran it and when ("auto check on reopen, 6 min ago").
- C168 real, repeats in C188 | FRICTION | a click anywhere on the input card should focus the textarea; fix the panel scroll offset.
- C169 real, repeats in C177/C189/C195 | BLOCKER-class UX (top item) | the chat panel blanks while streaming. Fix the render/scroll bug; always keep the last message and the progress line visible.
- C170 real | FRICTION (UI side: the student is sent to Altium, no in-app path) | out of designer scope beyond that; recorded as a system limit.
- C171 real | FRICTION | the badge count must update live; merge duplicate findings for one job.
- C172 real | FRICTION | the answer should give the full table first time; "blocked" with no reason is confusing text.
- C173 real | FRICTION | state the measuring method (centre or edge) next to the number.
- C174 real | COSMETIC | the app must never say "the lecturer"; also a duplicate-finding issue (see C171).
- C175 real (partly fixed after routing: "Inner" appears, S6-55) | FRICTION | list each stack layer by name (L2 GND, L3 PWR).
- C176 real | FRICTION | Escape closes the topmost popup only.
- C177 real (= C169) | as C169.
- C178 real | FRICTION | same as C172; asking twice is the cost.
- C179 real | WRONG-adjacent UX | "4 copper layers" header with no plane warning; show the stack state and a warning chip.
- C180 real | FRICTION | the decision belongs on the finding (Accept with reason); chat chips must be links.
- C181 real | FRICTION | Save must say what un-confirming affects, or not un-confirm for a rule edit.
- C182 real | FRICTION | "Next" should point at the open blockers, not at Route board.
- C183 real | FRICTION | open the last-used project; no blank flash.
- C184 real | FRICTION | a stale conflict with no "keep both" button; re-evaluate on confirm or offer a dismiss.
- C185 real (S6-07 "Next: BOM") | FRICTION | after re-confirm, return to the stage the student came from; say "downstream still valid".
- C186 real | FRICTION | Rules has no stack-up or diff-pair entry and sends the student to Altium. At least show "planes: router makes GND/PWR; pair: router-coupled" read-only.
- C187 real (S6-13: 167 + "board changed") | FRICTION | show the stale count greyed with "re-check", not a bigger red number.
- C188 real (= C168) | as C168.
- C189 real (S6-19 confirmed: the right pane is blank white) | as C169.
- C190 real | FRICTION | the plan for planes and the USB pair should sit on the Rules/Layout page; "most likely +3V3" must not reach the UI.
- C191 real (S6-22 "No source" next to the Idea citation) | WRONG label | tag it "Source: Idea" when it cites the Idea; hide "denied command" boilerplate the student never caused.
- C192 retracted by the student; what remains is real | COSMETIC | add a rough progress bar (n/35 already exists; make it a bar).
- C193 real (S6-32 one-line run-on chip) | FRICTION (top item) | a result card with 3-4 lines: routed n/N, planes, USB pair coupled yes/no, DRC must fix / OK.
- C194 real | FRICTION | there is no Routing state anywhere; Layout keeps "Next: Rules" after routing. Add a Routing sub-state or change Next to Outputs.
- C195 real (= C169, and Jump to latest failed) | as C169.
- C196 real | FRICTION in UI (the truth is the engineer's call) | the route result must state the pair result either way, as the pre-route text promised.
- C197 real | FRICTION | the fab-fail path ends in "go to Altium"; offer a scoped one-click rule.
- C198 real | WRONG feedback | an applied rule with 0 effect passes silently; Check board should report the delta per new rule.
- C199 real | WRONG (top item) | the red label says "the fab rejects these" while the agent says the limit is unsourced. The label must match its source ("below your rule; JLC limit unverified").
- C200 real (S6-53) | FRICTION | chat names a "Make anyway" button that is not on the page (it is a confirm inside Accept); three findings for one problem.
- C201 real (S6-66 chip now DRC only) | FRICTION | keep the route summary on the page after Check board; show the limit + source in Details.
- C202 real (S6-55: one "Inner" toggle, no plane fill, no legend entry) | FRICTION | one toggle per inner layer, planes drawn filled, Inner in the legend.
- C203 real | FRICTION | add net highlight (pick a net or click a track) in the preview.
- C204 real (S6-59 "The tool cannot check this step" on a plane the router made) | FRICTION | the router result should close F-028 on its own; keep the scroll position after an accept.
- C205 real (S6-65/-69) | FRICTION + COSMETIC | rename to "Accept anyway"; the rail should count "accepted"; fix the empty "()"; Check board with no feedback.
- C206 real (S6-69 / S6-13 / S6-32) | FRICTION (top item) | no "stage done" state: the Layout dot is red, Rules is green, Next buttons point in two directions. Add a clear "Routing + check done (N accepted, M open)" banner.

## Own S6 findings
- [BLOCKER] The chat panel goes blank while it streams, 4 times in S6 (3 logged in S5): S6-19, S6-36, S6-50. The student loses the conversation and the progress line, and the recovery (Jump to latest, Ctrl J) is hidden and sometimes fails. Probably one render/virtualised-scroll bug in the chat panel. The student does recover, so it is not a strict blocker, but it is the worst UX item in the run.
- [WRONG] The status label contradicts its source: "11 below JLC's minimum (the fab rejects these)" (S6-66 chip, F-030) against the chat's "JLC's real limit is unknown" (S6-53). The UI states as fact what the system cannot back up, which hits priority (1).
- [WRONG] The provenance tag is wrong: the "No source" orange tag sits next to a cited Idea requirement (S6-22). The tag logic ignores Idea citations.
- [FRICTION] No end-of-stage state for Routing/DRC. Layout says "Next: Rules" after routing (S6-32, S6-69) while Rules says "Next: Outputs" (S6-53). The rail dot stays red after every violation is accepted, and Outputs says "Not made yet ... ()".
- [FRICTION] The route result is a one-line run-on chip, cut off at the right edge (S6-32), and Check board later replaces it, so the route summary is gone (S6-66).
- [FRICTION] Contradictory headline numbers on Rules: "Your board matches the preset" next to "Board DRC: 167 violations" (S6-13). The student cannot tell rules-vs-preset from rules-vs-board.
- [FRICTION] Confirm-dialog wording: "Make it anyway" for accepting one finding (S6-65). The verb belongs to Outputs; at a finding it should be "Accept anyway".
- [FRICTION] Findings churn: badge counts 12, 13, 14, 9, 8, 7 across S6 with overlapping IDs (F-030/F-032/F-033 for one J1 sliver issue). The list jumps to the top after each accept (C204).
- [FRICTION] Chat boilerplate leaks internals: "(Not run: the denied command was not run again; no script ran in this reply)" twice (S6-24, S6-53). The student never saw a denial.
- [FRICTION] The layer preview cannot verify a 4-layer board: one "Inner" toggle, no plane fill, the legend lists only Top/Bottom/Through hole (S6-55), and there is no net highlight.
- [COSMETIC] The routing timer is small and easy to misread (C192: 0:16 read as 6:16). Use a larger timer and a progress bar for n/35.
- [COSMETIC] The idea toast says "1 possible conflict between requirements are listed" (S6-07): grammar.
- Good: routing progress with live "n of 35 nets, round 4" and "cannot be cut short" (S6-29) is clear. Rules side-by-side "Your board / JLC preset" is clean. The Accept dialog with preset reasons is one-click.
