# J2 batch `serve.py`: server texts judged against T1-T6

Rows in texts.tsv for `scripts/serve.py`: 421. Failed: 29. Not on a page (agent prompt, regex, header, API-only validation): 99. Passed: 293.

Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.

T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-serve-54d6 | The server could not finish this request ({type(exc).__name__}: {str(exc)[:300]}). {after} Reload the page; if it comes back, send the report (Help > Report a problem). | T2, T3 | Sends the user to 'Help > Report a problem', which does not exist in the page (0 hits in ui/); the real control is Settings > Save diagnostic report. | The server could not finish this request. {after} Reload the page; if it comes back, save a diagnostic report (Settings > Save diagnostic report) and send it to the developer. | no metric reads this wording |
| srv-serve-0334 | {target.name} {what} ({exc.strerror or type(exc).__}): {target}. {after} Fix or move the file aside, then reload the page. | T1, T5 | The page removes the path (core.js failureView turns it into 'the file') but the file name stays in the main sentence, and the user must find and move a file. | A project file cannot be {read/written} (it is locked or damaged). {after} Close any program that has the project open, then reload the page. | no metric reads this wording |
| srv-serve-803a | {target.name} is open in another program ({target}); close it and try again | T1 | After the page's clean-up the toast reads 'project.json is open in another program (the file); close it and try again': a file name and a dangling '(the file)'. | A project file is open in another program. Close that program and try again. | no metric reads this wording |
| srv-serve-5f4d | The report could not be made ({type(exc).__name__}: {exc}) | T2 | 'The report could not be made (OSError: …)' gives no next step. | The report could not be made. Try again; if it fails again, free some disk space. | no metric reads this wording |
| srv-serve-5603 | file not found | T1, T2 | Bare 'file not found' with no subject and no action. | The linked Altium project file is no longer where it was. Link it again in Settings. | no metric reads this wording |
| srv-serve-07a0 | The linked Altium project file is gone: {prj} | T1, T2 | The page replaces the path with 'the file', so the toast reads 'The linked Altium project file is gone: the file'; no action. | The linked Altium project file is gone. Link it again in Settings. | no metric reads this wording |
| srv-serve-6da1 | no Altium project linked | T2 | 'no Altium project linked' with no action (the sibling message at 5147 does say 'link it in Settings'). | No Altium project linked yet: link it in Settings. | no metric reads this wording |
| srv-serve-5ff1 | cannot read project file: {exc} | T1, T2 | Capture settings-link-invalid-prjpcb-answer shows 'cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)': broken grammar, file-format internals, no action. | That file is not an Altium project (.PrjPcb). Pick the .PrjPcb file inside your Altium project folder. | no metric reads this wording |
| srv-serve-90e0 | import failed: {exc} | T1, T2 | 'import failed: {exc}' (HTTP 500) quotes a raw exception. | The BOM could not be imported ({short reason}). Check the file and try Import again. | no metric reads this wording |
| srv-serve-ed7b | check failed: {exc} | T2 | 'check failed: {exc}' with no action. | Stock could not be checked ({short reason}). Press Check stock again. | no metric reads this wording |
| srv-serve-4fbc | the library data could not be prepared: {exc} | T1, T2 | Raw exception, no action. | The library data for this part could not be prepared ({short reason}). Press Build library to try again. | no metric reads this wording |
| srv-serve-747f | the library build failed: {exc} | T1, T2 | Raw exception, no action (the Build library button's own failure). | The library build failed ({short reason}). Press Build library to try again. | no metric reads this wording |
| srv-serve-e4cd | Could not open the project in Altium: {exc} | T2 | Raw exception, no action. | Altium could not open the project ({short reason}). Open it from Altium yourself, or check the link in Settings. | no metric reads this wording |
| srv-serve-350e | this part has not passed verification; a student cannot accept past a failed check | T1, T2 | 'a student cannot accept past a failed check' is internal wording with no action. | This part failed its check, so it cannot be accepted yet. Fix it first (for example pick another LCSC code). | no metric reads this wording |
| srv-serve-a1b7 | The update failed: {exc} | T2 | 'The update failed: {exc}' with no action. | The update failed ({short reason}). Try Update again later. | no metric reads this wording |
| srv-serve-ce73 | The update failed. | T2 | 'The update failed.' says nothing more. | The update failed. Try Update again later. | no metric reads this wording |
| srv-serve-81e0 | The AI engine is not available{f' ({why})' if why else ''}. Chat and the agent will not answer. | T1 | Capture demo-chat-engine-missing-after-send: banner reads '(`no-such-engine` is not on PATH)': raw backticks and 'PATH' in the main sentence. | The AI engine is not available: the command no-such-engine was not found on this computer. Chat and the agent will not answer. | no metric reads this wording |
| srv-serve-5f8f | Open Settings and set the Altium folder (altium.install_path). | T1 | Shows the config key 'altium.install_path'. | Open Settings and set the Altium folder. | no metric reads this wording |
| srv-serve-8cc3 | The board check is {drc['state']}: {drc['why']} | T1 | {drc['state']} is the raw code 'not_checked' (with an underscore) in 'The board check is not_checked: …'. | The board check has not been run yet: … | no metric reads this wording |
| srv-serve-b185 | The step stopped on an unexpected error ({type(exc).__name__}: {exc}). Look at the file in Altium before trying again; whatever it changed was copied to .advisor-backup … | T1 | Puts the exception class name in the line the user reads, and 'Look at the file in Altium' says nothing specific. | The step stopped on an unexpected error ({short reason}). Open the file in Altium and check it before you try again. | no metric reads this wording |
| srv-serve-1607 | Altium ran the step but its result could not be read ({type(exc).__name__}: {exc}). Look at the file in Altium before trying again. | T1 | Same: exception class name. | Altium ran the step but its result could not be read ({short reason}). Open the file in Altium and check it before you try again. | no metric reads this wording |
| srv-serve-b345 | Let's discuss DFM check **{check_name}**. We can review the slice crop, check if it's a real issue or model artifact, and decide on a fix. | T1 | Opening line of a DFM chat uses 'slice crop' and 'model artifact'. | Let's talk about the DFM check {name}. We can look at the picture of the spot, decide whether it is a real problem, and choose a fix. | no metric reads this wording |
| srv-serve-c83b | net.set_current: amps is missing (use "amps": null to clear the current) | T1 | The user line 'Did not run: …' quotes JSON syntax ('use "amps": null'). | net.set_current: the current in amps is missing (send an empty value to clear it) | no metric reads this wording |
| srv-serve-3b28 | net.set_current: {exc} | T1 | Raw exception text from the validator (field names such as current_a). | net.set_current: {plain reason} | no metric reads this wording |
| srv-serve-42e6 | {kind}: could not be applied ({type(exc).__name__}: {exc}). The other actions of this turn were not affected | T1 | Quotes the Python exception class name. | {kind}: could not be applied ({short reason}). The other actions of this turn were not affected | no metric reads this wording |
| srv-serve-7b9a | auto-apply of {rec['id']} failed, it waits for you: {exc} | T1 | Quotes an internal card id and a raw exception. | The change {card} could not be applied automatically: it waits for your approval ({short reason}) | no metric reads this wording |
| srv-serve-ec0c | thread.open: nothing to anchor to at {a['anchor']} | T1 | 'nothing to anchor to at {anchor}' is internal. | thread.open: the chat could not find the item it was to be about | no metric reads this wording |
| srv-serve-c11e | jlc.pickup: {f['name']} is not added yet; say pcb, smt or both with kind | T1 | 'say pcb, smt or both with kind' is addressed to the agent but is shown in 'Did not run'. | jlc.pickup: {name} is not added yet | no metric reads this wording |
| srv-serve-5f4d-2 | The report could not be made ({type(exc).__name__}: {exc}) | T2 | 'The report could not be made (OSError: …)' gives no next step. | The report could not be made. Try again; if it fails again, free some disk space. | no metric reads this wording |

## Failure texts (every error, refusal, toast and empty-state text of this file)

n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-serve-e8d8 | this denial has no tool | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-fc94 | a combined command cannot be allowed; retry asks it to run them one by one | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-dcd1 | this denial has no command | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-fc94-2 | a combined command cannot be allowed; retry asks it to run them one by one | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-4ed5 | a command touching a protected file cannot be allowed | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-206c | this denial has no path | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-55ec | this file is written by the server only | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c1db | this denial has no web address | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-bb15 | no such turn in this conversation | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-72e4 | no such denial | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5603 | file not found | fail | fail | Bare 'file not found' with no subject and no action. |
| srv-serve-d762 | Approved, but line {prop['line']} is not in the BOM when read back: nothing was added or changed. Check the BOM page. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c7a2 | Approved. {head} already had these values, so nothing changed. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c66a | Rejected. {pid} changes nothing. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-067b | student_said must be a verbatim quote (most of it) of ONE student message of this conversation since the last time this ran, and that message must te… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-2552 | {QUOTE_MISSING}only if they never said who draws: Ask the student first, draw it themselves in Altium or should you draw it? Run this only after thei… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-0c55 | {QUOTE_MISSING}only if they never said who places: Ask the student first, place the parts on the board themselves in Altium or should you place them?… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-4ffa | {QUOTE_MISSING}only if they never said who routes: Ask the student first, route the board themselves in Altium or should you route it? A separate que… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-4285 | The student's message is the only way to mark an open pin NC without their approval: student_said must be a verbatim quote of their message telling y… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-7e23 | {SELF_START} do something themselves and it is not clear that it is not this action. Do not {verb}; ask the student who {_WHO[kind]}: they themselves… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-de19 | The {wipes} {be} only wiped on a clear yes from the student that takes nothing back and puts no exception or condition on it. Ask a yes/no question: … | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-1a96 | the student's message is a refusal or a worry about this, not an instruction. Do not change the sheet; ask what they want. | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-b8ca | a netlist pin has no name and no number, so it cannot be matched to a pin of the library symbol | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-e34a | pin name {w} fits several pins of library symbol {symbol['name']} ({list:(str(h['number']) for h}): give the pin number | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-e85f | pin name {w} is not a pin of library symbol {symbol['name']}: give the pin number | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-5aea | pin name {w} is listed {len group} times with different nets ({list:nets}), and library symbol {symbol['name']} has {len hit} pins of that name: give… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-5109 | pin name {w} is listed {len group} times, but library symbol {symbol['name']} has only {len hit} pin(s) of that name: give the pin numbers | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-39b5 | two pin names fit the same pin of library symbol {symbol['name']}: give the pin numbers | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-bc7b | as a DRAFT: {len ph} {'part is a placeholder' if l} ({list:ph[:8]}{' ...' if len(ph) > 8 else '}), no real library symbol yet; build the library and … | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-ee4c | Altium did not keep: {list:res['unconfirmed']}. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-65ec | ; NOT made: {list:chk.get('missing') or c} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-814c | Altium is still working on another step; wait for it to finish and try again. | pass | pass | says when to try |
| srv-serve-b8e3 | The chat is still answering for this project and may be using Altium; wait for it to finish. | pass | pass | says when to try |
| srv-serve-8cc3 | The board check is {drc['state']}: {drc['why']} | fail | pass | {drc['state']} is the raw code 'not_checked' (with an underscore) in 'The board check is not_checked: …'. |
| srv-serve-9d83 | Stopped after {ran[-1]}; nothing after it ran. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-d55e | Stopped before the first step; nothing ran. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-8df0 | The PcbDoc did not exist: an empty one was added for the rules, so the parts are not placed yet. | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-1628 | the route was rejected | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-b185 | The step stopped on an unexpected error ({type(exc).__name__}: {exc}). Look at the file in Altium before trying again; whatever it changed was copied… | fail | pass | Puts the exception class name in the line the user reads, and 'Look at the file in Altium' says nothing specific. |
| srv-serve-1cab | nothing was closed | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-1607 | Altium ran the step but its result could not be read ({type(exc).__name__}: {exc}). Look at the file in Altium before trying again. | fail | pass | Same: exception class name. |
| srv-serve-5f8d | The step stopped without an answer; look at the file in Altium and at the chat before trying again. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-0638 | the library build failed - {_short()} - so the parts it could not give a symbol are placeholders | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-7b9a | auto-apply of {rec['id']} failed, it waits for you: {exc} | fail | pass | Quotes an internal card id and a raw exception. |
| srv-serve-5ec9 | {kind}: not run. Another step is still running in Altium (started with a button); try again when it has finished | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c83b | net.set_current: amps is missing (use "amps": null to clear the current) | fail | pass | The user line 'Did not run: …' quotes JSON syntax ('use "amps": null'). |
| srv-serve-3b28 | net.set_current: {exc} | fail | pass | Raw exception text from the validator (field names such as current_a). |
| srv-serve-d7e23 | ops list required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-6bdc | netlist.write:{a['sheet']} refused: {list:res['errors'][:8]} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-61bc | {kind}:{a['sheet']}{f" -> {res['sheet']}" if kin} (the SchDoc in Altium is not touched: remove or keep it there) | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-ec0c | thread.open: nothing to anchor to at {a['anchor']} | fail | pass | 'nothing to anchor to at {anchor}' is internal. |
| srv-serve-87f2 | {kind}: not run. {why} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-87f2-2 | {kind}: not run. {why} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-ca6b | altium.skeleton: {res['skeleton_error']} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-04fa | jlc.gerber_zip:{res['zip']} ({len res['files']} files{f", missing {', '.join(gaps)}) {m['layer']}: {m['why']}…. WARNING: {w}… | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c11e | jlc.pickup: {f['name']} is not added yet; say pcb, smt or both with kind | fail | pass | 'say pcb, smt or both with kind' is addressed to the agent but is shown in 'Did not run'. |
| srv-serve-62a4 | {kind}: not a known action, or fields missing | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-42e6 | {kind}: could not be applied ({type(exc).__name__}: {exc}). The other actions of this turn were not affected | fail | pass | Quotes the Python exception class name. |
| srv-serve-b458 | Results of your actions: {applied}; refused: {refused}; warnings: {warned}. Correct anything in your previous reply that claimed otherwise, in one or… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-a901 | Results of your actions: {applied}; refused: {refused}. These refusals are mechanical and the student already agreed to the work: {fixes}. Fix only w… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-3400 | {kind}: not run in the retry: it was not part of what the student agreed to | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-1d39 | {kind}: not run in the retry: replacing was not agreed | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-9384 | {kind}: not run in the retry: a partial route was not agreed | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-cac5 | {kind}: not run in the retry: only sheet {list:g['sheets']} was agreed | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-6c91 | {kind}: not run in the retry: a retry only repeats the refused action and its preparation | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-505f | (Retry: nothing to report) | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-b345 | Let's discuss DFM check **{check_name}**. We can review the slice crop, check if it's a real issue or model artifact, and decide on a fix. | fail | pass | Opening line of a DFM chat uses 'slice crop' and 'model artifact'. |
| srv-serve-d769 | unknown skill {name} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-3ba1 | The agent is answering. Update when it is done. | pass | pass | says when to try |
| srv-serve-9a2a | Altium is running a step. Update when it has finished. | pass | pass | says when to try |
| srv-serve-14fe | An update check is running. Try again in a moment. | pass | pass | says when to try |
| srv-serve-a1b7 | The update failed: {exc} | pass | fail | 'The update failed: {exc}' with no action. |
| srv-serve-ce73 | The update failed. | pass | fail | 'The update failed.' says nothing more. |
| srv-serve-7c67 | use POST to make a report | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-1868 | no such report | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5f4d | The report could not be made ({type(exc).__name__}: {exc}) | pass | fail | 'The report could not be made (OSError: …)' gives no next step. |
| srv-serve-6fe4 | no such project: {proj} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-4267 | This line is not in the library yet. Build the library. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-1805 | The preview could not be made from this part's files. Build the library again. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-96b1 | forbidden | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-80b4 | no such project | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5f4d-2 | The report could not be made ({type(exc).__name__}: {exc}) | pass | fail | 'The report could not be made (OSError: …)' gives no next step. |
| srv-serve-bc03 | not found | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-96b1-2 | forbidden | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-bc03-2 | not found | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-b3b8 | client gone ({type(exc).__name__}) | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-803a | {target.name} is open in another program ({target}); close it and try again | fail | pass | After the page's clean-up the toast reads 'project.json is open in another program (the file); close it and try again': a file name and a dangling '(the file)'. |
| srv-serve-7540 | it is not valid text or JSON | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-32f0 | Nothing was changed: this request only reads. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-27ee | cannot be read | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5aa6 | cannot be read or written | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-0334 | {target.name} {what} ({exc.strerror or type(exc).__}): {target}. {after} Fix or move the file aside, then reload the page. | fail | pass | The page removes the path (core.js failureView turns it into 'the file') but the file name stays in the main sentence, and the user must find and move a file. |
| srv-serve-54d6 | The server could not finish this request ({type(exc).__name__}: {str(exc)[:300]}). {after} Reload the page; if it comes back, send the report (Help >… | pass | fail | Sends the user to 'Help > Report a problem', which does not exist in the page (0 hits in ui/); the real control is Settings > Save diagnostic report. |
| srv-serve-96b1-3 | forbidden | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-aeb1 | There is no project named "{missing}". It may have been renamed, archived or deleted, or the address has a typo. | pass | pass | names the project, lists likely causes |
| srv-serve-6fe4-2 | no such project: {proj} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-6fe4-3 | no such project: {proj} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-96b1-4 | forbidden | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-6da1 | no Altium project linked | pass | fail | 'no Altium project linked' with no action (the sibling message at 5147 does say 'link it in Settings'). |
| srv-serve-96b1-5 | forbidden | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-96b1-6 | forbidden | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-9805 | no sheet {sheet} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-9805-2 | no sheet {sheet} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-20c0 | ref required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-2ba0 | component {ref} not found | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-9236 | not in the library | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-af82 | no such export | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-d6a3 | line required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-327a | no BOM line {key} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-fcc6 | stem and slice query params required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-052b | slice not found | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-89b3 | stem query param required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-89b3-2 | stem query param required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c9bd | unknown calc type {t} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-2751 | mpn required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-bc03-3 | not found | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5e17 | bad Content-Length | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-96b1-7 | forbidden | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5e17-2 | bad Content-Length | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5e17-3 | bad Content-Length | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-a852 | too large | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5e99 | bad json | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-a3fa | The request body must be a JSON object. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-e10a | text required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-dd74 | this conversation is still answering | pass | pass | plain; the page queues and re-sends |
| srv-serve-e9dd | Altium is busy with another step; send this again when it has finished | pass | pass | says when to send again |
| srv-serve-ee22 | [the tool already checked this sheet and showed the student the result below; build on it, never say there are no errors beyond its scope]\n{_review[… | n/a | n/a | agent/API only: no page action reaches it (the agent or a hand-made request); judged for T1 only if the agent quotes it |
| srv-serve-490b | bom.check: WARNING: {list:gone} named in the reply but in no BOM line (add it to the line's refs) | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-a196 | nothing is running | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-6918 | ids (a list) and decision (approved or rejected) required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-76ab | a delete is approved on its own card, never with Approve all | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-12bc | this card is one move with a delete; approve it on its own card, never with Approve all | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-83d1 | Pending changes for that line ({list:gone}) were dropped when it was deleted and are not back: propose them again if still wanted. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5f5e | no such project: {target} | pass | pass | plain |
| srv-serve-90e0 | import failed: {exc} | fail | fail | 'import failed: {exc}' (HTTP 500) quotes a raw exception. |
| srv-serve-ed7b | check failed: {exc} | pass | fail | 'check failed: {exc}' with no action. |
| srv-serve-d6a3-2 | line required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-b8e2 | no BOM line {target_line} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-3bc5 | no datasheet URL for this part | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-128d | could not write the report: {exc} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-77b7 | amps is missing (send an empty value to clear the current) | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-08ee | that is not a net of this project's netlist | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-d6a3-3 | line required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-9bdd | a reason is needed to accept a risk: say in a sentence why it is fine | pass | pass | says what is needed |
| srv-serve-9bb1 | no such library part | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-350e | this part has not passed verification; a student cannot accept past a failed check | fail | fail | 'a student cannot accept past a failed check' is internal wording with no action. |
| srv-serve-4fbc | the library data could not be prepared: {exc} | fail | fail | Raw exception, no action. |
| srv-serve-747f | the library build failed: {exc} | fail | fail | Raw exception, no action (the Build library button's own failure). |
| srv-serve-2c41 | add at least one requirement before confirming the idea | pass | pass | names what to add |
| srv-serve-874f | n (a version number) required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c6d8 | topic and text required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-81e1 | invalid index | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-95f5 | index or old_topic required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c6d8-2 | topic and text required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-81e1-2 | invalid index | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-fb82 | index or topic required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-81e1-3 | invalid index | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-eda8 | from and to required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-4b52 | decision required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-9688 | nothing to anchor a conversation to | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-600d | path required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-1b90 | path not found: {raw_path} | pass | pass | names the path that was not found |
| srv-serve-5050 | no .PrjPcb found in folder: {raw_path} | pass | pass | names the folder |
| srv-serve-8df8 | several projects found ({len prjs}), pick one | pass | pass | says to pick one (the pick list is on the page) |
| srv-serve-ef1d | not a .PrjPcb file: {target.name} | pass | pass | names the file |
| srv-serve-accf | not a .PrjPcb: {raw_path} | pass | pass | names the file |
| srv-serve-5ff1 | cannot read project file: {exc} | fail | fail | Capture settings-link-invalid-prjpcb-answer shows 'cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)': broken grammar, file-format internals, no action. |
| srv-serve-4ff4 | '{given_pcb}' is not one of the project's PcbDocs: {pcb_docs} | pass | pass | lists the valid names |
| srv-serve-56b7 | No Altium project linked yet - link it in Settings | pass | pass | names the place (Settings) |
| srv-serve-07a0 | The linked Altium project file is gone: {prj} | fail | fail | The page replaces the path with 'the file', so the toast reads 'The linked Altium project file is gone: the file'; no action. |
| srv-serve-9af6 | Opening Altium from here works on Windows only | pass | pass | plain; nothing to do on this computer |
| srv-serve-e4cd | Could not open the project in Altium: {exc} | pass | fail | Raw exception, no action. |
| srv-serve-b85b | Altium is busy with another step; try again when it is done. | pass | pass | says what to do |
| srv-serve-cb32 | no button run is going on | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-0c4a | The agent is answering. Press Restore system files again when it is done. | pass | pass | names the button and when |
| srv-serve-9332 | not settable from here: {list:bad} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-8704 | agent.autonomy must be one of: {list:store.AUTONOMY_MODES} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-907f | title required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-4e2e | Give the project a name | pass | pass | says what to fill in |
| srv-serve-9ecc | A project named "{wanted}" already exists. | pass | pass | capture newproject-exact-duplicate-exists-dialog: dialog with Open it / Create a copy / Cancel |
| srv-serve-01ea | (characters a folder cannot hold were changed or dropped). | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-64c5 | name required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-075d | no such project: {name} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-1e45 | The project is busy (the agent is answering or Altium is running a step). Delete it when that has finished. | pass | pass | says why and when |
| srv-serve-8d6c | A file in the project is open: close it and retry. | pass | pass | says what to do |
| srv-serve-64c5-2 | name required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-075d-2 | no such project: {name} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-0fa5 | The project is busy (the agent is answering or Altium is running a step). Archive it when that has finished. | pass | pass | says why and when |
| srv-serve-64c5-3 | name required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c3c2 | no such archived project: {name} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-6a7f | A project named "{name}" already exists. Rename or archive that one first. | pass | pass | names the next step |
| srv-serve-39fa | data_b64 required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-515f | invalid base64: {exc} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-08cf | This file is not a valid PDF (it may be empty or damaged). Upload it again. | pass | pass | says what to do (upload again) |
| srv-serve-ec22 | url required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-5d00 | could not fetch: {exc} | pass | pass | the page shows the limit text instead (pages.js:645: 'The document at this address could not be added.' + the limit's says/instead) |
| srv-serve-64c5-4 | name required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-39fa-2 | data_b64 required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-f510 | invalid kind '{kind}': must be 'pcb', 'smt' or 'both' | pass | pass | plain |
| srv-serve-515f-2 | invalid base64: {exc} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-08cf-2 | This file is not a valid PDF (it may be empty or damaged). Upload it again. | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-4faf | could not ingest DFM report: {exc} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-ec1e | stem and rows required | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-1103 | kind must be reject or unchecked | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-e74b | nothing is unchecked on the board check, so there is nothing to make anyway | pass | pass | plain |
| srv-serve-af5f | nothing to make anyway: no JLC-reject item is open on a current board check | pass | pass | plain |
| srv-serve-e3ab | could not write the Gerber zip: {exc} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-daec | no such extra rule | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-7079 | no such preset rule | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-89af | choose at least one rule to add | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-c9bd-2 | unknown calc type {t} | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-bc03-4 | not found | pass | pass | read in context, no defect found (plain words; the next step is stated or nothing is needed) |
| srv-serve-81e0 | The AI engine is not available{f' ({why})' if why else ''}. Chat and the agent will not answer. | fail | pass | Capture demo-chat-engine-missing-after-send: banner reads '(`no-such-engine` is not on PATH)': raw backticks and 'PATH' in the main sentence. |
| srv-serve-d625 | Altium Designer was not found, so the Make in Altium steps cannot run. | pass | pass | names the next step: Open Settings |
| srv-serve-5f8f | Open Settings and set the Altium folder (altium.install_path). | fail | pass | Shows the config key 'altium.install_path'. |
| srv-serve-4ba4 | This project is not linked to an Altium project, so nothing can be drawn or read from Altium. | pass | pass | names the next step |
| srv-serve-2670 | In Settings, create an Altium project or link the .PrjPcb file. | pass | pass | names the next step |
