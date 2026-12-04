"""R8: a scan with a text cover page and empty pages after it is not "good"; a readable datasheet (blank pages included) still is."""
import json
import pathlib
import sys

import pypdf
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sources  # noqa: E402

COVER = ("STM32F103C8 datasheet cover. " * 14)[:340]
PAGE = "Pin configuration. The device operates from a 2.0 V to 3.6 V supply and has forty eight pins in total. " * 8


def test_cover_page_plus_nineteen_empty_pages_is_poor():
    q = sources.quality("\f".join([COVER] + [""] * 19))
    assert len(COVER) == 340 and q["pages"] == 20 and q["readable_pages"] == 1
    assert q["state"] == "poor" and q["why"]


def test_long_cover_plus_empty_pages_is_poor_even_with_many_characters_a_page():
    q = sources.quality("\f".join([PAGE * 3] + [""] * 9))        # average well above 150 characters a page, 1 page of 10 readable
    assert q["chars_per_page"] >= 150 and q["state"] == "poor" and "1 of 9" in q["why"]


@pytest.mark.parametrize("pages", [
    [PAGE] * 8,
    [PAGE, PAGE, "", PAGE, PAGE, "", PAGE, PAGE, PAGE, PAGE],     # two intentionally blank pages
    [PAGE, "", PAGE, "", PAGE, ""],                                # exactly half
    [PAGE] * 2,
])
def test_a_readable_datasheet_stays_good(pages):
    assert sources.quality("\f".join(pages))["state"] == "good"


def test_real_pdf_built_with_pypdf_goes_through_the_real_extractor(tmp_path):
    w = pypdf.PdfWriter()
    for _ in range(20):
        w.add_blank_page(width=595, height=842)
    d = tmp_path / "s"
    d.mkdir()
    w.write(str(d / "blank.pdf"))
    assert sources.quality(sources.text_of("blank.pdf", folder=d))["state"] == "none"


def test_a_stored_record_from_the_old_rule_is_recomputed(tmp_path):
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4 stub")
    (tmp_path / "scan.pdf.txt").write_text("\f".join([PAGE * 3] + [""] * 9), encoding="utf-8")
    sources._quality_path(pdf).write_text(json.dumps({"pages": 1, "state": "good"}), encoding="utf-8")   # written before the fix: no "v"
    assert sources.text_state(pdf) == "poor"
    sources._record_quality(pdf)
    assert json.loads(sources._quality_path(pdf).read_text())["state"] == "poor"


@pytest.mark.parametrize("pages", [[PAGE, PAGE], [PAGE, PAGE, PAGE], [PAGE, "stamp", PAGE]])
def test_pypdf_style_and_pdftotext_style_text_give_the_same_count_and_rating(pages):
    a, b = sources.quality("\f".join(pages)), sources.quality("\f".join(pages) + "\f")
    for k in ("pages", "readable_pages", "state"):
        assert a[k] == b[k], k


def test_a_two_page_drawing_from_pdftotext_is_not_counted_as_three_pages():
    q = sources.quality(PAGE + "\f" + "stamp" + "\f")
    assert q["pages"] == 2 and q["state"] == "good"
