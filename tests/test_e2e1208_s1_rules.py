"""W18: the rail's "N rules differ" and the Rules page count the same rows. A rule the tool covers (tool_covered) is not a difference."""
import json
import pathlib
import shutil
import subprocess

import pytest
import stages

REPO = pathlib.Path(__file__).resolve().parent.parent
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")

DIFF = [
    {"status": "match", "verdict": "same"},
    {"status": "differs", "verdict": "unknown", "tool_covered": True},               # tenting: covered by the tool
    {"status": "missing_on_board", "verdict": "unknown", "tool_covered": True},
    {"status": "differs", "verdict": "unknown"},                                      # a real difference
    {"status": "missing_on_board", "verdict": "unknown"},
    {"status": "differs", "verdict": "tighter_ok"},
    {"status": "differs", "verdict": "safer"},
    {"status": "extra_on_board", "verdict": "unknown"},
    {"status": "differs", "verdict": "below_fab_min", "tool_covered": True},         # below the JLC minimum wins over covered
]


def test_a_tool_covered_row_is_covered_not_a_difference():
    assert stages.rules_result_key({"status": "differs", "verdict": "unknown", "tool_covered": True}) == "covered"
    assert stages.rules_result_key({"status": "differs", "verdict": "below_fab_min", "tool_covered": True}) == "below"
    assert stages.rules_counts(DIFF) == {"below": 1, "differ": 3}


@needs_node
def test_the_rail_and_the_rules_page_count_the_same_rows(tmp_path):
    src = (REPO / "ui" / "js" / "views" / "rules.js").read_text(encoding="utf-8")
    i = src.index("const VERDICT")
    j = src.index("const rulesSegGet")
    script = (src[i:j] + f";process.stdout.write(JSON.stringify(rulesSummary({{diff: {json.dumps(DIFF)}}})));")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    page = json.loads(r.stdout)
    assert {k: page[k] for k in ("below", "differ")} == stages.rules_counts(DIFF)


def test_rules_state_uses_that_one_count(monkeypatch, empty, tmp_path):
    import lineage
    import project as project_mod
    import rules as rules_mod
    from altium import bridge, read_pcbdoc  # noqa: F401
    import altium
    f = tmp_path / "B.PcbDoc"
    f.write_bytes(b"x")
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: f)
    monkeypatch.setattr(altium, "read_pcbdoc", lambda p: {"rules": []})
    monkeypatch.setattr(rules_mod, "diff_rules", lambda *a, **k: DIFF)
    monkeypatch.setattr(rules_mod, "get_jlc_preset", lambda b: {"rules": []})
    monkeypatch.setattr(project_mod, "board", lambda p: {})
    monkeypatch.setattr(bridge, "rules_missing", lambda p: [])
    stages._RULES_MEMO.clear()
    rs = stages.rules_state(empty)
    assert rs["below"] == 1 and rs["differ"] == 3
