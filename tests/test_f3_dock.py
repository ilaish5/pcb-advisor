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


def test_accept_and_save_one_click():
    assert "act: 'accept-save'" in JS
    body = JS.split("onAct('accept-save'", 1)[1].split("onAct('accept-all'", 1)[0]
    assert "/api/idea/items/accept-all" in body and "/api/idea/draft/save" in body
