"""D4: golden tests on the frozen 27/11 project (read only; fetch it with `python -I tests/acceptance/fetch_fixture.py`, 235 MB,
never committed). The numbers below were read from that fixture once: a change here means the reader or an audit changed
behaviour on a real finished 4-layer board."""
import csv
import hashlib
import pathlib

import pytest

from altium import layout, pcbdoc
from checks import routing

ROOT = pathlib.Path(__file__).resolve().parent.parent / "local" / "acceptance-fixtures" / "final-e2e-4l-1127"
PCB = ROOT / "altium" / "Final-E2E-4L.PcbDoc"
CPL = ROOT / "project" / "exports" / "Final-E2E-4L_cpl.csv"

pytestmark = pytest.mark.skipif(
    not PCB.is_file(),
    reason="frozen 27/11 fixture not present: run `python -I tests/acceptance/fetch_fixture.py` (235 MB, downloaded, never committed)",
)


@pytest.fixture(scope="module")
def doc():
    before = hashlib.sha256(PCB.read_bytes()).hexdigest()
    d = pcbdoc.read_pcbdoc(PCB)
    d["_sha_before"] = before
    return d


def test_golden_counts(doc):
    got = {k: len(doc[k]) for k in ("components", "nets", "pads", "vias", "tracks", "arcs", "texts", "polygons", "regions", "fills")}
    assert got == {"components": 59, "nets": 39, "pads": 234, "vias": 157, "tracks": 1134, "arcs": 25,
                   "texts": 59, "polygons": 2, "regions": 3, "fills": 0}
    assert doc["unread"] == []


def test_golden_every_pad_net_is_a_net_of_the_board(doc):
    nets = set(doc["nets"])
    assert {p["net"] for p in doc["pads"] if p["net"]} <= nets
    assert len(pcbdoc.pad_net_map(doc)) == 39


def test_golden_routing_audit(doc):
    res = routing.audit_doc(doc)
    assert res["read"] is True and res["segments"] == 762
    assert res["segment_angles"] == {"orthogonal": 421, "45": 341}
    assert res["corner_turns"] == {"45": 415, "90": 2}
    assert res["acute_corners"] == [] and res["off_angle"] == []


def test_golden_designators_are_read_so_no_notice(doc):
    assert layout.verify_notices(doc) == []


def test_golden_cpl_parts_are_parts_of_the_board(doc):
    refs = {c["ref"] for c in doc["components"]}
    with open(CPL, newline="", encoding="utf-8") as f:
        placed = [r["Designator"] for r in csv.DictReader(f)]
    assert len(placed) == 55 and set(placed) <= refs


def test_golden_reading_never_writes_the_fixture(doc):
    assert hashlib.sha256(PCB.read_bytes()).hexdigest() == doc["_sha_before"]
