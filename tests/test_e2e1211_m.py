"""Lane M (final student E2E, S1-S2 confusions): one test per item, JS run in node where it is behaviour."""
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = ROOT / "tests" / "e2e_js"
UI = ROOT / "ui" / "js"


def _node(name):
    if not shutil.which("node"):
        pytest.skip("node is not available")
    r = subprocess.run(["node", str(JS / name)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]


def test_m1_altium_notice_sits_by_the_gated_button():
    _node("m_gate.js")
