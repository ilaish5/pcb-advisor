"""W34: the CPL holds the pad bounding-box centre, the manifest states the rule, offsets are flagged, and the outputs check
validates the uploaded CPL by sha256."""
import hashlib
import json
import math
import pathlib
import random
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import outputs_check  # noqa: E402
import pin_decisions  # noqa: E402
import project as project_mod  # noqa: E402
import store  # noqa: E402
from skills import export_cpl  # noqa: E402


def _corners(p):
    a = math.radians(p["rot"])
    out = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * p["sx_mm"] / 2, sy * p["sy_mm"] / 2
            out.append((p["x_mm"] + x * math.cos(a) - y * math.sin(a), p["y_mm"] + x * math.sin(a) + y * math.cos(a)))
    return out


@pytest.mark.parametrize("seed", range(20))
def test_random_asymmetric_rotated_pads_give_the_copper_box_centre(seed):
    rng = random.Random(seed)
    pads = [{"ref": "J1", "x_mm": rng.uniform(-8, 8), "y_mm": rng.uniform(-8, 8), "sx_mm": rng.uniform(0.2, 4),
             "sy_mm": rng.uniform(0.2, 4), "rot": rng.choice([0, 90, 180, 270, rng.uniform(0, 360)])}
            for _ in range(rng.randint(2, 12))]
    pts = [c for p in pads for c in _corners(p)]
    want = ((min(x for x, _ in pts) + max(x for x, _ in pts)) / 2, (min(y for _, y in pts) + max(y for _, y in pts)) / 2)
    got = export_cpl.pad_centres({"pads": pads})["J1"]
    assert math.dist(got, want) < 1e-9


def test_a_copperless_peg_hole_does_not_move_the_pad_box():
    pad = {"ref": "J1", "x_mm": 0.0, "y_mm": 0.0, "sx_mm": 1.0, "sy_mm": 1.0}
    peg = {"ref": "J1", "x_mm": 20.0, "y_mm": 0.0, "sx_mm": 0.7, "sy_mm": 0.7, "hole_mm": 0.7, "plated": False}
    assert export_cpl.pad_centres({"pads": [pad, peg]}) == {"J1": (0.0, 0.0)}


def test_a_peg_outside_the_copper_is_flagged_but_does_not_move_the_cpl_point():
    doc = _doc()
    doc["pads"].append({"ref": "U7", "x_mm": 20.0, "y_mm": 13.0, "sx_mm": 0.7, "sy_mm": 0.7, "hole_mm": 0.7, "plated": False})
    assert export_cpl.pad_centres(doc)["U7"] == (20.0, 10.0)
    assert [f["ref"] for f in export_cpl.placement_findings(doc)[0]] == ["U7"]


def _doc(offset=(0.0, 0.0), body=(0.0, 0.0)):
    """Two parts: R1 centred everywhere; U7 with its origin `offset` and its 3D body `body` from the pad centre."""
    pads = [{"ref": r, "x_mm": x + dx, "y_mm": 10.0, "sx_mm": 1.0, "sy_mm": 1.0} for r, x in (("R1", 5.0), ("U7", 20.0)) for dx in (-1, 1)]
    comps = [{"ref": "R1", "x_mm": 5.0, "y_mm": 10.0, "rotation": 0.0, "layer": "TOP", "body_bbox_mm": [4, 9, 6, 11]},
             {"ref": "U7", "x_mm": 20.0 + offset[0], "y_mm": 10.0 + offset[1], "rotation": 0.0, "layer": "TOP",
              "body_bbox_mm": [19 + body[0], 9 + body[1], 21 + body[0], 11 + body[1]]}]
    return {"components": comps, "pads": pads}


def test_only_offsets_over_a_quarter_mm_are_production_findings():
    assert export_cpl.placement_findings(_doc((0.2, 0.0), (0.2, 0.0)))[0] == []
    for kw in ({"offset": (0.4, 0.0)}, {"body": (0.0, -0.9)}):
        found, unread = export_cpl.placement_findings(_doc(**kw))
        assert [f["ref"] for f in found] == ["U7"] and not unread
        assert found[0]["class"] == "production" and "CPL" in found[0]["text"]


def test_a_part_without_a_body_says_it_was_not_read():
    doc = _doc()
    doc["components"][1]["body_bbox_mm"] = None
    assert export_cpl.placement_findings(doc) == ([], ["U7"])


@pytest.fixture
def linked(home, empty, monkeypatch, tmp_path):
    """A project linked to a stand-in PcbDoc holding _doc() with U7's origin 0.6 mm off."""
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"x")
    monkeypatch.setattr(export_cpl, "read_pcbdoc", lambda _p, **_k: _doc((0.6, 0.0)))
    monkeypatch.setattr(export_cpl, "board_origin_mm", lambda _p: (0.0, 0.0))
    monkeypatch.setattr(project_mod, "altium_link", lambda _p: {"pcb_file": str(pcb)})
    return empty


