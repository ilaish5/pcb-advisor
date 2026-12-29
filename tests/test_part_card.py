"""The pin plan of a part (scripts/part_card.py, scripts/datasheet_reader.py): the engine only says what the datasheet has; the comparison,
the status and the proof pictures are the tool's. The engine is a function here: no test starts one."""
import json

import background
import datasheet_reader as reader
import part_card
import pin_decisions
import pytest
import store

PINS = [("1", "GND"), ("2", "EN"), ("3", "VDD"), ("4", "OUT")]


def _pin(num, name, role="io", **more):
    return {"num": num, "name": name, "role": role, "does": "", "page": 1, "quote": "", "box": [100, 100, 500, 140], **more}


def _need(pins, kind, to, value="", **more):
    return {"pins": pins, "kind": kind, "to": to, "value": value, "page": 1, "say": f"{kind} on {pins}", "box": [100, 300, 500, 340], **more}


def _answer(pins=PINS, needs=(), **more):
    roles = {"GND": "ground", "VDD": "power"}
    return {"part_on_document": "XY1", "right_document": True, "package": "SOT-23-4", "pins": [_pin(n, m, roles.get(m, "io")) for n, m in pins], "needs": list(needs), **more}


def _reading(*a, **k):
    return reader.clean(_answer(*a, **k), 3)


def _pdf(path, words="XY1"):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (600, 800), "white")
    ImageDraw.Draw(im).text((80, 80), words, fill="black")
    im.save(path)


def _two(ref, value, a, b):
    return {"ref": ref, "value": value, "pins": [{"num": "1", "name": "1", "net": a}, {"num": "2", "name": "2", "net": b}]}


def _sheet(pins=PINS, nets=("GND", "EN", "+3V3", "SIG"), others=()):
    return {"title": "Main", "parts": [{"ref": "U1", "value": "XY1", "pins": [{"num": n, "name": m, "net": net} for (n, m), net in zip(pins, nets)]}, *others]}


@pytest.fixture
def board(home):
    import project as project_mod
    project_mod.ensure("b")
    src = store.pdir("b") / "sources"
    src.mkdir(exist_ok=True)
    _pdf(src / "XY1.pdf")
    line = {"refs": ["U1"], "mpn": "XY1", "value": "XY1", "package": "SOT-23-4", "datasheet": "XY1.pdf", "qty": 1}
    store.append("b", "bom-log.jsonl", {"ts": store.now_ms(), "by": "student", "line": "U1", "changes": line})
    store.write_sheet("b", "01", _sheet(others=[_two("C1", "100nF", "+3V3", "GND"), _two("R1", "10k", "+3V3", "EN")]))
    return "b"


def _asks(*answers):
    """An engine that gives these answers one after the other and counts how often it was asked."""
    left = list(answers)

    def ask(prompt, work):
        ask.prompts.append(prompt)
        return "Here it is:\n```json\n" + json.dumps(left.pop(0)) + "\n```"
    ask.prompts = []
    return ask


def _status(project, key="U1"):
    line = next(l for l in store.bom(project, write=False) if l["key"] == key)
    return line["pins_status"], line["pins_basis"], line["pins_issues"]


# ---------------------------------------------------------------- the reader

def test_reader_draws_pages_reads_and_cuts_the_proof(home, tmp_path):
    f = tmp_path / "x.pdf"
    _pdf(f)
    ask = _asks(_answer(needs=[_need(["3"], "cap", "GND", "100nF")]))
    got = reader.read(f, "XY1", "SOT-23-4", tmp_path / "work", ask)
    assert got["scan"] and got["pages"] == [1] and [p["num"] for p in got["pins"]] == ["1", "2", "3", "4"]
    assert "page-001.png" in ask.prompts[0] and (tmp_path / "work" / "page-001.png").is_file()
    out = tmp_path / "p.png"
    assert reader.crops(f, [(1, got["pins"][0]["box"], out), (1, None, tmp_path / "no.png"), (1, [5, 5, 5, 5], tmp_path / "no2.png")]) == [str(out)]
    assert out.is_file() and not (tmp_path / "no.png").exists()


def test_reader_is_never_told_what_the_schematic_has(board):
    ask = _asks(_answer())
    part_card.read_part(board, "U1", ask)
    assert "+3V3" not in ask.prompts[0] and "R1" not in ask.prompts[0] and "SIG" not in ask.prompts[0]


