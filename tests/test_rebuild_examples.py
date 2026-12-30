"""tools/rebuild_examples.py waits for the person's pin decisions in the app and never makes one itself."""
import importlib.util
import pathlib

import pytest

TOOL = pathlib.Path(__file__).resolve().parent.parent / "tools" / "rebuild_examples.py"


@pytest.fixture
def tool(monkeypatch):
    spec = importlib.util.spec_from_file_location("rebuild_examples", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    bom = {k: {"key": k, "pins_status": "accepted", "pin_decision": {"basis": "legacy"}} for k in mod.PINS}
    bom["U1"]["pin_decision"] = {"basis": "datasheet_page", "page": 1}
    bom["C2"] = {"key": "C2", "pins_status": "not_checked"}
    sent = []

    def call(project, path, body=None, timeout=0):
        if path == "/api/state":
            return {"bom": list(bom.values())}
        sent.append((path, body))
        bom[body["line"]].update(pins_status="not_checked", pin_decision=None)
        return {}

    monkeypatch.setattr(mod, "call", call)
    mod.bom, mod.sent = bom, sent
    return mod


def test_only_acceptances_without_a_reason_are_asked_again(tool):
    tool.open_pins()
    assert tool.sent == [("/api/pins/revoke", {"line": k}) for k in ("D1", "J1", "J2")]
    assert tool.pins_left() == ["D1", "C2", "J1", "J2"]


def test_it_waits_for_every_part_and_confirms_none_itself(tool, monkeypatch):
    tool.open_pins()
    tool.sent.clear()
    waits = []

    def person(_seconds):
        waits.append(tool.pins_left())
        tool.bom[waits[-1][0]]["pins_status"] = "accepted"

    monkeypatch.setattr(tool.time, "sleep", person)
    tool.confirm_pins()
    assert [w[0] for w in waits] == ["D1", "C2", "J1", "J2"]
    assert tool.sent == []


def test_a_match_with_the_library_model_alone_still_waits(tool):
    tool.bom["D1"].update(pins_status="verified", pins_basis="library_model", pin_decision=None)
    assert "D1" in tool.pins_left()
    tool.bom["D1"]["pin_decision"] = {"basis": "datasheet_page", "page": 1}
    assert "D1" not in tool.pins_left()


def test_it_asks_nothing_in_the_terminal():
    assert "input(" not in TOOL.read_text(encoding="utf-8")
