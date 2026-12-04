"""Stream 3a: a cite chip never says more than the server knows (B2 printed page vs PDF page, R6 unreadable file vs missing quote)."""
import json
import pathlib
import subprocess
import sys

import pytest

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


def test_b2_long_quote_on_another_page_is_found_with_both_pages(empty):
    _doc(empty, "ds.pdf", [OTHER, OTHER, "x " + LONG + " y", OTHER])
    r = background.check_one(empty, "ds.pdf", 'p. 2, "%s"' % LONG)
    assert r["status"] == "ok" and r["found_page"] == 3 and r["cited_page"] == 2
    assert "page 3" in r["reason"] and "cited as 2" in r["reason"]


def test_b2_cited_page_past_the_end_still_finds_a_long_quote(empty):
    _doc(empty, "ds.pdf", [OTHER, "x " + LONG])
    r = background.check_one(empty, "ds.pdf", 'p. 64, "%s"' % LONG)
    assert r["status"] == "ok" and r["found_page"] == 2 and r["cited_page"] == 64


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
