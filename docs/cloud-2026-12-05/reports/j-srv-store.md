# J2 batch `store.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/store.py`: 316. Failed: 13. Not on a page (agent prompt, regex, header, API-only validation): 184. Passed: 119.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-store-b0f1 | no footprint lock: a new line or a change with no LCSC code proves nothing | T1 | 'footprint lock' is an internal term not explained on the page. | The footprint was not compared with the old part: a new line or a change with no LCSC code proves nothing | no metric reads this wording |
| srv-store-3a74 | no footprint lock: the change is more than an order swap ({list:set(changes) - set(ORDE}) | T1 | 'no footprint lock: the change is more than an order swap' is internal. | The footprint was not compared with the old part because more than the order number changed | no metric reads this wording |
| srv-store-6094 | no footprint lock: {m['match']} ({m['why']}): a design change | T1 | Same internal term plus a matcher code. | The footprint was not compared with the old part: {reason} | no metric reads this wording |
| srv-store-89ab | no footprint lock: {exc} | T1 | 'no footprint lock: {exc}' quotes a raw exception. | The footprint could not be compared with the old part ({short reason}) | no metric reads this wording |
| srv-store-0404 | the library was not marked current: {exc} | T2 | Raw exception and no action. | The library was not marked as up to date ({short reason}). Press Build library on the BOM page. | no metric reads this wording |
| srv-store-5592 | this change moved designators together with {list:(c['id'] for c in cards}, so both are undone together, and that cannot be done: {exc} | T1 | Quotes card ids and a raw exception. | This change moved designators together with another change, so both must be undone together, and that could not be done. Undo the later change first. | no metric reads this wording |
| srv-store-5b93 | topic exists | T2 | 'topic exists' says nothing about what to do. | A requirement with this topic already exists: pick another topic, or edit that one. | no metric reads this wording |
| srv-store-0e5b | checked before evidence records existed: press Re-check datasheets to verify the pins again | T1 | 'evidence records' is internal. | this part was checked before the tool kept a note of what it was checked against: press Re-check datasheets to verify the pins again | no metric reads this wording |
| srv-store-89d6 | the evidence record is incomplete: press Re-check datasheets to write it again | T1 | 'the evidence record is incomplete' is internal. | the note of what these pins were checked against is incomplete: press Re-check datasheets to check them again | no metric reads this wording |
| srv-store-552e | Warning (the outputs are still made): {list:said}. Check them in DFM > Unverified parts before you order: verify, fix or accept each. | T1, T3 | The capture (final-e2e-4l Outputs) shows '10 parts have (11 designators) pins nobody checked…' then a list of 11 names, next to '10 unverified parts … (U1, U3, F1, J1, J2, Y1, Y2, SW1, D3, D4)' (10 names): two lists for the same set differ (SW2) and the grammar is broken. | Warning (the outputs are still made): 10 parts (11 designators: U1, U3 …) have pins nobody has checked against a datasheet. Check them in DFM > Unverified parts before you order: verify, fix or accept each. | no metric reads this wording |
| srv-store-90ca | the board changed since its last check (that check counted DRC Un-Routed {out['unrouted']}), so nothing on record says the copper is complete | T1 | Capture: 'that check counted DRC Un-Routed 0), so nothing on record says the copper is complete' — rule name and 'on record' in the main sentence. | The board changed after its last check, so the tool cannot tell whether every net is routed. Press Route board, or route by hand in Altium and press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-store-e15d | the board has unrouted nets (DRC Un-Routed {out['unrouted']}{f', {len(nets)} open' if net}){shown} | T1 | '(DRC Un-Routed 3, 2 open)' shows two numbers for one thing and a rule name. | the board has {n} unrouted net(s): {names} | no metric reads this wording |
| srv-store-a4ad | . No datasheet could be fetched for {list:(r for f in got['failed}: {got['failed'][0]['why']} | T2 | Recheck result 'No datasheet could be fetched for {refs}: {why}' gives the raw fetch reason and no action. | No datasheet could be fetched for {refs} ({short reason}). Upload the PDF on the Sources page, then press Re-check datasheets. | no metric reads this wording |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-store-a9cb | no exact MPN match | pass | pass | BOM risk chip 'no exact MPN match': says the supplier search found no exact match; the line's Check stock result is the context. |
| srv-store-8b93 | no current | pass | pass | Fragment 'no current' in a net-current proposal note ('now no current'): true state. |
| srv-store-b0f1 | no footprint lock: a new line or a change with no LCSC code proves nothing | fail | pass | 'footprint lock' is an internal term not explained on the page. |
| srv-store-3a74 | no footprint lock: the change is more than an order swap ({list:set(changes) - set(ORDE}) | fail | pass | 'no footprint lock: the change is more than an order swap' is internal. |
| srv-store-6094 | no footprint lock: {m['match']} ({m['why']}): a design change | fail | pass | Same internal term plus a matcher code. |
| srv-store-28cd | cpl_rotation must be a number of degrees, a multiple of 90 | n/a | n/a | n/a: raised in cpl_rotation_value; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-be3f | cpl_rotation must be a number of degrees, a multiple of 90, not {value} | n/a | n/a | n/a: raised in cpl_rotation_value; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c52a | cpl_rotation must be a multiple of 90 degrees, not {value} | n/a | n/a | n/a: raised in cpl_rotation_value; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-37a8 | No card: {list:both} is already waiting to go on line {q['line']} (card {q['id']}); a designator is on one line only. Reject that card first, or use … | n/a | n/a | n/a: raised in _plan_ref_moves; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-9cbd | No card: {r} is on line {other} already (this card is for line {line}); a designator is on one line only. Propose taking {r} off line {other} first (… | n/a | n/a | n/a: raised in _plan_ref_moves; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-ec65 | {line} would have no refs left: reject its card instead | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-0e14 | No card: {list:map()} {'is' if len(unstored) == 1 e} not stored in the BOM (a BOM line holds: {list:BOM_FIELDS}), so approving it would change nothin… | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-eaa8 | are | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-cfe2 | is | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-cd62 | no BOM line {line} (use new: true to propose a new line) | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-5578 | {line} has no CPL rotation offset to clear | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-77d5 | qty must be a whole number of parts, 1 or more, not {want} | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d87c | qty {want} is fewer than the {len refs} refs of {line} ({list:map()}): remove the refs you do not want (changes.remove) instead | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f575 | qty {want} for {line}: it has no designator to number the extra parts from; send changes.refs with all {want} | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fab7 | no field | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-ff93 | No change: line {line} already has {shown}; no card was created{' (the earlier waiting card } | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f19d | (the earlier waiting card for this line was replaced and withdrawn) | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-1097 | No new card: the same change to line {line} is already waiting for approval ({q['id']}) | n/a | n/a | n/a: raised in propose_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-8f14 | refs must be a list of designators | n/a | n/a | n/a: raised in _split_refs; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-87a9 | no BOM line {line} | n/a | n/a | n/a: raised in propose_bom_delete; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-eaa8-2 | are | n/a | n/a | n/a: raised in propose_bom_delete; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-cfe2-2 | is | n/a | n/a | n/a: raised in propose_bom_delete; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f058 | {list:missing} {'is' if len(missing) == 1 el} not on line {line} (its refs: {', '.join(have) or 'none'}) | n/a | n/a | n/a: raised in propose_bom_delete; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-476a | none | n/a | n/a | n/a: raised in propose_bom_delete; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-33cd | line {line} is no longer in the BOM | pass | pass | Approve of a delete card whose line is gone: says the line is no longer in the BOM; nothing to do. |
| srv-store-eaa8-3 | are | pass | pass | Verb fragment ('is'/'are') completing the sentence of its neighbour row; judged there. |
| srv-store-cfe2-3 | is | pass | pass | Verb fragment ('is'/'are') completing the sentence of its neighbour row; judged there. |
| srv-store-0c0a | {list:missing} {'is' if len(missing) == 1 el} no longer on line {line} | pass | pass | Approve of a delete card whose refs moved: names the refs no longer on the line; nothing to do. |
| srv-store-eaa8-4 | are | pass | pass | Verb fragment ('is'/'are') completing the sentence of its neighbour row; judged there. |
| srv-store-cfe2-4 | is | pass | pass | Verb fragment ('is'/'are') completing the sentence of its neighbour row; judged there. |
| srv-store-4d19 | {list:clash} {'is' if len(clash) == 1 else} in the BOM again; delete or change that first, then undo | pass | pass | names the next step |
| srv-store-3cb6 | a line {line} is in the BOM again; delete it first, then undo | pass | pass | names the next step |
| srv-store-6c52 | line {line} no longer exists | pass | pass | plain |
| srv-store-c2d2 | the refs of {line} were changed after this; undo that later change first | pass | pass | names the next step |
| srv-store-59d3 | diagram must be an object | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-bfed | shapes, connectors, and frames must be arrays | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-cc48 | too many shapes (max 500) | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-2ed9 | too many connectors (max 500) | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-7926 | too many frames (max 100) | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-76cb | shape must be an object | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c55b | invalid shape id: {sid} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-5ec4 | unknown shape type: {stype} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c019 | shape {sid} field {num_field} must be finite number | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-2d2d | shape {sid} dimensions out of range | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c175 | shape {sid} text must be string <= 2000 chars | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-83f5 | shape {sid} invalid fill | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a90a | shape {sid} invalid stroke | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-65f3 | shape {sid} invalid strokeStyle: {stroke_style} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-83ff | shape {sid} invalid strokeWidth | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d771 | shape {sid} invalid fontSize | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a2f2 | shape {sid} invalid fontSize: {font_size} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-1fd2 | shape {sid} invalid align: {align} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-52e3 | shape {sid} field z must be finite number | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a71d | connector must be an object | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d0b4 | invalid connector id: {cid} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-872d | connector {cid} {name} must be object | n/a | n/a | n/a: raised in validate_diagram > validate_endpoint; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-991f | connector {cid} {name} shape invalid | n/a | n/a | n/a: raised in validate_diagram > validate_endpoint; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c23a | connector {cid} {name} invalid point: {point} | n/a | n/a | n/a: raised in validate_diagram > validate_endpoint; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-ec98 | connector {cid} {name} references unknown shape: {ep['shape']} | n/a | n/a | n/a: raised in validate_diagram > validate_endpoint; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-b2fa | connector {cid} {name} invalid side: {side} | n/a | n/a | n/a: raised in validate_diagram > validate_endpoint; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-e197 | connector {cid} {name} coordinates must be finite | n/a | n/a | n/a: raised in validate_diagram > validate_endpoint; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fe5a | connector {cid} {name} must have shape or x,y | n/a | n/a | n/a: raised in validate_diagram > validate_endpoint; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-371c | connector {cid} label must be string <= 500 chars | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-bbdd | connector {cid} invalid stroke | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-2592 | connector {cid} invalid style: {style} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-dbd2 | connector {cid} invalid arrows: {arrows} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-ce3d | connector {cid} invalid route: {route} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-5eb9 | frame must be an object | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-8a67 | invalid frame id: {fid} | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-19ba | frame {fid} field {num_field} must be finite number | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-849c | frame {fid} dimensions out of range | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a0f5 | frame {fid} title must be string <= 500 chars | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-32c1 | frame {fid} invalid stroke | n/a | n/a | n/a: raised in validate_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-6d15 | a net name is needed | n/a | n/a | n/a: raised in propose_net_current; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-b033 | current_a must be a number of amps, not true / false | n/a | n/a | n/a: raised in propose_net_current; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d53a | current_a must be a number of amps | n/a | n/a | n/a: raised in propose_net_current; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-78f9 | current_a must be a positive number of amps (or empty to clear it) | n/a | n/a | n/a: raised in propose_net_current; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a5e2 | decision must be approved or rejected | n/a | n/a | n/a: raised in _decide; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-4af0 | no such proposal: {pid} | n/a | n/a | n/a: raised in _decide; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c6da | proposal already {prop['status']} | n/a | n/a | n/a: raised in _decide; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f86b | Refused: {r} is already on line {k}, … (the card is for line {q['line']}); a designator is on one line only. Move it off the other line first | pass | pass | says what to do first (move the designator off) |
| srv-store-59d3-2 | diagram must be an object | n/a | n/a | n/a: raised in _decide; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-686f | {k} must be an array | n/a | n/a | n/a: raised in _decide; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-e138 | Refused: {r} is already on line {k}, … (the card is for line {prop['line']}); a designator is on one line only. Move it off the other line first | pass | pass | same |
| srv-store-89ab | no footprint lock: {exc} | fail | pass | 'no footprint lock: {exc}' quotes a raw exception. |
| srv-store-0404 | the library was not marked current: {exc} | pass | fail | Raw exception and no action. |
| srv-store-4af0-2 | no such proposal: {pid} | n/a | n/a | API only: /api/undo is posted from undo buttons that carry ids of existing proposals (core.js:522 area); a stale tab is the only way here. |
| srv-store-ab07 | this change is already undone | pass | pass | plain; nothing to do |
| srv-store-66c1 | only an applied change can be undone | pass | pass | plain |
| srv-store-b4ee | the diagram was edited after this change; undo is refused so those edits are not lost | pass | pass | says why the undo is refused |
| srv-store-398d | the current of {net} was changed after this; undo that later change first | pass | pass | names the next step (undo the later change first) |
| srv-store-6535 | this change left no BOM entry to undo | pass | pass | plain |
| srv-store-e945 | line {entry['line']} no longer exists | pass | pass | plain |
| srv-store-80ed | {entry['line']} was changed after this ({k} is now {cur.?}); undo that later change first | pass | pass | names what to do first |
| srv-store-5592 | this change moved designators together with {list:(c['id'] for c in cards}, so both are undone together, and that cannot be done: {exc} | fail | pass | Quotes card ids and a raw exception. |
| srv-store-fbfc | no sheet {sid} (sheets: {', '.join(sheet_ids(project)}) | n/a | n/a | n/a: raised in remove_sheet_logged; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-7b21 | no sheet {o} (sheets: {', '.join(sheet_ids(project)}) | n/a | n/a | n/a: raised in rename_sheet_logged; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-b0a6 | no such change: {cid} | n/a | n/a | n/a: raised in undo_sheet_write; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-ab07-2 | this change is already undone | n/a | n/a | n/a: raised in undo_sheet_write; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-2712 | sheet {ch['sheet']} was written again after this; undo that later change first | pass | pass | names the next step |
| srv-store-abbb | sheet {old} exists again: remove or rename it first, then undo the rename | pass | pass | names the next step |
| srv-store-9a11 | {doc} belongs to sheet {list:others} now; undo or rename that first | pass | pass | names the next step |
| srv-store-9a11-2 | {doc} belongs to sheet {list:others} now; undo or rename that first | pass | pass | names the next step |
| srv-store-90fd | not an editable BOM field: {field} | n/a | n/a | n/a: raised in edit_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a42a | footprint_lock is set only by a proposal that proves the footprint is the same | n/a | n/a | n/a: raised in edit_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-87a9-2 | no BOM line {line} | n/a | n/a | n/a: raised in edit_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-95d0 | Refused: {r} is already on line {k}, … (this is line {line}); a designator is on one line only | n/a | n/a | n/a: raised in edit_bom; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-59d3-3 | diagram must be an object | n/a | n/a | n/a: raised in _normalise_idea; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-399f | no saved version {n} | pass | pass | plain |
| srv-store-6378 | description must be text of at most {GOAL_MAX} chars | pass | pass | gives the limit |
| srv-store-cd45 | description is empty | pass | pass | plain |
| srv-store-4e1b | no proposed description | n/a | n/a | Reachable only from a stale tab (the Confirm/Dismiss description buttons are drawn only while a proposed description exists, idea.js). |
| srv-store-6974 | topic must be 1-60 chars | pass | pass | gives the limit |
| srv-store-2e2f | text must be 1-1000 chars | pass | pass | gives the limit |
| srv-store-050b | requirement not found | pass | pass | plain (stale tab) |
| srv-store-5b93 | topic exists | pass | fail | 'topic exists' says nothing about what to do. |
| srv-store-050b-2 | requirement not found | n/a | n/a | Reachable only from a stale tab (idea.js draws delete/confirm on listed requirements). |
| srv-store-3182 | no requirement with topic {topic} | pass | pass | plain |
| srv-store-9e27 | from and to must be integers | n/a | n/a | n/a: raised in move_idea_item; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-135a | indices out of range | n/a | n/a | n/a: raised in move_idea_item; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-8d60 | the unit must be mm or cm | pass | pass | plain |
| srv-store-9988 | the board width and height must be numbers | pass | pass | plain |
| srv-store-017b | the board width and height must each be between 10 and 500 mm | pass | pass | gives the allowed range |
| srv-store-394d | no undo history | n/a | n/a | n/a: raised in _undo_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-394d-2 | no undo history | n/a | n/a | n/a: raised in _undo_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-394d-3 | no undo history | n/a | n/a | n/a: raised in _undo_diagram; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-4ed4 | ops must be a list | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-7e09 | too many ops (max 100) | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-dda7 | op must be an object | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a699 | op requires op or type field | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c55b-2 | invalid shape id: {sid} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-e7e1 | shape {sid} already exists | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-5ec4-2 | unknown shape type: {stype} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-2dcf | shape dimensions out of range | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-cccc | shape coordinates must be finite | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-dfb6 | text must be <= 2000 chars | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-098c | invalid fill: {fill} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-beba | invalid stroke: {stroke} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-849ca | invalid strokeStyle: {stroke_style} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-6009 | invalid strokeWidth | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fa56 | invalid fontSize | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fa52 | invalid fontSize: {font_size} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-b774 | invalid align: {align} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-6f6d | update_shape requires id | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d2d2 | shape {sid} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f5c7 | unknown shape type: {op['type']} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f69a | field {num_f} must be finite | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-4f6c | field {num_f} out of range | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-72b3 | text <= 2000 chars | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-28ea | invalid fill | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f568 | invalid stroke | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-3a04 | invalid strokeStyle | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-6009-2 | invalid strokeWidth | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fa56-2 | invalid fontSize | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fa56-3 | invalid fontSize | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-cbf5 | invalid align | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-11cf | z must be finite | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-965e | delete_shape requires id | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d2d2-2 | shape {sid} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d0b4-2 | invalid connector id: {cid} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-d028 | connector {cid} already exists | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-01f7 | connector {cid} {name} shape {sh} not found | n/a | n/a | n/a: raised in apply_diagram_edit > parse_ep; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-7838 | invalid point: {raw['point']} | n/a | n/a | n/a: raised in apply_diagram_edit > parse_ep; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-bfcb | invalid side: {side} | n/a | n/a | n/a: raised in apply_diagram_edit > parse_ep; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-e197-2 | connector {cid} {name} coordinates must be finite | n/a | n/a | n/a: raised in apply_diagram_edit > parse_ep; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-e1ab | connector {cid} {name} must have shape or coordinates | n/a | n/a | n/a: raised in apply_diagram_edit > parse_ep; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-6a08 | connector {cid} {name} shape {raw} not found | n/a | n/a | n/a: raised in apply_diagram_edit > parse_ep; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-7776 | connector {cid} {name} required | n/a | n/a | n/a: raised in apply_diagram_edit > parse_ep; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-780a | invalid style: {style} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a6a0 | invalid arrows: {arrows} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-78a2 | invalid route: {route} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-beba-2 | invalid stroke: {stroke} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-279c | update_connector requires id | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-6333 | connector {cid} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-0b56 | invalid style | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a57b | invalid arrows | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-9666 | invalid route | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f568-2 | invalid stroke | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-345f | delete_connector requires id | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-6333-2 | connector {cid} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-8a67-2 | invalid frame id: {fid} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-3698 | frame {fid} already exists | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f568-3 | invalid stroke | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fdfd | around must be a non-empty list of shape ids | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-8cd2 | frame {fid} around shape {sh_id} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-beb5 | frame coordinates/dimensions out of range | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-c0a3 | update_frame requires id | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f79f | frame {fid} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fdfd-2 | around must be a non-empty list of shape ids | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-8cd2-2 | frame {fid} around shape {sh_id} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-06b5 | frame {num_f} invalid | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f568-4 | invalid stroke | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-65ab | delete_frame requires id | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-f79f-2 | frame {fid} not found | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-a247 | unknown op: {op_name} (ops: add_, update_, delete_ + shape, connector or frame; auto_layout) | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-7706 | layout could not be made clean: {list:layout_problems[:4]} | n/a | n/a | n/a: raised in apply_diagram_edit; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-1c2d | a part is not an object | n/a | n/a | n/a: raised in check_sheet; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-2096 | {ref}: a pin is not an object | n/a | n/a | n/a: raised in check_sheet; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-e9a9 | {ref}: section {part.section} is not defined (drawn in the first section) | n/a | n/a | n/a: raised in check_sheet; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-960e | {n_bom} designators in the BOM (DNP and test points included), {len design} in the schematic: {list:said} | pass | pass | Reply message 'N designators in the BOM (DNP and test points included), M in the schematic: …': gives both counts and says what the BOM count includes, no action needed (information). |
| srv-store-b1ca | no pin of this part is wired on a sheet yet: its pins were not checked | pass | pass | Pin note: says no pin of the part is wired on a sheet yet, so its pins were not checked; the schematic draw is the next step shown by the stage. |
| srv-store-07b1 | no datasheet pin check exists for this kind of part: confirm its pins yourself or accept them | pass | pass | Pin note: says no datasheet pin check exists for this kind of part and offers confirm or accept. |
| srv-store-0e5b | checked before evidence records existed: press Re-check datasheets to verify the pins again | fail | pass | 'evidence records' is internal. |
| srv-store-89d6 | the evidence record is incomplete: press Re-check datasheets to write it again | fail | pass | 'the evidence record is incomplete' is internal. |
| srv-store-6ec1 | no datasheet linked yet: the pins are from the agent until the datasheet is fetched and checked, or you confirm them | pass | pass | Pin note: says there is no datasheet linked, the pins come from the agent, and the three ways to settle it. |
| srv-store-d7b6 | {ds} is linked, but its pins could not be checked against it: | pass | pass | Fragment of the pin note: '{datasheet} is linked, but its pins could not be checked against it:' followed by the reason. |
| srv-store-2838 | not on a sheet yet: its pins cannot be checked until it is drawn | pass | pass | Pin note: says the part is not on a sheet yet and its pins cannot be checked until it is drawn; the action is Draw in Altium. |
| srv-store-3969 | Nothing new to check against a datasheet: {still}, each with its reason | pass | pass | Recheck result: says nothing new could be checked and how many parts stay, each with its reason; count equals the list. |
| srv-store-a4ad | . No datasheet could be fetched for {list:(r for f in got['failed}: {got['failed'][0]['why']} | pass | fail | Recheck result 'No datasheet could be fetched for {refs}: {why}' gives the raw fetch reason and no action. |
| srv-store-d771d | {len gaps['unlisted']} {'pin of the built symbol is'} missing from the netlist: {_pin_list()} | pass | pass | Gap text: counts pins missing from the netlist and lists them; count equals the list; the Schematic page action follows in a61a. |
| srv-store-44ae | a net other than NC needs the pins listed and a net the design has ({net} is on no pin of any sheet) | n/a | n/a | n/a: raised in mark_pins_nc; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-87ca | {stuck[0]['ref']} pad {stuck[0]['num']} cannot be put on {net}: the library symbol has no pin for it (pick another LCSC code, or mark it NC) | n/a | n/a | n/a: raised in mark_pins_nc; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-fb95 | {what}: {len names} {'part has' if len(names) == } a footprint with errors: {detail}. Fix: pick another LCSC code for the part, or clear the LCSC cod… | pass | pass | Footprint-error text: counts the parts, gives the details and names two fixes (another LCSC code, or clear the code) and Build library again. |
| srv-store-7daf | Not made yet | pass | pass | Heading fragment 'Not made yet' that opens the manufacturing block; the sentence continues with the reason. |
| srv-store-552e | Warning (the outputs are still made): {list:said}. Check them in DFM > Unverified parts before you order: verify, fix or accept each. | fail | pass | The capture (final-e2e-4l Outputs) shows '10 parts have (11 designators) pins nobody checked…' then a list of 11 names, next to '10 unverified parts … (U1, U3, F1, J1, J2, Y1, Y2, SW1, D3, D4)' (10 names): two lists for the same set differ (SW2) and the grammar is broken. |
| srv-store-90ca | the board changed since its last check (that check counted DRC Un-Routed {out['unrouted']}), so nothing on record says the copper is complete | fail | pass | Capture: 'that check counted DRC Un-Routed 0), so nothing on record says the copper is complete' — rule name and 'on record' in the main sentence. |
| srv-store-80df | the last design rule check did not run the Un-Routed Net rule, so it cannot tell whether every net is routed | pass | pass | Route state: says the last board check did not run the Un-Routed Net rule so completeness is unknown; the action (Route board / Check board) is appended by ROUTE_NEXT in 5d80. |
| srv-store-e15d | the board has unrouted nets (DRC Un-Routed {out['unrouted']}{f', {len(nets)} open' if net}){shown} | fail | pass | '(DRC Un-Routed 3, 2 open)' shows two numbers for one thing and a rule name. |
| srv-store-5d80 | Not made yet: {st['why']}. {ROUTE_NEXT} | pass | pass | Route block: 'Not made yet: <why>. Next: press Route board, or route by hand in Altium and press Check board' names the labels that exist in previews.js. |
| srv-store-c399 | Also: {rb[len('Not made yet: '):]} | pass | pass | Tail of the manufacturing block: repeats the route reason after 'Also:'; same facts as 5d80. |
| srv-store-9231 | {design} Also: {board[len('Not made yet: '):} | pass | pass | Design-warning plus route reason joined by 'Also:'; both parts are specific. |
| srv-store-a0ad | no BOM line or part {line_or_ref} | n/a | n/a | n/a: raised in _line_of; only the agent's action or a hand-made API request calls it; no page control does |
| srv-store-7034 | no document {doc_name} in this project's sources or the shared library | n/a | n/a | n/a: raised in attach_datasheet; only the agent's action or a hand-made API request calls it; no page control does |
