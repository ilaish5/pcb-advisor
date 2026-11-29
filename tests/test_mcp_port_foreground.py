"""The foreground guard (item 11): gives the front window back only when Altium takes it while the student was elsewhere."""
import random

from altium import foreground as fg

ALTIUM, EDITOR, OTHER = random.SystemRandom().sample(range(100, 99999), 3)


def test_altium_taking_the_front_gives_it_back_a_few_times_only():
    d = fg.Decider(EDITOR, {ALTIUM})
    assert d.step(EDITOR) == fg.WAIT and d.step(0) == fg.WAIT
    assert [d.step(ALTIUM) for _ in range(4)] == [fg.GIVE_BACK] * 3 + [fg.STOP]


def test_nothing_is_done_when_altium_was_in_front_or_not_running_or_the_student_moved():
    assert fg.Decider(ALTIUM, {ALTIUM}).step(ALTIUM) == fg.STOP
    assert fg.Decider(EDITOR, set()).step(ALTIUM) == fg.STOP
    assert fg.Decider(EDITOR, {ALTIUM}).step(OTHER) == fg.STOP


def test_the_guard_gives_the_previous_window_back():
    fronts = iter([1, 1, 2, 2, 1])
    state = {"last": 1}

    def front():
        state["last"] = next(fronts, state["last"])
        return state["last"]

    given = []
    g = fg.Guard(front, {1: EDITOR, 2: ALTIUM}.get, lambda: {ALTIUM}, given.append, timeout=2, linger=0.05, poll=0.001).start()
    g.join(3)
    assert given and set(given) == {1}


def test_an_unreadable_desktop_never_stops_a_command():
    def broken():
        raise OSError("no desktop")

    assert fg.Guard(broken, broken, broken, broken).start().thread is None
