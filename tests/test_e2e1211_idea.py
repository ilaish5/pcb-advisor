"""E2E 11/12 E-#7: one count of idea proposals (server), one instruction, guesses say they do not block."""
import pathlib
import re

import stages

UI = pathlib.Path(__file__).resolve().parent.parent / "ui" / "js"


def _all():
    return [stages._stage(i, "clean", "", "", 0, next_={"label": "x", "act": "go:" + i}) for i in stages.ORDER]


def _idea_item(model):
    return next(n for n in stages.derive_now(model, _all(), 0) if n["id"] == "idea:waiting")


def test_count_is_the_one_the_page_accepts():
    # what Accept all acts on: proposed requirements + a proposed description + constraints not yet confirmed
    idea = {"agreed": [{"topic": "A", "text": "a", "status": "proposed"}, {"topic": "B", "text": "b", "status": "proposed"},
                       {"topic": "C", "text": "c", "status": "confirmed"}],
            "goal": "A logger", "goal_status": "proposed",
            "constraints": {"items": [{"kind": "mounting_hole", "id": "h", "diameter_mm": 3, "inset_mm": 4, "status": "proposed"}]}}
    it = _idea_item({"idea": idea, "idea_draft": {"active": True, "changes": 20}})
    assert it["n"] == 4 and it["what"].startswith("4 idea proposals")
    assert "20" not in it["what"]


def test_raw_change_count_is_never_shown():
    it = _idea_item({"idea": {"agreed": [{"topic": "C", "text": "c", "status": "confirmed"}]}, "idea_draft": {"active": True, "changes": 20}})
    assert it["n"] == 0 and "20" not in it["what"] and "not saved" in it["what"].lower()


def test_one_instruction_wording():
    it = _idea_item({"idea": {"agreed": [{"topic": "A", "text": "a", "status": "proposed"}]}})
    assert "saves the draft" in it["why"] and "then save" not in it["why"].lower()


def test_page_header_reads_the_server_count():
    js = (UI / "views" / "idea.js").read_text(encoding="utf-8")
    fn = re.search(r"function ideaOpenCount\(\)[^\n]*\n", js).group(0)
    assert "nowRecord('idea:waiting')" in fn


def test_guess_notice_says_it_does_not_block():
    js = (UI / "views" / "idea.js").read_text(encoding="utf-8")
    assert "do not stop you" in js


def test_chat_sends_the_header_now_as_next_step():
    js = (UI / "chat.js").read_text(encoding="utf-8")
    i = js.index("const ns = typeof nextStepOf")
    seg = js[i:i + 700]
    assert "nowList()[0]" in seg
