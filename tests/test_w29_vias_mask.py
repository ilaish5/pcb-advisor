"""W29: vias are tented where they are made; thin mask webs are all listed with the object pair; a bare via near a pad is a finding."""
import pathlib
import random

import gerber_geometry as gg
from checks import drc_origin

PAS = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas"
DIA, EXP = 0.6, 0.05
VIAS = [{"x_mm": 5.0, "y_mm": 5.0, "dia_mm": DIA, "net": "A"}, {"x_mm": 8.0, "y_mm": 5.0, "dia_mm": DIA, "net": "B"},
        {"x_mm": 5.0, "y_mm": 12.0, "dia_mm": DIA, "net": "A"}, {"x_mm": 20.0, "y_mm": 20.0, "dia_mm": DIA, "net": "C"}]


def gerber(apertures, body):
    return "\n".join(["%FSLAX46Y46*%", "%MOMM*%", "%LPD*%"] + [f"%ADD{k}{v}*%" for k, v in apertures.items()] + body + ["M02*"]) + "\n"


def xy(x, y):
    return f"X{round(x * 1e6)}Y{round(y * 1e6)}"


def run(pads=(), tented=True, vias=VIAS, board=True, side=1):
    """pads: [(x, y, net)] 1 x 1 mm top pads."""
    cu = ["D10*"] + [xy(v["x_mm"], v["y_mm"]) + "D03*" for v in vias] + ["D11*"] + [xy(x, y) + "D03*" for x, y, _ in pads]
    mk = ["D11*"] + [xy(x, y) + "D03*" for x, y, _ in pads]
    if not tented:
        mk += ["D12*"] + [xy(v["x_mm"], v["y_mm"]) + "D03*" for v in vias]
    files = {"mask": [gerber({"11": f"R,{1 + 2 * EXP}X{1 + 2 * EXP}", "12": f"C,{DIA + 2 * EXP}"}, mk)],
             "copper": [gerber({"10": f"C,{DIA}", "11": "R,1.0X1.0"}, cu)], "outline": [], "npth": []}
    doc = {"vias": vias, "mask_sides": [side],
           "pads": [{"layer": side, "x_mm": x, "y_mm": y, "sx_mm": 1.0, "sy_mm": 1.0, "net": n, "ref": "R1", "name": str(i + 1)}
                    for i, (x, y, n) in enumerate(pads)]}
    return gg.problems(files, doc if board else None)


def test_the_router_via_is_tented_on_both_sides():
    body = PAS.read_text(encoding="latin-1").split("procedure PcbVia(", 1)[1].split("PostProcess", 1)[0]
    assert "V.IsTenting_Top := True;" in body and "V.IsTenting_Bottom := True;" in body


def test_a50_via_mask_mode_is_manual_before_the_tent_flags():
    """A50: the save keeps the tent flags only for a via in manual mask mode (2); each flag block is preceded by the mode."""
    body = PAS.read_text(encoding="latin-1").split("procedure PcbVia(", 1)[1].split("PostProcess", 1)[0]
    mode, top = "V.SolderMaskExpansionMode := 2;", "V.IsTenting_Top := True;"
    assert body.count(mode) == 2 and body.count(top) == 2
    i = 0
    for _ in range(2):
        m = body.index(mode, i)
        t = body.index(top, i)
        assert m < t
        i = t + 1
    assert "BeginModify" not in body            # with it the board iterator re-visits the via forever (live 7 Dec)


def test_a_random_via_moved_next_to_a_pad_is_found_and_named_as_pad_and_via():
    rnd = random.SystemRandom()
    for _ in range(5):
        v = rnd.choice(VIAS)
        gap = rnd.uniform(0.01, 0.07)                        # copper gap; the two openings leave gap - 2 * EXP of mask
        web = rnd.uniform(0.01, 0.09)
        pad = (v["x_mm"] + DIA / 2 + EXP + web + EXP + 0.5, v["y_mm"], "Z")
        msgs, _ = run(pads=[pad], tented=False)
        assert any("between a pad and a via" in m and m.startswith("JLC reject") for m in msgs), msgs
        assert any("bare via" in m and f"X {v['x_mm']:.2f} mm, Y {v['y_mm']:.2f}" in m and "pad R1-1" in m for m in msgs), (gap, web, msgs)
        assert run(pads=[pad], tented=True)[0] == []         # tented: no opening at the via, nothing to report


def test_a_legal_distance_and_the_same_net_are_quiet():
    assert run(pads=[(5.0 + DIA / 2 + 0.30 + 0.5, 5.0, "Z")], tented=False)[0] == []
    near_same = run(pads=[(5.0 + DIA / 2 + 0.15 + 0.5, 5.0, "A")], tented=False)[0]
    assert not any("bare via" in m for m in near_same), near_same


def test_two_vias_are_named_as_two_vias():
    vias = VIAS + [{"x_mm": 20.0 + DIA + 2 * EXP + 0.05, "y_mm": 20.0, "dia_mm": DIA, "net": "D"}]
    msgs, _ = run(tented=False, vias=vias)
    assert any("between a via and a via" in m for m in msgs) and any("bare via" in m and "from via at" in m for m in msgs), msgs


def test_every_web_is_listed():
    pads = [(30.0 + 1.15 * i, 30.0, "N%d" % i) for i in range(12)]       # 11 webs of 0.05 mm
    msgs, _ = run(pads=pads)
    assert len([m for m in msgs if "mask web" in m]) == 11 and not any("more places" in m for m in msgs)


def test_without_a_matching_pcbdoc_the_pair_is_not_determined():
    pads = [(30.0, 30.0, "A"), (31.15, 30.0, "B")]
    msgs, _ = run(pads=pads, board=False)
    assert len(msgs) == 1 and "not determined" in msgs[0]
    moved = [dict(v, x_mm=v["x_mm"] + 40) for v in VIAS]
    files_msgs, skipped = gg.problems({"mask": [gerber({"11": "C,1"}, ["D11*", xy(1, 1) + "D03*"])],
                                       "copper": [gerber({"11": "C,1"}, ["D11*", xy(1, 1) + "D03*"])], "outline": [], "npth": []},
                                      {"vias": moved, "pads": [], "mask_sides": [1]})
    assert files_msgs == [] and any("could not be matched" in s for s in skipped)


def test_sliver_lines_are_counted_by_their_object_pair():
    rows = drc_origin.table({"rules": {"Minimum Solder Mask Sliver Constraint (Gap=0.1mm) (All),(All)": 3}, "violations": [
        "Minimum Solder Mask Sliver Constraint: (0.05mm < 0.1mm) Between Pad U1-1(1mm,1mm) on Top Layer And Pad U1-2(1.5mm,1mm) on Top Layer",
        "Minimum Solder Mask Sliver Constraint: (0.05mm < 0.1mm) Between Pad U1-3(2mm,1mm) on Top Layer And Via (3mm,1mm) from Top Layer to Bottom Layer",
        "Minimum Solder Mask Sliver Constraint: (0.02mm < 0.1mm) Between Via (4mm,1mm) from Top Layer to Bottom Layer And Via (4.7mm,1mm) from Top Layer to Bottom Layer"]})
    assert rows[0]["pairs"] == {"pad-pad": 1, "pad-via": 1, "via-via": 1}
