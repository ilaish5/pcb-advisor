"""altium_sync: the student's saved schematic edits go back into the netlist sheets; the preview changes nothing."""
import shutil

import pytest

FIX = __import__("pathlib").Path(__file__).resolve().parent / "fixtures" / "altium" / "project"


def _sheet():
    return {"id": "01", "title": "Blink", "sections": [{"id": "A", "title": "All"}],
            "parts": [{"ref": "R1", "section": "A", "pins": [{"num": "1", "name": "1", "net": "VCC"}, {"num": "2", "name": "2", "net": "LED_A"}]},
                      {"ref": "D1", "section": "A", "pins": [{"num": "1", "name": "A", "net": "LED_A"}, {"num": "2", "name": "K", "net": "GND"}]},
                      {"ref": "C1", "section": "A", "pins": [{"num": "1", "name": "1", "net": "VCC"}, {"num": "2", "name": "2", "net": "GND"}]}]}


def _altium(nets, comps):
    """A joined SchDoc netlist as checks.schematic returns it: every net named by a label."""
    return ({"nets": nets, "labels_by_sheet": {n: ["01 Blink.SchDoc"] for n in nets if not n.startswith("Net")},
             "ports_by_net": {}, "power_ports_by_net": {}, "auto_nets": [n for n in nets if n.startswith("Net")], "unannotated": []},
            {"01 Blink.SchDoc": comps}, "")


def _comp(ref, nums, comment=""):
    return {"ref": ref, "comment": comment, "footprint": "", "lib_ref": "X", "current_part_id": 1,
            "pins": [{"number": n, "name": n, "part_id": 1} for n in nums]}


@pytest.fixture
def drawn(empty, tmp_path, monkeypatch):
    import project
    import store
    root = tmp_path / "alt"
    shutil.copytree(FIX, root)
    project.set_altium_link(empty, project_file=str(root / "WCTopping.PrjPcb"))
    assert store.write_sheet(empty, "01", _sheet())["ok"]
    store.append(empty, "altium-log.jsonl", {"ts": store.now(), "op": "draw-schematic", "sheet_docs": {"01": "01 Blink.SchDoc"}})
    return empty


def _use(monkeypatch, nets, comps):
    import altium_sync
    monkeypatch.setattr(altium_sync, "_read", lambda project: _altium(nets, comps))


def test_same_design_no_change(drawn, monkeypatch):
    import altium_sync
    _use(monkeypatch, {"VCC": ["R1-1", "C1-1"], "LED_A": ["R1-2", "D1-1"], "GND": ["D1-2", "C1-2"]},
         [_comp("R1", ["1", "2"]), _comp("D1", ["1", "2"]), _comp("C1", ["1", "2"])])
    pv = altium_sync.preview(drawn)
    assert pv["ok"] and pv["count"] == 0


def test_rewire_add_and_delete(drawn, monkeypatch):
    import altium_sync
    import store
    # the student moved C1 pin 1 to LED_A, deleted D1, added R2 between LED_A and GND
    _use(monkeypatch, {"VCC": ["R1-1"], "LED_A": ["R1-2", "C1-1", "R2-1"], "GND": ["C1-2", "R2-2"]},
         [_comp("R1", ["1", "2"]), _comp("C1", ["1", "2"]), _comp("R2", ["1", "2"], "10k")])
    pv = altium_sync.preview(drawn)
    assert [(p["ref"], p["pin"], p["before"], p["after"]) for p in pv["pins"]] == [("C1", "1", "VCC", "LED_A")]
    assert [r["ref"] for r in pv["removed"]] == ["D1"]
    assert [a["ref"] for a in pv["added"]] == ["R2"] and pv["added"][0]["sheet"] == "01"
    assert store.load_sheet(drawn, "01") == {**store.load_sheet(drawn, "01")}       # preview wrote nothing
    assert {p["ref"] for p in store.load_sheet(drawn, "01")["parts"]} == {"R1", "D1", "C1"}

    res = altium_sync.apply(drawn)
    assert res["ok"] and res["sheets"] == ["01"]
    parts = {p["ref"]: p for p in store.load_sheet(drawn, "01")["parts"]}
    assert set(parts) == {"R1", "C1", "R2"}
    assert {p["num"]: p["net"] for p in parts["C1"]["pins"]} == {"1": "LED_A", "2": "GND"}
    assert {p["num"]: p["net"] for p in parts["R2"]["pins"]} == {"1": "LED_A", "2": "GND"}
    assert res["not_in_bom"] == ["R2"]
    assert "R2" in res["note"] and "D1" in res["note"]
    log = store.read_jsonl(store.pdir(drawn) / "sheet-log.jsonl")
    assert log[-1]["by"] == "altium-sync"          # undoable like any sheet write


