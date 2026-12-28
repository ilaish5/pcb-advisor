"""Live run 12/12 (O2 P Q R) fixes: F1 a resize that cannot work is refused at once and said as a failure; F2 one coverage for the advice,
the Place warning, the Place refusal and the chat; F3 the Check board chip has one tone live and after a reload."""
import json
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

from altium import bridge, layout  # noqa: E402
from test_altium_layout import FPS, PARTS  # noqa: E402
from test_altium_place import _resize_fakes  # noqa: E402

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


# ---- F1: routing that would lie outside the new outline: refused before any Altium run, and shown as a failure
def test_f1_resize_with_routing_outside_is_refused_before_altium_runs(tmp_path, monkeypatch):
    import altium.pcbdoc as pcbdoc
    sent, shape = _resize_fakes(monkeypatch, tmp_path)
    orig = pcbdoc.read_pcbdoc
    extra = {"layer": 1, "x1_mm": 10.0, "y1_mm": 10.0, "x2_mm": 90.0, "y2_mm": 10.0, "in_component": False}
    monkeypatch.setattr(pcbdoc, "read_pcbdoc", lambda p, geometry=False: {**orig(p, geometry), "tracks": list(orig(p, geometry).get("tracks", [])) + [extra]})
    with pytest.raises(bridge.BridgeError) as exc:
        bridge.resize_outline("p", 60, 50)
    msg = str(exc.value)
    assert "routing outside 60 x 50 mm" in msg and "place the parts again first" in msg and "then set the size" in msg
    assert sent == []                                  # not one Altium command (the 30 s run) was sent


def test_f1_a_resize_with_no_outlineresize_line_succeeds_when_the_readback_shows_the_new_outline(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path)               # Altium's normal success path logs nothing about the resize
    real = bridge.run_commands
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: [l for l in real(cmds, **kw) if not l.startswith("outlineresize")])
    res = bridge.resize_outline("p", 60, 50)
    assert res["box"] == [0.0, 0.0, 60.0, 50.0] and res["problems"] == []


def test_f1_a_resize_whose_readback_is_still_the_old_outline_fails_with_a_reason(tmp_path, monkeypatch):
    _resize_fakes(monkeypatch, tmp_path)
    real = bridge.run_commands
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: real([c for c in cmds if c[0] != "OUTLINERESIZE"], **kw))
    monkeypatch.setattr(bridge, "_write_shape", lambda p, box: "")     # nothing changed: the shape and the saved outline stay old
    monkeypatch.setattr(bridge, "_restore", lambda *a, **k: True)
    with pytest.raises(bridge.BridgeError, match="saved board outline is not 60 x 50 mm"):
        bridge.resize_outline("p", 60, 50)


def test_f1_the_page_shows_a_refused_resize_as_a_failure():
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    # AF: both resize buttons (the idea's size, the recommended size) go through the one pcbResize, so the failure toast is written once
    assert js.count("'The board could not be resized', null, {bad: true}") == 1
    assert "pcbResize(el, w, h, true)" in js and "pcbResize(el, o.idea[0], o.idea[1], false)" in js


# ---- F2: one coverage
def test_f2_advice_warning_refusal_and_chat_state_one_percent_and_one_size(monkeypatch):
    import altium.pcbdoc as pcbdoc
    import agent
    many = [dict(p) for p in PARTS] + [{"ref": f"HX{i}", "footprint": "HDR", "pins": []} for i in range(30)]
    side = 0
    for side in (12, 10, 9, 8, 7, 6, 5):
        if any("no room left" in e for e in layout.plan_placement(many, FPS, [0, 0, side, side])["errors"]):
            break
    monkeypatch.setattr(bridge, "_fit_inputs", lambda project: (many, FPS))
    monkeypatch.setattr(bridge, "_board_size", lambda project: (70.0, 70.0))               # the idea says 70, the board file says `side`
    monkeypatch.setattr(bridge, "_project_pcb", lambda project: ROOT / "README.md" if (ROOT / "README.md").is_file() else pathlib.Path(__file__))
    monkeypatch.setattr(pcbdoc, "board_shape_box", lambda p: [10.0, 10.0, 10.0 + side, 10.0 + side])
    advice = bridge.board_size_advice("x")
    fit = bridge.board_fit_check("x")
    refusal = [e for e in layout.plan_placement(many, FPS, [10, 10, 10 + side, 10 + side])["errors"] if "no room left" in e][0]
    pct = advice["fill_pct"]
    assert advice["board_mm"] == [side, side] and "board file" in advice["board_source"] and pct > 55
    assert f"{pct}% would be covered" in fit["text"] and f"{pct}% would be covered" in refusal
    rec = advice["recommended_mm"]
    assert rec and layout.size_words(rec) in refusal and f"Try about {rec[0]:g} x {rec[1]:g} mm" in fit["text"]
    text = agent._summary({"project": "x", "bom": []})
    assert "board_size_advice" in text and f"{rec[0]}, {rec[1]}" in text.replace("[", "").replace("]", "") or f"{rec[0]},{rec[1]}" in text


