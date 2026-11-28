"""W15, W17, W18, W19: the pitch, the courtyard, the offsets and the exposed-pad paste of built footprints (synthetic cases)."""
import math
import pathlib
import random
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import model_preview as mp  # noqa: E402
import partlib_land as land  # noqa: E402
from partlib_convert import MM  # noqa: E402


def pad(num, x, y, w, h, rot=0, layer="Top Layer", hole=0.0):
    """A PAD spec line from mm."""
    return (f"PAD|{num}|{x * MM}|{y * MM}|{rot}|{layer}|1|{hole * MM}|0|0|0|{w * MM}|{h * MM}|2|")


def two_rows(pitch, n, span=5.0, w=0.25, h=1.0, dx=0.0, dy=0.0):
    out = []
    for row, y in enumerate((-span / 2, span / 2)):
        out += [pad(row * n + i + 1, dx + (i - (n - 1) / 2) * pitch, dy + y, min(w, pitch * 0.6), h) for i in range(n)]
    return out


def facts(lines):
    return mp.footprint_from_lines("X", lines, "build spec")


# ---------------------------------------------------------------- W15 pitch

@pytest.mark.parametrize("seed", range(40))
def test_the_pitch_is_the_spacing_of_the_largest_row_whatever_else_is_there(seed):
    rng = random.Random(seed)
    pitch = round(rng.uniform(0.4, 2.54), 3)
    n = rng.randint(4, 12)
    lines = two_rows(pitch, n, span=rng.uniform(4, 9))
    edge = (n - 1) / 2 * pitch
    for i, x in enumerate((-edge - 3, edge + 3)):                      # shield tabs, near each other in y
        lines += [pad(f"S{i}{j}", x, y, 1.1, 2.0) for j, y in enumerate((-0.9, 0.9))]
    lines.append(pad("EP", 0, 0, 2.0, 2.0))
    rng.shuffle(lines)
    assert facts(lines)["pitch"] == pytest.approx(pitch, abs=0.006)


def test_a_few_equal_far_pads_beside_close_odd_ones_do_not_become_the_pitch():
    # the 27/11 crystal shape: four equal pads far apart; their own spacing, not a snapped neighbour distance
    lines = [pad(i + 1, x, y, 1.4, 1.2) for i, (x, y) in enumerate(((-1.1, -0.85), (1.1, -0.85), (1.1, 0.85), (-1.1, 0.85)))]
    assert facts(lines)["pitches"] == [1.7]          # a lone second pair is no pitch


def test_every_distinct_pitch_is_listed():
    lines = two_rows(0.5, 8) + [pad(f"B{i}", 8 + i * 1.27, 0, 0.6, 0.6) for i in range(4)]
    assert facts(lines)["pitches"] == [0.5, 1.27]


def test_one_pad_has_no_pitch():
    assert facts([pad(1, 0, 0, 1, 1)])["pitch"] is None


# ---------------------------------------------------------------- W17 courtyard

def court(lines):
    pts = []
    for ln in lines:
        f = ln.split("|")
        if f[0] == "TRACK" and f[6] == land.COURT:
            pts += [(float(f[1]) / MM, float(f[2]) / MM), (float(f[3]) / MM, float(f[4]) / MM)]
    assert len(pts) == 8, "one closed rectangle"
    assert all(pts.count(p) == 2 for p in pts), "closed"
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def encloses(c, box, by=land.EXCESS_MM):
    e = 1e-4
    return c[0] <= box[0] - by + e and c[1] <= box[1] - by + e and c[2] >= box[2] + by - e and c[3] >= box[3] + by - e


def track(x0, y0, x1, y1, layer):
    return f"TRACK|{x0 * MM}|{y0 * MM}|{x1 * MM}|{y1 * MM}|4|{layer}"


@pytest.mark.parametrize("seed", range(30))
def test_the_courtyard_holds_the_pads_and_a_body_bigger_than_them(seed):
    rng = random.Random(seed)
    lines = two_rows(1.27, 3, span=2.0)
    body = (-rng.uniform(0.5, 9), -rng.uniform(0.5, 9), rng.uniform(0.5, 9), rng.uniform(0.5, 9))
    lines.append(track(-1, -1, 1, -1, land.COURT))                     # an EasyEDA open outline
    got = land.finish_lines(lines, body, "easyeda")
    c = court(got)
    assert encloses(c, land.pad_box(lines)) and encloses(c, body)
    assert any(land.FAB in ln for ln in got)                           # the source outline is kept as fab drawing
    assert land.finish_lines(got, body, "easyeda") == got              # finishing twice changes nothing


