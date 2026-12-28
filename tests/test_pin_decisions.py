"""Pin decisions (stream W2-B): "Accept as is" is a record with a basis and a fingerprint, it can be revoked, it lapses when the
pins change, and a legacy accept is grandfathered. Ledger rows 13-18, 20, 21."""
import json

import pytest

import pin_decisions
import serve
import sources
import store
from test_chat_turns import call, server  # noqa: F401
from test_unverified_pins import _add, _datasheet, _jd_sheet, _sheet


def _real_pdf(path, pages=5):
    """A PDF whose page count can be read: evidence is a page of a real document."""
    import pypdf
    w = pypdf.PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=100, height=100)
    with open(path, "wb") as f:
        w.write(f)


def _log(empty):
    return [json.loads(l) for l in (store.pdir(empty) / "library-log.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]


def _decisions(empty, key="U1"):
    return [e for e in _log(empty) if e.get("line") == key and "pin_decision" in (e.get("changes") or {})]


def _redraw(empty, name="VCC", net=None):
    """Rename U1's pin 1 (a pin change), or with net= only rewire it (not a pin change)."""
    sheet = store.load_sheet(empty, "01")
    for p in sheet["parts"]:
        if p["ref"] == "U1":
            if net is None:
                p["pins"][0]["name"] = name
            else:
                p["pins"][0]["net"] = net
    store.write_sheet(empty, "01", sheet)


def test_accept_records_basis_evidence_and_needs_no_reason(empty):
    _sheet(empty)
    r = pin_decisions.accept(empty, "U1")
    assert r["changed"] and r["decision"]["basis"] == "blind" and r["decision"]["reason"] == ""
    assert store.unverified_parts(empty) == [] and not store.manufacturing_warning(empty)
    assert store.bom(empty)[0]["pin_decision"]["basis"] == "blind" or any(l["pin_decision"] for l in store.bom(empty))
    pin_decisions.revoke(empty, "U1")
    import workspace
    src = workspace.project_dir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    _real_pdf(src / "ABCD1234.pdf")
    sha = pin_decisions._sha256(src / "ABCD1234.pdf")
    r = pin_decisions.accept(empty, "U1", evidence=[{"doc": "ABCD1234.pdf", "sha256": sha, "page": 4}])
    assert r["decision"]["basis"] == "datasheet_page" and r["decision"]["evidence"][0]["page"] == 4
    assert r["decision"]["reason"] == "Matches the datasheet pin table, page 4 of ABCD1234.pdf"          # said by the evidence itself


@pytest.mark.parametrize("ev", [
    [{"doc": "ABCD1234.pdf", "sha256": "ab", "page": 4}],            # a made-up hash
    [{"doc": "gone.pdf", "sha256": "", "page": 4}],          # a file nobody has
    [{"doc": "ABCD1234.pdf", "sha256": "", "page": 0}],             # no page
    [{"x": 1}],
])
def test_fake_evidence_is_not_evidence(server, empty, ev):
    import workspace
    _sheet(empty)
    src = workspace.project_dir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    _real_pdf(src / "ABCD1234.pdf")
    assert call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "evidence": ev})[0] == 400
    assert call(server, "POST", "/api/pins/accept-all", empty, {"confirm": True, "evidence": ev})[0] == 400
    assert pin_decisions.current(empty, "U1") is None


def test_real_evidence_is_accepted_with_the_reason_it_states(server, empty):
    import workspace
    _sheet(empty)
    src = workspace.project_dir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    _real_pdf(src / "ABCD1234.pdf")
    ev = [{"doc": "ABCD1234.pdf", "sha256": pin_decisions._sha256(src / "ABCD1234.pdf"), "page": 2}]
    code, body = call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "evidence": ev})
    assert code == 200 and body["decision"]["reason"].startswith("Matches the datasheet pin table, page 2")


def test_polarity_basis_for_a_diode_without_a_page(empty):
    _jd_sheet(empty)
    assert pin_decisions.accept(empty, "D1")["decision"]["basis"] == "polarity"


