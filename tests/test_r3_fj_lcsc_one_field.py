"""R3 / F-J (b): bom.json holds one LCSC code per line (27/11: lcsc empty while code was set on 8 lines)."""
import json

import pytest

import store


def _line(project, key, **fields):
    store.propose_bom(project, key, {"refs": [key], "value": "10k", "role": "x", **fields}, new=True)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


@pytest.mark.parametrize("declared,answered", [("", "C25804"), ("C1525", ""), ("C1525", "C25804"), ("", ""), ("C17414", "C17414")])
def test_lcsc_equals_code_on_every_written_line(empty, monkeypatch, declared, answered):
    fields = {"lcsc": declared} if declared else {}
    _line(empty, "R1", **fields)
    if answered:
        store.append(empty, "supply-log.jsonl", {"line": "R1", "supplier": "LCSC", "source": "LCSC", "stock": 10, "code": answered, **({"lcsc": declared} if declared else {})})
    store.bom(empty, write=True)
    rows = json.loads((store.pdir(empty) / "bom.json").read_text(encoding="utf-8"))
    for r in rows:
        assert (r.get("lcsc") or "") == (r.get("code") or "")


def test_a_declared_code_wins_over_the_answered_one():
    out = store._one_lcsc({"key": "R1", "lcsc": "C1", "code": "C2"})
    assert out["lcsc"] == "C1" and out["code"] == "C1"
    assert store._one_lcsc({"key": "R1", "code": "C2"}) == {"key": "R1", "lcsc": "C2", "code": "C2"}
    assert store._one_lcsc({"key": "R1"}) == {"key": "R1"}
