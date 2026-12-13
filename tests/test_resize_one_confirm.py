"""Set board to W x H on a board that already has placed parts: ONE confirm, primary "Resize and place again" (the existing resize-then-Place
run), secondary "Only resize" (the plain resize). Wiring check of the page code (no browser)."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
JS = (ROOT / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
CORE = (ROOT / "ui" / "js" / "core.js").read_text(encoding="utf-8")


def test_the_resize_asks_once_when_parts_are_placed():
    fn = JS[JS.index("async function pcbResize("):JS.index("onAct('pcb-size-set'")]
    assert "pcbOutline.parts > 0" in fn
    assert "confirm: 'Resize and place again', alt: 'Only resize'" in fn
    first = fn.index("askConfirm(")
    assert first < fn.index("el.disabled = true")                       # the question comes before anything runs
    assert fn.index("pvRunStep('place', true, false, false, {width: w, height: h") < fn.index("api('/api/altium/outline-resize'")   # primary: the one run
    assert fn.count("askConfirm(") == 2                                # the old confirm (copper outside) stays for a board with no parts counted


def test_the_dialog_answers_alt_only_when_asked_for():
    assert "o.alt ?" in CORE and "v === 'alt' ? 'alt' : false" in CORE