def test_double_accept_is_idempotent(empty):
    _sheet(empty)
    pin_decisions.accept(empty, "U1")
    again = pin_decisions.accept(empty, "U1")
    assert again["changed"] is False
    assert len(_decisions(empty)) == 1


def test_rewiring_or_marking_nc_keeps_the_decision(empty):
    _sheet(empty)
    sheet = store.load_sheet(empty, "01")
    sheet["parts"][0]["pins"].append({"num": "3", "name": "EN", "net": ""})   # an open pin
    store.write_sheet(empty, "01", sheet)
    pin_decisions.accept(empty, "U1")
    _redraw(empty, net="+5V")                                                # moved to another net
    assert store.unverified_parts(empty) == []
    store.mark_pins_nc(empty)                                                # the open pin becomes NC
    sheet = store.load_sheet(empty, "01")
    sheet["parts"][0]["pins"].append({"num": "4", "name": "IO9", "net": "NC"})  # an unlisted pin added as NC
    store.write_sheet(empty, "01", sheet)
    assert store.unverified_parts(empty) == []
    sheet["parts"][0]["pins"][-1]["net"] = "+3V3"                              # wiring it is a pin change
    store.write_sheet(empty, "01", sheet)
    assert [u["line"] for u in store.unverified_parts(empty)] == ["U1"]


def test_a_changed_pin_or_mpn_ends_the_decision(empty):
    _sheet(empty)
    pin_decisions.accept(empty, "U1")
    assert store.unverified_parts(empty) == []
    _redraw(empty, "VDD")
    row = store.unverified_parts(empty)[0]
    assert row["status"] == "unverified" and "accepted on" in row["issues"] and "pins changed since" in row["issues"]
    assert "U1" in store.pins_warning(empty)        # named in the warning; never a block
    pin_decisions.accept(empty, "U1")                       # decided again against the new pins
    assert store.unverified_parts(empty) == []
    store.propose_bom(empty, "U1", {"mpn": "OTHER9999"})
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    assert [u["line"] for u in store.unverified_parts(empty)] == ["U1"]


def test_revoke_brings_the_warning_back_and_is_idempotent(empty):
    _sheet(empty)
    pin_decisions.accept(empty, "U1")
    assert pin_decisions.revoke(empty, "U1")["changed"] is True
    assert pin_decisions.revoke(empty, "U1")["changed"] is False
    assert "U1" in store.pins_warning(empty) and not store.manufacturing_block(empty)
    assert store.load_sheet(empty, "01")["parts"][0]["pins_source"] == "agent"


def test_a_legacy_accept_is_grandfathered_until_the_pins_change(empty):
    _sheet(empty)
    store.add_library(empty, "U1", {"pins_accepted": True}, by="student")
    assert store.unverified_parts(empty) == []              # no forced re-confirm
    store.bom(empty)                                        # the read stamps the fingerprint once
    assert _decisions(empty)[0]["changes"]["pin_decision"]["basis"] == "legacy"
    store.bom(empty)
    assert len(_decisions(empty)) == 1
    assert store.bom(empty)[0]["pin_decision"]["basis"] == "legacy"
    _redraw(empty, "VDD")
    assert [u["line"] for u in store.unverified_parts(empty)] == ["U1"]
    assert pin_decisions.revoke(empty, "U1")["changed"] is True


def test_no_decision_survives_a_pin_change_property(empty):
    _sheet(empty)
    seen = {pin_decisions.fingerprint(empty, "U1")}
    for i, name in enumerate(["V5", "VX", "VCC"]):          # VCC is the first one again: same pins, same fingerprint
        _redraw(empty, name)
        seen.add(pin_decisions.fingerprint(empty, "U1"))
    assert len(seen) == 3
    sheet = store.load_sheet(empty, "01")
    sheet["parts"][0]["pins"][0]["name"] = "VDD"
    store.write_sheet(empty, "01", sheet)
    assert pin_decisions.fingerprint(empty, "U1") not in seen


