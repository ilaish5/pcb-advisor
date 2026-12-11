"""Lane F (live run 12/12 night): S1-b, W15-b, stale agent findings, C10."""
import json
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
JS = REPO / "ui" / "js"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _run(script, tmp_path):
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@needs_node
def test_s1b_layout_notice_area_shows_the_header_now(tmp_path):
    shell = (JS / "shell.js").read_text(encoding="utf-8")
    i = shell.index("/* ---------- THE one Now (S1)")
    j = shell.index("\n}\n", shell.index("function nowHeaderHTML")) + 3
    now = [{"id": "stage:pcb", "what": "Fix the board", "why": "2 unrouted", "page": "pcb", "act": "go:pcb", "blocks": True, "tone": "bad"}]
    stubs = ("const STAGE_TITLES={pcb:'Layout'};const esc=s=>String(s);const btn=()=>'';const menu=()=>'';"
             f"let S={{now:{json.dumps(now)}}};")
    o = _run(stubs + shell[i:j] + ";process.stdout.write(JSON.stringify({a:nowTopChip('pcb'),b:nowTopChip('bom')}));", tmp_path)
    assert o["a"]["label"] == "Fix the board" and o["a"]["tone"] == "bad" and o["b"] is None
    assert "nowTopChip('pcb')" in (JS / "views" / "previews.js").read_text(encoding="utf-8")
