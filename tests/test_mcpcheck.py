"""Unit tests for scripts/mcpcheck/ (ported offline altium-mcp verifiers),
post-draw integration, schematic checks list, UI wiring, and Task B installer step."""
import pathlib
import struct
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import checks.schematic as checks_sch  # noqa: E402
import mcpcheck  # noqa: E402
import model  # noqa: E402
import serve  # noqa: E402
import stages  # noqa: E402
import store  # noqa: E402
from altium.ole import AltiumReadError  # noqa: E402
from mcpcheck import hierarchy_check, netlist_diff, runner, schdoc_reader, schematic_check  # noqa: E402
from ui_source import ui_js  # noqa: E402

FIXTURES = REPO / "tests" / "fixtures" / "altium"
PROJECT = FIXTURES / "project"


# ---------------------------------------------------------------- helpers

def _pack_record(fields: dict, kind: int = 0) -> bytes:
    if kind != 0:
        body = b"\x01\x02\x03\x04"
        return struct.pack("<I", (kind << 24) | len(body)) + body
    text = "|" + "|".join(f"{k}={v}" for k, v in fields.items()) + "|\x00"
    raw = text.encode("cp1252")
    return struct.pack("<I", len(raw)) + raw


def _sheet_header(grid_10mil=10, frac=0):
    rec = {
        "RECORD": "31",
        "FONTIDCOUNT": "1",
        "FONTNAME1": "Times New Roman",
        "SIZE1": "10",
        "SNAPGRIDSIZE": str(grid_10mil),
    }
    if frac:
        rec["SNAPGRIDSIZE_FRAC"] = str(frac)
    return rec


def _wire_rec(pts):
    rec = {"RECORD": "27", "LOCATIONCOUNT": str(len(pts))}
    for idx, (x, y) in enumerate(pts, 1):
        rec[f"X{idx}"] = str(int(x))
        rec[f"Y{idx}"] = str(int(y))
        fx = round((x - int(x)) * 100000)
        fy = round((y - int(y)) * 100000)
        if fx:
            rec[f"X{idx}_FRAC"] = str(fx)
        if fy:
            rec[f"Y{idx}_FRAC"] = str(fy)
    return rec


def _label_rec(text, x, y, orientation=0, justification=0):
    return {
        "RECORD": "25",
        "TEXT": text,
        "LOCATION.X": str(x),
        "LOCATION.Y": str(y),
        "ORIENTATION": str(orientation),
        "JUSTIFICATION": str(justification),
        "FONTID": "1",
    }


def _comp_records(owner_idx, des, x, y, pins, body=None, des_pos=None):
    """Build component (1), designator (34), body rect (14), and pins (2).
    `owner_idx` is the index in the record list (OWNERINDEX is owner_idx - 1)."""
    oi = str(owner_idx - 1)
    recs = [{"RECORD": "1", "LIBREFERENCE": "PART", "LOCATION.X": str(x), "LOCATION.Y": str(y)}]
    dx, dy = des_pos or (x, y + 20)
    recs.append({
        "RECORD": "34", "OWNERINDEX": oi, "TEXT": des,
        "LOCATION.X": str(dx), "LOCATION.Y": str(dy), "FONTID": "1",
    })
    if body:
        x1, y1, x2, y2 = body
        recs.append({
            "RECORD": "14", "OWNERINDEX": oi, "OWNERPARTID": "1",
            "LOCATION.X": str(x1), "LOCATION.Y": str(y1),
            "CORNER.X": str(x2), "CORNER.Y": str(y2),
        })
    for num, px, py, length, orient, frac_x in pins:
        p = {
            "RECORD": "2", "OWNERINDEX": oi, "OWNERPARTID": "1",
            "DESIGNATOR": str(num), "NAME": str(num),
            "LOCATION.X": str(px), "LOCATION.Y": str(py),
            "PINLENGTH": str(length), "PINCONGLOMERATE": str(orient),
        }
        if frac_x:
            p["LOCATION.X_FRAC"] = str(frac_x)
        recs.append(p)
    return recs


# ---------------------------------------------------------------- license & attribution

