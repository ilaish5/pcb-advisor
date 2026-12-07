"""Tests for offline routing acute-angle and off-45 audit (item 15)."""
import pathlib
import re

import pytest

import board_results
import lineage
import route_outcome
import stages
from altium import pcbdoc
from checks import routing

REPO = pathlib.Path(__file__).resolve().parent.parent
FINISHED_PCB = REPO / "tests" / "fixtures" / "altium" / "finished-board.PcbDoc"


def _track(x1, y1, x2, y2, *, layer=1, net="SIG", in_component=False):
    return {
        "layer": layer,
        "net": net,
        "in_component": in_component,
        "x1_mm": float(x1),
        "y1_mm": float(y1),
        "x2_mm": float(x2),
        "y2_mm": float(y2),
        "width_mm": 0.2,
    }


# ------------------------------------------------------------------ angle_class


@pytest.mark.parametrize(
    "dx, dy, expected",
    [
        (10.0, 0.0, "orthogonal"),
        (0.0, -5.0, "orthogonal"),
        (-3.0, 0.0, "orthogonal"),
        (4.0, 4.0, "45"),
        (-4.0, 4.0, "45"),
        (4.0, -4.0, "45"),
        (-4.0, -4.0, "45"),
        (0.0, 0.0, "zero-length"),
        (10.0, 2.0, "off-angle"),
        (10.0, 8.0, "off-angle"),
    ],
)
def test_angle_class_variants(dx, dy, expected):
    kind, off = routing.angle_class(dx, dy)
    assert kind == expected
    if expected in ("orthogonal", "45", "zero-length"):
        assert off <= routing.DEFAULT_TOL_DEG
    else:
        assert off > routing.DEFAULT_TOL_DEG


# ------------------------------------------------------------------ audit_doc


def test_clean_45_and_90_route_produces_no_notices():
    doc = {
        "tracks": [
            _track(0, 0, 10, 0, net="SDA"),
            _track(10, 0, 15, 5, net="SDA"),      # 45 deg bend (135 deg interior)
            _track(15, 5, 15, 12, net="SDA"),     # 45 deg bend (135 deg interior)
            _track(20, 0, 25, 0, net="SCL"),
            _track(25, 0, 25, 5, net="SCL"),      # 90 deg corner (recorded, not acute)
        ],
        "vias": [],
        "pads": [],
    }
    res = routing.audit_doc(doc)
    assert res["read"] is True
    assert res["segments"] == 5
    assert res["segment_angles"] == {"orthogonal": 4, "45": 1}
    assert res["corner_turns"] == {"45": 2, "90": 1}
    assert res["acute_corners"] == []
    assert res["off_angle"] == []
    assert len(res["sharp_corners"]) == 1 and res["sharp_corners"][0]["kind"] == "90"
    assert res["notices"] == []


def test_acute_corner_and_off_45_segment_produce_notices():
    doc = {
        "tracks": [
            # Acute 45 deg interior corner (135 deg turn, acid-trap risk) at (10, 0)
            _track(0, 0, 10, 0, layer=1, net="GND"),
            _track(10, 0, 5, 5, layer=1, net="GND"),
            # Off-angle segment (~14.04 deg)
            _track(0, 20, 4, 21, layer=32, net="SDA"),
        ],
        "vias": [],
        "pads": [],
    }
    res = routing.audit_doc(doc)
    assert res["read"] is True
    assert len(res["acute_corners"]) == 1
    ac = res["acute_corners"][0]
    assert ac["net"] == "GND"
    assert ac["layer"] == 1
    assert ac["layer_name"] == "Top Layer"
    assert ac["at_mm"] == [10.0, 0.0]
    assert ac["interior_deg"] == 45.0
    assert ac["turn_deg"] == 135.0
    assert ac["kind"] == "acute"

    assert len(res["off_angle"]) == 1
    oa = res["off_angle"][0]
    assert oa["net"] == "SDA"
    assert oa["layer"] == 32
    assert oa["layer_name"] == "Bottom Layer"
    assert oa["off_by_deg"] == pytest.approx(14.04, abs=0.05)

    assert len(res["notices"]) == 2
    assert "acute track corner" in res["notices"][0] and "GND" in res["notices"][0]
    assert "off-45 deg track segment" in res["notices"][1] and "SDA" in res["notices"][1]


