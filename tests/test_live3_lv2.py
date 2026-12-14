"""Live check 14/12 (C2-C5): the Place question comes first, the poll never piles up or redraws the drawing per progress event,
the last route result is on the Layout page, and the Place chip is tied to Findings."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
PREV = (ROOT / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def test_c5_poll_never_overlaps_and_history_does_not_redraw_each_event():
    poll = PREV[PREV.index("function pvPollStart("):PREV.index("function pvPollStop(")]
    assert "if (pvPollBusy) return;" in poll and "finally { pvPollBusy = false; }" in poll
    assert poll.index("if (pvPollBusy) return;") < poll.index("api('/api/altium/step-status'")
    assert "pvRedrawDue(sig, pvRunSig" in poll and "if (sig !== pvRunSig) {" not in poll
    due = PREV[PREV.index("function pvRedrawDue("):PREV.index("function pvPollStart(")]
    assert "PV_REDRAW_MS" in due and "core(sig) !== core(last)" in due
    assert "pvShowDetail();" in poll and poll.index("pvShowDetail();") < poll.index("pvRedrawDue(")       # the line still moves in place on every read


def test_c4_place_asks_before_any_progress():
    run = PREV[PREV.index("async function pvRunStep"):PREV.index("function pvResultTone")]
    assert "pvAsksFirst(step, replace, pcbOutline)" in run
    assert run.index("pvAsksFirst(") < run.index("askConfirm(") < run.index("pvBusy = step;") < run.index("pvPollStart(false)")
    assert "replace = true;" in run[:run.index("pvBusy = step;")]
    assert "const pvAsksFirst = (step, replace, outline) => step === 'place' && !replace && !!outline && outline.parts > 0;" in PREV


def test_c3_chip_is_tied_to_findings():
    label = PREV[PREV.index("function pvWarnLabel"):PREV.index("function pvWarnGroupsHTML")]
    assert "Findings lists ${fromPlace} from Place" in label and "fromPlace !== inF" in label
    assert "pvWarnLabel(groups, pvPlaceFindings())" in PREV and "i.source === 'place'" in PREV


def test_c2_last_route_chip_on_layout():
    assert "function pvRouteChip(lr)" in PREV and "pvRouteChip(S && S.last_route)" in PREV and "'Last route'" in PREV


def test_c2_model_gives_last_route(monkeypatch):
    import board_results
    recs = [{"op": "route", "ok": True, "ts": "2026-12-14T10:00:00", "answer": {"summary": "old"}},
            {"op": "place", "ok": True, "ts": "2026-12-14T10:05:00", "answer": {"summary": "placed"}},
            {"op": "route", "ok": True, "ts": "2026-12-14T10:10:00", "answer": {"summary": "Routed 40 of 40 nets in 3 min 10 s"}}]
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: False)
    out = board_results.last_route_of("p", recs)
    assert out == {"last_route": {"ts": "2026-12-14T10:10:00", "ok": True, "summary": "Routed 40 of 40 nets in 3 min 10 s", "stale": False}}
    assert board_results.last_route_of("p", recs[1:2]) == {}
    failed = board_results.last_route_of("p", [{"op": "route", "ok": False, "ts": "t", "error": "the route was rejected"}])
    assert failed["last_route"]["ok"] is False and failed["last_route"]["summary"] == "the route was rejected"
    monkeypatch.setattr(board_results, "records", lambda project: recs)
    m = board_results._model("p", {})
    assert m["last_place"]["summary"] == "placed" and m["last_route"]["summary"].endswith("3 min 10 s")


def test_c2_route_record_keeps_sentence_and_took(monkeypatch):
    import board_results
    import store
    got = []
    monkeypatch.setattr(store, "append", lambda p, log, rec: got.append(rec) or rec)
    monkeypatch.setattr(board_results, "_pcb", lambda p: ("", ""))
    board_results.record("p", "route", {"routed": ["a"] * 40, "failed": [], "tracks": 9, "vias": 2, "took": 190}, ok=True)
    rec = got[-1]
    assert rec["answer"]["summary"].startswith("Routed 40 nets") and rec["answer"]["took"] == "3 min 10 s"
    monkeypatch.setattr(board_results, "_stale", lambda project, r: False)
    out = board_results.last_route_of("p", got)["last_route"]
    assert "{" not in out["summary"] and out["took"] == "3 min 10 s"
    board_results.record("p", "route", {}, ok=True)
    assert got[-1]["answer"]["summary"] == "Nothing to route."


def test_c4_outline_reset_when_unlinked():
    i = PREV.index("async function loadPcbOutline()")
    assert "{ pcbOutline = null; return; }" in PREV[i:i + 300]
