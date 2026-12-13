"""UX 17 (alti-S3: J1, J2 3D bodies): a STEP model's legs are checked against the footprint's holes (synthetic cases)."""
import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))

import partlib_land as land  # noqa: E402
from partlib_convert import MM  # noqa: E402
from test_wave4_verify_fixes import _node_bin  # noqa: E402


def hole(x, y, d, slot=0.0, rot=0):
    """A drilled PAD spec line from mm."""
    return (f"PAD|H|{x * MM}|{y * MM}|0|Multi Layer|0|{d * MM}|{2 if slot else 0}|{slot * MM}|{rot}|{d * MM}|{d * MM}|2|")


def smd(x, y):
    return f"PAD|1|{x * MM}|{y * MM}|0|Top Layer|1|0|0|0|0|40|40|2|"


def leg(x, y, w=0.6, h=0.6, depth=0.6):
    return [(x + a, y + b, z) for a in (-w / 2, w / 2) for b in (-h / 2, h / 2) for z in (-depth, 0.0)]


def body(x0, y0, x1, y1):
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (0.0, 2.0)]


PEGS = [hole(-4.9, -5.5, 1.0), hole(3.1, -5.5, 1.0)]
MODEL = {"rx": 0.0, "ry": 0.0, "rz": 0.0, "dx": 0.0, "dy": 0.0, "seat": 0}


def test_a_model_whose_pegs_miss_the_holes_is_moved_onto_them():
    points = leg(-4, 0, 0.8, 0.8) + leg(4, 0, 0.8, 0.8) + body(-6, -4, 10, 11)
    state, m = land.align_model(PEGS, points, MODEL)
    assert state == "moved"
    assert (m["dx"] / MM, m["dy"] / MM) == pytest.approx((-0.9, -5.5), abs=0.01)
    assert land.align_model(PEGS, points, m) == ("fits", m)


def test_a_turned_model_is_measured_after_its_turn_and_slots_count():
    holes = [hole(x, 1.7, 0.8, 1.5, 90) for x in (-4.3, 4.3)] + [hole(x, -2.5, 0.8, 1.2, 90) for x in (-4.3, 4.3)]
    points = [p for x in (-4.3, 4.3) for p in leg(x, -4.17, 0.3, 1.05) + leg(x, 0.0, 0.3, 0.8)]     # before the 180 deg turn
    state, m = land.align_model(holes, points, {**MODEL, "rz": 180.0})
    assert state == "moved" and m["rz"] == 180.0
    assert (m["dx"] / MM, m["dy"] / MM) == pytest.approx((0, -2.47), abs=0.03)


def test_a_model_that_already_fits_is_left_alone():
    assert land.align_model(PEGS, leg(-4.9, -5.5, 0.8, 0.8) + leg(3.1, -5.5, 0.8, 0.8), MODEL) == ("fits", MODEL)


@pytest.mark.parametrize("holes, points", [
    ([hole(x, 0, 1.0) for x in (0, 2.54, 5.08, 7.62)], leg(10, 0, 0.6, 0.6) + leg(12.54, 0, 0.6, 0.6)),    # three places fit
    (PEGS, leg(1, 1, 0.8, 0.8)),                                                                          # one leg proves nothing
    (PEGS, leg(-3, 0, 0.8, 0.8) + leg(3, 0, 0.8, 0.8)),                                                   # the spacing is wrong
])
def test_an_ambiguous_or_impossible_match_is_never_guessed(holes, points):
    assert land.align_model(holes, points, MODEL) == ("unaligned", MODEL)


def test_without_holes_or_legs_nothing_is_checked():
    assert land.align_model([smd(-1, 0), smd(1, 0)], leg(0, 0, depth=0.6) + body(-1, -1, 1, 1), MODEL) == (None, MODEL)
    assert land.align_model(PEGS, body(-1, -1, 1, 1), MODEL) == (None, MODEL)