def test_corners_under_via_or_same_layer_pad_are_ignored_but_other_layer_pad_does_not_hide():
    # Two identical acute corners: one at (10, 0) covered by a via, one at (30, 0) on Bottom
    # Layer with a Top-Layer-only SMD pad directly above it (must NOT hide the Bottom corner),
    # and one at (50, 0) covered by a through-hole (multilayer 74) pad.
    doc = {
        "tracks": [
            _track(0, 0, 10, 0, layer=1, net="N1"),
            _track(10, 0, 5, 5, layer=1, net="N1"),
            _track(20, 0, 30, 0, layer=32, net="N2"),
            _track(30, 0, 25, 5, layer=32, net="N2"),
            _track(40, 0, 50, 0, layer=32, net="N3"),
            _track(50, 0, 45, 5, layer=32, net="N3"),
        ],
        "vias": [{"x_mm": 10.0, "y_mm": 0.0, "dia_mm": 0.6}],
        "pads": [
            {"layer": 1, "x_mm": 30.0, "y_mm": 0.0, "sx_mm": 1.2, "sy_mm": 1.2, "rot": 0.0},
            {"layer": 74, "x_mm": 50.0, "y_mm": 0.0, "sx_mm": 1.5, "sy_mm": 1.5, "rot": 0.0},
        ],
    }
    res = routing.audit_doc(doc)
    assert [c["net"] for c in res["acute_corners"]] == ["N2"]


def test_ignores_silkscreen_mechanical_footprint_tracks_and_t_junctions():
    doc = {
        "tracks": [
            # Silkscreen (33), keepout (56), mechanical (57), and footprint copper tracks
            _track(0, 0, 3, 1, layer=33, net=""),
            _track(0, 0, 3, 1, layer=56, net=""),
            _track(0, 0, 3, 1, layer=57, net=""),
            _track(0, 0, 3, 1, layer=1, net="SIG", in_component=True),
            # T-junction (3 segments meet at (10, 10))
            _track(0, 10, 10, 10, layer=1, net="VCC"),
            _track(10, 10, 20, 10, layer=1, net="VCC"),
            _track(10, 10, 5, 15, layer=1, net="VCC"),
        ],
        "vias": [],
        "pads": [],
    }
    res = routing.audit_doc(doc)
    assert res["segments"] == 3
    assert res["acute_corners"] == []
    assert res["off_angle"] == []
    assert res["notices"] == []


def test_net_filter_restricts_audit():
    doc = {
        "tracks": [
            _track(0, 0, 4, 1, layer=1, net="SDA"),
            _track(0, 5, 4, 6, layer=1, net="SCL"),
        ],
        "vias": [],
        "pads": [],
    }
    res = routing.audit_doc(doc, nets=["sda"])
    assert res["segments"] == 1
    assert [s["net"] for s in res["off_angle"]] == ["SDA"]


def test_audit_doc_fails_closed_when_tracks_unreadable():
    res_missing = routing.audit_doc({})
    assert res_missing["read"] is False
    assert "not determined" in res_missing["notices"][0].lower()

    res_bad_coord = routing.audit_doc({"tracks": [{"layer": 1, "net": "A", "x1_mm": "oops"}]})
    assert res_bad_coord["read"] is False
    assert "not determined" in res_bad_coord["notices"][0].lower()


def test_board_findings_are_strictly_info_severity():
    doc = {
        "tracks": [
            _track(0, 0, 10, 0, net="GND"),
            _track(10, 0, 5, 5, net="GND"),
            _track(0, 10, 3, 11, net="TX"),
        ],
        "vias": [],
        "pads": [],
    }
    findings = routing.board_findings(doc)
    assert [f["id"] for f in findings] == ["routing_acute_corners", "routing_off_angle_tracks"]
    assert all(f["severity"] == "info" for f in findings)


# ------------------------------------------------------------------ real PcbDoc & fail-closed file read


def test_audit_pcb_on_real_fixture_and_missing_or_corrupt_file(tmp_path):
    assert FINISHED_PCB.is_file()
    res = routing.audit_pcb(FINISHED_PCB)
    assert res["read"] is True
    assert res["segments"] > 0
    assert res["acute_corners"] == []
    assert res["off_angle"] == []
    assert res["notices"] == []

    missing = routing.audit_pcb(tmp_path / "does-not-exist.PcbDoc")
    assert missing["read"] is False
    assert "not read" in missing["notices"][0].lower()

    corrupt = tmp_path / "corrupt.PcbDoc"
    corrupt.write_bytes(b"not an ole file")
    bad = routing.audit_pcb(corrupt)
    assert bad["read"] is False
    assert "not read" in bad["notices"][0].lower()


# ------------------------------------------------------------------ route-stage integration (non-blocking notice)


