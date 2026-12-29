"""Stream 3a: a cite chip never says more than the server knows (B2 printed page vs PDF page, R6 unreadable file vs missing quote)."""
import json
import pathlib
import subprocess
import sys


sys.path.insert(0, str(pathlib.Path(__file__).parent))
import background  # noqa: E402
import sources  # noqa: E402
from ui_whole import ui_source  # noqa: E402

LONG = "The device operates from a 1.71 V to 3.6 V application supply"
OTHER = "Unrelated filler text that fills the page with enough words"


def _doc(project, name, pages):
    d = sources.folder_of(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(b"%PDF-1.4 stub")
    (d / (name + ".txt")).write_text("\f".join(pages), encoding="utf-8")


def test_b2_long_quote_on_another_page_is_true_and_precise_but_never_ok(empty):
    _doc(empty, "ds.pdf", [OTHER, OTHER, "x " + LONG + " y", OTHER])
    r = background.check_one(empty, "ds.pdf", 'p. 2, "%s"' % LONG)
    assert r["status"] == "file_only" and r["found_page"] == 3 and r["cited_page"] == 2     # frozen W16: ok only on the cited page
    assert r["reason"] == "the quote is in the file on page 3, not on the cited page 2; the cited page was not confirmed"


def test_b2_cited_page_past_the_end_still_says_where_a_long_quote_is(empty):
    _doc(empty, "ds.pdf", [OTHER, "x " + LONG])
    r = background.check_one(empty, "ds.pdf", 'p. 64, "%s"' % LONG)
    assert r["status"] == "file_only" and r["found_page"] == 2 and r["cited_page"] == 64


def test_b2_short_generic_quote_elsewhere_is_not_confirmation(empty):
    _doc(empty, "ds.pdf", [OTHER, "supply is 3.3 V typical", OTHER])
    r = background.check_one(empty, "ds.pdf", 'p. 1, "3.3 V"')
    assert r["status"] == "file_only" and "too short" in r["reason"]


def test_b2_quote_nowhere_in_the_file_is_still_not_found(empty):
    _doc(empty, "ds.pdf", [OTHER, OTHER])
    r = background.check_one(empty, "ds.pdf", 'p. 1, "%s"' % LONG)
    assert r["status"] == "not_found" and "whole file" in r["reason"]


def test_b2_blank_cited_page_and_quote_nowhere_is_not_a_verdict(empty):
    _doc(empty, "ds.pdf", ["", OTHER])
    assert background.check_one(empty, "ds.pdf", 'p. 1, "%s"' % LONG)["status"] == "file_only"


def test_b2_quote_on_the_cited_page_is_unchanged(empty):
    _doc(empty, "ds.pdf", [OTHER, LONG])
    r = background.check_one(empty, "ds.pdf", 'p. 2, "%s"' % LONG)
    assert r["status"] == "ok" and "found_page" not in r


def test_r6_unreadable_file_is_its_own_status(empty, monkeypatch):
    _doc(empty, "ds.pdf", [OTHER])
    def boom(*a, **k):
        raise sources.UnreadableDocument("ds.pdf is encrypted and could not be read")
    monkeypatch.setattr(sources, "text_of", boom)
    r = background.check_one(empty, "ds.pdf", 'p. 1, "%s"' % LONG)
    assert r["status"] == "unreadable"
    assert background.check_one(empty, "none.pdf", '"x"')["status"] in ("missing_file", "unreadable")


def _chips(tmp_path, items):
    js = ui_source("js/kit.js", "js/core.js") + (
        "S = {sources: [{name: 'ds.pdf'}]};\n"
        f"const items = {json.dumps(items)};\n"
        "const out = {};\n"
        "for (const [k, it] of Object.entries(items)) { fmtCites = {state: 'done', items: {['ds.pdf|' + (it.where || 'p. 2')]: it}};"
        " out[k] = chip('ds.pdf', it.where || 'p. 2'); }\n"
        "console.log(JSON.stringify(out));")
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    p = subprocess.run(["node", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


def test_r6_every_status_reaches_the_student_as_text_that_is_true(tmp_path):
    out = _chips(tmp_path, {
        "ok": {"status": "ok", "page": True, "reason": "quote found on page 2"},
        "moved": {"status": "file_only", "page": True, "found_page": 71, "cited_page": 64, "reason": "the quote is in the file on page 71, not on the cited page 64; the cited page was not confirmed"},
        "file_only": {"status": "file_only", "page": True, "reason": "x"},
        "not_found": {"status": "not_found", "page": True, "reason": "quote nowhere"},
        "unreadable": {"status": "unreadable", "page": True, "reason": "could not read ds.pdf: encrypted"},
        "missing": {"status": "missing_file", "page": True, "reason": "ds.pdf is not in Sources"},
        "weird": {"status": "something_new", "page": True},
    })
    assert "quote not found" in out["not_found"]
    for k in ("unreadable", "missing", "weird", "ok", "moved", "file_only"):
        assert "quote not found" not in out[k], k
    assert "file could not be read" in out["unreadable"] and "could not be read, so the quote was not checked" in out["unreadable"]
    assert "no such file in this project" in out["missing"]       # 20/12: plain words, not the tool status "file not in Sources"
    assert "not checked" in out["weird"]
    assert "file only · quote is on p. 71 of the file" in out["moved"] and "cite-file" in out["moved"] and "cite-ok" not in out["moved"] and "✓" not in out["moved"]
