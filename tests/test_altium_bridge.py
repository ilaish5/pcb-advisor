"""
The Altium bridge, with Altium itself stubbed: what we write, what we ask Altium to do, what we back up.
(The real thing needs Windows and Altium Designer; it was run live by hand, see scripts/altium/bridge.py.)
"""
import json
import os
import pathlib
import threading
import urllib.request

import pytest

import project as project_mod
import store
import workspace
from altium import bridge
from altium.prjpcb import read_prjpcb


class FakeAltium:
    """Plays Altium's part: a new document is a file, a saved project lists the documents added to it."""

    def __init__(self):
        self.runs = []
        self.prj = None
        self.only_gerbers = False
        self.unsaved = ()                       # names of documents Altium holds with unsaved changes (DOCSTATE answers)

    def __call__(self, commands, **kw):
        self.runs.append(list(commands))
        out_lines = []
        for c in commands:
            if c[0] == "PROJECT":
                self.prj = pathlib.Path(c[1])
            elif c[0] in ("SCH", "PCB"):
                pathlib.Path(c[1]).write_bytes(b"x")
                with open(self.prj, "a", encoding="ascii", newline="") as fh:
                    n = self.prj.read_text(encoding="ascii").count("[Document") + 1
                    fh.write(f"\r\n[Document{n}]\r\nDocumentPath={pathlib.Path(c[1]).name}\r\n")
            elif c[0] == "ADDDOC":
                with open(self.prj, "a", encoding="ascii", newline="") as fh:
                    n = self.prj.read_text(encoding="ascii").count("[Document") + 1
                    fh.write(f"\r\n[Document{n}]\r\nDocumentPath={os.path.relpath(c[2], self.prj.parent)}\r\n")
            elif c[0] == "DOCSTATE":
                out_lines.append(f"docstate open modified={1 if pathlib.Path(c[1]).name in self.unsaved else 0}")
            elif c[0] == "OUTJOB" and (c[4:5] or ("",))[0] == "Publish":      # the PDF container: only a publish prints it
                if not self.only_gerbers:
                    out = self.prj.parent / f"Project Outputs for {self.prj.stem}"
                    out.mkdir(parents=True, exist_ok=True)
                    (out / f"{self.prj.stem}_Schematics.pdf").write_bytes(b"%PDF-1.4 x")
            elif c[0] == "OUTJOB":                  # Altium's own folder next to the project: one Gerber per layer
                out = self.prj.parent / f"Project Outputs for {self.prj.stem}" / "Gerber"
                out.mkdir(parents=True, exist_ok=True)
                for ext in ("GTL", "GBL", "GTS", "GBS", "GTO", "GBO", "GTP", "GBP", "GM1"):
                    (out / f"{self.prj.stem}.{ext}").write_text("G04 x*\nM02*\n")
                (out / f"{self.prj.stem}-macro.APR_LIB").write_text("")        # Altium's aperture side file: empty, no output
                if not self.only_gerbers:               # the rest of the OutJob's set: drill, pick and place
                    (out / f"{self.prj.stem}-Plated.TXT").write_text("M48\n")
                    (out.parent / f"Pick Place for {self.prj.stem}.txt").write_text("Designator\n")
        return out_lines

    def flat(self):
        """every command sent, without the read-only PCBCHECK round trip (own run) that run_outjob makes for an empty outline layer"""
        return [c for run in self.runs if run[-1][0] not in ("PCBCHECK", "DOCSTATE") for c in run]


_REAL_WARNING = store.manufacturing_warning


@pytest.fixture(autouse=True)
def _unblocked(monkeypatch):
    """The fixture project has unverified parts; only the tests of the warning itself look at it."""
    monkeypatch.setattr(store, "manufacturing_warning", lambda project: "")


@pytest.fixture
def fake(monkeypatch, home):
    f = FakeAltium()
    monkeypatch.setattr(bridge, "run_commands", f)
    workspace.set_value("altium.projects_dir", str(home / "altium"))
    return f


def test_new_project_writes_the_project_and_one_sheet_per_advisor_sheet(lte, fake, home):
    sheets = store.sheet_ids(lte)
    assert sheets
    res = bridge.new_project(lte)
    prj = pathlib.Path(res["project_file"])
    assert prj.parent.parent == home / "altium" and prj.suffix == ".PrjPcb"
    assert prj.read_bytes().startswith(b"[Design]\r\nVersion=1.0\r\n")
    got = read_prjpcb(prj)
    assert len(got["sheets"]) == len(sheets) and len(got["pcbs"]) == 1 and not got["missing"]
    assert project_mod.altium_link(lte)["project_file"] == str(prj)
    assert project_mod.altium_link(lte)["pcb_file"].endswith(".PcbDoc")
    assert any(e["op"] == "new-project" for e in store.read_jsonl(store.pdir(lte) / "altium-log.jsonl"))


def test_new_project_adds_an_existing_intlib_to_the_project_once(lte, fake, home):
    name = bridge._file_name(project_mod.load_meta(lte).get("title") or lte, bridge._file_name(lte, "Project"))
    intlib = home / "altium" / name / "Library" / f"Project Outputs for {name}-Lib" / f"{name}-Lib.IntLib"
    intlib.parent.mkdir(parents=True)
    intlib.write_bytes(b"intlib")
    bridge.new_project(lte)
    prj = bridge._linked(lte)
    assert [c[0] for c in fake.flat()].count("ADDDOC") == 1
    assert intlib.name in read_prjpcb(prj)["other"][0]
    assert bridge.add_intlib_to_project(prj, intlib) is True
    assert [c[0] for c in fake.flat()].count("ADDDOC") == 1


