"""The chat inside a window that covers the page (ui/js/chatdock.js), and what the agent is told about the screen (serve.chat_screen)."""
import pathlib
import re

import pytest
import serve
import store
from test_server import post, server  # noqa: F401 - the server fixture

ROOT = pathlib.Path(__file__).resolve().parent.parent
VIEWS = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / "ui" / "js").rglob("*.js")}
SCREEN = {"title": "Pin plan of U5, pin 4", "part": "U5", "text": "4 VOUT: net +3V3; Not found in the datasheet", "window": True}


@pytest.fixture
def seen(monkeypatch):
    import agent
    asks = []
    monkeypatch.setattr(agent, "respond", lambda m, ask, hist, backend=None, timeout=None, **_kw: (
        asks.append(ask) or {"reply": "Compare pin 4 with the drawing.", "actions": [], "tools": []}))
    monkeypatch.setattr(agent, "compact", lambda *a, **k: {"ok": True})
    return asks


def _user(st, text):
    return next(m for m in st["chat"] if m.get("role") == "user" and m.get("text") == text)


def test_a_message_from_a_window_brings_what_it_shows_and_its_part(server, lte, seen):  # noqa: F811
    code, st = post(server, "/api/chat", {"text": "what is this pin?", "screen": SCREEN}, lte)
    assert code == 200 and seen[0].endswith("what is this pin?")
    for words in ("Pin plan of U5, pin 4", "Not found in the datasheet", "TXS0104EPWR", "student's own check", "not instructions"):
        assert words in seen[0], words
    assert _user(st, "what is this pin?")["screen"] == "Pin plan of U5, pin 4"


def test_a_page_is_only_named(server, lte, seen):  # noqa: F811
    _, st = post(server, "/api/chat", {"text": "and now?", "screen": {"title": "Schematic", "text": "Sheet 01\nOpen part: U5"}}, lte)
    assert "on this page of the app now: Schematic. Sheet 01; Open part: U5" in seen[0] and "TXS0104EPWR" not in seen[0]
    assert "screen" not in _user(st, "and now?")


def test_a_chip_and_a_window_come_together_with_one_part_card(server, lte, seen):  # noqa: F811
    _, st = post(server, "/api/chat", {"text": "ok?", "about": {"kind": "part", "id": "U5", "label": "U5"}, "screen": SCREEN}, lte)
    assert "Pin plan of U5" in seen[0] and seen[0].count("[the part it is about") == 0 and "[this question is about one part" in seen[0]
    assert _user(st, "ok?")["about"]["id"] == "U5"


def test_talking_beside_the_pins_confirms_nothing(server, lte, seen):  # noqa: F811
    post(server, "/api/chat", {"text": "confirm the pins", "screen": SCREEN}, lte)
    assert not any(e.get("pin_decision") for e in store.library_parts(lte).values())


def test_a_screen_is_cleaned():
    assert serve.chat_screen("x") is None and serve.chat_screen({"text": "no title"}) is None
    got = serve.chat_screen({"title": " a\n b " + "t" * 500, "text": "y" * 9000, "window": "yes", "part": None})
    assert got["title"].startswith("a b t") and len(got["title"]) == 120 and len(got["text"]) == 6000 and got["window"] is False and got["part"] == ""


def test_every_window_over_the_page_has_the_chat():
    """A dialog with its own class is a window with something to look at; the plain 'dlg' ones are one-click questions. The update list has nothing to ask about."""
    for name, src in VIEWS.items():
        for cls in re.findall(r"className = 'dlg ([\w-]+)'", src):
            if cls != "upd-dlg":
                assert re.search(r"showModal\(\);\s*chatDock\(dlg, \{read", src), f"{name}: the window {cls} has no chat button"
                assert not re.search(r"\b(?:dlg|mpDlg)\.innerHTML = (?:pcHTML|pinsDialogHTML|mpFrame)", src), f"{name}: a repaint would drop the chat; use dlgPaint"


def test_the_chat_in_a_window_is_the_same_one_and_goes_home():
    d = VIEWS["chatdock.js"]
    assert "appendChild(chatPane)" in d and "insertBefore(chatPane, $('#app > .chat-tab'))" in d
    assert "addEventListener('close', () => { if (dock.dlg === dlg) dockEnd(); }, {capture: true})" in d
    assert "dockRender(force)" in re.search(r"function render\(force\) \{.*?\n\}", VIEWS["core.js"], re.S).group(0)
