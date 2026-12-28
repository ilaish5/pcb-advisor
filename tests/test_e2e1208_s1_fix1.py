"""Review defect 1: a now item goes to the page its action goes to (a blocked Outputs stage whose step is on Layout / Schematic / DFM)."""
import stages
from test_e2e1208_s1 import _all, _s


def _blocked_outputs(page, label):
    st = _s("outputs", "blocked", "The board is not routed", "bad", 1, nxt={"label": label, "act": "go:" + page})
    st["gate"] = {"blocked": True, "why": "The board is not routed", "page": page, "quiet": False}
    return st


def test_a_blocked_outputs_item_points_at_the_page_of_its_step_and_primary_follows():
    for page, label in (("pcb", "Route the board"), ("sch", "Resolve the blocker"), ("checks", "Resolve the blocker")):
        sts = _all(outputs=_blocked_outputs(page, label))
        now = stages.derive_now({"idea": {"confirmed": True}}, sts, 0)
        assert now[0]["what"] == label and now[0]["page"] == page and now[0]["act"] == "go:" + page and now[0]["blocks"]
        stages._mark_primary(sts, now)
        assert [s["id"] for s in sts if s["primary"]] == [page]


def test_an_item_without_a_go_act_keeps_its_own_stage_page():
    sts = _all(pcb=_s("pcb", "in_progress", "Placed, not routed yet", nxt={"label": "Route the board", "act": ""}))
    assert stages.derive_now({"idea": {"confirmed": True}}, sts, 0)[0]["page"] == "pcb"