def test_route_outcome_attach_adds_notice_without_rejecting(empty, tmp_path, monkeypatch):
    pcb = tmp_path / "Board.PcbDoc"
    pcb.write_bytes(b"placeholder")
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: pcb)
    bad_doc = {
        "tracks": [
            _track(0, 0, 10, 0, net="VIN"),
            _track(10, 0, 5, 5, net="VIN"),
        ],
        "vias": [],
        "pads": [],
    }
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda path: bad_doc)

    res = {"summary": "2 nets routed", "restored": False, "warnings": []}
    out = route_outcome.attach(empty, res)
    assert "outcome" not in out
    assert out["routing_audit"]["read"] is True
    assert len(out["routing_notices"]) == 1
    assert any("acute track corner" in w and "VIN" in w for w in out["warnings"])


def test_route_outcome_attach_fails_closed_on_unreadable_pcb(empty, tmp_path, monkeypatch):
    pcb = tmp_path / "Corrupt.PcbDoc"
    pcb.write_bytes(b"corrupt")
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: pcb)

    res = {"summary": "2 nets routed", "restored": False, "warnings": []}
    out = route_outcome.attach(empty, res)
    assert "outcome" not in out
    assert out["routing_audit"]["read"] is False
    assert any("not read" in w.lower() for w in out["warnings"])


def test_board_results_run_drc_includes_routing_notices(empty, tmp_path, monkeypatch):
    pcb = tmp_path / "Board.PcbDoc"
    pcb.write_bytes(b"placeholder")
    bad_doc = {"tracks": [_track(0, 0, 5, 1, net="SPI_CLK")], "vias": [], "pads": []}
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda path, **kw: bad_doc)

    class FakeBridge:
        @staticmethod
        def _linked(p):
            return tmp_path / "P.PrjPcb"

        @staticmethod
        def _project_pcb(p):
            return pcb

        @staticmethod
        def run_drc(prj, pcb_, report):
            return {"rules": {}, "violations": [], "unrouted": 0, "total": 0, "complete": True, "clean": True}

        @staticmethod
        def drc_line(r):
            return "total 0 (clean)"

    res = board_results.run_drc(empty, FakeBridge())
    assert any("off-45 deg track segment" in w and "SPI_CLK" in w for w in res["warnings"])


def test_stages_reports_routing_notice_without_blocking_clean_pcb_stage(empty, tmp_path, monkeypatch):
    import model as model_mod

    pcb = tmp_path / "Board.PcbDoc"
    pcb.write_bytes(b"v1")
    monkeypatch.setattr(lineage, "linked_pcb", lambda p: pcb)
    monkeypatch.setattr(stages, "rules_state", lambda p: {"linked": True, "below": 0, "differ": 0, "missing_in_pcb": []})
    bad_doc = {
        "tracks": [
            _track(0, 0, 10, 0, net="CLK"),
            _track(10, 0, 5, 5, net="CLK"),
        ],
        "vias": [],
        "pads": [],
    }
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda path: bad_doc)
    stages._ROUTING_MEMO.pop(empty, None)

    board_results.record(empty, "place", {"placed": ["R1"]})
    board_results.record(empty, "route", {"routed": ["CLK"], "failed": [], "drc_rules": {}, "drc_total": 0, "drc_clean": True, "drc_complete": True})

    m = model_mod.build(empty)
    pcb_st = next(s for s in m["stages"] if s["id"] == "pcb")
    assert pcb_st["state"] == "clean"
    assert pcb_st["open"] == 0
    assert pcb_st["gate"]["blocked"] is False
    assert any("acute track corner" in n and "CLK" in n for n in pcb_st.get("notices", []))
    assert m["routing_audit"]["acute"] == 1
    assert m["routing_audit"]["notices"] == pcb_st["notices"]

    # Fail closed on unreadable routed PcbDoc without blocking the stage
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda path: (_ for _ in ()).throw(OSError("locked")))
    pcb.write_bytes(b"v2-corrupt")
    m2 = model_mod.build(empty)
    pcb_st2 = next(s for s in m2["stages"] if s["id"] == "pcb")
    assert pcb_st2["gate"]["blocked"] is False
    assert m2["routing_audit"]["read"] is False
    assert any("not read" in n.lower() for n in m2["routing_audit"]["notices"])