def test_mit_license_and_attribution_headers_present():
    lic = REPO / "scripts" / "mcpcheck" / "LICENSE-altium-mcp"
    assert lic.is_file()
    lic_text = lic.read_text(encoding="utf-8")
    assert "MIT License" in lic_text and "Siddharth Ahuja" in lic_text

    for name, src in (
        ("schdoc_reader.py", "server/schdoc_reader.py"),
        ("schematic_check.py", "server/schematic_check.py"),
        ("hierarchy_check.py", "server/hierarchy_check.py"),
        ("netlist_diff.py", "server/netlist_diff.py"),
    ):
        head = (REPO / "scripts" / "mcpcheck" / name).read_text(encoding="utf-8")[:700]
        assert "coffeenmusic/altium-mcp" in head
        assert src in head
        assert "c0f86da" in head and "2026-11-18" in head


# ---------------------------------------------------------------- schdoc_reader

def test_parse_records_keeps_binary_indices_and_utf8():
    blob = (
        _pack_record({"HEADER": "Protel for Windows"})
        + _pack_record({}, kind=1)
        + _pack_record({"RECORD": "25", "TEXT": "fallback", "%UTF8%TEXT": "3.3V"})
    )
    recs = schdoc_reader.parse_records(blob)
    assert len(recs) == 3
    assert recs[0]["HEADER"] == "Protel for Windows"
    assert recs[1] is None
    assert recs[2]["TEXT"] == "3.3V" and "%UTF8%TEXT" not in recs[2]


def test_coord_keeps_sub_mil_precision():
    # 100 * 10 mil + 50 / 100000 * 10 mil = 1000.005 mil
    val = schdoc_reader.coord({"LOCATION.X": "100", "LOCATION.X_FRAC": "50"}, "LOCATION.X")
    assert abs(val - 1000.005) < 1e-6


def test_read_schdoc_streams_reads_fixture_and_raises_on_bad_file(tmp_path):
    recs, additional = schdoc_reader.read_schdoc_streams(PROJECT / "CAN_Interface.SchDoc")
    assert len(recs) > 10 and isinstance(additional, list)

    missing = tmp_path / "missing.SchDoc"
    with pytest.raises(AltiumReadError):
        schdoc_reader.read_schdoc_streams(missing)

    bad = tmp_path / "corrupt.SchDoc"
    bad.write_bytes(b"not an ole file")
    with pytest.raises(AltiumReadError):
        schdoc_reader.read_schdoc_streams(bad)


# ---------------------------------------------------------------- schematic_check

def test_schematic_check_synthetic_drafting_issues():
    # Build synthetic records with:
    # - dangling wire (no pin, no label)
    # - label off wire
    # - vertical label on horizontal wire
    # - wire crossing component U1 body
    # - 2-pin cap C1 pin tap (2 wires meeting right at pin 1 hot spot)
    # - pin_off_grid + slanted_wire (500 frac = 0.05 mil > SLANT_MIN=0.039 mil)
    recs = [{"HEADER": "Protel"}, _sheet_header()]
    # Component U1 at index 2 with body [100..200, 100..200] (in 10-mil units -> 1000..2000 mil)
    recs.extend(_comp_records(
        len(recs), "U1", 100, 100,
        pins=[("1", 100, 150, 10, 2, 0)],
        body=(100, 100, 200, 200),
        des_pos=(100, 220),
    ))
    # Component C1 (2-pin) at (300, 100): pin 1 hot at (300, 130), pin 2 hot at (300, 70)
    recs.extend(_comp_records(
        len(recs), "C1", 300, 100,
        pins=[("1", 300, 120, 10, 1, 0), ("2", 300, 80, 10, 3, 0)],
        body=(290, 80, 310, 120),
        des_pos=(330, 100),
    ))
    # Component R1 with pin off grid by 0.05 mil (frac 500 -> 0.005 * 10 = 0.05 mil)
    recs.extend(_comp_records(
        len(recs), "R1", 400, 100,
        pins=[("1", 400, 100, 10, 0, 500)],
        body=(390, 90, 400, 110),
        des_pos=(400, 130),
    ))
    # Dangling wire at (500, 500)-(600, 500)
    recs.append(_wire_rec([(500, 500), (600, 500)]))
    # Wire through U1 body (50, 150)-(250, 150)
    recs.append(_wire_rec([(50, 150), (250, 150)]))
    # Two wires tapping right at C1 pin 1 hot spot (300, 130)
    recs.append(_wire_rec([(250, 130), (350, 130)]))
    # Horizontal wire with vertical label
    recs.append(_wire_rec([(500, 300), (600, 300)]))
    recs.append(_label_rec("SIG_A", 600, 300, orientation=1, justification=0))
    # Floating label off wire
    recs.append(_label_rec("ORPHAN_LBL", 800, 800, orientation=0, justification=0))

    sheet = schematic_check.Sheet(recs)
    issues = schematic_check.Checker(sheet).run()
    kinds = {i["type"] for i in issues}

    assert "dangling_wire" in kinds
    assert "wire_through_body" in kinds
    assert "pin_tap" in kinds
    assert "label_orientation" in kinds
    assert "label_off_wire" in kinds
    assert "pin_off_grid" in kinds