def test_the_export_writes_the_rule_the_hash_and_the_findings_into_the_order_manifest(linked):
    res = export_cpl.export_cpl(linked)
    data = outputs_check.upload_cpl(linked).read_bytes()
    assert res["sha256"] == hashlib.sha256(data).hexdigest()
    assert "pad bounding-box centre" in res["rule"] and any("U7" in w for w in res["warnings"])
    man = json.loads(next((store.pdir(linked) / "exports").glob("*_order_manifest.json")).read_text(encoding="utf-8"))
    assert "pad bounding-box centre" in man["cpl"]["rule"] and man["cpl"]["sha256"] == res["sha256"] and man["cpl"]["current"]
    assert [t.split(":")[0] for t in man["cpl_findings"]] == ["U7"] and "CPL" in man["cpl_findings"][0]
    assert pin_decisions.write_manifest(linked)                  # a later rewrite keeps it
    assert "U7" in next((store.pdir(linked) / "exports").glob("*_order_manifest.json")).read_text(encoding="utf-8")


def _pick_place(tmp_path):
    f = tmp_path / "Pick Place for b.txt"
    f.write_text("Altium's own file", encoding="utf-8")
    return f


def _cpl_entry(res):
    return next(e for e in res["expected"] if e["kind"] == "cpl")


def test_altiums_pick_place_file_does_not_stand_for_the_uploaded_cpl(linked, tmp_path):
    res = outputs_check.verify(linked, [_pick_place(tmp_path)], options={"assembly": True})
    assert _cpl_entry(res)["found"] == [] and "Pick and place (CPL)" in res["missing"] and not res["ok"]


def test_the_uploaded_cpl_is_checked_by_sha256_and_goes_stale(linked, tmp_path):
    export_cpl.export_cpl(linked)
    path = outputs_check.upload_cpl(linked)
    res = outputs_check.verify(linked, [_pick_place(tmp_path)], options={"assembly": True})
    ent = _cpl_entry(res)
    assert ent["found"] == [path.name] and ent["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert res["cpl"]["problems"] == []
    outputs_check.save(linked, res)
    path.write_text(path.read_text(encoding="utf-8").replace("5.0000mm", "5.5000mm"), encoding="utf-8")
    stale = outputs_check.load(linked)
    assert stale["stale"] and not stale["ok"] and path.name in stale["message"]
    again = outputs_check.verify(linked, [], options={"assembly": True})
    assert not again["ok"] and any("R1" in p for p in again["cpl"]["problems"])
    export_cpl.export_cpl(linked)                                # one click back: export again, the record follows the file
    fixed = outputs_check.load(linked)
    assert not fixed.get("stale") and fixed["cpl"]["problems"] == []
    assert _cpl_entry(fixed)["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------- review round 1


def test_a_round_pad_turned_does_not_grow_but_a_rounded_rectangle_is_not_a_circle():
    pad = {"ref": "J1", "x_mm": 0.0, "y_mm": 0.0, "sx_mm": 1.0, "sy_mm": 1.0, "rot": 45.0, "shape": 1}
    assert export_cpl.pad_extent(pad) == pytest.approx((-0.5, -0.5, 0.5, 0.5))
    assert export_cpl.pad_extent({**pad, "shape_ext": 9})[2] > 0.6


def test_a_slotted_unplated_peg_is_no_copper():
    peg = {"ref": "J1", "x_mm": 5.0, "y_mm": 0.0, "sx_mm": 2.0, "sy_mm": 0.8, "hole_mm": 0.8, "plated": False}
    assert export_cpl.pad_extent(peg) is None


def test_the_flag_text_and_its_data_hold_the_same_numbers():
    doc = _doc((0.6, 0.0))
    doc["pads"].append({"ref": "U7", "x_mm": 26.0, "y_mm": 10.0, "sx_mm": 0.7, "sy_mm": 0.7, "hole_mm": 0.7, "plated": False})
    f = export_cpl.placement_findings(doc)[0][0]
    assert max(f["gaps_mm"].values()) == f["worst_mm"]
    for name, v in f["gaps_mm"].items():
        assert (f"{name} {v:.2f} mm" in f["text"]) == (v > export_cpl.CPL_FLAG_MM)
    assert math.hypot(*f["pad_to_origin_mm"]) == pytest.approx(f["gaps_mm"]["pad centre to origin"], abs=0.002)


def test_a_designator_listed_twice_is_a_problem(linked, tmp_path):
    export_cpl.export_cpl(linked)
    path = outputs_check.upload_cpl(linked)
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(lines + [lines[1]]) + "\n", encoding="utf-8")
    assert any("more than once" in p for p in outputs_check.check_cpl(linked)["problems"])


def test_a_cpl_that_is_there_is_checked_without_assembly(linked, tmp_path):
    export_cpl.export_cpl(linked)
    outjob = tmp_path / "none.OutJob"
    res = outputs_check.verify(linked, [_pick_place(tmp_path)], outjob=outjob, options={"assembly": False})
    assert _cpl_entry(res)["sha256"] == hashlib.sha256(outputs_check.upload_cpl(linked).read_bytes()).hexdigest()


def test_exporting_again_clears_a_stale_absent_or_empty_cpl(linked, tmp_path):
    export_cpl.export_cpl(linked)
    name = outputs_check.upload_cpl(linked).name
    res = outputs_check.verify(linked, [], options={"assembly": True})
    outputs_check.save(linked, {**res, "absent": [name], "empty": [name], "expected": [], "ok": False})
    export_cpl.export_cpl(linked)
    fixed = outputs_check.load(linked)
    assert fixed["absent"] == [] and fixed["empty"] == [] and _cpl_entry(fixed)["sha256"]
