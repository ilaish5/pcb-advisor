"""UX 13 (commit f1b783e): in the chat the student sees (a) a note about files that changed outside the project as a calm notice, not a red failed step
(and no "Not all of this happened" count for it), (b) a warning chip with plain words, not the raw action id, (c) "Worked: N steps" saying which step
failed and on which file, (d) a quote chip that says "quote not found" when the server could not find it. Whole kit, core, shell and chat files in node;
the agent message goes through msgHTML as a real chat record would."""
from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js")

SCRIPT = r"""
PROJECT = 'p'; S = {chat: [], bom: [], proposals: [], totals: {}, idea: {}, sources: []};
const NOTE = "changed while the agent worked, and none of the agent's own write calls names them, so the writer is unknown (nobody is blamed): docs/a.md, docs/b.md; left exactly as they are, nothing was reverted or deleted";
const base = {role: 'agent', ts: '1', text: 'Done.', tools: [], applied: [], refused: [], warned: {}};
const out = {};
out.notice = msgHTML(Object.assign({}, base, {refused: [NOTE]}));
out.mixed = msgHTML(Object.assign({}, base, {refused: [NOTE, 'altium.place_part: Altium refused the part']}));
out.warn = msgHTML(Object.assign({}, base, {applied: ['altium.run_drc: 3 violations'], warned: {'altium.run_drc: 3 violations': 'Some nets are unrouted'}}));
out.badTools = toolsHTML([{t: 'Working with the documents', st: 'bad', raw: 'Running sources.py text P BME280.pdf'}, {t: 'Reading', st: 'ok'}]);
out.okTools = toolsHTML([{t: 'Reading', st: 'ok'}]);
fmtCites = {state: 'done', items: {'BME280.pdf|p.12': {status: 'not_found', page: true, reason: 'x'}, 'BME280.pdf|p.3': {status: 'ok', page: true}}};
out.badChip = chip('BME280.pdf', 'p.12'); out.okChip = chip('BME280.pdf', 'p.3');
console.log(JSON.stringify(out));
"""


def test_chat_notices_warnings_failed_step_badge_and_bad_quote(tmp_path):
    o = run_ui(FILES, SCRIPT, tmp_path)
    # (a) the file notice is calm, lists the files on a click and is not a failure
    assert "Other files changed while the agent worked" in o["notice"] and "docs/a.md, docs/b.md" in o["notice"]
    assert "chat-act bad" not in o["notice"] and "Not all of this happened" not in o["notice"] and "left exactly" not in o["notice"]
    # ... but a real failure beside it still counts, once
    assert "Not all of this happened: 1 step failed" in o["mixed"] and "Other files changed" in o["mixed"]
    # (b) plain label, not the action id
    assert "applied with warnings" in o["warn"] and "altium.run_drc" not in o["warn"].split("applied with warnings")[0]
    # (c) the red badge says what failed
    assert "1 step failed: working with the documents (BME280.pdf)" in o["badTools"] and "failed" not in o["okTools"]
    # (d) a quote the server could not find says so, a found one does not
    assert "p.12 · quote not found" in o["badChip"] and "quote not found" not in o["okChip"]
