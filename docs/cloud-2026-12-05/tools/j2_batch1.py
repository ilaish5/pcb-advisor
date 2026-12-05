"""J2 batch 1 generator: one report per core server file -> reports/j-srv-<file>.md. Verdicts are the judge's (hand written below)."""
import re, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from j2_common import *
OUT = ROOT / "docs/cloud-2026-12-05/reports"
rows_by_file = {}
for r in ROWS.values():
    fp = r[1].split(":")[0]
    if fp.startswith("scripts/") and fp.count("/") == 1:
        rows_by_file.setdefault(fp.split("/")[-1][:-3], []).append(r)

def fx(rid): return "srv-" + rid

# ---- fails: (id, criterion, reason, proposed, oracle search strings)
F = {}
F["ledger"] = [
 ("srv-ledger-8a0b", "T1, T2", "The main sentence names a file and quotes the raw error, and gives no action.", "Your Findings list cannot be read, so nothing was added and the list was left as it is. Save a diagnostic report (Settings > Save diagnostic report) and send it to the developer.", ["Findings list"]),
 ("srv-ledger-8148", "T1, T2, T5", "Names the file, quotes the raw error, and tells the user to copy a file and 'ask for help' without saying where or whom.", "Your Findings list is damaged, so nothing was added and the list was left as it is. Save a diagnostic report (Settings > Save diagnostic report) and send it to the developer before adding anything.", ["Findings list"]),
 ("srv-ledger-fc3f", "T1, T2", "'does not have the expected shape' is internal wording and there is no next step.", "Your Findings list is not in a form this tool can read, so it was left as it is. Save a diagnostic report (Settings > Save diagnostic report) and send it to the developer.", ["expected shape"]),
 ("srv-ledger-52df", "T2", "Ends with the raw exception and no action.", "The board check could not run ({short reason}). Press Check board to try again.", ["could not run"]),
 ("srv-ledger-aeb2", "T2", "Says there is nothing to check but not how to get a board file linked.", "No board file is linked, so there is nothing to check. Link an Altium project in Settings.", ["no board file linked"]),
 ("srv-ledger-0513", "T2", "States the report was cut short, but not what to do.", "The board check report was cut short, so the count may be too low. Press Check board again.", ["not read in full"]),
 ("srv-ledger-f6b8", "T1", "A cut sha256 prefix in the visible history line is an internal id.", "re-checked on the board file as it is now: {detail}", ["re-checked on the file"]),
 ("srv-ledger-93f4", "T1", "Shows a 12-character hash as if it were a name.", "a board check of the file as it is now shows none left", ["shows none left"]),
 ("srv-ledger-1e14", "T2", "'the check did not run' gives no reason and no action.", "The board check did not run. Press Check board to try again; if it fails again, save a diagnostic report (Settings > Save diagnostic report).", ["the check did not run"]),
 ("srv-ledger-60a8", "T1, T2", "Appends the raw exception and gives no action.", "Nothing in this reply was added to your Findings list ({short reason}). Ask the agent to add it again.", ["Nothing in this reply was added"]),
]
F["limits"] = [
 ("srv-limits-63a2", "T3", "L11 says there is no Compile or ERC step, but the Schematic page has a 'Check in Altium' button (altium.run_erc, 'Altium is running its own electrical rules check (Compile)').", "Altium's Compile and electrical rules check run only from the Schematic page button Check in Altium; the tool cannot prove the drawn connectivity beyond what that check reports.", ["no Compile or ERC", "Compile and ERC"]),
 ("srv-limits-7eed", "T2", "Sends the user to Altium's menu when a button in the page does it (Check in Altium on Schematic).", "Press Check in Altium on the Schematic page, then fix or accept what it lists.", ["Compile and ERC"]),
 ("srv-limits-1ca6", "T2", "'Place and Route' are not button labels; the buttons are Place parts and Route board.", "Choose the layer count on the Idea page; Place parts and Route board then add the inner layers.", ["Place and Route"]),
 ("srv-limits-b766", "T1", "Shows a literal '<project>' placeholder and a file path in the main sentence.", "The tool cannot make a README, but it does write an order note next to the Gerber zip (file ending _order-note.md), listing the layer count, the via mask state read from the Gerbers, and every finding, accepted risk, requirement and open board check item by id.", ["order-note", "cannot make a README"]),
 ("srv-limits-0327", "T1", "Broken sentence: 'a README you write yourself.'", "Use the generated order note; write a README yourself if you need one.", []),
]
F["turn_truth"] = [
 ("srv-turn_truth-19d7", "T1", "Quotes a BOM hash in the line the user reads.", "[checked {n} text(s) against the BOM as it is now]", ["checked"]),
 ("srv-turn_truth-bdcc", "T1", "'the supply log' and 'a break of N pieces' are not terms the page uses (0 hits in ui/).", "(Correction: {price} for {mpn} is the price for {got} pieces, not {asked}; the price for {asked} pieces was not checked)", ["Correction:"]),
 ("srv-turn_truth-9061", "T2", "'press the button' does not say which button.", "no action was sent with this reply, so nothing ran; ask again, or press the action button under the reply", []),
 ("srv-turn_truth-3d5a", "T1, T2", "'follow-up replies do not run actions' is internal wording and says nothing to do.", "this reply was a follow-up, which cannot run actions: {what}. Ask for it again in a new message.", []),
 ("srv-turn_truth-6c63", "T1", "'the denied command' and 'no script ran' are agent internals.", "the agent asked for a command that was not allowed, and nothing was run in its place", []),
 ("srv-turn_truth-f9f9", "T1, T2", "'the follow-up that was to fix this could not start' names an internal step and no next step.", "the agent could not start the second step that was meant to fix this. Press Retry, or ask again.", []),
]
F["readiness"] = [
 ("srv-readiness-2c0d", "T1", "Builds 'Board check stale' and 'Board check partial'; the capture shows 'DRC: the board check is stale. the PcbDoc changed since this check…' (stale and partial are internal states, and the second sentence starts in lower case).", "Board check out of date (the board changed after it ran) / Board check incomplete (the report was cut short)", ["board check is stale", "stale"]),
 ("srv-readiness-e59b", "T1, T2", "Followed after 'stale.' with a lower-case sentence and no action; 'says nothing about the file as it is now' is vague.", "The PcbDoc changed after the last board check, so the check no longer applies. Press Check board.", ["changed since this check"]),
 ("srv-readiness-90c5", "T2", "Says the counts are a lower bound but not what to do.", "The check report was cut short, so there may be more violations than counted. Press Check board again.", []),
 ("srv-readiness-e577", "T2", "'the check gave no total' with no action and no cause.", "The board check did not report a violation count, so the board cannot be called clean. Press Check board again.", []),
]
F["pin_decisions"] = []
F["stages"] = [
 ("srv-stages-c119", "T2", "A button label that names no object ('the blocker'); the same label opens Schematic, DFM or Layout depending on the case.", "Open Schematic / Open DFM / Open Layout (name the page the click goes to)", []),
 ("srv-stages-c7a8", "T1", "'open pin missing from the netlist' uses 'netlist' and mixes two ideas.", "{n} pin(s) of the drawn symbols are not in the connection list yet", []),
 ("srv-stages-96c8", "T1", "'netlist pin(s) naming a pad the footprint does not have' is internal jargon in a stage reason.", "{n} pin(s) point to a pad the footprint does not have", []),
 ("srv-stages-62cc", "T2", "'Readiness could not be worked out' (the exception fallback) names no action.", "Readiness could not be worked out. Press Check the board, or save a diagnostic report (Settings > Save diagnostic report).", []),
]
F["turn_effects"] = []
F["store"] = [
 ("srv-store-b0f1", "T1", "'footprint lock' is an internal term not explained on the page.", "The footprint was not compared with the old part: a new line or a change with no LCSC code proves nothing", ["footprint lock"]),
 ("srv-store-3a74", "T1", "'no footprint lock: the change is more than an order swap' is internal.", "The footprint was not compared with the old part because more than the order number changed", ["footprint lock"]),
 ("srv-store-6094", "T1", "Same internal term plus a matcher code.", "The footprint was not compared with the old part: {reason}", ["footprint lock"]),
 ("srv-store-89ab", "T1", "'no footprint lock: {exc}' quotes a raw exception.", "The footprint could not be compared with the old part ({short reason})", ["footprint lock"]),
 ("srv-store-0404", "T2", "Raw exception and no action.", "The library was not marked as up to date ({short reason}). Press Build library on the BOM page.", []),
 ("srv-store-5592", "T1", "Quotes card ids and a raw exception.", "This change moved designators together with another change, so both must be undone together, and that could not be done. Undo the later change first.", []),
 ("srv-store-5b93", "T2", "'topic exists' says nothing about what to do.", "A requirement with this topic already exists: pick another topic, or edit that one.", []),
 ("srv-store-0e5b", "T1", "'evidence records' is internal.", "this part was checked before the tool kept a note of what it was checked against: press Re-check datasheets to verify the pins again", ["Re-check datasheets"]),
 ("srv-store-89d6", "T1", "'the evidence record is incomplete' is internal.", "the note of what these pins were checked against is incomplete: press Re-check datasheets to check them again", ["Re-check datasheets"]),
 ("srv-store-552e", "T1, T3", "The capture (final-e2e-4l Outputs) shows '10 parts have (11 designators) pins nobody checked…' then a list of 11 names, next to '10 unverified parts … (U1, U3, F1, J1, J2, Y1, Y2, SW1, D3, D4)' (10 names): two lists for the same set differ (SW2) and the grammar is broken.", "Warning (the outputs are still made): 10 parts (11 designators: U1, U3 …) have pins nobody has checked against a datasheet. Check them in DFM > Unverified parts before you order: verify, fix or accept each.", ["pins nobody checked", "Unverified parts"]),
 ("srv-store-90ca", "T1", "Capture: 'that check counted DRC Un-Routed 0), so nothing on record says the copper is complete' — rule name and 'on record' in the main sentence.", "The board changed after its last check, so the tool cannot tell whether every net is routed. Press Route board, or route by hand in Altium and press Check board.", ["Un-Routed", "Route board"]),
 ("srv-store-e15d", "T1", "'(DRC Un-Routed 3, 2 open)' shows two numbers for one thing and a rule name.", "the board has {n} unrouted net(s): {names}", ["Un-Routed"]),
]
F["serve"] = [
 ("srv-serve-54d6", "T2, T3", "Sends the user to 'Help > Report a problem', which does not exist in the page (0 hits in ui/); the real control is Settings > Save diagnostic report.", "The server could not finish this request. {after} Reload the page; if it comes back, save a diagnostic report (Settings > Save diagnostic report) and send it to the developer.", ["could not finish this request"]),
 ("srv-serve-0334", "T1, T5", "The page removes the path (core.js failureView turns it into 'the file') but the file name stays in the main sentence, and the user must find and move a file.", "A project file cannot be {read/written} (it is locked or damaged). {after} Close any program that has the project open, then reload the page.", []),
 ("srv-serve-803a", "T1", "After the page's clean-up the toast reads 'project.json is open in another program (the file); close it and try again': a file name and a dangling '(the file)'.", "A project file is open in another program. Close that program and try again.", []),
 ("srv-serve-5f4d", "T2", "'The report could not be made (OSError: …)' gives no next step.", "The report could not be made. Try again; if it fails again, free some disk space.", []),
 ("srv-serve-5603", "T1, T2", "Bare 'file not found' with no subject and no action.", "The linked Altium project file is no longer where it was. Link it again in Settings.", []),
 ("srv-serve-07a0", "T1, T2", "The page replaces the path with 'the file', so the toast reads 'The linked Altium project file is gone: the file'; no action.", "The linked Altium project file is gone. Link it again in Settings.", []),
 ("srv-serve-6da1", "T2", "'no Altium project linked' with no action (the sibling message at 5147 does say 'link it in Settings').", "No Altium project linked yet: link it in Settings.", []),
 ("srv-serve-5ff1", "T1, T2", "Capture settings-link-invalid-prjpcb-answer shows 'cannot read project file: the file not a valid Altium .PrjPcb file (missing [Design] or [Document] section)': broken grammar, file-format internals, no action.", "That file is not an Altium project (.PrjPcb). Pick the .PrjPcb file inside your Altium project folder.", ["cannot read project file"]),
 ("srv-serve-90e0", "T1, T2", "'import failed: {exc}' (HTTP 500) quotes a raw exception.", "The BOM could not be imported ({short reason}). Check the file and try Import again.", []),
 ("srv-serve-ed7b", "T2", "'check failed: {exc}' with no action.", "Stock could not be checked ({short reason}). Press Check stock again.", ["Check stock"]),
 ("srv-serve-4fbc", "T1, T2", "Raw exception, no action.", "The library data for this part could not be prepared ({short reason}). Press Build library to try again.", []),
 ("srv-serve-747f", "T1, T2", "Raw exception, no action (the Build library button's own failure).", "The library build failed ({short reason}). Press Build library to try again.", []),
 ("srv-serve-e4cd", "T2", "Raw exception, no action.", "Altium could not open the project ({short reason}). Open it from Altium yourself, or check the link in Settings.", []),
 ("srv-serve-350e", "T1, T2", "'a student cannot accept past a failed check' is internal wording with no action.", "This part failed its check, so it cannot be accepted yet. Fix it first (for example pick another LCSC code).", []),
 ("srv-serve-a1b7", "T2", "'The update failed: {exc}' with no action.", "The update failed ({short reason}). Try Update again later.", []),
 ("srv-serve-ce73", "T2", "'The update failed.' says nothing more.", "The update failed. Try Update again later.", []),
 ("srv-serve-81e0", "T1", "Capture demo-chat-engine-missing-after-send: banner reads '(`no-such-engine` is not on PATH)': raw backticks and 'PATH' in the main sentence.", "The AI engine is not available: the command no-such-engine was not found on this computer. Chat and the agent will not answer.", ["The AI engine is not available", "not available"]),
 ("srv-serve-5f8f", "T1", "Shows the config key 'altium.install_path'.", "Open Settings and set the Altium folder.", []),
 ("srv-serve-8cc3", "T1", "{drc['state']} is the raw code 'not_checked' (with an underscore) in 'The board check is not_checked: …'.", "The board check has not been run yet: …", []),
 ("srv-serve-b185", "T1", "Puts the exception class name in the line the user reads, and 'Look at the file in Altium' says nothing specific.", "The step stopped on an unexpected error ({short reason}). Open the file in Altium and check it before you try again.", []),
 ("srv-serve-1607", "T1", "Same: exception class name.", "Altium ran the step but its result could not be read ({short reason}). Open the file in Altium and check it before you try again.", []),
 ("srv-serve-b345", "T1", "Opening line of a DFM chat uses 'slice crop' and 'model artifact'.", "Let's talk about the DFM check {name}. We can look at the picture of the spot, decide whether it is a real problem, and choose a fix.", []),
 ("srv-serve-c83b", "T1", "The user line 'Did not run: …' quotes JSON syntax ('use \"amps\": null').", "net.set_current: the current in amps is missing (send an empty value to clear it)", []),
 ("srv-serve-3b28".replace("3b93","3b93"), "T1", "Raw exception text from the validator (field names such as current_a).", "net.set_current: {plain reason}", []),
 ("srv-serve-42e6", "T1", "Quotes the Python exception class name.", "{kind}: could not be applied ({short reason}). The other actions of this turn were not affected", []),
 ("srv-serve-7b9a", "T1", "Quotes an internal card id and a raw exception.", "The change {card} could not be applied automatically: it waits for your approval ({short reason})", []),
 ("srv-serve-ec0c", "T1", "'nothing to anchor to at {anchor}' is internal.", "thread.open: the chat could not find the item it was to be about", []),
 ("srv-serve-c11e", "T1", "'say pcb, smt or both with kind' is addressed to the agent but is shown in 'Did not run'.", "jlc.pickup: {name} is not added yet", []),
]
# the id typo guards: drop ids that are not in texts.tsv
for k in F:
    F[k] = [f for f in F[k] if f[0] in ROWS]