def test_a_line_without_a_page_has_no_proof_and_is_dropped():
    raw = _answer()
    raw["pins"][0]["page"], raw["pins"][1]["page"], raw["pins"][2]["page"] = None, 99, "x"
    assert [p["num"] for p in reader.clean(raw, 3)["pins"]] == ["4"]


def test_an_answer_that_is_no_json_is_a_failed_reading(home, tmp_path):
    f = tmp_path / "x.pdf"
    _pdf(f)
    with pytest.raises(reader.ReadError):
        reader.read(f, "XY1", "", tmp_path / "work", lambda p, w: "I could not open the pages.")


def test_a_broken_pdf_is_a_plain_error(home, tmp_path):
    f = tmp_path / "bad.pdf"
    f.write_bytes(b"<html>not a pdf</html>")
    with pytest.raises(reader.ReadError, match="could not be opened"):
        reader.pdf(f, "texts")


def test_page_choice_takes_the_pin_page_and_the_supply_page_not_the_contents():
    texts = ["XY1 datasheet"] + ["Pin description .......... 9\n" * 8] + ["electrical data " * 20] * 30
    texts[8], texts[20] = "Pin description table\npin number  name " * 4, "Figure 14. Power supply scheme"
    got = reader.pick_pages(texts)
    assert {1, 9, 21} <= set(got) and 2 not in got and len(got) <= reader.MAX_PAGES


# ---------------------------------------------------------------- pins

def test_all_pins_the_same_is_a_match():
    assert part_card.judge(PINS, [_reading()])["verdict"] == "match"


def test_every_swap_of_two_pins_is_seen():
    for i in range(3):
        swapped = list(PINS)
        swapped[i], swapped[i + 1] = (PINS[i][0], PINS[i + 1][1]), (PINS[i + 1][0], PINS[i][1])
        one = part_card.judge(swapped, [_reading()])
        assert one["verdict"] == "unclear" and one["again"]                         # one reading alone never makes a conflict
        assert part_card.judge(swapped, [_reading(), _reading()])["verdict"] == "conflict"


def test_two_readings_that_disagree_go_to_the_student():
    wrong = [("1", "GND"), ("2", "VDD"), ("3", "EN"), ("4", "OUT")]
    got = part_card.judge(PINS, [_reading(wrong), _reading()])
    assert got["verdict"] == "unclear" and "do not agree" in got["issues"] and not got["again"]


def test_a_pin_the_datasheet_has_and_the_sheet_does_not_is_no_match():
    assert part_card.judge(PINS[:3], [_reading()])["verdict"] == "unclear"
    assert part_card.judge(PINS, [_reading(PINS + [("5", "NC")])])["verdict"] == "unclear"          # role io: a real pin
    r = _reading()
    r["pins"].append({**_pin("5", "NC", "nc"), "also": []})
    assert part_card.judge(PINS, [r])["verdict"] == "match"


@pytest.mark.parametrize("sheet, row", [("PD0-OSC_IN", "OSC_IN"), ("D+", "UD+"), ("USB_DM", "D-"), ("RST", "RESET"), ("VCC", "VDD")])
def test_other_spellings_of_one_name(sheet, row):
    assert part_card.judge([("1", sheet)], [_reading([("1", row)])])["verdict"] == "match"


def test_plus_is_never_minus():
    assert part_card.judge([("1", "D+"), ("2", "D-")], [_reading([("1", "UD-"), ("2", "UD+")])] * 2)["verdict"] == "conflict"


def test_the_pad_under_the_chip():
    r = _reading(PINS)
    r["pins"].append({**_pin("", "Exposed pad", "ground"), "also": []})
    assert part_card.judge(PINS + [("5", "EP")], [r])["verdict"] == "match"
    assert part_card.judge(PINS + [("5", "GND")], [r])["verdict"] == "match"


def test_a_drawing_with_no_numbers_needs_an_eye():
    led = {**_answer([]), "pins": [_pin("", "CATHODE", "cathode", does="T-shaped mark"), _pin("", "+", "anode")]}
    got = part_card.judge([("1", "A"), ("2", "K")], [reader.clean(led, 3)])
    assert got["verdict"] == "look" and "T-shaped mark" in got["issues"] and not got["again"]


def test_a_datasheet_of_another_part_proves_nothing():
    assert part_card.judge(PINS, [_reading(right_document=False)])["verdict"] == "unclear"


# ---------------------------------------------------------------- what the datasheet asks to connect

