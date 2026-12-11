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
