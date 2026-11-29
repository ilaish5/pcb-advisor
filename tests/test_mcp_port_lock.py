"""The exchange lock (item 12): across processes, waited for with progress, released by Windows when its process dies."""
import subprocess
import sys
import textwrap

import pytest

from altium import bridge

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="msvcrt byte locks are Windows")

HOLDER = textwrap.dedent("""
    import msvcrt, sys, time
    f = open(sys.argv[1], "a+b"); f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    print("held", flush=True); time.sleep(60)
""")


@pytest.fixture
def held(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    p = subprocess.Popen([sys.executable, "-c", HOLDER, str(tmp_path / "bridge.lock")], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "held"
    yield p
    p.kill()
    p.wait()


def test_another_process_is_waited_for_and_a_killed_one_leaves_it_free(held, monkeypatch):
    said = []

    def progress(info):
        said.append(info["text"])
        held.kill()          # it crashes while holding the lock
        held.wait()

    monkeypatch.setattr(bridge, "report_progress", progress)
    with bridge._ExchangeLock():
        pass
    assert said and "another advisor step" in said[0]


def test_a_holder_that_never_ends_is_refused_with_nothing_sent(held, monkeypatch):
    monkeypatch.setattr(bridge, "LOCK_WAIT", 0)
    with pytest.raises(bridge.BridgeError, match="nothing was sent"):
        with bridge._ExchangeLock():
            pytest.fail("taken while held")


def test_it_is_free_again_after_use(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    for _ in range(2):
        with bridge._ExchangeLock():
            pass
