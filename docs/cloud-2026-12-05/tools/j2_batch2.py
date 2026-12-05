"""J2 batch 2 generator ('other' server files) -> reports/j-srv-other.md. Verdicts are the judge's (hand written below)."""
import re, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from j2_common import *
OUT = ROOT / "docs/cloud-2026-12-05/reports"
core = {"serve","store","stages","ledger","limits","turn_truth","readiness","turn_effects","pin_decisions"}
sel = []
for r in ROWS.values():
    f = r[1].split(":")[0]
    if not f.startswith("scripts/"): continue
    if f.count("/") == 1 and f.split("/")[1][:-3] in core: continue
    kind, trig = r[2], r[3]
    if re.search(r"SystemExit|main\(\)|ap\.add_arg|argparse", trig): continue
    if kind in ("error", "toast", "empty state") or re.search(r"reply field '(error|message|note|why|detail|hint|reason)'", trig):
        sel.append(r)
def P(rid): return "srv-" + rid
F = []  # (id, crit, reason, proposed, oracle keys)
def add(i, c, why, prop, keys=()): F.append((P(i), c, why, prop, list(keys)))
# ---- Altium bridge (reached by the step buttons and the agent; the page shows it as the step note, a toast and Details)
add("altium_bridge-c859", "T2", "Capture settings-create-altium-project-clicked: 'The Altium step did not run: The Altium bridge works on Windows with Altium Designer installed; this computer is not Windows.' says why but not what to do next.", "This step needs Altium Designer on Windows. Open this project on a Windows computer that has Altium, or do this step by hand in Altium.", ["this computer is not Windows", "Altium bridge works on Windows"])
add("altium_bridge-6930", "T1, T2", "'bridge script missing: {f}' names an internal file and gives no action.", "The Altium helper script is missing from this install. Update the app (Settings > Update), or reinstall.", [])
add("altium_bridge-51cd", "T1", "Capture-type toast uses textContent, so the ** around 'Another advisor program is still using Altium' show literally; 'advisor program' is not a thing the page names.", "Another step of this app is still using Altium, so nothing was sent. Wait for it to finish (or press Stop), then run the step again.", [])
add("altium_bridge-b38a", "T1", "'I released the script executor and closed dialogs once' uses Altium-scripting internals.", "Altium did not start the step (a dialog box or a script error was in the way). I closed the dialogs and tried once more; look at Altium for an open message box.", [])
add("altium_bridge-a1b0", "T1", "'I released the script executor' and a raw last_line from the script log.", "Altium stopped in the middle of the step, after: {step in words}. Check the file in Altium before you try again.", [])
add("altium_bridge-a48f", "T1, T2", "Quotes raw error lines from the script log ('e[4:]', 'last step: …') and gives no action.", "Altium refused a step: {reason in words}. Check the file in Altium, then try again.", [])
add("altium_bridge-5a31", "T2", "Ends with a raw log line and no action.", "Altium ended the step without finishing it, after: {step in words}. Look at the file in Altium before you try again.", [])
add("altium_bridge-be6c", "T2", "'Create one first' names no button.", "No Altium project is linked to this project yet. In Settings, press Create an Altium project (or Link a project).", ["Create an Altium project"])
add("altium_bridge-b8f0", "T1, T2", "'plain-ASCII renaming' is an internal step and the raw exception follows; no action.", "Two nets would get the same name once accents and symbols are removed ({names}). Rename one of them on the Idea or BOM page, then draw again.", [])
add("altium_bridge-10e9", "T2", "Says the sheet could not be saved from here but not what to do.", "A sheet is open in Altium with unsaved changes. Save it in Altium (Ctrl+S on the sheet tab), then run the step again.", [])
add("altium_bridge-f65e", "T2", "'Altium did not report the state of the board.' has no next step (3 copies).", "Altium did not answer about the board. Check that no dialog box is open in Altium, then try again.", [])
add("altium_bridge-31bc", "T2", "Same text, no next step.", "Altium did not answer about the board. Check that no dialog box is open in Altium, then try again.", [])
add("altium_bridge-ebd7", "T1", "The page's own clean-up turns the path into 'the file' (core.js FAIL_FRAGMENTS): the toast reads 'The earlier file is in the file.'", "The board file as it was before is saved in the backup folder (.advisor-backup next to the project).", [])
add("altium_bridge-1511", "T1", "Same: the toast reads 'The backup is in the file.'", "The backup is in the .advisor-backup folder next to the project.", [])
add("altium_bridge-26c7", "T2", "'Altium did not write the design rule check report.' has no next step.", "Altium did not write the board check report. Press Check board again; if it repeats, look for a dialog box in Altium.", ["Check board"])
add("altium_bridge-b921", "T2", "States the report is missing but not what to do.", "Altium ran the electrical rules check but wrote no report, so nothing is counted as checked. Press Check in Altium again.", ["Check in Altium"])
add("altium_bridge-c5e6", "T2", "Same.", "Altium wrote the report but it could not be read, so nothing is counted as checked. Press Check in Altium again.", [])
add("altium_bridge-459c", "T1, T2", "'(add-pcb)' is an internal action id; the message names no page action.", "The linked Altium project has no PcbDoc yet. Press Place parts on the Layout page; that adds one.", [])
add("altium_bridge-c9c7", "T1", "'plain-ASCII name' is an internal step.", "Two rules would get the same name once accents and symbols are removed ({names}). Rename one of the rules.", [])
add("altium_bridge-e80e", "T2", "Says the OutJob has no output to run but not what to do.", "The project's OutJob has nothing to run. Press Generate OutJob on the Outputs page to add it again.", ["Generate OutJob"])
add("altium_bridge-58f5", "T2", "Raw exception and no next step.", "Could not tell whether Altium has unsaved changes. Save everything in Altium, then try again.", [])
add("altium_bridge-ff97", "T1, T2", "The brackets carry an internal stack-up error (e.g. 'Board6/Data is not one plain text record', pcbdoc.py) and there is no action.", "The {n}-layer stack could not be set in Altium. The board file was put back as it was. Set the layer stack in Altium (Design > Layer Stack Manager).", [])
add("altium_bridge-51c9", "T1", "'the file has {got} copper layers' mixes layer counts without saying which is wanted.", "The {n}-layer stack was not saved: the board file still has {got} copper layers. The board file was put back as it was.", [])
add("altium_route-74a7", "T1, T2", "'no way' used as a failure reason in the route outcome 'Cause:' line says nothing a user can act on.", "no free path between these pads without crossing other tracks; move a part or allow another layer", [])
add("altium_route-e31f", "T1", "'no path' as a reason is the same shorthand.", "no free path between these pads", [])
add("altium_route-e8a0", "T1", "'no net was closed in the last N steps of the search' is router internals.", "the router stopped because it was no longer finishing any net", [])
add("altium_netcurrent-894b", "T1", "'no room' as a reason does not say for what.", "no room for the wider track this current needs", [])
add("altium_pair-ab6b", "T1", "'no way' as a reason.", "no free path for this pair", [])
add("altium_negotiate-ab37", "T1", "'no way' as a reason.", "no free path found", [])
# ---- project link (capture)
add("altium_prjpcb-fe56", "T1, T2", "Capture settings-link-invalid-prjpcb-answer: 'cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)'. The server's path is replaced by 'the file' on the page, which breaks the grammar; the format internals show and there is no next step.", "That file is not an Altium project (.PrjPcb). Pick the .PrjPcb file inside your Altium project folder.", ["cannot read project file"])
add("altium_prjpcb-b996", "T1, T2", "Same text, second half.", "That file is not an Altium project (.PrjPcb). Pick the .PrjPcb file inside your Altium project folder.", [])
add("altium_prjpcb-aa58", "T1, T2", "'file not found' names no file and no action.", "The Altium project file was not found. Check the path, or press Browse path… again.", [])
add("altium_pcbdoc-1ee7", "T1", "'Board6/Data is not one plain text record' is a file-format internal that reaches the toast when a layer stack cannot be set.", "The layer stack could not be changed because the PcbDoc is in a form this tool does not know. Set the stack in Altium.", [])
add("altium_pcbdoc-ea20", "T1", "'the stack is not copper and dielectric layers in turn' is internal.", "same wording as above (the board file's layer stack is in a form this tool does not know)", [])
add("altium_pcbdoc-7ec5", "T1", "'unknown stack key {key}' is internal.", "same wording as above", [])
add("altium_pcbdoc-c018", "T1", "'the legacy layer chain does not match the stack' is internal.", "same wording as above", [])
add("altium_pcbdoc-99f9", "T1, T2", "'invalid pad record type 7 at offset 1234' is a byte-level message with no action; it shows when a PcbDoc cannot be read.", "The PcbDoc could not be read (it may be damaged). Open it in Altium and save it again, then press Check board.", [])
# ---- BOM import (captures bom-import-*)
add("bom_import-1ed3", "T1, T2", "Capture bom-import-apply-ragged-csv: the row 'source_error / Could not read Broken.SchDoc: /home/.../Broken.SchDoc: file not found. Everything compared against it is incomplete.' shows an internal severity code and a full path, and says nothing to do.", "The schematic sheet Broken.SchDoc could not be found in the Altium project, so the comparison is incomplete. Check that the sheet is still in the project, then press Preview again.", ["source_error"])
add("bom_import-b793", "T3", "The server knows why a CSV was skipped ('no designators') but the page (bom.js:386) says 'No BOM CSV found in the Altium project' (capture bom-import-drawer-only-unreadable-csv): a file was found.", "A BOM file was found ({name}) but has no Designator column. Export the BOM from Altium again (Reports > Bill of Materials) with the Designator column.", ["No BOM CSV found"])
# ---- sources / limits adjacent
add("sources-6749", "T1", "Shows a url and a sha256 prefix in the main sentence.", "{name} is already in the sources as a different file, so it was not replaced (something may cite it). Save this one under another name.", [])
# ---- calculators (rules.js shows res.error as written; labels are 'Vin (V)', 'Drill diameter' ...)
for rid, key, prop in [("calc-9550", "v_supply / v_forward", "The supply voltage must be higher than the LED's forward voltage."), ("calc-dcfd", "i_forward_ma", "The LED current must be above 0 mA."), ("calc-c0fe", "drill_mm", "The drill diameter must be above 0 mm."), ("calc-a6db-2", "temp_rise_c", "The temperature rise must be above 0 °C."), ("calc-8c8d", "plating_thickness_um", "The plating thickness must be above 0 µm."), ("calc-864a", "width_mm", "The trace width must be above 0 mm."), ("calc-9adb", "height_mm", "The height must be above 0 mm."), ("calc-6761", "er", "The dielectric constant (Er) must be above 1."), ("calc-0a4b", "5.98 * h …", "These dimensions are outside the formula's range: make the trace narrower or the board thinner."), ("calc-2f84", "current_a", "The current must be above 0 A."), ("calc-a6db", "temp_rise_c", "The temperature rise must be above 0 °C."), ("calc-76aa", "copper_oz", "The copper weight must be above 0 oz.")]:
    add(rid, "T1", f"The calculator shows the parameter name '{key}' instead of the field label on the card.", prop, [])
