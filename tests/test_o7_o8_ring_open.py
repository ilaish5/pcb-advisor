"""O7: generated plated holes keep the fab's annular ring; O8: an open connection is not a fab-minimum problem. Synthetic data only."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

import partlib_convert as pc  # noqa: E402
import readiness  # noqa: E402

MIN = pc.RING_MIN_MM
MM = pc.MM


def _pad(num, x, y, hole, sx, sy, htype=0, slot=0, hrot=0):
    return f"PAD|{num}|{x}|{y}|0|Multi-Layer|1|{hole}|{htype}|{slot}|{hrot}|{sx}|{sy}|1|"


def _ring(line):
    return pc.ring_mm(line.split("|"))


def test_minimum_comes_from_the_jlc_preset():
    import jlc_preset
    assert MIN == max(v[0] for v in jlc_preset.PTH_RING.values())


def test_round_hole_grows_copper_never_the_hole():
    lines, notes = pc.grow_rings([_pad(1, 0, 0, 40, 50, 50)])         # ring (50-40)/2 mil = 0.13 mm
    f = lines[0].split("|")
    assert f[7] == "40" and _ring(lines[0]) >= MIN - 1e-3 and notes == []


def test_slot_grows_per_axis():
    # slot 80 x 40 mil along x, pad 90 x 60: ring x = 5 mil, ring y = 10 mil: only x is short
    lines, notes = pc.grow_rings([_pad(1, 0, 0, 40, 90, 60, htype=2, slot=80, hrot=0)])
    f = lines[0].split("|")
    assert float(f[11]) >= 80 + 2 * MIN * MM - 1e-2 and float(f[12]) >= 40 + 2 * MIN * MM - 1e-2
    assert f[7] == "40" and f[9] == "80" and notes == []


def test_slot_turned_90_uses_the_other_axis():
    lines, _ = pc.grow_rings([_pad(1, 0, 0, 40, 60, 90, htype=2, slot=80, hrot=90)])
    assert _ring(lines[0]) >= MIN - 1e-3


def test_blocked_by_a_neighbour_is_one_plain_line():
    a, b = _pad(1, 0, 0, 40, 50, 50), _pad(2, 56, 0, 20, 50, 50)      # gap 6 mil = 0.15 mm: no room
    lines, notes = pc.grow_rings([a, b])
    assert lines[0].split("|")[11] == "50" and len(notes) == 1 and "pad 1" in notes[0] and "cannot grow" in notes[0]


def test_unplated_and_enough_ring_left_alone():
    npth = _pad(1, 0, 0, 40, 40, 40).replace("|Multi-Layer|1|", "|Multi-Layer|0|")
    ok = _pad(2, 100, 0, 40, 100, 100)
    assert pc.grow_rings([npth, ok]) == ([npth, ok], [])


def test_convert_footprint_grows():
    mod = ('(footprint "T" (pad "1" thru_hole circle (at 0 0) (size 1.0 1.0) (drill 0.8) (layers "*.Cu")) '
           '(pad "2" thru_hole oval (at 5 0) (size 2.0 1.2) (drill oval 1.6 0.6) (layers "*.Cu")))')
    fp = pc.convert_footprint(mod)
    pads = [ln for ln in fp["lines"] if ln.startswith("PAD|")]
    assert len(pads) == 2 and all(_ring(p) >= MIN - 1e-3 for p in pads) and not fp["errors"]


def test_open_connection_words():
    w = readiness.broken_words("Un-Routed Net Constraint", 1)
    assert w == "1 open connection: the board would not work as drawn" and "JLC" not in w
    assert readiness.broken_words("Un-Routed Net", 3).startswith("3 open connections")
    assert readiness.broken_words("Minimum Annular Ring", 4) is None
    assert readiness.broken_count({"Un-Routed Net": 1, "Minimum Annular Ring": 4}) == 1


def test_class_words_say_open_connections_apart():
    by = {"JLC-reject": 3, "JLC-accept": 0, "cosmetic": 0, "unclassified": 0}
    out = readiness.class_words(by, 0, 1)
    assert "2 JLC-reject" in out and "1 open connection(s)" in out
    assert readiness.class_words(by) .startswith("3 JLC-reject")
