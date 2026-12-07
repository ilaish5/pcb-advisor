"""UX 13 (C23 C24 C39 C29): a file notice is not a failed step, warning names use plain labels, a failed step badge says why, a bad quote says so."""
import json
import pathlib
import subprocess

import pytest

from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
CHAT = (REPO / "ui" / "js" / "chat.js").read_text(encoding="utf-8")
CORE = (REPO / "ui" / "js" / "core.js").read_text(encoding="utf-8")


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


def _notice_src():
    """The notice code with what P18 (A12) put under it: chatNoticeHTML now asks chatIsHe (Settings > Language, else the reply's letters)."""
    return ("const esc = s => String(s);\nconst CONFIG = {user: {language: 'auto'}};\n" + _cut("function chatIsHe", "const CHAT_DONE_HE")
            + _cut("const CHAT_FILE_NOTICE", "/* A refused action"))


def test_file_notice_is_neutral_and_not_counted_as_failed(tmp_path):
    script = (_notice_src() + """
const note = "changed while the agent worked, and none of the agent's own write calls names them, so the writer is unknown (nobody is blamed): docs/a.md, docs/b.md; left exactly as they are, nothing was reverted or deleted";
const sys = "the agent edited system files: x.py (Edit); they were restored";
const sp = chatRefusedSplit([note, sys, 'altium.run_drc: not run']);
console.log(JSON.stringify({n: sp.notices.length, f: sp.fails.length, html: chatNoticeHTML(note)}));
""")
    o = _run(script, tmp_path)
    assert o["n"] == 1 and o["f"] == 2
    assert "failed" not in o["html"] and "not part of your board" in o["html"] and "docs/a.md, docs/b.md" in o["html"] and "left exactly" not in o["html"]


def test_failed_step_badge_says_what_failed(tmp_path):
    src = _cut("function chatToolsFailLine", "/* A refused action")
    out = _run(src + """
console.log(JSON.stringify([chatToolsFailLine([{t: 'Working with the documents', st: 'bad', raw: 'Running sources.py text P BME280.pdf'}, {t: 'x', st: 'bad'}, {t: 'y', st: 'ok'}]), chatToolsFailLine([{t: 'y', st: 'ok'}])]));""", tmp_path)
    assert out[0] == "2 steps failed: working with the documents (BME280.pdf)" and out[1] == ""


def test_source_wiring():
    assert "chatWarnHTML(g.a.split(" not in CHAT and CHAT.count("chatWarnHTML(chatActLabel(g.a.split(") == 2
    assert "const nRef = fails.length" in CHAT
    assert "label: 'quote not found'" in CORE and "where + ' · ' + cs.label" in CORE


def test_new_file_notice_is_neutral_and_follows_the_reply_language(tmp_path):
    o = _run(_notice_src() + """
const note = "Other files changed while the agent worked (not part of your board): docs/a.md. Nothing was changed back or deleted; nothing is needed from you";
const sp = chatRefusedSplit([note]);
console.log(JSON.stringify({n: sp.notices.length, f: sp.fails.length, en: chatNoticeHTML(note, 'Hello'), he: chatNoticeHTML(note, 'שלום, מה שלומך')}));
""", tmp_path)
    assert o["n"] == 1 and o["f"] == 0
    assert "docs/a.md" in o["en"] and "needed from you" in o["en"] and "Nothing was changed back" in o["en"]
    assert "קבצים אחרים" in o["he"] and "docs/a.md" in o["he"] and "Nothing" not in o["he"]
