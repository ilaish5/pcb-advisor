"""A notice label cut by naShort ends in one ellipsis: never "C5 … …", never a dangling comma before it."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

KIT = (Path(__file__).resolve().parents[1] / "ui" / "js" / "kit.js").read_text(encoding="utf-8")


def _run(js):
    if not shutil.which("node"):
        pytest.skip("node not installed")
    src = re.search(r"const naShort = .*?\n  return cut \+ '…'; };", KIT, re.S).group(0)
    out = subprocess.run(["node", "-e", src + "\n" + js], capture_output=True, text=True, encoding="utf-8", check=True)
    return out.stdout.strip().splitlines()


def test_a_cut_after_an_ellipsis_in_the_text_keeps_one_ellipsis():
    lines = _run("""
      console.log(naShort('Placed 14 of 15 parts; not placed: C1, C3, C5 … and 4 more that have no footprint yet', 34));
      console.log(naShort('Parts not placed: C1, C3, C5, C7, C9, C11, C13, C15, C17', 30));
      console.log(naShort('Short text', 64));""")
    for ln in lines[:2]:
        assert ln.endswith("…") and ln.count("…") == 1 and "..." not in ln, ln
        assert not re.search(r"[,;:]\s*…$", ln), ln
    assert lines[2] == "Short text"
