"""S1 "one Now": stages.derive_now ranks everything the student could do, from facts the model already holds; primary follows now[0]."""
import stages


def _s(sid, state, reason="", severity="", open_=0, nxt=None, blocked=False):
    s = stages._stage(sid, state, reason, severity, open_, next_=nxt or {"label": "Do " + sid, "act": "go:" + sid})
    if blocked:
        s["gate"] = {"blocked": True, "why": reason, "page": sid}
    return s


def _all(**over):
    base = {i: _s(i, "clean") for i in stages.ORDER}
    base.update(over)
    return [base[i] for i in stages.ORDER]


def test_blockers_rank_before_waiting_proposals_before_pins_before_the_rest():
    model = {"idea": {"confirmed": True, "agreed": [{"topic": "A", "text": "x", "status": "proposed"}]},
             "idea_draft": {"active": True, "changes": 1},
             "proposals": [{"status": "pending", "kind": "bom"}]}
    sts = _all(bom=_s("bom", "issues", "Library built, 2 parts' pins to check", "warn", 2),
               pcb=_s("pcb", "not_started", "Parts not placed yet"),
               rules=_s("rules", "issues", "1 rule below the JLC minimum", "bad", 1))
    now = stages.derive_now(model, sts, 2)
    kinds = [n["id"] for n in now]
    # N9: Rules comes after Layout in the real order, and Layout is not done: the red Rules item is not the blocker now (it stays in the list, not red)
    assert now[0]["blocks"] is False and "stage:rules" in kinds and not next(n for n in now if n["id"] == "stage:rules")["blocks"]
    assert {"idea:waiting", "bom:proposals", "bom:pins", "stage:pcb"} <= set(kinds)
    assert kinds.index("bom:proposals") < kinds.index("bom:pins") < kinds.index("stage:pcb")
    assert kinds.index("idea:waiting") < kinds.index("bom:pins")
    for n in now:
        assert set(n) >= {"id", "what", "why", "page", "act", "blocks"}
    assert [n["blocks"] for n in now] == [False] * len(now)


def test_waiting_proposals_are_visible_when_the_stage_that_owns_them_is_clean():
    model = {"idea": {"confirmed": True, "agreed": []}, "proposals": [{"status": "pending", "kind": "bom"}, {"status": "pending", "kind": "bom"}]}
    now = stages.derive_now(model, _all(), 0)
    assert [n["id"] for n in now] == ["bom:proposals"]
    assert "2" in now[0]["what"] and now[0]["page"] == "bom"


def test_primary_is_the_stage_of_now_0():
    sts = _all(pcb=_s("pcb", "not_started"), outputs=_s("outputs", "not_started"))
    now = stages.derive_now({"idea": {"confirmed": True}}, sts, 0)
    stages._mark_primary(sts, now)
    assert [s["id"] for s in sts if s["primary"]] == ["pcb"]
    now = stages.derive_now({"idea": {"confirmed": True}, "proposals": [{"status": "pending", "kind": "bom"}]}, sts, 0)
    stages._mark_primary(sts, now)
    assert [s["id"] for s in sts if s["primary"]] == ["bom"]


def test_an_idea_edit_after_confirming_is_a_now_item_that_does_not_send_next_back_while_later_stages_have_work():
    idea = {"confirmed": True, "changed_since_confirm": True, "agreed": [{"topic": "A", "text": "x", "status": "confirmed"}]}
    sts = _all(idea=stages.idea_stage({"idea": idea}), pcb=_s("pcb", "in_progress", "Placed, not routed yet"))
    now = stages.derive_now({"idea": idea}, sts, 0)
    ids = [n["id"] for n in now]
    assert "idea:changed" in ids and ids.index("idea:changed") <= 1
    assert now[0]["page"] == "pcb"
    item = now[ids.index("idea:changed")]
    text = item["what"] + " " + item["why"]
    assert "re-confirm" in text.lower() and "board size" in text.lower() and "layer" in text
    assert "already applied when you saved" in text and "only marks the idea confirmed" in text      # Save applies size and layers (store.save_idea_from_draft)
    assert "not changed or re-checked" in text                          # what re-confirm does NOT do is said, not hidden
    assert "nothing is redone" not in text.lower()
    assert item["blocks"] is False and item["page"] == "idea"
    only = stages.derive_now({"idea": idea}, _all(idea=stages.idea_stage({"idea": idea})), 0)
    assert [n["id"] for n in only] == ["idea:changed"]
    idea2 = {"confirmed": True, "agreed": [{"topic": "A", "text": "x", "status": "confirmed"}]}
    assert stages.derive_now({"idea": idea2}, _all(), 0) == []


def test_bom_with_stock_and_library_fine_but_pins_waiting_says_so_and_is_amber_not_blocking():
    lines = [{"key": "a", "supply": {"LCSC": {"stock": 99, "unit_price": 1}}, "library": "ok"}]
    base = stages.bom_stage({"bom": lines})
    if base["state"] != "clean":       # the synthetic line must read as in stock; otherwise the fixture is wrong
        import store
        raise AssertionError("fixture line is not in stock: " + base["reason"] + str(store))
    st = stages.bom_stage({"bom": lines}, pins=3)
    assert st["state"] == "issues" and st["severity"] == "warn" and st["open"] == 3
    assert st["reason"] == "Library built, 3 parts' pins to check"
    assert st["gate"]["blocked"] is False and st["next"]["act"] == "go:sch"
    assert stages.bom_stage({"bom": lines}, pins=1)["reason"] == "Library built, 1 part's pins to check"
    assert stages.bom_stage({"bom": lines}, pins=0)["state"] == "clean"


def test_the_model_exposes_now_next_to_stages_and_primary_agrees(empty):
    import model
    m = model.build(empty)
    assert isinstance(m["now"], list) and m["now"]
    assert [s["id"] for s in m["stages"] if s["primary"]] == [m["now"][0]["page"]]
