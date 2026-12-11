"""Confusion batch A (docs/CONFUSION-BACKLOG.md rows 7, 9, 10, 11, 1): source-level and endpoint checks."""
import pathlib

REPO = pathlib.Path(__file__).resolve().parent.parent


def _t(rel):
    return (REPO / rel).read_text(encoding="utf-8")


def test_row7_server_error_names_a_real_control_and_the_toast_offers_it():
    serve = _t("scripts/serve.py")
    assert "Help > Report a problem" not in serve
    assert "Settings > Save diagnostic report" in serve
    assert "Save diagnostic report" in _t("ui/js/views/pages.js")           # the control it names exists
    core = _t("ui/js/core.js")
    assert "data.internal" in core and "go('settings')" in core               # one click from the notice
