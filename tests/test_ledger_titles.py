"""A40: a reply becomes ONE short, plain finding: a generated title (no markup, cut at a word), only parts of this project as refs,
and the same advice read back from the stored chat is the same item."""
import ledger
import store

REPLY = ("I can only place the whole board, so I'm adding both fixes to your Findings list for you to do by hand in Altium:\n"
         "Next: move Y2 and the two caps in Altium, then press Done on those findings.\n\n"
         "- **Y2:** move it within 5 mm of U1 pin 4, and keep C20/C21 beside it.\n")
LONG = ("Next: approve the R11 card, then press **Draw in Altium** on the Schematic page (or redraw it by hand, or tell me to draw it).\n\n"
        "{{ref:R11}} holds PB2/BOOT1 low {{src:X.pdf|At startup}}. Whether DFU also needs a pull-up on PA10: unknown. See S4-08-chat.jpg.")


def _parts(project, refs):
    import json
    with open(store.pdir(project) / "bom-log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"line": "L1", "changes": {"refs": refs}}) + "\n")


def test_title_is_short_plain_and_not_the_chat_sentence(empty):
    it = ledger.track_message(empty, REPLY)
    assert not it["title"].startswith("I can only")
    assert "Findings list" not in it["title"] and len(it["title"]) <= 95
    assert "Y2" in it["title"] or "caps" in it["title"]
    it = ledger.track_message(empty, LONG)
    assert "**" not in it["title"] and "{{" not in it["title"] and not it["title"].startswith("Next")
    assert "**" not in it["detail"] and "{{" not in it["detail"] and "\n" in it["detail"]


def test_same_advice_from_stored_chat_is_one_item(empty):
    a = ledger.track_message(empty, REPLY)
    b = ledger.track_message(empty, REPLY + "\n\nNot done: Placing a part next to a pin. Instead: move it.", source="agent (earlier chat)", live=False)
    assert a["id"] == b["id"] and len(ledger.load(empty)["items"]) == 1


def test_old_row_is_rewritten_in_place_not_doubled(empty):
    # the live text already carries the "(Not applied: ...)" paragraph (serve.py adds it before annotate_reply); the stored chat adds the Tracked line
    live = LONG + "\n\n(Not applied: changed while the agent worked, left as they are.)"
    old = ledger.add(empty, "msg:" + __import__("hashlib").sha1(live.encode()).hexdigest()[:14], "hand_step", "Next: approve the R11 card, then press **Draw in Altium** on the Sc",
                     "x", extra={"refs": ["PA10", "R11"]})
    stored = live + "\n\nTracked on your Findings list: F-001. Press Done there when you have done it and the tool checks the file again."
    ledger.track_message(empty, stored, live=False)
    items = ledger.load(empty)["items"]
    assert len(items) == 1 and items[0]["id"] == old["id"]
    assert "**" not in items[0]["title"] and not items[0]["title"].startswith("Next")


def test_refs_are_parts_of_the_project_only(empty):
    _parts(empty, ["R11", "Y2", "C20"])
    it = ledger.track_message(empty, LONG + " Move Y2 by hand in Altium.")
    assert it["refs"] == ["R11", "Y2"]


def test_closed_item_does_not_come_back_from_a_second_reply(empty):
    a = ledger.track_message(empty, "Here is what to do.\n\nMove C3 0.5 mm from U1 in Altium, then press Done.")
    ledger.track_message(empty, "Here is a different opener.\n\nMove C3 0.5 mm from U1 in Altium, then press Done.", live=False)
    assert len(ledger.load(empty)["items"]) == 1
    doc = ledger.load(empty)
    doc["items"][0]["state"] = "closed"
    ledger._save(empty, doc)
    ledger.track_message(empty, "Here is a different opener.\n\nMove C3 0.5 mm from U1 in Altium, then press Done.", live=False)
    ledger.view(empty)
    items = ledger.load(empty)["items"]
    assert len(items) == 1 and items[0]["state"] == "closed" and items[0]["id"] == a["id"]
    ledger.track_message(empty, "Here is a different opener.\n\nMove C3 0.5 mm from U1 in Altium, then press Done.", live=True)
    assert ledger.load(empty)["items"][0]["state"] == "open"        # a live reply: the finding is back, as add() does for its own key


def test_step_ending_in_press_done_keeps_its_action(empty):
    it = ledger.track_message(empty, "Here's what to do next.\n\nMove C3 0.5 mm from U1 in Altium, then press Done.")
    assert it["title"].startswith("Move C3") and "Done" not in it["title"]


def test_title_names_the_parts_when_known(empty):
    _parts(empty, ["C3", "U1", "R1"])
    it = ledger.track_message(empty, "Move it 2 mm away in Altium, then press Done once C3 and U1 are clear of PA10.")
    assert it["title"].startswith("Move it 2 mm away") and it["title"].endswith("(C3, U1)") and len(it["title"]) <= 90


def test_title_parts_come_from_the_steps_only(empty):
    _parts(empty, ["C3", "U1", "D1", "J1"])
    it = ledger.track_message(empty, "Move C3 away from U1 in Altium, then press Done.\n\nNot verified: D1 and J1.")
    assert "C3" in it["title"] and "D1" not in it["title"] and "J1" not in it["title"]
    assert "D1" in it["refs"] and "J1" in it["refs"]        # refs keep every part of the reply


def test_agent_tracked_items_are_not_counted_twice(empty):
    a = ledger.add(empty, "k1", "hand_step", "Y2: move within 5 mm of U1 pin 4", "", source="agent")
    b = ledger.add(empty, "k2", "hand_step", "U1 pins 24 and 9: cap within 3 mm", "", source="agent")
    applied = [f"ledger.track:{a['id']}", f"ledger.track:{b['id']}"]
    text, ids = ledger.annotate_reply(empty, "Move Y2 and the two caps by hand in Altium, then press Done.", applied)
    assert ids == [a["id"], b["id"]] and len(ledger.load(empty)["items"]) == 2
    assert text.count(a["id"]) == 1 and text.count(b["id"]) == 1 and text.index(a["id"]) < text.index(b["id"])      # each once, by its words (E2E 21/12)
    # the stored-chat path: a record whose turn applied ledger.track makes no reply-level item
    import json
    (store.pdir(empty) / "chats").mkdir(exist_ok=True)
    rec = {"role": "agent", "text": text, "applied": applied}
    (store.pdir(empty) / "chats" / "c.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
    ledger.backfill(empty)
    assert len(ledger.load(empty)["items"]) == 2
    # without a structured ledger.track a plain sentence is no finding (E2E T06)
    ledger.annotate_reply(empty, "Move C9 by hand in Altium, then press Done.", [])
    assert len(ledger.load(empty)["items"]) == 2