# ---- constraints / rule form
add("constraints-699c", "T1", "Reached by typing a hole size outside the range (Idea > Board constraints, Add 4 mounting holes): shows the internal 'mounting_hole: diameter_mm 0.4 is outside 0.5 to 10'.", "The hole diameter must be between 0.5 and 10 mm.", [])
add("constraints-63f9", "T1", "Same path: 'mounting_hole: inset_mm must be a number'.", "Give the distance from the corners as a number in mm.", [])
add("rule_kinds-699a", "T1", "'Latin-1 characters (the .RUL format)' is jargon for the user typing a rule name.", "{field} may only use plain letters and digits (no accents or symbols).", [])
# ---- checks
add("checks_board-739a", "T2", "Says a verification is required but not where to do it.", "{n} polarized / IC part(s) need their rotation checked against the JLC 3D preview before you order (Outputs page, JLC preview).", [])
add("checks_silkscreen-9dce", "T1", "'no text records available' is internal; and there is no next step.", "Silkscreen readability was not checked: the PcbDoc has no readable silkscreen text. Place the parts, then press Check board.", [])
# ---- doctor / update / engine / project / misc
add("doctor-9fa6", "T1, T2", "'no .venv in the install folder' names a folder and gives no fix (shown on Settings > Setup).", "The app's Python environment is missing. Run the installer again (install steps in the README).", [])
add("doctor-e17d", "T2", "Quotes the engine's raw output and gives no next step.", "Could not reach the AI engine. Check Settings > Engine, then press Run checks.", ["Run checks"])
add("erc_results-91f4", "T2", "'no readable report' with no next step.", "The Altium electrical rules check report could not be read. Press Check in Altium again.", [])
add("update-2796", "T2", "Appends raw stderr and no action.", "Could not reach GitHub to check for updates. Check your internet connection, then try Update again.", [])
add("update-aa0b", "T1, T2", "'pip install failed: {stderr}' quotes tool output and gives no action.", "The update could not install its parts. Try Update again; if it repeats, save a diagnostic report (Settings > Save diagnostic report).", [])
add("runtime_pack-d9ff", "T1, T5", "Shows a config key 'agent.engine_home' and a path, and tells the user to edit config.", "The agent's working folder is inside the app folder, so it would read developer files. Choose another folder in Settings > Engine.", [])
add("runtime_pack-2c58", "T1, T5", "'git work tree' and a config key in the main sentence.", "Same wording as above.", [])
add("runtime_pack-08fc", "T1, T2", "Names an internal file (AGENTS.md) by path and gives no action.", "The app's agent instructions are missing from this install. Update the app (Settings > Update), or reinstall.", [])
add("project-5219", "T1, T2", "'project.json is not an object' uses a file name and JSON jargon; no action.", "This project's settings file (project.json) is damaged. Restore it from a backup, or save a diagnostic report (Settings > Save diagnostic report).", [])
add("project-f0d4", "T1, T2", "'project.json is not valid JSON' same problem.", "Same wording as above.", [])
add("model-473c", "T1, T2", "'stale check failed: {exc}' uses an internal term and a raw exception.", "The Idea page could not check which requirements are out of date. Reload the page; if it repeats, save a diagnostic report.", [])
add("model-a9fd", "T1, T2", "'conflict check failed: {exc}' same.", "The Idea page could not check the requirements for conflicts. Reload the page; if it repeats, save a diagnostic report.", [])
add("partlib-35e8", "T1, T2", "Names an internal tool and shows its exception; no action.", "The part's library data could not be downloaded. Check your connection, then press Build library again.", [])
add("partlib-7be1", "T2", "Says the download has no footprint but not what to do.", "The LCSC download has no footprint for this part. Pick another LCSC code, or clear the code so the tool draws the footprint from the package.", [])
add("background-e9d7", "T1", "Shows a raw exception when a cited file cannot be read.", "could not read {name} (it may be open in another program or damaged)", [])
add("gateway_claude_code-ad62-2", "T1", "Capture demo-chat-engine-missing: banner reads '(`no-such-engine` is not on PATH)': backticks show raw and 'PATH' is jargon.", "The command no-such-engine was not found on this computer.", ["not on PATH"])
add("gateway_antigravity-e542-2", "T1", "Same sentence for the second engine.", "The command {cmd} was not found on this computer.", [])
add("gateway_antigravity-c738", "T1, T2", "'no result event in agy output' is engine internals and has no action.", "The AI engine ended without an answer. Press Retry.", [])
add("gateway_antigravity-ab1b", "T1, T2", "'exit {rc}: {problem}' is a process exit code.", "The AI engine stopped with an error ({short reason}). Press Retry, or pick another engine in Settings > Engine.", [])
add("gateway_antigravity-7093", "T2", "'no output for {idle}s' names no action.", "The AI engine did not answer for {n} seconds and was stopped. Press Retry.", [])
add("gateway_claude_code-8f6f", "T2", "Same.", "The AI engine did not answer for {n} seconds and was stopped. Press Retry.", [])
add("tool_guard-6bfc", "T1, T2", "'not a file of the tool' is vague; no action.", "That file is not one of the app's system files, so it was not restored.", [])
add("skills_export_cpl-1098", "T3", "n/a placeholder to keep the id valid (removed below)", "", [])
F = [f for f in F if f[0] in ROWS and not f[0].startswith("srv-skills_export_cpl-1098")]
for nfx in NEWFAILS:
    if nfx[0] in ROWS and not nfx[0].startswith("srv-serve-") and nfx[0] in {r[0] for r in sel}:
        F.append(nfx + ([],))
