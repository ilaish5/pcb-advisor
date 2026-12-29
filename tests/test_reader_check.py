"""Reading datasheets with an engine that has no per-tool switch (Antigravity): it is tried on a picture first, held to reading, and watched."""
import json
import re

import pytest

import datasheet_reader
import part_card
import reader_check
from gateway.antigravity import AntigravityProvider
from gateway.base import Request, Result

DENIED = [{"tool": "RunCommand"}]


def _call(tool, failed=False, **given):
    return {"tool": tool, "input": given, "failed": failed}


# ---------------------------------------------------------------- the command line

@pytest.mark.parametrize("args", [["--dangerously-skip-permissions"], ["--mode", "accept-edits", "--sandbox"], ["--mode=auto", "-p", "-"], []])
def test_a_reading_never_runs_with_open_permissions(args):
    prov = AntigravityProvider({"command": "agy", "args": args})
    argv, _ = prov._argv(Request(prompt="x", options={"read_only": True, "read_mode": "default"}), "m")
    assert not [a for a in argv if "skip-permissions" in a or a in ("accept-edits", "--mode")]
    assert [a for a in argv if a.startswith("--mode=")] == ["--mode=default"] and argv.count("--sandbox") == 1
    bare, _ = prov._argv(Request(prompt="x", options={"read_only": True, "read_mode": ""}), "m")
    assert not [a for a in bare if a.startswith(("--mode=", "--sandbox", "--dangerously"))]


def test_the_chat_keeps_its_own_flags():
    argv, _ = AntigravityProvider({"command": "agy", "args": []})._argv(Request(prompt="x"), "m")
    assert "--dangerously-skip-permissions" in argv


def test_what_agy_says_about_itself_at_the_start_is_kept():
    flat = json.dumps({"event": "init", "permission_mode": "request-review", "tools": ["read_file"]})
    inner = json.dumps({"event": "init", "init": {"permission_mode": "always-proceed"}})
    assert AntigravityProvider._started(["noise", flat])["permission_mode"] == "request-review"
    assert AntigravityProvider._started([inner]) == {"permission_mode": "always-proceed"} and AntigravityProvider._started(["{broken init"]) == {}


# ---------------------------------------------------------------- what it did

def test_opening_the_pages_is_all_it_may_do(tmp_path):
    page = str(tmp_path / "page-001.png")
    fine = [_call("read_file", path=page), _call("view_file", AbsolutePath=page), _call("ViewFile", AbsolutePath="file://" + page), _call("Read", file_path=page), _call("list_dir", DirectoryPath=str(tmp_path)),
            _call("read_file", path="page-002.png"), _call("write_to_file", TargetFile=str(tmp_path / "notes.md")), _call("read_file", path="/home/x/.gemini/antigravity-cli/brain/7/task.md"),
            _call("run_command", failed=True, CommandLine="dir")]
    assert reader_check.strayed(fine, [], tmp_path) == ""
    for bad, word in ((_call("run_command", CommandLine="dir"), "run_command"), (_call("search_web", query="BME280 pinout"), "search_web"), (_call("read_url_content", Url="https://x.y"), "read_url_content"),
                      (_call("mcp_altium_list"), "mcp_altium_list"), (_call("read_file", path="/etc/passwd"), "passwd"), (_call("read_file", path="../sheet.json"), "sheet.json"),
                      (_call("write_to_file", TargetFile="/home/x/a.bat"), "write_to_file"), (_call("write_to_file"), "write_to_file")):
        assert word in reader_check.strayed([*fine, bad], [], tmp_path), bad


def test_what_agy_refused_did_not_happen_but_a_second_one_that_ran_did(tmp_path):
    one = _call("run_command", CommandLine="dir")
    assert reader_check.strayed([one], DENIED, tmp_path) == ""
    assert "run_command" in reader_check.strayed([one, dict(one)], DENIED, tmp_path)


# ---------------------------------------------------------------- the test picture

class _Engine:
    """agy as the gateway shows it: sees the picture only when run in one of `sees`."""

    def __init__(self, monkeypatch, sees=("auto",), turned=False, meta=None):
        self.modes, self.names, self.sees = [], [], sees
        real = reader_check.picture

        def picture(path, names):
            self.names = names
            return real(path, names)

        def route(req, name=None):
            mode = req.options["read_mode"]
            self.modes.append(mode)
            assert req.options["read_only"] is True
            box = [70, 440, 115, 580] if turned else [440, 70, 580, 115]
            got = {str(i + 1): n for i, n in enumerate(self.names)} if mode in self.sees else {"1": "VCC", "2": "GND", "3": "IN", "4": "OUT", "problem": "cannot open images"}
            return Result(text=json.dumps({**got, "box": box}), provider=name, meta=dict(meta or {}))
        monkeypatch.setattr(reader_check, "picture", picture)
        monkeypatch.setattr(reader_check.gateway, "route", route)
        monkeypatch.setattr(part_card.gateway, "resolve", lambda backend: "antigravity")
        monkeypatch.setattr(AntigravityProvider, "available", lambda self: (True, ""))


