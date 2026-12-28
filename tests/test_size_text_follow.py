"""The board size changes the size words of the texts: the system's own text follows at once, the student's own text gets one click; the DFM zip is the current one."""
import pathlib

import idea_stale
import store

REPO = pathlib.Path(__file__).resolve().parent.parent


def _idea(project):
    idea = store.load_idea(project)
    idea["goal"] = "Sensor-hub board, 60 x 60 mm"
    idea["agreed"] = [{"topic": "Board", "text": "Board 60 x 60 mm, 2 layers", "status": "confirmed", "by": "agent"},
                      {"topic": "Mine", "text": "I want a 60x60 mm board please", "status": "confirmed", "by": "student"}]
    idea["goal_by"] = "agent"
    store.save_idea(project, idea)


def test_system_size_change_updates_only_its_own_texts(empty):
    _idea(empty)
    store.set_board_size(empty, 70, 70)
    assert store.align_size_text(empty, owned_only=True) == 2
    idea = store.load_idea_working(empty)
    assert idea["goal"] == "Sensor-hub board, 70 x 70 mm"
    assert idea["agreed"][0]["text"] == "Board 70 x 70 mm, 2 layers"
    assert idea["agreed"][1]["text"] == "I want a 60x60 mm board please"          # the student's own words stay
    marks = [m for m in idea_stale.marks(empty) if m.get("fix") == "size"]
    assert [m["field"] for m in marks] == ["requirement Mine"] and marks[0]["now"] == "70 x 70 mm"


def test_update_the_text_replaces_only_the_size_words(empty):
    _idea(empty)
    store.set_board_size(empty, 70, 70)
    store.align_size_text(empty)
    idea = store.load_idea_working(empty)
    assert idea["agreed"][1]["text"] == "I want a 70 x 70 mm board please"
    assert not [m for m in idea_stale.marks(empty) if m.get("fix") == "size"]


def test_only_board_size_phrases_change():
    idea = {"board": {"width_mm": 70, "height_mm": 70}}
    for t in ("M3x10mm standoffs", "QFN 5 x 5 mm", "OLED 27 x 27 mm", "60 mA", "Use M60 x 60 mm bolts"):
        assert idea_stale.rewrite_size(t, idea) == t
        assert idea_stale.rewrite_size(t, idea, [60, 60]) == t or t.startswith("Use")
    assert idea_stale.rewrite_size("OLED 60 x 60 mm", idea) == "OLED 60 x 60 mm"
    assert idea_stale.rewrite_size("Board 60 x 60 mm", idea) == "Board 70 x 70 mm"
    assert idea_stale.rewrite_size("Sensor-hub board, 60 x 60 mm", idea) == "Sensor-hub board, 70 x 70 mm"
    assert idea_stale.rewrite_size("The panel is 60 x 60 mm", idea, [60, 60]) == "The panel is 70 x 70 mm"
    assert idea_stale.rewrite_size("OLED 27 x 27 mm", idea, [60, 60]) == "OLED 27 x 27 mm"


def test_diagram_size_marks_have_no_fix(empty):
    _idea(empty)
    idea = store.load_idea(empty)
    idea["diagram"] = {"shapes": [{"id": "s1", "x": 0, "y": 0, "w": 100, "h": 50, "text": "Board 60 x 60 mm"}]}
    store.save_idea(empty, idea)
    store.set_board_size(empty, 70, 70)
    ms = [m for m in idea_stale.marks(empty) if m["kind"] == "board size" and m["field"].startswith("diagram")]
    assert ms and not any(m.get("fix") for m in ms)


def test_ui_has_the_one_click_and_the_zip_is_read_again_when_remade():
    idea = (REPO / "ui/js/views/idea.js").read_text(encoding="utf-8")
    assert "Update the text" in idea and "/api/idea/size-text" in idea and "the board is now" in idea
    checks = (REPO / "ui/js/views/checks.js").read_text(encoding="utf-8")
    assert "dfmZipMark() !== mark" in checks


def test_board_requirement_is_marked_shown_and_updated(empty):
    texts = {"Board": "Board 60 x 60 mm, 4 layers: top, GND, power, bottom. JLCPCB fabrication and assembly.",
             "Outline": "60 x 60 mm, 4 layers, 4 x M3 holes; OLED 27 x 27 mm"}          # topic "Board" alone names the board; the text has no "board" word
    idea = store.load_idea(empty)
    idea["agreed"] = [{"topic": "Board", "text": texts["Board"], "by": "agent", "status": "confirmed", "assumed": False},
                      {"topic": "Board size", "text": texts["Outline"], "by": "agent", "status": "confirmed", "assumed": False}]
    store.save_idea(empty, idea)
    store.set_board_size(empty, 70, 70)
    ms = [m for m in idea_stale.marks(empty) if m.get("fix") == "size"]
    assert [m["field"] for m in ms] == ["requirement Board", "requirement Board size"] and all(m["now"] == "70 x 70 mm" for m in ms)
    assert store.align_size_text(empty) == 2
    got = [i["text"] for i in store.load_idea_working(empty)["agreed"]]
    assert got == [texts["Board"].replace("60 x 60", "70 x 70"), "70 x 70 mm, 4 layers, 4 x M3 holes; OLED 27 x 27 mm"]
    assert not [m for m in idea_stale.marks(empty) if m.get("fix") == "size"]


