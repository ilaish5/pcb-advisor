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
    assert not any("saved after" in r for r in row["reasons"])
