"""The board size changes the size words of the texts: the system's own text follows at once, the student's own text gets one click; the DFM zip is the current one."""
import pathlib

import idea_stale
import store

REPO = pathlib.Path(__file__).resolve().parent.parent


def _idea(project):
    idea = store.load_idea(project)
    idea["goal"] = "Sensor-hub board, 60 x 60 mm"
    idea["agreed"] = [{"topic": "Board", "text": "Board 60 x 60 mm, 2 layers", "status": "confirmed", "by": "agent"},
                      {"topic": "Mine", "text": "I want 60x60 mm please", "status": "confirmed", "by": "student"}]
    idea["goal_by"] = "agent"
    store.save_idea(project, idea)


def test_system_size_change_updates_only_its_own_texts(empty):
    _idea(empty)
    store.set_board_size(empty, 70, 70)
    assert store.align_size_text(empty, owned_only=True) == 2
    idea = store.load_idea_working(empty)
    assert idea["goal"] == "Sensor-hub board, 70 x 70 mm"
    assert idea["agreed"][0]["text"] == "Board 70 x 70 mm, 2 layers"
    assert idea["agreed"][1]["text"] == "I want 60x60 mm please"          # the student's own words stay
    marks = [m for m in idea_stale.marks(empty) if m.get("fix") == "size"]
    assert [m["field"] for m in marks] == ["requirement Mine"] and marks[0]["now"] == "70 x 70 mm"


def test_update_the_text_replaces_only_the_size_words(empty):
    _idea(empty)
    store.set_board_size(empty, 70, 70)
    store.align_size_text(empty)
    idea = store.load_idea_working(empty)
    assert idea["agreed"][1]["text"] == "I want 70 x 70 mm please"
    assert not [m for m in idea_stale.marks(empty) if m.get("fix") == "size"]


def test_ui_has_the_one_click_and_the_zip_is_read_again_when_remade():
    idea = (REPO / "ui/js/views/idea.js").read_text(encoding="utf-8")
    assert "Update the text" in idea and "/api/idea/size-text" in idea and "the board is now" in idea
    checks = (REPO / "ui/js/views/checks.js").read_text(encoding="utf-8")
    assert "dfmZipMark() !== mark" in checks