def test_a_board_topic_with_a_part_size_and_the_outline_is_never_rewritten():
    import idea_stale as st
    txt = "OLED 27 x 27 mm on a 70 x 70 mm outline"
    ms = list(st.SIZE.finditer(txt))
    assert not any(st.about_board(txt, m, None, "Board") for m in ms)
    one = "QFN 5 x 5 mm"
    assert not st.about_board(one, st.SIZE.search(one), None, "Parts")
    assert st.about_board("60 x 60 mm, 4 layers", st.SIZE.search("60 x 60 mm, 4 layers"), None, "Board")


def test_c29_size_fields_make_the_system_description_follow_even_without_the_word_board(empty):
    idea = store.load_idea(empty)
    idea["goal"] = "A small sensor node, about 50x50 mm, powered by USB"
    idea["goal_by"] = "agent"
    idea["agreed"] = [{"topic": "Mine", "text": "I want about 50x50 mm", "status": "confirmed", "by": "student"}]
    store.save_idea(empty, idea)
    store.set_board_size(empty, 50, 50)
    store.set_board_size_following(empty, 60, 60)
    got = store.load_idea_working(empty)
    assert got["goal"] == "A small sensor node, about 60 x 60 mm, powered by USB"
    assert got["agreed"][0]["text"] == "I want about 50x50 mm"          # the student's words stay (their one click)
    assert store.set_board_size_following(empty, 60, 60) == {"width_mm": 60.0, "height_mm": 60.0}


def test_c29_a_size_typed_in_the_field_leaves_a_confirmed_idea_with_nothing_pending(empty):
    """The size and the system's text move together in the SAVED idea: no draft, no "changes pending", nothing for Revert to undo."""
    _idea(empty)
    idea = store.load_idea(empty)
    idea["confirmed"] = True
    store.save_idea(empty, idea)
    assert store.set_board_size_following(empty, 70, 70)
    assert not store.has_idea_draft(empty)
    assert store.idea_draft_info(empty)["changes"] == 0
    saved = store.load_idea(empty)
    assert saved["goal"] == "Sensor-hub board, 70 x 70 mm" and saved["agreed"][0]["text"] == "Board 70 x 70 mm, 2 layers"
    assert saved["agreed"][1]["text"] == "I want a 60x60 mm board please"            # the student's own words stay
    assert saved.get("confirmed") and not saved.get("changed_since_confirm")


def test_c29_with_a_draft_open_the_draft_and_the_saved_idea_both_follow(empty):
    _idea(empty)
    draft = store.load_idea(empty)
    draft["agreed"].append({"topic": "Extra", "text": "Needs a USB port", "status": "proposed", "by": "student"})
    store.save_idea_draft(empty, draft)
    store.set_board_size_following(empty, 70, 70)
    assert store.load_idea(empty)["goal"].endswith("70 x 70 mm")
    assert store.load_idea_working(empty)["goal"].endswith("70 x 70 mm") and store.has_idea_draft(empty)
    assert store.idea_draft_info(empty)["changes"] == 1                              # only the student's own requirement is pending


def test_field_disagreeing_with_text_still_moves_the_system_text(empty):
    """Field said 60x60 while the system's text said 'about 50x50 mm' (no "board" word): setting 52x52 moves the text too."""
    idea = store.load_idea(empty)
    idea["goal"] = "A small sensor hub, about 50x50 mm, powered over USB"
    idea["goal_by"] = "agent"
    idea["agreed"] = [{"topic": "Size", "text": "Outline about 50x50 mm", "status": "confirmed", "by": "agent"}]
    store.save_idea(empty, idea)
    store.set_board_size(empty, 60, 60)
    store.set_board_size_following(empty, 52, 52)
    idea = store.load_idea_working(empty)
    assert "52 x 52 mm" in idea["goal"] and "50x50" not in idea["goal"]
    assert idea["agreed"][0]["text"] == "Outline about 52 x 52 mm"


def test_component_size_in_description_is_not_taken_as_the_boards(empty):
    idea = store.load_idea(empty)
    idea["goal"] = "A hub with an OLED 27 x 27 mm display"
    idea["goal_by"] = "agent"
    store.save_idea(empty, idea)
    store.set_board_size(empty, 60, 60)
    store.set_board_size_following(empty, 70, 70)
    assert store.load_idea_working(empty)["goal"] == "A hub with an OLED 27 x 27 mm display"
    assert idea_stale.stated_size({"goal": "A hub with an OLED 27 x 27 mm display"}) is None


def test_first_set_without_board_size_still_follows_board_requirement(empty):
    idea = store.load_idea(empty)
    idea.pop("board", None)
    idea["goal"] = "A small hub, about 50x50 mm"
    idea["goal_by"] = "agent"
    idea["agreed"] = [{"topic": "Board", "text": "Board 60 x 45 mm", "status": "confirmed", "by": "agent"}]
    store.save_idea(empty, idea)
    store.set_board_size_following(empty, 52, 52)
    idea = store.load_idea_working(empty)
    assert "52 x 52 mm" in idea["goal"] and idea["agreed"][0]["text"] == "Board 52 x 52 mm"
