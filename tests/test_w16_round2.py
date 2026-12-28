"""W16 round 2: a page reference in a form the server does not know is never a read page; the UI runs no page regex of its own."""
import pathlib

import pytest

import background
import sources

Q = "The cathode is marked with a green line on the package"


def _pdf(project, name, pages):
    d = sources.folder_of(project)
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(b"%PDF-1.4 stub")
    (d / (name + ".txt")).write_text("\f".join(pages), encoding="utf-8")


@pytest.mark.parametrize("loc", ['pg. 2, "%s"' % Q, 'pg 2, "%s"' % Q, 'S. 2, "%s"' % Q, '#page=2 "%s"' % Q, 'pag. 2 "%s"' % Q,
                                 'sheet 2, "%s"' % Q, 'page two "%s"' % Q])
def test_an_unknown_page_form_with_a_quote_found_in_the_file_is_file_only_never_ok(empty, loc):
    _pdf(empty, "ds.pdf", ["Page one has the pin table with enough words here", "Second page " + Q])
    r = background.check_one(empty, "ds.pdf", loc)
    assert r["status"] != "ok" and r["page"] is True


def test_a_known_page_form_with_the_quote_on_that_page_is_ok_and_a_heading_is_not_a_page(empty):
    _pdf(empty, "ds.pdf", ["Page one has the pin table with enough words here", "Second page " + Q])
    assert background.check_one(empty, "ds.pdf", 'p. 2, "%s"' % Q)["status"] == "ok"
    r = background.check_one(empty, "ds.pdf", "Pin configuration")
    assert r["page"] is False


def test_the_ui_chip_has_no_page_regex_and_shows_the_server_state():
    src = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "core.js").read_text(encoding="utf-8")
    chip = src[src.index("function chip("):src.index("// chip() escapes again")]
    assert "isPage" not in chip and "pp?" not in chip and "cs.page" in chip


@pytest.mark.parametrize("loc", ['page no. 2 "%s"' % Q, 'pgs 2-3 "%s"' % Q, 'page number 2 "%s"' % Q, '2nd page "%s"' % Q, 'page II "%s"' % Q,
                                 'דף 2 "%s"' % Q, 'sida 2 "%s"' % Q, 'leaf 2 "%s"' % Q, 'folio 2 "%s"' % Q])
def test_any_other_locator_with_a_number_is_file_only_never_ok(empty, loc):
    _pdf(empty, "ds.pdf", ["Page one has the pin table with enough words here", "Second page " + Q])
    r = background.check_one(empty, "ds.pdf", loc)
    assert r["status"] == "file_only" and r["page"] is True


def test_a_plain_file_cite_with_a_quote_in_the_file_stays_ok(empty):
    _pdf(empty, "ds.pdf", ["Page one has the pin table with enough words here", "Second page " + Q])
    assert background.check_one(empty, "ds.pdf", '"%s"' % Q)["status"] == "ok"