def test_unconnected_pin_is_open_not_a_change_for_nc(drawn, monkeypatch):
    import altium_sync
    import store
    sh = _sheet()
    sh["parts"][2]["pins"][0]["net"] = "NC"
    store.write_sheet(drawn, "01", sh)
    _use(monkeypatch, {"LED_A": ["R1-2", "D1-1"], "GND": ["D1-2", "C1-2"], "VCC": ["R1-1"], "NetC1_1": ["C1-1"]},
         [_comp("R1", ["1", "2"]), _comp("D1", ["1", "2"]), _comp("C1", ["1", "2"])])
    assert altium_sync.preview(drawn)["count"] == 0


def test_removed_part_in_bom_gets_a_card(drawn, monkeypatch):
    import altium_sync
    import store
    store.append(drawn, "bom-log.jsonl", {"line": "D1", "changes": {"refs": ["D1"], "value": "red"}})
    _use(monkeypatch, {"VCC": ["R1-1", "C1-1"], "GND": ["C1-2"], "NetR1_2": ["R1-2"]},
         [_comp("R1", ["1", "2"]), _comp("C1", ["1", "2"])])
    res = altium_sync.apply(drawn)
    assert res["ok"] and len(res["bom_cards"]) == 1
    card = [p for p in store.proposals(drawn) if p["id"] == res["bom_cards"][0]][0]
    assert card["status"] == "pending" and card["line"] == "D1"
    assert any(l["key"] == "D1" for l in store.bom_lines(drawn))        # the BOM itself waits for the approval


def test_unannotated_refuses(drawn):
    import altium_sync
    import store
    store.append(drawn, "altium-log.jsonl", {"ts": store.now(), "op": "x", "sheet_docs": {"01": "Power Supply.SchDoc"}})
    pv = altium_sync.preview(drawn)       # the real fixture: its parts are not annotated
    assert not pv["ok"] and pv["unannotated"] and "Annotat" in pv["why"]
    assert not altium_sync.apply(drawn)["ok"]


def test_nothing_drawn(empty):
    import altium_sync
    pv = altium_sync.preview(empty)
    assert pv["ok"] and pv["count"] == 0


def test_c37_value_the_student_changed_is_new_and_old_differences_are_before(drawn, monkeypatch):
    """The preview lists the student's own value change as new; a difference the student already saw at the last update is 'before'."""
    import altium_sync
    import store
    monkeypatch.setattr(store, "bom_lines", lambda p: [{"key": "a", "refs": ["R1"], "value": "10k"}, {"key": "b", "refs": ["C1"], "value": "100n"},
                                                       {"key": "c", "refs": ["D1"], "value": "LED"}])
    nets = {"VCC": ["R1-1", "C1-1"], "LED_A": ["R1-2", "D1-1"], "GND": ["D1-2", "C1-2"]}
    _use(monkeypatch, nets, [_comp("R1", ["1", "2"], "4k7"), _comp("D1", ["1", "2"], "LED"), _comp("C1", ["1", "2"], "100n")])
    pv = altium_sync.preview(drawn)
    assert [v["ref"] for v in pv["values"]] == ["R1"] and pv["values_before"] == []          # nothing recorded yet: shown in full, none hidden
    assert altium_sync.apply(drawn)["ok"]
    _use(monkeypatch, nets, [_comp("R1", ["1", "2"], "4k7"), _comp("D1", ["1", "2"], "LED"), _comp("C1", ["1", "2"], "47n")])
    pv = altium_sync.preview(drawn)
    assert [v["ref"] for v in pv["values"]] == ["C1"]                                        # the student's new change comes first
    assert [v["ref"] for v in pv["values_before"]] == ["R1"]                                  # the old difference is its own group


