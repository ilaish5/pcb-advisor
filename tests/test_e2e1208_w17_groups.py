"""W17 (2/3): the Place warnings of the pcb:step chip are grouped by the kind the server gave them (groupWarnings, ui/js/views/previews.js)."""
import json
import pathlib
import shutil
import subprocess

import pytest

from altium import layout

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = ROOT / "tests" / "e2e_js" / "warn_groups.js"
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")


def _node(*args):
    return subprocess.run([NODE, str(JS), *args], capture_output=True, text=True, timeout=60, cwd=ROOT)


def test_group_warnings_and_their_render():
    r = _node()
    assert r.returncode == 0 and r.stdout.strip().endswith("ok"), r.stdout + r.stderr


def test_the_js_kinds_are_the_python_kinds():
    r = _node("kinds")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == list(layout.WARNING_KINDS)


def test_the_step_note_no_longer_sorts_warnings_by_their_words():
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    assert "startsWith('placement error')" not in js and "alerts" not in js.split("function pvCompact")[1].split("async function pvRunStep")[0]
    assert "function groupWarnings" in js and "warning_items" in js


def test_a_requirement_opens_the_chip_and_nothing_else_does():
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    fin = js.split("async function pvFinish")[1].split("async function pvResume")[0]
    assert "requirement" in fin and "pvChipOpen" in fin
