"""UX 2 (C3 C4 C13): repeated turn-log items and chips collapse, plain words for every action kind, a long answer is shown from its first line."""
import json
import pathlib
import subprocess

import pytest

import turn_effects
from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
CHAT = (REPO / "ui" / "js" / "chat.js").read_text(encoding="utf-8")


def _cut(start, end):
    i = CHAT.index(start)
    return CHAT[i:CHAT.index(end, i)]


def _run(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_turn_log_collapses_the_same_change(tmp_path):
    t = turn_effects.text(["idea.propose: x"] * 13 + ["idea.describe"], [])
    assert t.count("added a requirement") == 1 and "(x13)" in t and "changed the description" in t
    assert turn_effects.text(["idea.propose: x"], []).count("added a requirement") == 1 and "(x" not in turn_effects.text(["idea.propose"], [])


def test_turn_log_has_no_raw_action_names():
    t = turn_effects.text(["idea.constrain:add h1 (proposed)", "some.new_kind"], ["idea.constrain: not run. no"])
    assert "idea.constrain" not in t and "some.new_kind" not in t
    assert "proposed a constraint" in t and "some new kind" in t and "proposing a constraint" in t


def test_chips_collapse_and_use_plain_words(tmp_path):
    src = "\n".join([_cut("const CHAT_ACT_LABELS", "/* A chip that names a part"), _cut("function chatActLabel", "/* A refused action"),
                     _cut("const CHAT_ACT_IDEA", "function chatActChip"),       # chatIdeaLink: S1 made the idea chips a link when the idea has changes waiting
                     _cut("function chatActGroupChip", "onAct('chat-act-notes'")])
    script = ("const esc = s => String(s); const chatActChip = (a, c) => 'CHIP:' + chatActLabel(a); const CHAT_ACT_REF = /^bom[.]propose/;\n" + src +
              "\nconst many = chatActsGrouped(Array(13).fill('idea.propose:add r'), {}).map(chatActGroupChip);\n"
              "const one = chatActsGrouped(['idea.constrain:add h1 (proposed; the student confirms with Save)'], {}).map(chatActGroupChip);\n"
              "const mix = chatActsGrouped(['idea.constrain:add h1', 'idea.constrain:add h2', 'library.build'], {}).map(chatActGroupChip);\n"
              "console.log(JSON.stringify({many, one, mix}));")
    out = _run(script, tmp_path)
    assert len(out["many"]) == 1 and "13 requirements proposed" in out["many"][0]
    assert out["one"] == ["CHIP:Constraint added (Save on the Idea page to confirm)"]
    assert "2 constraints proposed" in out["mix"][0] and len(out["mix"]) == 2
    assert not any("idea.constrain" in x or " h1" in x for x in out["many"] + out["one"] + out["mix"])


def test_a_long_newest_answer_is_shown_from_its_first_line(tmp_path):
    src = _cut("function chatFollowTarget", "/* The thread follows its end only")
    script = src + """
const mk = (top, rel) => ({getBoundingClientRect: () => ({top}), compareDocumentPosition: () => rel});
function sc(agentTop, height, users) {
  return {scrollHeight: height, clientHeight: 500, scrollTop: 0, getBoundingClientRect: () => ({top: 0}),
    querySelectorAll: q => q.includes('agent') ? [mk(agentTop, 0)] : users};
}
const long_ = chatFollowTarget(sc(100, 1500, []));
const short_ = chatFollowTarget(sc(1200, 1500, []));
const userLast = chatFollowTarget(sc(100, 1500, [{compareDocumentPosition: () => 0}]));
const userBefore = chatFollowTarget(sc(100, 1500, [{compareDocumentPosition: () => 4}]));
console.log(JSON.stringify({long_, short_, userLast, userBefore}));
"""
    o = _run(script, tmp_path)
    assert o["long_"] == 92 and o["short_"] == 1000 and o["userLast"] == 1000 and o["userBefore"] == 92
