"""WIN-RUN 11/12 W4 and W5: a diff pair extra rule is judged by the board's own rule; a rule the script never writes is covered, not 'differs'."""
import rules as rules_mod
from test_server import server  # noqa: F401  (the real handler on an ephemeral port)


def _dp(name, gap, width="6mil"):
    return {"NAME": name, "RULEKIND": "DiffPairsRouting", "ENABLED": "TRUE", "SCOPE1EXPRESSION": "All", "SCOPE2EXPRESSION": "All", "PRIORITY": "1",
            "MINLIMIT": gap, "MAXLIMIT": gap, "MOSTFREQGAP": gap, "TOPLAYER_MINWIDTH": width, "TOPLAYER_MAXWIDTH": width, "TOPLAYER_PREFWIDTH": width}


def _setup(monkeypatch, tmp_path, extra, board):
    import altium.bridge as bridge
    pcb = tmp_path / "a.PcbDoc"
    monkeypatch.setattr(bridge, "_project_pcb", lambda p: pcb)
    monkeypatch.setattr(bridge, "_plan_records", lambda p, f: [extra])
    monkeypatch.setattr(rules_mod, "read_pcbdoc", lambda f: {"rules": board})
    return bridge


def test_w4_diff_pair_extra_written_onto_the_boards_own_rule_is_not_missing(monkeypatch, tmp_path):
    bridge = _setup(monkeypatch, tmp_path, _dp("DiffPair_6_8", "8mil"), [_dp("DiffPairsRouting", "8mil")])
    assert bridge.rules_missing("x") == []


def test_w4_still_missing_when_the_boards_own_rule_has_other_values(monkeypatch, tmp_path):
    bridge = _setup(monkeypatch, tmp_path, _dp("DiffPair_6_8", "8mil"), [_dp("DiffPairsRouting", "10mil")])
    assert bridge.rules_missing("x") == ["DiffPair_6_8"]


def test_w4_still_missing_when_the_board_has_no_or_two_own_rules(monkeypatch, tmp_path):
    assert _setup(monkeypatch, tmp_path, _dp("DiffPair_6_8", "8mil"), []).rules_missing("x") == ["DiffPair_6_8"]
    two = [_dp("A", "8mil"), _dp("B", "8mil")]
    assert _setup(monkeypatch, tmp_path, _dp("DiffPair_6_8", "8mil"), two).rules_missing("x") == ["DiffPair_6_8"]


def test_w5_a_tenting_preset_rule_the_script_never_writes_is_covered_not_differs():
    preset = rules_mod.get_jlc_preset({}).get("rules", [])
    via = next(r for r in preset if r["name"] == "SolderMaskExpansion_Via")
    board = [{"NAME": "SolderMaskExpansion", "RULEKIND": "SolderMaskExpansion", "ENABLED": "TRUE", "EXPANSION": "0mil",
              "SCOPE1EXPRESSION": "All", "SCOPE2EXPRESSION": "All", "PRIORITY": "1", "ISTENTINGTOP": "FALSE"}]
    row = next(r for r in rules_mod.diff_rules(board, preset) if r["rule"] == via["name"])
    assert row["status"] == "match" or row.get("tool_covered") is True
    assert row.get("tool_covered") is True and ".RUL" in row["detail"]
    # the other rules carry no such flag
    assert not [r for r in rules_mod.diff_rules(board, preset) if r["rule"] != via["name"] and r.get("tool_covered")]


def test_w8_gate_chip_names_the_reject_items_not_waiting_for_the_board():
    import pathlib
    js = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views" / "outputs.js").read_text(encoding="utf-8")
    assert "g.reject ? `${plural(g.reject, 'DRC item')} JLC would reject`" in js
    assert js.index("g.reject ? `${plural") < js.index("waiting for ${OUT_WAITS")


# ---- W11: the folder rows of the Outputs list list their files; files are served only from those folders
def _linked_outputs(empty, tmp_path):
    import project as project_mod
    alt = tmp_path / "alt"
    gdir = alt / "Project Outputs for X" / "Gerber"
    gdir.mkdir(parents=True)
    (gdir / "board.GTL").write_text("%FSLAX24Y24*%\n%MOMM*%\nD10*\nX0Y0D02*\nX10000Y0D01*\nM02*\n", encoding="utf-8")
    (gdir / "board.GKO").write_text("M02*\n", encoding="utf-8")
    (alt / "secret.txt").write_text("not in an outputs folder", encoding="utf-8")
    meta = project_mod.load_meta(empty)
    meta["altium"] = {"project_file": str(alt / "x.PrjPcb"), "pcb_file": "", "outputs_dir": ""}
    project_mod.save_meta(empty, meta)
    return alt


def test_w11_a_folder_row_lists_its_files_and_serves_them(empty, tmp_path):
    import jlc_upload
    _linked_outputs(empty, tmp_path)
    folders = [f["folder"] for f in jlc_upload.outputs_summary(empty)["folders"]]
    assert folders == ["Gerber"]
    names = [f["name"] for f in jlc_upload.outputs_files(empty, "Gerber")["files"]]
    assert names == ["board.GKO", "board.GTL"]
    assert jlc_upload.outputs_file(empty, "Gerber", "board.GTL").read_text(encoding="utf-8").startswith("%FS")
    assert jlc_upload.outputs_files(empty, "Nope")["files"] == []


