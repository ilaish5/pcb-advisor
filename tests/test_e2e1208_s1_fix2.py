"""Review defect 2: the first-step button on a page not started yet says and opens what the header's Now says."""
import json
import pathlib
import shutil
import subprocess

import pytest

SHELL = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "shell.js").read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_first_step_button_uses_now_0_when_bom_is_clean_but_proposals_wait(tmp_path):
    i = SHELL.index("function firstStepEnsure")
    j = SHELL.index("\n}\n", i) + 3
    now_i = SHELL.index("const nowList")
    now_line = SHELL[now_i:SHELL.index("\n", now_i)]
    state = {"stages": [{"id": "bom", "state": "clean", "primary": True, "next": {"label": "Next: Schematic", "act": "go:sch"}},
                        {"id": "pcb", "state": "not_started", "primary": False, "next": {"label": "Place parts", "act": "go:pcb"}}],
             "now": [{"id": "bom:proposals", "what": "2 proposed parts waiting for your approval", "why": "", "page": "bom", "act": "go:bom", "blocks": False}]}
    script = (
        f"let S={json.dumps(state)};const STAGE_TITLES={{bom:'BOM',pcb:'Layout'}};"
        "const stageOf=id=>S.stages.find(x=>x.id===id);"
        "const btn=(label,o)=>`<button data-to=\"${o.to}\">${label}</button>`;"
        + now_line + SHELL[i:j] +
        ";let html='';const c={querySelectorAll:()=>[],querySelector:s=>s==='.vh-next'?{insertAdjacentHTML:(w,h)=>{html=h;}}:null};"
        "firstStepEnsure(c,'pcb');process.stdout.write(JSON.stringify(html));")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    html = json.loads(r.stdout)
    assert "2 proposed parts waiting" in html and 'data-to="bom"' in html and "Next: Schematic" not in html
