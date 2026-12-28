"""Hand edits in Altium survive the tool: Place again keeps the parts the student moved; Draw again never drops saved wiring the
netlist does not have."""
import json
import os
import shutil
import time

import pytest

from altium import bridge

FIX = __import__("pathlib").Path(__file__).resolve().parent / "fixtures" / "altium" / "project"


def _comp(ref, x, y, rot=0, layer="TOP"):
    return {"ref": ref, "x_mm": x, "y_mm": y, "rotation": rot, "layer": layer}


def test_hand_moved_compares_with_the_tools_record(tmp_path, monkeypatch):
    import altium.pcbdoc as pcbdoc
    pcb = tmp_path / "B.PcbDoc"
    pcb.write_bytes(b"pcb")
    (tmp_path / bridge.PLACED_POSES).write_text(json.dumps({"poses": {
        "R1": [5, 5, 0, "TOP"], "R2": [10, 5, 0, "TOP"], "C1": [15, 5, 90, "TOP"], "U1": [20, 20, 0, "TOP"]}}))
    board = [_comp("R1", 5.01, 5, 0), _comp("R2", 12, 7, 0), _comp("C1", 15, 5, 180), _comp("U1", 20, 20, 0, "BOTTOM"), _comp("J9", 1, 1)]
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: {"components": board})
    moved, flipped = bridge.hand_moved(pcb)
    assert moved == {"R2": (12, 7, 0), "C1": (15, 5, 180)}       # R1 is within the tolerance; J9 was never placed by the tool
    assert flipped == ["U1"]
    assert bridge.hand_moved(pcb, {"R1"}) == ({}, [])


def test_no_record_keeps_nothing(tmp_path):
    pcb = tmp_path / "B.PcbDoc"
    pcb.write_bytes(b"pcb")
    assert bridge.hand_moved(pcb) == ({}, [])


def _outline():
    return [dict(layer=57, x1_mm=a, y1_mm=b, x2_mm=c, y2_mm=d, in_component=False)
            for a, b, c, d in ((0, 0, 30, 0), (30, 0, 30, 25), (30, 25, 0, 25), (0, 25, 0, 0))]


def _place(monkeypatch, tmp_path, board, keep_hand=True):
    import altium.pcbdoc as pcbdoc
    from altium import layout
    lib = tmp_path / "L.PcbLib"
    lib.write_bytes(b"x")
    pcb = tmp_path / "B.PcbDoc"
    pcb.write_bytes(b"pcb")
    fp = {"name": "FP", "pads": [{"x": 0, "y": 0, "xsize": 40, "ysize": 40, "rotation": 0, "name": "1"}], "extent": {}}
    monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": [fp]})
    monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
    monkeypatch.setattr(bridge, "_backup", lambda prj, files: "bk")
    monkeypatch.setattr(bridge, "_routing_lost", lambda p: {})
    held = {"board": board}
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: {"pads": [], "tracks": _outline(), "components": held["board"], "texts": []})
    monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: [0.0, 0.0, 30.0, 25.0])
    monkeypatch.setattr(layout, "verify_layout", lambda *a, **k: [])
    seen = {}
    plan = layout.plan_placement

    def spy(*a, **k):
        seen["fixed"] = dict((k.get("rules") or {}).get("fixed") or {})
        out = plan(*a, **k)
        held["board"] = [_comp(p["ref"], p["x"], p["y"], p["rot"]) for p in out["places"]]      # what Altium saves
        return out
    monkeypatch.setattr(layout, "plan_placement", spy)

    def altium(cmds, **kw):
        if cmds[-1][0] == "PCBCHECK":
            return ["pcbcheck rect=1 objects=2 parts=2 tracks=0 outline_pts=4 box_mil=0,0,1181,984"]
        return []
    monkeypatch.setattr(bridge, "run_commands", altium)
    parts = [{"ref": "R1", "footprint": "FP", "lib_ref": "R", "pins": []}, {"ref": "R2", "footprint": "FP", "lib_ref": "R", "pins": []}]
    res = bridge.place_on(tmp_path / "P.PrjPcb", pcb, lib, parts, size=(30, 25), replace=True, keep_hand=keep_hand)
    return res, seen, held, pcb


