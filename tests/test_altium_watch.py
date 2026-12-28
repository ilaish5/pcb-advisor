"""altium_watch: a file the student saved in Altium shows as changed until it is taken in; the tool's own writes never do."""
import os
import shutil
import time

import pytest

FIX = __import__("pathlib").Path(__file__).resolve().parent / "fixtures" / "altium" / "project"


@pytest.fixture
def linked(empty, tmp_path):
    import project
    root = tmp_path / "alt"
    shutil.copytree(FIX, root)
    project.set_altium_link(empty, project_file=str(root / "WCTopping.PrjPcb"))
    return empty, root


def _touch(path, extra=b"x"):
    with open(path, "ab") as fh:
        fh.write(extra)
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))      # a save is later than anything before it


def test_first_look_takes_files_in(linked):
    import altium_watch
    name, root = linked
    st = altium_watch.status(name)
    assert st["linked"] and st["changed"] == []
    assert {p.name for p in altium_watch.docs(name)} >= {"Power Supply.SchDoc", "Digital_IO.SchDoc"}


def test_saved_change_shows_until_synced(linked):
    import altium_watch
    import model
    name, root = linked
    altium_watch.status(name)
    _touch(root / "Power Supply.SchDoc")
    st = altium_watch.status(name)
    assert [c["file"] for c in st["changed"]] == ["Power Supply.SchDoc"]
    assert st["kinds"] == ["schematic"]
    assert model.build(project=name)["altium_changes"]["changed"][0]["file"] == "Power Supply.SchDoc"
    assert altium_watch.sync(name) == ["Power Supply.SchDoc"]
    assert altium_watch.status(name)["changed"] == []


def test_the_tools_own_write_is_not_a_change(linked):
    import altium_watch
    name, root = linked
    altium_watch.status(name)
    t0 = time.time()
    _touch(root / "Digital_IO.SchDoc")
    altium_watch.adopt_after_run([("PROJECT", str(root / "WCTopping.PrjPcb"))], t0)
    assert altium_watch.status(name)["changed"] == []


def test_a_save_before_the_run_still_shows(linked):
    import altium_watch
    name, root = linked
    altium_watch.status(name)
    p = root / "Relay_IO.SchDoc"
    with open(p, "ab") as fh:
        fh.write(b"y")
    old = time.time() - 600
    os.utime(p, (old, old))
    altium_watch.adopt(name, since=time.time())
    assert [c["file"] for c in altium_watch.status(name)["changed"]] == ["Relay_IO.SchDoc"]


def test_restore_to_a_known_content_is_not_a_change(linked):
    import altium_watch
    name, root = linked
    altium_watch.status(name)
    p = root / "CAN_Interface.SchDoc"
    before = p.read_bytes()
    _touch(p)
    altium_watch.adopt(name)                 # the tool wrote it
    p.write_bytes(before)                    # and put the backup back
    st = p.stat()
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 9_000_000_000))
    assert altium_watch.status(name)["changed"] == []


def test_busy_reports_nothing(linked, monkeypatch):
    import altium_watch
    name, root = linked
    altium_watch.status(name)
    _touch(root / "Power Supply.SchDoc")
    monkeypatch.setattr(altium_watch, "_busy", lambda: True)
    st = altium_watch.status(name)
    assert st["busy"] and st["changed"] == []


def test_not_linked(empty):
    import altium_watch
    assert altium_watch.status(empty) == {"linked": False, "busy": False, "changed": [], "kinds": []}
