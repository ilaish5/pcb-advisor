"""Lane I: the chat agent's Altium steps wait behind the same modal gate as a button run; Sign In episodes survive a restart."""
import threading

import pytest

import serve
from altium import bridge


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


OK = {"created": [], "updated": [], "skipped": [], "unconfirmed": []}


def _apply(project, on_step, cancel=None, actions=None):
    return serve.apply_actions(project, actions or [{"type": "altium.import_rules"}], sess="s", on_step=on_step, cancel=cancel)


def test_modal_mid_apply_waits_with_plain_text_then_continues(empty, modal, monkeypatch):
    calls, said = [], []
    monkeypatch.setattr(bridge, "import_rules", lambda p: calls.append(1) or dict(OK))
    modal["now"] = bridge.SIGN_IN_OPEN

    def on_poll(m):
        if m["polls"] >= 4:                                  # several polls with the window still open, then it closes
            m["now"] = ""
    modal["on_poll"] = on_poll
    applied, _, refused = _apply(empty, said.append)
    assert calls == [1] and any(a.startswith("altium.import_rules") for a in applied), (applied, refused)
    wait = "Altium opened its Sign In window: sign in (or choose to work offline). I'll continue by myself when it closes."
    assert said.count(wait) == 1, said                       # one line, not one per poll: the step history keeps the real steps
    assert said[-1] == serve.STEP_LABELS["altium.import_rules"], said      # once the window closes the step line says the step again


def test_step_refused_for_the_window_is_run_again_when_idempotent(empty, modal, monkeypatch):
    calls = []

    def flaky(p):
        calls.append(1)
        if len(calls) == 1:
            modal["now"] = bridge.SIGN_IN_OPEN
            raise bridge.BridgeError(bridge.SIGN_IN_OPEN)
        return dict(OK)
    monkeypatch.setattr(bridge, "import_rules", flaky)
    modal["on_poll"] = lambda m: m.update(now="") if m["polls"] > 3 else None
    applied, _, refused = _apply(empty, lambda t: None)
    assert len(calls) == 2 and any(a.startswith("altium.import_rules") for a in applied)


def test_placement_refused_after_writes_is_not_run_again(empty, modal, monkeypatch):
    calls = []

    def half(p, **k):
        calls.append(1)
        raise bridge.BridgeError("Altium is showing its Sign In window. Altium could not close ...")
    monkeypatch.setattr(bridge, "place_pcb", half)
    monkeypatch.setattr(serve, "_consent", lambda *a, **k: "")
    applied, _, refused = _apply(empty, lambda t: None, actions=[{"type": "altium.place_pcb"}])
    assert len(calls) == 1 and refused


def test_stop_during_the_wait_ends_it(empty, modal, monkeypatch):
    calls = []
    monkeypatch.setattr(bridge, "import_rules", lambda p: calls.append(1) or dict(OK))
    modal["now"] = bridge.SIGN_IN_OPEN
    cancel = threading.Event()
    modal["on_poll"] = lambda m: cancel.set() if m["polls"] > 2 else None
    applied, _, refused = _apply(empty, lambda t: None, cancel=cancel)
    assert calls == [] and not applied and any("stopped by the student" in r for r in refused)


def test_sign_in_episode_count_survives_a_restart(empty, monkeypatch):
    monkeypatch.setattr(bridge, "SIGN_IN_SEEN", {"episodes": 0, "open": False})
    for said in (bridge.SIGN_IN_OPEN, "", bridge.SIGN_IN_OPEN):
        bridge.note_sign_in(said)
    assert bridge.sign_in_episodes() == 2
    monkeypatch.setattr(bridge, "SIGN_IN_SEEN", {"episodes": 0, "open": False})      # a new server process
    assert bridge.sign_in_episodes() == 2
    bridge.note_sign_in(bridge.SIGN_IN_OPEN)
    assert bridge.sign_in_episodes() == 3
