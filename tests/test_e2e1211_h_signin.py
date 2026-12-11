"""Lane H: Sign In mid-run. (c) the half-placed message has exactly ONE next step and never says close WITHOUT saving."""
import re

import pytest

from altium import bridge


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


# ---- (a) the run waits for a blocking window between steps ----
import serve  # noqa: E402
from test_chat_turns import call, server  # noqa: E402, F401
from test_step_buttons import BUILT, IMPORTED, PLACED, spy, world  # noqa: E402, F401


@pytest.fixture
def modal(monkeypatch):
    m = {"now": "", "polls": 0, "on_poll": None}
    monkeypatch.setattr(serve, "MODAL_WAIT_S", 0.01)

    def now():
        m["polls"] += 1
        if m["on_poll"]:
            m["on_poll"](m)
        return m["now"]
    monkeypatch.setattr(bridge, "modal_now", now)
    return m


def test_modal_before_a_step_waits_then_runs_by_itself(empty, world, modal):
    modal["now"] = bridge.SIGN_IN_OPEN
    seen = []

    def on_poll(m):
        st = serve.step_status(empty)
        if st.get("waiting"):
            seen.append((st["waiting"], st["progress"]["text"]))
            if len(seen) == 3:
                m["now"] = ""                   # the student signed in
    modal["on_poll"] = on_poll
    code, body, _ = serve.run_step_button(empty, None, "place", {})
    assert code == 200 and "error" not in body
    assert [n for n, _, _ in world["log"]] == ["place_pcb"]
    assert len(seen) == 3 and seen[0][0] == seen[0][1]
    assert seen[0][0].startswith("Altium opened its Sign In window: sign in (or choose to work offline). I'll continue by myself when it closes.")
    assert "waiting" not in serve.step_status(empty)


def test_a_step_that_comes_back_with_the_refusal_is_run_again_after_the_window_closed(empty, world, monkeypatch, modal):
    calls = []
    good = bridge.place_pcb

    def flaky(project, *a, **k):
        calls.append(1)
        if len(calls) == 1:
            modal["now"] = bridge.SIGN_IN_OPEN
            raise bridge.BridgeError(bridge.SIGN_IN_OPEN)       # refused before anything was written
        return good(project, *a, **k)
    monkeypatch.setattr(bridge, "place_pcb", flaky)
    modal["on_poll"] = lambda m: m.update(now="") if m["polls"] > 3 else None
    code, body, _ = serve.run_step_button(empty, None, "place", {})
    assert code == 200 and "error" not in body and len(calls) == 2


def test_after_writes_a_placement_is_not_run_again(empty, world, monkeypatch, modal):
    calls = []

    def half(project, *a, **k):
        calls.append(1)
        raise bridge.BoardHalfChanged(bridge._cause_words(bridge.BridgeError(bridge.SIGN_IN_OPEN)) + " " + bridge._discard_words("placed"))
    monkeypatch.setattr(bridge, "place_pcb", half)
    code, body, _ = serve.run_step_button(empty, None, "place", {})
    assert code == 400 and len(calls) == 1 and body["error"].count("Click ") == 1


def test_stop_during_the_wait_ends_the_run_cleanly(empty, world, modal):
    modal["now"] = bridge.SIGN_IN_OPEN
    modal["on_poll"] = lambda m: serve.step_stop(empty) if serve.step_status(empty).get("waiting") else None
    code, body, _ = serve.run_step_button(empty, None, "place", {})
    assert code == 200 and body["stopped"] is True and world["log"] == []
    st = serve.step_status(empty)
    assert st["running"] is False and "waiting" not in st and not serve.STEP_LOCK.locked()


def test_a_wait_never_fails_on_its_own_timeout(empty, world, modal):
    modal["now"] = bridge.SIGN_IN_OPEN
    modal["on_poll"] = lambda m: m.update(now="") if m["polls"] > 60 else None
    code, body, _ = serve.run_step_button(empty, None, "place", {})
    assert code == 200 and "error" not in body and modal["polls"] > 60


def test_b_sign_in_episodes_are_counted_once_per_window(monkeypatch):
    monkeypatch.setattr(bridge, "SIGN_IN_SEEN", {"episodes": 0, "open": False, "loaded": True})      # counting only: no stored count folded in
    for said in ("", bridge.SIGN_IN_OPEN, bridge.SIGN_IN_OPEN, "", bridge.SIGN_IN_OPEN):
        bridge.note_sign_in(said)
    assert bridge.sign_in_episodes() == 2


def _signin_line(tmp_path, episodes, windows=True):
    import doctor
    from test_doctor import FakeProbe
    p = FakeProbe(tmp_path, windows=windows, sign_in_episodes=lambda: episodes)
    return [c for c in doctor.run(p)["checks"] if c["id"] == "altium-signin"]


def test_b_check_line_only_after_sign_in_was_seen_again_and_again(tmp_path):
    assert _signin_line(tmp_path, 0) == [] and _signin_line(tmp_path / "a", 1) == []
    (line,) = _signin_line(tmp_path / "b", 2)
    assert line["title"] == "Altium keeps asking you to sign in" and line["status"] == "warn"
    assert "once" in line["detail"] and "offline" in line["detail"] and "http" not in line["detail"]
    assert _signin_line(tmp_path / "c", 5, windows=False) == []


def test_modal_refusal_kinds():
    assert bridge.modal_refusal(bridge.BridgeError(bridge.SIGN_IN_OPEN)) == "pure"
    assert bridge.modal_refusal(bridge.BridgeError("Altium has a window open that blocks it (X): close it, then click again.")) == "pure"
    assert bridge.modal_refusal(bridge.BridgeError("Altium is showing its Sign In window. Altium could not close ...")) == "mixed"
    assert bridge.modal_refusal(bridge.BridgeError("Net not found")) == ""