def test_schematic_check_on_fixture_project():
    sheets = schematic_check.project_sheets(PROJECT / "WCTopping.PrjPcb")
    assert len(sheets) == 5
    res = schematic_check.check_sheet(sheets[0])
    assert res["components"] > 0
    assert isinstance(res["issues"], list)


# ---------------------------------------------------------------- hierarchy_check

def test_hierarchy_check_synthetic_probable_pair_and_missing_child(tmp_path):
    prj = tmp_path / "Demo.PrjPcb"
    prj.write_text(
        "[Design]\nHierarchyMode=0\n"
        "[Document1]\nDocumentPath=Top.SchDoc\n"
        "[Document2]\nDocumentPath=Sub.SchDoc\n",
        encoding="utf-8",
    )
    top_recs = [
        {"HEADER": "Protel"},
        _sheet_header(),
        # Sheet symbol at index 2 (OWNERINDEX=1) -> Sub.SchDoc
        {"RECORD": "15", "LOCATION.X": "100", "LOCATION.Y": "200", "XSIZE": "100", "YSIZE": "100"},
        {"RECORD": "32", "OWNERINDEX": "1", "TEXT": "U_SUB"},
        {"RECORD": "33", "OWNERINDEX": "1", "TEXT": "Sub.SchDoc"},
        {"RECORD": "16", "OWNERINDEX": "1", "NAME": "SPI_CS", "IOTYPE": "1", "SIDE": "0", "DISTANCEFROMTOP": "1"},
        {"RECORD": "16", "OWNERINDEX": "1", "NAME": "EXTRA_IN", "IOTYPE": "2", "SIDE": "0", "DISTANCEFROMTOP": "2"},
        # Sheet symbol pointing to a missing child sheet
        {"RECORD": "15", "LOCATION.X": "300", "LOCATION.Y": "200", "XSIZE": "100", "YSIZE": "100"},
        {"RECORD": "32", "OWNERINDEX": "6", "TEXT": "U_MISS"},
        {"RECORD": "33", "OWNERINDEX": "6", "TEXT": "Missing.SchDoc"},
    ]
    sub_recs = [
        {"HEADER": "Protel"},
        _sheet_header(),
        # Port named SPI-CS (probable pair with SPI_CS!) and an unmatched port LONE_PORT
        {"RECORD": "18", "NAME": "SPI-CS", "IOTYPE": "1", "LOCATION.X": "100", "LOCATION.Y": "100", "WIDTH": "50"},
        {"RECORD": "18", "NAME": "LONE_PORT", "IOTYPE": "2", "LOCATION.X": "100", "LOCATION.Y": "80", "WIDTH": "50"},
    ]
    fake_sheets = {
        "top.schdoc": hierarchy_check.sheet_from_records(top_recs, path=tmp_path / "Top.SchDoc"),
        "sub.schdoc": hierarchy_check.sheet_from_records(sub_recs, path=tmp_path / "Sub.SchDoc"),
    }

    res = hierarchy_check.check_hierarchy(prj, reader=lambda p: fake_sheets[p.name.casefold()])
    kinds = {i["type"] for i in res["issues"]}
    assert "probable_pair" in kinds
    assert "entry_without_port" in kinds
    assert "port_without_entry" in kinds
    assert "entry_unwired" in kinds
    assert "child_sheet_missing" in kinds
    assert res["unreadable"] == []