for nfx in NEWFAILS:
    m = re.match(r"srv-([a-z_]+)-", nfx[0])
    if m and m.group(1) in F and nfx[0] in ROWS:
        F[m.group(1)].append(nfx + ([],))
_have = {f[0] for k in F for f in F[k]}
for k in F:
    for f in list(F[k]):
        base = ROWS[f[0]]
        for r in ROWS.values():
            if r[0] not in _have and r[4] == base[4] and r[1].split(':')[0] == base[1].split(':')[0]:
                F[k].append((r[0],) + f[1:]); _have.add(r[0])
F["limits"].append(("srv-limits-abe0", "T2", "The Ledger panel 'What the tool does not do here' shows this text without a button; the Sources page button is 'Upload file' (pages.js:183), 'Add file' exists only inside the refusal banner.", "Save the PDF from your browser and add it on the Sources page with Upload file.", ["Add file"]))
# ---- on-page passes with a reason (used for the "Failure texts" section) and the "not on page" sets
NOT_ON_PAGE = {
 "serve": lambda r: (int(r[1].split(":")[1]) in range(621, 1000) or int(r[1].split(":")[1]) in range(1097, 1100) or int(r[1].split(":")[1]) in range(1337, 1362) or
                     int(r[1].split(":")[1]) in range(1457, 1560) or int(r[1].split(":")[1]) in range(1590, 1612) or int(r[1].split(":")[1]) in range(2059, 2082) or
                     int(r[1].split(":")[1]) in (2376, 2467, 2846, 2853, 2863, 2929, 2931, 2933, 2936, 2940, 2950, 2953, 3012, 3265, 3381, 3382, 4385, 4395, 4398, 4406, 4409, 3396, 3693) or
                     re.search(r"Content-Dispos|add_arg|ap\.add|dict value '(match|BUTTON)", r[3]) or r[1].split(":")[1] in ("5715", "5763", "5764", "5765", "5766", "5772") or
                     (3600 <= int(r[1].split(":")[1]) <= 3640 and False)),
 "store": lambda r: bool(re.search(r"validate_diagram|apply_diagram_ed|propose_bom\(\)|propose_bom_delete|_plan_ref_moves|_split_refs|propose_net_curr|cpl_rotation_val|check_sheet|mark_pins_nc|_line_of|attach_datasheet|_normalise_idea|move_idea_item|edit_bom|restore_idea_versi|apply_diagram|_undo_diagram|set_net_current|remove_sheet_logged|rename_sheet_logged|undo_sheet_write|_decide\(\)", r[3] + r[4]) and "no footprint lock" not in r[4]),
}
# many of the serve rows that sit in the ranges above are agent prompts (consent, replace, netlist renumber, follow-up prompts); the page-facing ones inside the ranges are listed here
PAGE_FACING = {"srv-serve-30de","srv-serve-c8c9","srv-serve-5277","srv-serve-a6e5","srv-serve-bd5f","srv-serve-c7ca","srv-serve-24e6","srv-serve-ec97","srv-serve-f2e3","srv-serve-6726-2","srv-serve-c238","srv-serve-6e6e","srv-serve-d1f1","srv-serve-2d80","srv-serve-0f4e","srv-serve-1028","srv-serve-6726"}