def test_the_drawn_body_counts_when_there_is_no_model():
    lines = two_rows(1.27, 3, span=2.0) + [track(-6, -4, 6, 4, land.COURT)]
    assert encloses(court(land.finish_lines(lines, None, "easyeda")), (-6, -4, 6, 4))


def test_a_proper_courtyard_is_not_shrunk():
    lines = two_rows(1.27, 3, span=2.0) + [track(-7, -5, 7, 5, land.COURT)]
    c = court(land.finish_lines(lines, None, "kicad"))
    assert c == pytest.approx((-7, -5, 7, 5), abs=1e-4)


def _step(box, unit="SI_UNIT ( .MILLI., .METRE. )", extra=""):
    """A STEP file with a solid whose vertices are the corners of box, and a loose point far away."""
    ents, refs, n = [], [], 10
    for x in box[0::3]:
        for y in box[1::3]:
            for z in box[2::3]:
                ents += [f"#{n} = CARTESIAN_POINT ( 'NONE', ( {x}, {y}, {z} ) ) ;", f"#{n + 1} = VERTEX_POINT ( 'NONE', #{n} ) ;"]
                refs.append(f"#{n + 1}")
                n += 2
    return ("ISO-10303-21;\nDATA;\n" + "\n".join(ents) + f"\n#1 = MANIFOLD_SOLID_BREP ( 'NONE', #2 ) ;\n#2 = CLOSED_SHELL ( 'NONE', ( {', '.join(refs)} ) ) ;\n"
            f"#3 = ( LENGTH_UNIT ( ) NAMED_UNIT ( * ) {unit} ) ;\n#900 = CARTESIAN_POINT ( 'NONE', ( 90., 90., 90. ) ) ;\n"
            f"#901 = VERTEX_POINT ( 'NONE', #900 ) ;\n{extra}ENDSEC;\n")


def test_the_body_comes_from_the_solid_not_from_loose_geometry(tmp_path):
    f = tmp_path / "b.step"
    f.write_text(_step((-3.0, -2.0, 0.0, 3.0, 2.0, 1.0)), encoding="latin-1")
    assert land.read_body(f, {"rz": 90, "dx": 1 * MM})[0] == pytest.approx((-1, -3, 3, 3))
    f.write_text(_step((1.0, -0.5, 0.0, 3.0, 0.5, 1.0)), encoding="latin-1")          # off centre: +90 is counter-clockwise
    assert land.read_body(f, {"rz": 90})[0] == pytest.approx((-0.5, 1, 0.5, 3))


@pytest.mark.parametrize("text", [_step((0, 0, 0, 1, 1, 1), unit="SI_UNIT ( .CENTI., .METRE. )"),
                                  _step((0, 0, 0, 1, 1, 1), extra="#5 = NEXT_ASSEMBLY_USAGE_OCCURRENCE ( ) ;\n"), "not a step"])
def test_a_model_that_cannot_be_measured_is_said_to_be_not_read(tmp_path, text):
    f = tmp_path / "b.step"
    f.write_text(text, encoding="latin-1")
    entry = {"fp": {"name": "X", "lines": two_rows(1.27, 3)}, "source": "easyeda", "steps": [f], "model": None}
    res = land.finish(entry)
    assert res["offsets"]["body_to_pad_centre_mm"] is None
    assert any("not read" in m for m in res["issues"])


# ---------------------------------------------------------------- W18 offsets

@pytest.mark.parametrize("seed", range(30))
def test_random_offsets_are_measured_and_only_the_cpl_moving_ones_are_findings(seed):
    rng = random.Random(seed)
    dx, dy = rng.uniform(-3, 3), rng.uniform(-3, 3)
    bx, by = rng.uniform(-3, 3), rng.uniform(-3, 3)
    off = land.offsets(two_rows(1.0, 5, dx=dx, dy=dy), (dx + bx - 2, dy + by - 1, dx + bx + 2, dy + by + 1))
    assert off["origin_to_pad_centre_mm"] == pytest.approx([dx, dy], abs=0.002)
    assert off["body_to_pad_centre_mm"] == pytest.approx([bx, by], abs=0.002)
    codes = {f["code"] for f in land.offset_findings("X", off)}
    want = {c for c, v in (("origin_to_pad_centre", (dx, dy)), ("body_to_pad_centre", (bx, by))) if math.hypot(*v) > 0.251}
    if not want and math.hypot(dx + bx, dy + by) > 0.251:
        want = {"origin_to_body_centre"}
    assert codes == want
    for f in land.offset_findings("X", off):
        assert f["class"] == "production" and f["stage"] == "DFM" and "CPL" in f["text"]


