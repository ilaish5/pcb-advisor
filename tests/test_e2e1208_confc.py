"""Batch C (WIN-RUN 11/12 afternoon): confusion points and W15/W19. Offline."""
import json

import pin_decisions
import readiness
import store


def _manifest(project):
    import workspace
    p = store.pdir(project) / "exports" / f"{workspace.safe_name(project)}_order_manifest.json"
    return json.loads(p.read_text(encoding="utf-8"))


def test_w19_made_anyway_belongs_to_the_board_it_was_made_on(empty, monkeypatch):
    monkeypatch.setattr(readiness, "board_open", lambda p: "x")       # something to say, so the manifest is written
    monkeypatch.setattr(readiness, "check_id", lambda p: "board-A")
    rec = {"ts": "t", "check_id": "board-A", "reject": 96, "open_by_rule": {}}
    pin_decisions.write_manifest(empty, made_anyway=rec)
    assert _manifest(empty)["made_anyway"]["check_id"] == "board-A"
    pin_decisions.write_manifest(empty)                       # same board, no new record: it stays
    assert _manifest(empty)["made_anyway"] == rec
    monkeypatch.setattr(readiness, "check_id", lambda p: "board-B")       # the board changed (clean now)
    pin_decisions.write_manifest(empty)
    assert not _manifest(empty).get("made_anyway")


# ---- W15 / confusion 8: Check board re-measures the placement findings on the board as it is now
def _board_checked(monkeypatch, ledger, sha, warns, measured=("C11", "U1")):
    monkeypatch.setattr(ledger, "_pcb_sha", lambda p: sha)
    monkeypatch.setattr(ledger, "_drc_record", lambda p: {"pcb_sha256": sha, "drc": {"complete": True, "total": 0, "rules": {}}})
    monkeypatch.setattr(ledger, "_placement_now", lambda p: (list(warns), set(measured)))


def test_w15_check_board_closes_and_updates_placement_findings(empty, monkeypatch):
    import ledger
    far = "C11 is 6.7 mm from U1 pin 9 (VDD): the practice asks 3 mm"
    ledger.sync_placement(empty, [far])
    assert [i["state"] for i in ledger.load(empty)["items"]] == ["open"]
    # moved farther: the finding shows the new distance
    _board_checked(monkeypatch, ledger, "s1", ["C11 is 9.1 mm from U1 pin 9 (VDD): the practice asks 3 mm"])
    items = ledger.view(empty)["items"]
    assert len(items) == 1 and items[0]["state"] == "open" and "9.1 mm" in items[0]["title"]
    # moved within the limit: the board check closes it, no "Check again" per finding
    _board_checked(monkeypatch, ledger, "s2", [])
    items = ledger.view(empty)["items"]
    assert items[0]["state"] == "closed"


def test_w15_a_practice_found_only_on_the_board_now_becomes_a_finding(empty, monkeypatch):
    import ledger
    _board_checked(monkeypatch, ledger, "s1", ["C18 is 6.0 mm from U1 pin 22 (VCAP1): the practice asks 3 mm"])
    items = ledger.view(empty)["items"]
    assert len(items) == 1 and "C18" in items[0]["title"] and items[0]["kind"] == "placement"


def test_w15_a_part_that_cannot_be_measured_keeps_its_finding(empty, monkeypatch):
    import ledger
    ledger.sync_placement(empty, ["C11 is 6.7 mm from U1 pin 9 (VDD): the practice asks 3 mm"])
    _board_checked(monkeypatch, ledger, "s2", [], measured=("U1",))
    assert ledger.view(empty)["items"][0]["state"] == "open"


def test_w15_the_measurement_runs_once_per_board_file_even_when_it_fails(empty, monkeypatch):
    import ledger
    n = []

    def boom(p):
        n.append(1)
        raise OSError("unreadable")
    _board_checked(monkeypatch, ledger, "s1", [])
    monkeypatch.setattr(ledger, "_placement_now", boom)
    ledger.view(empty)
    ledger.view(empty)
    assert len(n) == 1                                    # not again on every poll
    _board_checked(monkeypatch, ledger, "s2", [])
    monkeypatch.setattr(ledger, "_placement_now", boom)
    ledger.view(empty)
    assert len(n) == 2                                    # a new board file is measured again


