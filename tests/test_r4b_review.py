"""Review round 1 of R4: rotated and unplated pads, the PcbDoc origin, every unplated hole, unknown rule kinds, keep-out cover,
naming a failing requirement, every stack key family, a corrupt DIFAT."""
import math
import pathlib
import random
import shutil
import struct

import pytest

import constraints
import gerber_geometry as gg
import rule_kinds
from altium import ole, pcbdoc
from checks import edge, requirements

ROOT = pathlib.Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "altium"


def pad(x, y, sx, sy, rot=0.0, **more):
    return dict({"ref": "J1", "name": "1", "layer": 1, "x_mm": x, "y_mm": y, "sx_mm": sx, "sy_mm": sy, "rot": rot, "net": "P",
                 "hole_mm": 0.0, "plated": True}, **more)


def at(x, y, angle, d):
    a = math.radians(angle)
    return x + d * math.cos(a), y + d * math.sin(a)


def test_a_via_near_a_turned_pad_is_measured_from_the_turned_rectangle():
    rnd = random.SystemRandom()
    angle, gap = rnd.uniform(0, 360), rnd.uniform(0.02, 0.1)
    p = pad(10, 10, 3.0, 0.4, angle)
    vx, vy = at(10, 10, angle, 1.5 + gap + 0.3)          # off the end of the long side, wherever the pad points
    via = {"x_mm": vx, "y_mm": vy, "dia_mm": 0.6, "net": "V"}
    shapes = [("rect", vx - 0.4, vy - 0.4, vx + 0.4, vy + 0.4)]
    got = gg.bare_vias(shapes, [via], [p], 1, limit=0.15)
    assert len(got) == 1 and abs(got[0][0] - gap) < 1e-6
    across = at(10, 10, angle + 90, 1.0)          # where the unturned rectangle would have reached
    assert gg.bare_vias([("rect", across[0] - 0.4, across[1] - 0.4, across[0] + 0.4, across[1] + 0.4)],
                        [{"x_mm": across[0], "y_mm": across[1], "dia_mm": 0.6, "net": "V"}], [p], 1, limit=0.15) == []


def test_an_unplated_hole_with_no_copper_is_not_a_pad():
    hole = pad(10, 10, 1.2, 1.2, plated=False, hole_mm=1.2)
    via = {"x_mm": 10.95, "y_mm": 10, "dia_mm": 0.6, "net": "V"}
    shapes = [("rect", 10.55, 9.6, 11.35, 10.4)]
    assert gg.bare_vias(shapes, [via], [hole], 1, limit=0.15) == []
    assert gg.bare_vias(shapes, [via], [dict(hole, plated=True)], 1, limit=0.15)


def flashes(points):
    return [("seg", x, y, x, y, 0.3) for x, y in points]


@pytest.mark.parametrize("with_vias", [True, False])
def test_the_board_origin_is_taken_off_and_alignment_must_be_shown(with_vias):
    rnd = random.SystemRandom()
    ox, oy = rnd.uniform(20, 60), rnd.uniform(20, 60)
    at_gerber = [(rnd.uniform(1, 40), rnd.uniform(1, 30)) for _ in range(6)]
    items = [pad(x + ox, y + oy, 0.6, 0.6) for x, y in at_gerber]
    board = {"vias": [dict(i, dia_mm=0.6) for i in items] if with_vias else [], "pads": items, "origin": (ox, oy)}
    vias, pads = gg.board_in_gerber_coords(board, flashes(at_gerber))
    assert abs(pads[0]["x_mm"] - at_gerber[0][0]) < 1e-9 and len(vias) == (6 if with_vias else 0)
    assert gg.board_in_gerber_coords(board, flashes([(x + 3.3, y + 7.7) for x, y in at_gerber])) is None
    assert gg.board_in_gerber_coords(dict(board, vias=[], pads=[]), flashes(at_gerber)) is None


