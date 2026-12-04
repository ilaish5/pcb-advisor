"""W2: the description and diagram text are checked against the board size, layer count and BOM parts the project holds now."""
import idea_stale
import model
import store
import turn_truth


def _bom(project, key, mpn):
    store.propose_bom(project, key, {"mpn": mpn, "refs": [key]}, new=store_has(project, key) is False)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


def store_has(project, key):
    return any(l["key"] == key for l in store.bom_lines(project))


def _idea(project, goal, board, shapes=()):
    idea = store.load_idea(project)
    idea["goal"] = goal
    idea["board"] = board
    idea.setdefault("diagram", {"shapes": [], "connectors": [], "frames": []})["shapes"] = list(shapes)
    store.save_idea(project, idea)


def test_a_replaced_part_and_a_resized_board_are_marked_stale(empty):
    _bom(empty, "U1", "ME6211C33")
    _bom(empty, "U1", "AP2112K-3.3")                       # the swap
    _idea(empty, "A 45 x 35 mm board with an ME6211C33 regulator", {"width_mm": 60.0, "height_mm": 40.0},
          [{"id": "s1", "type": "block", "x": 0, "y": 0, "w": 100, "h": 50, "text": "ME6211C33 LDO"}])
    ms = idea_stale.marks(empty)
    kinds = sorted((m["field"], m["kind"], m["said"]) for m in ms)
    assert ("goal", "board size", "45 x 35 mm") in kinds and ("goal", "part", "ME6211C33") in kinds
    assert ("diagram shape s1", "part", "ME6211C33") in kinds
    assert [m["now"] for m in ms if m["kind"] == "board size"] == ["60 x 40 mm"]
    assert model.build(empty)["idea_stale"]["marks"] == ms


def test_matching_text_and_a_rotated_size_are_not_marked_and_current_parts_are_kept(empty):
    _bom(empty, "U1", "AP2112K-3.3")
    _idea(empty, "A 35 x 45 mm board with an AP2112K-3.3 regulator", {"width_mm": 45.0, "height_mm": 35.0})
    assert idea_stale.marks(empty) == []


def test_no_saved_size_means_nothing_is_guessed(empty):
    _idea(empty, "A 45 x 35 mm board", None)
    assert idea_stale.marks(empty) == []


def test_a_reply_that_says_updated_is_corrected_while_marks_remain():
    facts = {"parts": 3, "lines": 3, "stale": [{"field": "goal", "kind": "part", "said": "ME6211C33", "now": "no longer in the BOM"}]}
    out = turn_truth.closing_lines("Done, I updated the description everywhere.", [], [], [], facts=facts)
    assert out and "ME6211C33" in out[0] and "out of date" in out[0]
    assert turn_truth.closing_lines("Done, I updated the description everywhere.", [], [], [], facts={"parts": 3, "lines": 3, "stale": []}) == []
    assert turn_truth.closing_lines("The BOM is fine.", [], [], [], facts=facts) == []


def test_evidence_record_hashes_every_text_read(empty):
    _idea(empty, "A 45 x 35 mm board", {"width_mm": 60.0, "height_mm": 40.0})
    ev = idea_stale.evidence(empty)
    assert ev["stale"] == 1 and len(ev["texts"]["goal"]) == 64


def test_a_description_that_still_offers_two_parts_after_a_requirement_chose_one_is_marked(empty):
    idea = store.load_idea(empty)
    idea["goal"] = "A sensor board with an SPI IMU (ICM-42688-P or LSM6DSO)"
    idea["agreed"] = [{"topic": "IMU", "text": "SPI IMU: ICM-42688-P", "status": "confirmed"}]
    store.save_idea(empty, idea)
    ms = idea_stale.marks(empty)
    assert [(m["field"], m["kind"], m["said"], m["now"]) for m in ms] == [("goal", "choice made", "ICM-42688-P or LSM6DSO", "the requirements say ICM-42688-P")]
    idea["agreed"] = [{"topic": "IMU", "text": "SPI IMU, ICM-42688-P or LSM6DSO", "status": "confirmed"}]       # still open in the requirement: nothing to flag
    store.save_idea(empty, idea)
    assert idea_stale.marks(empty) == []
    idea["agreed"] = [{"topic": "IMU", "text": "SPI IMU", "status": "confirmed"}]                              # neither named: nothing to flag
    store.save_idea(empty, idea)
    assert idea_stale.marks(empty) == []
