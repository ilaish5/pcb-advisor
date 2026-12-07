"""P21 (A4, A15): a direct write of notes.md is a change the turn names; the file notice shows the changed path (not folded away)."""
import json
import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import turn_effects
from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
CHAT = (REPO / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
SERVE = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")


def test_notes_write_is_named_in_the_turn_line():
    en = turn_effects.text(["notes.write: notes.md"], [])
    assert "Changed in this turn" in en and "notes.md" in en
    assert "notes.md" in turn_effects.text(["notes.write: notes.md"], [], lang="he")


def _serve(monkeypatch, tmp_path):
    import serve
    monkeypatch.setattr(serve.model, "project_dir", lambda project: tmp_path)
    return serve


def _write_call(path):
    return {"tool": "Write", "input": {"file_path": str(path)}}


def test_notes_write_needs_a_change_and_the_agents_own_call(monkeypatch, tmp_path):
    serve = _serve(monkeypatch, tmp_path)
    notes = tmp_path / "notes.md"
    notes.write_text("old", encoding="utf-8")
    before = serve._notes_digest("p")
    stream = lambda calls: {"usage": {"calls": calls, "stream": True}}
    assert serve._notes_written("p", before, stream([_write_call(notes)])) == []            # nothing changed
    notes.write_text("new", encoding="utf-8")
    assert serve._notes_written("p", before, stream([_write_call(notes)])) == ["notes.write: notes.md"]
    assert serve._notes_written("p", before, stream([_write_call(tmp_path / "other.md")])) == []      # the student's own edit / Decision Log entry
    assert serve._notes_written("p", before, stream([])) == []
    assert serve._notes_written("p", before, stream([{"tool": "Bash", "input": {"command": "echo hi >> notes.md"}}])) == ["notes.write: notes.md"]
    assert serve._notes_written("p", before, {}) == ["notes.write: notes.md"]                 # no usable record of the calls: the hash decides


def test_notes_created_by_the_agent_counts(monkeypatch, tmp_path):
    serve = _serve(monkeypatch, tmp_path)
    before = serve._notes_digest("p")
    (tmp_path / "notes.md").write_text("x", encoding="utf-8")
    assert serve._notes_written("p", before, {"usage": {"calls": [_write_call(tmp_path / "notes.md")]}}) == ["notes.write: notes.md"]


def test_all_three_agent_runs_check_notes():
    assert SERVE.count("_notes_written(proj, notes_before, res)") == 3 and SERVE.count("notes_before = _notes_digest(proj)") == 3


def test_notes_chip_is_an_opener_and_the_route_serves_notes(tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    i = CHAT.index("const CHAT_ACT_LABELS")
    src = "const esc = s => String(s);\n" + CHAT[i:CHAT.index("function chatActGroupChip", i)] + CHAT[CHAT.index("function chatActLabel"):CHAT.index("/* A notice about files")] + """
console.log(JSON.stringify(chatActChip('notes.write: notes.md', 'ok', 'notes.write: notes.md')));
"""
    (tmp_path / "t.js").write_text(src, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    html = json.loads(r.stdout)
    assert html.startswith("<button") and 'data-act="chat-act-notes"' in html and "Written in notes.md" in html
    assert "onAct('chat-act-notes'" in CHAT and "fileType: 'notes'" in CHAT
    assert "ft === 'notes'" in (REPO / "ui" / "js" / "viewer.js").read_text(encoding="utf-8") and 'path == "/api/notes"' in SERVE


def test_file_notice_shows_the_path_outside_a_fold(tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    i = CHAT.index("const CHAT_FILE_NOTICE")
    j = CHAT.index("function chatIsHe")
    src = ("const esc = s => String(s); const CONFIG = {user: {language: 'auto'}};\n" + CHAT[j:CHAT.index("\n}\n", j) + 3]
           + CHAT[i:CHAT.index("/* The red mark", i)] + """
const note = "Other files changed while the agent worked (not part of your board): docs/a8-probe.md. Nothing was changed back or deleted; nothing is needed from you";
console.log(JSON.stringify(chatNoticeHTML(note, 'Hello')));
""")
    (tmp_path / "t.js").write_text(src, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    html = json.loads(r.stdout)
    assert "docs/a8-probe.md" in html and "<details" not in html and "left exactly" not in html