def test_new_project_without_an_intlib_adds_none(lte, fake):
    bridge.new_project(lte)
    assert "ADDDOC" not in [c[0] for c in fake.flat()]


def test_no_sheets_gives_one_main_sheet(empty, fake):
    res = bridge.new_project(empty)
    assert read_prjpcb(res["project_file"])["sheets"] == ["Main.SchDoc"]


def test_an_existing_altium_project_is_never_overwritten(lte, fake):
    res = bridge.new_project(lte)
    before = pathlib.Path(res["project_file"]).read_bytes()
    with pytest.raises(bridge.BridgeError, match="never overwrite"):
        bridge.new_project(lte)
    assert pathlib.Path(res["project_file"]).read_bytes() == before


def test_skeleton_has_frames_and_no_components(lte, fake):
    bridge.new_project(lte)
    fake.runs.clear()
    bridge.skeleton(lte)
    cmds = fake.flat()
    names = [c[0] for c in cmds]
    assert "TITLEBLOCK" in names and "FRAME" in names and "CLEAR" in names
    assert not {"COMPONENT", "PLACE", "WIRE"} & set(names)
    sheet = store.load_sheet(lte, store.sheet_ids(lte)[0])
    frames = [c for c in cmds if c[0] == "FRAME"]
    assert len(frames) == len(sheet["sections"])
    assert all(c[6].startswith(bridge.TAG) for c in frames)          # tagged: a re-run finds and replaces its own
    first = sheet["sections"][0]["id"]
    refs = [p["ref"] for p in sheet["parts"] if p.get("section") == first]
    assert all(r in frames[0][6] for r in refs)
    clear_at = names.index("CLEAR")
    assert clear_at < names.index("FRAME")                            # old frames go first


def test_skeleton_backs_up_a_sheet_before_changing_it(lte, fake):
    res = bridge.new_project(lte)
    sch = next(pathlib.Path(res["project_file"]).parent.glob("*.SchDoc"))
    sch.write_bytes(b"the student's work")
    out = bridge.skeleton(lte)
    saved = list(pathlib.Path(out["backup"]).glob("*.SchDoc"))
    assert [s.read_bytes() for s in saved] == [b"the student's work"]
    assert pathlib.Path(out["backup"]).parent.name == bridge.BACKUP_DIR


def test_add_sheet_and_add_pcb_back_up_the_project_file(lte, fake):
    res = bridge.new_project(lte)
    prj = pathlib.Path(res["project_file"])
    out = bridge.add_sheet(lte, "Power: 5V/3V3?")
    assert pathlib.Path(out["file"]).name == "Power 5V 3V3.SchDoc"
    assert (pathlib.Path(out["backup"]) / prj.name).is_file()
    with pytest.raises(bridge.BridgeError, match="already exists"):
        bridge.add_sheet(lte, "Power 5V 3V3")
    bridge.add_pcb(lte)
    assert len(read_prjpcb(prj)["pcbs"]) == 2


def test_operations_need_a_linked_project(lte, fake):
    with pytest.raises(bridge.BridgeError, match="No Altium project is linked"):
        bridge.skeleton(lte)


def test_frames_layout_fits_the_sheet():
    many = [(f"S{i}", ["Parts: R1", "Nets: GND"]) for i in range(9)]
    for c in bridge.skeleton_commands("a.SchDoc", "T", "P", "", many):
        if c[0] == "FRAME":
            x, y, w, h = map(int, c[2:6])
            assert x >= 0 and y >= 0 and x + w <= 11000 and y + h <= 7600


def test_request_is_ascii_and_tabbed(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, "EXCHANGE", tmp_path)
    monkeypatch.setattr(bridge, "_server", True)
    monkeypatch.setattr(bridge, "_exe", lambda: "x2.exe")
    monkeypatch.setattr(bridge.subprocess, "Popen", lambda *a, **k: None)
    monkeypatch.setattr(bridge, "_running", lambda: True)
    monkeypatch.setattr(bridge.time, "sleep", lambda s: None)
    # the stub Altium answers on launch (run_commands clears old answers first); while the script runs only the flag
    # files are looked at, response.txt and log.txt are read once end.flag is there

    def altium(*a, **k):
        (tmp_path / "response.txt").write_text("START\nOK 0\nDONE\n")
        bridge.flag_path("start").write_text("start.flag")
        bridge.flag_path("end").write_text("end.flag")
    monkeypatch.setattr(bridge.subprocess, "Popen", altium)
    bridge.run_commands([("FRAME", "p", "1", "2", "3", "4", "café\\nline")])
    tok = bridge._RUN["token"].encode()
    assert (tmp_path / "request.txt").read_bytes() == b"TOKEN\t" + tok + b"\r\nFRAME\tp\t1\t2\t3\t4\tcafe\\nline\r\n"


def test_non_windows_says_so(monkeypatch, real_host_check):
    monkeypatch.setattr(bridge.sys, "platform", "linux")
    with pytest.raises(bridge.BridgeError, match="Windows"):
        bridge.run_commands([("PING",)])


