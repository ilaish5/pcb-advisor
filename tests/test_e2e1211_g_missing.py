"""G-#6: the 'the role names N parts but there are M' warning is answered with one click: a normal BOM proposal card for the
missing refs (same line, so same value/package; refs = the next free refs of that prefix). Never for named refs; no count, no button."""
import pathlib

import pytest

import role_refs
import store

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_missing_count_is_what_the_finding_says():
    a = {"key": "R1", "role": "CC1/CC2 pull-downs", "refs": ["R1"]}
    assert role_refs.missing_count(a, [a]) == 1
    b = {"key": "L1", "role": "3x ferrite beads", "refs": ["L1"]}
    assert role_refs.missing_count(b, [b]) == 2
    assert role_refs.finding(b, [b]).count("names 3 parts") == 1


def test_no_count_no_missing():
    assert role_refs.missing_count({"key": "R1", "role": "pull-up", "refs": ["R1"]}, []) == 0
    assert role_refs.missing_count({"key": "U1", "role": "CC1/CC2 pull-downs", "refs": ["U1"]}, []) == 0


def _line(project, key, role, refs, prefix_value="5.1k"):
    store.propose_bom(project, key, {"mpn": "", "refs": refs, "value": prefix_value, "role": role}, new=True)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


@pytest.mark.parametrize("key,role,refs,value,added", [
    ("R1", "CC1/CC2 pull-downs", ["R1"], "5.1k", ["R2"]),
    ("C7", "3x decoupling caps", ["C7"], "100nF", ["C1", "C2"]),      # next FREE refs of the prefix, whatever they are
])
def test_propose_missing_makes_a_normal_pending_card(empty, key, role, refs, value, added):
    _line(empty, key, role, refs, value)
    assert store.bom(empty, write=False)[0]["role_missing"] == len(added)
    rec = store.propose_missing_refs(empty, key)
    assert rec["status"] == "pending" and rec["line"] == key and not rec.get("new")
    assert rec["changes"]["refs"] == refs + added and "value" not in rec["changes"]
    assert store.bom(empty, write=False)[0]["refs"] == refs             # nothing applied until the student approves
    store.decide(empty, rec["id"], "approved")
    line = store.bom(empty, write=False)[0]
    assert line["refs"] == refs + added and line["value"] == value and not line["role_finding"] and not line["role_missing"]


def _pending(project, key, role, refs, value):
    store.propose_bom(project, key, {"mpn": "", "refs": refs, "value": value, "role": role}, new=True)
    return store.proposals(project)[-1]


def test_a_pending_card_with_the_warning_gets_one_merged_card(empty):
    first = _pending(empty, "R1", "CC1/CC2 pull-downs", ["R1"], "5.1k")
    card = [p for p in store.proposals(empty) if p["id"] == first["id"]][0]
    assert card["role_finding"] and card["role_missing"] == 1
    rec = store.propose_missing_refs(empty, "R1")
    pend = [p for p in store.proposals(empty) if p["status"] == "pending"]
    assert [p["id"] for p in pend] == [rec["id"]]                       # ONE card: the first one is replaced
    assert rec["new"] and rec["changes"]["refs"] == ["R1", "R2"] and rec["changes"]["value"] == "5.1k"
    assert not pend[0].get("role_finding") and pend[0].get("role_missing", 0) == 0


def test_the_card_shows_the_same_button():
    chat = (ROOT / "ui/js/chat.js").read_text(encoding="utf-8")
    seg = chat[chat.index("p.role_finding ?"):][:700]
    assert "p.role_missing" in seg and "Propose the missing refs" in seg and "bom-propose-missing" in seg


def test_nothing_missing_is_an_honest_error(empty):
    _line(empty, "R1", "pull-up", ["R1"])
    with pytest.raises(ValueError):
        store.propose_missing_refs(empty, "R1")


def test_the_button_is_in_the_part_panel_and_calls_the_server():
    insp = (ROOT / "ui/js/views/inspector.js").read_text(encoding="utf-8")
    seg = insp[insp.index("l.role_finding ?"):][:700]
    assert "l.role_missing" in seg and "Propose the missing refs" in seg and "bom-propose-missing" in seg
    srv = (ROOT / "scripts/serve.py").read_text(encoding="utf-8")
    assert '"/api/bom/propose-missing"' in srv
    assert "bom-propose-missing" in (ROOT / "ui/js/views/bom.js").read_text(encoding="utf-8")