# ---------------------------------------------------------------- W19 exposed pad paste

def coverage(lines, name="EP"):
    for i, ln in enumerate(lines):
        f = ln.split("|")
        if f[0] == "PAD" and f[1] == name:
            nxt = lines[i + 1].split("|")
            assert nxt[0] == "PASTE", "the exposed pad has no paste line"
            w, h, e = float(f[11]), float(f[12]), float(nxt[1])
            return (w + 2 * e) * (h + 2 * e) / (w * h)
    raise AssertionError("no pad " + name)


@pytest.mark.parametrize("seed", range(30))
def test_an_exposed_pad_of_any_size_gets_reduced_paste(seed):
    rng = random.Random(seed)
    n, pitch = rng.randint(2, 12), rng.choice([0.4, 0.5, 0.65, 0.8])
    span = n * pitch + 2.0
    side = rng.uniform(0.7, span - 1.4)
    lines = two_rows(pitch, n, span=span, w=0.25, h=0.6) + [pad("EP", 0, 0, side, side * rng.uniform(0.6, 1.0))]
    others = 0.6 * min(0.25, pitch * 0.6)
    if float(lines[-1].split("|")[11]) * float(lines[-1].split("|")[12]) / MM / MM < 4 * others:
        pytest.skip("too small to be a thermal pad")
    got, count = land.add_paste(lines)
    assert count == 1
    assert 0.5 <= coverage(got) <= 0.8
    assert land.add_paste(got) == (got, 1)


def test_an_end_tab_and_equal_pads_keep_their_full_paste():
    tabs = two_rows(1.0, 5) + [pad("S", -4.0, -2.5, 1.2, 2.0), pad("T", 4.0, 2.5, 1.2, 2.0)]
    assert land.add_paste(tabs)[1] == 0
    assert land.add_paste(two_rows(1.27, 4))[1] == 0
    assert land.add_paste([pad(1, -1, 0, 1, 1), pad(2, 1, 0, 1, 1), pad(3, 0, 0, 3, 3)])[1] == 0       # nothing around it
    assert land.add_paste([pad(i + 1, i * 1.5, 0, 0.8, 1.5) for i in range(3)])[1] == 0


def test_the_preview_shows_the_paste_opening_and_the_courtyard():
    lines = land.finish_lines(two_rows(0.5, 8, span=6.0) + [pad("EP", 0, 0, 3, 3)], None, "easyeda")
    d = facts(lines)
    ep = next(p for p in d["pads"] if p["num"] == "EP")
    assert ep["paste_w"] * ep["paste_h"] == pytest.approx(0.65 * 9, abs=0.02)
    assert len(d["courtyard"]) == 4


def test_the_paste_basis_is_said_on_the_line_and_is_no_warning():
    import partlib
    lines = two_rows(0.5, 8, span=6.0) + [pad("EP", 0, 0, 3, 3)] + [track(-4, -4, 4, 4, land.FAB)]
    build = type("B", (), {"footprints": {"X": {"fp": {"name": "X", "lines": lines}, "source": "kicad", "steps": []}}})()
    manifest = {"U1": {"footprint": "X", "issues": [], "status": "ok"}}
    partlib._finish_footprints(build, manifest)
    assert "general knowledge" in manifest["U1"]["paste"]["basis"] and "not read" in manifest["U1"]["paste"]["basis"]
    assert manifest["U1"]["status"] == "ok"


def test_a_step_without_a_solid_is_not_measured(tmp_path):
    f = tmp_path / "b.step"
    f.write_text(_step((0, 0, 0, 1, 1, 1)).replace("MANIFOLD_SOLID_BREP", "GEOMETRIC_SET"), encoding="latin-1")
    body, why = land.read_body(f, None)
    assert body is None and "solid" in why


# ---------------------------------------------------------------- the build step

