"""W35 round 2: the via mask state is claimed only when the Gerber/PcbDoc alignment is proven and every mask aperture was read."""
import order_note

HEAD = "%FSLAX24Y24*%\n%MOMM*%\n%ADD10C,0.800*%\n%ADD11C,0.250*%\n"
TRUE = [(10, 10), (20, 10), (30, 10)]
VIAS = [{"x_mm": x, "y_mm": y} for x, y in TRUE]


def flashes(pts):
    return HEAD + "D10*\n" + "".join(f"X{int(x * 1e4)}Y{int(y * 1e4)}D03*\n" for x, y in pts) + "M02*\n"


def test_no_gtl_is_not_determined():
    t = order_note.tenting(VIAS, flashes(TRUE), flashes(TRUE), None)
    assert t["aligned"] is False and "not determined" in order_note._tent_line(t, 3)


def test_shifted_origin_with_a_track_over_a_via_is_not_determined():
    shift = [{"x_mm": x + 5, "y_mm": y + 5} for x, y in TRUE]
    gtl = HEAD + "D11*\nX0Y0D02*\nX400000Y200000D01*\n" + "D10*\n" + "".join(f"X{int(x * 1e4)}Y{int(y * 1e4)}D03*\n" for x, y in TRUE) + "M02*\n"
    t = order_note.tenting(shift, flashes(TRUE), flashes(TRUE), gtl)
    assert t["aligned"] is False and t["top"] is None


def test_a_mask_aperture_the_reader_does_not_know_is_not_read_never_tented():
    macro = "%FSLAX24Y24*%\n%MOMM*%\n%AMOCT*5,1,8,0,0,0.8,22.5*%\n%ADD12OCT*%\nD12*\n" + "".join(f"X{int(x * 1e4)}Y{int(y * 1e4)}D03*\n" for x, y in TRUE) + "M02*\n"
    t = order_note.tenting(VIAS, macro, flashes([]), flashes(TRUE))
    assert t["aligned"] and t["top"] is None and t["bottom"] == {"open": 0, "tented": 3}
    assert "not read" in order_note._tent_line(t, 3)


def test_fewer_than_three_matched_vias_cannot_prove_alignment():
    t = order_note.tenting(VIAS[:2], flashes(TRUE[:2]), flashes([]), flashes(TRUE[:2]))
    assert t["aligned"] is False