def _check(need, others, nets=("GND", "EN", "+3V3", "SIG"), about=None):
    parts = _sheet(nets=nets, others=others)["parts"]
    n = reader.clean(_answer(needs=[need]), 3)["needs"][0]
    return part_card.check_need(n, [(p["num"], p["name"], p["net"]) for p in parts[0]["pins"]], part_card._Nets(parts, about or {}))


def test_a_capacitor_is_found_missing_or_of_another_value():
    need = _need(["VDD"], "cap", "GND", "100nF")
    assert _check(need, [_two("C1", "100nF", "+3V3", "GND")]) == {"status": "ok", "found": ["C1"], "words": "C1 100nF"}
    assert _check(need, [])["status"] == "missing"
    assert _check({**need, "must": False}, [])["status"] == "advice"
    assert _check(need, [_two("C1", "10pF", "+3V3", "GND")])["status"] == "missing"
    assert _check(need, [{**_two("C1", "100nF", "+3V3", "GND"), "dnp": True}])["status"] == "missing"


def test_a_rule_for_some_use_only_is_never_called_missing():
    assert _check(_need(["EN"], "cap", "GND", "1uF", when="a reset button is used"), [])["status"] == "maybe"


def test_each_pin_wants_its_own():
    need = _need(["EN", "OUT"], "cap", "GND", "100nF", each_pin=True)
    assert _check(need, [_two("C1", "100nF", "EN", "GND")])["status"] == "check"
    assert _check(need, [_two("C1", "100nF", "EN", "GND"), _two("C2", "100nF", "SIG", "GND")])["status"] == "ok"


def test_pull_up_tie_and_open_pin():
    assert _check(_need(["EN"], "resistor", "VDD", "10k"), [_two("R1", "10k", "+3V3", "EN")])["status"] == "ok"
    assert _check(_need(["EN"], "resistor", "VDD", "10k"), [_two("R1", "10k", "GND", "EN")])["status"] == "missing"
    assert _check(_need(["EN"], "resistor", "VDD", "10k"), [_two("R1", "100R", "+3V3", "EN")])["status"] == "check"
    assert _check(_need(["1"], "level", "GND"), [])["status"] == "ok"
    assert _check(_need(["EN"], "level", "GND"), [])["status"] == "check"
    assert _check(_need(["OUT"], "open", ""), [])["status"] == "check"
    assert _check(_need(["OUT"], "open", ""), [], nets=("GND", "EN", "+3V3", "NC"))["status"] == "ok"


def test_a_series_pair_counts_and_a_supply_net_is_no_series_pair():
    comp = _need(["OUT"], "cap", "GND", "1nF")
    assert _check(comp, [_two("R2", "10k", "SIG", "MID"), _two("C2", "1nF", "MID", "GND")])["status"] == "ok"
    assert _check(comp, [_two("R2", "10k", "SIG", "+3V3"), _two("C2", "1nF", "+3V3", "GND")])["status"] == "missing"


def test_a_tantalum_that_is_not_one():
    need, c = _need(["OUT"], "cap", "GND", "22uF", type="solid tantalum"), [_two("C1", "22uF", "SIG", "GND")]
    assert _check(need, c, about={"C1": "ceramic X5R"})["status"] == "check"
    assert _check(need, c, about={"C1": "Tantalum capacitor"})["status"] == "ok"


# ---------------------------------------------------------------- the part, end to end

def test_a_match_closes_the_part_and_is_never_the_students_word(board):
    assert _status(board)[0] == "unverified"
    part_card.read_part(board, "U1", _asks(_answer(needs=[_need(["VDD"], "cap", "GND", "100nF")])))
    st, basis, why = _status(board)
    assert (st, basis, why) == ("verified", "agent_read", "")
    entry = store.library_parts(board)["U1"]
    assert not entry.get("pin_decision") and not entry.get("pins_accepted") and pin_decisions.risks(board) == []
    assert store.pins_waiting_lines(board) == []
    card = part_card.card(board, "U1")
    assert [p["result"] for p in card["pins"]] == ["same"] * 4 and card["needs"][0]["status"] == "ok"
    assert part_card.picture(board, card["pins"][0]["ds"]["pic"]).is_file()
    pin_decisions.write_manifest(board)
    doc = json.loads((store.pdir(board) / "exports" / "b_order_manifest.json").read_text(encoding="utf-8"))
    assert [r["line"] for r in doc["checked_by_agent_reading"]] == ["U1"] and not doc["checked_by_datasheet_page"] and not doc["unverified"]


