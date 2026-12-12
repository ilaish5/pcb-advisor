"""UX 3 (C5 C12): the agent's open questions are answered in place on the Idea page; the next-step line names what is still open."""
import json
import pathlib
import subprocess

import pytest

import serve
from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
IDEA = (REPO / "ui" / "js" / "views" / "idea.js").read_text(encoding="utf-8")
CHAT = (REPO / "ui" / "js" / "chat.js").read_text(encoding="utf-8")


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


def test_server_lists_up_to_three_questions_with_their_choices():
    acts = [{"type": "chat.ask", "question": f"Q{i}?", "options": ["a", "b", "a", ""]} for i in range(4)] + [{"type": "chat.ask", "question": "Draw?"}]
    qs = serve.asks_of(acts)
    assert len(qs) == 3 and qs[0] == {"question": "Q0?", "options": ["a", "b"]}
    assert serve.asks_of([{"type": "chat.ask", "question": "Draw?", "yes": "Y", "no": "N"}]) == [{"question": "Draw?", "options": ["Y", "N"]}]
    assert serve.ask_of([{"type": "chat.ask", "question": "x?", "options": []}]) == {"question": "x?", "yes": "Yes", "no": "No"}
    assert serve.ask_of([{"type": "chat.ask", "question": "x?", "options": ["50 x 50"]}])["options"] == ["50 x 50"]


def _harness():
    return ("const esc = s => String(s), btn = (l, o) => `[${l}|${o.act}|${o.cls || ''}${o.disabled ? '|off' : ''}]`;\n"
            "let S = {}; const nowRecord = id => (S.now || []).find(n => n.id === id) || null; const constraintItems = () => (S.idea.constraints || {}).items || []; const ideaItems = () => S.idea.agreed || []; const descProposed = () => false;\n"
            + _cut(IDEA, "function ideaOpenCount", "function ideaHeaderHTML") + _cut(IDEA, "let ideaPicks", "function draftBarHTML") + "\n")


def test_questions_show_choices_and_the_next_step_names_what_is_open(tmp_path):
    script = _harness() + """
S = {now: [{id: 'idea:waiting', n: 2}], chat: [{role: 'agent', ts: 5, asks: [{question: 'Board size?', options: ['50 x 50', '60 x 40']}, {question: 'Cables?', options: ['USB-C', 'None']}]}],
     idea: {agreed: [{status: 'proposed'}, {status: 'confirmed'}, {status: 'proposed'}]}, idea_draft: {active: true, changes: 4}};
const a = ideaQuestionsHTML(), n = ideaNextHTML();
ideaPicks['5'] = {0: '50 x 50'};
const b = ideaQuestionsHTML();
S.chat.push({role: 'user', ts: 6, text: 'x'});
const after = ideaQuestionsHTML() + '|' + ideaNextHTML();
console.log(JSON.stringify({a, n, b, after}));
"""
    o = _run(script, tmp_path)
    assert "Board size?" in o["a"] and "[50 x 50|idea-q-pick|]" in o["a"] and "|off]" in o["a"] and "2 questions" in o["a"]
    assert "2 questions to answer, Accept the 2 proposed items, then Confirm idea (it saves the draft too)" in o["n"]
    assert "is-picked" in o["b"] and "Send answer|idea-q-send" in o["b"] and "|off]" not in o["b"]
    assert o["after"].startswith("|") and "questions" not in o["after"] and "Accept the 2 proposed items" in o["after"]


def test_chat_quick_replies_use_the_question_choices():
    seg = _cut(CHAT, "function chatSuggestionItems", "if (currentRow().anchor)")
    assert "last.ask.options" in seg and "quick: true" in seg
