"""Set board to W x H on a board that already has placed parts: ONE confirm, primary "Resize and place again" (the existing resize-then-Place
run), secondary "Only resize" (the plain resize). Wiring check of the page code (no browser)."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
CORE = (ROOT / "ui" / "js" / "core.js").read_text(encoding="utf-8")


def test_the_resize_asks_once_when_parts_are_placed():
    fn = JS[JS.index("async function pcbResize("):JS.index("onAct('pcb-size-set'")]
    assert "pcbOutline.parts > 0" in fn
    assert "confirm: 'Place all parts again (removes routing)', alt: 'Only change the outline'" in fn
    assert "any that end up outside the new outline are listed" in fn and "the routing is removed" in fn
    first = fn.index("askConfirm(")
    assert first < fn.index("el.disabled = true")                       # the question comes before anything runs
    assert fn.index("pvRunStep('place', true, false, false, {width: w, height: h") < fn.index("api('/api/altium/outline-resize'")   # primary: the one run
    assert fn.count("askConfirm(") == 2                                # the old confirm (copper outside) stays for a board with no parts counted


def test_the_dialog_answers_alt_only_when_asked_for():
    assert "o.alt ?" in CORE and "v === 'alt' ? 'alt' : false" in CORE


def test_only_change_the_outline_on_a_routed_board_gives_a_notice_not_a_second_confirm():
    fn = JS[JS.index("async function pcbResize("):JS.index("onAct('pcb-size-set'")]
    branch = fn[fn.index("if (r.resize_needs_place)"):fn.index("else if (r.error)")]
    assert "if (onlyOutline) {" in branch and "toast('Copper would be outside the new outline, so only Place all parts again (removes routing) can do this')" in branch
    assert branch.index("if (onlyOutline)") < branch.index("askConfirm(")           # the question is only reached when the student did not choose "only"