def test_a_changed_sheet_is_compared_again_without_asking(board):
    part_card.read_part(board, "U1", _asks(_answer()))
    swapped = [("1", "EN"), ("2", "GND"), ("3", "VDD"), ("4", "OUT")]
    store.write_sheet(board, "01", _sheet(swapped, nets=("EN", "GND", "+3V3", "SIG")))
    assert _status(board)[0] == "unverified"                # the old answer is about other pins
    part_card.sweep(board)
    st, _, why = _status(board)
    assert st == "unverified" and "pin 1 is EN on the sheet and GND in the datasheet" in why
    ask = _asks(_answer())
    part_card.read_part(board, "U1", ask)                   # the second pair of eyes agrees: now it is a conflict
    assert _status(board)[0] == "mismatch" and len(ask.prompts) == 1


def test_a_changed_datasheet_ends_the_reading(board):
    part_card.read_part(board, "U1", _asks(_answer()))
    _pdf(store.pdir(board) / "sources" / "XY1.pdf", "another revision of XY1")
    assert _status(board)[0] == "unverified" and part_card.card(board, "U1")["state"] == "not_read"


def test_the_students_decision_stands_above_the_agent(board):
    pin_decisions.accept(board, "U1", reason="I know this part")
    wrong = [("1", "EN"), ("2", "GND"), ("3", "VDD"), ("4", "OUT")]
    part_card.read_part(board, "U1", _asks(_answer(wrong), _answer(wrong)))
    assert _status(board)[0] == "accepted" and part_card.card(board, "U1")["verdict"] == "conflict"


def test_a_pin_the_student_marked_wrong_is_not_closed_by_a_match(board):
    pin_decisions.accept(board, "U1", wrong=["2"])
    part_card.read_part(board, "U1", _asks(_answer(), _answer()))
    assert _status(board)[0] == "mismatch"


def test_the_agent_cannot_write_its_own_reading(board):
    import serve
    assert serve._agent_may_set_library({"agent_read": {"verdict": "match"}, "symbol": True}) == {"symbol": True}


def test_rules_for_some_use_are_sorted_by_the_wiring_and_only_until_it_changes(board):
    need = _need(["EN"], "cap", "GND", "1uF", when="a slow supply")
    first = part_card.read_part(board, "U1", _asks(_answer(needs=[need]), {}))
    nid = part_card.card(board, "U1")["needs"][0]["id"]
    assert first["verdict"] == "match" and part_card.card(board, "U1")["needs"][0]["status"] == "maybe"
    (part_card.folder(board) / "conditions.json").unlink()
    part_card.settle_conditions(board, "U1", _asks({nid: {"act": "yes", "why": "+3V3 rises slowly"}, "made-up": {"act": "yes"}}))
    got = part_card.card(board, "U1")["needs"][0]
    assert got["status"] == "missing" and got["why"] == "+3V3 rises slowly"
    store.write_sheet(board, "01", _sheet(others=[_two("R9", "1k", "EN", "GND")]))
    assert part_card.card(board, "U1")["needs"][0]["status"] == "maybe"


def test_not_needed_is_the_students_word_with_a_reason_and_can_be_taken_back(board):
    part_card.read_part(board, "U1", _asks(_answer(needs=[_need(["OUT"], "cap", "GND", "1uF")])))
    need = part_card.card(board, "U1")["needs"][0]
    assert need["status"] == "missing" and part_card._summary(board, {})["datasheet_requirements_open"]
    part_card.not_needed(board, "U1", need["id"], "This board does not use it")
    assert part_card.card(board, "U1")["needs"][0]["status"] == "waived" and part_card._summary(board, {}) == {}
    part_card.not_needed(board, "U1", need["id"], "")
    assert part_card.card(board, "U1")["needs"][0]["status"] == "missing"


def test_read_again_keeps_the_old_reading_until_the_new_one_is_in(board):
    part_card.read_part(board, "U1", _asks(_answer()))

    def broken(prompt, work):
        raise reader.ReadError("the engine is away")
    with pytest.raises(reader.ReadError):
        part_card.read_part(board, "U1", broken, again=True)
    assert _status(board)[0] == "verified" and part_card.card(board, "U1")["readings"] == 1
    part_card.read_part(board, "U1", _asks(_answer(needs=[_need(["VDD"], "cap", "GND", "100nF")])), again=True)
    assert part_card.card(board, "U1")["readings"] == 1 and len(part_card.card(board, "U1")["needs"]) == 1


