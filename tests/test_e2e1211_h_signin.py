"""Lane H: Sign In mid-run. (c) the half-placed message has exactly ONE next step and never says close WITHOUT saving."""
import re

import pytest

from scripts.altium import bridge


@pytest.fixture
def refuse(monkeypatch):
    def boom(cmds, **kw):
        raise bridge.BridgeError("closed")
    monkeypatch.setattr(bridge, "run_commands", boom)


@pytest.mark.parametrize("what", ["placed", "routed", "resized", "set up"])
def test_half_message_has_one_next_step(refuse, what):
    err = bridge._half_changed(bridge.BridgeError(bridge.SIGN_IN_OPEN), "p.PrjPcb", "b.PcbDoc", what)
    text = str(err)
    assert isinstance(err, bridge.BoardHalfChanged)
    assert "WITHOUT" not in text and "without saving" not in text.lower().replace("the unsaved", "")
    assert text.count("Click ") + len(re.findall(r"(?i)\bthen click\b|\bclick again\b|\bsign in to\b", text)) == 1
    assert bridge.RELOAD_WORDS in text and "sign in" not in text.split("Altium could not close")[1].lower()
    assert f"half-{what} board" in text


def test_cause_without_advice_is_kept_whole():
    assert bridge._cause_words(bridge.BridgeError("placing stopped.")) == "placing stopped."


def test_blocking_window_cause_loses_its_own_advice():
    out = bridge._cause_words(bridge.BridgeError("Altium has a window open that blocks it (X): close it, then click again."))
    assert "again" not in out and out.startswith("Altium has a window open that blocks it")


def test_sheet_message_one_step(monkeypatch):
    def boom(cmds, **kw):
        raise bridge.BridgeError("closed")
    monkeypatch.setattr(bridge, "run_commands", boom)
    err = bridge._half_sheets(bridge.BridgeError(bridge.SIGN_IN_OPEN), "proj", "p.PrjPcb", ["a.SchDoc"])
    assert str(err).count("Click ") == 1 and "again" not in str(err) and "WITHOUT" not in str(err)
