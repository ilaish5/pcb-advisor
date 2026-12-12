"""Lane N (final student E2E, S3-S4 confusions C16-C24)."""
import json
import pathlib
import subprocess

import pytest

from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
SHELL = (REPO / "ui" / "js" / "shell.js").read_text(encoding="utf-8")


def node_json(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_n2_next_is_disabled_with_the_reason_while_a_step_runs(tmp_path):
    i = SHELL.index("function bomLibraryOpen")
    src = SHELL[i:SHELL.index("// Library and Sources are not stages", i)]
    script = ("const btn = (label, o) => JSON.stringify({label, ...o});\nlet S;\nconst stageOf = () => ({next: {label: 'Next: Layout', act: 'go:pcb'}});\n"
              "const STAGES = [['sch','Schematic'],['pcb','Layout']];\nlet pvBusy = '';\nconst PV_STEPS = {draw: {label: 'Draw in Altium'}};\nlet lib = '';\nconst libBusyNow = () => lib;\n"
              + SHELL[SHELL.index("const nowList = "):SHELL.index("\n", SHELL.index("const nowList = "))] + "\n" + src + """
const out = [];
S = {totals: {lines: 2}, bom: [], sheets: [1]};
out.push(stageNextBtn('sch'));
pvBusy = 'draw'; out.push(stageNextBtn('sch'));
pvBusy = ''; lib = 'build'; out.push(stageNextBtn('sch'));
console.log(JSON.stringify(out));""")
    idle, run, build = [json.loads(x) for x in node_json(script, tmp_path)]
    assert not idle.get("disabled")
    assert run["disabled"] is True and run["title"] == 'Wait for "Draw in Altium" to finish.'
    assert build["disabled"] is True and "library" in build["title"]
