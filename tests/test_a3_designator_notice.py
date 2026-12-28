"""A3: an unread Texts6 is a notice, never a problem (a problem restores the backup)."""
import pathlib

from altium import layout, pcbdoc

FRESH = pathlib.Path(__file__).resolve().parent / "fixtures" / "altium" / "fresh-4layer.PcbDoc"
FINISHED = FRESH.with_name("finished-board.PcbDoc")


def test_unread_texts_is_a_notice_and_not_a_problem():
    doc = pcbdoc.read_pcbdoc(FRESH)
    assert doc["texts"] is None
    assert layout.verify_layout(doc, []) == []
    notices = layout.verify_notices(doc)
    assert len(notices) == 1 and "designators not read, not checked" in notices[0]


def test_read_texts_give_no_notice():
    doc = pcbdoc.read_pcbdoc(FINISHED)
    assert doc["texts"] is not None      # the reader really read this board's texts; nothing is patched below
    assert layout.verify_notices(doc) == []
