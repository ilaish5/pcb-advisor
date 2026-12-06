"""X6: the "not linked to Altium" banner says only what is true: drawing IN Altium and reading Altium files need a linked project;
planning the sheets (the example sheets) does not. It still shows for an unlinked project, with its one action."""
import serve


def test_unlinked_banner_does_not_claim_the_drawing_needs_altium(empty):
    link = next(p for p in serve.readiness(empty)["problems"] if p["id"] == "link")
    t = link["title"]
    assert "not linked" in t.lower()                       # the oracle's marker for an unlinked project
    assert "nothing can be drawn" not in t                 # the sheets can be planned and drawn by the tool without Altium
    assert "in Altium" in t and "Altium files" in t and "planning" in t.lower()
    assert link["page"] == "settings" and "link" in link["fix"].lower()