missing = [f[0] for f in F if f[0] not in ROWS]
_have = {f[0] for f in F}
for f in list(F):
    base = ROWS[f[0]]
    for r in ROWS.values():
        if r[0] not in _have and r[4] == base[4] and r[1].split(':')[0] == base[1].split(':')[0]:
            F.append((r[0],) + f[1:]); _have.add(r[0])

# ---- not on page
NOP_FILES = {"scripts/altium/ole.py","scripts/jlc_testboard.py","scripts/jlc_live.py","scripts/partlib_convert.py","scripts/partlib_kicad.py","scripts/partlib_land.py","scripts/skills/lint.py","scripts/skills/render_sheet.py","scripts/seed.py","scripts/mcpcheck/schdoc_reader.py","scripts/mcpcheck/netlist_diff.py","scripts/runlog.py","scripts/dfm.py","scripts/keeping.py","scripts/altium/__init__.py","scripts/altium/lib.py","scripts/altium/schdoc.py","scripts/altium/rul.py","scripts/role_refs.py","scripts/mcpcheck/hierarchy_check.py","scripts/skills/verify_part.py","scripts/idea_conflicts.py","scripts/decap_requirements.py","scripts/ipc_standards.py","scripts/order_options.py","scripts/jlc.py"}
NOP_IDS_RE = re.compile(r"srv-(altium_bridge-(561d|8080|c50a|5373|8a94|e57c|aff8|69d9)|partlib-(552b|2c19|61bf|fe8c|2c19-2|61bf-2)|checks_coverage-6c74|constraints-(?!699c|63f9|31ab|1a1b)|rule_kinds-(be6a|5fe5|8b99|1ab5|79d8|e71e)|calc-0e2e|altium_pcbdoc-(2b5d|4034|ef62|2e90|e6d2|eaf7|545b|50e6|1f2c|2716|f394|93c7|c7f6))")
fail_ids = {f[0] for f in F}
nop = set()
for r in sel:
    if r[0] in fail_ids: continue
    f = r[1].split(":")[0]
    if f in NOP_FILES or NOP_IDS_RE.match(r[0]):
        nop.add(r[0])
