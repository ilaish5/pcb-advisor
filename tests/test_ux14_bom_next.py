"""UX 14 (C22 C45 C42 C46): BOM Next is disabled at 0 parts and points to Build library until the library is built; the agent says "proposed" for waiting cards."""
import json
import pathlib
import subprocess

import pytest

from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
SHELL = (REPO / "ui" / "js" / "shell.js").read_text(encoding="utf-8")


def _run(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_bom_next_states(tmp_path):
    i = SHELL.index("function bomLibraryOpen")
    src = SHELL[i:SHELL.index("// Library and Sources are not stages", i)]
    script = ("const btn = (label, o) => JSON.stringify({label, ...o});\nlet S;\nconst stageOf = () => ({next: {label: 'Next: Schematic', act: 'go:sch'}});\n"
              "const STAGES = [['bom','BOM'],['sch','Schematic']];\n"
              + SHELL[SHELL.index("const nowList = "):SHELL.index("\n", SHELL.index("const nowList = "))] + "\n" + src + """
const out = [];
S = {totals: {lines: 0}, bom: []}; out.push(stageNextBtn('bom'));
S = {totals: {lines: 2}, bom: [{library: 'ok'}, {library: 'missing'}]}; out.push(stageNextBtn('bom'));
S = {totals: {lines: 2}, bom: [{library: 'ok'}, {library: 'missing', dnp: true}]}; out.push(stageNextBtn('bom'));
console.log(JSON.stringify(out));""")
    zero, unbuilt, built = [json.loads(x) for x in _run(script, tmp_path)]
    assert zero["label"] == "Next: Schematic" and zero["disabled"] is True
    assert unbuilt["label"] == "Next: Build library" and unbuilt["act"] == "libbuild"
    assert built["label"] == "Next: Schematic" and not built.get("disabled")


def test_agent_wording_rule():
    t = (REPO / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    assert "I've proposed" in t and "names only the cards still waiting" in t