def test_reading_by_itself_can_be_switched_off_in_settings(home):
    import serve
    import workspace
    assert "datasheet_reading.auto" in serve.SETTABLE and serve._public_config()["datasheet_reading"] == {"auto": True}
    workspace.set_value("datasheet_reading.auto", False)
    assert serve._public_config()["datasheet_reading"] == {"auto": False}


def test_an_engine_that_cannot_be_held_to_reading_is_never_given_a_datasheet(board, monkeypatch):
    monkeypatch.setattr(part_card.gateway, "resolve", lambda backend: "codex_cli")
    monkeypatch.setattr(part_card, "LIVE", True)
    monkeypatch.setattr(part_card, "read_async", lambda *a, **k: pytest.fail("a reading was started"))
    part_card.sweep(board)
    assert part_card._engine()[0] == "" and "cannot be held to reading files only" in part_card._engine()[1]
    assert part_card._model(board, {})["part_cards"]["can"] is False


def test_a_failed_reading_says_why_and_changes_nothing(board, monkeypatch):
    before = _status(board)
    monkeypatch.setattr(part_card, "_engine", lambda: ("claude_code", ""))
    monkeypatch.setattr(part_card, "_ask", lambda project, name: lambda prompt, work: "no json")
    assert part_card.read_async(board, "U1") and background.wait_idle(60)
    assert part_card.card(board, "U1")["state"] == "failed" and _status(board) == before
    part_card.stop(board)


def test_nothing_is_read_by_itself_outside_the_server(board, monkeypatch):
    asked = []
    monkeypatch.setattr(part_card, "read_async", lambda project, key: asked.append(key))
    monkeypatch.setattr(part_card, "_engine", lambda: ("claude_code", ""))
    part_card.sweep(board)
    assert asked == []
    monkeypatch.setattr(part_card, "LIVE", True)
    part_card.sweep(board)
    assert asked == ["U1"]
    monkeypatch.setattr(part_card.workspace, "get", lambda key, default=None: False if key == "datasheet_reading.auto" else default)
    part_card.sweep(board)
    assert asked == ["U1"]


@pytest.mark.parametrize("name", ["../idea.json", "0123456789abcdef/../../idea.json", "", None, "0123456789abcdef.json", "0123456789abcdef/0p1.png"])
def test_a_picture_name_cannot_leave_the_folder(board, name):
    assert part_card.picture(board, name) is None


def test_a_reading_job_may_only_read_its_own_folder():
    from gateway.claude_code import ClaudeCodeProvider
    argv = ClaudeCodeProvider({"tools": {"allowed": ["Bash(rm *)"], "permission_mode": "bypassPermissions"}})._tool_argv(True)
    assert argv == ["--tools", "Read", "--permission-mode", "dontAsk"]


def test_lanes_do_not_wait_for_each_other():
    import threading
    gate, seen = threading.Event(), []
    background.submit("t:a:1", gate.wait, lane="slow")
    background.submit("t:a:2", lambda: seen.append("dropped"), lane="slow")
    assert background.project_active("a")
    background.drop("t:a:2", "slow")
    background.submit("t:b:1", lambda: (seen.append("quick"), gate.set()))      # ends while the slow lane still waits, and lets it go
    assert background.wait_idle(10) and seen == ["quick"]


def _led(board):
    """The board's part is a LED whose datasheet is a drawing: readable text, no pin number and no pin word."""
    store.append(board, "bom-log.jsonl", {"ts": store.now_ms(), "by": "student", "line": "U1", "changes": {"refs": ["U1"], "mpn": "LED1", "value": "Green LED", "package": "0603"}})
    store.write_sheet(board, "01", _sheet([("1", "A"), ("2", "K")], nets=("SIG", "GND")))
    return {**_answer([]), "pins": [_pin("", "CATHODE", "cathode", does="T-shaped mark"), _pin("", "+", "anode")]}


