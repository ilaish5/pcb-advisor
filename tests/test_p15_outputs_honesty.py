"""P15 (A37, A41, A42): open conditions in plain words, an unfinished board named in the stage, the order manifest and next to "Current",
the placement the board came from, lineage for the manifest and placement.json, the CPL findings kept on the page."""
import json
import pathlib

import pytest

import board_results
import constraints
import pin_decisions
import readiness
import stages
import store

ROOT = pathlib.Path(__file__).resolve().parent.parent
JS = (ROOT / "ui" / "js" / "views" / "outputs.js").read_text(encoding="utf-8")


def _unrouted(monkeypatch, n=158):
    monkeypatch.setattr(store, "route_state", lambda p: {"ready": False, "why": f"the board has unrouted nets (DRC Un-Routed {n})", "unrouted": n,
                                                          "open_nets": [], "unrouted_only": True})


# ---------------------------------------------------------------- A41: conditions in words
def test_open_conditions_are_words_not_ids(empty, monkeypatch):
    rows = [{"id": "h1", "kind": "mounting_hole", "status": "unverifiable", "measured": "the board changed since it was last measured",
             "need": "4 mounting holes, 3.2 mm"},
            {"id": "edge-J1-1", "kind": "edge", "status": "violated", "measured": "2.0 mm from the edge", "need": "J1 at the top edge"}]
    monkeypatch.setattr(constraints, "requirement_rows", lambda project, idea=None: rows)
    monkeypatch.setattr(constraints, "load_facts", lambda project: {"measured_at": "2026-12-07T04:11:30"})
    why = next(i for i in readiness.summary(empty)["items"] if i["id"] == "open_conditions")["why"]
    assert "4 mounting holes, 3.2 mm" in why and "J1 at the top edge" in why and "2026-12-07 04:11" in why
    assert "h1" not in why and "edge-J1-1" not in why


# ---------------------------------------------------------------- A41: facts measured again after a complete check
class _Bridge:
    def __init__(self, res):
        self.res, self.measured = res, []

    def _linked(self, p): return "x.PrjPcb"
    def _project_pcb(self, p): return "x.PcbDoc"
    def run_drc(self, prj, pcb, report): return dict(self.res)
    def drc_line(self, res): return "line"
    DRC_STOPPED = "stopped"

    def _record_board_facts(self, project, pcb, drc_total=None, **kw):
        self.measured.append((pcb, drc_total))


@pytest.fixture
def _no_edge(monkeypatch):
    from checks import edge, routing
    monkeypatch.setattr(edge, "findings", lambda pcb: [])
    monkeypatch.setattr(routing, "notices", lambda pcb: [])


def test_a_complete_check_measures_the_requirements_again(empty, _no_edge):
    br = _Bridge({"complete": True, "total": 7})
    board_results.run_drc(empty, br)
    assert br.measured == [("x.PcbDoc", 7)]


def test_an_incomplete_check_does_not_replace_the_measurement(empty, _no_edge):
    br = _Bridge({"complete": False, "total": 7})
    board_results.run_drc(empty, br)
    assert br.measured == []


def test_facts_older_than_the_pcbdoc_are_replaced(empty, tmp_path):
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"1")
    constraints.record_facts(empty, {}, [0, 0, 10, 10], pcb=str(pcb))
    assert not constraints.load_facts(empty)["stale"]
    pcb.write_bytes(b"22")                                  # the board was saved after the measurement
    assert constraints.load_facts(empty)["stale"]
    constraints.record_facts(empty, {}, [0, 0, 10, 10], pcb=str(pcb))      # what the drc step now does
    assert not constraints.load_facts(empty)["stale"]


# ---------------------------------------------------------------- A37: the board's own state, whatever the gate says
def test_board_open_is_sent_with_pins_open_and_an_unrouted_board(empty, monkeypatch):
    _unrouted(monkeypatch)
    monkeypatch.setattr(store, "manufacturing_warning", lambda p: "2 pins are open")
    monkeypatch.setattr(store, "manufacturing_block", lambda p: "Not made yet: 2 pins are open. Also: the board has unrouted nets")
    st = stages.outputs_stage(empty, {})
    assert st["gate"]["page"] in ("sch", "checks") and "Un-Routed 158" in st["board_open"]