def test_w15_a_file_saved_during_the_measurement_is_not_labelled_with_the_old_sha(empty, monkeypatch):
    import ledger
    ledger.sync_placement(empty, ["C11 is 6.7 mm from U1 pin 9 (VDD): the practice asks 3 mm"])
    shas = iter(["s1", "s2", "s2", "s2", "s2", "s2", "s2"])        # Altium saved between the two reads
    monkeypatch.setattr(ledger, "_pcb_sha", lambda p: next(shas))
    monkeypatch.setattr(ledger, "_drc_record", lambda p: {"pcb_sha256": "s1", "drc": {"complete": True, "total": 0, "rules": {}}})
    monkeypatch.setattr(ledger, "_placement_now", lambda p: ([], {"C11", "U1"}))
    ledger.refresh_placement(empty)
    it = ledger.load(empty)["items"][0]
    assert it["state"] == "open" and ledger.load(empty).get("placement_synced") != "s1"


# ---- confusion 2: the readiness the page reads carries the Make anyway record; the words are made from it
def test_c2_summary_carries_the_make_anyway_record(empty, monkeypatch):
    rec = {"ts": "t", "check_id": "A", "reject": 3, "open_by_rule": {"Minimum Solder Mask Sliver": 3}}
    monkeypatch.setattr(readiness, "override_current", lambda p: rec)
    monkeypatch.setattr(readiness, "unchecked_override_current", lambda p: {"ts": "t2", "code": "x", "reason": "no Un-Routed Net rule"})
    ma = readiness.summary(empty)["made_anyway"]
    assert ma["reject"] == {"count": 3, "open_by_rule": {"Minimum Solder Mask Sliver": 3}, "ts": "t"}
    assert ma["unchecked"]["reason"] == "no Un-Routed Net rule"
    monkeypatch.setattr(readiness, "override_current", lambda p: None)
    monkeypatch.setattr(readiness, "unchecked_override_current", lambda p: None)
    assert readiness.summary(empty)["made_anyway"] is None


# ---- confusion 10: "unsaved changes" says how to clear it, and the bridge can save the open board in one click
def test_c10_unsaved_refusal_says_how_to_clear_it_and_offers_the_save(monkeypatch):
    from altium import bridge
    exc = bridge.unsaved_error("Altium refused a step: the board is open in Altium with unsaved changes; save or close it first. Nothing was changed (last step: PCBCHECK)")
    assert exc.save_offer is True
    assert "Ctrl+S" in str(exc) and "Save in Altium" in str(exc)
    assert str(exc).count("Ctrl+S") == 1


def test_c10_a_failed_step_body_carries_the_save_offer(empty):
    import serve
    from altium import bridge
    exc = bridge.unsaved_error("The board is open in Altium with unsaved changes. Nothing was changed.")
    code, body = serve._step_failed(empty, "s", "place", [], "altium.place_pcb", exc, False)
    assert code == 400 and body["save_offer"] is True and "Ctrl+S" in body["error"]
    code, body = serve._step_failed(empty, "s", "place", [], "altium.place_pcb", bridge.BridgeError("other"), False)
    assert "save_offer" not in body


def test_c10_save_board_call_shape(monkeypatch, tmp_path):
    from altium import bridge
    pcb, prj = tmp_path / "b.PcbDoc", tmp_path / "p.PrjPcb"
    pcb.write_bytes(b"x")
    calls = []

    def fake(cmds, *a, **k):
        calls.append(list(cmds))
        if any(c[0] == "SAVE" for c in cmds):
            pcb.write_bytes(b"saved")          # the file changes, as a real save does
        return [f"docstate open modified={0 if saved() else 1} {pcb}"] if any(c[0] == "DOCSTATE" for c in cmds) else []
    saved = lambda: any(any(c[0] == "SAVE" for c in cs) for cs in calls)
    monkeypatch.setattr(bridge, "run_commands", fake)
    monkeypatch.setattr(bridge, "_linked", lambda project: prj)
    monkeypatch.setattr(bridge, "_project_pcb", lambda project: pcb)
    assert bridge.save_board("x") == [pcb.name]
    assert calls[0] == [("PROJECT", str(prj)), ("DOCSTATE", str(pcb))]
    assert calls[1] == [("PROJECT", str(prj)), ("SAVE", str(pcb))]
    assert calls[2][1] == ("DOCSTATE", str(pcb))