PASSES = {
 "ledger": {"srv-ledger-0559": "names the rule in words; the rule code in brackets is the Altium rule name", "srv-ledger-67b7": "says what JLC does and what to do instead", "srv-ledger-0ba0": "names the button 'Check board', which exists (previews.js)", "srv-ledger-ca95": "says what to do (accept with a note, or leave open)", "srv-ledger-e9a0": "says what is needed", "srv-ledger-e0e3": "says why and what to confirm", "srv-ledger-2b1e": "nothing to do, said", "srv-ledger-72a3": "says why nothing clears and where the violations are", "srv-ledger-c9cf": "plain; nothing to do"},
 "store": {"srv-store-ab07": "plain; nothing to do", "srv-store-66c1": "plain", "srv-store-b4ee": "says why the undo is refused", "srv-store-398d": "names the next step (undo the later change first)", "srv-store-6535": "plain", "srv-store-e945": "plain", "srv-store-80ed": "names what to do first", "srv-store-4d19": "names the next step", "srv-store-3cb6": "names the next step", "srv-store-6c52": "plain", "srv-store-c2d2": "names the next step", "srv-store-2712": "names the next step", "srv-store-abbb": "names the next step", "srv-store-9a11": "names the next step", "srv-store-9a11-2": "names the next step", "srv-store-f86b": "says what to do first (move the designator off)", "srv-store-e138": "same", "srv-store-8d60": "plain", "srv-store-9988": "plain", "srv-store-017b": "gives the allowed range", "srv-store-6378": "gives the limit", "srv-store-cd45": "plain", "srv-store-6974": "gives the limit", "srv-store-2e2f": "gives the limit", "srv-store-050b": "plain (stale tab)", "srv-store-3182": "plain", "srv-store-399f": "plain", "srv-store-0e5b-x": ""},
 "turn_effects": {"srv-turn_effects-ab25": "refusal for a question turn: says nothing was changed and what to say (the kind prefix is replaced by a plain label by _not_run before the page)", "srv-turn_effects-e009": "fallback when no reason is given; the line before it says what did not run", "srv-turn_effects-48cd": "plain: states nothing changed", "srv-turn_effects-99e9": "plain; names each action in words", "srv-turn_effects-da6e": "plain; says nothing started after Stop"},
 "serve": {"srv-serve-aeb1": "names the project, lists likely causes", "srv-serve-9ecc": "capture newproject-exact-duplicate-exists-dialog: dialog with Open it / Create a copy / Cancel", "srv-serve-4e2e": "says what to fill in", "srv-serve-6a7f": "names the next step", "srv-serve-1e45": "says why and when", "srv-serve-0fa5": "says why and when", "srv-serve-8d6c": "says what to do", "srv-serve-08cf": "says what to do (upload again)", "srv-serve-2c41": "names what to add", "srv-serve-9bdd": "says what is needed", "srv-serve-56b7": "names the place (Settings)", "srv-serve-9af6": "plain; nothing to do on this computer", "srv-serve-b85b": "says what to do", "srv-serve-0c4a": "names the button and when", "srv-serve-e9dd": "says when to send again", "srv-serve-6a7f-x": "", "srv-serve-dd74": "plain; the page queues and re-sends", "srv-serve-3ba1": "says when to try", "srv-serve-9a2a": "says when to try", "srv-serve-14fe": "says when to try", "srv-serve-1d85": "", "srv-serve-d625": "names the next step: Open Settings", "srv-serve-4ba4": "names the next step", "srv-serve-2670": "names the next step", "srv-serve-814c": "says when to try", "srv-serve-b8e3": "says when to try", "srv-serve-1b90": "names the path that was not found", "srv-serve-5050": "names the folder", "srv-serve-ef1d": "names the file", "srv-serve-accf": "names the file", "srv-serve-8df8": "says to pick one (the pick list is on the page)", "srv-serve-4ff4": "lists the valid names", "srv-serve-5d00": "the page shows the limit text instead (pages.js:645: 'The document at this address could not be added.' + the limit's says/instead)", "srv-serve-f510": "plain", "srv-serve-e74b": "plain", "srv-serve-af5f": "plain", "srv-serve-89af-x": "", "srv-serve-5f5e": "plain"},
}

