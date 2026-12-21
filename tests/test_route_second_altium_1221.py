"""Live 21/12 (E2E-1221c): Route failed four times as "A second Altium was started ... close the extra Altium window" while one Altium was
open. The first launch of a run waited for a busy Altium and stayed alive (no window); the second launch ran the request. Also: the
capabilities probe left its scratch caps.PcbLib open and in front, and the notice showed the raw ** marks."""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts" / "altium")]

import bridge  # noqa: E402
import serve  # noqa: E402


def test_the_capabilities_probe_closes_its_scratch_library(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(bridge, "read_pcblib", lambda lib: {"footprints": []})
    bridge.capabilities(force=True, runner=lambda cmds, **k: sent.extend(cmds), cache=tmp_path / "caps.json")
    names = [c[0] for c in sent]
    assert names[-1] == "REVERT" and sent[-1][1].endswith("caps.PcbLib"), "the scratch library is closed after it was saved"


def test_a_windowless_process_is_not_an_altium_the_student_can_close(monkeypatch):
    monkeypatch.setattr(bridge, "_x2_windows", lambda: [
        {"pid": 1, "title": "E2E.PrjPcb - Altium Designer", "visible": True, "owner": 0},
        {"pid": 2, "title": "ZoomCursorImageForm", "visible": False, "owner": 0},
        {"pid": 3, "title": "Sign In", "visible": True, "owner": 77}])
    assert bridge._windowed({1, 2, 3, 4}) == {1}


def test_answers_carry_no_bold_marks_in_error_and_warnings_but_other_fields_keep_them():
    got = serve._unbold_answer({"error": "**A script was paused** - I stopped it.", "warnings": ["**Note** x", 3], "reply": "**kept**"})
    assert got == {"error": "A script was paused - I stopped it.", "warnings": ["Note x", 3], "reply": "**kept**"}
    same = {"reply": "**kept**"}
    assert serve._unbold_answer(same) is same
