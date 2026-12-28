"""W35 / W36 / F-I(a): the order note reads the via mask from the Gerbers and lists every record by id."""
import order_note
import store

HEAD = "%FSLAX24Y24*%\n%MOMM*%\n%ADD10C,0.800*%\n%ADD11C,0.400*%\nD10*\n"


def _gerber(points, ap="D10"):
    body = "".join(f"X{int(round(x * 10000))}Y{int(round(y * 10000))}D03*\n" for x, y in points)
    return HEAD + ap + "*\n" + body + "M02*\n"


VIAS = [{"x_mm": 10.0, "y_mm": 10.0}, {"x_mm": 20.0, "y_mm": 10.0}, {"x_mm": 30.0, "y_mm": 10.0}]


def test_via_with_a_mask_opening_is_open_and_the_others_are_tented():
    top_cu = _gerber([(10, 10), (20, 10), (30, 10)])
    top_mask = _gerber([(20, 10)])                      # one opening, at the second via
    bottom_mask = _gerber([])                           # no opening: all tented
    t = order_note.tenting(VIAS, top_mask, bottom_mask, top_cu)
    assert t["aligned"] and t["top"] == {"open": 1, "tented": 2} and t["bottom"] == {"open": 0, "tented": 3}


def test_a_missing_mask_file_is_not_read_never_tented():
    t = order_note.tenting(VIAS, None, _gerber([]), _gerber([(10, 10), (20, 10), (30, 10)]))
    assert t["top"] is None and t["bottom"] == {"open": 0, "tented": 3}
    assert "not read" in order_note._tent_line(t, 3)


def test_a_gerber_origin_that_does_not_match_claims_nothing():
    t = order_note.tenting(VIAS, _gerber([(20, 10)]), _gerber([]), _gerber([(110, 110)]))
    assert t["aligned"] is False and t["top"] is None
    assert "not determined" in order_note._tent_line(t, 3)


def test_note_lists_every_finding_risk_and_requirement_by_id(empty):
    import ledger
    ledger.add(empty, "k1", "hand_step", "Tent the vias", detail="d")
    ledger.add(empty, "k2", "hand_step", "Check the antenna keep-out")
    idea = store.load_idea(empty)
    idea["agreed"] = [{"topic": "size", "text": "45 x 35 mm"}]
    store.save_idea(empty, idea)
    text = order_note.build(empty, {"layers": 2, "vias": 3, "tenting": order_note.tenting(
        VIAS, _gerber([(20, 10)]), _gerber([]), _gerber([(10, 10), (20, 10), (30, 10)])), "notes": ["x"]})
    for it in ledger.view(empty)["items"]:
        assert it["id"] in text and it["title"] in text
    assert "size: 45 x 35 mm" in text and "Copper layers: 2" in text and "1 open" in text.replace("1 open", "1 open")
    assert "Via mask (tenting), 3 vias" in text and "top: 2 tented, 1 open" in text
    p = order_note.write(empty, {"layers": 2, "notes": []})
    assert p.name.endswith("_order-note.md") and p.read_text(encoding="utf-8").startswith("# Order note")
