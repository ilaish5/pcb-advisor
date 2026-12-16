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


# ---------------------------------------------------------------- B: a bulk NC never sweeps a pin with a function; no zip with one-pin nets

import store  # noqa: E402
import stages  # noqa: E402
from test_unverified_pins import _add  # noqa: E402

SPI_DESIGN = [            # a flash on its own CS/MOSI nets, the MCU's ends of them left open; and a part with two plain unused pins
    {"ref": "U1", "section": "A", "pins": [{"num": "1", "name": "PA4", "net": ""}, {"num": "2", "name": "PA7", "net": ""},
                                           {"num": "3", "name": "NRST", "net": ""}, {"num": "4", "name": "VDD", "net": "+3V3"},
                                           {"num": "5", "name": "NC", "net": ""}, {"num": "6", "name": "GND", "net": "GND"}]},
    {"ref": "U3", "section": "A", "pins": [{"num": "1", "name": "CS", "net": "FLASH_CS"}, {"num": "5", "name": "SI", "net": "FLASH_MOSI"},
                                           {"num": "8", "name": "VCC", "net": "+3V3"}, {"num": "4", "name": "GND", "net": "GND"},
                                           {"num": "7", "name": "HOLD", "net": ""}]},
]


def _design(project, parts):
    for ref in {p["ref"] for p in parts}:
        _add(project, ref, f"MPN{ref}")
    store.write_sheet(project, "01", {"sections": [{"id": "A", "title": "T"}], "parts": json.loads(json.dumps(parts))})


def test_bulk_nc_keeps_function_pins_and_the_possible_other_ends_of_a_one_pin_net(empty):
    _design(empty, SPI_DESIGN)
    assert store.single_pin_nets(empty) == {"FLASH_CS": "U3-1", "FLASH_MOSI": "U3-5"}
    gate = {(g["ref"], g["num"]): g["keep"] for g in stages._gate_gaps(empty)["open"]}
    assert gate[("U1", "5")] == ""                                               # a pin named NC: free to sweep
    assert "has a function" in gate[("U1", "3")] and "has a function" in gate[("U3", "7")]      # reset, hold
    assert "only one connected pin" in gate[("U1", "1")] and "only one connected pin" in gate[("U1", "2")]   # I/O: maybe the other end
    res = store.mark_pins_nc(empty)                                              # the sweep (no items)
    assert res["marked"] == 1 and {(k["ref"], k["num"]) for k in res["kept"]} == {("U1", "1"), ("U1", "2"), ("U1", "3"), ("U3", "7")}
    pins = {(p["ref"], q["num"]): q["net"] for p in store.load_sheet(empty, "01")["parts"] for q in p["pins"]}
    assert pins[("U1", "5")] == "NC" and pins[("U1", "1")] == pins[("U1", "3")] == pins[("U3", "7")] == ""


def test_the_bulk_button_list_is_swept_the_same_way_but_one_pin_by_hand_is_the_students_decision(empty):
    _design(empty, SPI_DESIGN)
    every = [{"sheet": "01", "ref": g["ref"], "num": g["num"]} for g in store.pin_gaps(empty)["open"]]
    assert store.mark_pins_nc(empty, every, bulk=True)["marked"] == 1           # the button sends its list with bulk: the same guard
    assert store.mark_pins_nc(empty, [{"sheet": "01", "ref": "U3", "num": "7"}])["marked"] == 1     # one pin, one click: allowed


def test_with_no_one_pin_net_a_plain_io_pin_may_be_swept(empty):
    _design(empty, [{"ref": "U1", "section": "A", "pins": [{"num": "1", "name": "PA4", "net": ""}, {"num": "2", "name": "VDD", "net": "+3V3"}]},
                    {"ref": "C1", "section": "A", "pins": [{"num": "1", "name": "1", "net": "+3V3"}, {"num": "2", "name": "2", "net": "GND"}]},
                    {"ref": "C2", "section": "A", "pins": [{"num": "1", "name": "1", "net": "GND"}]}])
    assert store.single_pin_nets(empty) == {}
    assert store.mark_pins_nc(empty)["marked"] == 1


