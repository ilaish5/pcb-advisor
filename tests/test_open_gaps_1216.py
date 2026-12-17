"""The three gaps left open by the live re-check of 16/12: the filled button is the header's Now, Place asks nothing when nothing moved since the
last Keep (C54), and a board fault the Keep itself cured is not told as a warning of the new board."""
import pathlib
import re

import pytest
import test_f5_keep_design as kd
import test_f5_keep_place as kp
from altium import bridge

rig = kd.rig
SHELL = (pathlib.Path(__file__).resolve().parents[1] / "ui/js/shell.js").read_text(encoding="utf-8")
EMPTY = "Altium refused a step: the board already has 47 parts or copper objects; nothing was changed"


def _ask_altium_like_the_real_check(rig, monkeypatch):
    """PCBCHECK without replace refuses a board that holds parts, as AdvisorBridge.pas does."""
    def altium(cmds, **kw):
        if cmds[-1][0] == "PCBCHECK" and cmds[-1][2] == "0":
            raise bridge.BridgeError(EMPTY)
        return rig.altium(cmds, **kw)
    monkeypatch.setattr(bridge, "run_commands", altium)


def _place_without_replace(rig):
    return bridge.place_on(rig.prj, rig.pcb, rig.lib, kd.copy.deepcopy(rig.design), size=(30, 25), replace=False, layers=rig.layers)


def test_place_without_replace_answers_when_nothing_moved_since_the_keep(rig, monkeypatch):
    rig.move("R2", 26.0, 20.0)
    rig.place()                                   # the Keep
    _ask_altium_like_the_real_check(rig, monkeypatch)
    res = _place_without_replace(rig)
    assert res["unchanged"] and rig.writes == 1 and res["kept_by_hand"] == ["R2"]


def test_place_without_replace_refuses_a_new_hand_move_and_a_first_one(rig, monkeypatch):
    _ask_altium_like_the_real_check(rig, monkeypatch)
    with pytest.raises(bridge.BridgeError, match="already has 47 parts"):      # no hand move at all: today's question
        _place_without_replace(rig)
    rig.move("R2", 26.0, 20.0)
    with pytest.raises(bridge.BridgeError, match="already has 47 parts"):
        _place_without_replace(rig)
    assert rig.writes == 1


def test_place_without_replace_never_writes_a_board_that_no_longer_fits_the_design(rig, monkeypatch):
    rig.move("R2", 26.0, 20.0)
    rig.place()
    rig.design[0]["pins"][0]["net"] = "B"
    _ask_altium_like_the_real_check(rig, monkeypatch)
    with pytest.raises(bridge.BridgeError, match="already has 47 parts"):
        _place_without_replace(rig)
    assert rig.writes == 1


def test_an_overlap_the_keep_cured_is_not_said_and_one_still_there_is(rig, monkeypatch):
    real = kd.layout.verify_layout
    cured, stays = "R1 and R2 overlap on the board (pads, 3D body or silkscreen)", "R2 and R3 overlap on the board (pads, 3D body or silkscreen)"
    rig.move("R2", 26.0, 20.0)
    rig.design[0]["pins"][0]["net"] = "B"          # the Keep has to write
    monkeypatch.setattr(kd.layout, "verify_layout", lambda *a, **k: real(*a, **k) + ([cured, stays] if rig.writes == 1 else [stays]))
    res = rig.place()
    said = " ".join(map(str, res["warnings"]))
    assert rig.writes == 2 and not res["problems"]
    assert stays in said and cured not in said


SETTLED = "{can_place: true, refusal: null, hand: ['U1'], moved_now: [], missing: [], flipped: []}"


def test_the_page_asks_nothing_when_nothing_moved_since_the_keep():
    out = kp._page("true", SETTLED)
    assert out["asked"] == [] and out["sent"][-1] == ["/api/altium/place", {"replace": False}]


def test_a_missing_part_still_asks_and_does_not_tell_an_old_move_as_new():
    out = kp._page("true", SETTLED.replace("missing: []", "missing: ['C5']"))
    assert len(out["asked"]) == 1 and out["asked"][0]["text"].startswith("You placed U1 by hand earlier. Keep the other parts")
    assert out["sent"][-1] == ["/api/altium/place", {"replace": True}]


def test_the_unchanged_answer_offers_place_everything_again():
    out = kp._page("true", SETTLED, "await pvFinish('place', {summary: 'Nothing else had to move.', unchanged: true, kept_by_hand: ['U1'], warnings: []}, false, {replace: false});")
    assert "Place everything again" in out["acts"]