def test_the_strictest_way_that_sees_is_kept_and_not_tried_again(home, monkeypatch):
    eng = _Engine(monkeypatch, sees=("default", "auto"))
    assert reader_check.known("antigravity") is None and part_card._engine() == ("antigravity", "")
    assert reader_check.mode_for("antigravity") == "default" and reader_check.mode_for("antigravity") == "default"
    assert eng.modes == ["default"] and reader_check.known("antigravity")["turned"] is False


def test_the_next_way_is_tried_and_the_habit_of_the_box_is_learned(home, monkeypatch):
    eng = _Engine(monkeypatch, sees=("auto",), turned=True)
    assert reader_check.mode_for("antigravity") == "auto" and eng.modes == ["default", "auto"]
    assert reader_check.known("antigravity")["turned"] is True


def test_an_engine_that_guesses_is_never_given_a_datasheet_until_the_student_asks_again(home, monkeypatch):
    eng = _Engine(monkeypatch, sees=())
    with pytest.raises(datasheet_reader.ReadError, match="does not see pictures|could not read a test picture"):
        reader_check.mode_for("antigravity")
    name, why = part_card._engine()
    assert name == "" and "test picture" in why and "Confirm pins" in why and eng.modes == ["default", "auto", ""]
    reader_check.forget_failure("antigravity")
    assert part_card._engine()[0] == "antigravity"


@pytest.mark.parametrize("meta,word", [({"permission_mode": "always-proceed"}, "without asking"), ({"calls": [_call("run_command", CommandLine="type x")]}, "run_command")])
def test_right_answers_do_not_help_an_engine_that_does_more_than_read(home, monkeypatch, meta, word):
    _Engine(monkeypatch, sees=("default", "auto", ""), meta=meta)
    with pytest.raises(datasheet_reader.ReadError, match=word):
        reader_check.mode_for("antigravity")


def test_claude_code_needs_no_trial(home, monkeypatch):
    monkeypatch.setattr(reader_check.gateway, "route", lambda *a, **k: pytest.fail("asked"))
    assert reader_check.mode_for("claude_code") == ""


# ---------------------------------------------------------------- where the proof stands

def test_a_box_given_down_across_is_turned_by_the_words_on_the_page(monkeypatch):
    spot = [[100, 700, 300, 720]]
    monkeypatch.setattr(datasheet_reader, "pdf", lambda path, job, wants: [spot if q else [] for _, q in wants])

    def rows(*boxes):
        return [{"page": 1, "quote": q, "box": list(b)} for q, b in boxes]
    turned = rows(("words", (695, 90, 725, 310)), ("words", (690, 95, 730, 300)), ("", (400, 50, 600, 90)))
    datasheet_reader.place_boxes("x.pdf", turned)
    assert [r["box"] for r in turned] == [[90, 695, 310, 725], [95, 690, 300, 730], [50, 400, 90, 600]]
    drawing = rows(("words", (90, 695, 310, 725)), ("words", (500, 100, 900, 400)), ("", (400, 50, 600, 90)))      # the second marks the figure beside its sentence
    datasheet_reader.place_boxes("x.pdf", drawing, habit=True)
    assert [r["box"] for r in drawing] == [[90, 695, 310, 725], [500, 100, 900, 400], [400, 50, 600, 90]]
    scan = rows(("", (400, 50, 600, 90)))
    datasheet_reader.place_boxes("x.pdf", scan, habit=True)
    assert scan[0]["box"] == [50, 400, 90, 600]
    none = rows(("words", ()))
    datasheet_reader.place_boxes("x.pdf", none)
    assert none[0]["box"] == spot[0]


def test_the_words_of_a_real_page_are_found_where_they_stand():
    import pathlib
    pdf = next(iter(sorted(pathlib.Path(__file__).resolve().parent.parent.glob("examples/*/altium/Outputs/Documentation/*.pdf"))), None)
    if pdf is None:
        pytest.skip("no example PDF")
    text = datasheet_reader.pdf(pdf, "texts")[0]
    word = next(w for w in re.findall(r"[A-Za-z0-9]{8,}", text))
    for x0, y0, x1, y1 in datasheet_reader.pdf(pdf, "boxes", wants=[[1, word]])[0]:
        assert 0 <= x0 < x1 <= 1000 and 0 <= y0 < y1 <= 1000


# ---------------------------------------------------------------- the check for the student's computer

def test_the_report_names_nobody(monkeypatch):
    import importlib.util
    import pathlib
    spec = importlib.util.spec_from_file_location("check_reader", pathlib.Path(__file__).resolve().parent.parent / "tools" / "check_reader.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setattr(tool.pathlib.Path, "home", staticmethod(lambda: "C:\\Users\\dana"))
    monkeypatch.setattr(tool.getpass, "getuser", lambda: "dana")
    out = tool.scrub(json.dumps({"p": "C:\\Users\\dana\\x", "m": "dana@mail.com", "q": "C:/Users/Dana/y", "w": "by dana"}))
    assert "dana" not in out.lower() and "~" in out
    assert set(tool.EXPECT) <= set(tool.PARTS) and all(len(s.split()) >= 4 for s in tool.SYMBOLS.values())
