# J2 batch `other`: server texts from all other `scripts/**` files (errors, toasts, empty states, reply fields)

Rows in scope: 579 (kind error / toast / empty state, or a reply field error/message/note/why/detail/hint/reason; SystemExit, main() and argparse rows skipped). Failed: 96. Not on a page: 199. Passed: 284.

Method: each row judged in the state where the page shows it. The page cleans failure toasts (ui/js/core.js `failureView`): a lead of `[Errno…]`/'Network error'/'HTTP 4xx' becomes a plain sentence, parenthesised exception text and absolute paths are removed (a path becomes 'the file'), the raw text stays behind Details. So a text whose only defect is a parenthesised exception or an HTTP code passes; a text whose sentence breaks after the path is removed fails. serve.py `BUTTON_WORDS` rewrites agent-facing action names for the step buttons (so 'write the netlist first (netlist.write)' etc. pass on the button page). T4 skipped.

### Rows per file

| file | rows | failed | not on page | passed |
|---|---|---|---|---|
| scripts/agent.py | 2 | 0 | 0 | 2 |
| scripts/altium/__init__.py | 1 | 0 | 1 | 0 |
| scripts/altium/bridge.py | 125 | 27 | 9 | 89 |
| scripts/altium/draw.py | 2 | 0 | 0 | 2 |
| scripts/altium/lib.py | 6 | 0 | 6 | 0 |
| scripts/altium/negotiate.py | 2 | 1 | 0 | 1 |
| scripts/altium/netcurrent.py | 2 | 1 | 0 | 1 |
| scripts/altium/ole.py | 15 | 0 | 15 | 0 |
| scripts/altium/pair.py | 2 | 2 | 0 | 0 |
| scripts/altium/pcbdoc.py | 18 | 5 | 13 | 0 |
| scripts/altium/pourcheck.py | 2 | 0 | 0 | 2 |
| scripts/altium/prjpcb.py | 3 | 3 | 0 | 0 |
| scripts/altium/route.py | 9 | 6 | 0 | 3 |
| scripts/altium/rul.py | 2 | 0 | 2 | 0 |
| scripts/altium/schdoc.py | 1 | 0 | 1 | 0 |
| scripts/background.py | 16 | 1 | 0 | 15 |
| scripts/board_layers.py | 2 | 0 | 0 | 2 |
| scripts/bom_import.py | 12 | 3 | 6 | 3 |
| scripts/calc.py | 16 | 12 | 1 | 3 |
| scripts/checks/board.py | 18 | 1 | 0 | 17 |
| scripts/checks/coverage.py | 5 | 0 | 1 | 4 |
| scripts/checks/idea.py | 2 | 0 | 0 | 2 |
| scripts/checks/orientation.py | 5 | 0 | 0 | 5 |
| scripts/checks/requirements.py | 3 | 0 | 0 | 3 |
| scripts/checks/schematic.py | 24 | 0 | 0 | 24 |
| scripts/checks/silkscreen.py | 10 | 2 | 0 | 8 |
| scripts/constraints.py | 35 | 2 | 31 | 2 |
| scripts/decap_requirements.py | 1 | 0 | 1 | 0 |
| scripts/dfm.py | 7 | 0 | 7 | 0 |
| scripts/doctor.py | 5 | 2 | 0 | 3 |
| scripts/erc_results.py | 1 | 1 | 0 | 0 |
| scripts/gateway/__init__.py | 1 | 0 | 0 | 1 |
| scripts/gateway/antigravity.py | 4 | 4 | 0 | 0 |
| scripts/gateway/claude_code.py | 2 | 2 | 0 | 0 |
| scripts/gateway/events.py | 2 | 0 | 0 | 2 |
| scripts/gateway/external.py | 1 | 0 | 0 | 1 |
| scripts/idea_conflicts.py | 1 | 0 | 1 | 0 |
| scripts/idea_stale.py | 1 | 0 | 0 | 1 |
| scripts/ipc_standards.py | 7 | 0 | 7 | 0 |
| scripts/jlc.py | 7 | 0 | 7 | 0 |
| scripts/jlc_live.py | 9 | 0 | 9 | 0 |
| scripts/jlc_preset.py | 1 | 0 | 0 | 1 |
| scripts/jlc_testboard.py | 13 | 0 | 13 | 0 |
| scripts/jlc_upload.py | 14 | 3 | 2 | 9 |
| scripts/keeping.py | 17 | 0 | 17 | 0 |
| scripts/lineage.py | 1 | 0 | 0 | 1 |
| scripts/mcpcheck/hierarchy_check.py | 1 | 0 | 1 | 0 |
| scripts/mcpcheck/netlist_diff.py | 5 | 0 | 5 | 0 |
| scripts/mcpcheck/runner.py | 7 | 0 | 0 | 7 |
| scripts/mcpcheck/schdoc_reader.py | 5 | 0 | 5 | 0 |
| scripts/model.py | 2 | 2 | 0 | 0 |
| scripts/model_preview.py | 10 | 0 | 2 | 8 |
| scripts/order_note.py | 5 | 0 | 0 | 5 |
| scripts/order_options.py | 3 | 0 | 3 | 0 |
| scripts/outjob.py | 1 | 0 | 0 | 1 |
| scripts/partlib.py | 10 | 2 | 6 | 2 |
| scripts/partlib_convert.py | 3 | 0 | 3 | 0 |
| scripts/partlib_generate.py | 2 | 0 | 0 | 2 |
| scripts/partlib_kicad.py | 1 | 0 | 1 | 0 |
| scripts/partlib_land.py | 3 | 0 | 3 | 0 |
| scripts/partlib_mech.py | 1 | 0 | 0 | 1 |
| scripts/pin_model.py | 2 | 0 | 0 | 2 |
| scripts/pintable.py | 2 | 0 | 0 | 2 |
| scripts/project.py | 3 | 2 | 0 | 1 |
| scripts/role_refs.py | 1 | 0 | 1 | 0 |
| scripts/route_outcome.py | 2 | 0 | 0 | 2 |
| scripts/rule_kinds.py | 28 | 1 | 6 | 21 |
| scripts/rules.py | 7 | 0 | 0 | 7 |
| scripts/runlog.py | 1 | 0 | 1 | 0 |
| scripts/runtime_pack.py | 3 | 3 | 0 | 0 |
| scripts/schematic_review.py | 2 | 0 | 0 | 2 |
| scripts/seed.py | 2 | 0 | 2 | 0 |
| scripts/skills/export_cpl.py | 2 | 0 | 0 | 2 |
| scripts/skills/lint.py | 3 | 0 | 3 | 0 |
| scripts/skills/render_sheet.py | 1 | 0 | 1 | 0 |
| scripts/skills/verify_part.py | 2 | 0 | 2 | 0 |
| scripts/sources.py | 12 | 1 | 3 | 8 |
| scripts/stack_check.py | 3 | 2 | 0 | 1 |
| scripts/tool_guard.py | 7 | 1 | 1 | 5 |
| scripts/update.py | 2 | 2 | 0 | 0 |

### Failed texts by criterion

T1: 74, T2: 50, T3: 1, T5: 2, T6: 0 (a text can fail two criteria).

## Failed texts