def test_copper_at_any_unplated_hole_is_found_whatever_footprint_it_is_in():
    rnd = random.SystemRandom()
    x, y, d, gap = rnd.uniform(5, 40), rnd.uniform(5, 30), rnd.uniform(0.6, 3.0), rnd.uniform(0.0, 0.18)
    hole = pad(x, y, d, d, layer=74, plated=False, hole_mm=d, ref="J9", net=None)
    near = x + d / 2 + gap + 0.1
    track = {"layer": 1, "net": "T", "x1_mm": near, "y1_mm": y - 2, "x2_mm": near, "y2_mm": y + 2, "width_mm": 0.2}
    got = edge.npth_findings({"pads": [hole], "tracks": [track]})
    assert len(got) == 1 and "J9" in got[0] and f"{gap:.2f} mm" in got[0]
    assert edge.npth_findings({"pads": [hole], "tracks": [dict(track, x1_mm=near + 0.3, x2_mm=near + 0.3)]}) == []
    pour = {"layer": 1, "kind": 0, "keepout": False, "points_mm": [(x - 5, y - 5), (x + 5, y - 5), (x + 5, y + 5), (x - 5, y + 5)]}
    assert edge.npth_findings({"pads": [hole], "regions": [pour]})
    r = d / 2 + 0.3
    cut = [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)]
    assert edge.npth_findings({"pads": [hole], "regions": [dict(pour, holes=[cut])]}) == []


def test_the_script_flags_keepout_arcs_and_regions():
    text = (ROOT / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8", errors="replace")
    assert "if (Arc.Layer = eKeepOutLayer) then Arc.IsKeepout := True;" in text
    assert "if (Region.Layer = eKeepOutLayer) then Region.IsKeepout := True;" in text


def test_an_unknown_kind_is_skipped_even_with_stored_attributes():
    kind = f"Kind{random.SystemRandom().randrange(10 ** 6)}"
    row = {"name": "X", "kind": kind, "enabled": True, "attributes": {"NAME": "X", "RULEKIND": kind, "GAP": "10mil"}}
    assert rule_kinds.record_for(row) is None
    assert kind in rule_kinds.mark_skipped([row])[0]["skipped"]
    assert rule_kinds.append_extra_records([], [row]) == []


RECT = [10.0, 10.0, 18.0, 15.0]


def edges(x0, y0, x1, y1):
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return [{"layer": 56, "x1_mm": pts[i][0], "y1_mm": pts[i][1], "x2_mm": pts[(i + 1) % 4][0], "y2_mm": pts[(i + 1) % 4][1],
             "width_mm": 0.254} for i in range(4)]


def test_four_edge_tracks_cover_and_two_corner_objects_do_not():
    assert requirements.keepout_objects_cover({"tracks": edges(*RECT)}, RECT)
    assert not requirements.keepout_objects_cover({"tracks": edges(*RECT)[:3]}, RECT)
    corners = [{"layer": 56, "keepout": True, "points_mm": [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)]} for x, y in ((10, 10), (17, 14))]
    assert not requirements.keepout_objects_cover({"regions": corners}, RECT)
    whole = {"layer": 56, "keepout": True, "points_mm": [(10, 10), (18, 10), (18, 15), (10, 15)]}
    assert requirements.keepout_objects_cover({"regions": [whole]}, RECT)


def test_turned_pads_and_fills_are_where_they_are():
    long_pad = pad(20.0, 12.0, 6.0, 0.4, 90.0)          # upright: x 19.8..20.2, so clear of a rectangle ending at 18
    assert requirements.copper_in({"pads": [long_pad]}, RECT) == []
    assert requirements.copper_in({"pads": [dict(long_pad, rot=0.0)]}, RECT)
    fill = {"layer": 1, "x1_mm": 17.8, "y1_mm": 7.0, "x2_mm": 18.2, "y2_mm": 9.8, "rot": 0.0}
    assert requirements.copper_in({"fills": [fill]}, RECT) == []
    assert requirements.copper_in({"fills": [dict(fill, y2_mm=10.5, y1_mm=7.7, rot=90.0)]}, RECT) == []
    assert requirements.copper_in({"pads": [pad(19.0, 16.0, 4.0, 0.4, 45.0)]}, RECT)