def test_hierarchy_check_reports_unreadable_sheets(tmp_path):
    prj = tmp_path / "Broken.PrjPcb"
    prj.write_text("[Design]\n[Document1]\nDocumentPath=Missing.SchDoc\n", encoding="utf-8")
    res = hierarchy_check.check_hierarchy(prj)
    assert len(res["unreadable"]) == 1
    assert res["unreadable"][0]["sheet"] == "Missing.SchDoc"


def test_hierarchy_check_on_fixture_project():
    res = hierarchy_check.check_hierarchy(PROJECT / "WCTopping.PrjPcb")
    assert res["unreadable"] == []
    assert res["sheet_symbols"] == 0


# ---------------------------------------------------------------- netlist_diff

def test_netlist_diff_compare_and_snapshots(tmp_path):
    before = {"U1-1": "NetR1_1", "R1-1": "NetR1_1", "R1-2": "GND", "U1-2": "GND", "C1-1": "3V3", "C1-2": "GND"}
    after = {"U1-1": "SIG_RENAMED", "R1-1": "SIG_RENAMED", "R1-2": "GND", "U1-2": "3V3", "C1-1": "3V3", "C1-2": "GND", "R2-1": "SOLO"}

    diff = netlist_diff.compare(before, after)
    assert diff["nets_renamed"] == [{"from": "NetR1_1", "to": "SIG_RENAMED"}]
    assert diff["pins_moved"] == [{"pin": "U1-2", "from": "GND", "to": "3V3"}]
    assert diff["pins_added"] == ["R2-1"]
    assert diff["new_single_pin_nets"] == ["SOLO"]

    snap = netlist_diff.snapshot_path(tmp_path, r"C:\Proj\Board.PrjPcb", "last")
    netlist_diff.save(snap, r"C:\Proj\Board.PrjPcb", before, "2026-11-29T00:00:00Z")
    loaded = netlist_diff.load(snap, project_path=r"c:/proj/board.prjpcb")
    assert loaded["pins"] == before

    with pytest.raises(ValueError):
        netlist_diff.load(snap, project_path=r"C:\Other\Board.PrjPcb")


def test_netlist_diff_from_schdoc_reuses_altium_reader():
    nl = netlist_diff.from_schdoc(PROJECT / "CAN_Interface.SchDoc")
    assert len(nl) > 10
    assert any(net for net in nl.values())


# ---------------------------------------------------------------- runner & integration

def test_runner_offline_on_fixture_all_info_and_never_blocking(tmp_path):
    snap_dir = tmp_path / "snaps"
    r1 = runner.run_offline_checks(prjpcb=PROJECT / "WCTopping.PrjPcb", snapshot_dir=snap_dir)
    assert r1["ok"] is True
    assert len(r1["checked_sheets"]) == 5
    assert r1["not_read"] == []
    assert r1["counts"]["schematic"] > 0
    assert all(f["severity"] == "info" and f["source"] == "mcp_offline" for f in r1["findings"])
    # Second run against identical files: netlist diff is clean (0 diff findings)
    r2 = runner.run_offline_checks(prjpcb=PROJECT / "WCTopping.PrjPcb", snapshot_dir=snap_dir)
    assert r2["counts"]["netlist_diff"] == 0


def test_runner_reports_not_read_with_reason_and_never_raises(tmp_path):
    bad_sch = tmp_path / "Broken.SchDoc"
    bad_sch.write_bytes(b"corrupt")
    missing_sch = tmp_path / "Gone.SchDoc"
    missing_prj = tmp_path / "NoSuch.PrjPcb"

    rep = runner.run_offline_checks(
        sheets=[bad_sch, missing_sch],
        prjpcb=missing_prj,
        snapshot_dir=tmp_path / "snaps",
    )
    assert rep["ok"] is True
    assert rep["counts"]["not_read"] >= 3
    not_read_msgs = [f["message"] for f in rep["findings"] if f["id"] == "mcp_not_read"]
    assert any("Broken.SchDoc" in m and "not read" in m for m in not_read_msgs)
    assert any("Gone.SchDoc" in m and "not read" in m for m in not_read_msgs)
    assert any("NoSuch.PrjPcb" in m and "not read" in m for m in not_read_msgs)
    assert all(f["severity"] == "info" for f in rep["findings"])