def test_f2_without_a_board_file_the_idea_size_is_the_basis(monkeypatch):
    est = [{"ref": f"U{i}", "footprint": "QFN-48", "package": "QFN-48"} for i in range(1, 5)] + \
          [{"ref": f"C{i}", "footprint": "0603", "package": "0603"} for i in range(1, 40)]
    monkeypatch.setattr(bridge, "_fit_inputs", lambda project: (est, {}))
    monkeypatch.setattr(bridge, "_board_size", lambda project: (25.0, 25.0))
    monkeypatch.setattr(bridge, "_project_pcb", lambda project: (_ for _ in ()).throw(bridge.BridgeError("no pcb")))
    assert bridge.board_fit_check("x")["source"] == "idea" and "idea's board size" in bridge.board_fit_check("x")["text"]


# ---- F3: the Check board chip, live and after a reload
@needs_node
def test_f3_cosmetic_only_check_is_neutral_after_a_reload(tmp_path):
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")

    def cut(a, b):
        i = js.index(a)
        return js[i:js.index(b, i)]
    code = cut("const drcClassTone", "const pvSeedGone") + cut("function pvSeedNote", "/* The board's own design rule check as a chip")
    stubs = ("const plural=(n,w)=>n+' '+w;const outAgo=()=>'';const pcbFileGone=()=>false;const pvSeedGone={};"
             "const pvPlaceSeed=()=>null;const pvRest=()=>null;"
             "const outReady=()=>({drc:{state:'checked',by_class:{'JLC-reject':0,'JLC-accept':0,cosmetic:4}}});"
             "let S={board_check:{total:4,complete:true,ts:'2026-12-12T14:45:00'}};")
    (tmp_path / "t.js").write_text(stubs + code + ";const live=drcClassTone({'JLC-reject':0,'JLC-accept':0,cosmetic:4});process.stdout.write(JSON.stringify({live:live,seed:pvSeedNote('pcb').kind}));", encoding="utf-8")
    r = subprocess.run([shutil.which("node"), str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out == {"live": "", "seed": ""}


def test_f3_the_seed_uses_the_summary_tone_unchanged():
    js = (ROOT / "ui/js/views/previews.js").read_text(encoding="utf-8")
    assert "return {kind: s.tone, text: s.text" in js and "s.tone || 'ok'" not in js


# ---- U2: the OutJob editor is not left in front after the outputs
def _outjob_state(monkeypatch, line):
    monkeypatch.setattr(bridge, "run_commands", lambda cmds, **kw: [line])


def test_u2_outjob_is_closed_after_the_outputs_when_it_has_no_unsaved_changes(monkeypatch):
    for line in ("docstate closed", "docstate open modified=0"):
        _outjob_state(monkeypatch, line)
        assert bridge._outjob_close_cmds(pathlib.Path("P.PrjPcb"), pathlib.Path("P.OutJob")) == [("REVERT", "P.OutJob")]


def test_u2_an_outjob_with_unsaved_changes_of_the_student_is_never_closed(monkeypatch):
    _outjob_state(monkeypatch, "docstate open modified=1")
    assert bridge._outjob_close_cmds(pathlib.Path("P.PrjPcb"), pathlib.Path("P.OutJob")) == []


def test_u2_run_outjob_sends_the_close_after_the_last_outjob_command():
    src = (ROOT / "scripts/altium/bridge.py").read_text(encoding="utf-8")
    body = src[src.index("def run_outjob(project)"):]
    assert body.index('cmds += [("OUTJOB"') < body.index("cmds += _outjob_close_cmds(prj, target)") < body.index("run_commands(cmds, total_timeout=600)")


def test_u2_an_unclear_docstate_never_closes_the_outjob(monkeypatch):
    for reply, want in (([], []), (["garbled"], []), (["docstate open modified=1"], []),
                        (["docstate open modified=0"], [("REVERT", "o.OutJob")]), (["docstate closed"], [("REVERT", "o.OutJob")])):
        monkeypatch.setattr(bridge, "run_commands", lambda cmds, _r=reply, **kw: list(_r))
        assert bridge._outjob_close_cmds("p.PrjPcb", "o.OutJob") == want
