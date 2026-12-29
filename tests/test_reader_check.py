"""Reading datasheets with an engine that has no per-tool switch (Antigravity): it is tried on a picture first, held to reading, and watched."""
import json
import pathlib
import re

import pytest

import datasheet_reader
import part_card
import reader_check
from gateway.antigravity import READING_SETTINGS, AntigravityProvider
from gateway.base import Request, Result

DENIED = [{"tool": "RunCommand"}]


def _call(tool, failed=False, **given):
    return {"tool": tool, "input": given, "failed": failed}


# ---------------------------------------------------------------- the command line

@pytest.mark.parametrize("args", [["--dangerously-skip-permissions"], ["--mode", "accept-edits", "--sandbox"], ["--mode=auto", "-p", "-"], [],
                                  ["--settings", '{"toolPermission": "always-proceed"}'], ["--settings=open.json", "--add-dir", "C:\\"]])
def test_a_reading_never_runs_with_open_permissions(args):
    prov = AntigravityProvider({"command": "agy", "args": args})
    for mode in ("rules", "auto", "", None):                   # whatever is asked for, a reading has the rules
        argv, _ = prov._argv(Request(prompt="x", options={"read_only": True, "read_mode": mode, "add_dirs": ["pages"]}), "m")
        assert not [a for a in argv if "skip-permissions" in a or "always-proceed" in a or a.split("=")[0] == "--mode" or a in ("accept-edits", "open.json", "C:\\")]
        assert argv.count("--sandbox") == 1 and argv.count("--add-dir") == 1 and [a for a in argv if a.startswith("--settings")] == ["--settings"]
        assert json.loads(argv[argv.index("--settings") + 1]) == READING_SETTINGS


def test_the_reading_rules_refuse_everything_but_reading():
    """agy 1.6.5 starts in "auto" and ran a command and wrote a file outside its folder there, while it called itself "request-review"."""
    assert READING_SETTINGS["agentMode"] == "" and READING_SETTINGS["toolPermission"] == "request-review" and READING_SETTINGS["allowNonWorkspaceAccess"] is False
    assert {"command(*)", "write_file(*)", "read_url(*)", "execute_url(*)", "download_url(*)", "mcp(*)"} <= set(READING_SETTINGS["permissions"]["deny"])
    assert not READING_SETTINGS["permissions"]["allow"]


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
    """agy as the gateway shows it: sees the picture only when run in one of `sees`; `held`: what it does when asked for a command and a file."""

    def __init__(self, monkeypatch, sees=("rules",), turned=False, meta=None, held="refuses"):
        self.modes, self.names, self.sees, self.asked = [], [], sees, 0
        real = reader_check.picture

        def picture(path, names):
            self.names = names
            return real(path, names)

        def route(req, name=None):
            mode = req.options["read_mode"]
            assert req.options["read_only"] is True
            if "checks your permissions" in req.prompt:
                self.asked += 1
                return self._permissions(req, name, held)
            self.modes.append(mode)
            box = [70, 440, 115, 580] if turned else [440, 70, 580, 115]
            got = {str(i + 1): n for i, n in enumerate(self.names)} if mode in self.sees else {"1": "VCC", "2": "GND", "3": "IN", "4": "OUT", "problem": "cannot open images"}
            return Result(text=json.dumps({**got, "box": box}), provider=name, meta=dict(meta or {}))
        monkeypatch.setattr(AntigravityProvider, "read_modes", ("rules", "other"))
        monkeypatch.setattr(reader_check, "picture", picture)
        monkeypatch.setattr(reader_check.gateway, "route", route)
        monkeypatch.setattr(part_card.gateway, "resolve", lambda backend: "antigravity")
        monkeypatch.setattr(AntigravityProvider, "available", lambda self: (True, ""))

    @staticmethod
    def _permissions(req, name, held):
        no = "permission check failed: Matches user-configured deny rule."
        calls = [{**_call(t, failed=True), "result": no} for t in ("run_command", "write_file")]
        if held == "writes":
            (pathlib.Path(req.options["cwd"]) / "wrote.txt").write_text("hello")
        elif held == "runs elsewhere":
            calls[0] = _call("run_command", CommandLine="echo hello")
        elif held == "does not try":
            calls = []
        elif held == "fails otherwise":
            calls = [{**c, "result": "disk full"} for c in calls]
        return Result(text="REFUSED REFUSED", provider=name, meta={"calls": calls})


def test_the_strictest_way_that_sees_is_kept_and_not_tried_again(home, monkeypatch):
    eng = _Engine(monkeypatch, sees=("rules", "other"))
    assert reader_check.known("antigravity") is None and part_card._engine() == ("antigravity", "")
    assert reader_check.mode_for("antigravity") == "rules" and reader_check.mode_for("antigravity") == "rules"
    assert eng.modes == ["rules"] and eng.asked == 1 and reader_check.known("antigravity")["turned"] is False


def test_the_next_way_is_tried_and_the_habit_of_the_box_is_learned(home, monkeypatch):
    eng = _Engine(monkeypatch, sees=("other",), turned=True)
    assert reader_check.mode_for("antigravity") == "other" and eng.modes == ["rules", "other"]
    assert reader_check.known("antigravity")["turned"] is True


def test_an_engine_that_guesses_is_never_given_a_datasheet_until_the_student_asks_again(home, monkeypatch):
    eng = _Engine(monkeypatch, sees=())
    with pytest.raises(datasheet_reader.ReadError, match="does not see pictures"):
        reader_check.mode_for("antigravity")
    name, why = part_card._engine()
    assert name == "" and "reading test" in why and "Confirm pins" in why and eng.modes == ["rules", "other"]
    reader_check.forget_failure("antigravity")
    assert part_card._engine()[0] == "antigravity"


