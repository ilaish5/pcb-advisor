"""Review defect 4 (W18): rules missing from the PcbDoc are one count on the rail and on the page; the page never says "matches" beside it."""
import json
import pathlib
import shutil

import pytest
import stages

REPO = pathlib.Path(__file__).resolve().parent.parent
RULES = (REPO / "ui" / "js" / "views" / "rules.js").read_text(encoding="utf-8")
KIT = (REPO / "ui" / "js" / "kit.js").read_text(encoding="utf-8")


def _header_meta(rd, tmp_path):
    import subprocess
    i, j = RULES.index("const VERDICT"), RULES.index("const rulesSegGet")
    k = RULES.index("function rulesHeader"),
    k0 = RULES.index("function rulesHeader")
    k1 = RULES.index("\n}\n", k0) + 3
    m0 = KIT.index("function metaLine")
    m1 = KIT.index("\n}\n", m0) + 3
    script = ("const kesc=s=>String(s);const icon=()=>'';const q=()=>'';const PROJECT='p';const esc=kesc;const pvStepBtn=()=>'';const menu=()=>'';"
              "const vhNext=()=>undefined;const viewHeader=o=>o.meta;"
              + RULES[i:j] + KIT[m0:m1] + RULES[k0:k1]
              + f";process.stdout.write(JSON.stringify(rulesHeader({json.dumps(rd)})));")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_page_does_not_say_the_board_matches_while_rules_are_missing_from_the_pcbdoc(tmp_path):
    base = {"linked_pcb": "B.PcbDoc", "preset": {"rules": []}, "diff": [{"status": "match", "verdict": "same"}]}
    assert "Your board matches the preset" in _header_meta(dict(base, missing_in_pcb=[]), tmp_path)
    meta = _header_meta(dict(base, missing_in_pcb=["Width"]), tmp_path)
    assert "missing from the PcbDoc" in meta and "Your board matches the preset" not in meta


def test_the_rail_counts_the_same_missing_rules_as_not_clean(monkeypatch):
    monkeypatch.setattr(stages, "rules_state", lambda p: {"linked": True, "below": 0, "differ": 0, "missing_in_pcb": ["Width"]})
    monkeypatch.setattr(stages, "_skipped_rules", lambda p: [])
    st = stages.rules_stage("x")
    assert st["state"] == "issues" and "missing from the PcbDoc" in st["reason"] and st["open"] == 1