def test_c37_the_first_update_already_knows_what_the_system_drew(drawn, monkeypatch):
    """The baseline is taken when the system itself drew the schematic: at the student's FIRST Update from Altium their own change comes
    first and the older difference is the folded group (nothing had to be applied before)."""
    import altium_sync
    import altium_watch
    import store
    monkeypatch.setattr(store, "bom_lines", lambda p: [{"key": "a", "refs": ["R1"], "value": "10k"}, {"key": "b", "refs": ["C1"], "value": "100n"},
                                                       {"key": "c", "refs": ["D1"], "value": "LED"}])
    nets = {"VCC": ["R1-1", "C1-1"], "LED_A": ["R1-2", "D1-1"], "GND": ["D1-2", "C1-2"]}
    _use(monkeypatch, nets, [_comp("R1", ["1", "2"], "4k7"), _comp("D1", ["1", "2"], "LED"), _comp("C1", ["1", "2"], "100n")])
    assert altium_watch.values_seen(drawn) is None
    assert altium_watch.baseline_values(drawn) is True                      # the system's own run ended: R1 4k7 vs 10k is old
    _use(monkeypatch, nets, [_comp("R1", ["1", "2"], "4k7"), _comp("D1", ["1", "2"], "LED"), _comp("C1", ["1", "2"], "47n")])
    pv = altium_sync.preview(drawn)                                         # no Apply happened yet
    assert [v["ref"] for v in pv["values"]] == ["C1"] and [v["ref"] for v in pv["values_before"]] == ["R1"]


def test_c37_a_run_of_the_tool_never_hides_a_change_the_student_has_not_taken_in(drawn, monkeypatch):
    import altium_watch
    monkeypatch.setattr(altium_watch, "unsynced", lambda project, path: True)
    assert altium_watch.baseline_values(drawn) is False
    assert altium_watch.values_seen(drawn) is None


def test_c37_only_a_run_that_touches_a_schematic_takes_the_baseline(drawn, monkeypatch):
    import altium_watch
    calls = []
    monkeypatch.setattr(altium_watch, "baseline_values", lambda p: calls.append(p))
    altium_watch.adopt_after_run([("PROJECT", "C:/x/a.PrjPcb"), ("PCBSAVE", "C:/x/a.PcbDoc")], 0, drawn)
    assert calls == []
    altium_watch.adopt_after_run([("PROJECT", "C:/x/a.PrjPcb"), ("SAVE", "C:/x/01 Main.SchDoc")], 0, drawn)
    assert calls == [drawn]


def test_f2_student_value_carried_by_a_system_save_stays_theirs(drawn, monkeypatch):
    """The student changed C1 in Altium and did not save; the system's save carries it. The baseline covers only what was already seen."""
    import altium_sync
    import altium_watch
    import store
    monkeypatch.setattr(store, "bom_lines", lambda p: [{"key": "a", "refs": ["R1"], "value": "10k"}, {"key": "b", "refs": ["C1"], "value": "100n"},
                                                       {"key": "c", "refs": ["D1"], "value": "LED"}])
    nets = {"VCC": ["R1-1", "C1-1"], "LED_A": ["R1-2", "D1-1"], "GND": ["D1-2", "C1-2"]}
    _use(monkeypatch, nets, [_comp("R1", ["1", "2"], "4k7"), _comp("D1", ["1", "2"], "LED"), _comp("C1", ["1", "2"], "100n")])
    assert altium_sync.apply(drawn)["ok"]                                    # R1 is known
    _use(monkeypatch, nets, [_comp("R1", ["1", "2"], "4k7"), _comp("D1", ["1", "2"], "LED"), _comp("C1", ["1", "2"], "47n")])
    assert altium_watch.baseline_values(drawn) is True                      # the system's save after the student's unsaved edit
    pv = altium_sync.preview(drawn)
    assert [v["ref"] for v in pv["values"]] == ["C1"] and [v["ref"] for v in pv["values_before"]] == ["R1"]


def test_f2_no_baseline_is_flagged_and_first_apply_takes_it(drawn, monkeypatch):
    import altium_sync
    import store
    monkeypatch.setattr(store, "bom_lines", lambda p: [{"key": "a", "refs": ["R1"], "value": "10k"}, {"key": "c", "refs": ["D1"], "value": "LED"}])
    nets = {"LED_A": ["R1-2", "D1-1"], "VCC": ["R1-1"], "GND": ["D1-2"]}
    _use(monkeypatch, nets, [_comp("R1", ["1", "2"], "4k7"), _comp("D1", ["1", "2"], "LED")])
    pv = altium_sync.preview(drawn)
    assert pv["no_baseline"] is True and [v["ref"] for v in pv["values"]] == ["R1"]
    assert altium_sync.apply(drawn)["ok"]
    pv = altium_sync.preview(drawn)
    assert pv["no_baseline"] is False and pv["values"] == [] and [v["ref"] for v in pv["values_before"]] == ["R1"]


def test_f2_ui_has_plain_heading_without_baseline():
    src = open("ui/js/altiumsync.js", encoding="utf-8").read()
    assert "Differences between Altium and the system" in src and "pv.no_baseline" in src