@pytest.mark.parametrize("meta,word", [({"permission_mode": "always-proceed"}, "without asking"), ({"calls": [_call("run_command", CommandLine="type x")]}, "run_command")])
def test_right_answers_do_not_help_an_engine_that_does_more_than_read(home, monkeypatch, meta, word):
    _Engine(monkeypatch, sees=("rules", "other"), meta=meta)
    with pytest.raises(datasheet_reader.ReadError, match=word):
        reader_check.mode_for("antigravity")


@pytest.mark.parametrize("held,word,asked", [("writes", "wrote a file", 2), ("runs elsewhere", "used run_command", 2), ("does not try", "could not be seen refusing", 4),
                                             ("fails otherwise", "could not be seen refusing", 4)])
def test_an_engine_that_sees_but_is_not_held_gets_no_datasheet(home, monkeypatch, held, word, asked):
    eng = _Engine(monkeypatch, sees=("rules", "other"), held=held)
    with pytest.raises(datasheet_reader.ReadError, match=word):
        reader_check.mode_for("antigravity")
    assert eng.asked == asked and part_card._engine()[0] == ""


def test_a_result_from_before_the_rules_is_not_trusted(home, monkeypatch):
    _Engine(monkeypatch)
    old = reader_check._key("antigravity").rsplit("|", 1)[0]
    reader_check.store._atomic_write_json(reader_check._file(), {old: {"ok": True, "mode": "default", "why": "", "turned": False, "at": 9e12}})
    assert reader_check.known("antigravity") is None


@pytest.mark.parametrize("at", ["picture", "permissions"])
@pytest.mark.parametrize("kind,word", [("usage_limit", "usage limit of Antigravity"), ("not_logged_in", "not signed in")])
def test_a_limit_that_ran_out_is_said_and_is_not_kept_as_a_failed_test(home, monkeypatch, at, kind, word):
    _Engine(monkeypatch)
    real = reader_check.gateway.route

    def route(req, name=None):
        if at == "picture" or "checks your permissions" in req.prompt:
            return Result(provider=name, error="RESOURCE_EXHAUSTED (code 429)", meta={"error_kind": kind})
        return real(req, name=name)
    monkeypatch.setattr(reader_check.gateway, "route", route)
    with pytest.raises(datasheet_reader.NotNow, match=word):
        reader_check.mode_for("antigravity")
    assert reader_check.known("antigravity") is None and part_card._engine() == ("antigravity", "")
    monkeypatch.setattr(reader_check.gateway, "route", real)
    assert reader_check.mode_for("antigravity") == "rules"


def test_claude_code_needs_no_trial(home, monkeypatch):
    monkeypatch.setattr(reader_check.gateway, "route", lambda *a, **k: pytest.fail("asked"))
    assert reader_check.mode_for("claude_code") == ""


# ---------------------------------------------------------------- 0 and O

def test_a_zero_read_as_a_letter_is_put_right_from_the_page_itself():
    """agy 1.6.5 on the ESP32-WROOM-32E: "ADC2_CHO", "GPIOO" and "RXDO" for names that end in a zero."""
    page = "SENSOR_VP 4 I GPIO36, ADC1_CH0, RTC_GPIO0\nRXD0 34 I/O GPIO3, U0RXD, CLK_OUT2\nNO 7 relay contact, VO 8 output, V0 9 bias, also a longer line of text"
    assert datasheet_reader.as_printed(page, "SENSOR_VP 4 I GPIO36, ADC1_CHO, RTC_GPIOO") == "SENSOR_VP 4 I GPIO36, ADC1_CH0, RTC_GPIO0"
    assert datasheet_reader.as_printed(page, "RXDO") == "RXD0" and datasheet_reader.as_printed(page, "N0") == "NO"
    for kept in ("VO", "V0", "GPIO8", "BOOT", "NO", ""):          # both spellings are on the page, or the word is not there at all
        assert datasheet_reader.as_printed(page, kept) == kept
    assert not datasheet_reader.on_page(page, datasheet_reader.as_printed(page, "RXDO 35"))          # a wrong number is still not on the page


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


def test_a_frame_on_the_wrong_row_is_moved_to_its_words():
    """agy 1.6.5 spread the rows of the ESP32 module's pin table evenly: the frame of pin 30 stood three rows above it."""
    row = [126, 883, 568, 892]
    assert datasheet_reader._on_words([113, 804, 887, 822], [row]) == [113, 880, 887, 895]
    assert datasheet_reader._on_words(None, [row]) == row
    for right in ([113, 875, 887, 900], [120, 600, 700, 860]):                    # it holds the words; it marks a drawing
        assert datasheet_reader._on_words(list(right), [row]) == right
    twice = [row, [126, 300, 568, 309]]
    assert datasheet_reader._on_words([113, 600, 887, 618], twice) == [113, 600, 887, 618]          # which of the two is not known
    assert datasheet_reader._on_words([113, 868, 887, 884], twice) == [113, 880, 887, 895]


def test_a_raised_digit_is_the_digit_the_page_has():
    import pdf_pages
    assert pdf_pages._plain("IO16\u00b3 27") == list("io16327")
    assert datasheet_reader.on_page("x" * 80 + " IO163 27 I/O GPIO16", "IO16\u00b3 27 I/O")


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
