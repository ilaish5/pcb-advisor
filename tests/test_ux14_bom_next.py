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


def test_bom_next_comes_from_the_servers_now_not_from_browser_special_cases():
    """R-#1: the empty-BOM and library special cases of the old nextStepRaw are gone; the server's now[0] already names the step."""
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    import stages
    empty = {"idea": {"confirmed": True}}
    sts = [stages.idea_stage(empty), stages._stage("bom", "not_started", "No parts yet", next_={"label": "Propose the parts", "act": "go:bom"})]
    now = stages.derive_now(empty, sts, 0)
    assert now and now[0]["page"] == "bom" and now[0]["what"]       # an empty BOM: the step is on the BOM page, said by the server
    assert "nextStepRaw" not in SHELL and "bomLibraryOpen" not in SHELL


def test_agent_wording_rule():
    t = (REPO / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    assert "I've proposed" in t and "names only the cards still waiting" in t
