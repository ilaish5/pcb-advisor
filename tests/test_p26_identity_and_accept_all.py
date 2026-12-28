"""P26 (A34, A35): the source URL of the attached datasheet is identity evidence for its datasheet; the bulk pin button says it accepts on the
student's word, not that it checks."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts" / "skills"))
import verify_part  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
MPN = "20021121-00010C4LF"
URL = "https://www.lcsc.com/datasheet/lcsc_datasheet_2304140030_Amphenol-ICC-FCI-20021121-00010C4LF_C2681777.pdf"


def _stub(monkeypatch, head):
    s = verify_part.sources
    monkeypatch.setattr(s, "text_of", lambda ds, folder=None: "x" * 200)
    monkeypatch.setattr(s, "quality", lambda text: {"state": "good", "why": ""})
    monkeypatch.setattr(s, "head_of", lambda ds, folder=None: head)
    monkeypatch.setattr(verify_part.store, "pdir", lambda p: pathlib.Path("."))
    monkeypatch.setattr(verify_part, "_pins_of", lambda p, l: [])      # stops after the identity check


def _sidecar(monkeypatch, url):
    monkeypatch.setattr(verify_part.sources, "_read_meta", lambda path: {"url": url})


def test_url_of_the_attached_file_naming_the_mpn_counts_as_identity(monkeypatch):
    _stub(monkeypatch, "Amphenol FCI connector data sheet")
    _sidecar(monkeypatch, URL)
    r = verify_part._judge("p", {"mpn": MPN, "key": "J3", "refs": ["J3"]}, "a.pdf")
    assert "does not mention" not in r["issues"] and "no pins" in r["issues"]


def test_file_without_a_source_url_keeps_the_warning_even_if_the_line_link_names_the_mpn(monkeypatch):
    _stub(monkeypatch, "Amphenol FCI connector data sheet")
    _sidecar(monkeypatch, None)                        # a file attached by hand
    r = verify_part._judge("p", {"mpn": MPN, "key": "J3", "refs": ["J3"], "datasheet_url": URL}, "a.pdf")
    assert "does not mention" in r["issues"]


def test_file_from_another_part_url_keeps_the_warning(monkeypatch):
    _stub(monkeypatch, "Amphenol FCI connector data sheet")
    _sidecar(monkeypatch, "https://x.com/other_part.pdf")
    r = verify_part._judge("p", {"mpn": MPN, "key": "J3", "refs": ["J3"]}, "a.pdf")
    assert "does not mention" in r["issues"]


def test_bulk_button_says_accept_not_confirm():
    js = (ROOT / "ui" / "js" / "views" / "pins.js").read_text(encoding="utf-8")
    assert "`Accept all (${pinsNum(n)}) without checking`" in js and "Confirm all" not in js
    assert "without a datasheet check" in js
    assert "accepted on your word" in js and "parts'} confirmed" not in js and "Confirm them as drawn" not in js