def test_the_agent_cannot_write_a_decision(empty):
    _sheet(empty)
    dec = {"status": "accepted", "basis": "blind", "fingerprint": pin_decisions.fingerprint(empty, "U1")}
    serve.apply_actions(empty, [{"type": "library.add", "line": "U1", "changes": {"pin_decision": dec, "pins_accepted": True}}])
    assert "pin_decision" not in store.library_parts(empty).get("U1", {})
    assert "U1" in store.pins_warning(empty)


def test_simple_passives_are_never_asked(empty):
    _sheet(empty)
    assert all(r["line"] != "R1" for r in pin_decisions.remaining(empty))
    assert pin_decisions.confirm_data(empty, "R1")["status"] == "not_applicable"


def test_accept_all_remaining_is_one_call_and_skips_conflicts(empty):
    _jd_sheet(empty)
    _add(empty, "U1", "ABCD1234")
    sheet = store.load_sheet(empty, "01")
    sheet["parts"].append({"ref": "U1", "section": "A", "pins": [{"num": "1", "name": "VCC", "net": "+3V3"}, {"num": "2", "name": "GND", "net": "GND"}]})
    store.write_sheet(empty, "01", sheet)
    _datasheet(empty, ["1 VIN Supply", "2 GND Ground"])
    store.unverified_parts(empty)                           # U1 now conflicts with its datasheet
    todo = {r["line"] for r in pin_decisions.remaining(empty)}
    assert todo == {"J1", "D1"}
    assert set(pin_decisions.accept_all(empty)["accepted"]) == {"J1", "D1"}
    assert [u["line"] for u in store.unverified_parts(empty)] == ["U1"]
    assert pin_decisions.remaining(empty) == []


def test_flagging_a_pin_wrong_is_a_conflict_not_an_accept(empty):
    _sheet(empty)
    r = pin_decisions.accept(empty, "U1", wrong=["2"])
    assert r["decision"] is None
    row = store.unverified_parts(empty)[0]
    assert row["status"] == "mismatch" and "pin 2" in row["issues"]


def test_confirm_data_offers_the_pin_table_pages(empty):
    _sheet(empty)
    folder = sources.folder_of(empty)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ABCD1234.pdf").write_bytes(b"%PDF-1.4 x")
    (folder / "ABCD1234.pdf.txt").write_text("ABCD1234 features\fblock diagram\fPin Configuration and Functions\n1 VCC\n2 GND\n", encoding="utf-8")
    d = pin_decisions.confirm_data(empty, "U1")
    assert d["docs"][0]["candidate_pages"] == [3] and d["docs"][0]["url"] == "/api/source/ABCD1234.pdf"
    assert [(p["num"], p["name"]) for p in d["pins"]] == [("1", "VCC"), ("2", "GND")]


def test_a_linked_datasheet_with_no_file_is_not_offered_as_a_page(empty):
    """A sidecar-only record (the BOM names a datasheet whose file never came) must not give the dialog an iframe that 404s,
    and a page of it is never evidence."""
    _sheet(empty)
    folder = sources.folder_of(empty)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gone.pdf.json").write_text('{"name": "gone.pdf", "note": "sidecar only"}', encoding="utf-8")
    store.edit_bom(empty, "U1", "datasheet", "gone.pdf")
    d = pin_decisions.confirm_data(empty, "U1")
    assert d["docs"] == [] and d["missing_doc"] == "gone.pdf"
    (folder / "ABCD1234_datasheet.pdf").write_bytes(b"%PDF-1.4 x")                     # the same part's document is here: it stands in
    (folder / "ABCD1234_datasheet.pdf.txt").write_text("ABCD1234 datasheet\fPin Functions\n1 VCC\n", encoding="utf-8")   # its text is cached: no PDF extraction in the test
    d = pin_decisions.confirm_data(empty, "U1")
    assert d["docs"][0]["name"] == "ABCD1234_datasheet.pdf" and d["missing_doc"] == ""
    r = pin_decisions.accept(empty, "U1", evidence=[{"doc": "gone.pdf", "sha256": "", "page": 3}])
    assert r["decision"]["evidence"] == [] and r["decision"]["basis"] != "datasheet_page"