| id | text | criterion | reason | proposed wording | read by an oracle metric? |
|---|---|---|---|---|---|
| srv-altium_bridge-c859 | The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows. | T2 | Capture settings-create-altium-project-clicked: 'The Altium step did not run: The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows.' says why but not what to do next. | This step needs Altium Designer on Windows. Open this project on a Windows computer that has Altium, or do this step by hand in Altium. | no metric reads this wording |
| srv-altium_bridge-6930 | bridge script missing: {f} | T1, T2 | 'bridge script missing: {f}' names an internal file and gives no action. | The Altium helper script is missing from this install. Update the app (Settings > Update), or reinstall. | no metric reads this wording |
| srv-altium_bridge-51cd | **Another advisor program is still using Altium** - nothing was sent. Let it finish (or close it), then run the step again. | T1 | Capture-type toast uses textContent, so the ** around 'Another advisor program is still using Altium' show literally; 'advisor program' is not a thing the page names. | Another step of this app is still using Altium, so nothing was sent. Wait for it to finish (or press Stop), then run the step again. | no metric reads this wording |
| srv-altium_bridge-b38a | {BLOCKED} Altium did not start the script (a script error or a dialog box was blocking it{f": {' \| '.join(shown)}" if }). I released the script executor and closed dialo… | T1 | 'I released the script executor and closed dialogs once' uses Altium-scripting internals. | Altium did not start the step (a dialog box or a script error was in the way). I closed the dialogs and tried once more; look at Altium for an open message box. | no metric reads this wording |
| srv-altium_bridge-a1b0 | Altium stopped in the middle of the script, after: {last_line}. I released the script executor.{f" Dialogs: {' \| '.join(show}{' ' + restarted if restarted} | T1 | 'I released the script executor' and a raw last_line from the script log. | Altium stopped in the middle of the step, after: {step in words}. Check the file in Altium before you try again. | no metric reads this wording |
| srv-altium_bridge-a48f | Altium refused a step: {list:(e[4:] for e in errs)} (last step: {log[-1] if log else '-'}) | T1, T2 | Quotes raw error lines from the script log ('e[4:]', 'last step: …') and gives no action. | Altium refused a step: {reason in words}. Check the file in Altium, then try again. | no metric reads this wording |
| srv-altium_bridge-5a31 | Altium ended the script without finishing it, after: {log[-1] if log else 'nothing}. | T2 | Ends with a raw log line and no action. | Altium ended the step without finishing it, after: {step in words}. Look at the file in Altium before you try again. | no metric reads this wording |
| srv-altium_bridge-be6c | No Altium project is linked to this project yet. Create one first. | T2 | 'Create one first' names no button. | No Altium project is linked to this project yet. In Settings, press Create an Altium project (or Link a project). | no metric reads this wording |
| srv-altium_bridge-b8f0 | Net names clash after the schematic's plain-ASCII renaming: {exc}. Nothing was changed. | T1, T2 | 'plain-ASCII renaming' is an internal step and the raw exception follows; no action. | Two nets would get the same name once accents and symbols are removed ({names}). Rename one of them on the Idea or BOM page, then draw again. | no metric reads this wording |
| srv-altium_bridge-10e9 | A sheet is open in Altium with unsaved changes that could not be saved from here. | T2 | Says the sheet could not be saved from here but not what to do. | A sheet is open in Altium with unsaved changes. Save it in Altium (Ctrl+S on the sheet tab), then run the step again. | no metric reads this wording |
| srv-altium_bridge-f65e | Altium did not report the state of the board. | T2 | 'Altium did not report the state of the board.' has no next step (3 copies). | Altium did not answer about the board. Check that no dialog box is open in Altium, then try again. | no metric reads this wording |
| srv-altium_bridge-31bc | Altium did not report the state of the board. Nothing was changed. | T2 | Same text, no next step. | Altium did not answer about the board. Check that no dialog box is open in Altium, then try again. | no metric reads this wording |
| srv-altium_bridge-ebd7 | The earlier file is in {backup}. | T1 | The page's own clean-up turns the path into 'the file' (core.js FAIL_FRAGMENTS): the toast reads 'The earlier file is in the file.' | The board file as it was before is saved in the backup folder (.advisor-backup next to the project). | no metric reads this wording |
| srv-altium_bridge-1511 | The backup is in {backup}. | T1 | Same: the toast reads 'The backup is in the file.' | The backup is in the .advisor-backup folder next to the project. | no metric reads this wording |
| srv-altium_bridge-26c7 | Altium did not write the design rule check report. | T2 | 'Altium did not write the design rule check report.' has no next step. | Altium did not write the board check report. Press Check board again; if it repeats, look for a dialog box in Altium. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-altium_bridge-b921 | Altium ran the Electrical Rules Check but wrote no report file. Nothing is counted as checked. | T2 | States the report is missing but not what to do. | Altium ran the electrical rules check but wrote no report, so nothing is counted as checked. Press Check in Altium again. | no metric reads this wording |
| srv-altium_bridge-c5e6 | Altium wrote the ERC report but it could not be read. Nothing is counted as checked. | T2 | Same. | Altium wrote the report but it could not be read, so nothing is counted as checked. Press Check in Altium again. | no metric reads this wording |
| srv-altium_bridge-459c | The linked Altium project has no PcbDoc yet. Add one first (add-pcb). | T1, T2 | '(add-pcb)' is an internal action id; the message names no page action. | The linked Altium project has no PcbDoc yet. Press Place parts on the Layout page; that adds one. | no metric reads this wording |
| srv-altium_bridge-c9c7 | Two rules would get the same plain-ASCII name: {exc}. Rename one of the rules. Nothing was changed. | T1 | 'plain-ASCII name' is an internal step. | Two rules would get the same name once accents and symbols are removed ({names}). Rename one of the rules. | no metric reads this wording |
| srv-altium_bridge-e80e | The project's OutJob has no Folder Structure output to run. | T2 | Says the OutJob has no output to run but not what to do. | The project's OutJob has nothing to run. Press Generate OutJob on the Outputs page to add it again. | no metric reads this wording |
| srv-altium_bridge-58f5 | Could not check whether Altium holds unsaved changes ({exc}). | T2 | Raw exception and no next step. | Could not tell whether Altium has unsaved changes. Save everything in Altium, then try again. | no metric reads this wording |
| srv-altium_bridge-ff97 | the {layers} layer stack-up could not be set in Altium ({exc}){_revert()} | T1, T2 | The brackets carry an internal stack-up error (e.g. 'Board6/Data is not one plain text record', pcbdoc.py) and there is no action. | The {n}-layer stack could not be set in Altium. The board file was put back as it was. Set the layer stack in Altium (Design > Layer Stack Manager). | no metric reads this wording |
| srv-altium_bridge-51c9 | the {layers} layer stack-up was not saved (the file has {got} copper layers){_revert()} | T1 | 'the file has {got} copper layers' mixes layer counts without saying which is wanted. | The {n}-layer stack was not saved: the board file still has {got} copper layers. The board file was put back as it was. | no metric reads this wording |
| srv-altium_route-74a7 | no way | T1, T2 | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. | no free path between these pads without crossing other tracks; move a part or allow another layer | no metric reads this wording |
| srv-altium_route-e31f | no path | T1 | 'no path' as a reason is the same shorthand. | no free path between these pads | no metric reads this wording |
| srv-altium_route-e8a0 | no net was closed in the last {self.stall_work} steps of the search, however long that took, so the search stopped | T1 | 'no net was closed in the last N steps of the search' is router internals. | the router stopped because it was no longer finishing any net | no metric reads this wording |
| srv-altium_netcurrent-894b | no room | T1 | 'no room' as a reason does not say for what. | no room for the wider track this current needs | no metric reads this wording |
| srv-altium_pair-ab6b | no way | T1 | 'no way' as a reason. | no free path for this pair | no metric reads this wording |
| srv-altium_negotiate-ab37 | no way | T1 | 'no way' as a reason. | no free path found | no metric reads this wording |
| srv-altium_prjpcb-fe56 | cannot read project file: {exc} | T1, T2 | Capture settings-link-invalid-prjpcb-answer: 'cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)'. The server's path is replaced by 'the file' on the page, which breaks the grammar; the format internals show and there is no next step. | That file is not an Altium project (.PrjPcb). Pick the .PrjPcb file inside your Altium project folder. | no metric reads this wording |
| srv-altium_prjpcb-b996 | not a valid Altium .PrjPcb file (missing [Design] or [Document] section) | T1, T2 | Same text, second half. | That file is not an Altium project (.PrjPcb). Pick the .PrjPcb file inside your Altium project folder. | no metric reads this wording |
| srv-altium_prjpcb-aa58 | file not found | T1, T2 | 'file not found' names no file and no action. | The Altium project file was not found. Check the path, or press Browse path… again. | no metric reads this wording |
| srv-altium_pcbdoc-1ee7 | Board6/Data is not one plain text record | T1 | 'Board6/Data is not one plain text record' is a file-format internal that reaches the toast when a layer stack cannot be set. | The layer stack could not be changed because the PcbDoc is in a form this tool does not know. Set the stack in Altium. | no metric reads this wording |
| srv-altium_pcbdoc-ea20 | the stack is not copper and dielectric layers in turn | T1 | 'the stack is not copper and dielectric layers in turn' is internal. | same wording as above (the board file's layer stack is in a form this tool does not know) | no metric reads this wording |
| srv-altium_pcbdoc-7ec5 | unknown stack key {key}: this file has a stack format the writer does not know | T1 | 'unknown stack key {key}' is internal. | same wording as above | no metric reads this wording |
| srv-altium_pcbdoc-c018 | the legacy layer chain does not match the stack | T1 | 'the legacy layer chain does not match the stack' is internal. | same wording as above | no metric reads this wording |
| srv-altium_pcbdoc-99f9 | invalid pad record type {pad_blob[i]} at offset {i} | T1, T2 | 'invalid pad record type 7 at offset 1234' is a byte-level message with no action; it shows when a PcbDoc cannot be read. | The PcbDoc could not be read (it may be damaged). Open it in Altium and save it again, then press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-bom_import-1ed3 | Could not read {err}. Everything compared against it is incomplete. | T1, T2 | Capture bom-import-apply-ragged-csv: the row 'source_error / Could not read Broken.SchDoc: /home/.../Broken.SchDoc: file not found. Everything compared against it is incomplete.' shows an internal severity code and a full path, and says nothing to do. | The schematic sheet Broken.SchDoc could not be found in the Altium project, so the comparison is incomplete. Check that the sheet is still in the project, then press Preview again. | no metric reads this wording |
| srv-bom_import-b793 | no designators | T3 | The server knows why a CSV was skipped ('no designators') but the page (bom.js:386) says 'No BOM CSV found in the Altium project' (capture bom-import-drawer-only-unreadable-csv): a file was found. | A BOM file was found ({name}) but has no Designator column. Export the BOM from Altium again (Reports > Bill of Materials) with the Designator column. | no metric reads this wording |
| srv-sources-6749 | {name} is already in {where} as a different file (url {old.get('url') or 'unknown'}, sha256 {have[:12]}...). Not replacing it: something may cite it. Save this one under… | T1 | Shows a url and a sha256 prefix in the main sentence. | {name} is already in the sources as a different file, so it was not replaced (something may cite it). Save this one under another name. | no metric reads this wording |
| srv-calc-9550 | v_supply must be greater than v_forward | T1 | The calculator shows the parameter name 'v_supply / v_forward' instead of the field label on the card. | The supply voltage must be higher than the LED's forward voltage. | no metric reads this wording |
| srv-calc-dcfd | i_forward_ma must be positive | T1 | The calculator shows the parameter name 'i_forward_ma' instead of the field label on the card. | The LED current must be above 0 mA. | no metric reads this wording |
| srv-calc-c0fe | drill_mm must be positive | T1 | The calculator shows the parameter name 'drill_mm' instead of the field label on the card. | The drill diameter must be above 0 mm. | no metric reads this wording |
| srv-calc-a6db-2 | temp_rise_c must be positive | T1 | The calculator shows the parameter name 'temp_rise_c' instead of the field label on the card. | The temperature rise must be above 0 °C. | no metric reads this wording |
| srv-calc-8c8d | plating_thickness_um must be positive | T1 | The calculator shows the parameter name 'plating_thickness_um' instead of the field label on the card. | The plating thickness must be above 0 µm. | no metric reads this wording |
| srv-calc-864a | width_mm must be positive | T1 | The calculator shows the parameter name 'width_mm' instead of the field label on the card. | The trace width must be above 0 mm. | no metric reads this wording |
| srv-calc-9adb | height_mm must be positive | T1 | The calculator shows the parameter name 'height_mm' instead of the field label on the card. | The height must be above 0 mm. | no metric reads this wording |
| srv-calc-6761 | er must be greater than 1.0 | T1 | The calculator shows the parameter name 'er' instead of the field label on the card. | The dielectric constant (Er) must be above 1. | no metric reads this wording |
| srv-calc-0a4b | Invalid geometry: 5.98 * h must be greater than (0.8 * w + t) | T1 | The calculator shows the parameter name '5.98 * h …' instead of the field label on the card. | These dimensions are outside the formula's range: make the trace narrower or the board thinner. | no metric reads this wording |
| srv-calc-2f84 | current_a must be positive | T1 | The calculator shows the parameter name 'current_a' instead of the field label on the card. | The current must be above 0 A. | no metric reads this wording |
| srv-calc-a6db | temp_rise_c must be positive | T1 | The calculator shows the parameter name 'temp_rise_c' instead of the field label on the card. | The temperature rise must be above 0 °C. | no metric reads this wording |
| srv-calc-76aa | copper_oz must be positive | T1 | The calculator shows the parameter name 'copper_oz' instead of the field label on the card. | The copper weight must be above 0 oz. | no metric reads this wording |
| srv-constraints-699c | {item.kind}: {key} {v} is outside {lo} to {hi} | T1 | Reached by typing a hole size outside the range (Idea > Board constraints, Add 4 mounting holes): shows the internal 'mounting_hole: diameter_mm 0.4 is outside 0.5 to 10'. | The hole diameter must be between 0.5 and 10 mm. | no metric reads this wording |
| srv-constraints-63f9 | {item.kind}: {key} must be a number | T1 | Same path: 'mounting_hole: inset_mm must be a number'. | Give the distance from the corners as a number in mm. | no metric reads this wording |
| srv-rule_kinds-699a | {what} may only use Latin-1 characters (the .RUL format) | T1 | 'Latin-1 characters (the .RUL format)' is jargon for the user typing a rule name. | {field} may only use plain letters and digits (no accents or symbols). | no metric reads this wording |
| srv-checks_board-739a | {len polarized} polarized / IC component(s) require CPL rotation alignment verification against JLC 3D preview. | T2 | Says a verification is required but not where to do it. | {n} polarized / IC part(s) need their rotation checked against the JLC 3D preview before you order (Outputs page, JLC preview). | no metric reads this wording |
| srv-checks_silkscreen-9dce | Silkscreen readability checks: not read (no text records available). | T1 | 'no text records available' is internal; and there is no next step. | Silkscreen readability was not checked: the PcbDoc has no readable silkscreen text. Place the parts, then press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-doctor-9fa6 | no .venv in the install folder | T1, T2 | 'no .venv in the install folder' names a folder and gives no fix (shown on Settings > Setup). | The app's Python environment is missing. Run the installer again (install steps in the README). | no metric reads this wording |
| srv-doctor-e17d | could not ask Claude Code: {str(out)[:120]} | T2 | Quotes the engine's raw output and gives no next step. | Could not reach the AI engine. Check Settings > Engine, then press Run checks. | no metric reads this wording |
| srv-erc_results-91f4 | no readable report | T2 | 'no readable report' with no next step. | The Altium electrical rules check report could not be read. Press Check in Altium again. | no metric reads this wording |
| srv-update-2796 | Could not reach GitHub: {((f.stderr or '').strip().sp} | T2 | Appends raw stderr and no action. | Could not reach GitHub to check for updates. Check your internet connection, then try Update again. | no metric reads this wording |
| srv-update-aa0b | pip install failed: {((p.stderr or p.stdout).stri} | T1, T2 | 'pip install failed: {stderr}' quotes tool output and gives no action. | The update could not install its parts. Try Update again; if it repeats, save a diagnostic report (Settings > Save diagnostic report). | no metric reads this wording |
| srv-runtime_pack-d9ff | engine home {dest} is inside the repo {repo}; the engine would load developer files. Set agent.engine_home to a folder outside it. | T1, T5 | Shows a config key 'agent.engine_home' and a path, and tells the user to edit config. | The agent's working folder is inside the app folder, so it would read developer files. Choose another folder in Settings > Engine. | no metric reads this wording |
| srv-runtime_pack-2c58 | engine home {dest} is inside the git work tree {root}; the engine would load that repo's instructions and skills. Set agent.engine_home to a folder outside any git tree. | T1, T5 | 'git work tree' and a config key in the main sentence. | Same wording as above. | no metric reads this wording |
| srv-runtime_pack-08fc | {SOURCE / 'AGENTS.md'} is missing | T1, T2 | Names an internal file (AGENTS.md) by path and gives no action. | The app's agent instructions are missing from this install. Update the app (Settings > Update), or reinstall. | no metric reads this wording |
| srv-project-5219 | project.json is not an object | T1, T2 | 'project.json is not an object' uses a file name and JSON jargon; no action. | This project's settings file (project.json) is damaged. Restore it from a backup, or save a diagnostic report (Settings > Save diagnostic report). | no metric reads this wording |
| srv-project-f0d4 | project.json is not valid JSON | T1, T2 | 'project.json is not valid JSON' same problem. | Same wording as above. | no metric reads this wording |
| srv-model-473c | stale check failed: {exc} | T1, T2 | 'stale check failed: {exc}' uses an internal term and a raw exception. | The Idea page could not check which requirements are out of date. Reload the page; if it repeats, save a diagnostic report. | no metric reads this wording |
| srv-model-a9fd | conflict check failed: {exc} | T1, T2 | 'conflict check failed: {exc}' same. | The Idea page could not check the requirements for conflicts. Reload the page; if it repeats, save a diagnostic report. | no metric reads this wording |
| srv-partlib-35e8 | could not run easyeda2kicad: {e} | T1, T2 | Names an internal tool and shows its exception; no action. | The part's library data could not be downloaded. Check your connection, then press Build library again. | no metric reads this wording |
| srv-partlib-7be1 | no footprint in the download | T2 | Says the download has no footprint but not what to do. | The LCSC download has no footprint for this part. Pick another LCSC code, or clear the code so the tool draws the footprint from the package. | no metric reads this wording |
| srv-background-e9d7 | could not read {name}: {exc} | T1 | Shows a raw exception when a cited file cannot be read. | could not read {name} (it may be open in another program or damaged) | no metric reads this wording |
| srv-gateway_claude_code-ad62-2 | `{cmd}` is not on PATH | T1 | Capture demo-chat-engine-missing: banner reads '(`no-such-engine` is not on PATH)': backticks show raw and 'PATH' is jargon. | The command no-such-engine was not found on this computer. | no metric reads this wording |
| srv-gateway_antigravity-e542-2 | `{cmd}` is not on PATH | T1 | Same sentence for the second engine. | The command {cmd} was not found on this computer. | no metric reads this wording |
| srv-gateway_antigravity-c738 | no result event in agy output | T1, T2 | 'no result event in agy output' is engine internals and has no action. | The AI engine ended without an answer. Press Retry. | no metric reads this wording |
| srv-gateway_antigravity-ab1b | exit {rc}: {problem} | T1, T2 | 'exit {rc}: {problem}' is a process exit code. | The AI engine stopped with an error ({short reason}). Press Retry, or pick another engine in Settings > Engine. | no metric reads this wording |
| srv-gateway_antigravity-7093 | no output for {idle}s | T2 | 'no output for {idle}s' names no action. | The AI engine did not answer for {n} seconds and was stopped. Press Retry. | no metric reads this wording |
| srv-gateway_claude_code-8f6f | no output for {idle}s | T2 | Same. | The AI engine did not answer for {n} seconds and was stopped. Press Retry. | no metric reads this wording |
| srv-tool_guard-6bfc | not a file of the tool | T1, T2 | 'not a file of the tool' is vague; no action. | That file is not one of the app's system files, so it was not restored. | no metric reads this wording |
| srv-bom_import-7783 | cannot read {prj.name}: {exc} | T1, T2 | 'cannot read {prj.name}: {exc}' (Import preview of an Altium project) shows a raw error and no action. | The Altium project {name} could not be read ({short reason}). Check that it opens in Altium, then press Look again. | no metric reads this wording |
| srv-jlc_upload-f809 | could not list {folder}: {exc} | T1, T2 | 'could not list {folder}: {exc}' (JLC downloads list) shows a raw error and no action. | The Downloads folder could not be read. Check that it exists, then press Look again. | no metric reads this wording |
| srv-jlc_upload-e890 | could not be read: {exc} | T2 | Pickup list reason 'could not be read: {exc}' shows a raw error and no action. | could not be read (the file may be open or damaged): download it again from JLC | no metric reads this wording |
| srv-jlc_upload-a63d | could not be read as a JLCDFM report: {exc} | T2 | Pickup list reason 'could not be read as a JLCDFM report: {exc}' shows a raw error and no action. | is not a JLCDFM report the tool can read: download it again from JLC | no metric reads this wording |
| srv-stack_check-8b2c | the stack could not be read: {exc} | T1, T2 | 'the stack could not be read: {exc}' (Layout/Outputs stack note) shows a raw error and no action. | The board's layer stack could not be read. Check that the PcbDoc opens in Altium, then press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-stack_check-ee1a | the board could not be read: {exc} | T1, T2 | 'the board could not be read: {exc}' same. | The board file could not be read. Check that the PcbDoc opens in Altium, then press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-altium_bridge-bb9a | Altium Designer was not found. Set its folder in Settings (altium.install_path). | T1 | 'Set its folder in Settings (altium.install_path)': the config key is shown on the chat path; serve.py BUTTON_WORDS strips it only for step buttons. Same defect as serve-5f8f. | Altium Designer was not found. Set its folder in Settings. | no metric reads this wording |
| srv-altium_bridge-f65e-2 | Altium did not report the state of the board. | T2 | 'Altium did not report the state of the board.' has no next step (3 copies). | Altium did not answer about the board. Check that no dialog box is open in Altium, then try again. | no metric reads this wording |
| srv-altium_bridge-1511-2 | The backup is in {backup}. | T1 | Same: the toast reads 'The backup is in the file.' | The backup is in the .advisor-backup folder next to the project. | no metric reads this wording |
| srv-altium_bridge-1511-3 | The backup is in {backup}. | T1 | Same: the toast reads 'The backup is in the file.' | The backup is in the .advisor-backup folder next to the project. | no metric reads this wording |
| srv-altium_route-74a7-2 | no way | T1, T2 | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. | no free path between these pads without crossing other tracks; move a part or allow another layer | no metric reads this wording |
| srv-altium_route-74a7-3 | no way | T1, T2 | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. | no free path between these pads without crossing other tracks; move a part or allow another layer | no metric reads this wording |
| srv-altium_route-74a7-4 | no way | T1, T2 | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. | no free path between these pads without crossing other tracks; move a part or allow another layer | no metric reads this wording |
| srv-altium_pair-ab6b-2 | no way | T1 | 'no way' as a reason. | no free path for this pair | no metric reads this wording |
| srv-checks_silkscreen-9dce-2 | Silkscreen readability checks: not read (no text records available). | T1 | 'no text records available' is internal; and there is no next step. | Silkscreen readability was not checked: the PcbDoc has no readable silkscreen text. Place the parts, then press Check board. | no metric reads this wording; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click |
| srv-gateway_claude_code-ad62 | `{cmd}` is not on PATH | T1 | Capture demo-chat-engine-missing: banner reads '(`no-such-engine` is not on PATH)': backticks show raw and 'PATH' is jargon. | The command no-such-engine was not found on this computer. | no metric reads this wording |
| srv-gateway_antigravity-e542 | `{cmd}` is not on PATH | T1 | Same sentence for the second engine. | The command {cmd} was not found on this computer. | no metric reads this wording |

## Failure texts (every error, refusal, toast and empty-state text in scope)

n/a = the text cannot reach a page (internal reader, parser, tool or agent-only validation).

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| srv-agent-85e0 | nothing new since the last rewrite | pass | pass | plain |
| srv-altium___init__-9a3f | unsupported Altium file type: '{p.suffix}' | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/__init__.py; nothing on a page calls it |
| srv-altium_bridge-51cd | **Another advisor program is still using Altium** - nothing was sent. Let it finish (or close it), then run the step again. | fail | pass | Capture-type toast uses textContent, so the ** around 'Another advisor program is still using Altium' show literally; 'advisor program' is not a thing the page names. |
| srv-altium_bridge-8080 | not a neutral code: {code} | n/a | n/a | n/a: agent-only or API validation raised in Fixable > __init__; no page control calls it |
| srv-altium_bridge-c859 | The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows. | pass | fail | Capture settings-create-altium-project-clicked: 'The Altium step did not run: The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows.' says why but not what to do next. |
| srv-altium_bridge-bb9a | Altium Designer was not found. Set its folder in Settings (altium.install_path). | fail | pass | 'Set its folder in Settings (altium.install_path)': the config key is shown on the chat path; serve.py BUTTON_WORDS strips it only for step buttons. Same defect as serve-5f8f. |
| srv-altium_bridge-6930 | bridge script missing: {f} | fail | fail | 'bridge script missing: {f}' names an internal file and gives no action. |
| srv-altium_bridge-6d04 | **A message box is open in Altium** - answer it in Altium, then try again. Nothing was pressed or sent. Details: {' \| '.join(said)[:600]} | pass | pass | Step failure note/toast: says a message box is open in Altium, to answer it there and retry, and that nothing was pressed (the ** show literally in a toast; judged with 51cd). |
| srv-altium_bridge-561d | Altium changes go through actions (altium.draw_schematic, altium.place_pcb, altium.route_pcb, library.build, ...); the CLI is read-only for… | n/a | n/a | n/a: agent-only or API validation raised in _check_writes_allowed; no page control calls it |
| srv-altium_bridge-7fac | I could not read the list of running programs, so I cannot tell which process is Altium. Press Close Altium and retry again in a moment. | pass | pass | names the button 'Close Altium and retry' |
| srv-altium_bridge-1264 | Altium did not close within {timeout} seconds. Press Close Altium and retry again. | pass | pass | Step failure: says Altium did not close in N seconds and names the button 'Close Altium and retry'. |
| srv-altium_bridge-98ad | {SECOND_ALTIUM} (X2.EXE process {list:map()}).{SECOND_ALTIUM_TAIL} | pass | pass | Step failure: names the second Altium process and (in the tail text) what to close; text built from constants. |
| srv-altium_bridge-b38a | {BLOCKED} Altium did not start the script (a script error or a dialog box was blocking it{f": {' \| '.join(shown)}" if }). I released the sc… | fail | pass | 'I released the script executor and closed dialogs once' uses Altium-scripting internals. |
| srv-altium_bridge-4cd5 | Dialog: {list:shown} | pass | pass | Fragment: lists the dialog texts Altium showed; informative, the sentence before it says what failed. |
| srv-altium_bridge-6f89 | {NOT_STARTED + (' Dialog: ' +} (Altium's own message boxes cannot be read from here.) | pass | pass | Step failure: says the script did not start and that Altium's message boxes cannot be read from here; the user must look in Altium. |
| srv-altium_bridge-a1b0 | Altium stopped in the middle of the script, after: {last_line}. I released the script executor.{f" Dialogs: {' \| '.join(show}{' ' + restart… | fail | pass | 'I released the script executor' and a raw last_line from the script log. |
| srv-altium_bridge-a2b0 | {SECOND_ALTIUM} (X2.EXE process {getattr()}).{SECOND_ALTIUM_TAIL} | pass | pass | Same constant text as 98ad on the second code path. |
| srv-altium_bridge-a48f | Altium refused a step: {list:(e[4:] for e in errs)} (last step: {log[-1] if log else '-'}) | fail | fail | Quotes raw error lines from the script log ('e[4:]', 'last step: …') and gives no action. |
| srv-altium_bridge-5a31 | Altium ended the script without finishing it, after: {log[-1] if log else 'nothing}. | pass | fail | Ends with a raw log line and no action. |
| srv-altium_bridge-c2f4 | nothing | pass | pass | Fragment 'nothing' used as the last-step value in a longer sentence; judged with 5a31 (failed). |
| srv-altium_bridge-be6c | No Altium project is linked to this project yet. Create one first. | pass | fail | 'Create one first' names no button. |
| srv-altium_bridge-9c49 | {target.name} is taken already{f' (it holds sheet {owner[0]}, so sheet {sid} cannot get a new file with that name. Nothing was changed: ren… | pass | pass | Add-sheet refusal (agent/chat route): says which file name is taken and what to rename; reaches the page only as the agent's paraphrase. |
| srv-altium_bridge-553a | Sheet {sid} and another sheet are both recorded on {name}. Nothing was changed: one file holds one sheet; give one of them its own file (re… | pass | pass | Draw refusal: says two sheets share a file, that nothing was changed, and to give one its own file; true and actionable. |
| srv-altium_bridge-a52f | Sheet {sid} was drawn on {name}, which is no longer in the Altium project (renamed or removed there?). Nothing was changed, so that no seco… | pass | pass | Draw refusal: says the drawn file vanished from the project and to put it back; true. |
| srv-altium_bridge-e7cb | {doc.name} belongs to an earlier sheet {sid} that was removed, and it still holds a drawing. Nothing was changed: rename or remove {doc.nam… | pass | pass | Draw refusal: says the file belongs to a removed sheet and to rename or remove it in Altium. |
| srv-altium_bridge-1c6b | The sheet file(s) {list:(f.name for f in still)} are not in the Altium project {prj.name} (Altium did not add them). Add them by hand: righ… | pass | pass | Create-project note: says which sheet files Altium did not add and the manual steps (right-click > Add Existing to Project); unavoidable manual step. |
| srv-altium_bridge-61ca | {folder} already holds an Altium project; I never overwrite one. Link it instead. | pass | pass | Create refusal: says the folder already holds a project, that it is never overwritten, and to link it instead (Settings > Link a project). |
| srv-altium_bridge-8ef0 | Altium ran the script but the project does not list all its documents: {summary['documents']}. Check Altium for a dialog box. | pass | pass | Create failure: says the project lists too few documents and to check Altium for a dialog box. |
| srv-altium_bridge-c50a | '{name}' is the title of sheets {list:(s for s, _ in by_title}: name the sheet by its id. Nothing was added. | n/a | n/a | n/a: agent-only or API validation raised in _planned_sheet; no page control calls it |
| srv-altium_bridge-5373 | '{name}' is the title of planned sheet {sid}, which has its file already ({have.name}); nothing was added. Give a separate sheet another na… | n/a | n/a | n/a: agent-only or API validation raised in add_sheet; no page control calls it |
| srv-altium_bridge-3508 | {fname} already exists in the Altium project. | pass | pass | Agent add-sheet refusal: names the file that already exists; reaches the page through the agent only. |
| srv-altium_bridge-9f72 | Altium ran the script but did not write the sheet. Check Altium for a dialog box. | pass | pass | Step failure: says Altium ran the script but wrote no sheet and to check for a dialog box. |
| srv-altium_bridge-aeb2 | {target.name} already exists. | pass | pass | Agent add-pcb refusal: names the existing file; nothing else needed. |
| srv-altium_bridge-c98a | Altium ran the script but did not write the PCB. Check Altium for a dialog box. | pass | pass | Add-PCB failure: says Altium ran the script but wrote no PCB and to check Altium for a dialog box. |
| srv-altium_bridge-ef3f | No sheet {sheet} in this project. | pass | pass | Draw toast for a sheet that is not in the project: names the sheet. |
| srv-altium_bridge-bdc7 | No sheets planned yet | pass | pass | Draw with no sheets planned: says none are planned; the Schematic page shows the planned-sheets state. |
| srv-altium_bridge-b8f0 | Net names clash after the schematic's plain-ASCII renaming: {exc}. Nothing was changed. | fail | fail | 'plain-ASCII renaming' is an internal step and the raw exception follows; no action. |
| srv-altium_bridge-0c15 | I tried to save {names} in Altium but the save did not happen. {SAVE_BY_HAND} | pass | pass | Step failure: says which sheets could not be saved and (SAVE_BY_HAND) how to save them in Altium. |
| srv-altium_bridge-d71a | {msg} Nothing was changed. | pass | pass | Wrapper for another message + 'Nothing was changed.'; reassures about state; the inner message is judged on its own. |
| srv-altium_bridge-1de6 | The placeholder symbols could not be made in Altium: {list:bad[:6]}. Nothing was drawn. | pass | pass | Draw failure: names the parts whose placeholder symbols failed and says nothing was drawn. |
| srv-altium_bridge-8dc1 | fits on an {size} sheet | pass | pass | Draw summary fragment ('fits on an A4 sheet'); informational. |
| srv-altium_bridge-468d | There is no netlist sheet to draw{f' (no sheet {sheet})' if sh}: write the netlist first (netlist.write). | pass | pass | Draw refusal; on the button page BUTTON_WORDS rewrites '(netlist.write)' to 'ask the agent in the chat to write the schematic first'; through the agent it is paraphrased. |
| srv-altium_bridge-ee29 | Sheet {sid} cannot be drawn: {list:errors[:6]} | pass | pass | Draw refusal: names the sheet and lists the errors found. |
| srv-altium_bridge-e57c | {doc.name} already has {have} objects (parts, wires, labels). I never wipe a drawing: say so if it should be redrawn (replace), the old fil… | n/a | n/a | n/a: agent-only or API validation raised in draw_schematic; no page control calls it |
| srv-altium_bridge-a40a | I saved {list:saved_first}, but Altium reports new unsaved changes in a sheet. | pass | pass | Draw note: says which sheets were saved and that Altium still reports unsaved changes; the next sentence (10e9, failed) lacks the action. |
| srv-altium_bridge-10e9 | A sheet is open in Altium with unsaved changes that could not be saved from here. | pass | fail | Says the sheet could not be saved from here but not what to do. |
| srv-altium_bridge-9fc6 | Drawn and saved {parts} parts, but the sheet does not match the netlist: {list:problems[:6]}{f' (+{len(problems) - 6} mor} | pass | pass | Draw failure: says what was drawn and lists the mismatches against the netlist (+N more); count matches the list length. |
| srv-altium_bridge-d67d | (+{len(problems) - 6} more) | pass | pass | Fragment '(+N more)' completing the list sentence of 9fc6. |
| srv-altium_bridge-9718 | the empty leftover sheets could not be checked: {exc} | pass | pass | Draw note: says the leftover-sheet check could not run (raw reason in {exc} sits in a clause the user can ignore); nothing is needed. |
| srv-altium_bridge-9260 | {why[0].upper() + why[1:]}. Nothing was changed. | pass | pass | Resize/place refusal wrapper: capitalised reason + 'Nothing was changed.'; reassuring. |
| srv-altium_bridge-ff97 | the {layers} layer stack-up could not be set in Altium ({exc}){_revert()} | fail | fail | The brackets carry an internal stack-up error (e.g. 'Board6/Data is not one plain text record', pcbdoc.py) and there is no action. |
| srv-altium_bridge-51c9 | the {layers} layer stack-up was not saved (the file has {got} copper layers){_revert()} | fail | pass | 'the file has {got} copper layers' mixes layer counts without saying which is wanted. |
| srv-altium_bridge-3c32 | The project has no PcbDoc yet: place the parts first (altium.place_pcb). Nothing was changed. | pass | pass | Resize refusal; on the button page BUTTON_WORDS rewrites '(altium.place_pcb)' to '(Layout, Place parts)'; through the agent it is paraphrased. |
| srv-altium_bridge-79ae | Give the board width and height in mm. Nothing was changed. | pass | pass | says what to give |
| srv-altium_bridge-cca3 | The board must be between 10 and 500 mm on each side. Nothing was changed. | pass | pass | gives the range |
| srv-altium_bridge-d207-2 | The board is open in Altium with unsaved changes; save or close it first (click the PCB tab in Altium and press Ctrl+S). Nothing was change… | pass | pass | says what to do (save or close, Ctrl+S) |
| srv-altium_bridge-31bc | Altium did not report the state of the board. Nothing was changed. | pass | fail | Same text, no next step. |
| srv-altium_bridge-ce82 | The board outline is not a rectangle, so I cannot resize it: change it in Altium (Design > Board Shape). Nothing was changed. | pass | pass | says what to change in Altium |
| srv-altium_bridge-5400 | The board already has copper (tracks, vias or pours) and {len out_copper} of them would lie outside the new {w} x {h} mm outline: routing a… | pass | pass | Outline resize refusal: says copper would lie outside and to place the board again (Replace); names the choice. |
| srv-altium_bridge-ebd7 | The earlier file is in {backup}. | fail | pass | The page's own clean-up turns the path into 'the file' (core.js FAIL_FRAGMENTS): the toast reads 'The earlier file is in the file.' |
| srv-altium_bridge-76c3 | The board was resized but did not check out: {list:problems[:4]}{' The board file was put bac} | pass | pass | Resize failure: says the resized board did not check out, lists the problems, and that the file was put back. |
| srv-altium_bridge-1511 | The backup is in {backup}. | fail | pass | Same: the toast reads 'The backup is in the file.' |
| srv-altium_bridge-e179 | The board file was put back as it was before (backup kept). | pass | pass | Restore note: says the file was put back as before and the backup kept; true; nothing needed. |
| srv-altium_bridge-ceeb | There are no parts in the netlist to place: write the netlist first (netlist.write). | pass | pass | Place refusal; BUTTON_WORDS rewrites '(netlist.write)' for the button page. |
| srv-altium_bridge-b812 | No footprint in the project library for {list:missing[:8]}: run library.build first. | pass | pass | Place refusal; BUTTON_WORDS rewrites 'run library.build first' to 'build the library first: BOM page, Build library'. |
| srv-altium_bridge-dff4 | {why_stack[0].upper() + why_s}. Nothing was changed. | pass | pass | Place refusal wrapper: stack reason + 'Nothing was changed.' |
| srv-altium_bridge-8a94 | {said}. Replacing deletes that routing and places every part anew; the student's own edits in Altium are lost with it (the board file is co… | n/a | n/a | n/a: agent-only or API validation raised in place_on; no page control calls it |
| srv-altium_bridge-f65e | Altium did not report the state of the board. | pass | fail | 'Altium did not report the state of the board.' has no next step (3 copies). |
| srv-altium_bridge-aff8 | The board has parts and an outline of exactly the size of a new board: I cannot tell whether that outline was drawn on purpose. Ask the stu… | n/a | n/a | n/a: agent-only or API validation raised in place_on; no page control calls it |
| srv-altium_bridge-69d9 | The board outline is not a rectangle, so I cannot tell whether the parts fit inside it. Draw a rectangular outline in Altium (or delete the… | n/a | n/a | n/a: agent-only or API validation raised in place_on; no page control calls it |
| srv-altium_bridge-7bc4 | The board has no outline yet and the project does not say how big the board is (idea: board size). Ask the student for the board width and … | pass | pass | Place refusal; BUTTON_WORDS rewrites the 'Ask the student …idea.update' sentence for the button page into 'Tell the agent in the chat the board width and height in mm, or draw the outline in Altium first.' |
| srv-altium_bridge-66c9 | The parts cannot be placed: {list:plan['errors'][:6]} | pass | pass | Place failure: says the parts cannot be placed and lists the reasons (<=6). |
| srv-altium_bridge-1511-2 | The backup is in {backup}. | fail | pass | Same: the toast reads 'The backup is in the file.' |
| srv-altium_bridge-e179-2 | The board file was put back as it was before (backup kept). | pass | pass | Same restore note, second path. |
| srv-altium_bridge-8856 | Placed and saved, but the PcbDoc could not be read back: {exc}{' The board file was put bac} | pass | pass | Place failure: says placed and saved but the PcbDoc could not be read back, with the restore note; the raw reason sits in {exc}. |
| srv-altium_bridge-1511-3 | The backup is in {backup}. | fail | pass | Same: the toast reads 'The backup is in the file.' |
| srv-altium_bridge-e179-3 | The board file was put back as it was before (backup kept). | pass | pass | Same restore note, third path. |
| srv-altium_bridge-9870 | The schematic is still a draft: {list:refs[:8]}{' ...' if len(refs) > 8 else} {'is a placeholder' if len(re}, not the library symbol. Build… | pass | pass | Place refusal: lists draft parts and says Build the library and draw again (Schematic page). |
| srv-altium_bridge-78a6 | are placeholders | pass | pass | Fragment 'are placeholders' of 9870. |
| srv-altium_bridge-b64a | is a placeholder | pass | pass | Fragment 'is a placeholder' of 9870. |
| srv-altium_bridge-1c44 | The schematic is not drawn in Altium for {list:undrawn[:8]}{' ...' if len(undrawn) > 8 e}: draw it first (altium.draw_schematic, with the s… | pass | pass | Place refusal; BUTTON_WORDS rewrites '(altium.draw_schematic, …)' to '(Schematic, Draw in Altium)'. |
| srv-altium_bridge-dcb7 | Placed {len res['placed']} parts but the saved board does not check out: {list:res['problems'][:6]}{f" (+{len(res['problems']) -}{' The boa… | pass | pass | Place failure: says how many parts were placed and lists the check problems. |
| srv-altium_bridge-e984 | The backup is in {res['backup']}. | n/a | n/a | Backup note: gives the backup path; in a toast the page replaces the path by 'the file' (see 1511, failed). |
| srv-altium_bridge-e179-4 | The board file was put back as it was before (backup kept). | pass | pass | Same restore note, fourth path. |
| srv-altium_bridge-f65e-2 | Altium did not report the state of the board. | pass | fail | 'Altium did not report the state of the board.' has no next step (3 copies). |
| srv-altium_bridge-7de8 | There are no parts on the board: place the parts first (altium.place_pcb). | pass | pass | Route refusal; BUTTON_WORDS rewrites '(altium.place_pcb)' to '(Layout, Place parts)'. |
| srv-altium_bridge-bcc2 | The board outline is not a rectangle drawn for this board (or is still the placeholder of a new board): place the parts first so that it ge… | pass | pass | Route refusal: says the outline is not a drawn rectangle and to place the parts first. |
| srv-altium_bridge-60b1 | The board has no nets: the pads carry none, so there is nothing to route (place the parts again). | pass | pass | Route refusal: says the board has no nets and to place the parts again. |
| srv-altium_bridge-2d5f | no tracks drawn: could not route {said} | pass | pass | Route summary: says no tracks were drawn and which nets could not be routed; the cause line is judged under altium_route. |
| srv-altium_bridge-d07a | no ground net with 3 pads or more, so the inner layers have no ground plane (Mid-Layer 1 is left empty; Mid-Layer 2 holds only tracks) | pass | pass | Route note: says there is no ground net with 3+ pads, so the inner layers have no ground plane (explicit about Mid-Layer 1/2). |
| srv-altium_bridge-c23e | no tracks drawn: could not route {n} ({why}); … | pass | pass | Route summary variant of 2d5f with the count and cause per net. |
| srv-altium_bridge-d207-3 | The board is open in Altium with unsaved changes; save or close it first (click the PCB tab in Altium and press Ctrl+S). Nothing was change… | pass | pass | Pour refusal: says the board is open with unsaved changes and to save/close it (PCB tab, Ctrl+S). |
| srv-altium_bridge-1cd4 | the inner planes cannot be poured: the board shape Altium holds ({list:(f'{v:g}' for v in shap} mm) is not the board outline ({list:(f'{v:g… | pass | pass | Pour failure: says the board shape differs from the outline and gives both sizes in mm. |
| srv-altium_bridge-3777 | no {name} pour: the board shape Altium holds ({list:(f'{v:g}' for v in shap} mm) is not the board outline ({list:(f'{v:g}' for v in box)} m… | pass | pass | Pour note: same fact per pour name. |
| srv-altium_bridge-e179-5 | The board file was put back as it was before (backup kept). | pass | pass | Same restore note, fifth path. |
| srv-altium_bridge-ec8f | {_revert()} The backup is in {res['backup']}. | pass | pass | Route failure tail: restore note plus backup path (path shown as 'the file' in a toast). |
| srv-altium_bridge-e74b | could not be checked | pass | pass | Fragment 'could not be checked' used as a status word in a list; context supplies the subject. |
| srv-altium_bridge-1564 | no open nets | pass | pass | Route status fragment 'no open nets': true and needs nothing. |
| srv-altium_bridge-79b1 | no answer | pass | pass | Fragment 'no answer' used as a DRC outcome label; context says Altium did not answer. |
| srv-altium_bridge-a8ca | The route does not check out: {list:res['problems'][:5]} Altium DRC, every rule: {res.get('drc_line') or 'unch}.{' The board file was put b… | pass | pass | Route failure: says the route did not check out, lists problems and Altium's check line, and that the board was put back. |
| srv-altium_bridge-c5a7 | unchecked | pass | pass | Fragment 'unchecked' inside the line above. |
| srv-altium_bridge-e179-8 | The board file was put back as it was before (backup kept). | pass | pass | Same restore note, sixth path. |
| srv-altium_bridge-369e | Tracks stay on the board (partial, as agreed); backup in {res['backup']}. | pass | pass | Route note: says tracks stay (partial, as agreed) and gives the backup location. |
| srv-altium_bridge-265b | Backup in {res['backup']}. | pass | pass | Backup note: gives the backup location. |
| srv-altium_bridge-26c7 | Altium did not write the design rule check report. | pass | fail | 'Altium did not write the design rule check report.' has no next step. |
| srv-altium_bridge-db44 | no violations (clean) | pass | pass | Check status 'no violations (clean)': true and needs nothing. |
| srv-altium_bridge-c5d0 | The Altium project has no schematic sheet on the disk yet: draw the schematic first. (An empty project would be reported as having no viola… | pass | pass | names the next step (draw the schematic first) |
| srv-altium_bridge-b921 | Altium ran the Electrical Rules Check but wrote no report file. Nothing is counted as checked. | pass | fail | States the report is missing but not what to do. |
| srv-altium_bridge-c5e6 | Altium wrote the ERC report but it could not be read. Nothing is counted as checked. | pass | fail | Same. |
| srv-altium_bridge-459c | The linked Altium project has no PcbDoc yet. Add one first (add-pcb). | fail | fail | '(add-pcb)' is an internal action id; the message names no page action. |
| srv-altium_bridge-c9c7 | Two rules would get the same plain-ASCII name: {exc}. Rename one of the rules. Nothing was changed. | fail | pass | 'plain-ASCII name' is an internal step. |
| srv-altium_bridge-7b8c | this kind of rule cannot be written to Altium yet | pass | pass | Rule note: says that kind of rule cannot be written to Altium yet; limit L covers the 'instead'. |
| srv-altium_bridge-f65a | a value or the name is not usable | pass | pass | Rule note: 'a value or the name is not usable' says why a rule was skipped; the Rules page lists it. |
| srv-altium_bridge-e80e | The project's OutJob has no Folder Structure output to run. | pass | fail | Says the OutJob has no output to run but not what to do. |
| srv-altium_bridge-50b5 | Could not check the outline layer ({exc}); if the outline Gerber is empty, draw the board shape on Mechanical 1. | pass | pass | Outputs note: says the outline layer could not be checked and, if the outline Gerber is empty, to draw the board shape on Mechanical 1; the exception sits in brackets. |
| srv-altium_bridge-58f5 | Could not check whether Altium holds unsaved changes ({exc}). | pass | fail | Raw exception and no next step. |
| srv-altium_bridge-ebd6 | Altium ran the OutJob but wrote no files under {roots[0]}. Open the OutJob in Altium and check its containers. | pass | pass | Outputs failure: says no files were written and to open the OutJob in Altium and check its containers. |
| srv-altium_bridge-a926 | Could not check that Altium keeps keep-out and unplated-hole objects in a footprint ({exc}): look at them in the PcbLib. | pass | pass | Library note: says the keep-out check could not run and to look at the PcbLib. |
| srv-altium_bridge-3b15 | Altium's library scripts can only read Windows (cp1252) text and an ASCII path, so I did not build: {list:bad[:6]}. Rename it, or move the … | pass | pass | says why and what to do (rename, or move the project) |
| srv-altium_bridge-9f6a | no symbol was made for this line | pass | pass | Library list item: 'no symbol was made for this line' is true and the Build library result around it says what to do. |
| srv-altium_bridge-1862 | {f} is locked ({exc.strerror or exc}): Altium still has the library open or installed. Close the library project in Altium (or restart Alti… | pass | pass | says why and what to do |
| srv-altium_bridge-b7a6 | The library data has no symbols to build. Prepare the part library first and fix its issues. | pass | pass | Library refusal: says the data has no symbols and to prepare the library first and fix its issues (the page action is Build library). |
| srv-altium_bridge-eb1d | The library was built but the files read back wrong, so it was not compiled: {list:detail[:8]} | pass | pass | Library failure: says the files read back wrong and lists the details. |
| srv-altium_bridge-7366 | Altium showed an error box while compiling the library (its text is not readable from here; seen before: it could not write {lp['intlib'].n… | pass | pass | Library failure: says Altium showed an error box and what is known about the cause. |
| srv-altium_draw-e7bd | no library symbol yet | pass | pass | Label 'no library symbol yet' for a placeholder part; consistent with the Draft wording on the Schematic page. |
| srv-altium_draw-8e88 | No ERC marker missing on {list:missing} | pass | pass | Draw problem line: names the pins missing a No ERC marker. |
| srv-altium_lib-bcd9 | <pcblib> | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/lib.py; nothing on a page calls it |
| srv-altium_lib-a15c | unknown object type {kind} in a footprint | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/lib.py; nothing on a page calls it |
| srv-altium_lib-d271 | not read: file not found | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/lib.py; nothing on a page calls it |
| srv-altium_lib-85df | not read (locked or unreadable): {copy_exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/lib.py; nothing on a page calls it |
| srv-altium_lib-9557 | not read via temp copy: {temp_exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/lib.py; nothing on a page calls it |
| srv-altium_lib-03ef | footprint {par['PATTERN']} could not be read: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/lib.py; nothing on a page calls it |
| srv-altium_negotiate-ab37 | no way | fail | pass | 'no way' as a reason. |
| srv-altium_negotiate-9322 | no way from {joined} without crossing the tracks of {', '.join(names[:6]) or 'oth} ({rounds} rounds of rip-up and reroute did not make room) | pass | pass | Route reason: says there is no way from X without crossing the tracks of Y after N rounds; specific (see the 'no way' rows that failed). |
| srv-altium_netcurrent-48b7 | no current set: the board's track width | pass | pass | Net-currents note 'no current set: the board's track width': says what width applies; true. |
| srv-altium_netcurrent-894b | no room | fail | pass | 'no room' as a reason does not say for what. |
| srv-altium_ole-e47e | missing stream {name} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-91ad | cannot read stream {name}: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-cc87 | file not found | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-fb28 | not an OLE compound document | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-85cf | cannot open OLE document: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-ee11 | the file cannot be read as an OLE document ({exc}) | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-43dd | only 512-byte-sector files are handled | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-c4c0 | {name} is (or would be) a mini stream, which is not handled | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-599e | a broken sector chain | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-af84 | the sector chain does not match the stream size | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-bd18 | a corrupt DIFAT chain | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-a7cb | the file would need a new FAT sector | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-97a7 | unexpected file size (trailing bytes) | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-a7cb-2 | the file would need a new FAT sector | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_ole-3df2 | the directory entry is not where it was expected | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/ole.py; nothing on a page calls it |
| srv-altium_pair-ab6b | no way | fail | pass | 'no way' as a reason. |
| srv-altium_pair-ab6b-2 | no way | fail | pass | 'no way' as a reason. |
| srv-altium_pcbdoc-99f9 | invalid pad record type {pad_blob[i]} at offset {i} | fail | fail | 'invalid pad record type 7 at offset 1234' is a byte-level message with no action; it shows when a PcbDoc cannot be read. |
| srv-altium_pcbdoc-2b5d | unexpected EOF in pad subrecord header at offset {i} | n/a | n/a | n/a: agent-only or API validation raised in read_pcbdoc; no page control calls it |
| srv-altium_pcbdoc-4034 | no stack-up profile for {code or f'{layers} layers'} | n/a | n/a | n/a: agent-only or API validation raised in stack_profile; no page control calls it |
| srv-altium_pcbdoc-ef62 | {layers} layers | n/a | n/a | n/a: agent-only or API validation raised in stack_profile; no page control calls it |
| srv-altium_pcbdoc-1ee7 | Board6/Data is not one plain text record | fail | pass | 'Board6/Data is not one plain text record' is a file-format internal that reaches the toast when a layer stack cannot be set. |
| srv-altium_pcbdoc-ea20 | the stack is not copper and dielectric layers in turn | fail | pass | 'the stack is not copper and dielectric layers in turn' is internal. |
| srv-altium_pcbdoc-2e90 | the stack layers have no distinct layer ids | n/a | n/a | n/a: agent-only or API validation raised in _stack_layout; no page control calls it |
| srv-altium_pcbdoc-e6d2 | the {fam} copy of the stack does not name every layer exactly once | n/a | n/a | n/a: agent-only or API validation raised in _stack_layout; no page control calls it |
| srv-altium_pcbdoc-c018 | the legacy layer chain does not match the stack | fail | pass | 'the legacy layer chain does not match the stack' is internal. |
| srv-altium_pcbdoc-7ec5 | unknown stack key {key}: this file has a stack format the writer does not know | fail | pass | 'unknown stack key {key}' is internal. |
| srv-altium_pcbdoc-eaf7 | the board has {len layout['legacy']} copper layers, {profile['code']} is a {n} layer stack | n/a | n/a | n/a: agent-only or API validation raised in _stack_values; no page control calls it |
| srv-altium_pcbdoc-545b | a profile value holds a record separator: {value} | n/a | n/a | n/a: agent-only or API validation raised in set_stack; no page control calls it |
| srv-altium_pcbdoc-50e6 | the stack key {key} is not in the file | n/a | n/a | n/a: agent-only or API validation raised in set_stack; no page control calls it |
| srv-altium_pcbdoc-1f2c | the rewritten file differs outside the board record | n/a | n/a | n/a: agent-only or API validation raised in set_stack; no page control calls it |
| srv-altium_pcbdoc-2716 | the rewritten board record does not hold the same keys | n/a | n/a | n/a: agent-only or API validation raised in set_stack; no page control calls it |
| srv-altium_pcbdoc-f394 | the rewritten board record changed a value it should not | n/a | n/a | n/a: agent-only or API validation raised in set_stack; no page control calls it |
| srv-altium_pcbdoc-93c7 | the written stack does not read back as the profile: {list:diffs[:4]} | n/a | n/a | n/a: agent-only or API validation raised in set_stack; no page control calls it |
| srv-altium_pcbdoc-c7f6 | the file could not be written ({exc}) | n/a | n/a | n/a: agent-only or API validation raised in set_stack; no page control calls it |
| srv-altium_pourcheck-33bb | No ground net with at least 3 pads, so there is no pour to check. | pass | pass | Pour check note: says there is no ground net with at least 3 pads so there is nothing to check. |
| srv-altium_pourcheck-1821 | No poured copper of this net could be read (the polygon may be unfilled or stored in a form this reader does not decode), so the pour was n… | pass | pass | Pour check note: says no poured copper could be read and why it may be so; the pour was not checked (true). |
| srv-altium_prjpcb-aa58 | file not found | fail | fail | 'file not found' names no file and no action. |
| srv-altium_prjpcb-fe56 | cannot read project file: {exc} | fail | fail | Capture settings-link-invalid-prjpcb-answer: 'cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)'. The server's path is replaced by 'the file' on the page, which breaks the grammar; the format internals show and there is no next step. |
| srv-altium_prjpcb-b996 | not a valid Altium .PrjPcb file (missing [Design] or [Document] section) | fail | fail | Same text, second half. |
| srv-altium_route-74a7 | no way | fail | fail | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. |
| srv-altium_route-e8a0 | no net was closed in the last {self.stall_work} steps of the search, however long that took, so the search stopped | fail | pass | 'no net was closed in the last N steps of the search' is router internals. |
| srv-altium_route-2422 | no progress in the last one | pass | pass | Route progress line: 'no progress in the last one' reads as a fragment of a longer clock text; judged with e8a0 (failed). |
| srv-altium_route-74a7-2 | no way | fail | fail | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. |
| srv-altium_route-74a7-3 | no way | fail | fail | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. |
| srv-altium_route-74a7-4 | no way | fail | fail | 'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on. |
| srv-altium_route-e31f | no path | fail | pass | 'no path' as a reason is the same shorthand. |
| srv-altium_route-7251 | no net | pass | pass | Route detail label 'no net' for an empty selection. |
| srv-altium_route-7251-2 | no net | pass | pass | Same label. |
| srv-altium_rul-3b6c | file not found | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/rul.py; nothing on a page calls it |
| srv-altium_rul-ee91 | cannot read file: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/rul.py; nothing on a page calls it |
| srv-altium_schdoc-1283 | empty or unreadable FileHeader stream | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/altium/schdoc.py; nothing on a page calls it |
| srv-background-6558 | {name} is not in Sources | pass | pass | Citation chip tooltip: says the cited file is not in Sources, so the claim could not be checked. |
| srv-background-e9d7 | could not read {name}: {exc} | fail | pass | Shows a raw exception when a cited file cannot be read. |
| srv-background-99fb | quote not found in file | pass | pass | Citation chip: says the quote is not in the file; the claim is unverified. |
| srv-background-6e7e | the quote runs across a page break and is not on cited page {cited}; the page was not confirmed | pass | pass | Citation chip: says the quote runs across a page break and is not on the cited page; page not confirmed. |
| srv-background-e058 | the quote is not in the readable text of {name} (cited page {cited}; the whole file was searched) | pass | pass | Citation chip: says the quote is not in the readable text (whole file searched). |
| srv-board_layers-e4af | the number of layers must be 2 or 4 | pass | pass | plain |
| srv-board_layers-ce3d | the number of layers must be 2 or 4, not {value} | pass | pass | plain |
| srv-bom_import-8f85 | {pathlib.Path(path).name}: no Designator column found (expected Designator, Designators or Reference in the first rows) | n/a | n/a | Import API for a CSV with no Designator column: the page hides such files (bom.js:386), so only a hand-made call reaches it; the T3 problem of the hiding is in b738/b793. |
| srv-bom_import-b793 | no designators | pass | pass | The server knows why a CSV was skipped ('no designators') but the page (bom.js:386) says 'No BOM CSV found in the Altium project' (capture bom-import-drawer-only-unreadable-csv): a file was found. |
| srv-bom_import-7783 | cannot read {prj.name}: {exc} | fail | fail | 'cannot read {prj.name}: {exc}' (Import preview of an Altium project) shows a raw error and no action. |
| srv-bom_import-1ed3 | Could not read {err}. Everything compared against it is incomplete. | fail | fail | Capture bom-import-apply-ragged-csv: the row 'source_error / Could not read Broken.SchDoc: /home/.../Broken.SchDoc: file not found. Everything compared against it is incomplete.' shows an internal severity code and a full path, and says nothing to do. |
| srv-bom_import-de89 | Altium project not found: {prj} | pass | pass | Import toast: says the Altium project was not found, with its path (replaced by 'the file' on the page; the project is linked in Settings). |
| srv-bom_import-058a | BOM file not found: {csv_path} | pass | pass | Import toast: says the BOM file was not found; the user picked it from the list, so a moved/deleted file is the only cause. |
| srv-bom_import-f53c | no such project: {project} | n/a | n/a | API only: import for a project name that is not on disk. |
| srv-bom_import-a802 | csv path required | n/a | n/a | API only: the drawer always sends the chosen CSV. |
| srv-bom_import-5802 | bad path: {exc} | n/a | n/a | API only: the drawer sends a path taken from the candidates list. |
| srv-bom_import-672f | The BOM file must be inside the linked Altium project or the project folder. | n/a | n/a | API only: the path comes from the candidates list inside the project. |
| srv-bom_import-8bdc | The BOM file must be a .csv | n/a | n/a | API only: the candidates list contains only .csv files (bom.js). |
| srv-bom_import-57ea | BOM file not found: {target.name} | pass | pass | Import toast: names the CSV that is gone; Look again lists the current ones. |
| srv-calc-2f84 | current_a must be positive | fail | pass | The calculator shows the parameter name 'current_a' instead of the field label on the card. |
| srv-calc-a6db | temp_rise_c must be positive | fail | pass | The calculator shows the parameter name 'temp_rise_c' instead of the field label on the card. |
| srv-calc-76aa | copper_oz must be positive | fail | pass | The calculator shows the parameter name 'copper_oz' instead of the field label on the card. |
| srv-calc-13cb | vin must be positive | pass | pass | Calculator card (rules.js) shows 'vin must be positive' under the field 'Vin (V)': the name matches the label. |
| srv-calc-db9d | resistors must be non-negative, R2 > 0 | pass | pass | Calculator card: says resistors must not be negative and R2 above 0; matches the R1/R2 fields. |
| srv-calc-f792 | vout must be less than vin for a passive divider | pass | pass | Calculator card: says Vout must be below Vin for a passive divider; matches the labels 'Vin (V)' and 'Target Vout (V)'. |
| srv-calc-0e2e | Either (r1, r2) or target vout must be provided | n/a | n/a | n/a: agent-only or API validation raised in voltage_divider; no page control calls it |
| srv-calc-9550 | v_supply must be greater than v_forward | fail | pass | The calculator shows the parameter name 'v_supply / v_forward' instead of the field label on the card. |
| srv-calc-dcfd | i_forward_ma must be positive | fail | pass | The calculator shows the parameter name 'i_forward_ma' instead of the field label on the card. |
| srv-calc-c0fe | drill_mm must be positive | fail | pass | The calculator shows the parameter name 'drill_mm' instead of the field label on the card. |
| srv-calc-a6db-2 | temp_rise_c must be positive | fail | pass | The calculator shows the parameter name 'temp_rise_c' instead of the field label on the card. |
| srv-calc-8c8d | plating_thickness_um must be positive | fail | pass | The calculator shows the parameter name 'plating_thickness_um' instead of the field label on the card. |
| srv-calc-864a | width_mm must be positive | fail | pass | The calculator shows the parameter name 'width_mm' instead of the field label on the card. |
| srv-calc-9adb | height_mm must be positive | fail | pass | The calculator shows the parameter name 'height_mm' instead of the field label on the card. |
| srv-calc-6761 | er must be greater than 1.0 | fail | pass | The calculator shows the parameter name 'er' instead of the field label on the card. |
| srv-calc-0a4b | Invalid geometry: 5.98 * h must be greater than (0.8 * w + t) | fail | pass | The calculator shows the parameter name '5.98 * h …' instead of the field label on the card. |
| srv-checks_board-444f | Component {ref} is within {nearest_dist} mm of the {nearest_edge} board edge. | pass | pass | Board finding: names the part, its distance in mm and the edge; fix is evident (move it). |
| srv-checks_board-afbd | Connector {ref} opening faces inward toward the board center instead of the nearest ({nearest_edge}) edge.{how} | pass | pass | Board finding: says the connector opening faces inward instead of the nearest edge; fix is evident (rotate). |
| srv-checks_board-709a | The opening direction of {len unknown} connector(s) could not be derived (no 3D body or outline in the PcbDoc, no spec): verify the opening… | pass | pass | Board note: says the opening direction of N connectors could not be derived and to check the 3D view; names the action. |
| srv-checks_board-d326 | Supply pin {where} on net '{net}' has no decoupling cap on that net. Recommended: <= {limit} mm ({cite}). | pass | pass | Board finding: names the supply pin and net with no decoupling capacitor and the recommended distance with its source. |
| srv-checks_board-b3ff | Supply pin {where} on net '{net}': the nearest decoupling cap {cref} is {_shown_over()} mm away. Recommended: <= {limit} mm ({cite}). | pass | pass | Board finding: names the nearest capacitor and its distance against the recommended limit. |
| srv-checks_board-eafa | Decoupling not checked for {ref}: its pads on {list:nets} carry numbers only and no symbol or netlist pin name was given, so it is not know… | pass | pass | Board note: says why decoupling was not checked for that part (pads carry only numbers). |
| srv-checks_board-f0c9 | {len non_orthogonal} component(s) have non-orthogonal rotations ({list:(f'{r}:{rot:.1f}°' for }). | pass | pass | Board finding: counts and lists the parts with non-orthogonal rotations; count equals the list length. |
| srv-checks_board-739a | {len polarized} polarized / IC component(s) require CPL rotation alignment verification against JLC 3D preview. | pass | fail | Says a verification is required but not where to do it. |
| srv-checks_board-6737 | Only {inside} of {len comps} parts lie inside the board shape; edge checks use the pad extent instead. Set the board shape (Design > Board … | pass | pass | Board note: says only X of Y parts lie inside the board shape and to set it (Design > Board Shape). |
| srv-checks_board-2a69 | {who} {where}: annular ring {ring} mm is below the 2-layer minimum {JLC_MIN_PTH_RING_2L_MM} mm (multilayer minimum {JLC_MIN_PTH_RING_MM} mm… | pass | pass | Board finding: names the hole, its annular ring and both JLC minima. |
| srv-checks_board-c149 | {ref}: pad(s) {names} have an annular ring of {ring} mm, below the board's rule {ring_rule} mm (JLC itself needs {JLC_MIN_PTH_RING_MM} mm);… | pass | pass | Board finding: names the pads, the ring and the board rule and JLC's minimum; says it is the part's own footprint. |
| srv-checks_board-fe1c | {ref}: {len rows} pad pair(s) leave a solder mask dam of only {dam} mm (pad gap {gap} mm minus 2 x the {exp} mm mask expansion), below the … | pass | pass | Board finding: counts pad pairs with a mask dam below the rule, gives the dam and the formula. |
| srv-checks_board-e487 | {ref}: {len rows} silkscreen piece/pad pair(s) of its footprint come closer than the board's Silk To Solder Mask rule {gap_rule} mm to a ma… | pass | pass | Board finding: counts silk/pad pairs closer than the rule and gives the worst case. |
| srv-checks_board-515d | rebuild the project library (the library was built by older converter code, which did not cut the silk back far enough from the pads), or d… | pass | pass | Fix tail: says rebuild the project library or delete those silk lines in the PcbLib footprint. |
| srv-checks_board-27cc | the library was built by the current converter, but the board may still hold old copies of the footprints: update the board's footprints fr… | pass | pass | Fix tail: says update the board's footprints from the library (place again or Design > Update from PCB Libraries). |
| srv-checks_board-45af | update the board's footprints from the library if the board holds old copies (place the parts again, or Design > Update from PCB Libraries)… | pass | pass | Fix tail: same advice when the library state is unknown. |
| srv-checks_board-c7f8 | {ref}: {len rows} silkscreen piece/copper pair(s) of its footprint come closer than the board's Silk To Solder Mask rule {gap_rule} mm to r… | pass | pass | Board finding: counts silk/copper pairs closer than the rule to routed top copper. |
| srv-checks_board-3c6b | {len bad} CPL rotation(s) disagree with the JLC 3D model orientation: {shown}{' ...' if len(bad) > 6 else }. | pass | pass | Board finding: counts CPL rotations that disagree with the JLC 3D model and lists the first 6; count equals the underlying list. |
| srv-checks_coverage-1022 | Requirement '{r['requirement']}': {parts} {'is' if n == 1 else 'are'} in the BOM but on no sheet | pass | pass | Coverage finding: names the requirement and the parts in the BOM but on no sheet; fix is to draw them. |
| srv-checks_coverage-a33a | are | pass | pass | Verb fragment 'are' of 1022. |
| srv-checks_coverage-e08d | is | pass | pass | Verb fragment 'is' of 1022. |
| srv-checks_coverage-ea71 | Requirement says {who} on the {side} edge, no constraint holds it | pass | pass | Coverage finding: says the requirement names an edge that no constraint holds; the Idea page's hold-edge control is the fix. |
| srv-checks_coverage-6c74 | no such finding now: {key} | n/a | n/a | n/a: agent-only or API validation raised in mark; no page control calls it |
| srv-checks_idea-a955 | {who}{m['part']}: requirement "{reqs[0][:110]}" needs USB flashing, but the {row['family']} ROM bootloader has no USB DFU (ROM interfaces: … | pass | pass | Idea check: names the part, quotes the requirement and says the chip's ROM bootloader has no USB DFU; clear conflict statement. |
| srv-checks_idea-6abe | none | pass | pass | Fragment 'none' for 'ROM interfaces: none'. |
| srv-checks_orientation-9d34 | Passive orientation check: not read ({list:res['not_read']}). | pass | pass | states what was not read |
| srv-checks_orientation-6423 | Passive orientation for {nd['ref']}: not determined ({nd['reason']}). | pass | pass | Orientation note: says it could not determine a passive's orientation and why. |
| srv-checks_orientation-66eb | Placement notice for {ref}: rotating from {cur}° to {sug}° shortens ratsnest airlines by {imp_mm} mm ({imp_mil} mil; {outline_note}). Advis… | pass | pass | Placement notice: says rotating from X° to Y° saves N mm of ratsnest and that it is advisory, apply manually in Altium. |
| srv-checks_requirements-14c4 | no hole at ({x}, {y}) | pass | pass | Requirement measure 'no hole at (x, y)': says what is missing and where. |
| srv-checks_requirements-c1fd | no copper inside | pass | pass | Requirement measure 'no copper inside': true state. |
| srv-checks_requirements-3c74 | no copper under a footprint's keep-out (an antenna area) | pass | pass | Requirement need text: says what is required (no copper under an antenna keep-out). |
| srv-checks_schematic-edca | Schematic and board disagree: {what}. | pass | pass | Review finding: says schematic and board disagree and what. |
| srv-checks_schematic-d868 | {ref} is in the design but not on the board: its connections cannot be made. Update the PcbDoc from the schematic. | pass | pass | Review finding: names the part missing on the board and the action 'Update the PcbDoc from the schematic'. |
| srv-checks_schematic-617d | {ref} pin(s) {list:nums} of the design match no pad on the board (different pin numbering?): not compared. | pass | pass | Review note: says which pins match no pad and that they were not compared. |
| srv-checks_schematic-76b9 | Design and board disagree on net '{net}': {list:bits}. The connection is missing on the board. | pass | pass | Review finding: names the net and says the connection is missing on the board. |
| srv-checks_schematic-d99b | Board net '{b}' joins nets the design keeps apart: {list:nets}. | pass | pass | Review finding: names the board net that joins nets the design keeps apart. |
| srv-checks_schematic-3ce2 | Pin {tag} is not connected to anything (no wire, label or port on it). | pass | pass | Review finding: says the pin has no wire, label or port; fix is evident. |
| srv-checks_schematic-08c8 | Net '{net}' has only one connected pin ({tag}). | pass | pass | Review finding: names the net with a single pin. |
| srv-checks_schematic-1781 | {len unannotated} component(s) still have a '?' designator (not annotated); their pins are listed as REF#n-PIN. | pass | pass | Review finding: counts unannotated parts; 'REF#n-PIN' is explained as how their pins are listed. |
| srv-checks_schematic-7c71 | {len open_marked} unused pin(s) on {len refs} component(s) carry a No ERC marker (intentionally unconnected). | pass | pass | Review note: counts unused pins that carry a No ERC marker; says they are intentional. |
| srv-checks_schematic-ad25 | IC {ref} power pin {p_info.number} ('{p_name}') is unconnected. | pass | pass | Review finding: names the IC power pin that is unconnected. |
| srv-checks_schematic-a9c7 | Net label '{text}' on sheet '{o['sheet']}' appears once in the project and joins {'one pin' if pins else 'no p}: it connects nothing by nam… | pass | pass | Review finding: names the net label that connects nothing by name. |
| srv-checks_schematic-0553 | no pin | pass | pass | Fragment 'no pin' of a9c7. |
| srv-checks_schematic-678a | one pin | pass | pass | Fragment 'one pin' of a9c7. |
| srv-checks_schematic-763e | Port '{text}' on sheet '{o['sheet']}' has no port or net label of the same name on another sheet. | pass | pass | Review finding: names the port with no counterpart on another sheet. |
| srv-checks_schematic-3aff | Ground pin {ref}-{num} ('{p_name}') is connected to non-ground net '{assigned_net}'. | pass | pass | Review finding: names a ground pin tied to a non-ground net. |
| srv-checks_schematic-7f2b | Power pin {ref}-{num} ('{p_name}') is connected to ground net '{assigned_net}'. | pass | pass | Review finding: names a power pin tied to ground. |
| srv-checks_schematic-2737 | {len missing} schematic pin(s) have no pad on the board (board not updated from the schematic, or different designators); they were not com… | pass | pass | Review note: counts schematic pins with no pad and says why they were not compared. |
| srv-checks_schematic-a704 | {ref} pin {pin_txt}: {names} on net {net} = {_fmt_cap()}, above the datasheet maximum {_fmt_cap()} ({src}). | pass | pass | Review finding: gives the pin, net, value and the datasheet maximum with its source. |
| srv-checks_schematic-4258 | {ref} pin {group()} ({group()}) is an output on net {net} ({len(netlist[net]) - 1} other pins, no pull resistor), but the datasheet does no… | pass | pass | Review finding: says an output has no pull resistor and the datasheet gives no type; says to verify push-pull vs open-drain. |
| srv-checks_schematic-5c5e | After the swap {name} is {pin} and needs an external capacitor to GND, but {where} and has no dedicated capacitor ({src}). | pass | pass | Swap finding: says the new part needs an external capacitor to GND and has none. |
| srv-checks_schematic-52d4 | {rref} ({parts.get(rref) or {.value}) on net {net} is a pull-up that the new part makes redundant ({src}). | pass | pass | Swap finding: names the pull-up the new part makes redundant. |
| srv-checks_schematic-d01f | Diode {d} across {load} is the wrong way round: it conducts when {q} switches on, shorting '{o}' to '{net}' through it, and gives no path f… | pass | pass | Review finding: says the diode is the wrong way round and why; says which side the cathode goes to. |
| srv-checks_schematic-65e5 | LED {ref} is connected directly between '{a}' and '{k}' with no series resistor: nothing limits its current. Add a resistor in series (unle… | pass | pass | Review finding: says the LED has no series resistor, nothing limits current, and to add one. |
| srv-checks_schematic-bb3e | Polarized capacitor {ref} is reversed: its + pin is on '{p}' and its - pin on '{n}'. The + pin must go to the more positive net. | pass | pass | Review finding: says the polarized capacitor is reversed and which pin goes to the more positive net. |
| srv-checks_silkscreen-9dce | Silkscreen readability checks: not read (no text records available). | fail | pass | 'no text records available' is internal; and there is no next step. |
| srv-checks_silkscreen-9dce-2 | Silkscreen readability checks: not read (no text records available). | fail | pass | 'no text records available' is internal; and there is no next step. |
| srv-checks_silkscreen-7f92 | Silkscreen {who} on {side_name} Overlay: rotation not determined. | pass | pass | Silkscreen note: says rotation could not be determined; informational. |
| srv-checks_silkscreen-7f92-2 | Silkscreen {who} on {side_name} Overlay: rotation not determined. | pass | pass | Same note, second path. |
| srv-checks_silkscreen-2fcb | Silkscreen {who} on {side_name} Overlay is rotated {rot}°, which reads upside down or off-axis (use {readable} on {side_name}). | pass | pass | Silkscreen finding: says the text reads upside down and which rotation is readable. |
| srv-checks_silkscreen-9e3a | Silkscreen {who} on {side_name} Overlay: ink box not determined (missing coordinates or height); overlap and ambiguity checks skipped. | pass | pass | Silkscreen note: says the ink box is unknown so overlap checks were skipped. |
| srv-checks_silkscreen-afcf | Designator {owner.ref} reads as {same.ref}'s label: {same.ref} is closer ({d_same} mm vs {d_own} mm to {owner.ref}). | pass | pass | Silkscreen finding: says which designator reads as another's label with both distances. |
| srv-checks_silkscreen-6996 | Designator {owner.ref} is ambiguous: {same.ref} is about as close ({d_same} mm vs {d_own} mm to {owner.ref}). | pass | pass | Silkscreen finding: says the designator is ambiguous with both distances. |
| srv-checks_silkscreen-b4b1 | Designator {owner.ref} sits {gap} mm away from its part and is closer to {other.ref} ({e_other} mm vs {e_own} mm). | pass | pass | Silkscreen finding: says the designator is far from its part and closer to another. |
| srv-checks_silkscreen-6351 | Silkscreen {who} on {side_name} Overlay sits over {desc} (ink may be clipped by solder mask openings). | pass | pass | Silkscreen finding: says the text sits over a feature where ink may be clipped. |
| srv-constraints-63f9 | {item.kind}: {key} must be a number | fail | pass | Same path: 'mounting_hole: inset_mm must be a number'. |
| srv-constraints-699c | {item.kind}: {key} {v} is outside {lo} to {hi} | fail | pass | Reached by typing a hole size outside the range (Idea > Board constraints, Add 4 mounting holes): shows the internal 'mounting_hole: diameter_mm 0.4 is outside 0.5 to 10'. |
| srv-constraints-cf34 | {item.kind}: {key} must be a part (a reference such as U1, a BOM line, or the part's name) | n/a | n/a | n/a: agent-only or API validation raised in _ref; no page control calls it |
| srv-constraints-9fdf | {what} must be numbers | n/a | n/a | n/a: agent-only or API validation raised in _coord; no page control calls it |
| srv-constraints-9fdf-2 | {what} must be numbers | n/a | n/a | n/a: agent-only or API validation raised in _coord; no page control calls it |
| srv-constraints-8196 | {what} must be finite numbers within 100 m | n/a | n/a | n/a: agent-only or API validation raised in _coord; no page control calls it |
| srv-constraints-c9de | constraint is malformed ({type(exc).__name__}: {exc}) | n/a | n/a | n/a: agent-only or API validation raised in validate_item; no page control calls it |
| srv-constraints-74f3 | a constraint is an object | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-474f | constraint kind must be one of {list:KINDS} | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-af58 | mounting_hole: points_mm is a list of [x, y] (at most 12) | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-9650 | mounting_hole: corners are BL, BR, TL, TR | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-f12d | keep_apart: a and b are the same part | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-75f8 | keepout: rect_mm is [x0, y0, x1, y1] | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-0c68 | keepout: rect_mm must be at least 0.5 mm in each direction (x0 < x1, y0 < y1) | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-dcbe | keepout: give rect_mm [x0, y0, x1, y1] or edge (left\|right\|top\|bottom) with depth_mm | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-e3a7 | attr: attr must be one of {list:ATTRS} | n/a | n/a | n/a: agent-only or API validation raised in _validate_item; no page control calls it |
| srv-constraints-8275 | constraints is {"version": 1, "items": [...]} | n/a | n/a | n/a: agent-only or API validation raised in validate; no page control calls it |
| srv-constraints-4373 | at most 60 constraints | n/a | n/a | n/a: agent-only or API validation raised in validate; no page control calls it |
| srv-constraints-1a1b | . Candidates: {names} | pass | pass | Fragment '. Candidates: …' of 31ab. |
| srv-constraints-31ab | Constraint "{describe()}": {why}{f'. Candidates: {names}' if } | pass | pass | Idea constraint toast: names the constraint and why it cannot be resolved, with candidate part names to choose. |
| srv-constraints-419c | {ref} is not a part of the BOM | n/a | n/a | n/a: agent-only or API validation raised in _known; no page control calls it |
| srv-constraints-39ae | the two parts of a distance cannot be the same part | n/a | n/a | n/a: agent-only or API validation raised in bind_one > change; no page control calls it |
| srv-constraints-e176 | no constraint {cid} | n/a | n/a | n/a: agent-only or API validation raised in bind_one; no page control calls it |
| srv-constraints-5136 | side must be left, right, top or bottom | n/a | n/a | n/a: agent-only or API validation raised in hold_edge; no page control calls it |
| srv-constraints-53c2 | no copper in the keep-out | n/a | n/a | n/a: agent-only or API validation raised in describe; no page control calls it |
| srv-constraints-cef0 | none measured: say planned, never is | n/a | n/a | n/a: agent-only or API validation raised in _summary; no page control calls it |
| srv-constraints-acf2 | changed | n/a | n/a | n/a: agent-only or API validation raised in _keep_failing; no page control calls it |
| srv-constraints-7485 | removed | n/a | n/a | n/a: agent-only or API validation raised in _keep_failing; no page control calls it |
| srv-constraints-99a7 | requirement {item_id} is failing its check on the board, so it is not {'removed' if op == 'remove' }: fix the board instead. Only the stude… | n/a | n/a | n/a: agent-only or API validation raised in _keep_failing; no page control calls it |
| srv-constraints-52d8 | change | n/a | n/a | n/a: agent-only or API validation raised in _keep_failing; no page control calls it |
| srv-constraints-4ac3 | remove | n/a | n/a | n/a: agent-only or API validation raised in _keep_failing; no page control calls it |
| srv-constraints-986e | idea.constrain needs op (add, update or remove) and item {kind, ...} | n/a | n/a | n/a: agent-only or API validation raised in _idea_constrain; no page control calls it |
| srv-constraints-5526 | no constraint {item.id} | n/a | n/a | n/a: agent-only or API validation raised in _idea_constrain; no page control calls it |
| srv-constraints-5526-2 | no constraint {item.id} | n/a | n/a | n/a: agent-only or API validation raised in _idea_constrain; no page control calls it |
| srv-constraints-5dba | items must be a list | n/a | n/a | n/a: agent-only or API validation raised in _post; no page control calls it |
| srv-dfm-0b8a | pdf_input must be a path or bytes | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/dfm.py; nothing on a page calls it |
| srv-dfm-3c91 | Invalid report kind: '{kind}'. Expected 'pcb', 'smt', 'both' or 'auto' | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/dfm.py; nothing on a page calls it |
| srv-dfm-abcd | No embedded images found in PDF '{name}' | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/dfm.py; nothing on a page calls it |
| srv-dfm-cae5 | no such finding | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/dfm.py; nothing on a page calls it |
| srv-dfm-d7f5 | the agent proposed no verdict for this finding | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/dfm.py; nothing on a page calls it |
| srv-dfm-7245 | Check report '{stem}' not found in project '{project}' | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/dfm.py; nothing on a page calls it |
| srv-dfm-1765 | every row needs a check name | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/dfm.py; nothing on a page calls it |
| srv-doctor-6468 | the app is running a step in Altium now (or one stopped in the last 30 minutes); try again when it is done | pass | pass | says why and when to try again |
| srv-doctor-9fa6 | no .venv in the install folder | fail | fail | 'no .venv in the install folder' names a folder and gives no fix (shown on Settings > Setup). |
| srv-doctor-e17d | could not ask Claude Code: {str(out)[:120]} | pass | fail | Quotes the engine's raw output and gives no next step. |
| srv-doctor-1abc | no answer | pass | pass | Settings > Setup check detail 'no answer': says the engine did not answer; the check row has the Run checks button. |
| srv-doctor-2699 | cannot write in {home}: {exc}. Do not install under Program Files; use a folder in your user profile. | pass | pass | says what to do (use a folder in your user profile) |
| srv-erc_results-91f4 | no readable report | pass | fail | 'no readable report' with no next step. |
| srv-gateway___init__-8720 | no engine called '{self.id}'. Known: {list:REGISTRY} | pass | pass | Config error: names the unknown engine and lists the known ones (Settings > Engine select). |
| srv-gateway_antigravity-c738 | no result event in agy output | fail | fail | 'no result event in agy output' is engine internals and has no action. |
| srv-gateway_antigravity-e542-2 | `{cmd}` is not on PATH | fail | pass | Same sentence for the second engine. |
| srv-gateway_antigravity-7093 | no output for {idle}s | pass | fail | 'no output for {idle}s' names no action. |
| srv-gateway_antigravity-ab1b | exit {rc}: {problem} | fail | fail | 'exit {rc}: {problem}' is a process exit code. |
| srv-gateway_claude_code-ad62-2 | `{cmd}` is not on PATH | fail | pass | Capture demo-chat-engine-missing: banner reads '(`no-such-engine` is not on PATH)': backticks show raw and 'PATH' is jargon. |
| srv-gateway_claude_code-8f6f | no output for {idle}s | pass | fail | Same. |
| srv-gateway_events-5518 | could not check | pass | pass | Fragment in a skipped-check note: 'could not check'; the sentence around it names the subject. |
| srv-gateway_events-e7f4 | no schematic yet | pass | pass | Fragment 'no schematic yet' as the reason a check was skipped. |
| srv-gateway_external-c3a0 | Nothing is generated here. Something outside the server writes to the project folder. | pass | pass | Doc text of the external engine (shown only on the engine page): says nothing is generated here and why. |
| srv-idea_conflicts-cfa0 | no crystal is allowed, but a USB device needs an accurate clock (a crystal, or an internal 48 MHz oscillator with clock recovery) | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/idea_conflicts.py; nothing on a page calls it |
| srv-idea_stale-e0b1 | no longer in the BOM | pass | pass | Idea mark 'no longer in the BOM' for a requirement's part; true and shown next to the item. |
| srv-ipc_standards-afc4 | location must be one of {list:d['locations']} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/ipc_standards.py; nothing on a page calls it |
| srv-ipc_standards-e2be | voltage must be above 0 and up to {d['max_volts']} V | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/ipc_standards.py; nothing on a page calls it |
| srv-ipc_standards-49f7 | Enter the peak voltage between the conductors, in volts | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/ipc_standards.py; nothing on a page calls it |
| srv-ipc_standards-6c63 | class must be one of {list:d['annular_ring']['clas} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/ipc_standards.py; nothing on a page calls it |
| srv-ipc_standards-96a0 | unknown standard '{standard}' | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/ipc_standards.py; nothing on a page calls it |
| srv-jlc-9ca3 | HTTP {e.code}: {e.reason} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc.py; nothing on a page calls it |
| srv-jlc-6709 | Network error: {e.reason} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc.py; nothing on a page calls it |
| srv-jlc-c3b1 | Request failed: {e} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc.py; nothing on a page calls it |
| srv-jlc-c06a | Transport failed: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc.py; nothing on a page calls it |
| srv-jlc-cfb4 | Invalid JSON from transport: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc.py; nothing on a page calls it |
| srv-jlc-fbe3 | Transport did not return a dict response | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc.py; nothing on a page calls it |
| srv-jlc-128a | JLC error response: {raw.get('message') or raw.ge} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc.py; nothing on a page calls it |
| srv-jlc_live-0c5d | CDP websocket refused: {buf[:80]} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-c3ea | CDP socket closed | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-b0bf | headless Edge did not start (is the profile in use?) | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-b415 | no file input on the page | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-3caf | PDF export icon not found in the demo viewer | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-df8b | no PDF downloaded | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-9b84 | no analysisGerber result within 180 s | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-dfe7 | no JLCDFM check | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_live-8393 | no rule | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_live.py; nothing on a page calls it |
| srv-jlc_preset-3c47 | No via in an SMD pad. JLC makes via-in-pad only as epoxy- or copper-filled and plated-over vias, which cost extra on boards under 6 layers … | pass | pass | Rule description: says no via in an SMD pad and that JLC makes via-in-pad only filled and plated over, at extra cost under 6 layers. |
| srv-jlc_testboard-3d78 | unsupported FS {body} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-57d2 | unsupported aperture {body} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-d741 | D{cur} used before it is defined | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-73e0 | unsupported Gerber statement {s} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-c723 | coordinates before FS/MO | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-a948 | draw without an aperture | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-b79c | no M02 at the end | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-00f4 | no M48 header | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-1e46 | unexpected header line {l} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-1b8d | T{cur} not in the tool list | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-6c62 | unsupported drill statement {l} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-bbcb | hit before units, zero mode, format or tool | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_testboard-3ba7 | no M30 at the end | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/jlc_testboard.py; nothing on a page calls it |
| srv-jlc_upload-2fe4 | No Altium outputs folder to read. Link the Altium project in Settings, then run the OutJob (Generate content) in Altium. | pass | pass | names both steps and their places |
| srv-jlc_upload-34ca | No Gerber files (.GTL .GBL .GTS ...) under {names}. Run the OutJob in Altium (Generate content), then try again. | pass | pass | names the next step |
| srv-jlc_upload-8db1 | the PcbDoc could not be read | pass | pass | Order note fact: says the PcbDoc could not be read so facts are missing. |
| srv-jlc_upload-4d8f | kind must be one of {list:dfm.KINDS} | n/a | n/a | API only: the pickup buttons send a fixed kind. |
| srv-jlc_upload-7fd1 | name must be the file name of a JLCDFM report in the Downloads folder | n/a | n/a | API only: the pickup list sends file names from the Downloads listing. |
| srv-jlc_upload-f809 | could not list {folder}: {exc} | fail | fail | 'could not list {folder}: {exc}' (JLC downloads list) shows a raw error and no action. |
| srv-jlc_upload-e890 | could not be read: {exc} | pass | fail | Pickup list reason 'could not be read: {exc}' shows a raw error and no action. |
| srv-jlc_upload-a63d | could not be read as a JLCDFM report: {exc} | pass | fail | Pickup list reason 'could not be read as a JLCDFM report: {exc}' shows a raw error and no action. |
| srv-lineage-c91c | no record of how it was made: export it again from here | pass | pass | names the action (export it again from here) |
| srv-mcpcheck_hierarchy_check-c04e | no type | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/hierarchy_check.py; nothing on a page calls it |
| srv-mcpcheck_netlist_diff-e2cd | the snapshot {path.name} is not valid JSON; delete it or save a new one | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/netlist_diff.py; nothing on a page calls it |
| srv-mcpcheck_netlist_diff-c9f4 | the snapshot {path.name} is malformed (its pins are not a {pin: net} object); delete it or save a new one | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/netlist_diff.py; nothing on a page calls it |
| srv-mcpcheck_netlist_diff-52f0 | the snapshot {path.name} is malformed (its project_path is not a string) | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/netlist_diff.py; nothing on a page calls it |
| srv-mcpcheck_netlist_diff-15ff | another project | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/netlist_diff.py; nothing on a page calls it |
| srv-mcpcheck_netlist_diff-2094 | the snapshot {path.name} was saved for {data.get('project_path') or }, not {project_path} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/netlist_diff.py; nothing on a page calls it |
| srv-mcpcheck_runner-d9d6 | {file_label}: not read ({why}) | pass | pass | Schematic check note: says which file was not read and why. |
| srv-mcpcheck_runner-c9e8 | Netlist diff: {len items} pin(s) changed net since previous draw ({sample}{more}). | pass | pass | Netlist-diff finding: counts pins that changed net since the previous draw with a sample; informational. |
| srv-mcpcheck_runner-ca08 | Netlist diff: {len items} net(s) added ({list:items[:8]}{f' +{len(items) - 8} more' i}). | pass | pass | Netlist-diff finding: counts nets added and lists the first 8. |
| srv-mcpcheck_runner-872d | Netlist diff: {len items} net(s) removed ({list:items[:8]}{f' +{len(items) - 8} more' i}). | pass | pass | Netlist-diff finding: counts nets removed and lists the first 8. |
| srv-mcpcheck_runner-34c4 | Netlist diff: {len items} net(s) renamed ({sample}{more}). | pass | pass | Netlist-diff finding: counts renamed nets. |
| srv-mcpcheck_runner-e77e | Netlist diff: {len items} new single-pin net(s) ({list:items[:8]}{f' +{len(items) - 8} more' i}). | pass | pass | Netlist-diff finding: counts new single-pin nets and lists the first 8. |
| srv-mcpcheck_runner-2cdb | Netlist diff: {list:bits} since previous draw. | pass | pass | Netlist-diff summary line. |
| srv-mcpcheck_schdoc_reader-7d21 | truncated record at offset {off}: declared {length} bytes, only {len(blob) - off - 4} remaining | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/schdoc_reader.py; nothing on a page calls it |
| srv-mcpcheck_schdoc_reader-3f84 | empty FileHeader stream | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/schdoc_reader.py; nothing on a page calls it |
| srv-mcpcheck_schdoc_reader-f064 | corrupt FileHeader stream: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/schdoc_reader.py; nothing on a page calls it |
| srv-mcpcheck_schdoc_reader-7824 | empty or unreadable FileHeader stream | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/schdoc_reader.py; nothing on a page calls it |
| srv-mcpcheck_schdoc_reader-d480 | corrupt Additional stream: {exc} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/mcpcheck/schdoc_reader.py; nothing on a page calls it |
| srv-model-473c | stale check failed: {exc} | fail | fail | 'stale check failed: {exc}' uses an internal term and a raw exception. |
| srv-model-a9fd | conflict check failed: {exc} | fail | fail | 'conflict check failed: {exc}' same. |
| srv-model_preview-3cea | The symbol could not be read. Build the library again. | pass | pass | says what to do (Build the library) |
| srv-model_preview-962f | There is no symbol to draw yet. Build the library. | pass | pass | says what to do |
| srv-model_preview-a4cf | The footprint has no pads to draw. | pass | pass | Preview toast: says the footprint has no pads to draw. |
| srv-model_preview-96fa | The footprint could not be read. Build the library again. | pass | pass | says what to do |
| srv-model_preview-0fbf | There is no footprint to draw yet. Build the library. | pass | pass | says what to do |
| srv-model_preview-ef4e | Unknown model format. | n/a | n/a | API only: the page requests fixed model formats. |
| srv-model_preview-91f3 | This part has no 3D model file of that kind. | pass | pass | Preview toast: says the part has no 3D model of that kind. |
| srv-model_preview-0a76 | The 3D model file is too large to preview. | pass | pass | Preview toast: says the 3D file is too large to preview. |
| srv-model_preview-2fa8 | This line is not in the library yet. Build the library. | pass | pass | says what to do |
| srv-model_preview-3942 | Unknown preview kind. | n/a | n/a | API only: the page requests fixed preview kinds. |
| srv-order_note-bd23 | no readable top copper Gerber (GTL), so the Gerber origin cannot be matched to the PcbDoc | pass | pass | Order-note file text (not on a page, in the exported note): says the Gerber origin cannot be matched because no top copper Gerber was readable. |
| srv-order_note-4b0a | only {hit} of {n} via centres meet a top copper pad, so the Gerber origin is not proven to match the PcbDoc | pass | pass | Order-note file text: says only N of M via centres meet a pad, so the origin is not proven. |
| srv-order_note-7788 | no linked PcbDoc: layer count and via mask state not read | pass | pass | plain; shows in the order note |
| srv-order_note-e660 | no Gerber set to read the via mask from: {exc} | pass | pass | Order-note file text: says no Gerber set was available to read the via mask from. |
| srv-order_note-95ca | no reason recorded | pass | pass | Order-note file text: 'no reason recorded' for an accepted item; true. |
| srv-order_options-a94b | assembly must be true or false | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/order_options.py; nothing on a page calls it |
| srv-order_options-bfc9 | the number of boards must be a whole number | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/order_options.py; nothing on a page calls it |
| srv-order_options-7e77 | the number of boards must be from 1 to {MAX_BOARDS} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/order_options.py; nothing on a page calls it |
| srv-outjob-2303 | {list:layers} is in AddToAllPlots, so it is plotted into every Gerber layer (copper, mask, silk, paste).{extra} Keep outline layers only in… | pass | pass | OutJob finding: says which layers are in AddToAllPlots and plotted into every Gerber, and to keep outline layers in their own plot. |
| srv-partlib-35e8 | could not run easyeda2kicad: {e} | fail | fail | Names an internal tool and shows its exception; no action. |
| srv-partlib-7be1 | no footprint in the download | pass | fail | Says the download has no footprint but not what to do. |
| srv-partlib-552b | it has {len infos} files (more than {ZIP_MAX_MEMBERS}) | n/a | n/a | n/a: agent-only or API validation raised in safe_extract; no page control calls it |
| srv-partlib-2c19 | it unpacks to more than {ZIP_MAX_BYTES // 2 ** 20} MB | n/a | n/a | n/a: agent-only or API validation raised in safe_extract; no page control calls it |
| srv-partlib-61bf | member '{i.filename}' points outside the folder | n/a | n/a | n/a: agent-only or API validation raised in safe_extract; no page control calls it |
| srv-partlib-61bf-2 | member '{i.filename}' points outside the folder | n/a | n/a | n/a: agent-only or API validation raised in safe_extract; no page control calls it |
| srv-partlib-2c19-2 | it unpacks to more than {ZIP_MAX_BYTES // 2 ** 20} MB | n/a | n/a | n/a: agent-only or API validation raised in safe_extract; no page control calls it |
| srv-partlib-fe8c | it is not a readable zip ({exc}) | n/a | n/a | n/a: agent-only or API validation raised in safe_extract; no page control calls it |
| srv-partlib-1e88 | no netlist pins found for {ref} and the shape is not a standard one; the pin list is needed, or {vendor_hint()} | pass | pass | Library issue: says no netlist pins were found for the part and the pin list is needed (hint follows). |
| srv-partlib-5c48 | no 3D model for footprint {name} | pass | pass | Library issue: says no 3D model exists for the footprint. |
| srv-partlib_convert-9e88 | file too large | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/partlib_convert.py; nothing on a page calls it |
| srv-partlib_convert-f521 | unbalanced parentheses | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/partlib_convert.py; nothing on a page calls it |
| srv-partlib_convert-f521-2 | unbalanced parentheses | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/partlib_convert.py; nothing on a page calls it |
| srv-partlib_generate-fefd | mounting hole diameter {dia} mm is outside 0.5 to 10 mm | pass | pass | Idea/library toast: gives the hole diameter given and the allowed 0.5 to 10 mm. |
| srv-partlib_generate-d7db | a keep-out needs a positive width and height | pass | pass | Keep-out constraint error: says width and height must be positive. |
| srv-partlib_kicad-35f0 | file too large | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/partlib_kicad.py; nothing on a page calls it |
| srv-partlib_land-7a80 | placement | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/partlib_land.py; nothing on a page calls it |
| srv-partlib_land-c820 | edge sense | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/partlib_land.py; nothing on a page calls it |
| srv-partlib_land-8c79 | no 3D model | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/partlib_land.py; nothing on a page calls it |
| srv-partlib_mech-7b02 | radio module, but no side of its outline is free of pads by 2 mm or more: the antenna side is not known | pass | pass | Part note: says no outline side is free of pads by 2 mm so the antenna side is unknown. |
| srv-pin_model-4027 | no library model built for this part yet | pass | pass | Pins status: says no library model is built for the part yet; the stages text gives Build library. |
| srv-pin_model-7943 | the sheet's pin numbers and names match the library model of this LCSC part; it is not a datasheet reading | pass | pass | Pins note: says sheet pins match the library model of the LCSC part and that this is not a datasheet reading; says what it is not. |
| srv-pintable-520f | no pin table of the datasheet lists this part's pins (the best names {best} of its {len pins}): a pin diagram, a function table or a partia… | pass | pass | Pins issue: says no pin table lists this part's pins and which sources are not compared. |
| srv-pintable-6db2 | no pin table found in the datasheet text (a pin diagram or prose alone is not compared) | pass | pass | Pins issue: says no pin table found in the datasheet text. |
| srv-project-5219 | project.json is not an object | fail | fail | 'project.json is not an object' uses a file name and JSON jargon; no action. |
| srv-project-f0d4 | project.json is not valid JSON | fail | fail | 'project.json is not valid JSON' same problem. |
| srv-project-7446 | Nothing was deleted: the damaged file is kept as {kept[-1].name} in the project folder. Set them again in Settings or restore them from tha… | pass | pass | says what was kept and what to do |
| srv-role_refs-531e | No card: {line}: the {'role' if implied_count(role} says {n} parts but the card carries {have} ref(s) ({', '.join(map(str, refs or [}). Sen… | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/role_refs.py; nothing on a page calls it |
| srv-route_outcome-350c | Cause: {cause}. | pass | pass | Route outcome fragment 'Cause: {cause}.'; quality depends on the cause text (see the failed 'no way' rows). |
| srv-route_outcome-3417 | {title}. {restored}{f' Cause: {cause}.' if cause} | pass | pass | Route outcome: title + restore result + cause; says the board was restored. |
| srv-rule_kinds-c583 | {field['label']}: '{text}' is not a length (use 6mil, 0.15mm or a number in mil) | pass | pass | gives the accepted forms (6mil, 0.15mm) |
| srv-rule_kinds-8ec4 | {field['label']}: {mil_text()} is outside {mil_text()} to {mil_text()} | pass | pass | gives the range |
| srv-rule_kinds-be6a | {what} must be text | n/a | n/a | n/a: agent-only or API validation raised in _check_text; no page control calls it |
| srv-rule_kinds-7cf3 | {what} has a character Altium rule files cannot hold (\|, control characters) or is too long | pass | pass | Rules form: says the name has a character Altium rule files cannot hold, lists '\|' and control characters. |
| srv-rule_kinds-699a | {what} may only use Latin-1 characters (the .RUL format) | fail | pass | 'Latin-1 characters (the .RUL format)' is jargon for the user typing a rule name. |
| srv-rule_kinds-d0d8 | Scope: unbalanced brackets or quotes, e.g. InNetClass('HV') | pass | pass | gives an example |
| srv-rule_kinds-5fe5 | rule must be an object | n/a | n/a | n/a: agent-only or API validation raised in validate_rule; no page control calls it |
| srv-rule_kinds-dee7 | Name: 1 to 60 letters, digits, space, _ . - ( ), starting with a letter or digit | pass | pass | states the allowed name |
| srv-rule_kinds-8b99 | Kind '{kind}' is not supported; choose one of: {list:KINDS} | n/a | n/a | n/a: agent-only or API validation raised in validate_rule; no page control calls it |
| srv-rule_kinds-1ab5 | {spec['label']} needs {len numeric} values: {list:(f['label'] for f in nu} | n/a | n/a | n/a: agent-only or API validation raised in validate_rule; no page control calls it |
| srv-rule_kinds-79d8 | {f['label']}: a value is required | n/a | n/a | n/a: agent-only or API validation raised in validate_rule; no page control calls it |
| srv-rule_kinds-e71e | {f['label']}: choose {list:f['choices']} | n/a | n/a | n/a: agent-only or API validation raised in validate_rule; no page control calls it |
| srv-rule_kinds-1fc8 | {names[lo]} must not be larger than {names[hi]} | pass | pass | says which value is wrong |
| srv-rule_kinds-a074 | Diameter must be larger than the hole | pass | pass | plain |
| srv-rules-87f6 | no preset maximum to compare with | pass | pass | Rules judge fragment 'no preset maximum to compare with': true. |
| srv-rules-0243 | board value could not be read as a length | pass | pass | Rules judge note: says the board value could not be read as a length. |
| srv-rules-a883 | no rule on the board; actual minimum ring {_fmt()} mm ({_ring_where()}; {counts}){pv}{fv}: {note} | pass | pass | Rules row detail: says no rule on the board and gives the measured minimum ring with counts. |
| srv-runlog-98d1 | no project folder named {project} | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/runlog.py; nothing on a page calls it |
| srv-runtime_pack-d9ff | engine home {dest} is inside the repo {repo}; the engine would load developer files. Set agent.engine_home to a folder outside it. | fail | pass | Shows a config key 'agent.engine_home' and a path, and tells the user to edit config. |
| srv-runtime_pack-2c58 | engine home {dest} is inside the git work tree {root}; the engine would load that repo's instructions and skills. Set agent.engine_home to … | fail | pass | 'git work tree' and a config key in the main sentence. |
| srv-runtime_pack-08fc | {SOURCE / 'AGENTS.md'} is missing | fail | fail | Names an internal file (AGENTS.md) by path and gives no action. |
| srv-schematic_review-407d | no cited requirement for this part (not in the family table) and its datasheet text is not available | pass | pass | Review note: says no cited requirement exists for the part and its datasheet text is unavailable. |
| srv-schematic_review-397d | no cited requirement for this part (not in the family table) and the power-supply section of its datasheet text states no capacitor value f… | pass | pass | Review note: same, power-supply section lacks a capacitor value. |
| srv-skills_export_cpl-7506 | no PcbDoc linked: positions are a stub from the BOM | pass | pass | Lineage note: says no PcbDoc linked, positions are a stub from the BOM. |
| srv-skills_export_cpl-1098 | No placed PcbDoc is linked, so every position in the CPL is 0.0000mm: it is a stub from the BOM and must not be sent to JLC. Place the part… | pass | pass | says why the CPL must not be sent and what to do |
| srv-skills_lint-8181 | no YAML frontmatter (--- name/description ---) at the top | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/skills/lint.py; nothing on a page calls it |
| srv-skills_lint-c45c | no skills routing table under '# SKILLS' | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/skills/lint.py; nothing on a page calls it |
| srv-skills_lint-760f | no skill named '{only}' (folders: {', '.join(folders) or 'none'}) | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/skills/lint.py; nothing on a page calls it |
| srv-skills_render_sheet-5168 | No ERC | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/skills/render_sheet.py; nothing on a page calls it |
| srv-skills_verify_part-9bce | no pins of this part on a sheet to check | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/skills/verify_part.py; nothing on a page calls it |
| srv-skills_verify_part-6c85 | no datasheet stored for this part | n/a | n/a | n/a: internal reader/parser/tool or command-line path in scripts/skills/verify_part.py; nothing on a page calls it |
| srv-sources-6079 | {url}: HTTP {exc.code} {exc.reason} | pass | pass | not shown as written: the page shows the limit text (pages.js:645) |
| srv-sources-162b | {url}: the server returned {what}, not a PDF. Download it by hand in a browser and add it from the Sources tab (Upload file). | pass | pass | names the next step and the exact button 'Upload file' (pages.js:183) |
| srv-sources-6749 | {name} is already in {where} as a different file (url {old.get('url') or 'unknown'}, sha256 {have[:12]}...). Not replacing it: something ma… | fail | pass | Shows a url and a sha256 prefix in the main sentence. |
| srv-sources-d883 | unknown | pass | pass | Fragment 'unknown' for an absent url inside 6749 (failed). |
| srv-sources-ef6e | {name} is a PDF: its text is in the .md files beside it | n/a | n/a | Agent read error: tells the agent the PDF's text is in the .md files beside it; reaches the page only via the agent. |
| srv-sources-72b8 | {name} is not in the cache | n/a | n/a | Agent read error: file not in the cache; agent-only. |
| srv-sources-ca6d | no text could be extracted (a scan or an image-only file) | pass | pass | Sources page quality note: says no text could be extracted (scan or image-only). |
| srv-sources-40c5 | no text to read (about {cpp} characters a page): check by eye | pass | pass | Sources page quality note: says no text to read and 'check by eye'; names the action. |
| srv-sources-bca6 | {sys.argv[3]} is not in project {sys.argv[2]}'s sources nor the shared library (sources.py list {sys.argv[2]}) | n/a | n/a | Command line only (sources.py list): not reachable from the page. |
| srv-stack_check-8b2c | the stack could not be read: {exc} | fail | fail | 'the stack could not be read: {exc}' (Layout/Outputs stack note) shows a raw error and no action. |
| srv-stack_check-ee1a | the board could not be read: {exc} | fail | fail | 'the board could not be read: {exc}' same. |
| srv-tool_guard-b4e5 | git status failed | n/a | n/a | Command-line/guard internal (RuntimeError in git status); not shown on a page. |
| srv-tool_guard-f287 | Nothing is waiting to be restored. | pass | pass | plain; nothing to do |
| srv-tool_guard-6bfc | not a file of the tool | fail | fail | 'not a file of the tool' is vague; no action. |
| srv-tool_guard-6bd6 | git could not put it back (is it open in another program?) | pass | pass | Restore-system-files note: says git could not put it back and to check whether another program has it open. |
| srv-tool_guard-1691 | No system file was restored. | pass | pass | plain; nothing to do |
| srv-update-2796 | Could not reach GitHub: {((f.stderr or '').strip().sp} | pass | fail | Appends raw stderr and no action. |
| srv-update-aa0b | pip install failed: {((p.stderr or p.stdout).stri} | fail | fail | 'pip install failed: {stderr}' quotes tool output and gives no action. |