def test_the_jlc_zip_is_refused_while_a_net_has_one_connected_pin(empty, monkeypatch):
    import jlc_upload
    _design(empty, SPI_DESIGN)
    monkeypatch.setattr(jlc_upload, "find_set", lambda p: (_ for _ in ()).throw(AssertionError("no zip may be built")))
    with pytest.raises(jlc_upload.UploadError) as e:
        jlc_upload.gerber_zip(empty)
    msg = str(e.value)
    assert msg.startswith("The JLC zip was not made: 2 nets of the design have only one connected pin: FLASH_CS (only U3-1), FLASH_MOSI (only U3-5).")
    assert "Connect the other end of each on the Schematic page" in msg


def test_an_older_zip_of_a_design_with_one_pin_nets_is_not_ready(empty):
    import zipfile
    import jlc_upload
    path = jlc_upload._zip_path(empty)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("b.GTL", "G04 x*\nM02*\n")
    assert not any("only one connected pin" in m["why"] for m in jlc_upload.zip_info(empty)["missing"])
    _design(empty, SPI_DESIGN)
    info = jlc_upload.zip_info(empty)
    assert info["complete"] is False and info["missing"][0]["level"] == "problem"
    assert info["missing"][0]["why"].startswith("Do not send this zip: 2 nets of the design have only one connected pin: FLASH_CS (only U3-1)")


# ---------------------------------------------------------------- C: in a Keep a designator's silkscreen never rejects the placement

from altium import layout  # noqa: E402
import test_f5_keep_design as keep_design  # noqa: E402
import test_f5_place_back as place_back  # noqa: E402


def _keep_write(tmp_path, monkeypatch, after):
    """A Keep that must write (a net changed), whose saved board then reads back with the problems `after`."""
    rig = keep_design.Rig(tmp_path, monkeypatch)
    rig.place(keep_hand=False)
    rig.move("R2", 26.0, 20.0)
    rig.design[0]["pins"][0]["net"] = "B"
    real = layout.verify_layout
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: real(*a, **k) + (list(after) if rig.writes >= 2 else []))
    return rig


def test_a_designator_over_a_pad_after_a_keep_is_a_warning_and_the_placement_stands(tmp_path, monkeypatch):
    rig = _keep_write(tmp_path, monkeypatch, ["designator R1 is over pad R3-2", "designators R1 and R3 overlap", "R3: designator is not shown on the board"])
    res = rig.place()
    assert rig.writes == 2 and res["problems"] == [] and not res["restored"] and res["kept_by_hand"] == ["R2"]
    said = [str(w) for w in res["warnings"]]
    assert "silkscreen: designator R1 is over pad R3-2 - move or hide that designator in Altium; the placement stands" in said
    assert any(w.startswith("silkscreen: designators R1 and R3 overlap") for w in said) and any(w.startswith("silkscreen: R3: designator is not shown") for w in said)


def test_a_copper_or_outline_fault_after_a_keep_still_rejects(tmp_path, monkeypatch):
    rig = _keep_write(tmp_path, monkeypatch, ["designator R1 is over pad R3-2", "R1 and R3 overlap on the board (pads, 3D body or silkscreen)",
                                              "R3 sticks out of the board outline by 0.40 mm (3D body, silkscreen or pads)"])
    res = rig.place()
    assert res["problems"] == ["R1 and R3 overlap on the board (pads, 3D body or silkscreen)", "R3 sticks out of the board outline by 0.40 mm (3D body, silkscreen or pads)"]


def test_a_full_placement_still_rejects_a_designator_over_a_pad(tmp_path, monkeypatch):
    rig = keep_design.Rig(tmp_path, monkeypatch)
    real = layout.verify_layout
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: real(*a, **k) + ["designator R1 is over pad R3-2"])
    assert rig.place(keep_hand=False)["problems"] == ["designator R1 is over pad R3-2"]