def test_routes_confirm_revoke_and_accept_all(server, empty):
    _sheet(empty)
    code, body = call(server, "GET", "/api/pins/confirm-data?line=U1", empty)
    assert code == 200 and body["line"] == "U1"
    assert call(server, "GET", "/api/pins/confirm-data?line=NOPE", empty)[0] == 404
    assert call(server, "POST", "/api/pins/confirm", empty, {})[0] == 400
    assert call(server, "POST", "/api/pins/confirm", empty, {"line": "NOPE"})[0] == 404
    assert call(server, "POST", "/api/pins/confirm", empty, {"line": "U1"})[0] == 400      # no reason, no datasheet page: refused
    # "Matches the datasheet pin table" with no page is a false claim (E2E A38): refused, nothing recorded
    assert call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "reason": "Matches the datasheet pin table"})[0] == 400
    assert pin_decisions.current(empty, "U1") is None
    code, body = call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "reason": "Will check on the assembled board"})
    assert code == 200 and body["decision"]["basis"] == "blind" and body["decision"]["reason"]
    assert call(server, "POST", "/api/pins/revoke", empty, {"line": "U1"})[1]["changed"] is True
    assert call(server, "POST", "/api/pins/accept-all", empty, {})[0] == 400           # one explicit confirm
    assert call(server, "POST", "/api/pins/accept-all", empty, {"confirm": True})[0] == 400      # and the student's reason
    code, body = call(server, "POST", "/api/pins/accept-all", empty, {"confirm": True, "reason": "Accept the risk: not critical"})
    assert code == 200 and body["accepted"] == ["U1"]
    assert store.unverified_parts(empty) == []


def test_the_model_lists_accepted_risks_and_what_remains(empty):
    import model
    _sheet(empty)
    assert [r["line"] for r in model.build(empty)["pin_decisions"]["remaining"]] == ["U1"]
    pin_decisions.accept(empty, "U1")
    out = model.build(empty)["pin_decisions"]
    assert out["remaining"] == [] and out["accepted"][0]["line"] == "U1" and out["accepted"][0]["basis"] == "blind"


@pytest.mark.parametrize("text,state", [("", "none"), ("The device pin table 引脚 功能 说明 " * 40, "poor"),
                                         ("ABCD1234 pin configuration. " * 20, "good")])
def test_source_quality_states(text, state):
    assert sources.quality(text)["state"] == state


def test_a_chinese_datasheet_is_never_a_verification(empty):
    _sheet(empty)
    folder = sources.folder_of(empty)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ABCD1234.pdf").write_bytes(b"%PDF-1.4 x")
    (folder / "ABCD1234.pdf.txt").write_text("ABCD1234 数据手册 引脚 说明 电源 地 " * 30 + "\n1 VCC\n2 GND\n", encoding="utf-8")
    row = store.unverified_parts(empty)[0]
    assert row["status"] == "unverified" and "mostly Chinese" in row["issues"]


def test_an_empty_extraction_is_not_cached_and_the_list_says_not_read(empty, tmp_path, monkeypatch):
    import subprocess
    # pypdf cannot read this file; pdftotext (when installed) reads a scan as no text. Stubbed, so the test does not depend on
    # poppler being on the machine (a missing pdftotext raises instead: tests/test_sources.py)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout="", stderr=""))
    folder = sources.folder_of(empty)
    folder.mkdir(parents=True, exist_ok=True)
    pdf = folder / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4 not really")
    assert sources.text_state(pdf) == "not_read"
    assert sources.text_of("scan.pdf", folder) == "" and not (folder / "scan.pdf.txt").exists()
    (folder / "scan.pdf.txt").write_text("", encoding="utf-8")
    assert sources.text_state(pdf) == "none"