ITEMS = [{"id": "ko_br", "kind": "keepout"}, {"id": "edge-1", "kind": "edge", "target": "J1"}, {"id": "apart-1", "kind": "keep_apart", "a": "U1", "b": "L1"},
         {"id": "ko_tl", "kind": "keepout"}]


@pytest.mark.parametrize("said,item,ok", [
    ("remove the requirement", "ko_br", False), ("delete that constraint please", "edge-1", False), ("תמחק את הדרישה", "ko_br", False),
    ("delete the keep-out", "ko_br", False),          # there are two: which one is not said
    ("delete requirement ko_br", "ko_br", True), ("remove the J1 edge rule", "edge-1", True), ("תמחק את הדרישה של J1", "edge-1", True),
    ("remove the J10 requirement", "edge-1", False), ("remove the distance rule between U1 and L1", "apart-1", True)])
def test_a_failing_requirement_is_named_by_id_or_its_own_words(said, item, ok):
    assert constraints._asked("remove", item, said, said, ITEMS) is ok


@pytest.mark.parametrize("op", ["remove", "update"])
@pytest.mark.parametrize("said", ["move J1 2 mm left", "remove the silk text on J1", "move J1 to the edge", "remove the keep-out near J1",
                                  "תזיז את J1 שמאלה"])
def test_talking_about_the_part_is_not_talking_about_its_requirement(op, said):
    items = [dict(i, note="rule") if i["id"] == "edge-1" else i for i in ITEMS]
    assert constraints._asked(op, "edge-1", said, said, items) is False


def test_the_zip_check_reads_the_board_and_its_origin():
    import io
    import zipfile
    import jlc_upload
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("B.GTS", "%FSLAX46Y46*%\n%MOMM*%\n%ADD10C,1.0*%\nD10*\nX1000000Y1000000D03*\nM02*\n")
    skipped = []
    with zipfile.ZipFile(buf) as z:
        jlc_upload.geometry_problems(z, [{"name": "B.GTS", "group": "mask"}], skipped, pcb=FIXTURES / "finished-board.PcbDoc")
    assert not any("PcbDoc could not be read" in s for s in skipped), skipped
    assert any("could not be matched" in s for s in skipped), skipped


def test_a_board_that_cannot_be_matched_names_no_opening_a_pad():
    mask = "%FSLAX46Y46*%\n%MOMM*%\n%ADD11R,1.100X0.700*%\nD11*\nX10000000Y30000000D03*\nX11150000Y30000000D03*\nM02*\n"
    msgs, skipped = gg.problems({"mask": [mask], "copper": [mask]}, {"vias": [], "pads": [pad(90.0, 90.0, 1, 1)], "mask_sides": [1]})
    webs = [m for m in msgs if "mask web" in m]
    assert webs and "not determined" in webs[0] and "a pad and a pad" not in webs[0]
    assert any("could not be matched" in s for s in skipped)


def test_a_corrupt_value_in_any_stack_family_is_not_altiums_default():
    got = pcbdoc.read_stack(FIXTURES / "fresh-4layer.PcbDoc")
    assert pcbdoc.stack_is_altium_default(got)
    fam = random.SystemRandom().choice(["v9", "v8", "cache", "legacy"])
    got[fam][1] = dict(got[fam][1], er=2.2)
    assert not pcbdoc.stack_is_altium_default(got)


def test_a_corrupt_difat_is_refused_cleanly(tmp_path):
    p = tmp_path / "x.PcbDoc"
    shutil.copy2(FIXTURES / "fresh-4layer.PcbDoc", p)
    body = pcbdoc._board6_text(p).encode("latin-1") + b"\0"
    raw = bytearray(p.read_bytes())
    raw[68:76] = struct.pack("<II", 10 ** 7, 1)          # a DIFAT sector far past the end of the file
    p.write_bytes(raw)
    with pytest.raises(ole.AltiumReadError):
        ole.grow_stream(p, "Board6/Data", struct.pack("<I", len(body)) + body)
    assert p.read_bytes() == bytes(raw)
