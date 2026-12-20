"""Review defect 2: the Next button on a page not started yet says and opens what the header's Now says (R-#1: stageNextBtn reads now[0], firstStepEnsure is gone)."""
import json
import pathlib
import re
import shutil
import subprocess

import pytest

SHELL = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "shell.js").read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_first_step_button_uses_now_0_when_bom_is_clean_but_proposals_wait(tmp_path):
    fns = "".join(re.search(r"function " + n + r"\(.*?\n\}\n", SHELL, re.S).group(0) for n in ("nextStepOf", "stageNextBtn", "runBusyWhy"))
    now_i = SHELL.index("const nowList")
    now_line = SHELL[now_i:SHELL.index("\n", now_i)]
    state = {"stages": [{"id": "bom", "state": "clean", "primary": True, "next": {"label": "Next: Schematic", "act": "go:sch"}},
                        {"id": "pcb", "state": "not_started", "primary": False, "next": {"label": "Place parts", "act": "go:pcb"}}],
             "now": [{"id": "bom:proposals", "what": "2 proposed parts waiting for your approval", "why": "", "page": "bom", "act": "go:bom", "blocks": False}]}
    script = (
        f"let S={json.dumps(state)};const STAGE_TITLES={{bom:'BOM',pcb:'Layout'}};"
        "const stageOf=id=>S.stages.find(x=>x.id===id);"
        "const btn=(label,o)=>`<button data-to=\"${o.to}\">${label}</button>`;"
        "const pvBusy=null,libBusyNow=()=>'';" + now_line + fns +
        "process.stdout.write(JSON.stringify(stageNextBtn('pcb')));")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    html = json.loads(r.stdout)
    # E2E 20/12 #1: an item with no run is a move, and its button says so; the chip beside it keeps the item's words
    assert "Go to BOM" in html and 'data-to="bom"' in html and "Next: Schematic" not in html