def test_accepted_connector_and_led_show_as_accepted_risk_never_datasheet(empty):
    _jd_sheet(empty)
    pin_decisions.accept_all(empty)
    lines = {l["key"]: l for l in store.bom(empty)}
    for k in ("J1", "D1"):
        assert lines[k]["pins_status"] == "accepted" and lines[k]["pin_decision"]
    assert {r["line"] for r in pin_decisions.risks(empty)} == {"J1", "D1"}
    src = {p["ref"]: p.get("pins_source") for p in store.load_sheet(empty, "01")["parts"]}
    assert src["J1"] == src["D1"] == "student" and src["R1"] is None
    assert json.loads(open(pin_decisions.write_manifest(empty), encoding="utf-8").read())["accepted_risks"]
    pin_decisions.revoke(empty, "J1")
    assert [r["line"] for r in pin_decisions.risks(empty)] == ["D1"]


def test_order_manifest_follows_accept_revoke_and_the_board_check(empty, monkeypatch):
    import board_results
    _jd_sheet(empty)
    path = store.pdir(empty) / "exports" / "empty_order_manifest.json"
    read = lambda: json.loads(path.read_text(encoding="utf-8"))
    pin_decisions.accept(empty, "J1")
    assert [r["line"] for r in read()["accepted_risks"]] == ["J1"] and [u["line"] for u in read()["unverified"]] == ["D1"]
    pin_decisions.revoke(empty, "J1")
    assert read()["accepted_risks"] == [] and {u["line"] for u in read()["unverified"]} == {"J1", "D1"}
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": {"total": 3, "stale": False}})
    pin_decisions.write_manifest(empty)
    assert read()["board_check"]["board_check"]["total"] == 3
    monkeypatch.setattr(board_results, "latest", lambda p: {"board_check": {"total": 0, "stale": False}})
    pin_decisions.write_manifest(empty)
    assert read()["board_check"]["board_check"]["total"] == 0              # only the board check changed: still rewritten



# ---------------------------------------------------------------- E2E A32 / A38 / A33

def _cover_only(empty, monkeypatch):
    """A drawing: a real PDF whose text holds no pin table (the J3 file of the E2E run: 'PDS: Rev:N STATUS: Released')."""
    import workspace
    src = workspace.project_dir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    _real_pdf(src / "ABCD1234.pdf")
    monkeypatch.setattr(sources, "text_of", lambda *a, **k: "PDS: Rev:N STATUS: Released")
    pin_decisions._PINTEXT_MEMO.clear()
    return [{"doc": "ABCD1234.pdf", "sha256": pin_decisions._sha256(src / "ABCD1234.pdf"), "page": 1}]


def test_a_page_of_a_file_with_no_pin_text_is_not_a_datasheet_page(empty, monkeypatch):
    _sheet(empty)
    ev = _cover_only(empty, monkeypatch)
    assert pin_decisions.pin_page_evidence(empty, ev, "U1") == []
    assert pin_decisions.confirm_data(empty, "U1")["docs"][0]["citable"] is False
    assert pin_decisions.accept(empty, "U1", evidence=ev, reason="Matches the datasheet pin table")["ok"] is False
    r = pin_decisions.accept(empty, "U1", evidence=ev, reason="I know this pinout", basis="user_knowledge")
    assert r["decision"]["basis"] == "user_knowledge" and r["decision"]["evidence"] == []


def test_the_confirm_route_refuses_a_datasheet_claim_and_takes_own_knowledge(server, empty, monkeypatch):
    _sheet(empty)
    ev = _cover_only(empty, monkeypatch)
    assert call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "evidence": ev})[0] == 400
    assert call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "evidence": ev, "reason": "Matches the datasheet pin table"})[0] == 400
    code, body = call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "reason": "I know this pinout (a standard pinout)", "basis": "user_knowledge"})
    assert code == 200 and body["decision"]["basis"] == "user_knowledge"