def test_w11_nothing_outside_the_listed_folders_is_served(empty, tmp_path):
    import jlc_upload
    _linked_outputs(empty, tmp_path)
    for folder, name in [("Gerber", "../../secret.txt"), ("Gerber", r"..\..\secret.txt"), ("..", "secret.txt"), ("../..", "secret.txt"),
                         ("Gerber", "/etc/passwd"), ("Gerber", ""), ("Gerber", "nothere.gtl"), ("Gerber", "..")]:
        try:
            jlc_upload.outputs_file(empty, folder, name)
        except jlc_upload.UploadError:
            continue
        raise AssertionError(f"served {folder!r} {name!r}")


def test_w11_the_outputs_view_has_a_files_toggle_with_view_for_gerber_layers():
    import pathlib
    js = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views" / "outputs.js").read_text(encoding="utf-8")
    gv = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views" / "gerbview.js").read_text(encoding="utf-8")
    assert "out-alt-files" in js and "/api/altium/outputs/files" in js and "act: 'gerber-view'" in js and "folder:" in js
    assert "/api/altium/outputs/file?" in gv and "d.folder" in gv


def test_w4_the_route_gate_passes_when_the_diff_pair_extra_sits_on_the_boards_own_rule(monkeypatch, tmp_path):
    import altium.bridge as bridge
    bridge_ = _setup(monkeypatch, tmp_path, _dp("DiffPair_6_8", "8mil"), [_dp("DiffPairsRouting", "8mil")])
    reached = type("Reached", (Exception,), {})

    def stop(*a, **k):
        raise reached()
    monkeypatch.setattr(bridge, "_linked", lambda p: tmp_path / "x.PrjPcb")
    monkeypatch.setattr(bridge, "capabilities_cached", stop)          # the first call after the rules gate
    try:
        bridge_.route_pcb("x")
    except reached:
        return
    except bridge.BridgeError as exc:
        raise AssertionError(f"the route gate refused: {exc}")
    raise AssertionError("route_pcb did not get past the gate")


def test_w11_the_file_route_serves_a_non_ascii_file_name(empty, tmp_path, server):
    import urllib.parse
    import urllib.request
    alt = _linked_outputs(empty, tmp_path)
    (alt / "Project Outputs for X" / "Gerber" / "לוח.GTL").write_bytes(b"%FSLAX24Y24*%\nM02*\n")
    url = f"{server}/api/altium/outputs/file?project={empty}&folder=Gerber&name={urllib.parse.quote('לוח.GTL')}"
    with urllib.request.urlopen(url, timeout=10) as r:
        assert r.status == 200 and r.read() == b"%FSLAX24Y24*%\nM02*\n"
        assert "UTF-8''" + urllib.parse.quote("לוח.GTL") in r.headers["Content-Disposition"]


def test_w11_disposition_helper_ascii_unchanged_and_non_ascii_gets_fallback_and_star():
    import urllib.parse
    import serve
    assert serve._disposition("attachment", "board.GTL") == "attachment; filename=\"board.GTL\"; filename*=UTF-8''board.GTL"
    v = serve._disposition("inline", "לוח.GTL")
    v.encode("latin-1")
    assert v.startswith('inline; filename="') and "filename*=UTF-8''" + urllib.parse.quote("לוח.GTL") in v
    assert serve._disposition("attachment", "לוח") == "attachment; filename=\"file\"; filename*=UTF-8''" + urllib.parse.quote("לוח")


def test_w11_new_project_names_are_english_only(home, server):
    """Owner, 11/12: a new project's name is English letters, digits, space, - and _; anything else is refused
    with one message saying what is allowed (the page shows the server's error in its notice)."""
    import json
    import urllib.error
    import urllib.request

    def new(name):
        req = urllib.request.Request(f"{server}/api/projects/new", data=json.dumps({"name": name}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    code, body = new("Door sensor_v2-A")
    assert code == 200 and body["created"] == "Door-sensor_v2-A"
    code, body = new("חיישן דלת")
    assert code == 400 and body["error"] == "Use English letters, digits, spaces, - and _ only."
    for ch in '/\\:*?"<>|':
        code, body = new(f"board{ch}x")
        assert code == 400 and "English letters" in body["error"], ch
    code, body = new("___")
    assert code == 400


def test_w11_rul_download_with_a_hebrew_project_name(home, server):
    """A project made before the English-only rule still opens and downloads (no migration, no block)."""
    import urllib.parse
    import urllib.request
    import project
    name = project.create("פרויקט", title="T")
    url = f"{server}/api/rules/export?project={urllib.parse.quote(name)}"
    with urllib.request.urlopen(url, timeout=10) as r:
        cd = r.headers["Content-Disposition"]
        assert r.status == 200 and "filename*=UTF-8''" in cd and cd.split("filename*=UTF-8''")[1].endswith(".RUL")