def test_board_open_stays_after_make_anyway_opened_the_gate(empty, monkeypatch):
    _unrouted(monkeypatch)
    monkeypatch.setattr(store, "manufacturing_block", lambda p: "")          # Make anyway: the gate is open
    st = stages.outputs_stage(empty, {})
    assert not st["gate"]["blocked"] and "Un-Routed 158" in st["board_open"]


def test_a_finished_board_has_no_board_open(empty, monkeypatch):
    monkeypatch.setattr(store, "route_state", lambda p: {"ready": True, "why": "", "unrouted": 0, "open_nets": []})
    monkeypatch.setattr(readiness, "drc_open", lambda p: {"state": "checked", "by_class": {"JLC-reject": 0}})
    assert readiness.board_open(empty) == ""


# ---------------------------------------------------------------- the manifest
def test_manifest_warning_names_an_unfinished_board(empty, monkeypatch):
    _unrouted(monkeypatch)
    monkeypatch.setattr(store, "pins_warning", lambda p, rows=None: "")
    man = json.loads(pathlib.Path(pin_decisions.write_manifest(empty)).read_text(encoding="utf-8"))
    assert "unfinished" in man["warning"] and "Un-Routed 158" in man["warning"]


def test_manifest_warning_names_jlc_rejects_on_a_routed_board(empty, monkeypatch):
    monkeypatch.setattr(store, "route_state", lambda p: {"ready": True, "why": "", "unrouted": 0, "open_nets": []})
    monkeypatch.setattr(readiness, "drc_open", lambda p: {"state": "checked", "total": 3, "by_rule": {}, "pcb_sha256": "", "scope": "",
                                                          "why": "", "by_class": {"JLC-reject": 3, "unclassified": 0, "cosmetic": 0, "JLC-accept": 0}})
    monkeypatch.setattr(store, "pins_warning", lambda p, rows=None: "")
    man = json.loads(pathlib.Path(pin_decisions.write_manifest(empty)).read_text(encoding="utf-8"))
    assert "3 DRC violation(s) JLC would reject" in man["warning"]


def _log(project, recs):
    (store.pdir(project) / "board-log.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")


def test_the_manifest_records_the_placement_this_board_came_from(empty, monkeypatch):
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: rec.get("pcb_sha256") != "cur")
    _log(empty, [{"ts": 1, "op": "place", "ok": True, "pcb_sha256": "cur", "summary": {"placed": 5}},
                 {"ts": 2, "op": "place", "ok": False, "pcb_sha256": "old", "error": "J1: no room"}])
    rec, note = board_results.place_of_board(empty)
    assert rec["ok"] and rec["pcb_sha256"] == "cur" and not note


def test_without_a_matching_placement_a_failed_attempt_is_never_named(empty, monkeypatch):
    monkeypatch.setattr(board_results, "_stale", lambda project, rec: True)
    _log(empty, [{"ts": 2, "op": "place", "ok": False, "pcb_sha256": "old", "error": "J1: no room"}])
    assert board_results.place_of_board(empty) == (None, "this board's placement is not recorded")
    monkeypatch.setattr(store, "pins_warning", lambda p, rows=None: "")
    _unrouted(monkeypatch)
    man = json.loads(pathlib.Path(pin_decisions.write_manifest(empty)).read_text(encoding="utf-8"))
    assert man["board_check"]["place"] is None and "not recorded" in man["board_check"]["place_note"]


def test_the_manifest_has_a_lineage_record(empty, monkeypatch):
    import lineage
    _unrouted(monkeypatch)
    monkeypatch.setattr(store, "pins_warning", lambda p, rows=None: "")
    path = pathlib.Path(pin_decisions.write_manifest(empty))
    row = lineage.by_name(empty)[path.name]
    assert row["status"] == "fresh" and row["tool"] == "order_manifest"


def test_placement_json_has_a_lineage_record(empty, tmp_path, monkeypatch):
    import lineage
    from skills import export_cpl
    pcb = tmp_path / "b.PcbDoc"
    pcb.write_bytes(b"x")
    monkeypatch.setattr(export_cpl, "cpl_rows", lambda project, p=None, applied=None: [{"Designator": "J1", "Mid X": "1mm", "Mid Y": "1mm", "Layer": "Top", "Rotation": "0"}])
    monkeypatch.setattr(export_cpl, "_read_with_bodies", lambda p: {})
    monkeypatch.setattr(export_cpl, "placement_findings", lambda doc: ([{"ref": "J1", "text": "J1: gap"}], []))
    export_cpl.export_cpl(empty, str(pcb))
    rows = lineage.by_name(empty)
    assert rows[f"{empty}_placement.json"]["status"] == "fresh"


