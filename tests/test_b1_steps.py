"""Batch B1 (13/12 live run): one-click step buttons, the stale Layout dot, route time, stalled-net words, Place chip words, parts-block hint, Update-from-Altium notice."""
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parent.parent
PREV = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def test_c31_a_resized_board_is_amber_not_hollow(empty):
    import stages
    lt = {"place": {"ok": True, "seq": 0, "stale": True}}
    st = stages.pcb_stage(empty, {"altium_ok": {"place-pcb": True}}, lt)
    assert st["state"] == "issues" and st["severity"] == "warn" and "changed since" in st["reason"] and st["next"]["label"] == "Route the board"
    lt = {"place": {"ok": True, "seq": 0, "stale": False}}
    assert stages.pcb_stage(empty, {"altium_ok": {"place-pcb": True}}, lt)["state"] == "in_progress"       # an unchanged board is as before
    lt = {"place": {"ok": True, "seq": 0, "stale": True}, "route": {"ok": True, "seq": 1, "stale": False, "summary": {}}}
    assert stages.pcb_stage(empty, {"altium_ok": {"route-pcb": True}}, lt)["state"] == "in_progress"       # the newest step is current: the older record's staleness is the route itself


def test_c34_route_summary_says_how_long():
    import serve
    s = "27 nets routed with 409 tracks and 89 vias, saved; own check: no open nets"
    assert serve._summary_with_time(s, 340).startswith("27 nets routed with 409 tracks and 89 vias in 5 min 40 s, saved")
    assert serve._summary_with_time(s, 42).startswith("27 nets routed with 409 tracks and 89 vias in 42 s,")
    assert serve._summary_with_time("something else", 42) == "something else"
    assert serve._summary_with_time(serve._summary_with_time(s, 340), 340).count("5 min 40 s") == 1
    assert "_summary_with_time(body.get(\"summary\")" in (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")


def test_c30_block_geometry():
    import board_results as br
    out = [0, 0, 60, 60]
    centred = br.block_geometry(out, [[10, 10, 50, 50]])
    assert not centred["hint"]
    corner = br.block_geometry(out, [[0, 0, 40, 40]])       # old corner: right third and top empty
    assert corner["off_centre"] and corner["hint"]
    small = br.block_geometry(out, [[25, 25, 35, 35]])      # centred but a large empty area
    assert small["empty"] and small["hint"] and not small["off_centre"]
    assert br.block_geometry(out, []) is None


def test_ui_one_question_instead_of_two_clicks():
    run = PREV[PREV.index("async function pvRunStep"):PREV.index("function pvResultTone")]
    assert "r.needs_replace && !replace" in run and "askConfirm(" in run and "pvRunStep(step, true" in run       # C26/C35/C36
    click = PREV[PREV.index("onAct('altium-step'"):PREV.index("onAct('alt-update-now'")]
    assert "askConfirm(" in click and "alt: 'Route all again'" in click and "pvNote.pcb = " not in click.split("onAct('altium-step-stop'")[0].split("const PV_NEXT_RUNS")[0]


def test_ui_next_route_button_runs_the_step():          # C32, generalised by E2E 20/12 #1 (shell.js NEXT_RUN_BUTTON)
    shell = (REPO / "ui" / "js" / "shell.js").read_text(encoding="utf-8")
    i = shell.index("const NEXT_RUN_BUTTON")
    seg = shell[i:shell.index("onAct('now-open'")]
    assert "route: '[data-act=\"altium-step\"][data-step=\"route\"]" in seg and "place: '[data-act=\"altium-step\"][data-step=\"place\"]" in seg
    assert "d.run" in seg and "b.click()" in seg and "textContent" not in seg       # the page's own button is pressed, keyed by the record's run
    assert "const PV_NEXT_RUNS" not in PREV                                          # no second copy of the run in previews.js


def test_ui_stalled_nets_words_and_place_chip_and_unsynced_cause():
    assert "improving" in PREV and "p.unit !== 'nets'" in PREV                  # C33
    label = PREV[PREV.index("function pvWarnLabel"):PREV.index("function pvWarnGroupsHTML")]
    assert "for information" in label and "needs" in label                      # C24
    assert "kind: 'unsynced'" in PREV and "pvAltChanged" in PREV                # C38
    assert re.search(r"pvBlockHint\(\)", PREV) and "parts_block" in PREV       # C30


# ---- review round 1 -------------------------------------------------------------------------------------------------------------------------

def test_d1_apply_rules_does_not_make_the_layout_step_stale(empty, monkeypatch):
    import board_results as br
    sha = {"v": "aaa"}
    monkeypatch.setattr(br, "_pcb", lambda project: ("x.PcbDoc", sha["v"]))
    monkeypatch.setattr(br, "_stale", lambda project, rec: bool(rec) and rec.get("pcb_sha256") != sha["v"])
    br.record(empty, "place", {"placed": ["R1"]})
    br.record(empty, "route", {"routed": ["N1"], "failed": []})
    assert not br.latest(empty)["place"]["stale"]
    sha["v"] = "bbb"                                    # Apply rules wrote the rules into the PcbDoc
    assert br.latest(empty)["place"]["stale"]
    assert br.rebase_after_rules(empty, "aaa") == 2
    last = br.latest(empty)
    assert not last["place"]["stale"] and not last["route"]["stale"] and last["route"]["seq"] > last["place"]["seq"]       # order kept
    assert br.rebase_after_rules(empty, "aaa") == 0       # nothing on the old file is left to carry
    sha["v"] = "ccc"                                    # a hand edit afterwards is still seen
    assert br.latest(empty)["place"]["stale"]
    srv = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert srv.count("_import_rules_kept(project, bridge)") >= 3 and "bridge.import_rules(project)" not in srv.replace("res = bridge.import_rules(project)", "")


def test_d1_rebase_skips_a_record_made_on_another_file(empty, monkeypatch):
    import board_results as br
    cur = {"v": "aaa"}
    monkeypatch.setattr(br, "_pcb", lambda project: ("x.PcbDoc", cur["v"]))
    br.record(empty, "place", {"placed": ["R1"]})
    cur["v"] = "bbb"
    br.record(empty, "route", {"routed": ["N1"], "failed": []})       # made on bbb
    cur["v"] = "ccc"
    assert br.rebase_after_rules(empty, "bbb") == 1                 # only the route; the place on "aaa" is not carried


def test_d2_stall_words_only_for_the_router_heartbeat():
    seg = PREV[PREV.index("const pvProgressFormat"):PREV.index("const pvRunWords")]
    assert "typeof p.ceiling_s !== 'number'" in seg       # the drawing stage reports the same count without ceiling_s


def test_d3_place_chip_says_which_warnings_are_in_findings_and_why_the_count_moves():
    label = PREV[PREV.index("function pvWarnLabel"):PREV.index("function pvWarnGroupsHTML")]
    assert "also in Findings" in label and "PV_WARN_IN_FINDINGS" in PREV and "for information" in label
    assert "pvPlaceWarned" in PREV and "n.diff" in PREV and "parts you moved by hand stay where you put them" in PREV and "pvPlaceWarned.project === PROJECT" in PREV and "n.diff.hand" in PREV


def test_d4_next_runs_from_any_other_page_but_never_while_amber():
    """E2E 20/12 #1 replaced "only from Rules and Outputs": a Next that names its step starts it from any other page. A stage with a flag
    raised still only opens its page, because the server gives such a record no run (stages.py)."""
    import stages
    st = [stages._stage("idea", "clean"), stages._stage("bom", "clean"), stages._stage("sch", "clean"),
          stages._stage("pcb", "issues", "x", "warn", 1, next_={"label": "Route the board", "act": "go:pcb"})]
    top = stages.derive_now({}, st)[0]
    assert "run" not in top and top["button"] == "Go to Layout"
    shell = (REPO / "ui" / "js" / "shell.js").read_text(encoding="utf-8")
    assert "if (d.run && d.to && d.stage !== d.to) await nextRunPress(" in shell


def test_d5_route_time_is_in_the_stored_summary_before_run_end():
    srv = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    inner = srv[srv.index("    summary = STEP_SUMMARY[step](res)"):srv.index("    _run_end(project, summary=summary")]
    assert "_summary_with_time(summary," in inner
    import serve
    s = "27 nets routed with 409 tracks and 89 vias in 5 min 40 s, saved"
    assert serve._summary_with_time(s, 341) == s           # a second stamp with other seconds is not added


def test_d6_confirm_buttons_say_what_happens_to_hand_work_and_block_hint_keeps_place_label():
    run = PREV[PREV.index("async function pvRunStep"):PREV.index("function pvResultTone")]
    assert "keep my hand routing" in run and "remove hand routing" in run and "lose my hand edits" in run and "keep my hand moves" in run and "r.done_first" in run
    assert "edits you made by hand in Altium are lost" in PREV[PREV.index("const PV_STEPS"):PREV.index("place: {url")]
    hint = PREV[PREV.index("function pvBlockHint"):PREV.index("onAct('pcb-size-set'")]
    assert "again: 'place'" in hint and "replace: 'place'" not in hint


def test_d5_chat_route_says_how_long_too():
    srv = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert "_summary_with_time(said, time.time() - t_step)" in srv
    import serve
    assert " in 1 s" not in serve._summary_with_time("4 nets routed with 9 tracks and 1 vias, saved", 0.4)       # an instant fake run says nothing


def test_e1_rebase_never_carries_a_rule_check(empty, monkeypatch):
    import board_results as br
    cur = {"v": "aaa"}
    monkeypatch.setattr(br, "_pcb", lambda project: ("x.PcbDoc", cur["v"]))
    br.record(empty, "place", {"placed": ["R1"]})
    br.record(empty, "route", {"routed": ["N1"], "failed": [], "drc_total": 0, "drc_clean": True})
    br.record(empty, "drc", {"total": 0, "clean": True})
    cur["v"] = "bbb"
    assert br.rebase_after_rules(empty, "aaa") == 2         # place and route only; the DRC record is not carried
    recs = [r for r in br.records(empty) if r["pcb_sha256"] == "bbb"]
    assert [r["op"] for r in recs] == ["place", "route"] and all(not r.get("drc") for r in recs)


def test_e2_ceiling_s_reaches_the_page_and_hand_labels_follow_ignore_hand():
    srv = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert '"quiet_s", "ceiling_s")' in srv
    assert "ignoreHand ? 'Replace the placement, move every part anew'" in PREV and "pvKeepsHand() && !ignoreHand" in PREV


def test_f4_one_progress_format_gives_what_on_count_and_usual_time():
    seg = PREV[PREV.index("const pvProgressFormat"):PREV.index("function pvStallWords")]
    assert "o.what" in seg and "o.on" in seg and "o.done" in seg and "o.usual" in seg and "!/\\d/.test(t)" in seg   # a count already in the words is not doubled
    stall = PREV[PREV.index("function pvStallWords"):PREV.index("const pvRunWords")]
    assert "pvProgressFormat(" in stall and "opsSay(pvBusy)" in stall      # the stall words show the usual time of earlier runs (C33)
