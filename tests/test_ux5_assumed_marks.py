"""UX 5 (C10, engineer-S1 WRONG 1/2/3): an assumed value stays marked assumed everywhere until the student edits or confirms it."""
import json
import pathlib
import subprocess

import pytest

import constraints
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


def _item(project, topic):
    return next(i for i in store.load_idea_working(project)["agreed"] if i["topic"] == topic)


def test_accept_all_keeps_the_assumed_mark_until_the_student_confirms_or_edits(empty):
    store.propose_idea(empty, "Power", "Li-ion", by="agent")
    store.propose_idea(empty, "RF", "868 MHz (assumed)", by="agent")
    store.propose_idea(empty, "Case", "ABS box (assumed)", by="agent")
    store.accept_all_proposed(empty, include_assumed=True)
    rf = _item(empty, "RF")
    assert rf["status"] == "confirmed" and rf["assumed"] is True and "(assumed)" in rf["text"]
    assert not _item(empty, "Power").get("assumed")
    store.confirm_idea_item(empty, topic="RF")                  # the student's own click on that item
    rf = _item(empty, "RF")
    assert rf["assumed"] is False and rf["text"] == "868 MHz"
    case = next(i for i, it in enumerate(store.load_idea_working(empty)["agreed"]) if it["topic"] == "Case")
    store.update_idea_item(empty, index=case, topic="Case", text="Aluminium box")
    assert _item(empty, "Case")["assumed"] is False


def test_board_size_only_an_assumption_states_is_marked_assumed_not_from_the_text(empty):
    store.propose_idea(empty, "Board", "50 x 50 mm (assumed)", by="agent")
    idea = store.board_from_text(dict(store.load_idea_working(empty)))
    assert idea["board"]["width_mm"] == 50 and idea["board"]["source"] == "assumed"
    store.accept_all_proposed(empty, include_assumed=True)       # accepted in bulk: still the agent's guess
    assert store.board_from_text(dict(store.load_idea_working(empty)))["board"]["source"] == "assumed"
    store.confirm_idea_item(empty, topic="Board")
    assert store.board_from_text(dict(store.load_idea_working(empty)))["board"]["source"] == "text"
    store.set_board_size(empty, 50, 50)                          # the same numbers typed: the student's own now


def test_set_with_the_same_numbers_makes_an_assumed_size_the_students(empty):
    store.propose_idea(empty, "Board", "30 x 20 mm (assumed)", by="agent")
    idea = store.load_idea_working(empty)
    store.save_idea(empty, dict(store.board_from_text(dict(idea))))
    assert store.load_idea(empty)["board"]["source"] == "assumed"
    store.set_board_size(empty, 30, 20)
    assert "source" not in store.load_idea(empty)["board"]


def test_agent_constraint_guess_is_flagged_and_survives_bulk_accept(empty):
    base = {"id": "h1", "kind": "mounting_hole", "diameter_mm": 3.2, "inset_mm": 3.5, "corners": ["BL", "BR", "TL", "TR"]}
    constraints._idea_constrain(empty, {"type": "idea.constrain", "op": "add", "item": dict(base, assumed=True)}, {})
    got = constraints.of(store.load_idea_working(empty))
    assert got[0]["assumed"] is True and got[0]["status"] == "proposed"
    store.accept_all_proposed(empty, include_assumed=True)
    got = constraints.of(store.load_idea_working(empty))
    assert got[0]["status"] == "confirmed" and got[0]["assumed"] is True
    plain = constraints.validate_item(dict(base, by="agent", status="proposed"))
    assert "assumed" not in plain


def test_ui_shows_accepted_assumed_everywhere(tmp_path):
    script = ("const esc = s => String(s), btn = (l, o) => `[${l}|${o.act}]`, tag = (t, k, tip) => `<${t}>`, dot = () => '', icon = () => '';\n"
              "let S = {idea: {}}; const ideaItems = () => []; const descProposed = () => false;\n"
              + _cut(IDEA, "function draftMark", "function descHTML") + "\n"
              + _cut(CONS, "function constraintText", "/* Confirmed constraints") + """
const row = i => reqRowHTML(i, 1);
const a = row({topic: 'RF', text: '868 MHz (assumed)', status: 'confirmed', assumed: true});
const b = row({topic: 'RF', text: '868 MHz', status: 'confirmed', assumed: false});
const c = row({topic: 'RF', text: '868 MHz (assumed)', status: 'proposed', assumed: true});
const d = constraintRowHTML({id: 'h1', kind: 'mounting_hole', diameter_mm: 3.2, inset_mm: 3.5, corners: ['TL'], status: 'confirmed', assumed: true});
const e = constraintRowHTML({id: 'h1', kind: 'mounting_hole', diameter_mm: 3.2, inset_mm: 3.5, corners: ['TL'], status: 'confirmed'});
const f = constraintRowHTML({id: 'h1', kind: 'mounting_hole', diameter_mm: 3.2, inset_mm: 3.5, corners: ['TL'], status: 'proposed', assumed: true});
console.log(JSON.stringify({a, b, c, d, e, f}));
""")
    o = _run(script, tmp_path)
    assert "<Accepted · assumed>" in o["a"] and "(assumed)" in o["a"] and "[Confirm|confirm-req]" in o["a"]
    assert "assumed" not in o["b"] and "Confirm|" not in o["b"]
    assert "<Proposed>" in o["c"] and "(assumed)" in o["c"]
    assert "<Accepted · assumed>" in o["d"] and "[Confirm|cons-accept]" in o["d"]
    assert "assumed" not in o["e"] and "<Proposed · assumed>" in o["f"]
    assert "b.source === 'assumed'" in IDEA and "cur.source !== 'assumed'" in IDEA


def test_constraint_text_plain_corners_and_no_altium_warning_on_idea(tmp_path):
    script = ("const esc = s => String(s), btn = () => '', tag = () => '';\n"
              "let S = {idea: {constraints: {items: [{id: 'h', kind: 'mounting_hole', diameter_mm: 3.2, inset_mm: 3.5, corners: ['BL','BR','TL','TR']}]}}};\n"
              + _cut(CONS, "function constraintItems", "function constraintRowHTML") + "\n"
              + _cut(CONS, "/* Shown on the Layout page", "function constraintsHTML") + """
const two = constraintText({kind: 'mounting_hole', diameter_mm: 3, inset_mm: 4, corners: ['TL', 'TR']});
console.log(JSON.stringify({all4: constraintText(S.idea.constraints.items[0]), two, note: constraintAltiumNoteHTML()}));
""")
    o = _run(script, tmp_path)
    assert o["all4"] == "Mounting holes 3.2 mm (all 4 corners, 3.5 mm from the edges)"
    assert "top left, top right corners" in o["two"]
    assert "Update PCB" in o["note"]
    cons_html = CONS[CONS.index("function constraintsHTML"):]
    assert "Update PCB" not in cons_html.split("async function consPost")[0]