def test_place_again_keeps_what_the_student_moved(tmp_path, monkeypatch):
    res, seen, held, pcb = _place(monkeypatch, tmp_path, [])
    assert not res["problems"] and res["kept_by_hand"] == []
    first = {c["ref"]: (c["x_mm"], c["y_mm"]) for c in held["board"]}
    assert set(json.loads((tmp_path / bridge.PLACED_POSES).read_text())["poses"]) == {"R1", "R2"}
    # the student drags R2 to (24, 18), turns it and saves
    moved = [c if c["ref"] != "R2" else _comp("R2", 24.0, 18.0, 90) for c in held["board"]]
    assert (24.0, 18.0) != first["R2"]
    seen.clear()
    res, seen, held, _ = _place(monkeypatch, tmp_path, moved)
    # F5: R2 stays where the student put it, and so does R1 (nothing is in R2's way): no plan, no Altium write, the routing stays
    assert "fixed" not in seen and res["unchanged"] and res["placed"] == [] and res["kept_by_hand"] == ["R2"]
    assert "Kept R2 where you placed it by hand." in res["keep_said"]
    assert {c["ref"]: (c["x_mm"], c["y_mm"]) for c in held["board"]} == {"R1": first["R1"], "R2": (24.0, 18.0)}
    assert json.loads((tmp_path / bridge.PLACED_POSES).read_text())["hand"] == ["R2"]


def test_place_again_can_ignore_hand_moves(tmp_path, monkeypatch):
    res, seen, held, pcb = _place(monkeypatch, tmp_path, [])
    moved = [c if c["ref"] != "R2" else _comp("R2", 24.0, 18.0, 90) for c in held["board"]]
    res, seen, _, _ = _place(monkeypatch, tmp_path, moved, keep_hand=False)
    assert "R2" not in seen["fixed"] and res["kept_by_hand"] == []


# ---------------------------------------------------------------- Draw again

@pytest.fixture
def drawn(empty, tmp_path):
    import altium_watch
    import project
    root = tmp_path / "alt"
    shutil.copytree(FIX, root)
    project.set_altium_link(empty, project_file=str(root / "WCTopping.PrjPcb"))
    altium_watch.status(empty)
    t0 = time.time()
    doc = root / "Digital_IO.SchDoc"
    with open(doc, "ab") as fh:
        fh.write(b"drawn")
    altium_watch.adopt(empty, since=t0)          # the tool's draw
    return empty, doc


def _save_by_hand(doc):
    with open(doc, "ab") as fh:
        fh.write(b"hand")
    st = doc.stat()
    os.utime(doc, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))


def test_hand_edit_states(drawn):
    import altium_watch
    name, doc = drawn
    assert altium_watch.hand_edit(name, doc) == {"edited": False, "taken_in": False}
    _save_by_hand(doc)
    assert altium_watch.hand_edit(name, doc) == {"edited": True, "taken_in": False}
    altium_watch.sync(name)
    assert altium_watch.hand_edit(name, doc) == {"edited": True, "taken_in": True}


def test_hand_edit_unknown_without_a_tool_write(empty, tmp_path):
    import altium_watch
    import project
    root = tmp_path / "alt"
    shutil.copytree(FIX, root)
    project.set_altium_link(empty, project_file=str(root / "WCTopping.PrjPcb"))
    altium_watch.status(empty)
    assert altium_watch.hand_edit(empty, root / "Relay_IO.SchDoc") is None


def test_redraw_refuses_hand_edits_not_taken_in(drawn, monkeypatch):
    import store
    name, doc = drawn
    sheet = {"id": "01", "title": "IO", "parts": [{"ref": "R1", "pins": [{"num": "1", "name": "1", "net": "A"}, {"num": "2", "name": "2", "net": "B"}]}]}
    assert store.write_sheet(name, "01", sheet)["ok"]
    monkeypatch.setattr(bridge, "_sheet_doc", lambda project, prj, sid, taken=(), adopt=True, how=None: doc)
    monkeypatch.setattr(store, "check_sheet", lambda sh, refs, pending=(): ([], []))
    _save_by_hand(doc)
    with pytest.raises(bridge.BridgeError) as e:
        bridge.draw_schematic(name, replace=True)
    assert "Update from Altium" in str(e.value) and "Nothing was changed" in str(e.value)