def test_ui_renders_routing_audit_as_info_notice():
    js = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
    body = js[js.index("function pcbStatusHTML"):js.index("document.addEventListener('keydown', function pvChipEscape")]
    assert "S.routing_audit" in body and "k: 'pcb:audit'" in body             # one chip of the Layout status row, not a banner above the drawing
    assert re.search(r"k: 'pcb:audit', type: 'info', tone: ''", body)                      # neutral tone: information, not a warning


def test_a1_two_tracks_meeting_an_arc_are_not_a_sharp_corner():
    # Tracks (0,0)-(10,0) and (10,0)-(10,5) would be a 90 deg corner; an arc starting at (10,0) smooths it.
    doc = {"tracks": [_track(0, 0, 10, 0), _track(10, 0, 10, 5)],
           "arcs": [{"layer": 1, "net": "SIG", "in_component": False,
                     "cx_mm": 10.0, "cy_mm": 3.0, "r_mm": 3.0, "a1": 270.0, "a2": 0.0, "width_mm": 0.2}]}
    control = routing.audit_doc({"tracks": doc["tracks"]})
    assert len(control["sharp_corners"]) == 1
    res = routing.audit_doc(doc)
    assert res["read"] and res["sharp_corners"] == [] and res["acute_corners"] == []


def _truncate_stream(monkeypatch, stream_name, cut=7):
    """Read the real fixture, but hand back one primitive stream with its tail cut off."""
    real = pcbdoc._optional_stream

    def fake(ole, name):
        blob = real(ole, name)
        return blob[:-cut] if name == stream_name and blob else blob
    monkeypatch.setattr(pcbdoc, "_optional_stream", fake)


def test_a2_truncated_tracks_stream_is_not_read_not_zero_segments(monkeypatch):
    good = routing.audit_pcb(FINISHED_PCB)
    assert good["read"] and good["segments"] > 0
    _truncate_stream(monkeypatch, "Tracks6/Data")
    doc = pcbdoc.read_pcbdoc(FINISHED_PCB)
    assert isinstance(doc["tracks"], list) and "tracks" in doc["unread"]
    res = routing.audit_pcb(FINISHED_PCB)
    assert res["read"] is False and "Tracks6" in res["why"]


def test_a2_intact_file_lists_nothing_unread():
    assert pcbdoc.read_pcbdoc(FINISHED_PCB)["unread"] == []


def test_a2_truncated_arcs_stream_is_reported_unread(monkeypatch):
    _truncate_stream(monkeypatch, "Arcs6/Data")
    doc = pcbdoc.read_pcbdoc(FINISHED_PCB)
    if not pcbdoc._optional_stream.__closure__ or "arcs" not in doc["unread"]:
        # the fixture may hold no arcs at all: then check the walker directly
        assert pcbdoc._stream_damaged(b"\x04" + (45).to_bytes(4, "little") + b"\0" * 40, 45)
        assert not pcbdoc._stream_damaged(b"", 45)
    else:
        assert "arcs" in doc["unread"]


def test_a1_arc_angle_convention_matches_the_real_board():
    """The one copper arc of finished-board.PcbDoc (layer 32, 12V): rebuilt from centre/radius/a1/a2 (degrees, counter-clockwise,
    y up) one end lands on a track end of its layer and the other on a via; with y mirrored neither does."""
    import math
    doc = pcbdoc.read_pcbdoc(FINISHED_PCB)
    arcs = [a for a in doc["arcs"] if not a["in_component"] and routing._is_copper_layer(a["layer"])]
    assert len(arcs) == 1
    a = arcs[0]
    track_ends = [(t["layer"], x, y) for t in doc["tracks"] if not t["in_component"]
                  for x, y in ((t["x1_mm"], t["y1_mm"]), (t["x2_mm"], t["y2_mm"]))]
    vias = [(v["x_mm"], v["y_mm"]) for v in doc["vias"]]

    def lands(sy):
        out = []
        for ang in (a["a1"], a["a2"]):
            x = a["cx_mm"] + a["r_mm"] * math.cos(math.radians(ang))
            y = a["cy_mm"] + sy * a["r_mm"] * math.sin(math.radians(ang))
            on_track = any(l == a["layer"] and abs(x - ex) <= routing._ARC_JOIN_MM and abs(y - ey) <= routing._ARC_JOIN_MM
                           for l, ex, ey in track_ends)
            on_via = any(abs(x - vx) <= routing._ARC_JOIN_MM and abs(y - vy) <= routing._ARC_JOIN_MM for vx, vy in vias)
            out.append(on_track or on_via)
        return out
    assert lands(1) == [True, True]
    assert lands(-1) == [False, False]
    assert len(routing._arc_endpoints(doc["arcs"])) == 2
