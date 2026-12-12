"""UX 4 (C6 C7 C11 C16 C18 C19): one accept model on the Idea page."""
import json
import pathlib
import subprocess

import pytest

import store
from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
IDEA = (REPO / "ui" / "js" / "views" / "idea.js").read_text(encoding="utf-8")
CONS = (REPO / "ui" / "js" / "views" / "constraints.js").read_text(encoding="utf-8")


def _cut(src, start, end):
    i = src.index(start)
    return src[i:src.index(end, i)]


def _run(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_accept_all_keeps_assumptions_by_default_and_takes_them_when_asked(empty):
    store.propose_idea(empty, "Power", "Li-ion", by="agent")
    store.propose_idea(empty, "RF", "868 MHz (assumed)", by="agent")
    store.accept_all_proposed(empty)
    st = {i["topic"]: i["status"] for i in store.load_idea_working(empty)["agreed"]}
    assert st == {"Power": "confirmed", "RF": "proposed"}            # the API default stays fail closed
    store.accept_all_proposed(empty, include_assumed=True)
    assert {i["status"] for i in store.load_idea_working(empty)["agreed"]} == {"confirmed"}


def test_accept_all_also_accepts_proposed_constraints(empty):
    import constraints
    store.propose_idea(empty, "Power", "Li-ion", by="agent")
    idea = store.load_idea_working(empty)
    idea["constraints"] = {"items": [{"id": "holes", "kind": "mounting_hole", "diameter_mm": 3.2, "inset_mm": 3.5, "corners": ["TL", "TR", "BL", "BR"], "by": "agent", "status": "proposed"}]}
    store.save_idea_draft(empty, idea)
    store.accept_all_proposed(empty, include_assumed=True)
    assert [c["status"] for c in constraints.of(store.load_idea_working(empty))] == ["confirmed"]


def test_ui_has_one_primary_action_plain_draft_words_and_constraint_accept(tmp_path):
    assert "include_assumed: true" in IDEA and "act: 'cons-accept'" in CONS and "Accept all (${accept})" in IDEA
    script = ("const esc = s => String(s), btn = (l, o) => `[${l}|${o.kind || ''}|${o.act}]`, tag = (t) => `<${t}>`, dot = () => '';\n"
              "let S = {}; const nowRecord = id => (S.now || []).find(n => n.id === id) || null; const ideaItems = () => S.idea.agreed || []; const descProposed = () => false;\n"
              "const constraintItems = () => (S.idea.constraints || {}).items || []; const ideaOpenAsks = () => null;\n"
              + _cut(IDEA, "function ideaOpenCount", "function ideaHeaderHTML") + _cut(IDEA, "function ideaNextHTML", "const ideaTopHTML")
              + _cut(IDEA, "function draftBarHTML", "function reqRowHTML") + """
S = {now: [{id: 'idea:waiting', n: 2}], idea: {agreed: [{status: 'proposed'}, {status: 'confirmed'}], constraints: {items: [{id: 'h', status: 'proposed'}]}}, idea_draft: {active: true, first: true, changes: 37}};
const a = draftBarHTML(), n = ideaNextHTML(), open = ideaOpenCount();
S.idea.agreed[0].status = 'confirmed'; S.idea.constraints.items[0].status = 'confirmed'; S.now = [];
const b = draftBarHTML(), m = reqTextShown({status: 'confirmed', text: 'Li-ion cell (assumed)'}), k = draftMark('new', true), j = draftMark('new', false);
console.log(JSON.stringify({a, n, open, b, m, k, j}));
""")
    o = _run(script, tmp_path)
    assert o["open"] == 2 and "37" not in o["a"] and "2 proposals to accept" in o["a"] and "Not saved yet" in o["a"]
    assert "Accept the 2 proposed items, then Confirm idea" in o["n"]
    assert "Save keeps it" in o["b"] and "to accept" not in o["b"]
    assert o["m"] == "Li-ion cell (assumed)" and "Accepted" in o["k"] and "Added" in o["j"] and "New" not in o["k"]