PASS_NOTE = {
 "srv-jlc-9ca3": "the page's clean-up (core.js FAIL_WORDS) turns an 'HTTP 4xx/5xx' lead into 'The other side answered with an error. Try again later, or use another source.', raw text behind Details",
 "srv-jlc-6709": "the page's clean-up turns 'Network error' into 'The service did not answer / It took too long…' with a next step; raw behind Details",
 "srv-sources-162b": "names the next step and the exact button 'Upload file' (pages.js:183)",
 "srv-sources-6079": "not shown as written: the page shows the limit text (pages.js:645)",
 "srv-model_preview-3cea": "says what to do (Build the library)", "srv-model_preview-962f": "says what to do", "srv-model_preview-96fa": "says what to do", "srv-model_preview-0fbf": "says what to do", "srv-model_preview-2fa8": "says what to do",
 "srv-jlc_upload-2fe4": "names both steps and their places", "srv-jlc_upload-34ca": "names the next step",
 "srv-altium_bridge-bb9a": "serve.py BUTTON_WORDS removes the config key on the button page; names Settings",
 "srv-altium_bridge-3b15": "says why and what to do (rename, or move the project)",
 "srv-altium_bridge-1862": "says why and what to do",
 "srv-altium_bridge-d207-2": "says what to do (save or close, Ctrl+S)",
 "srv-altium_bridge-ce82": "says what to change in Altium",
 "srv-altium_bridge-7fac": "names the button 'Close Altium and retry'",
 "srv-altium_bridge-c5d0": "names the next step (draw the schematic first)",
 "srv-altium_bridge-79ae": "says what to give", "srv-altium_bridge-cca3": "gives the range",
 "srv-tool_guard-f287": "plain; nothing to do", "srv-tool_guard-1691": "plain; nothing to do",
 "srv-project-7446": "says what was kept and what to do",
 "srv-skills_export_cpl-1098": "says why the CPL must not be sent and what to do",
 "srv-lineage-c91c": "names the action (export it again from here)",
 "srv-rule_kinds-c583": "gives the accepted forms (6mil, 0.15mm)", "srv-rule_kinds-8ec4": "gives the range", "srv-rule_kinds-dee7": "states the allowed name", "srv-rule_kinds-d0d8": "gives an example", "srv-rule_kinds-1fc8": "says which value is wrong", "srv-rule_kinds-a074": "plain",
 "srv-board_layers-e4af": "plain", "srv-board_layers-ce3d": "plain",
 "srv-order_note-7788": "plain; shows in the order note", "srv-agent-4266": "plain", "srv-agent-85e0": "plain",
 "srv-doctor-6468": "says why and when to try again", "srv-doctor-2699": "says what to do (use a folder in your user profile)",
 "srv-checks_orientation-9d34": "states what was not read",
}
def main():
    nop.update(r[0] for r in sel if REDO.get(r[0], ('',))[0] == 'n' and r[0] not in fail_ids)
    rows = sorted(sel, key=lambda r: (r[1].split(":")[0], int(r[1].split(":")[1])))
    total = len(rows); nf = len(fail_ids); npg = len(nop); passed = total - nf - npg
    files = {}
    for r in rows:
        files.setdefault(r[1].split(":")[0], [0, 0, 0, 0]); k = files[r[1].split(":")[0]]
        k[0] += 1
        if r[0] in fail_ids: k[1] += 1
        elif r[0] in nop: k[2] += 1
        else: k[3] += 1
    crit = {c: sum(1 for f in F if c in f[1].replace(" ", "").split(",")) for c in ("T1", "T2", "T3", "T5", "T6")}
    fr = ["| id | text | T1 | T2 | reason |", "|---|---|---|---|---|"]
    for r in rows:
        txt = r[4]
        if not (r[2] in ("error", "toast", "empty state") or r[0] in fail_ids or REFUSAL.search(txt)):
            continue
        rid = r[0]
        if rid in fail_ids:
            f = next(x for x in F if x[0] == rid); c = f[1].replace(" ", "").split(",")
            t1, t2, why = ("fail" if "T1" in c else "pass"), ("fail" if "T2" in c else "pass"), f[2]
        elif rid in nop:
            t1 = t2 = "n/a"; why = REDO[rid][1] if rid in REDO else "n/a: " + ("internal reader/parser/tool or command-line path in " + r[1].split(":")[0] + "; nothing on a page calls it") if r[1].split(":")[0] in NOP_FILES else "n/a: agent-only or API validation raised in " + (re.search(r"in ([A-Za-z_>. ]+)\(", r[3]).group(1).strip() if re.search(r"in ([A-Za-z_>. ]+)\(", r[3]) else "module code") + "; no page control calls it"
        else:
            t1 = t2 = "pass"; why = PASS_NOTE.get(rid) or REDO[rid][1]
        fr.append(f"| {rid} | {cell(short(txt, 140))} | {t1} | {t2} | {cell(why)} |")
    md = ["# J2 batch `other`: server texts from all other `scripts/**` files (errors, toasts, empty states, reply fields)", "",
          f"Rows in scope: {total} (kind error / toast / empty state, or a reply field error/message/note/why/detail/hint/reason; SystemExit, main() and argparse rows skipped). Failed: {nf}. Not on a page: {npg}. Passed: {passed}.", "",
          "Method: each row judged in the state where the page shows it. The page cleans failure toasts (ui/js/core.js `failureView`): a lead of `[Errno…]`/'Network error'/'HTTP 4xx' becomes a plain sentence, parenthesised exception text and absolute paths are removed (a path becomes 'the file'), the raw text stays behind Details. So a text whose only defect is a parenthesised exception or an HTTP code passes; a text whose sentence breaks after the path is removed fails. serve.py `BUTTON_WORDS` rewrites agent-facing action names for the step buttons (so 'write the netlist first (netlist.write)' etc. pass on the button page). T4 skipped.", "",
          "### Rows per file", "", "| file | rows | failed | not on page | passed |", "|---|---|---|---|---|"] + [f"| {k} | {v[0]} | {v[1]} | {v[2]} | {v[3]} |" for k, v in sorted(files.items())] + ["",
          "### Failed texts by criterion", "", f"T1: {crit['T1']}, T2: {crit['T2']}, T3: {crit['T3']}, T5: {crit['T5']}, T6: {crit['T6']} (a text can fail two criteria).", "",
          "## Failed texts", "", fail_table(F), "",
          "## Failure texts (every error, refusal, toast and empty-state text in scope)", "", "n/a = the text cannot reach a page (internal reader, parser, tool or agent-only validation).", "", "\n".join(fr), ""]
    (OUT / "j-srv-other.md").write_text("\n".join(md))
    print(total, nf, npg, passed, crit, missing)
if __name__ == "__main__": main()
