"""WIN-RUN 11/12 W4 and W5: a diff pair extra rule is judged by the board's own rule; a rule the script never writes is covered, not 'differs'."""
import rules as rules_mod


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