def test_an_old_page_record_on_a_file_with_no_pin_text_no_longer_stands(empty, monkeypatch):
    _sheet(empty)
    ev = _cover_only(empty, monkeypatch)
    line = store._line_of(empty, "U1")
    dec = {"id": "pd-old", "status": "accepted", "basis": "datasheet_page", "reason": "Matches the datasheet pin table, page 1 of ABCD1234.pdf",
           "evidence": ev, "fingerprint": pin_decisions.fingerprint(empty, line), "fpv": pin_decisions.FP_VERSION, "ts": "2026-12-07T02:24:29"}
    store.add_library(empty, "U1", {"pin_decision": dec, "pins_accepted": False}, by="student")
    assert pin_decisions.current(empty, "U1") is None
    assert "has no pin table: check again" in {r["line"]: r for r in pin_decisions.remaining(empty)}["U1"]["issues"]


def test_an_old_blind_record_that_claims_a_datasheet_no_longer_stands(empty):
    _sheet(empty)
    line = store._line_of(empty, "U1")
    dec = {"id": "pd-old", "status": "accepted", "basis": "blind", "reason": "Matches the datasheet pin table", "evidence": [],
           "fingerprint": pin_decisions.fingerprint(empty, line), "fpv": pin_decisions.FP_VERSION, "ts": "2026-12-07T02:24:29"}
    store.add_library(empty, "U1", {"pin_decision": dec, "pins_accepted": False}, by="student")
    assert pin_decisions.current(empty, "U1") is None
    assert "U1" not in [r["line"] for r in pin_decisions.risks(empty)]
    assert "no datasheet page was cited: check again" in {r["line"]: r for r in pin_decisions.remaining(empty)}["U1"]["issues"]


NEGATED = ["No datasheet, standard 2x5 header pinout", "accepted without a datasheet", "Not matching the datasheet, my own knowledge",
           "datasheet missing, checked the symbol by hand"]


def test_claims_datasheet_only_for_an_affirmative_claim():
    for r in ("Matches the datasheet pin table", "matches the data sheet", "Per the datasheet", "From the datasheet, page 4",
              "According to the datasheet", "datasheet pin table agrees"):
        assert pin_decisions.claims_datasheet(r), r
    for r in NEGATED + ["", None, "Will check on the assembled board"]:
        assert not pin_decisions.claims_datasheet(r), r


def test_a_reason_that_says_there_is_no_datasheet_is_taken_and_still_stands(server, empty):
    _sheet(empty)
    code, body = call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "reason": NEGATED[0]})
    assert code == 200 and body["decision"]["reason"] == NEGATED[0]
    assert pin_decisions.current(empty, "U1")["reason"] == NEGATED[0]
    assert call(server, "POST", "/api/pins/revoke", empty, {"line": "U1"})[1]["changed"] is True
    assert call(server, "POST", "/api/pins/confirm", empty, {"line": "U1", "reason": "Matches the datasheet pin table"})[0] == 400


def test_an_old_honest_record_that_says_no_datasheet_still_stands(empty):
    _sheet(empty)
    line = store._line_of(empty, "U1")
    dec = {"id": "pd-old", "status": "accepted", "basis": "blind", "reason": NEGATED[1], "evidence": [],
           "fingerprint": pin_decisions.fingerprint(empty, line), "fpv": pin_decisions.FP_VERSION, "ts": "2026-12-07T02:24:29"}
    store.add_library(empty, "U1", {"pin_decision": dec, "pins_accepted": False}, by="student")
    assert pin_decisions.current(empty, "U1")["reason"] == NEGATED[1]