def test_the_stage_button_is_always_the_filled_one():
    fn = re.search(r"function stageNextBtn\(.*?\n\}\n", SHELL, re.S).group(0)
    assert "kind: 'pri', act: 'stage-next'" in fn and "'line'" not in fn


def test_on_its_own_page_the_step_the_now_names_is_the_filled_button():
    run = "S = {now: [{id: 'stage:pcb', what: 'Route the board', page: 'pcb', run: 'route'}]}; asked.push(pvStepBtn('route'), pvStepBtn('place'));"
    route, place = kp._page("true", SETTLED, run)["asked"]
    assert 'class="btn pri' in route and 'class="btn line' in place


# ---------------------------------------------------------------- 17/12: the three small gaps of the live re-check

ROOT = pathlib.Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "js"


def test_c52_the_chat_is_not_drawn_before_the_project_is_read():
    chat = (UI / "chat.js").read_text(encoding="utf-8")
    fn = chat[chat.index("function renderThread(force) {"):chat.index("function chatRenderFailed")]
    assert fn.index("if (!S || !Array.isArray(S.chat)) return;") < fn.index("renderThreadInner")


def test_c53_no_check_altium_again_while_our_own_create_starts_it():
    a = SHELL.index("function altiumGateApply(root)")
    fn = SHELL[a:SHELL.index("/* ALTIUM-REACH END */", a)]
    assert "altiumCreating) return 0;" in fn and fn.index("altiumCreating) return 0;") < fn.index("querySelectorAll")


def test_c51_a_red_message_stays_on_its_page():
    out = (UI / "views" / "outputs.js").read_text(encoding="utf-8")
    assert "if (!naFail(t)) toast(t, null, {bad: true}); return; }" in out
    go = SHELL[SHELL.index("function go(p, t) {"):SHELL.index("const NEIGHBOUR")]
    assert "tb.classList.contains('bad')" in go and "mainKey() !== was) tb.hidden = true;" in go


def test_back_to_the_previous_placement_shows_it_is_working():
    pv = (UI / "views" / "previews.js").read_text(encoding="utf-8")
    h = pv[pv.index("onAct('altium-place-back'"):pv.index("onAct('altium-reload-board'")]
    assert h.index("waiting: true") < h.index("api('/api/altium/place-back'")
    assert "if (pvNote[page] && pvNote[page].waiting) return" in pv


def test_the_way_back_stays_in_the_layout_header_after_a_reload():
    pv = (UI / "views" / "previews.js").read_text(encoding="utf-8")
    assert "pvStepBtn('drc') + pvBackMenu()" in pv
    fn = pv[pv.index("function pvBackMenu()"):pv.index("function pvStepNote")]
    assert "S.previous_placement.made" in fn and "act: 'altium-place-back'" in fn


def test_a_route_with_no_new_pour_pours_the_boards_own_pour_again_before_the_save():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from altium import route
    items = [{"kind": "track", "layer": next(iter(route.TRACK_LAYERS)), "x1": 0, "y1": 0, "x2": 1, "y2": 0, "width": 0.2, "net": "A"}]
    c = route.route_commands("X.PcbDoc", items)
    assert c[-2] == ("REPOUR", "X.PcbDoc") and c[-1][0] == "PCBSAVE"
    c = route.route_commands("X.PcbDoc", items, pour_net="GND", box=(0, 0, 10, 10))
    assert "REPOUR" not in [x[0] for x in c]
    pas = (ROOT / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8")
    assert "else if (Cmd = 'REPOUR') then PcbRepour(Field(Line, 1))" in pas and "procedure PcbRepour(Path: String);" in pas


def test_the_drc_pours_the_pours_again_first_so_altium_asks_nothing():
    pas = (ROOT / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8")
    drc = pas[pas.index("procedure PcbDrc("):pas.index("function DocDirty(")]
    assert drc.index("RepourAll(B);") < drc.index("RunBatchDesignRuleCheck")
    assert pas.index("function RepourAll(") < pas.index("procedure PcbDrc(")


def test_the_autorouter_has_the_connection_lines_to_route():
    pas = (ROOT / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8")
    fn = pas[pas.index("procedure PcbSitus("):]
    assert fn.index("B.ConnectivelyValidateNets;") < fn.index("RunProcess('PCB:AutoRoute');")


def test_the_autorouter_runs_on_the_board_in_front():
    pas = (ROOT / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas").read_text(encoding="utf-8")
    fn = pas[pas.index("procedure PcbSitus("):]
    assert fn.index("if (not FrontBoard(Path)) then") < fn.index("Locked := TInterfaceList.Create;")
    front = pas[pas.index("function FrontBoard("):pas.index("procedure PcbSitus(")]
    assert "Client.ShowDocument(D);" in front and "PCBServer.GetCurrentPCBBoard" in front
