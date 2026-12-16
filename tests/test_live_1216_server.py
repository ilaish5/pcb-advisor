"""Live round 16/12, server side. A: a create of the Altium project that failed after Altium made it is picked up by the next Create
(only the project our own create made for this project: a foreign one is never adopted or overwritten). Altium is faked."""
import json
import pathlib

import pytest

import project as project_mod
from altium import bridge
from altium.prjpcb import read_prjpcb
from test_altium_bridge import FakeAltium, _unblocked, fake  # noqa: F401


class Fails(FakeAltium):
    """Altium does the work, and the step is reported failed all the same (the run is answered after we gave up on it)."""

    def __init__(self, stop_after=None):
        super().__init__()
        self.fail, self.stop_after = True, stop_after

    def __call__(self, commands, **kw):
        if self.fail:
            self.fail = False
            keep = commands if self.stop_after is None else [c for c in commands if c[0] == "PROJECT"] + [
                c for c in commands if c[0] in ("SCH", "PCB")][:self.stop_after]
            super().__call__(keep, **kw)
            raise bridge.BridgeError(bridge.SECOND_ALTIUM + " (X2.EXE process 1, 2)." + bridge.SECOND_ALTIUM_TAIL)
        return super().__call__(commands, **kw)


@pytest.fixture
def failing(monkeypatch, fake):          # noqa: F811
    f = Fails()
    monkeypatch.setattr(bridge, "run_commands", f)
    return f


def test_a_create_that_failed_after_making_the_project_is_picked_up_in_one_click(lte, failing):
    with pytest.raises(bridge.BridgeError, match="Press Create the Altium project again"):
        bridge.new_project(lte)
    assert not project_mod.altium_link(lte).get("project_file")
    made = len(failing.runs)
    res = bridge.new_project(lte)                                  # the one click: no "Link it instead"
    prj = pathlib.Path(res["project_file"])
    assert project_mod.altium_link(lte)["project_file"] == str(prj)
    again = [c for run in failing.runs[made:] for c in run if c[0] in ("SCH", "PCB")]
    assert again == [], "nothing that is there is made again"
    got = read_prjpcb(prj)
    assert not got["missing"] and len(got["pcbs"]) == 1


def test_a_half_made_project_gets_only_the_missing_documents(lte, monkeypatch, fake):   # noqa: F811
    f = Fails(stop_after=1)
    monkeypatch.setattr(bridge, "run_commands", f)
    with pytest.raises(bridge.BridgeError):
        bridge.new_project(lte)
    first = [pathlib.Path(c[1]).name for c in f.runs[0] if c[0] in ("SCH", "PCB")]
    res = bridge.new_project(lte)
    second = [pathlib.Path(c[1]).name for c in f.runs[-1] if c[0] in ("SCH", "PCB")]
    assert second and not set(first) & set(second)
    assert pathlib.Path(res["pcb_file"]).is_file()


def test_a_project_our_create_did_not_make_is_never_adopted(lte, failing):
    with pytest.raises(bridge.BridgeError):
        bridge.new_project(lte)
    folder = next(pathlib.Path(p) for p in (bridge.altium_base()).iterdir())
    (folder / bridge.CREATE_MARK).unlink()                          # a folder with a project and no mark of ours
    before = {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()}
    with pytest.raises(bridge.BridgeError, match="never overwrite"):
        bridge.new_project(lte)
    assert {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()} == before


def test_the_mark_of_another_project_is_not_ours(lte, failing):
    with pytest.raises(bridge.BridgeError):
        bridge.new_project(lte)
    folder = next(pathlib.Path(p) for p in (bridge.altium_base()).iterdir())
    mark = json.loads((folder / bridge.CREATE_MARK).read_text())
    (folder / bridge.CREATE_MARK).write_text(json.dumps({**mark, "project": "someone-else"}))
    with pytest.raises(bridge.BridgeError, match="never overwrite"):
        bridge.new_project(lte)
