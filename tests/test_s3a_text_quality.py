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
    assert q["chars_per_page"] >= 150 and q["state"] == "poor" and "1 of 10" in q["why"]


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


def _tiny_pdf(texts):
    """A real PDF, one page per entry, written by hand (an empty entry is a blank page); no extractor-specific tricks."""
    objs, kids = [], []
    n = 3 + 2 * len(texts)
    for i, tx in enumerate(texts):
        kids.append(f"{4 + 2 * i} 0 R")
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(texts)} >>")
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, tx in enumerate(texts):
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>")
        body = f"BT /F1 12 Tf 50 700 Td ({tx}) Tj ET" if tx else ""
        objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream")
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs):
        offsets.append(len(out))
        out += f"{i + 1} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer << /Root 1 0 R /Size {len(objs) + 1} >>\nstartxref\n{xref}\n%%EOF\n".encode()


@pytest.mark.parametrize("texts", [["First page words here", "Second page words here"], ["First page words here", ""],
                                   ["First page words here", "Second page words here", "Third page words here"]])
def test_both_extractors_give_the_same_text_chunks_and_the_page_count_matches_them(tmp_path, monkeypatch, texts):
    import shutil
    if not shutil.which("pdftotext"):
        pytest.skip("pdftotext is not installed here")
    data = _tiny_pdf(texts)
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        d.mkdir()
        (d / "x.pdf").write_bytes(data)
    via_pypdf = sources.text_of("x.pdf", folder=a)
    real = pypdf.PdfReader

    def broken(*args, **kw):
        raise RuntimeError("force the pdftotext fallback")
    monkeypatch.setattr(pypdf, "PdfReader", broken)
    via_pdftotext = sources.text_of("x.pdf", folder=b)
    monkeypatch.setattr(pypdf, "PdfReader", real)
    assert len(real(str(a / "x.pdf")).pages) == len(texts)
    assert via_pypdf.count("\f") == via_pdftotext.count("\f") == len(texts) - 1
    for text in (via_pypdf, via_pdftotext):
        assert sources.quality(text)["pages"] == len(text.split("\f")) == len(texts)


def test_a_two_page_drawing_is_two_pages_not_three():
    q = sources.quality(PAGE + "\f" + "stamp")
    assert q["pages"] == 2 and q["state"] == "good"