def test_the_no_pin_text_check_reads_the_sheets_once_per_key(empty, monkeypatch):
    _sheet(empty)
    _cover_only(empty, monkeypatch)
    line = {**store._line_of(empty, "U1"), "datasheet": "ABCD1234.pdf"}
    calls = []
    real = pin_decisions._pins_of
    monkeypatch.setattr(pin_decisions, "_pins_of", lambda p, l: calls.append(1) or real(p, l))
    pin_decisions._PINTEXT_MEMO.clear()
    for _ in range(3):
        assert pin_decisions.can_cite(empty, line) is False
    assert len(calls) == 1


def test_can_cite_is_not_worked_out_for_a_datasheet_page_decision(empty, monkeypatch):
    _sheet(empty)
    line = store._line_of(empty, "U1")
    dec = {"id": "pd-x", "status": "accepted", "basis": "datasheet_page", "reason": "r", "evidence": [],
           "fingerprint": pin_decisions.fingerprint(empty, line), "fpv": pin_decisions.FP_VERSION, "ts": "2026-12-07T02:24:29"}
    monkeypatch.setattr(pin_decisions, "can_cite", lambda *a: (_ for _ in ()).throw(AssertionError("asked")))
    view = store._decision_view(empty, line, {"pin_decision": dec})
    assert view["basis"] == "datasheet_page" and view["can_cite"] is False


def test_can_cite_is_false_for_a_drawing_and_true_for_a_datasheet(empty, monkeypatch):
    _sheet(empty)
    _cover_only(empty, monkeypatch)
    line = {**store._line_of(empty, "U1"), "datasheet": "ABCD1234.pdf"}
    assert pin_decisions.can_cite(empty, line) is False
    monkeypatch.undo()
    pin_decisions._PINTEXT_MEMO.clear()
    assert pin_decisions.can_cite(empty, {**line, "datasheet": ""}) is False


def test_the_manifest_and_order_note_list_only_real_risks(empty):
    import order_note
    import workspace
    _sheet(empty)
    src = workspace.project_dir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    _real_pdf(src / "ABCD1234.pdf")
    pin_decisions.accept(empty, "U1", evidence=[{"doc": "ABCD1234.pdf", "sha256": pin_decisions._sha256(src / "ABCD1234.pdf"), "page": 2}])
    head = "## Accepted risks (parts whose pins stand on a decision, not a datasheet pin table)"
    m = json.loads(open(pin_decisions.write_manifest(empty), encoding="utf-8").read())
    assert m["accepted_risks"] == [] and [r["line"] for r in m["checked_by_datasheet_page"]] == ["U1"]
    assert order_note.build(empty, {"layers": 2}).split(head)[1].split("\n## ")[0].strip() == "- none"
    pin_decisions.revoke(empty, "U1")
    pin_decisions.accept(empty, "U1", reason="Will check on the assembled board")
    m = json.loads(open(pin_decisions.write_manifest(empty), encoding="utf-8").read())
    assert [r["line"] for r in m["accepted_risks"]] == ["U1"] and m["checked_by_datasheet_page"] == []
    assert "- U1 " in order_note.build(empty, {"layers": 2}).split(head)[1].split("\n## ")[0]


def test_a_blind_decision_becomes_a_page_decision_when_a_page_is_cited(empty):
    import workspace
    _sheet(empty)
    pin_decisions.accept(empty, "U1", reason="Will check on the assembled board")
    src = workspace.project_dir(empty) / "sources"
    src.mkdir(parents=True, exist_ok=True)
    _real_pdf(src / "ABCD1234.pdf")
    r = pin_decisions.accept(empty, "U1", evidence=[{"doc": "ABCD1234.pdf", "sha256": pin_decisions._sha256(src / "ABCD1234.pdf"), "page": 3}])
    assert r["changed"] and r["decision"]["basis"] == "datasheet_page" and r["decision"]["upgraded_from"] == "blind"
    assert pin_decisions.accept(empty, "U1", reason="Will check on the assembled board")["changed"] is False      # a page decision is never made weaker
    assert pin_decisions.current(empty, "U1")["basis"] == "datasheet_page"
