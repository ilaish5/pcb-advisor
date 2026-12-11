"""E1 lane (WALK-1211 doc#1, doc#9): the Now record names its blocker and the reason it stays."""
import stages
from test_e2e1208_s1 import _all, _s

GENERIC = "Resolve the blocker"


def test_blocked_outputs_item_never_says_the_generic_label_and_names_the_blocker(monkeypatch):
    # drafts / open pins / footprint errors each get their own named label, whatever the board
    for design, kw in (("Not made yet: 2 pins have no net", {"open": 2}), ("Not made yet: footprint error on U1", {}), ("", {})):
        lbl = stages.blocker_label(design=design, page="sch", pins=kw.get("open", 0), draft=0, linked=True)
        assert lbl and lbl != GENERIC
    assert stages.blocker_label(design="x", page="sch", pins=0, draft=3, linked=False) == "No Altium project linked"
    assert stages.blocker_label(design="x", page="sch", pins=0, draft=3, linked=True) == "Draw the schematic with real parts"
    assert stages.blocker_label(design="x", page="sch", pins=2, draft=0, linked=True) == "Decide 2 open pins"
    assert stages.blocker_label(design="x", page="checks", pins=0, draft=0, linked=True) != GENERIC


def test_stage_bom_item_says_why_it_stays_with_the_pending_count():
    model = {"idea": {"confirmed": True}, "proposals": [{"status": "pending", "kind": "bom"}] * 2}
    sts = _all(bom=_s("bom", "issues", "2 not checked yet", "warn", 2, nxt={"label": "Review the BOM", "act": "go:bom"}))
    now = stages.derive_now(model, sts, 0)
    first = now[0]
    assert first["page"] == "bom" and "2" in first["what"] and "waiting for your approval" in first["what"]
    assert any(n["id"] == "stage:bom" and "2 not checked yet" in n["what"] for n in now)       # the item that stays names why
    # nothing pending: the proposals item is gone
    model["proposals"] = [{"status": "approved", "kind": "bom"}] * 2
    assert "bom:proposals" not in [n["id"] for n in stages.derive_now(model, sts, 0)]
