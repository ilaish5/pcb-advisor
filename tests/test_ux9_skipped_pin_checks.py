"""UX 9 (C47, C36): a pin check that could not check anything is a "Skipped" step with a neutral mark, never a green tick; the pins
preview shows no raw status word."""
import pathlib
import sys


sys.path.insert(0, str(pathlib.Path(__file__).parent))
from test_wave4_verify_fixes import _run  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
UNCHECKED = '{"line": "L", "verify": "unchecked", "issues": "no pins of this part on a sheet to check"}'


def test_unchecked_verify_part_is_skipped_with_the_reason():
    from gateway import events
    assert events.skipped_reason("Running verify_part.py demo U1", UNCHECKED) == "Skipped (no schematic yet)"
    assert events.skipped_reason("Running verify_part.py demo U1", '{"verify": "unchecked", "issues": "x"}') == "Skipped (could not check)"
    assert events.skipped_reason("Running verify_part.py demo U1", '{"verify": "pass"}') is None
    assert events.skipped_reason("Running other.py", UNCHECKED) is None


def test_a_skipped_run_is_a_skip_chip_and_not_a_check():
    import agent
    meta = {"stream": True, "runs": [{"label": "Running verify_part.py demo U1", "failed": False, "skipped": "Skipped (no schematic yet)"},
                                     {"label": "Running verify_part.py demo U2", "failed": False}]}
    a, b = agent.real_tools(meta, [])
    assert a["st"] == "skip" and a["d"] == "Skipped (no schematic yet)" and "check" not in a
    assert b["st"] == "ok" and b["check"] is True


def test_no_stream_engine_skips_too():
    import agent
    meta = {"calls": [{"tool": "run_command", "input": {"command": "python scripts/skills/verify_part.py demo U1"}, "result": UNCHECKED}]}
    chips = agent.real_tools(meta, [])
    assert chips and chips[0]["st"] == "skip" and "check" not in chips[0]


def test_ui_skip_mark_is_neutral_and_pins_preview_has_no_raw_status(tmp_path):
    chat = (ROOT / "ui/js/chat.js").read_text(encoding="utf-8")
    i = chat.index("function toolMark"); j = chat.index("function toolsHTML")
    k = chat.index("\n}\n", j) + 3
    js = ("const icon = (n) => '<i ' + n + '>'; const esc = s => String(s); const CLAIMED_TIP = 'x';\n" + chat[i:k] +
          "\nconsole.log(JSON.stringify({m: toolMark({st:'skip'}), h: toolsHTML([{t:'a',st:'skip',d:'Skipped (no schematic yet)'}])}));")
    out = _run(js, tmp_path)
    assert 'ok-t' not in out["m"] and 'minus' in out["m"] and 'ok-t' not in out["h"] and 'Skipped (no schematic yet)' in out["h"]
    mp = (ROOT / "ui/js/views/modelpreview.js").read_text(encoding="utf-8")
    assert "esc(st)" not in mp and "pins_status" not in mp[mp.index("function mpPins"):mp.index("async function mpPaint")]