def test_every_line_that_uses_a_footprint_gets_its_offsets_and_findings():
    import partlib
    build = type("B", (), {"footprints": {"X": {"fp": {"name": "X", "lines": two_rows(1.0, 4, dx=2.0)}, "source": "kicad", "steps": []}}})()
    manifest = {"R1": {"footprint": "X", "issues": [], "status": "ok"}, "R2": {"footprint": "X", "issues": [], "status": "error"},
                "R3": {"issues": ["not built"], "status": "error"}}
    partlib._finish_footprints(build, manifest)
    for key in ("R1", "R2"):
        assert manifest[key]["offsets"]["origin_to_pad_centre_mm"] == [2.0, 0.0]
        assert manifest[key]["findings"][0]["class"] == "production"
    assert manifest["R1"]["status"] == "warn" and manifest["R2"]["status"] == "error"
    assert "offsets" not in manifest["R3"]


# ---------------------------------------------------------------- review round 1


def test_a_body_off_the_origin_is_a_finding_when_two_small_offsets_add_up():
    off = {"origin_to_pad_centre_mm": [0.2, 0.0], "body_to_pad_centre_mm": [0.2, 0.0]}
    found = land.offset_findings("X", off)
    assert [f["code"] for f in found] == ["origin_to_body_centre"] and found[0]["offset_mm"] == [0.4, 0.0]


def test_the_library_view_carries_the_findings_and_a_paste_that_was_not_read(monkeypatch):
    import store
    finding = {"class": "production", "stage": "DFM", "text": "Production (CPL/DFM): footprint X: off"}
    man = {"k": {"footprint": "X", "issues": [finding["text"]], "findings": [finding], "paste": {"pads": 1, "coverage": 0.65}}}
    monkeypatch.setattr(store, "library_manifest", lambda p: man)
    monkeypatch.setattr(store, "bom", lambda p, write=True: [{"key": "k", "library": "ok"}])
    row = store.library_view("p")[0]
    assert row["findings"] == [finding] and "not read" in row["paste"]["text"]


def test_missing_pins_pairs_tabs_and_pegs_are_no_pitch():
    sot = [pad(i + 1, x, y, 0.6, 1.0) for i, (x, y) in enumerate(((-0.95, -1.3), (0, -1.3), (0.95, -1.3), (0.95, 1.3), (-0.95, 1.3)))]
    assert facts(sot)["pitches"] == [0.95]
    split = [pad(i + 1, x, 0, 0.3, 1.0) for i, x in enumerate((0, 0.5, 1.0, 1.5, 3.0, 3.5, 4.0, 4.5, 6.0, 7.5))]
    assert facts(split)["pitches"] == [0.5]
    tabs = [pad(i + 1, i * 0.5, 0, 0.3, 1.0) for i in range(6)] + [pad("S1", -2, 2, 1, 1.6), pad("S2", -2, 3.2, 1, 1.6)]
    assert facts(tabs)["pitches"] == [0.5]
    peg = lambda x: f"PAD||{x * MM}|{5 * MM}|0|Multi-Layer|0|{1.0 * MM}|0|0|0|{1.0 * MM}|{1.0 * MM}|1|"
    header = [pad(i + 1, i * 2.54, 0, 1.7, 1.7, hole=1.0, layer="Multi-Layer") for i in range(4)] + [peg(-3), peg(10)]
    assert facts(header)["pitches"] == [2.54]


def test_comments_and_a_spread_out_sense_do_not_shrink_the_body(tmp_path):
    f = tmp_path / "b.step"
    text = _step((-3.0, -2.0, 0.0, 3.0, 2.0, 1.0)).replace("DATA;\n", "DATA;\n/* #77 = x ; ENDSEC */\n")
    text = text.replace("VERTEX_POINT ( 'NONE', #10 ) ;", "VERTEX_POINT ( 'NONE', /* c */ #10 ) ;")
    f.write_text(text, encoding="latin-1")
    assert land.read_body(f, None)[0] == pytest.approx((-3, -2, 3, 2))