def test_actions_route_to_the_bridge(lte, fake):
    import serve
    applied, proposals, refused = serve.apply_actions(lte, [
        {"type": "altium.create_project"}, {"type": "altium.add_sheet", "name": "Extra"},
        {"type": "altium.skeleton"}, {"type": "altium.add_pcb"}])
    assert not refused and not proposals
    assert applied[0].startswith("altium.create_project: ") and "no confirmed board size" in applied[0]      # the new board's notes reach the student (C23)
    assert applied[1:3] == ["altium.create_project", "altium.add_sheet:Extra"]
    assert "altium.skeleton" in applied and "altium.add_pcb" in applied


def test_a_skeleton_that_stalls_still_leaves_the_project_created_and_linked(lte, fake, monkeypatch):
    import serve

    def stall(project, sheet=None):
        raise bridge.BridgeError("Altium stopped in the middle of the script, after: title block on.")
    monkeypatch.setattr(bridge, "skeleton", stall)
    res = bridge.create(lte)
    assert project_mod.altium_link(lte)["project_file"] == res["project_file"]
    assert "title block on" in res["skeleton_error"]
    project_mod.set_altium_link(lte, project_file="", pcb_file="")
    for f in pathlib.Path(res["project_file"]).parent.glob("*.PrjPcb"):
        f.unlink()
    applied, _, refused = serve.apply_actions(lte, [{"type": "altium.create_project"}])
    assert applied[-1] == "altium.create_project" and applied[0].startswith("altium.create_project: ") and refused[0].startswith("altium.skeleton:")


def test_an_action_without_a_project_is_refused_not_raised(lte, fake):
    import serve
    applied, _, refused = serve.apply_actions(lte, [{"type": "altium.skeleton"}])
    assert not applied and "No Altium project is linked" in refused[0]


