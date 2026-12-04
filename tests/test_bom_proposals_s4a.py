"""B11 / B10 / B9 (cloud round, stream 4a): BOM cards that touch the same designators or the same line.

Real HTTP routes on a real (seeded) project; the engine is stubbed to answer one turn with the cards it proposes."""
import itertools

import pytest

import agent
import store
from test_server import get, post, server  # noqa: F401  (server is a fixture)

SPLIT = [{"type": "bom.propose", "line": "C100", "changes": {"remove": ["C35"]}, "reason": "split"},
         {"type": "bom.propose", "line": "C200", "new": True, "changes": {"refs": ["C35"], "value": "100nF"}, "reason": "split"}]
ORDERS = [o for o in itertools.product(["A+", "A-", "B+", "B-"], repeat=2) if o[0][0] != o[1][0]]


def _says(monkeypatch, actions):
    monkeypatch.setattr(agent, "respond", lambda *a, **k: {"reply": "ok", "tools": [], "actions": actions})


def _holders(base, project, ref):
    _, st = get(base, "/api/state", project)
    return [l["key"] for l in st["bom"] if ref in (l.get("refs") or [])]


def _cards(st):
    return {p["line"]: p for p in st["proposals"] if p["line"] in ("C100", "C200")}


@pytest.mark.parametrize("order", ORDERS, ids=["-".join(o) for o in ORDERS])
def test_b11_a_split_move_never_leaves_a_designator_on_no_line(server, lte, monkeypatch, order):
    _says(monkeypatch, SPLIT)
    _, st = post(server, "/api/chat", {"text": "move C35 to its own line"}, lte)
    card = {"A": _cards(st)["C100"]["id"], "B": _cards(st)["C200"]["id"]}
    assert _holders(server, lte, "C35") == ["C100"]
    for step in order:
        code, _ = post(server, "/api/proposal", {"id": card[step[0]], "decision": "approved" if step[1] == "+" else "rejected"}, lte)
        assert len(_holders(server, lte, "C35")) == 1            # after every click: on one line, never none, never two
        if step is order[0]:
            assert code == 200
    # one decision decides the move: all of it or none of it
    assert _holders(server, lte, "C35") == (["C200"] if order[0][1] == "+" else ["C100"])
    _, st = get(server, "/api/state", lte)
    assert {p["status"] for p in st["proposals"] if p["id"] in card.values()} == {"approved" if order[0][1] == "+" else "rejected"}


def test_b11_each_card_of_the_move_says_it_goes_with_the_other(server, lte, monkeypatch):
    _says(monkeypatch, SPLIT)
    _, st = post(server, "/api/chat", {"text": "go"}, lte)
    cards = _cards(st)
    assert cards["C100"]["linked"] == [cards["C200"]["id"]] and cards["C200"]["linked"] == [cards["C100"]["id"]]
    assert "decides both" in cards["C200"]["linked_note"]


def test_b11_approve_all_never_applies_a_move_that_carries_a_delete(server, lte, monkeypatch):
    _says(monkeypatch, SPLIT)
    _, st = post(server, "/api/chat", {"text": "go"}, lte)
    cards = _cards(st)
    _, r = post(server, "/api/proposals/batch", {"ids": [cards["C200"]["id"]], "decision": "approved"}, lte)
    assert r["results"][0]["ok"] is False and "one move" in r["results"][0]["error"]
    assert _holders(server, lte, "C35") == ["C100"]


def test_b9_a_designator_held_by_another_line_is_refused_when_proposed(server, lte):
    code, r = post(server, "/api/bom/propose", {"line": "D30", "changes": {"refs": ["D30", "C35"]}, "reason": "x"}, lte)
    assert code == 400 and "C35 is on line C100" in r["error"] and "first" in r["error"]
    _, st = get(server, "/api/state", lte)
    assert not [p for p in st["proposals"] if p["line"] == "D30" and p["status"] == "pending" and "refs" in p["changes"]]


def test_b9_two_waiting_cards_cannot_both_add_the_same_designator(server, lte, monkeypatch):
    _says(monkeypatch, [{"type": "bom.propose", "line": "R900", "new": True, "changes": {"refs": ["R900"], "value": "1k"}},
                        {"type": "bom.propose", "line": "R901", "new": True, "changes": {"refs": ["R900"], "value": "2k"}}])
    _, st = post(server, "/api/chat", {"text": "go"}, lte)
    assert [p["line"] for p in st["proposals"] if p["status"] == "pending" and p["line"].startswith("R90")] == ["R900"]


def test_b10_a_newer_card_for_the_same_line_replaces_the_older_one(server, lte, monkeypatch):
    line = next(l for l in store.bom_lines(lte) if l.get("value") and l.get("note") != "first idea")["key"]
    _says(monkeypatch, [{"type": "bom.propose", "line": line, "changes": {"value": "123k", "note": "first idea"}}])
    _, st1 = post(server, "/api/chat", {"text": "one"}, lte)
    old = next(p for p in st1["proposals"] if p["line"] == line and p["status"] == "pending")
    _says(monkeypatch, [{"type": "bom.propose", "line": line, "changes": {"value": "456k"}}])
    _, st2 = post(server, "/api/chat", {"text": "two"}, lte)
    mine = [p for p in st2["proposals"] if p["line"] == line]
    pending = [p for p in mine if p["status"] == "pending"]
    assert len(pending) == 1 and pending[0]["id"] != old["id"]
    assert pending[0]["changes"] == {"value": "456k"}       # exactly what the newer card says; nothing of the older one is carried over
    replaced = next(p for p in mine if p["id"] == old["id"])
    assert replaced["status"] == "rejected" and replaced["decided_by"] == "superseded"     # the page draws this as "Replaced"
    post(server, "/api/proposal", {"id": pending[0]["id"], "decision": "approved"}, lte)
    assert next(l for l in store.bom_lines(lte) if l["key"] == line)["value"] == "456k"


def test_b10_a_card_that_puts_the_line_back_withdraws_the_older_one(server, lte, monkeypatch):
    l = next(l for l in store.bom_lines(lte) if l.get("value"))
    _says(monkeypatch, [{"type": "bom.propose", "line": l["key"], "changes": {"value": "123k"}}])
    _, st1 = post(server, "/api/chat", {"text": "one"}, lte)
    code, r = post(server, "/api/bom/propose", {"line": l["key"], "changes": {"value": l["value"]}}, lte)
    assert code == 400 and "withdrawn" in r["error"]
    _, st = get(server, "/api/state", lte)
    assert not [p for p in st["proposals"] if p["line"] == l["key"] and p["status"] == "pending"]