def _step(points):
    ents = [f"#{10 + 2 * i} = CARTESIAN_POINT ( 'NONE', ( {x}, {y}, {z} ) ) ;\n#{11 + 2 * i} = VERTEX_POINT ( 'NONE', #{10 + 2 * i} ) ;"
            for i, (x, y, z) in enumerate(points)]
    refs = ", ".join(f"#{11 + 2 * i}" for i in range(len(points)))
    return ("ISO-10303-21;\nDATA;\n" + "\n".join(ents) + f"\n#1 = MANIFOLD_SOLID_BREP ( 'NONE', #2 ) ;\n#2 = CLOSED_SHELL ( 'NONE', ( {refs} ) ) ;\n"
            "#3 = ( LENGTH_UNIT ( ) NAMED_UNIT ( * ) SI_UNIT ( .MILLI., .METRE. ) ) ;\nENDSEC;\n")


def _finish(tmp_path, points):
    f = tmp_path / "m.step"
    f.write_text(_step(points), encoding="latin-1")
    entry = {"fp": {"name": "CONN", "lines": PEGS + [smd(-1, 0), smd(1, 0)]}, "source": "easyeda", "steps": [f], "model": dict(MODEL)}
    return entry, land.finish(entry)


def test_finish_puts_the_move_where_altium_gets_it_and_drops_the_body_offset_warning(tmp_path):
    entry, out = _finish(tmp_path, leg(-4, 0, 0.8, 0.8) + leg(4, 0, 0.8, 0.8) + body(-6, -4, 10, 11))
    assert out["model3d"] == "moved" and entry["model"]["dy"] / MM == pytest.approx(-5.5, abs=0.01)
    assert not [i for i in out["issues"] if "3D model" in i]
    again = land.finish(entry)
    assert again["model3d"] == "fits" and (again["offsets"], again["findings"]) == (out["offsets"], out["findings"])


def test_finish_names_the_model_position_when_it_cannot_align(tmp_path):
    entry, out = _finish(tmp_path, leg(-3, 0, 0.8, 0.8) + leg(3, 0, 0.8, 0.8) + body(4, 4, 8, 8))
    assert out["model3d"] == "unaligned" and entry["model"] == MODEL
    said = " ".join(out["issues"])
    assert "3D model's position is wrong" in said and "3D model's body is off" not in said


def test_the_3d_icon_is_not_green_when_the_model_is_not_aligned():
    node = _node_bin()
    if not node:
        pytest.skip("no node")
    src = (REPO / "ui" / "js" / "views" / "pages.js").read_text(encoding="utf-8")
    fn = src[src.index("function libModelStates("):src.index("function libIconsHTML(")]
    js = ("const libPinsState = () => ['ok', ''];\n" + fn +
          "const r = {symbol: true, footprint: true, step: true};\n"
          "console.log([{...r, model3d: 'unaligned'}, {...r, model3d: 'moved'}, r].map(x => libModelStates(x)[2][1]).join(' '));")
    out = subprocess.run([node, "-e", js], capture_output=True, text=True, check=True).stdout.split()
    assert out == ["bad", "ok", "ok"]


def test_one_finding_when_the_library_already_says_the_model_is_off():
    """UX 17 x placer's stray-body rule: a footprint whose library line says the 3D model position is wrong (model_said) gets no second
    'sits N mm away from its pads' finding from the placer; the body is still left out of its size (one rule)."""
    from altium import layout
    fp = {"name": "CONN", "pads": [{"name": "1", "x": 0, "y": 0, "w": 1, "h": 1}]}
    assert layout.stray_body_text("CONN", 5.0) and not layout.stray_body_mm(fp)
    src = (REPO / "scripts" / "altium" / "layout.py").read_text(encoding="utf-8")
    assert 'footprints[name].get("model_said")' in src
    assert 'model3d") == "unaligned"' in (REPO / "scripts" / "altium" / "bridge.py").read_text(encoding="utf-8")
