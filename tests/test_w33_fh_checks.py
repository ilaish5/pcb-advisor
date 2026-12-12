"""F-H: DRC lines classed by their measured value; a width rule no pin can take named before routing; parts and copper near the edge."""
import random
import time

import board_results
import readiness
from altium import route
from checks import edge

SLIVER = "Minimum Solder Mask Sliver Constraint (Gap=0.1mm) (All),(All)"
RULES = {SLIVER: 2, "Silk To Silk Clearance Constraint (Clearance=0.254mm) (All),(All)": 1, "Short-Circuit Constraint (Allowed=No) (All),(All)": 1}
LINES = [f"{SLIVER}: Minimum Solder Mask Sliver Constraint: (3.685mil < 6mil) Between Pad A and Via B [3.685mil]",
         f"{SLIVER}: Minimum Solder Mask Sliver Constraint: (5mil < 6mil) Between Pad C and Pad D [5mil]"]


def test_lines_are_classed_by_their_measured_value():
    got = readiness.classify(RULES, LINES, 4)
    assert got == {"JLC-reject": 2, "JLC-accept": 1, "cosmetic": 1, "unclassified": 0}      # 3.685 mil < 0.10 mm < 5 mil; the short
    assert readiness.line_class("Board Clearance Constraint (Gap=0mm) (All): (11.811mil < 12mil) Between ...") == "JLC-accept"
    assert readiness.line_class("Board Clearance Constraint (Gap=0mm) (All): (Collision < 12mil) Between ...") == "JLC-reject"
    assert readiness.line_class("Net Antennae (Tolerance=0mm) (All): Net Antennae: Via (1mm,1mm)") == "unclassified"
    assert "1 JLC-reject, 1 JLC-accept, 1 cosmetic, 1 open connection(s) or short(s)" in board_results.drc_summary(
        {"drc_line": "x, total 4", "rules": RULES, "violations": LINES, "total": 4})


def test_spacing_is_judged_by_the_object_pair_or_not_at_all():
    c = "Clearance Constraint (Gap=0.2mm) (All),(All): Clearance Constraint: (4.724mil < 7.874mil) Between "          # 0.12 mm
    assert readiness.line_class(c + "Pad U1-1(1mm,1mm) on Top Layer And Pad U1-2(2mm,1mm) on Top Layer", 2) == "JLC-reject"
    assert readiness.line_class(c + "Pad U1-1(1mm,1mm) on Top Layer And Track (1mm,1mm)(2mm,1mm) on Top Layer", 2) == "JLC-accept"
    assert readiness.line_class(c + "Via (1mm,1mm) And Region (2mm,1mm)", 2) == "unclassified"
    w = "Width Constraint (Min=0.127mm) (All): Width Constraint: Track Actual Width = 0.095mm"
    assert [readiness.line_class(w, n) for n in (2, 4, None)] == ["JLC-reject", "JLC-accept", "unclassified"]


def test_the_report_file_altium_writes_is_classed(tmp_path):
    from altium import bridge
    rep = tmp_path / "drc.txt"
    rep.write_text(f"Rule Violations|{SLIVER}|1\n{SLIVER}|||Minimum Solder Mask Sliver Constraint: (3.685mil < 6mil) Between Pad A and Via B [3.685mil]\n"
                   "Rule Violations|Total|1\n", encoding="cp1252")
    res = bridge.parse_drc(rep)
    assert res["complete"] and readiness.classify(res["rules"], res["violations"], res["total"])["JLC-reject"] == 1


def test_one_random_violation_more_changes_its_class_count():
    mil = random.SystemRandom().uniform(0.5, 3.5)
    more = LINES + [f"{SLIVER}: Minimum Solder Mask Sliver Constraint: ({mil:.3f}mil < 6mil) Between Pad E and Pad F"]
    got = readiness.classify(dict(RULES, **{SLIVER: 3}), more, 5)
    assert got["JLC-reject"] == readiness.classify(RULES, LINES, 4)["JLC-reject"] + 1 and sum(got.values()) == 5


def fine_pitch(net_min):
    """A row of 0.3 mm pads at 0.5 mm pitch; every pad's net also has a pad far away."""
    pads = []
    for i in range(10):
        for y, sx, sy, ref in ((10.0, 0.3, 1.2, "U1"), (20.0, 1.0, 1.0, "R")):
            pads.append({"ref": ref if ref == "U1" else f"R{i}", "name": str(i + 1), "net": f"N{i}", "layer": 1, "x_mm": 5 + 0.5 * i * (1 if ref == "U1" else 4),
                         "y_mm": y, "sx_mm": sx, "sy_mm": sy, "rot": 0.0, "shape": 2, "hole_mm": 0.0})
    doc = {"pads": pads, "nets": [f"N{i}" for i in range(10)], "tracks": [], "vias": [], "arcs": [], "fills": [], "regions": [], "rules": []}
    rules = dict(route.DEFAULTS, net_width={}, net_min=net_min)
    return doc, rules, [0.0, 0.0, 30.0, 25.0]


