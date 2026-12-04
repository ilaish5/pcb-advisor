"""W2 round 2: an MPN family in the description is marked when the part was replaced (and not when the BOM still holds the family), other ways of writing the
board size are read, "draft" counts as the text, the Idea page lists the diagram marks, and an Updated claim carries the evidence of the check."""
import pathlib

import pytest

import idea_stale
import serve
import store
import turn_truth

BOARD = {"width_mm": 60.0, "height_mm": 40.0}


def _bom(project, key, mpn):
    new = not any(line["key"] == key for line in store.bom_lines(project))
    store.propose_bom(project, key, {"mpn": mpn, "refs": [key]}, new=new)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


def _idea(project, goal, board=BOARD, shapes=()):
    idea = store.load_idea(project)
    idea["goal"] = goal
    idea["board"] = board
    idea.setdefault("diagram", {"shapes": [], "connectors": [], "frames": []})["shapes"] = list(shapes)
    store.save_idea(project, idea)


def _kinds(project):
    return sorted((m["field"], m["kind"], m["said"]) for m in idea_stale.marks(project))


@pytest.mark.parametrize("goal,said", [("A board with an ME6211 LDO", "ME6211"), ("A board with an ME6211C33 LDO", "ME6211C33"),
                                        ("ldo: me6211c33m5g-n on the input", "ME6211C33M5G-N")])
def test_a_family_of_the_replaced_part_is_marked(empty, goal, said):
    _bom(empty, "U5", "ME6211C33M5G-N")
    _bom(empty, "U5", "AP2112K-3.3TRG1")
    _idea(empty, goal)
    assert ("goal", "part", said) in _kinds(empty)


def test_a_family_the_bom_still_holds_or_a_short_prefix_or_a_current_part_is_not_marked(empty):
    _bom(empty, "U5", "ME6211C33M5G-N")
    _bom(empty, "U5", "AP2112K-3.3TRG1")
    _bom(empty, "U6", "ME6211C50M5G-N")                 # the family is still on the board
    _idea(empty, "An ME6211 LDO and an AP2112K-3.3TRG1")
    assert _kinds(empty) == []
    _idea(empty, "An ME62 thing, 3V3 rail and the 5V0 net")        # fewer than 5 characters / no part number
    assert _kinds(empty) == []


@pytest.mark.parametrize("goal", ["45x35mm board", "45 mm x 35 mm board", "4.5 x 3.5 cm board", "A 45 x 35 mm 4-layer board", "board of 45 by 35 mm"])
def test_every_way_of_writing_a_size_is_read(empty, goal):
    _idea(empty, goal)
    assert any(k == "board size" for _f, k, _s in _kinds(empty)), goal


def test_the_matching_size_in_any_form_is_not_marked(empty):
    _idea(empty, "a 60 mm x 40 mm board, or 6 x 4 cm, or 40x60mm")
    assert _kinds(empty) == []


@pytest.mark.parametrize("text", ["Updated the draft with all your fixes.", "I updated the description everywhere.", "I've synced the idea with the BOM.",
                                  "I updated the block diagram."])
def test_an_updated_claim_is_corrected_while_marks_remain_and_carries_the_evidence(empty, text):
    _bom(empty, "U5", "ME6211C33M5G-N")
    _bom(empty, "U5", "AP2112K-3.3TRG1")
    _idea(empty, "A board with an ME6211 LDO", shapes=[{"id": "s1", "type": "block", "x": 0, "y": 0, "w": 1, "h": 1, "text": "ME6211C33M5G-N"}])
    facts = serve._bom_facts(empty)
    out = turn_truth.fact_lines(text, facts)
    assert out and "ME6211" in out[0] and "checked 2 text(s)" in out[0]
    assert turn_truth.fact_lines("The BOM is fine.", facts) == []


def test_no_marks_no_correction_and_the_idea_page_lists_the_diagram_marks():
    assert turn_truth.stale_correction("Updated the draft.", {"stale": []}) == ""
    js = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views" / "idea.js").read_text(encoding="utf-8")
    assert "function diagStaleHTML" in js and "indexOf('diagram') === 0" in js
    # the first render (ideaHTML) and the poll redraw (updateIdeaContent) both carry the diagram marks. UX 3 (cb7a875, 29/11) moved
    # `draftBarHTML() + diagStaleHTML()` into ideaTopHTML() on purpose, so the test runs both paths instead of counting that source text.
    import json
    import shutil
    import subprocess
    from ui_whole import ui_source
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    body = r"""
S = {idea: {}, idea_stale: {marks: [{field: 'diagram shape s1', kind: 'part', said: 'ME6211C33M5G-N', now: 'no longer in the BOM'}]}};
const first = ideaHTML(null);
const wrap = {innerHTML: ''};
const box = {_ideaSig: {head: ideaHeaderHTML(), reqs: requirementsHTML(), draft: ''},
  querySelector(q) { return q === '.idea-view' ? {} : q === '.idea-draftwrap' ? wrap : q === '.idea-view > .vh' ? null : null; }};
updateIdeaContent(box);
S.idea_stale = {marks: []};
const cleared = ideaTopHTML();
console.log(JSON.stringify({first, redraw: wrap.innerHTML, cleared}));
"""
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as fh:
        fh.write(ui_source("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js", "js/views/idea.js") + body)
    r = subprocess.run([node, fh.name], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert 'data-stale="diagram"' in out["first"] and "Diagram out of date" in out["first"]
    assert 'data-stale="diagram"' in out["redraw"] and "ME6211C33M5G-N" in out["redraw"]
    assert 'data-stale="diagram"' not in out["cleared"]
