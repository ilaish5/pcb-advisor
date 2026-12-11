"""Batch C UI logic, run in node with no DOM (blocks between markers of the UI files). Skipped when node is absent."""
import pathlib
import shutil
import subprocess

import pytest

JS = pathlib.Path(__file__).resolve().parent / "e2e_js"


def _node(name):
    if not shutil.which("node"):
        pytest.skip("node is not available")
    r = subprocess.run(["node", str(JS / name)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, (r.stdout + r.stderr)[-3000:]


def test_c2_make_anyway_words():
    _node("made_anyway_words.js")


def test_c6_place_chip_comes_back_after_a_reload():
    _node("place_seed.js")


def test_c10_save_in_altium_offer():
    _node("save_offer.js")


def test_c5_replace_is_a_visible_action_that_says_hand_moves_are_lost():
    _node("replace_action.js")