def test_a_look_at_a_drawing_is_recorded_with_its_page(board, monkeypatch):
    answer = _led(board)
    monkeypatch.setattr(pin_decisions, "_no_pin_text", lambda project, line, doc: True)
    line = next(l for l in store.bom(board, write=False) if l["key"] == "U1")
    assert not pin_decisions.can_cite(board, line)
    part_card.read_part(board, "U1", _asks(answer))
    got = part_card.card(board, "U1")
    assert _status(board)[0] == "unverified" and got["verdict"] == "look" and [e["name"] for e in got["ends"]] == ["CATHODE", "+"]
    assert all(part_card.picture(board, e["pic"]).is_file() for e in got["ends"])
    assert pin_decisions.can_cite(board, line)                                          # the agent saw the marked end on page 1
    pin_decisions.accept(board, "U1", evidence=[{"doc": got["doc"]["name"], "sha256": got["doc"]["sha256"], "page": got["page"]}])
    assert _status(board)[0] == "accepted" and pin_decisions.current(board, "U1")["basis"] == "datasheet_page" and pin_decisions.risks(board, real=True) == []


# ---------------------------------------------------------------- the page

def _js(body):
    import pathlib
    import shutil
    import subprocess
    if not shutil.which("node"):
        pytest.skip("needs node")
    src = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views" / "partcard.js").read_text(encoding="utf-8")
    stubs = """const ACTIONS = {}, onAct = (k, f) => { ACTIONS[k] = f; }, onChange = () => {}, esc = x => String(x), refsLabel = r => r.join(', '), q = () => '';
      const btn = (t, o) => `<button data-act="${o.act}" data-ask="${o.ask || ''}">${t}</button>`; const document = {addEventListener() {}};"""
    out = subprocess.run(["node", "-e", stubs + src + body], capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_one_button_asks_for_a_fix_of_everything_the_datasheets_found():
    got = _js("""
      globalThis.S = {part_cards: {lines: {U1: {state: 'read', verdict: 'match', missing: 1}, U3: {state: 'read', verdict: 'conflict', missing: 0}, U4: {state: 'read', verdict: 'match', missing: 0},
                                           U5: {state: 'read', verdict: 'conflict', missing: 0}}},
        bom: [{key: 'U1', refs: ['U1'], mpn: 'A'}, {key: 'U3', refs: ['U3'], mpn: 'B', pins_status: 'mismatch', pins_issues: 'pin 3 is SCK'}, {key: 'U4', refs: ['U4']}, {key: 'U5', refs: ['U5'], pins_status: 'accepted'}]};
      const c = pcFixChip(), ask = pcFixAsk(pcFixes()); S.part_cards = {lines: {}};
      console.log(JSON.stringify({c, ask, none: pcFixChip()}));""")
    assert got["c"]["label"] == "2 parts need a fix by the datasheet" and got["none"] is None              # U5: the student accepted it
    assert "U1 (A): 1 missing" in got["ask"] and "pin 3 is SCK" in got["ask"] and "U4" not in got["ask"] and "U5" not in got["ask"]
    assert "Do not change anything before I approve" in got["ask"] and "propose fixes" in got["c"]["acts"]


def test_nothing_the_agent_reads_ever_stops_the_drawing_or_the_outputs(board):
    """A missing part and a pin conflict are said, never a gate (the owner: verification never blocks)."""
    before = store.manufacturing_warning(board)
    wrong = [("1", "EN"), ("2", "GND"), ("3", "VDD"), ("4", "OUT")]
    part_card.read_part(board, "U1", _asks(*[_answer(wrong, needs=[_need(["OUT"], "cap", "GND", "1uF")])] * 2))
    assert _status(board)[0] == "mismatch" and part_card._summary(board, {})["datasheet_requirements_open"]
    assert store.manufacturing_warning(board) == before and store.pins_warning(board).startswith("Warning (the outputs are still made)")
    store.write_sheet(board, "02", {"title": "Next", "parts": []})


def test_a_conditional_rule_is_asked_by_pin_number_when_the_sheet_swapped_two_pins(board):
    """A sheet with SDI and SCK swapped made the engine say "SDA already has its pull-up": the rule goes by number and net, with the datasheet's own pin name."""
    swapped = [("1", "GND"), ("2", "OUT"), ("3", "VDD"), ("4", "EN")]
    needs = [_need(["4"], "resistor", "VDD", "10k", when="the bus is used", say="EN needs a pull-up")]
    line = part_card._line(board, "U1")
    rec = {"readings": [reader.clean(_answer(swapped, needs), 3)]}
    prompt = part_card._open_conditions(board, line, rec)[0]
    own = {num: (name, net) for num, name, net in part_card.review._pins(part_card._sheet_parts(board, line)[0])}
    net = own["4"][1]
    assert own["4"][0] == "OUT" and "4 EN (the sheet calls it OUT): " in prompt
    assert f"pin 4 (net {net or 'none'})" in prompt and "no such resistor on these pins" in prompt