@pytest.mark.parametrize("kept", [["R2"], []])
def test_a_keep_refused_for_a_real_reason_offers_place_everything_again(tmp_path, monkeypatch, kept):
    rig = place_back.Rig(tmp_path, monkeypatch)
    place_back._place_pcb_fakes(rig, monkeypatch)
    monkeypatch.setattr(bridge, "place_on", lambda *a, **k: {"placed": ["R1", "R2", "R3"], "outline": [0, 0, 30, 25], "backup": "b", "restored": True,
                                                             "problems": ["R1 and R3 overlap on the board"], "warnings": [], "drill_findings": [],
                                                             "kept_by_hand": kept})
    with pytest.raises(bridge.BridgeError) as e:
        bridge.place_pcb("p", replace=True)
    assert getattr(e.value, "full_offer", False) is bool(kept)
    assert str(e.value).endswith("Place everything again to place every part anew (the parts you moved too).") is bool(kept)


# ---------------------------------------------------------------- D: the tool's own writes outside an Altium run are never "Saved in Altium"

import shutil  # noqa: E402

from test_altium_watch import FIX, _touch  # noqa: E402


@pytest.fixture
def watched(empty, tmp_path):
    import altium_watch
    import project as project_mod
    root = tmp_path / "alt"
    shutil.copytree(FIX, root)
    project_mod.set_altium_link(empty, project_file=str(root / "WCTopping.PrjPcb"))
    altium_watch.status(empty)                       # the files as they are: taken in
    return empty, root, root / "Digital_IO.SchDoc"   # any watched document: the write below is file-agnostic


@pytest.mark.parametrize("in_step", [True, False])
def test_the_board_shape_written_after_a_place_is_the_tools_write_and_a_later_save_by_hand_still_shows(watched, monkeypatch, in_step):
    import altium.pcbdoc as pcbdoc
    import altium_watch
    import runlog
    name, root, doc = watched
    box = [0.0, 0.0, 30.0, 25.0]
    monkeypatch.setattr(pcbdoc, "set_board_shape", lambda p, b: (_touch(p, b"shape"), True)[1])     # Python writes the file, no Altium run
    monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: box)
    if in_step:
        with runlog.for_project(name):
            assert bridge._write_shape(doc, box) == ""
    else:                                            # no step context: the projects linked to an Altium project in that folder
        assert bridge._write_shape(doc, box) == ""
    assert altium_watch.status(name)["changed"] == []
    assert altium_watch.hand_edit(name, doc) == {"edited": False, "taken_in": False}
    _touch(doc, b"by hand")                           # the student saves in Altium afterwards
    assert [c["file"] for c in altium_watch.status(name)["changed"]] == [doc.name]


def test_a_board_put_back_from_its_backup_is_the_tools_write(watched, monkeypatch, tmp_path):
    import altium_watch
    name, root, doc = watched
    backup = tmp_path / "bk"
    backup.mkdir()
    (backup / doc.name).write_bytes(doc.read_bytes())
    _touch(doc, b"a run that failed")
    altium_watch.adopt_written(doc, name)
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: [])
    assert bridge._restore(root / "WCTopping.PrjPcb", doc, backup)
    assert altium_watch.status(name)["changed"] == []
    assert not altium_watch.unsynced(name, doc)


def test_a_save_by_hand_never_taken_in_still_shows_after_a_failed_run_is_put_back(watched, monkeypatch, tmp_path):
    import altium_watch
    name, root, doc = watched
    _touch(doc, b"by hand")
    backup = tmp_path / "bk"
    backup.mkdir()
    (backup / doc.name).write_bytes(doc.read_bytes())
    _touch(doc, b"a run that failed")
    altium_watch.adopt_written(doc, name)
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: [])
    assert bridge._restore(root / "WCTopping.PrjPcb", doc, backup)
    assert [c["file"] for c in altium_watch.status(name)["changed"]] == [doc.name]
    assert altium_watch.unsynced(name, doc)


def test_an_unrelated_file_saved_by_hand_is_not_taken_in_by_the_tools_write(watched, monkeypatch):
    import altium.pcbdoc as pcbdoc
    import altium_watch
    name, root, doc = watched
    other = root / "Power Supply.SchDoc"
    _touch(other, b"by hand")
    monkeypatch.setattr(pcbdoc, "set_board_shape", lambda p, b: (_touch(p, b"shape"), True)[1])
    monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: [0.0, 0.0, 30.0, 25.0])
    bridge._write_shape(doc, [0.0, 0.0, 30.0, 25.0])
    assert [c["file"] for c in altium_watch.status(name)["changed"]] == [other.name]