def test_c10_save_board_with_nothing_to_save_says_so(monkeypatch, tmp_path):
    from altium import bridge
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"x")
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, *a, **k: [f"docstate open modified=0 {pcb}"])
    monkeypatch.setattr(bridge, "_linked", lambda project: tmp_path / "p.PrjPcb")
    monkeypatch.setattr(bridge, "_project_pcb", lambda project: pcb)
    assert bridge.save_board("x") == []


# ---- confusion 6: the last Place answer survives a reload (one source: the board log record of the step)
def test_c6_last_place_answer_is_in_the_model_after_the_step(empty):
    import board_results
    body = {"placed": ["C1", "C2"], "summary": "Placed 2 parts.", "warnings": ["C1 is far", "J1 not on the left edge"],
            "warning_items": [{"kind": "decap_distance", "text": "C1 is far"}, {"kind": "requirement", "text": "J1 not on the left edge"}]}
    board_results.record(empty, "place", body)
    lp = board_results._model(empty, {})["last_place"]
    assert lp["summary"] == "Placed 2 parts." and lp["warning_items"][1]["kind"] == "requirement" and lp["warnings"][0] == "C1 is far"
    assert lp["ts"]
    board_results.record(empty, "place", {}, ok=False, error="Altium refused")       # a failed attempt never replaces the last good answer
    assert board_results._model(empty, {})["last_place"]["summary"] == "Placed 2 parts."


def test_c6_no_place_no_key(empty):
    import board_results
    assert board_results._model(empty, {}) == {}


# ---- confusion 3: after Generate wrote the Gerbers again, the zip row no longer says "saved after these Gerbers"
def test_c3_zip_row_follows_the_gerbers_on_disk_after_generate(empty, tmp_path):
    import os

    import jlc_upload
    import lineage
    import project as project_mod
    from test_jlc_upload import _altium
    out = _altium(tmp_path, empty)
    pcb = out.parent / "board.PcbDoc"
    pcb.write_bytes(b"pcb")
    meta = project_mod.load_meta(empty)
    meta["altium"]["pcb_file"] = str(pcb)
    project_mod.save_meta(empty, meta)
    newest = max(f.stat().st_mtime for f in out.rglob("*") if f.is_file())
    os.utime(pcb, (newest + 600, newest + 600))
    jlc_upload.gerber_zip(empty)
    name = f"{empty}_gerbers.zip"
    assert "saved after" in lineage.by_name(empty)[name]["reasons"][0]
    for g in out.rglob("*"):                        # Generate in Altium: every Gerber written again, after the save
        if g.is_file():
            g.write_bytes(g.read_bytes() + b"\n")
            os.utime(g, (newest + 1200, newest + 1200))
    row = lineage.by_name(empty)[name]
    assert row["status"] == "stale"                 # the zip itself is still the old one: Make again
    assert not any("saved after" in r for r in row["reasons"]) and not row.get("needs_generate")
    # the student also saved the board after the zip, then Generate ran: the PcbDoc "changed since" is no reason to Generate again
    pcb.write_bytes(b"pcb edited")
    os.utime(pcb, (newest + 900, newest + 900))
    row = lineage.by_name(empty)[name]
    assert any("changed since" in r for r in row["reasons"]) and not row.get("needs_generate")
    import model
    ex = {e["name"]: e for e in model.build(empty)["exports"]}
    assert not ex[name]["lineage"].get("needs_generate")
