"""F5 review: Keep says "nothing had to change" only when the saved board really matches the design. A net, a footprint, the layer count
or a keep-out that changed writes the board with every part where it stands (Keep still holds) and says why; a problem the write cannot
cure (a part the student put too near the edge) is named as a warning and never causes a write, nor an undo. A bigger footprint never
overlaps a kept neighbour. Through bridge.place_on, with Altium faked: nothing here starts it."""
import copy
import json

import pytest

from altium import bridge, layout
from test_hand_edits import _outline


def _fp(name, half_mil, size_mil):
    return {"name": name, "pads": [{"x": -half_mil, "y": 0, "xsize": size_mil, "ysize": size_mil, "rotation": 0, "name": "1"},
                                    {"x": half_mil, "y": 0, "xsize": size_mil, "ysize": size_mil, "rotation": 0, "name": "2"}], "extent": {}}


FPS = [_fp("FP", 20, 20), _fp("FPB", 20, 20), _fp("FPBIG", 90, 60)]
FPD = {f["name"]: f for f in FPS}


def _part(ref, net="A", fp="FP"):
    return {"ref": ref, "footprint": fp, "lib_ref": "R", "pins": [{"number": "1", "net": net}, {"number": "2", "net": "GND"}]}


class Rig:
    def __init__(self, tmp_path, monkeypatch):
        import altium.pcbdoc as pcbdoc
        self.tmp = tmp_path
        self.prj, self.pcb, self.lib = tmp_path / "P.PrjPcb", tmp_path / "B.PcbDoc", tmp_path / "L.PcbLib"
        self.lib.write_bytes(b"x")
        self.pcb.write_bytes(b"pcb")
        self.design = [_part("R1"), _part("R2"), _part("R3")]
        self.written, self.poses, self.writes, self.stack, self.copper, self.layers = [], {}, 0, 2, [], 2
        monkeypatch.setattr(bridge, "read_pcblib", lambda p: {"footprints": copy.deepcopy(FPS)})
        monkeypatch.setattr(bridge, "_sch_links", lambda prj: {})
        monkeypatch.setattr(bridge, "_routing_lost", lambda p: {})
        monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: self.doc())
        monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: [0.0, 0.0, 30.0, 25.0])
        monkeypatch.setattr(bridge, "run_commands", self.altium)
        monkeypatch.setattr(bridge, "_stack_count", lambda pcb: self.stack)
        monkeypatch.setattr(bridge, "ensure_stack", lambda prj, pcb, n: setattr(self, "stack", n))

    def doc(self):
        d = layout.pose_doc(self.written, FPD, self.poses)
        d["tracks"] = _outline() + list(self.copper)
        return d

    def altium(self, cmds, **kw):
        if cmds[-1][0] == "PCBCHECK":
            return [f"pcbcheck rect=1 objects=2 parts={len(self.poses)} tracks=0 outline_pts=4 box_mil=0,0,1181,984"]
        places = [c for c in cmds if c[0] == "PLACEFP"]
        if places:
            self.writes += 1
            design = {p["ref"]: p for p in self.design}
            self.written = [dict(copy.deepcopy(design.get(c[2]) or _part(c[2])), footprint=c[3]) for c in places]
            self.poses = {c[2]: (float(c[5]), float(c[6]), int(float(c[7]))) for c in places}
            self.pcb.write_text(json.dumps(sorted(self.poses.items())))
            self.copper = []
        return []

    def place(self, keep_hand=True):
        return bridge.place_on(self.prj, self.pcb, self.lib, copy.deepcopy(self.design), size=(30, 25), replace=True, keep_hand=keep_hand,
                               layers=self.layers)

    def move(self, ref, x, y, rot=0):          # the student moves a part in Altium and saves
        self.poses[ref] = (x, y, rot)
        self.pcb.write_text(json.dumps(sorted(self.poses.items())))


@pytest.fixture
def rig(tmp_path, monkeypatch):
    r = Rig(tmp_path, monkeypatch)
    r.place(keep_hand=False)
    assert r.writes == 1
    return r


def _others_stay(before, after, skip=()):
    return all(after[r] == before[r] for r in before if r not in skip and r in after)


def test_a_hand_move_alone_writes_nothing_even_with_hand_routing(rig):
    rig.move("R2", 26.0, 20.0)
    rig.copper = [dict(layer=1, x1_mm=1, y1_mm=1, x2_mm=5, y2_mm=1, width_mm=0.2, net="A", in_component=False)]
    for _ in range(3):
        res = rig.place()
        assert res["unchanged"] and rig.writes == 1 and rig.copper
        assert not any("did not match" in s for s in res["keep_said"])