def test_api_create_links_and_reports_errors(lte, fake, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def post(path):
        req = urllib.request.Request(f"{base}{path}?project={lte}", method="POST", data=b"{}",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        code, body = post("/api/altium/create")
        assert code == 200 and body["linked"]["project_file"].endswith(".PrjPcb")
        code, body = post("/api/altium/create")                     # the folder now holds a project
        assert code == 400 and "never overwrite" in body["error"]
    finally:
        httpd.shutdown()
        httpd.server_close()


# ---------------------------------------------------------------- import-rules and run-outjob

FIX = pathlib.Path(__file__).parent / "fixtures" / "altium"


def _linked_with_rules_board(lte, fake):
    """A linked Altium project whose PcbDoc is the fixture board (it has rules of its own)."""
    res = bridge.new_project(lte)
    pcb = pathlib.Path(project_mod.altium_link(lte)["pcb_file"])
    pcb.write_bytes((FIX / "rules-board.PcbDoc").read_bytes())
    fake.runs.clear()
    return pathlib.Path(res["project_file"]), pcb


def _import_run(fake):
    """The one run of commands that writes the rules (R04: a design rule check is run before and after it, each its own run)."""
    runs = [r for r in fake.runs if any(c[0] == "RULE" for c in r)]
    assert len(runs) == 1
    return runs[0]


def _assert_drc_around(fake, import_run, pcb):
    """R04: the rules are written between a design rule check before and one after, to show the effect of the rule change."""
    i = fake.runs.index(import_run)
    is_drc = lambda run: any(c[0] == "DRC" and c[1] == str(pcb) for c in run)      # noqa: E731
    assert i > 0 and is_drc(fake.runs[i - 1]) and i + 1 < len(fake.runs) and is_drc(fake.runs[i + 1])


def test_import_rules_sends_the_preset_and_extras_minus_the_disabled_ones(lte, fake):
    prj, pcb = _linked_with_rules_board(lte, fake)
    todo, _ = bridge.rule_plan(lte, pcb)
    names = [rec["NAME"] for rec, _ in todo]
    assert names
    off = names[0]
    (store.pdir(lte) / "rules-off.json").write_text(json.dumps([off]), encoding="utf-8")
    (store.pdir(lte) / "rules.json").write_text(json.dumps([
        {"name": "Silk_Silk", "kind": "SilkToSilkClearance", "values": {"gap": "8mil"}},
        {"name": "Poly_Conn", "kind": "PolygonConnect", "values": {}}]), encoding="utf-8")
    res = bridge.import_rules(lte)
    cmds = _import_run(fake)
    assert cmds[0] == ("PROJECT", str(prj)) and cmds[-2:] == [("SAVE", str(pcb)), ("RULESIN", str(pcb))]
    _assert_drc_around(fake, cmds, pcb)
    sent = {c[3]: c for c in cmds if c[0] == "RULE"}
    assert off not in sent and set(names) - {off} <= set(sent)               # the rule that is off is not written
    assert sent["Silk_Silk"][1:3] == (str(pcb), "SilkToSilkClearance") and "SilkToSilkClearance=80000" in sent["Silk_Silk"]
    assert "Poly_Conn" not in sent                                            # a kind we cannot write is reported, not sent
    assert [x["name"] for x in res["skipped"]] == ["Poly_Conn"]      # the via rule is not a hand step (A50): the tool tents its own vias
    # R03/R05 (live 11/12/2026): Altium keeps each pad's rule-driven mask expansion cached; after a scripted rule change the DRC
    # measured the old expansion. The pads are refreshed after the rules and before the save.
    assert ("MASKSYNC", str(pcb)) in cmds and cmds.index(("MASKSYNC", str(pcb))) > max(i for i, c in enumerate(cmds) if c[0] == "RULE")
    assert cmds.index(("MASKSYNC", str(pcb))) < cmds.index(("SAVE", str(pcb)))
    assert all(f.isascii() for c in sent.values() for f in c)
    assert (pathlib.Path(res["backup"]) / pcb.name).read_bytes() == (FIX / "rules-board.PcbDoc").read_bytes()
    assert any(e["op"] == "import-rules" for e in store.read_jsonl(store.pdir(lte) / "altium-log.jsonl"))


def test_the_diff_pair_gap_uses_the_property_names_altium_has():
    # R06, live 11/12/2026: R.MinGap / MaxGap / PreferedGap stopped the script ("script exception at step 1: RULE")
    pas = (pathlib.Path(bridge.__file__).parent / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8")
    assert "R.MinLimit := Value" in pas and "R.MaxLimit := Value" in pas and "R.MostFrequentGap := Value" in pas
    for wrong in ("R.MinGap", "R.MaxGap", "R.PreferedGap"):
        assert wrong not in pas


def test_the_bridge_script_refreshes_rule_driven_pad_masks():
    pas = (pathlib.Path(bridge.__file__).parent / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8")
    body = pas[pas.index("procedure MaskSync"):]
    body = body[:body.index("\nend;") + 5]
    assert "(Cmd = 'MASKSYNC')" in pas
    assert "SolderMaskExpansionMode" in body and "PasteMaskExpansionMode" in body
    assert "PreProcess" in body and "PostProcess" in body and "BeginModify" in body and "EndModify" in body
    assert "Exit" not in body.split("PCBServer.PreProcess")[1].split("PCBServer.PostProcess")[0]   # no Exit between Pre and Post


def test_import_rules_lengths_are_altium_units_and_every_property_is_one_the_kind_has(lte, fake):
    _, pcb = _linked_with_rules_board(lte, fake)
    todo, _ = bridge.rule_plan(lte, pcb)
    assert todo
    for rec, vals in todo:
        assert rec["RULEKIND"] in bridge.RULE_PROPS and set(vals) <= set(bridge.RULE_PROPS[rec["RULEKIND"]].values())
    assert bridge._coord("6mil") == 60000 and bridge._coord("0.1524mm") == 60000 and bridge._coord("-2mil") == -20000
    assert bridge._same_values({"Gap": 60000}, {"Gap": 60010}) and not bridge._same_values({"Gap": 60000}, {"Gap": 61000})


def test_import_rules_needs_a_linked_project_and_leaves_a_matching_board_alone(lte, fake, monkeypatch):
    with pytest.raises(bridge.BridgeError, match="No Altium project is linked"):
        bridge.import_rules(lte)
    _linked_with_rules_board(lte, fake)
    monkeypatch.setattr(bridge, "rule_plan", lambda project, pcb: ([], []))
    res = bridge.import_rules(lte)
    assert res["created"] == res["updated"] == [] and not res["backup"] and not fake.runs


def test_run_outjob_adds_ours_when_the_project_has_none(lte, fake):
    prj, _ = _linked_with_rules_board(lte, fake)
    res = bridge.run_outjob(lte)
    out = prj.parent / f"{prj.stem}.OutJob"
    assert res["added"] and out.is_file() and res["containers"] == ["Folder Structure", "PDF"]
    cmds = [c for c in fake.flat() if c[0] != "UNMARK"]
    assert [c[0] for c in cmds] == ["PROJECT", "ADDDOC", "SAVEPRJ", "OUTJOB", "OUTJOB", "REVERT"]
    assert cmds[1][1:] == (str(prj), str(out)) and cmds[3][1:3] == (str(out), "Folder Structure")
    assert cmds[3][4] == "GeneratedFiles" and cmds[4][2] == "PDF" and cmds[4][4] == "Publish"     # E14: the PDF container is published
    assert (pathlib.Path(res["backup"]) / prj.name).is_file()                  # the project file is copied first
    assert any(f.endswith(".GTL") for f in res["files"])


def test_run_outjob_uses_the_projects_own_outjob_and_the_gerber_set_is_found(lte, fake):
    import jlc_upload
    _linked_with_rules_board(lte, fake)
    bridge.run_outjob(lte)                       # the fake adds the OutJob to the project file, as Altium does
    fake.runs.clear()
    res = bridge.run_outjob(lte)
    assert not res["added"] and [c[0] for c in fake.flat() if c[0] != "UNMARK"] == ["PROJECT", "OUTJOB", "OUTJOB", "REVERT"]
    got = jlc_upload.find_set(lte)
    assert {p.suffix.upper() for p, _ in got["gerbers"]} >= {".GTL", ".GBL", ".GTS", ".GBS"}


def test_run_outjob_says_so_when_altium_wrote_nothing(lte, fake, monkeypatch):
    _linked_with_rules_board(lte, fake)
    monkeypatch.setattr(bridge, "run_commands", lambda commands, **kw: [])
    with pytest.raises(bridge.BridgeError, match="wrote no files"):
        bridge.run_outjob(lte)


def test_the_outjob_template_plots_the_copper_mask_silk_and_paste_layers():
    import outjob
    cfg = outjob.OUTJOB_TEMPLATE.split("OutputType3=Gerber")[1].split("Configuration3_Item1=")[1].split("\n")[0]
    plot = cfg.split("|Plot.Set=")[1].split("|")[0]
    for layer in ("16777217", "16842751", "16973830", "16973834", "16973832"):   # top, bottom, silk, mask, paste
        assert f"{layer}~1" in plot
    assert "16908289" not in cfg.split("AddToAllPlots.Set=")[1].split("|")[0]    # the outline is not in every plot


def test_the_new_actions_route_to_the_bridge_and_report(lte, fake):
    import serve
    _linked_with_rules_board(lte, fake)
    applied, _, refused = serve.apply_actions(lte, [{"type": "altium.import_rules"}, {"type": "altium.run_outjob"}])
    assert not refused
    assert applied[0].startswith("altium.import_rules:") and "added" in applied[0]
    assert applied[1].startswith("altium.run_outjob:") and "OutJob added" in applied[1]


def test_an_action_does_not_run_altium_again_when_the_agent_already_ran_the_bridge_this_turn(lte, fake):
    import time
    import serve
    _linked_with_rules_board(lte, fake)
    start = time.time() - 5
    bridge.import_rules(lte)
    bridge.run_outjob(lte)
    fake.runs.clear()
    acts = [{"type": "altium.import_rules"}, {"type": "altium.run_outjob"}]
    applied, _, refused = serve.apply_actions(lte, acts, turn_start=start)
    assert not refused and not fake.runs and all("already done earlier in this turn" in a for a in applied)
    applied, _, refused = serve.apply_actions(lte, acts, turn_start=time.time() + 60)     # an older run does not count
    assert not refused and fake.runs and not any("already done" in a for a in applied)


def test_the_new_actions_are_refused_not_raised_without_a_project(lte, fake):
    import serve
    applied, _, refused = serve.apply_actions(lte, [{"type": "altium.import_rules"}, {"type": "altium.run_outjob"}])
    assert not applied and len(refused) == 2 and all("No Altium project is linked" in r for r in refused)


def test_api_import_rules_and_run_outjob(lte, fake, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def post(path):
        req = urllib.request.Request(f"{base}{path}?project={lte}", method="POST", data=b"{}",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    try:
        for path in ("/api/altium/import-rules", "/api/altium/run-outjob"):
            code, body = post(path)                                  # nothing linked yet
            assert code == 400 and "No Altium project is linked" in body["error"]
        _linked_with_rules_board(lte, fake)
        code, body = post("/api/altium/import-rules")
        assert code == 200 and body["created"] + body["updated"] and set(body) >= {"skipped", "unconfirmed", "backup"}
        code, body = post("/api/altium/run-outjob")
        assert code == 200 and body["added"] and any(f.endswith(".GTL") for f in body["files"])
    finally:
        httpd.shutdown()
        httpd.server_close()


# ---- rules that the file has but Altium's open board lacks, and rules gone from the file

def _in_memory(names, total=None):
    return [f"RULEIN {n}" for n in names] + [f"RULESIN {len(names) if total is None else total}"]


def test_rules_in_altium_parses_the_log_and_ignores_a_partial_or_missing_list():
    assert bridge.rules_in_altium(["> RULESIN", "RULEIN Clearance 6mil", "RULEIN Width", "RULESIN 2"]) == ["Clearance 6mil", "Width"]
    assert bridge.rules_in_altium(["RULESIN none"]) is None and bridge.rules_in_altium([]) is None
    assert bridge.rules_in_altium(["RULEIN a", "RULESIN 2"]) is None             # cut short


def test_import_rules_ends_with_the_in_memory_listing(lte, fake):
    _, pcb = _linked_with_rules_board(lte, fake)
    bridge.import_rules(lte)
    cmds = _import_run(fake)
    assert cmds[-2:] == [("SAVE", str(pcb)), ("RULESIN", str(pcb))]
    _assert_drc_around(fake, cmds, pcb)


def test_import_rules_flags_a_rule_the_file_has_but_altiums_board_does_not(lte, fake, monkeypatch):
    _, pcb = _linked_with_rules_board(lte, fake)
    todo, _ = bridge.rule_plan(lte, pcb)
    names = [rec["NAME"] for rec, _ in todo]
    lost = names[0]
    mem = [names[1:]]
    board_had = bridge.rules_mod.read_pcbdoc(pcb)["rules"]      # what the file held before: it still holds it after Altium wrote the rest

    def run(cmds, **k):                  # Altium wrote the file (the read-back confirms every rule); memory lacks the first
        monkeypatch.setattr(bridge.rules_mod, "read_pcbdoc",
                            lambda p: {"rules": board_had + [dict(rec, NAME=rec["NAME"]) for rec, _ in todo]})
        return _in_memory(mem[0])
    monkeypatch.setattr(bridge, "run_commands", run)
    res = bridge.import_rules(lte)
    assert res["not_in_altium"] == [lost] and lost in res["unconfirmed"]
    assert lost in res["message"] and "Import again" in res["message"] and "would drop" in res["message"]
    mem[0] = names
    res = bridge.import_rules(lte)
    assert res["not_in_altium"] == [] and not res["message"] and lost not in res["unconfirmed"]
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: ["RULESIN none"])      # board not open: no verdict from memory
    assert bridge.import_rules(lte)["not_in_altium"] == []


def test_rules_missing_lists_the_advisor_rules_the_pcbdoc_file_lacks(lte, fake, monkeypatch):
    _, pcb = _linked_with_rules_board(lte, fake)
    todo, _ = bridge.rule_plan(lte, pcb)
    have = {r["NAME"] for r in bridge.rules_mod.read_pcbdoc(pcb)["rules"]}
    recs = bridge._plan_records(lte, pcb)
    miss = bridge.rules_missing(lte)
    assert miss and not set(miss) & have and set(miss) >= {rec["NAME"] for rec, _ in todo} - have
    monkeypatch.setattr(bridge, "_plan_records", lambda project, pcb: [r for r in recs if r["NAME"] in have])
    assert bridge.rules_missing(lte) == []


def test_rules_missing_is_empty_without_a_pcbdoc(lte, fake):
    assert bridge.rules_missing(lte) == []


def test_rules_never_imported_follows_the_import_log_of_this_pcbdoc(lte, fake):
    """What a Route click may import by itself: only the first import. The real plan is used (it merges the JLC values into the
    board's own rule names, so names cannot tell); once an import into this PcbDoc is logged, a missing rule is the student's edit."""
    assert bridge.rules_never_imported(lte) is False                       # no PcbDoc: nothing to say
    _, pcb = _linked_with_rules_board(lte, fake)
    assert bridge.rules_missing(lte)                                       # the fixture board lacks advisor rules
    assert bridge.rules_never_imported(lte) is True
    bridge._log(lte, "import-rules", pcb=str(pcb.parent / "Other.PcbDoc"), created=[], updated=[])
    assert bridge.rules_never_imported(lte) is True                        # an import into another board does not count
    bridge._log(lte, "import-rules", pcb=str(pcb), error="Altium refused a step")
    assert bridge.rules_never_imported(lte) is True                        # nor one that failed
    bridge._log(lte, "import-rules", pcb=str(pcb), created=["Width_JLC"], updated=[])
    assert bridge.rules_never_imported(lte) is False and bridge.rules_missing(lte)



def test_run_outjob_warns_when_the_rules_are_gone_from_the_pcbdoc(lte, fake, monkeypatch):
    _linked_with_rules_board(lte, fake)
    res = bridge.run_outjob(lte)
    assert any("no longer in the PcbDoc" in w and "Altium's defaults" in w for w in res["warnings"])
    monkeypatch.setattr(bridge, "rules_missing", lambda project: [])
    monkeypatch.setattr(bridge, "design_problems", lambda project: [])      # (the fixture's sheets are not on its fixture board)
    assert bridge.run_outjob(lte)["warnings"] == []


def test_the_agent_action_result_carries_the_outjob_warning(lte, fake, monkeypatch):
    import serve
    _linked_with_rules_board(lte, fake)
    applied, _, refused = serve.apply_actions(lte, [{"type": "altium.run_outjob"}])
    assert not refused and "WARNING" in applied[0] and "no longer in the PcbDoc" in applied[0]
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: _in_memory([]))
    applied, _, _ = serve.apply_actions(lte, [{"type": "altium.import_rules"}])
    assert "Altium's open board does not have" in applied[0]


def _usb_led_design(lte, monkeypatch, connected):
    """The linked project's netlist has R3 on +5V / V_LED; its PcbDoc (read stubbed) has the pads with or without the nets."""
    sheet = {"sections": [{"id": "A", "title": "T"}], "notes": [], "parts": [
        {"section": "A", "ref": "R3", "pins": [{"num": "1", "name": "1", "net": "+5V"}, {"num": "2", "name": "2", "net": "V_LED"}]},
        {"section": "A", "ref": "D1", "pins": [{"num": "1", "name": "K", "net": "GND"}, {"num": "2", "name": "A", "net": "V_LED"}]}]}
    for sid in store.sheet_ids(lte):
        (store.netlist_dir(lte) / f"{sid}.json").unlink()
    store.write_sheet(lte, "01", sheet)
    rows = [("R3", "1", "+5V" if connected else None), ("R3", "2", "V_LED" if connected else None),
            ("D1", "1", "GND"), ("D1", "2", "V_LED")]
    monkeypatch.setattr(bridge.rules_mod, "read_pcbdoc", lambda p: {"rules": [], "pads": [{"ref": r, "name": n, "net": v} for r, n, v in rows]})


def test_run_outjob_warns_when_the_board_does_not_carry_the_design(lte, fake, monkeypatch):
    _linked_with_rules_board(lte, fake)
    _usb_led_design(lte, monkeypatch, connected=False)
    res = bridge.run_outjob(lte)
    warn = " ".join(res["warnings"])
    assert "does not match the design" in warn and "V_LED" in warn and "R3-1" in warn and "R3-2" in warn
    import serve
    applied, _, _ = serve.apply_actions(lte, [{"type": "altium.run_outjob"}])
    assert "WARNING: The board does not match the design" in applied[0]


def test_run_outjob_has_no_design_warning_for_a_matching_board(lte, fake, monkeypatch):
    _linked_with_rules_board(lte, fake)
    _usb_led_design(lte, monkeypatch, connected=True)
    assert not [w for w in bridge.run_outjob(lte)["warnings"] if "design" in w]
    assert bridge.design_problems(lte) == []


# ---- unverified parts only warn (owner decision 24/11/2026); the board gate is in test_manufacturing_block.py

def test_manufacturing_outputs_are_not_refused_while_parts_are_unverified_they_warn(lte, fake, monkeypatch):
    monkeypatch.setattr(store, "manufacturing_warning", _REAL_WARNING)
    _linked_with_rules_board(lte, fake)
    msg = store.pins_warning(lte)
    assert msg.startswith("Warning (the outputs are still made): 3 parts have pins nobody checked against a datasheet: ") and "1 part has pins that differ from the datasheet: " in msg
    assert "pins nobody checked" not in store.manufacturing_warning(lte)


def test_no_warning_without_unverified_parts_and_do_not_buy_lines_do_not_count(lte, monkeypatch):
    rows = [{"line": "k1", "refs": ["D1"], "mpn": "", "status": "unverified", "issues": ""},
            {"line": "k2", "refs": ["R9"], "mpn": "", "status": "unverified", "issues": ""}]
    monkeypatch.setattr(store, "unverified_parts", lambda project, verify_new=True: rows)
    monkeypatch.setattr(store, "bom", lambda project, write=True: [{"key": "k2", "dnp": True}])
    assert "1 part has pins nobody checked against a datasheet: D1." in store.pins_warning(lte)
    monkeypatch.setattr(store, "unverified_parts", lambda project, verify_new=True: [])
    assert store.pins_warning(lte) == ""


def test_api_altium_outputs_lists_the_folder_altium_wrote(lte, tmp_path, monkeypatch):
    import jlc_upload
    prj = tmp_path / "Board"
    out = prj / "Project Outputs for Board"
    (out / "Gerber").mkdir(parents=True)
    (out / "NC Drill").mkdir()
    (out / "Gerber" / "a.GTL").write_text("x")
    (out / "Gerber" / "a.GBL").write_text("x")
    (out / "NC Drill" / "a.TXT").write_text("x")
    project_mod.set_altium_link(lte, project_file=str(prj / "Board.PrjPcb"), pcb_file="", outputs_dir=str(prj / "Outputs"))   # the stale folder
    res = jlc_upload.outputs_summary(lte)
    assert res["root"] == str(out) and res["files"] == 3 and res["newest"]
    assert {f["folder"]: f["files"] for f in res["folders"]} == {"Gerber": 2, "NC Drill": 1}


def test_api_altium_outputs_lists_every_folder_altium_wrote(lte, tmp_path):
    # 1d of the status table: the Outputs page showed only the first folder; files in the linked one were hidden
    import jlc_upload
    prj = tmp_path / "Board"
    (prj / "Project Outputs for Board" / "Gerber").mkdir(parents=True)
    (prj / "Project Outputs for Board" / "Gerber" / "a.GTL").write_text("x")
    (prj / "Fab" / "BOM").mkdir(parents=True)
    (prj / "Fab" / "BOM" / "bom.csv").write_text("x")
    (prj / "Outputs").mkdir()                       # empty: not listed
    project_mod.set_altium_link(lte, project_file=str(prj / "Board.PrjPcb"), pcb_file="", outputs_dir=str(prj / "Fab"))
    res = jlc_upload.outputs_summary(lte)
    assert res["files"] == 2 and res["root"] == str(prj / "Fab")
    assert res["roots"] == [str(prj / "Fab"), str(prj / "Project Outputs for Board")]
    assert {f["folder"]: f["files"] for f in res["folders"]} == {"Fab/BOM": 1, "Project Outputs for Board/Gerber": 1}


def test_run_outjob_puts_the_jlc_bom_in_the_bom_folder_when_altium_wrote_none(lte, fake):
    # T23: Altium's BOM output writes nothing without Excel; the folder stayed empty and the BOM came only from Export
    prj, _ = _linked_with_rules_board(lte, fake)
    res = bridge.run_outjob(lte)
    bom = [pathlib.Path(f) for f in res["files"] if pathlib.Path(f).parent.name == "BOM"]
    assert len(bom) == 1 and bom[0].name == f"{lte}_BOM_jlc.csv" and bom[0].is_file()
    assert bom[0].read_text(encoding="utf-8").splitlines()[0].startswith("Comment")


def test_run_outjob_leaves_a_bom_altium_wrote_alone(lte, tmp_path):
    out = tmp_path / "out"
    written = [str(out / "BOM" / "Bill of Materials.csv")]
    assert bridge._bom_into_outputs(lte, [out], written) == ([], []) and not (out / "BOM").exists()
    assert bridge._bom_into_outputs(lte, [out], [str(out / "Assembly" / "Bill of Materials-Board.xlsx")]) == ([], [])  # a student's OutJob


def test_the_advisor_bom_goes_into_the_empty_bom_folder_altium_made_and_says_so(lte, tmp_path):
    out = tmp_path / "Outputs"
    (out / "Production" / "BOM").mkdir(parents=True)
    (out / "Production" / "Gerber").mkdir()
    gtl = out / "Production" / "Gerber" / "a.GTL"
    gtl.write_text("x")
    added, notes = bridge._bom_into_outputs(lte, [tmp_path / "Other", out], [str(gtl)])
    assert added == [str(out / "Production" / "BOM" / f"{lte}_BOM_jlc.csv")] and pathlib.Path(added[0]).is_file()
    assert len(notes) == 1 and "advisor's JLC BOM" in notes[0]


def test_without_an_empty_bom_folder_it_goes_beside_the_files_of_this_run(lte, tmp_path):
    out = tmp_path / "Outputs"
    (out / "Production" / "Gerber").mkdir(parents=True)
    gtl = out / "Production" / "Gerber" / "a.GTL"
    gtl.write_text("x")
    added, _ = bridge._bom_into_outputs(lte, [tmp_path], [str(gtl)])
    assert added == [str(out / "Production" / "BOM" / f"{lte}_BOM_jlc.csv")]


def test_a_bom_that_cannot_be_made_is_a_warning(lte, tmp_path, monkeypatch):
    from skills import export_bom
    monkeypatch.setattr(export_bom, "export", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    added, notes = bridge._bom_into_outputs(lte, [tmp_path], [str(tmp_path / "Gerber" / "a.GTL")])
    assert added == [] and "disk full" in notes[0] and "BOM page" in notes[0]


def test_c39_a_batch_ends_by_focusing_the_projects_document():
    prj, pcb, sch = r"C:\A\Board\Board.PrjPcb", r"C:\A\Board\Board.PcbDoc", r"C:\A\Board\01 Main.SchDoc"
    out = bridge._with_focus([("PROJECT", prj), ("PCBBEGIN", pcb, "0"), ("PCBSAVE", pcb)])
    assert out[-1] == ("FOCUSDOC", pcb) and len(out) == 4
    out = bridge._with_focus([("PROJECT", prj), ("PLACE", sch, "R1"), ("SAVE", sch)])
    assert out[-1] == ("FOCUSDOC", sch)
    for same in ([("PROJECT", prj), ("DOCSTATE", pcb)],                                   # a read of the state shows nothing
                 [("PROJECT", prj), ("PCBSAVE", pcb), ("REVERT", pcb)],                    # the document was closed last
                 [("PCBSAVE", pcb)],                                                       # no project of its own
                 [("PROJECT", prj), ("PCBSAVE", r"C:\Other\Test.PcbDoc")]):                # not a document of this project's folder
        assert bridge._with_focus(same) == same
    assert "FOCUSDOC" in bridge.READ_ONLY


def test_c23_new_project_makes_the_pcbdoc_as_the_idea_says(lte, fake, monkeypatch):
    """The PcbDoc made with the project gets the Idea's layer stack and outline too, not only the one add_pcb makes."""
    seen = []

    def spec(project, prj, target):
        seen.append(target)
        return ({"layers": 4, "layers_source": "idea", "size_mm": [50, 50], "size_source": "idea"}, ["a note"], True)
    monkeypatch.setattr(bridge, "_apply_new_board_spec", spec)
    res = bridge.new_project(lte)
    assert seen == [pathlib.Path(res["pcb_file"])]
    assert res["layers"] == 4 and res["size_applied"] is True and res["size_mm"] == [50, 50] and res["notes"] == ["a note"]


def test_c39_a_document_in_a_sub_folder_of_the_project_is_focused_too():
    prj = r"C:\A\Board\Board.PrjPcb"
    sub = r"C:\A\Board\Sheets\01 Main.SchDoc"
    assert bridge._with_focus([("PROJECT", prj), ("SAVE", sub)])[-1] == ("FOCUSDOC", sub)
    assert bridge._with_focus([("PROJECT", prj), ("PCBSAVE", r"C:\A\Board2\X.PcbDoc")])[-1][0] != "FOCUSDOC"      # a sibling folder is not below it


def test_c23_the_new_board_is_closed_before_its_shape_is_written_in_the_file(lte, fake, monkeypatch):
    """plan_commands leaves the PcbDoc open (saved): a REVERT must run before _write_shape writes the file, or Altium's next save puts the default shape back."""
    order = []
    monkeypatch.setattr(bridge, "new_board_spec", lambda project: {"layers": 2, "layers_source": "idea", "size_mm": [50, 50], "size_source": "idea", "notes": []})
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, *a, **k: order.append([str(c[0]) for c in cmds]) or [])
    monkeypatch.setattr(bridge, "_write_shape", lambda pcb, box: order.append("write") or "")
    spec, notes, applied = bridge._apply_new_board_spec(lte, pathlib.Path("C:/x/a.PrjPcb"), pathlib.Path("C:/x/a.PcbDoc"))
    assert applied is True and order[-1] == "write" and order[-2] == ["PROJECT", "REVERT"]


def test_c23_the_create_warning_carries_the_new_boards_notes():
    import serve
    assert serve.create_warning({"skeleton_error": "no frames", "notes": ["The Idea has no confirmed board size."]}) == "no frames The Idea has no confirmed board size."
    assert serve.create_warning({"notes": ["a note"]}) == "a note" and serve.create_warning({}) == ""


def test_c23_the_agents_create_reports_the_new_boards_notes(lte, fake, monkeypatch):
    import serve
    monkeypatch.setattr(bridge, "create", lambda project: {"notes": ["The Idea has no confirmed board size: the new board keeps Altium's placeholder outline."]})
    applied, _, refused = serve.apply_actions(lte, [{"type": "altium.create_project"}])
    assert any(a.startswith("altium.create_project: The Idea has no confirmed board size") for a in applied) and not refused
