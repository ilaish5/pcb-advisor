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


def test_student_lists_in_refusals_say_and_n_more_not_three_dots():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "altium"))
    import bridge
    assert bridge._more([f"C{i}" for i in range(1, 12)], 8) == "C1, C2, C3, C4, C5, C6, C7, C8 and 3 more"
    assert bridge._more(["R1", "R2"], 8) == "R1, R2"
    src = (Path(__file__).resolve().parents[1] / "scripts" / "altium" / "bridge.py").read_text(encoding="utf-8")
    assert "' ...' if len(refs) > 8" not in src and '" ..." if len(undrawn) > 8' not in src


def test_the_one_pin_zip_refusal_says_and_n_more():
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import jlc_upload
    w = jlc_upload._single_pin_words({f"N{i}": f"U1-{i}" for i in range(9)})
    assert w.endswith(" and 5 more.") and "..." not in w
    assert jlc_upload._single_pin_words({"N0": "U1-1"}).endswith("(only U1-1).")
