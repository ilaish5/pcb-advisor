"""E2E 2026-12-07, findings A29 and A24: the agent's CURRENT STATE carries what Altium last said about the board (so it does not say
"not on record" over a 35-net route) and which constraints exist only in the draft (so it does not say "changed" over a proposal)."""
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))


def _state(project):
    import agent
    import model
    return json.loads(agent._summary(model.build(project=project)))


def test_a24_the_state_carries_the_route_record_even_when_the_route_was_rejected(empty):
    import store
    store.append(empty, "altium-log.jsonl", {"ts": "2026-12-07T04:33:21", "by": "altium-bridge", "op": "route-pcb",
                 "routed": [f"N{i}" for i in range(35)], "failed": [], "tracks": 621, "vias": 139, "restored": True,
                 "problems": ["Altium's design rule check reports 3 un-routed connections"]})
    store.append(empty, "board-log.jsonl", {"ts": "2026-12-07T04:33:21.414", "op": "route", "ok": False, "summary": {},
                 "drc": None, "warnings": [], "rejected": True, "error": "346 silk problems"})
    route = _state(empty)["last_board_runs"]["route"]
    assert route["router"]["routed_nets"] == 35 and route["router"]["failed_nets"] == 0 and route["router"]["at"] == "2026-12-07T04:33:21"
    assert route["router"]["tracks"] == 621 and route["router"]["vias"] == 139 and route["router"]["restored"]
    assert "stale" in route
    assert route["rejected"] and route["error"] == "346 silk problems"


def test_a29_the_state_carries_a_place_failure_in_the_records_own_words(empty):
    import store
    store.append(empty, "board-log.jsonl", {"ts": "2026-12-07T04:20:40.312", "op": "place", "ok": False, "summary": {},
                 "drc": None, "warnings": [], "error": "J1: no room for the connector on an edge of the board"})
    assert _state(empty)["last_board_runs"]["place"]["error"] == "J1: no room for the connector on an edge of the board"


def test_no_board_run_no_key(empty):
    assert "last_board_runs" not in _state(empty)


def test_a29_a_constraint_only_in_the_draft_is_said_to_be_unsaved(empty):
    import constraints
    import store
    saved = store.load_idea(empty)
    saved["constraints"] = {"version": 1, "items": [{"id": "edge-J2-1", "kind": "edge", "target": "J2", "side": "left",
                                                      "by": "student", "status": "confirmed"}]}
    store.save_idea(empty, saved)
    assert "constraints_not_saved" not in _state(empty)           # no draft: nothing differs
    draft = store.load_idea_working(empty)
    draft["constraints"] = {"version": 1, "items": [{"id": "edge-J2-1", "kind": "edge", "target": "J2", "side": "right",
                                                      "by": "agent", "status": "proposed"}]}
    store.save_idea_draft(empty, draft)
    notes = _state(empty)["constraints_not_saved"]
    assert len(notes) == 1 and "edge-J2-1" in notes[0] and "right" in notes[0] and "left" in notes[0] and "Save" in notes[0]
    assert constraints.confirmed(store.load_idea(empty))[0]["side"] == "left"      # what Place reads is unchanged


def test_the_agent_is_told_the_rules_and_where_the_logs_are(empty):
    import workspace
    text = (REPO / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    assert "`last_board_runs`" in text and "`constraints_not_saved`" in text
    paths = [pathlib.PurePath(p["path"]).name for p in workspace.describe(empty)["places"]]
    assert "board-log.jsonl" in paths and "altium-log.jsonl" in paths


def test_a_route_that_failed_before_the_router_ran_does_not_show_an_older_runs_numbers(empty):
    import store
    store.append(empty, "altium-log.jsonl", {"ts": "2026-12-07T04:33:21", "by": "altium-bridge", "op": "route-pcb",
                 "routed": ["A", "B"], "failed": [], "tracks": 621, "vias": 139, "restored": True, "problems": []})
    store.append(empty, "board-log.jsonl", {"ts": "2026-12-07T04:33:21.414", "op": "route", "ok": False, "summary": {}, "drc": None,
                 "warnings": [], "rejected": True, "error": "rejected"})
    # later: the rules were not imported, so route_pcb raised before it wrote a route-pcb record
    store.append(empty, "board-log.jsonl", {"ts": "2026-12-07T05:10:00.000", "op": "route", "ok": False, "summary": {}, "drc": None,
                 "warnings": [], "error": "import the board rules first"})
    runs = _state(empty)["last_board_runs"]
    assert runs["route"]["error"] == "import the board rules first" and "router" not in runs["route"]
    assert runs["earlier_route"]["routed_nets"] == 2 and runs["earlier_route"]["at"] == "2026-12-07T04:33:21"


def test_one_failed_route_record_and_an_old_router_record_are_not_joined(empty):
    import store
    store.append(empty, "altium-log.jsonl", {"ts": "2026-12-06T09:00:00", "by": "altium-bridge", "op": "route-pcb",
                 "routed": ["A"], "failed": [], "tracks": 5, "vias": 1, "problems": []})
    store.append(empty, "board-log.jsonl", {"ts": "2026-12-07T05:10:00.000", "op": "route", "ok": False, "summary": {}, "drc": None,
                 "warnings": [], "error": "Altium is not running"})
    runs = _state(empty)["last_board_runs"]
    assert "router" not in runs["route"] and "earlier_route" in runs


def test_a_router_record_without_a_board_record_does_not_invent_a_failure(empty):
    import store
    store.append(empty, "altium-log.jsonl", {"ts": "2026-12-07T04:33:21", "by": "altium-bridge", "op": "route-pcb",
                 "routed": ["A"], "failed": [], "tracks": 5, "vias": 1, "restored": False, "problems": []})
    route = _state(empty)["last_board_runs"]["route"]
    assert "ok" not in route and route["router"]["routed_nets"] == 1


def test_a29_a_turn_that_applied_a_constraint_change_gets_the_only_proposed_line():
    import turn_truth
    reply = "I'm changing the J2 constraint to the right edge. Next: press Place parts."
    en = turn_truth.closing_lines(reply, ["idea.constrain:update edge-J2-1 (proposed; the student confirms with Save)"], [], [])
    assert any("only proposed" in x and "Confirm idea on the Idea page" in x for x in en)
    he = turn_truth.closing_lines(reply, ["idea.constrain:update edge-J2-1"], [], [], lang="he")
    assert any("Save" in x and "הוצע" in x for x in he)
    assert not any("only proposed" in x for x in turn_truth.closing_lines(reply, ["bom.propose:C1"], [], []))
    assert not any("only proposed" in x for x in turn_truth.closing_lines("done", [], [], []))
