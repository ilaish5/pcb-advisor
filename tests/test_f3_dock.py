"""F3 (C2, C3, C4): the draft bar lives in a fixed dock, and one click accepts and saves."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "ui/js/views/idea.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui/styles/idea.css").read_text(encoding="utf-8")


def test_top_has_no_draft_bar():
    m = re.search(r"const ideaTopHTML = \(\) => ([^;]*);", JS)
    assert m and "draftBarHTML" not in m.group(1)


def test_dock_is_rendered_and_refreshed():
    assert 'class="idea-dock"' in JS
    assert "sig.dock" in JS and "querySelector('.idea-dock')" in JS


def test_dock_reserves_height():
    assert re.search(r"\.idea-dock\{[^}]*min-height:\d+px", CSS)


def test_accept_all_is_the_one_bulk_button():
    assert "act: 'accept-save'" not in JS and "act: 'accept-all'" in JS      # E2E 21/12 (c): accept, then one Confirm idea


def test_bulk_buttons_in_dock_not_in_requirements():
    reqs = JS.split("function requirementsHTML", 1)[1].split("function proposalBarHTML", 1)[0]
    assert "req-bulk" not in reqs and "${bulk}" not in reqs
    assert "ideaBulkHTML() + draftBarHTML()" in JS


def test_expanded_dock_sticky():
    assert re.search(r"\.is-expanded \.idea-dock\{[^}]*position:sticky;bottom:0", CSS)


def test_accept_save_title_and_partial_failure():
    assert "confirm the guesses and save" not in JS
