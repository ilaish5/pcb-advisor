"""P37 (A53): plans are ranked by the number of supply pins left without a cap, not only by the number of findings.
One finding names ALL the bare pins of an IC ("U1: 2 of 5 supply pin(s) ... pin 24, 9"), so a plan with 3 bare pins and a plan with 1
looked the same to the ranking and the first one (or the shorter wiring) won. Pure Python, offline."""
from altium import layout
from test_altium_layout_decap_xtal import FPS, OUT, mcu, part


def _fake(bare):
    return {"places": [], "warnings": [], "errors": [], "crystals": [], "decap_swaps": 0, "bare_pins": bare,
            "findings": [{"level": "warning", "ref": "U1", "text": "U1: some supply pin(s) have no decoupling cap"}]}


def test_the_plan_with_fewer_bare_supply_pins_wins_when_the_finding_count_is_equal(monkeypatch):
    parts = [mcu("+3V3"), part("J1", "C0402", ["+3V3", "GND"])]       # a connector: four plans are made, one per starting side
    bares = iter([3, 1, 2, 2] * 2)
    monkeypatch.setattr(layout, "_plan_placement", lambda *a, **k: _fake(next(bares)))
    plan = layout.plan_placement(parts, FPS, OUT)
    assert plan["bare_pins"] == 1


def test_a_plan_reports_how_many_supply_pins_have_no_cap_within_reach():
    parts = [mcu("+3V3"), part("C1", "C0402", ["+3V3", "GND"], value="100nF")]       # 4 supply pins, one cap: at most one pin is covered
    plan = layout.plan_placement(parts, FPS, OUT)
    assert plan["bare_pins"] == 3, plan["findings"]
    assert any(f["text"].startswith("U1: 3 of 4 supply pin(s)") for f in plan["findings"]), plan["findings"]