KINDS_CONF = ("error", "toast", "empty state")
SUMMARY = {}
def write(fname):
    rows = rows_by_file.get(fname, [])
    fails = F.get(fname, [])
    fail_ids = {f[0] for f in fails}
    nop = NOT_ON_PAGE.get(fname)
    nop_ids = set()
    for r in rows:
        if r[0] in fail_ids or r[0] in PAGE_FACING:
            continue
        if nop and nop(r):
            nop_ids.add(r[0])
    if fname in ("turn_truth", "readiness", "ledger", "limits", "pin_decisions", "turn_effects", "stages"):
        nop_ids = set()
    if fname == "limits":
        nop_ids = {r[0] for r in rows if re.search(r"dict value '(match|evidence)'", r[3]) or r[0] in ("srv-limits-9af1",)}
    if fname == "readiness":
        nop_ids = {"srv-readiness-2a4d", "srv-readiness-c8a1", "srv-readiness-c946", "srv-readiness-cb4d", "srv-readiness-72c9"}
    if fname == "pin_decisions":
        nop_ids = {r[0] for r in rows if "HTTPError" in r[3] or "ValueError" in r[3]}
    if fname == "ledger":
        nop_ids = {"srv-ledger-df48", "srv-ledger-e8ec", "srv-ledger-e31d", "srv-ledger-1269"}
    nop_ids |= {r[0] for r in rows if REDO.get(r[0], ('',))[0] == 'n' and r[0] not in fail_ids}
    # collapse f-string label duplicates: each id counted once
    total = len(rows)
    nf = len({f[0] for f in fails})
    npg = len(nop_ids)
    passed = total - nf - npg
    SUMMARY[fname] = (total, nf, npg, passed, {c: sum(1 for f in fails if c in f[1].replace(" ", "").split(",")) for c in ("T1", "T2", "T3", "T5", "T6")})
    fdict = {}
    for f in fails:
        crit = f[1].replace(" ", "").split(",")
        fdict[f[0]] = ("fail" if "T1" in crit else "pass", "fail" if "T2" in crit else "pass", f[2])
    pdict = dict(PASSES.get(fname, {}))
    # on-page failure rows default: reachable ones not listed = pass with generic reason only when in an explicit allow list; else n/a (not on page)
    na = "only the agent's action or a hand-made API request calls it; no page control does"
    ftable = failure_rows(rows, fdict, pdict, nop_ids, na_default=na)
    md = [f"# J2 batch `{fname}.py`: server texts judged against T1-T6", "",
          f"Rows in texts.tsv for `scripts/{fname}.py`: {total}. Failed: {nf}. Not on a page (agent prompt, regex, header, API-only validation): {npg}. Passed: {passed}.", "",
          "Method: failure toasts are cleaned by the page (ui/js/core.js `failureView`: parenthesised exception text and absolute paths removed, a path becomes 'the file', 'HTTP 4xx' / 'Network error' leads become plain sentences, raw text behind Details). A text whose only defect is a parenthesised exception passes; `serve.py` BUTTON_WORDS rewrites agent-facing action names for the step buttons. Agent prompts, consent hints, regex lists, header values and agent/API validation errors are 'not on a page' and not judged.", "",
          "T4 (one word per thing) skipped as instructed. 'DRC', 'PcbDoc' and 'LCSC' are used throughout the page and explained in tooltips (previews.js:338-340), so they are not failed by themselves.", "",
          "## Failed texts", "", fail_table(fails) if fails else "_none_", "",
          "## Failure texts (every error, refusal, toast and empty-state text of this file)", "",
          "n/a = the text is not reachable from a page action (agent prompt or API validation) and is not judged.", "", ftable, ""]
    (OUT / f"j-srv-{fname}.md").write_text("\n".join(md))

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for f in ("serve", "store", "stages", "ledger", "limits", "turn_truth", "readiness", "turn_effects", "pin_decisions"):
        write(f)
    for k, v in SUMMARY.items(): print(k, v)
