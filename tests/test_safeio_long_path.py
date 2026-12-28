"""A save whose final path is 245-259 characters on Windows (LongPathsEnabled = 0) must work: its temp file is longer than it."""
import os
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import safeio  # noqa: E402

PREFIX = "\\\\?\\"


@pytest.mark.skipif(os.name != "nt", reason="the 259-character limit is a Windows one")
@pytest.mark.parametrize("final_len", [232, 244, 247, 255, 259])
def test_atomic_write_text_final_path_near_the_limit(tmp_path, final_len):
    base, name = str(tmp_path), "sheet.json"
    pad = final_len - len(base) - 1 - len(name) - 1
    assert pad > 0
    folder = base + "\\" + "d" * pad
    os.mkdir(PREFIX + folder)
    final = folder + "\\" + name
    assert len(final) == final_len
    safeio.atomic_write_text(final, '{"a": 1}')
    assert pathlib.Path(PREFIX + final).read_text(encoding="utf-8") == '{"a": 1}'
    assert not [n for n in os.listdir(PREFIX + folder) if n.endswith(".tmp")]


def test_short_path_unchanged_and_save_works(tmp_path):
    p = tmp_path / "x.json"
    safeio.atomic_write_text(p, "hi")
    assert p.read_text(encoding="utf-8") == "hi"


@pytest.mark.skipif(os.name != "nt", reason="the 259-character limit is a Windows one")
def test_relative_path_is_judged_by_its_full_length(tmp_path, monkeypatch):
    folder = str(tmp_path) + chr(92) + "r" * (250 - len(str(tmp_path)) - 1)
    os.mkdir(PREFIX + folder)
    monkeypatch.chdir(tmp_path)
    rel = os.path.relpath(folder + chr(92) + "x.json")          # short and relative, 250 characters once resolved
    assert len(rel) < 240 and len(os.path.abspath(rel)) >= 240
    assert str(safeio.long_path(rel)).startswith(PREFIX)