def test_a_random_infeasible_width_names_the_pin_quickly():
    rnd = random.SystemRandom()
    i, width = rnd.randrange(1, 9), rnd.uniform(0.5, 0.9)
    doc, rules, box = fine_pitch({f"N{i}": width})
    t0 = time.time()
    got = route.width_infeasible(doc, box, rules)
    assert time.time() - t0 < 10
    assert [n for n, _ in got] == [f"N{i}"] and f"U1-{i + 1}:" in got[0][1]
    doc, rules, box = fine_pitch({})
    assert route.width_infeasible(doc, box, rules) == []


def test_the_oracles_width_at_both_clearances_and_without_float_noise():
    for clearance in (0.127, 0.1524):
        doc, rules, box = fine_pitch({"N4": 15.748 * 0.0254})
        got = route.width_infeasible(doc, box, dict(rules, clearance=clearance))
        if clearance < 0.15:       # 0.15 mm of room is left beside a 0.4 mm track: legal at 5 mil, so nothing is refused
            assert got == [], got
        else:
            assert [n for n, _ in got] == ["N4"] and "0.4 mm track" in got[0][1], got


def test_a_board_of_another_weight_or_colour_judges_no_measured_line():
    got = readiness.classify(RULES, LINES, 4, 2, measured=False)
    assert got == {"JLC-reject": 1, "JLC-accept": 0, "cosmetic": 1, "unclassified": 2}


def test_a_random_unplated_hole_gets_a_keepout_around_it():
    from altium import bridge
    rnd = random.SystemRandom()
    x, y, d = rnd.uniform(5, 40), rnd.uniform(5, 30), rnd.uniform(0.6, 4.0)
    doc = {"pads": [{"x_mm": x, "y_mm": y, "hole_mm": d, "plated": False}, {"x_mm": 1, "y_mm": 1, "hole_mm": 1.0, "plated": True}]}
    got = bridge.npth_keepouts(doc)
    assert len(got) == 1 and abs((got[0][2] - got[0][0]) / 2 - d / 2 - 0.2) < 1e-3
    box = [0.0, 0.0, 50.0, 40.0]
    for kw, layers in (({"pour_net": "GND"}, ["bottom"]), ({"planes": {"GND": "mid1", "3V3": "mid2"}}, ["mid1", "mid2"])):
        cmds = route.route_commands("a.PcbDoc", [], box=box, keepouts=got, edge=0.3, **kw)      # what is drawn: one pour per layer with cut-outs
        for layer in layers:
            assert len([c for c in cmds if c[0] == "POLY" and c[2] == layer]) == 1
            cuts = [tuple(float(v) for v in c[3:]) for c in cmds if c[0] == "CUTOUT" and c[2] == layer]
            # a cut-out holds the whole circle of the hole plus 0.2 mm: no copper nearer the wall than 0.2 mm
            assert any(c[0] <= x - d / 2 - 0.2 + 1e-3 and c[1] <= y - d / 2 - 0.2 + 1e-3 and c[2] >= x + d / 2 + 0.2 - 1e-3
                       and c[3] >= y + d / 2 + 0.2 - 1e-3 for c in cuts), (layer, cuts)


SQUARE = [(0.0, 0.0), (50.0, 0.0), (50.0, 40.0), (0.0, 40.0)]


def test_a_random_part_moved_to_the_edge_is_found():
    gap = random.SystemRandom().uniform(0.02, 0.29)
    pad = {"ref": "J7", "plated": True, "x_mm": 0.5 + gap, "y_mm": 20.0, "sx_mm": 1.0, "sy_mm": 1.0, "rot": 0.0}
    far = dict(pad, ref="R1", x_mm=25.0)
    parts, _ = edge.gaps({"pads": [pad, far]}, SQUARE)
    assert abs(parts["J7"] - gap) < 1e-6 and parts["R1"] > 1


def test_copper_gaps_cover_tracks_arcs_vias_fills_and_regions():
    d = {"tracks": [{"layer": 1, "net": "T", "x1_mm": 0.2, "y1_mm": 5, "x2_mm": 0.2, "y2_mm": 15, "width_mm": 0.2}],
         "arcs": [{"layer": 1, "net": "A", "cx_mm": 10, "cy_mm": 1.0, "r_mm": 0.9, "a1": 180, "a2": 360, "width_mm": 0.1}],
         "vias": [{"net": "V", "x_mm": 49.6, "y_mm": 20, "dia_mm": 0.6}],
         "fills": [{"layer": 1, "net": "F", "x1_mm": 20, "y1_mm": 39.0, "x2_mm": 22, "y2_mm": 39.9, "rot": 0.0}],
         "regions": [{"layer": 1, "net": "G", "kind": 0, "keepout": False, "points_mm": [(30, 0.15), (35, 0.15), (35, 3)]},
                     {"layer": 56, "net": "K", "kind": 0, "keepout": True, "points_mm": [(30, 0), (35, 0), (35, 3)]}]}
    _, copper = edge.gaps(d, SQUARE)
    want = {"T": 0.1, "A": 0.05, "V": 0.1, "F": 0.1, "G": 0.15}
    assert set(copper) == set(want) and all(abs(copper[k] - v) < 0.01 for k, v in want.items()), copper


def test_an_unreadable_board_is_not_determined(tmp_path):
    bad = tmp_path / "x.PcbDoc"
    bad.write_bytes(b"nothing")
    got = edge.findings(bad)
    assert len(got) == 1 and "not determined" in got[0]
