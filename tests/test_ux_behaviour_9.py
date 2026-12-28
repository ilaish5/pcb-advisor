"""UX 9 (commit 33bb03b): a pin check that checked nothing is shown as a neutral "Skipped (no schematic yet)" step, never a green tick, and the
pins preview shows no raw status word and says when pins get checked. The chips come from the server's own chip builder (agent.real_tools) and are drawn by the whole
kit, core, chat, pages and modelpreview files in node."""
import json

from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js", "js/views/pages.js", "js/views/pins.js", "js/views/modelpreview.js")
UNCHECKED = '{"line": "L", "verify": "unchecked", "issues": "no pins of this part on a sheet to check"}'

SCRIPT = r"""
const tools = %s;
PROJECT = 'p';
S = {bom: [{key: 'U1', refs: ['U1'], pins_status: 'unchecked', pins_issues: ''}, {key: 'U2', refs: ['U2']}], library: [], chat: []};
const out = {tools};
out.html = toolsHTML(tools);
out.summary_mark = (out.html.match(/<summary>(.*?)<span>Worked/s) || [])[1];
out.pins_nosymbol = mpPins({line: 'U2', symbol: ''});
out.pins_unchecked = mpPins({line: 'U1', symbol: 'U1.SchLib'});
console.log(JSON.stringify(out));
"""


def test_unchecked_pin_check_is_a_neutral_skipped_step_and_pins_preview_is_plain(tmp_path):
    import agent
    meta = {"calls": [{"tool": "run_command", "input": {"command": "python scripts/skills/verify_part.py demo U1"}, "result": UNCHECKED}]}
    tools = agent.real_tools(meta, [])         # the server's own chips for a turn whose pin check checked nothing
    assert tools and tools[0]["st"] == "skip"
    o = run_ui(FILES, SCRIPT % json.dumps(tools), tmp_path)
    assert "Skipped (no schematic yet)" in o["html"]
    assert "ok-t" not in o["html"] and "dim-t" in o["summary_mark"] and "M5 12h14" in o["summary_mark"]
    assert "unchecked" not in o["pins_unchecked"].replace("Not checked", "") and "unchecked" not in o["pins_nosymbol"]
    assert "Pins are checked after you build the library and draw the schematic." in o["pins_nosymbol"]
