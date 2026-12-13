"""UX 27 (engineer-S4, C106): a pin's other name wrapped under its row is part of the name; a conflict of names alone says so.
The table texts are made for the test, in the two shapes a PDF text comes in (layout columns, plain)."""
import json
import pathlib
import subprocess

import pin_decisions
import pintable
import store
from skills import verify_part
from test_unverified_pins import _add, _datasheet
from test_wave4_verify_fixes import _node_bin

ROOT = pathlib.Path(__file__).resolve().parents[1]

PINS = [("1", "~{CS}"), ("2", "IO1"), ("3", "IO2"), ("4", "GND"), ("5", "IO0"), ("6", "CLK"), ("7", "IO3"), ("8", "VCC")]

HEAD = """3.3     Pin Description

   PAD NO.             PAD NAME                 I/O                  FUNCTION
        1                   /CS                  I        Chip Select Input
        2                DO (IO1)               I/O       Data Output
        3               /WP (IO2)               I/O       Write Protect Input
        4                  GND                            Ground
        5                 DI (IO0)              I/O       Data Input
        6                   CLK                  I        Serial Clock Input
        7           /HOLD or /RESET             I/O       Hold or Reset Input
"""
TAIL = "        8                   VCC                           Power Supply\n"
LAYOUT = HEAD + "                           (IO3)\n" + TAIL

PLAIN = """3.3 Pin Description
PAD NO. PAD NAME I/O FUNCTION
1 /CS I Chip Select Input
2 DO (IO1) I/O Data Output
3 /WP (IO2) I/O Write Protect Input
4 GND  Ground
5 DI (IO0) I/O Data Input
6 CLK I Serial Clock Input
7 /HOLD or /RESET
(IO3) I/O Hold or Reset Input
8 VCC  Power Supply
"""


def check(text, pins=PINS, **kw):
    return pintable.check([text], pins, "SOIC-8", **kw)


def test_wrapped_alternate_name_matches_in_both_shapes():
    for text in (LAYOUT, PLAIN):
        r = check(text)
        assert r["verify"] == "pass", r


def test_a_swapped_pin_is_still_a_conflict():
    swapped = [(n, {"3": "IO3", "7": "IO2"}.get(n, nm)) for n, nm in PINS]
    r = check(LAYOUT, swapped)
    assert r["verify"] == "mismatch" and not r["names_only"], r


def test_footnotes_and_description_wraps_are_not_names():
    for line in ("                           (2)", "                                                            (IO3)",
                 "                           (IO3) data line"):
        r = check(HEAD + line + "\n" + TAIL)
        assert r["verify"] == "mismatch", (line, r)
    # plain text: a row that has its description already takes no bracket from the next line
    r = check(PLAIN.replace("7 /HOLD or /RESET\n(IO3) I/O Hold", "7 /HOLD or /RESET I/O Hold or Reset\n(IO3) I/O Hold"))
    assert r["verify"] == "mismatch", r


def test_a_lone_bracket_outside_the_name_cell_is_never_a_name():
    full = PLAIN.replace("7 /HOLD or /RESET\n(IO3) I/O Hold or Reset Input", "7 /HOLD or /RESET I/O Hold or Reset\n(IO3)")
    for text in (full, HEAD + "(IO3)\n" + TAIL):
        r = check(text)
        assert r["verify"] == "mismatch", r
    # a list with spaces in the description does not move the column
    listed = HEAD.replace("Hold or Reset Input", "Hold, see 1, 2") + "                                                  (IO3)\n" + TAIL
    assert check(listed)["verify"] == "mismatch"


def test_a_name_just_under_the_row_but_not_joined_is_names_only_never_a_pass():
    text = HEAD + "\n                           (IO3)\n" + TAIL
    r = check(text)
    assert r["verify"] == "mismatch" and r["names_only"], r
    assert "only the name may differ" in r["issues"][0]
    # with a second, real conflict (or a pad count one) beside it, it is a plain conflict
    wrong = [(n, "SCL" if n == "6" else nm) for n, nm in PINS]
    assert not check(text, wrong)["names_only"]
    assert not check(text, pads=[str(i) for i in range(1, 8)])["names_only"]
    # a supply or ground name is never a matter of naming
    ground = HEAD + TAIL.replace("VCC                           Power Supply", "VCC") + "\n   (VOUT)\n"
    r = check(ground, [(n, "VOUT" if n == "8" else ("IO3" if n == "99" else nm)) for n, nm in PINS if n != "7"] + [("7", "/HOLD")])
    assert r["verify"] != "pass" and not r.get("names_only"), r


def test_the_tag_says_names_differ_only_for_that_kind():
    js = (ROOT / "ui/js/views/bom.js").read_text(encoding="utf-8")
    fn = js[js.index("function bomStatus("):]
    fn = fn[:fn.index("\n}\n") + 3]
    script = ("const bomLibRow = () => null;\n" + fn
              + "console.log(JSON.stringify([bomStatus({pins_status:'mismatch', pins_names_only:true, pins_issues:'pin 7'}),"
              + " bomStatus({pins_status:'mismatch', pins_issues:'pin 7'})]));")
    if not _node_bin():             # no node: the order of the two lines is what decides, and it is read from the source
        assert fn.index("Names differ") < fn.index("Pins conflict") and "l.pins_names_only" in fn
        return
    out = json.loads(subprocess.run([_node_bin(), "-e", script], capture_output=True, text=True, check=True).stdout)
    assert (out[0]["text"], out[0]["tone"]) == ("Names differ", "warn")
    assert (out[1]["text"], out[1]["tone"]) == ("Pins conflict", "bad")


def test_the_names_only_kind_reaches_the_bom_line_and_never_the_bulk_confirm(empty):
    _add(empty, "U1", "ABCD1234")
    store.write_sheet(empty, "01", {"sections": [{"id": "A", "title": "T"}], "parts": [{"ref": "U1", "section": "A", "pins": [
        {"num": "1", "name": "VCC", "net": "+3V3"}, {"num": "2", "name": "IO3", "net": "D3"}]}]})
    line = lambda: next(l for l in store.bom(empty) if l["key"] == "U1")
    _datasheet(empty, ["1 VCC Supply", "2 HOLD Hold input", "", "(IO3)"])
    assert verify_part.verify(empty, "U1")["verify"] == "mismatch"
    assert line()["pins_status"] == "mismatch" and line()["pins_names_only"] is True
    row = next(g for g in pin_decisions.waiting(empty)["groups"] if "U1" in g["refs"])
    assert row["own_look"] is True and row["blind"] is False
    # the student marks a pin wrong: the words change, so the naming kind is gone
    pin_decisions.accept(empty, "U1", wrong=["2"])
    assert line()["pins_status"] == "mismatch" and line()["pins_names_only"] is False
    # a re-check that finds a real conflict
    verify_part.verify(empty, "U1")
    assert line()["pins_names_only"] is True
    _datasheet(empty, ["1 VCC Supply", "2 HOLD Hold input", "3 IO3 Data"])
    assert verify_part.verify(empty, "U1")["verify"] == "mismatch" and line()["pins_names_only"] is False