# ---------------------------------------------------------------- the CPL findings stay on the page
def test_cpl_findings_are_in_the_outputs_stage_while_that_cpl_is_current(empty, monkeypatch):
    from skills import export_cpl
    monkeypatch.setattr(export_cpl, "manifest_block", lambda p: {"current": True, "findings": [{"ref": "J2", "text": "J2: pad centre 3.81 mm from body centre"}]})
    assert stages.outputs_stage(empty, {})["cpl_flags"] == ["J2: pad centre 3.81 mm from body centre"]
    monkeypatch.setattr(export_cpl, "manifest_block", lambda p: {"current": False, "findings": [{"ref": "J2", "text": "x"}]})
    assert stages.outputs_stage(empty, {})["cpl_flags"] == []


# ---------------------------------------------------------------- the page (a real browser; skipped when none is installed)
def _slice(start, end):
    i = JS.index(start)
    return JS[i:JS.index(end, i)]


def _run(expr, st, exports):
    sync = pytest.importorskip("playwright.sync_api")
    code = "\n".join([
        "const esc = x => String(x), tag = (t, tone, why) => `[${t}|${why}]`, outFull = x => x, plural = (n, w) => n + ' ' + w, btn = () => '';",
        "const S = %s; const stageOf = () => (%s); let OUT_ALT = null;" % (json.dumps({"exports": exports}), json.dumps(st)),
        "const OUT_GATE_PAGE = {}, outGapItems = () => [], outBulkItems = () => [], outGapRow = () => '', outReady = () => null;",
        _slice("function outGate()", "const OUT_RISKY"),
        _slice("function outAnywayWords", "/* MADE-ANYWAY END */"),       # outBlockNote names what Make anyway covered (none here)
        _slice("function outWhyWords", "function outNcChip"), _slice("function outCplChip", "function outAltChip"),
        _slice("const OUT_LIN", "/* ---------- Make again"),
        "return " + expr,
    ])
    try:
        with sync.sync_playwright() as p:
            b = p.chromium.launch()
            try:
                return b.new_page().evaluate("() => {" + code + "}")
            finally:
                b.close()
    except Exception as exc:       # noqa: BLE001
        if "Executable doesn't exist" in str(exc):
            pytest.skip("no browser installed")
        raise


FRESH = {"name": "x_BOM_jlc.csv", "lineage": {"status": "fresh", "written": "2026-12-07T04:11", "tool": "export_bom"}}


def test_an_unfinished_board_says_board_unfinished_instead_of_current_whatever_the_gate_page_is():
    for page, blocked in (("sch", True), ("checks", True), ("pcb", True), ("", False)):      # pins open, design warning, board, Make anyway
        st = {"gate": {"blocked": blocked, "why": "w", "page": page}, "board_open": "unrouted nets (DRC Un-Routed 158)"}
        out = _run("outLineage(" + json.dumps(FRESH) + ")", st, [])
        assert "Current" not in out and "Board unfinished" in out and "Un-Routed 158" in out, (page, out)     # live 20/12: no green "Current" beside it


def test_current_is_plain_when_the_board_is_finished():
    out = _run("outLineage(" + json.dumps(FRESH) + ")", {"gate": {"blocked": False}, "board_open": ""}, [])
    assert "Current" in out and "Board unfinished" not in out


def test_not_made_again_needs_a_file_of_the_gated_kind():
    st = {"gate": {"blocked": True, "why": "Not made yet: unrouted", "page": "pcb", "quiet": False, "design": "", "board_started": True}}
    bom = [{"name": "x_BOM_jlc.csv"}, {"name": "x_cpl.csv"}]
    assert _run("outBlockNote().label", st, bom).startswith("Not made yet")
    assert _run("outBlockNote().label", st, bom + [{"name": "x.GTL"}]).startswith("Not made again yet")
    assert _run("outBlockNote().label", st, [{"name": "x_gerbers.zip"}]).startswith("Not made again yet")


def test_the_cpl_findings_are_a_notice_chip():
    st = {"cpl_flags": ["J2: pad centre 3.81 mm from body centre"]}
    assert "J2" in _run("outCplChip().panel", st, []) and _run("outCplChip()", {"cpl_flags": []}, []) is None