def _arc_step(sense, placement="#33, #34, #35"):
    """A half circle of radius 2 from (2, 0) to (-2, 0): its top or bottom is reached only through the edge sense."""
    extra = ("#30 = CARTESIAN_POINT ( 'a', ( 2., 0., 0. ) ) ;\n#31 = CARTESIAN_POINT ( 'b', ( -2., 0., 0. ) ) ;\n"
             "#33 = CARTESIAN_POINT ( 'c', ( 0., 0., 0. ) ) ;\n#34 = DIRECTION ( 'z', ( 0., 0., 1. ) ) ;\n"
             "#35 = DIRECTION ( 'x', ( 1., 0., 0. ) ) ;\n#40 = VERTEX_POINT ( '', #30 ) ;\n#41 = VERTEX_POINT ( '', #31 ) ;\n"
             f"#42 = AXIS2_PLACEMENT_3D ( '', {placement} ) ;\n#43 = CIRCLE ( '', #42, 2. ) ;\n"
             f"#44 = EDGE_CURVE ( '', #40, #41, #43, {sense} ) ;\n#2 = CLOSED_SHELL ( '', ( #44 ) ) ;\n")
    return ("ISO-10303-21;\nDATA;\n#1 = MANIFOLD_SOLID_BREP ( '', #2 ) ;\n"
            "#3 = ( LENGTH_UNIT ( ) NAMED_UNIT ( * ) SI_UNIT ( .MILLI., .METRE. ) ) ;\n" + extra + "ENDSEC;\n")


@pytest.mark.parametrize("placement", ["#33, #34, #35", "#33, $, $", "#33, $, #35", "#33, #34, $"])
def test_arc_edges_with_any_spacing_and_default_directions(placement):
    pts, why = land.step_points(_arc_step("\n .T. \n", placement))
    assert not why and max(p[1] for p in pts) == pytest.approx(2.0)
    pts, why = land.step_points(_arc_step(".F.", placement))
    assert not why and min(p[1] for p in pts) == pytest.approx(-2.0)


def test_an_unreadable_entity_is_not_read_rather_than_smaller():
    for broken in (_arc_step(".U."), _arc_step(".T.").replace("#43 = CIRCLE", "#99 = CIRCLE"),
                   _arc_step(".T.").replace("( 2., 0., 0. )", "( 2., x, 0. )")):
        pts, why = land.step_points(broken)
        assert pts == [] and "read" in why


def test_round_pads_do_not_grow_when_turned_and_slotted_pegs_are_no_copper():
    line = pad(1, 0, 0, 1.0, 1.0, rot=45).replace("|2|", "|1|")
    assert land.pad_box([line]) == pytest.approx((-0.5, -0.5, 0.5, 0.5))
    slot = f"PAD||{5 * MM}|0|0|Multi-Layer|0|{0.8 * MM}|2|{2.0 * MM}|0|{2.0 * MM}|{0.8 * MM}|1|"
    assert land.pad_box([line, slot]) == pytest.approx((-0.5, -0.5, 0.5, 0.5))


@pytest.mark.parametrize("n", [2, 4, 6])
def test_a_small_package_exposed_pad_gets_reduced_paste(n):
    leads = []
    for i in range(n // 2):
        x = (i - (n // 2 - 1) / 2) * 0.65
        leads += [pad(2 * i + 1, x, -1.0, 0.3, 0.6), pad(2 * i + 2, x, 1.0, 0.3, 0.6)]
    got, count = land.add_paste(leads + [pad("EP", 0, 0, 0.7, 0.7)])
    assert count == 1 and 0.5 <= coverage(got) <= 0.8


def _pcblib(monkeypatch, pads):
    import altium.lib
    monkeypatch.setattr(altium.lib, "read_pcblib", lambda p: {"footprints": [{"name": "X", "pads": pads}]})
    land._READ.clear()


def test_the_paste_is_said_only_as_read_from_the_pcblib(tmp_path, monkeypatch):
    lib = tmp_path / "a.PcbLib"
    lib.write_bytes(b"x")
    paste = {"pads": 1, "coverage": 0.65}
    manual = {"paste_mode": 2, "paste_expansion": land.paste_expansion(100, 100), "xsize": 100, "ysize": 100}
    _pcblib(monkeypatch, [manual])
    assert "read from the built PcbLib: 65 %" in land.paste_text(paste, lib, "X")
    _pcblib(monkeypatch, [{**manual, "paste_mode": 1, "paste_expansion": 0.0}])
    assert "full paste" in land.paste_text(paste, lib, "X")
    assert "not read" in land.paste_text(paste, tmp_path / "none.PcbLib", "X")
    assert "not read" in land.paste_text(paste, None, "X")
