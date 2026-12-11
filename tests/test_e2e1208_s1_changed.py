"""The idea-changed Now item shows WHAT changed since the confirmation (the version current at confirmed_at against the saved idea) and which built steps it touches."""
import model
import stages
import store


def _idea(layers, size, items, confirmed_at=None, changed=False):
    agreed = [{"topic": "Board", "text": f"{layers} layer board", "status": "confirmed"}] + \
             [{"topic": t, "text": x, "status": "confirmed"} for t, x in items]
    idea = {"agreed": agreed, "board": {"width_mm": size[0], "height_mm": size[1], "source": "text"}, "confirmed": bool(confirmed_at)}
    if confirmed_at:
        idea["confirmed_at"] = confirmed_at
    if changed:
        idea["changed_since_confirm"] = True
    return idea


def _seed(project, with_version=True):
    old = _idea(2, (50, 40), [("Status LED", "one green LED"), ("Fuse", "1 A fuse")])
    new = _idea(4, (60, 40), [("Status LED", "two green LEDs"), ("Buzzer", "a buzzer")], confirmed_at="2026-12-01T10:00:00", changed=True)
    if with_version:
        store._atomic_write_json(store.idea_versions_path(project), [
            {"n": 1, "ts": "2026-11-30T09:00:00", "by": "student", "summary": "x", "idea": {"agreed": []}},
            {"n": 2, "ts": "2026-12-01T09:59:00", "by": "confirm", "summary": "x", "idea": old},
            {"n": 3, "ts": "2026-12-02T09:00:00", "by": "student", "summary": "x", "idea": new}])
    store.save_idea(project, new)
    return old, new


def test_the_item_names_every_change_since_the_confirmation_and_the_steps_they_touch(empty):
    _seed(empty)
    s = stages.idea_change_summary(empty, placed=False)
    assert s["changes"][:2] == ["layers 2→4", "size 50×40→60×40 mm"]
    assert any("Status LED" in c and "edited" in c for c in s["changes"]) and any("Buzzer" in c and "added" in c for c in s["changes"])
    assert any("Fuse" in c and "removed" in c for c in s["changes"])
    assert "Layout and Rules" in s["touches"] and "BOM and Schematic" in s["touches"]
    m = model.build(empty)
    it = next(n for n in m["now"] if n["id"] == "idea:changed")
    assert it["what"].startswith("Changed since you confirmed: layers 2→4, size 50×40→60×40 mm")
    assert "and 2 more" in it["what"] and it["what"].count(",") <= 3                         # the first 3, then the count
    assert "Layout and Rules" in it["why"] and "BOM and Schematic" in it["why"]
    assert "already applied when you saved" in it["why"] and "only marks the idea confirmed" in it["why"]


def test_layout_is_named_for_items_only_when_the_board_was_already_placed(empty):
    _seed(empty)
    assert "BOM, Schematic and Layout" in stages.idea_change_summary(empty, placed=True)["touches"] or "Layout" in stages.idea_change_summary(empty, placed=True)["touches"]
    only_items = stages.idea_change_summary(empty, placed=False)["touches"]
    assert "BOM and Schematic" in only_items


def test_without_a_version_at_or_before_the_confirmation_the_old_text_stays(empty):
    _seed(empty, with_version=False)
    assert stages.idea_change_summary(empty, placed=False) is None
    it = next(n for n in model.build(empty)["now"] if n["id"] == "idea:changed")
    assert it["what"] == stages.IDEA_CHANGED_WHAT and "already applied when you saved" in it["why"]