def test_runner_netlist_diff_reports_changes_between_draws(tmp_path):
    snap_dir = tmp_path / "snaps"
    sh1 = PROJECT / "CAN_Interface.SchDoc"
    sh2 = PROJECT / "Digital_IO.SchDoc"

    # First draw: baseline saved
    r1 = runner.run_offline_checks(sheets=[sh1], snapshot_dir=snap_dir, project_key="demo")
    assert r1["counts"]["netlist_diff"] == 0
    # Second draw with different sheet content: netlist diff findings appear (info only)
    r2 = runner.run_offline_checks(sheets=[sh2], snapshot_dir=snap_dir, project_key="demo")
    assert r2["counts"]["netlist_diff"] > 0
    diff_findings = [f for f in r2["findings"] if f["check"] == "netlist_diff"]
    assert diff_findings and all(f["severity"] == "info" for f in diff_findings)


def test_draw_hook_records_mcp_checks_in_model_and_never_blocks(empty, monkeypatch):
    class FakeBridge:
        @staticmethod
        def draw_schematic(project, sheet=None, replace=False):
            return {
                "sheets": [str(PROJECT / "CAN_Interface.SchDoc")],
                "parts": 3,
                "nets": ["GND", "3V3"],
                "warnings": [],
                "problems": [],
            }

    before_rev = stages.rev(empty)
    res = serve._drawn(FakeBridge(), empty, None, False)
    assert "mcp_checks" in res
    assert res["mcp_checks"]["ok"] is True
    assert res["mcp_checks"]["checked_sheets"] == ["CAN_Interface.SchDoc"]

    pub = mcpcheck.public(empty)
    assert pub is not None and pub["checked_sheets"] == ["CAN_Interface.SchDoc"]
    assert (store.pdir(empty) / runner.LOG).is_file()

    m = model.build(empty)
    assert m["mcp_checks"] is not None
    assert stages.rev(empty) != before_rev
    # Information only: never turns the Schematic stage into issues
    sch_stage = next(s for s in m["stages"] if s["id"] == "sch")
    assert sch_stage["state"] != "issues"


def test_checks_schematic_optional_include_mcp_appends_info_findings():
    base = checks_sch.check_schematic(PROJECT)
    with_mcp = checks_sch.check_schematic(PROJECT, include_mcp=True)
    assert len(with_mcp["findings"]) > len(base["findings"])
    extra = with_mcp["findings"][len(base["findings"]):]
    assert extra and all(f["severity"] == "info" and f["source"] == "mcp_offline" for f in extra)
    assert "mcp_checks" in with_mcp and "mcp_checks" not in base


def test_ui_renders_offline_mcp_checks_banner_as_info_only():
    js = ui_js()
    assert "function mcpChecksHTML" in js and "mcpChecksHTML()" in js
    assert "S.erc, S.pin_decisions, S.mcp_checks" in js
    assert "Offline check" in js and "Information only (never blocks)." in js
    assert "not read" in js


# ---------------------------------------------------------------- Task B installer checks

def test_install_ps1_and_agent_doc_include_optional_altium_mcp_step():
    import re
    ps1 = (REPO / "install.ps1").read_text(encoding="utf-8")
    bat = (REPO / "install.bat").read_text(encoding="utf-8")
    doc = (REPO / "INSTALL-AGENT.md").read_text(encoding="utf-8")

    # Plain ASCII, no bare exit, and safe Remove-Item rules
    ps1.encode("ascii")
    assert not re.search(r"^\s*exit\b", ps1, re.M)
    for m in re.finditer(r"Remove-Item[^\n]*", ps1):
        line = m.group(0)
        assert ".venv" in line or "tmp" in line.lower() or "'.git'" in line, line
    assert "PCB_ALTIUM_MCP_DIR" in ps1
    assert "PCB_NO_ALTIUM_MCP" in ps1
    assert r"Documents\altium-mcp" in ps1
    assert "https://github.com/coffeenmusic/altium-mcp.git" in ps1
    assert "claudeCli mcp add" in ps1
    assert "WARNING: optional altium-mcp setup failed" in ps1
    # Must never call Fail inside the altium-mcp block
    mcp_block = ps1[ps1.index("# ---- 4b. Optional: altium-mcp"):ps1.index("# ---- 5. doctor")]
    assert "Fail " not in mcp_block
    assert "install.ps1" in bat
    assert "altium-mcp" in doc and "PCB_ALTIUM_MCP_DIR" in doc and "claude mcp add" in doc
