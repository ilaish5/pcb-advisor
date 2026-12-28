"""Item 5: request paths in Altium's own spelling (long names, backslashes)."""
import ctypes
import random
import sys

import pytest

from altium import bridge


@pytest.mark.skipif(sys.platform != "win32", reason="8.3 names are Windows")
def test_a_short_or_slashed_path_is_sent_long(tmp_path):
    folder = tmp_path / f"a long folder name {random.SystemRandom().randrange(10 ** 6)}"
    folder.mkdir()
    doc = folder / "board file.PcbDoc"
    doc.write_text("x")
    buf = ctypes.create_unicode_buffer(32768)
    assert ctypes.windll.kernel32.GetShortPathNameW(str(doc), buf, len(buf))
    want = bridge.long_path(str(doc))
    assert bridge._field(buf.value) == want and bridge._field(str(doc).replace(chr(92), "/")) == want and "~" not in want[len(str(tmp_path)):]


def test_text_that_is_no_path_is_left_alone():
    for text in ("NET/A", "10mil", "Top Layer", "-3.5", ""):
        assert bridge._field(text) == text