def test_a_changed_net_writes_the_board_with_every_part_where_it_stands(rig):
    rig.move("R2", 26.0, 20.0)
    before = dict(rig.poses)
    rig.design[0]["pins"][0]["net"] = "B"            # R1 pin 1 now on net B in the schematic
    res = rig.place()
    assert not res["unchanged"] and rig.writes == 2 and not res["problems"]
    assert rig.poses == before                                                       # Keep still holds: nothing moved
    said = " ".join(res["keep_said"])
    assert "did not match the design (R1-1 is on net A, the netlist says B)" in said
    assert "Every other part stayed where it was. The routing was removed" in said
    assert {(p["ref"], p["name"]): p["net"] for p in rig.doc()["pads"]}[("R1", "1")] == "B"
    res = rig.place()                                                                # and then it is stable
    assert res["unchanged"] and rig.writes == 2


def test_a_changed_footprint_is_written_where_the_part_stands(rig):
    rig.move("R2", 26.0, 20.0)
    before = dict(rig.poses)
    rig.design[2]["footprint"] = "FPB"
    res = rig.place()
    assert not res["unchanged"] and rig.writes == 2 and rig.poses == before
    assert next(p for p in rig.written if p["ref"] == "R3")["footprint"] == "FPB"
    assert "R3 now has footprint FPB (the BOM changed); it stays where it was." in res["keep_said"]
    assert rig.place()["unchanged"] and rig.writes == 2


def test_four_layers_not_set_on_the_file_writes_and_sets_the_stack(rig):
    rig.move("R2", 26.0, 20.0)
    rig.layers = 4
    res = rig.place()
    assert not res["unchanged"] and rig.writes == 2 and rig.stack == 4
    assert "the board is set to 4 copper layers and the file has 2" in " ".join(res["keep_said"])
    assert rig.place()["unchanged"] and rig.writes == 2


def test_a_keep_out_no_longer_in_the_rules_goes_and_is_not_called_a_netlist_part(rig):
    rig.written.append(_part("KO1"))
    rig.poses["KO1"] = (15.0, 3.0, 0)
    rig.move("R2", 26.0, 20.0)
    res = rig.place()
    assert not res["unchanged"] and rig.writes == 2 and "KO1" not in rig.poses
    said = " ".join(res["keep_said"])
    assert "parts on the board that are not in the netlist: KO1" in said and "Removed KO1" not in said


def test_a_problem_the_write_cannot_cure_is_a_warning_with_no_write(rig):
    rig.move("R1", 1.0, 12.0)                         # the student puts R1 at the very edge
    res = rig.place()
    assert res["unchanged"] and rig.writes == 1
    assert any(str(w).startswith("board check: R1-1 is") and "from the board edge" in str(w) for w in res["warnings"])


def test_with_a_net_change_too_the_old_problem_never_undoes_the_write(rig):
    rig.move("R1", 1.0, 12.0)
    rig.design[1]["pins"][0]["net"] = "C"
    res = rig.place()
    assert not res["unchanged"] and rig.writes == 2 and not res["problems"] and not res["restored"]
    assert rig.poses["R1"] == (1.0, 12.0, 0)
    assert any("from the board edge" in str(w) for w in res["warnings"])
    assert rig.place()["unchanged"] and rig.writes == 2


def test_a_bigger_footprint_that_overlaps_a_kept_neighbour_moves_itself(rig):
    x, y, _ = rig.poses["R1"]
    rig.move("R2", x + 2.2, y)                        # the student puts R2 just beside R1
    rig.design[0]["footprint"] = "FPBIG"               # R1 gets a bigger footprint
    res = rig.place()
    assert not res["unchanged"] and not res["problems"]
    assert res["moved"]["R1"].startswith("its footprint changed to FPBIG and it ") and "R2" in res["moved"]["R1"]
    assert rig.poses["R2"] == (x + 2.2, y, 0) and rig.poses["R1"] != (x, y, 0)
    assert any(s.startswith("Moved R1: its footprint changed to FPBIG") for s in res["keep_said"])
    assert _others_stay({"R3": rig.poses["R3"]}, rig.poses)


def test_a_bigger_footprint_between_two_hand_parts_is_refused(rig):
    x, y, _ = rig.poses["R1"]
    rig.move("R1", x + 0.5, y)                        # both placed by hand now
    rig.move("R2", x + 2.7, y)
    rig.design[0]["footprint"] = "FPBIG"
    with pytest.raises(bridge.BridgeError) as e:
        rig.place()
    assert "R1 has a new footprint (FPBIG) that now overlaps R2" in str(e.value) and e.value.full_offer and rig.writes == 1
