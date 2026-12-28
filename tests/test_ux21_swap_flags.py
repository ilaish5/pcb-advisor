"""UX 21 (C65, C66): the swap flag follows the change: undone, swapped back
or the line gone clears it."""
import json

import pytest

import store


def _line(p, ref, mpn):
    store.propose_bom(p, ref, {"mpn": mpn, "value": mpn, "refs": [ref], "role": "3.3 V LDO"}, new=True)
    store.decide(p, store.proposals(p)[-1]["id"], "approved")


def _swap(p, ref, new):
    rec = store.propose_bom(p, ref, {"mpn": new})
    store.decide(p, rec["id"], "approved")
    return rec["id"]


def _idea(p, *items):
    agreed = [{"topic": t, "text": x, "by": "agent", "status": "confirmed", "assumed": False, "ts": 1} for t, x in items]
    (store.pdir(p) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": agreed, "blocks": [], "links": [], "confirmed": True}), encoding="utf-8")


def _status(p, load=store.load_idea):
    return {i["topic"]: i["status"] for i in load(p)["agreed"]}


def _setup(p):
    _line(p, "U2", "AMS1117-3.3")
    _idea(p, ("Regulator", "AMS1117-3.3 makes 3.3 V from VBUS"), ("Power input", "USB-C gives 5 V input"), ("Clocks", "25 MHz crystal, load caps"))


def test_only_the_item_that_names_the_part_is_flagged_and_undo_clears_it(empty):
    _setup(empty)
    store.save_idea_draft(empty, dict(store.load_idea(empty), goal="a draft edit"))
    pid = _swap(empty, "U2", "AP2112K-3.3TRG1")
    want = {"Regulator": "unverified", "Power input": "confirmed", "Clocks": "confirmed"}
    assert _status(empty) == want and _status(empty, store.load_idea_working) == want
    store.undo(empty, pid)
    for load in (store.load_idea, store.load_idea_working):
        assert set(_status(empty, load).values()) == {"confirmed"}
        assert "unverified_reason" not in load(empty)["agreed"][0]


def test_swapping_back_by_a_new_change_clears_a_flag_set_by_ref(empty):
    _line(empty, "U2", "AMS1117-3.3")
    _idea(empty, ("Regulator", "U2 drops 1.1 V at full load"))
    _swap(empty, "U2", "AP2112K-3.3TRG1")
    assert _status(empty)["Regulator"] == "unverified"
    store.edit_bom(empty, "U2", "mpn", "AMS1117-3.3")
    assert _status(empty)["Regulator"] == "confirmed"


def test_deleting_the_line_clears_it_and_undoing_the_delete_brings_it_back(empty):
    _setup(empty)
    _swap(empty, "U2", "AP2112K-3.3TRG1")
    rec = store.propose_bom_delete(empty, "U2")
    store.decide(empty, rec["id"], "approved")
    assert _status(empty)["Regulator"] == "confirmed"
    store.undo(empty, rec["id"])
    assert _status(empty)["Regulator"] == "unverified"


def test_two_swaps_both_have_to_be_undone(empty):
    _line(empty, "U2", "AMS1117-3.3")
    _line(empty, "U3", "W25Q128JVSIQ")
    _idea(empty, ("Board", "U2 powers U3"))
    first = _swap(empty, "U2", "AP2112K-3.3TRG1")
    second = _swap(empty, "U3", "GD25Q128ESIG")
    store.undo(empty, first)
    it = store.load_idea(empty)["agreed"][0]
    assert it["status"] == "unverified" and it["unverified_reason"].startswith("W25Q128JVSIQ was replaced by GD25Q128ESIG")
    store.undo(empty, second)
    assert _status(empty)["Board"] == "confirmed"


def test_still_true_forgets_the_cause(empty):
    _setup(empty)
    pid = _swap(empty, "U2", "AP2112K-3.3TRG1")
    store.confirm_idea_item(empty, index=0)
    assert "swap_causes" not in store.load_idea_working(empty)["agreed"][0]
    store.undo(empty, pid)
    assert _status(empty, store.load_idea_working)["Regulator"] == "confirmed"


@pytest.mark.parametrize("back", ["undo", "edit"])
@pytest.mark.parametrize("text", ["U2 drops 1.1 V", "STM32L476 boots over USB"])
def test_two_swaps_of_one_line_clear_when_the_first_part_is_back(empty, back, text):
    a, b, c = "STM32L476RGT6", "STM32L476RET6", "STM32F411CEU6"
    _line(empty, "U2", a)
    _idea(empty, ("T", text))
    store.save_idea_draft(empty, dict(store.load_idea(empty), goal="a draft edit"))
    first = _swap(empty, "U2", b)
    second = _swap(empty, "U2", c)
    if back == "undo":
        store.undo(empty, second)
        it = store.load_idea(empty)["agreed"][0]
        assert it["status"] == "unverified" and it["unverified_reason"].startswith(f"{a} was replaced by {b};")
        store.undo(empty, first)
    else:
        store.edit_bom(empty, "U2", "mpn", a)
    for load in (store.load_idea, store.load_idea_working):
        assert _status(empty, load)["T"] == "confirmed"
