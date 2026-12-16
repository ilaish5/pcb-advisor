"""4.4: Place on a board that holds parts asks "Place the parts again?". A refusal that has nothing to do with that question (a draft
schematic, a part not drawn, a constraint with no part, footprint errors, the layer count) comes FIRST, at once, from a read-only check
that runs the same code as Place (bridge._place_file_refusals, bridge._place_inputs, constraints.blocking), in the shape a refused
Place has. A check that fails never stops Place. Altium is faked: nothing here starts it."""
import json
import pathlib

import pytest

import constraints
import serve
import session as session_mod
import store
from altium import bridge
from test_chat_turns import call, server  # noqa: F401
import test_s4b1_bom_page as _h

PARTS = [{"ref": "R1", "footprint": "FP", "pins": [{"number": "1", "net": "A"}]},
         {"ref": "C1", "footprint": "FP", "pins": [{"number": "1", "net": "A"}]}]


class Board:
    """A linked project whose files say what each refusal needs; Altium is never asked (run_commands fails the test)."""

    def __init__(self, project, home, monkeypatch):
        self.project = project
        alt = home / "alt"
        (alt / "Library").mkdir(parents=True)
        self.prj, self.pcb = alt / "B.PrjPcb", alt / "B.PcbDoc"
        self.prj.write_text("[Design]\n", encoding="utf-8")
        self.pcb.write_bytes(b"pcb")
        self.altium_asked = []
        monkeypatch.setattr(bridge, "run_commands", lambda cmds, **k: self.altium_asked.append(cmds) or (_ for _ in ()).throw(AssertionError("Altium was asked")))
        monkeypatch.setattr(bridge, "_linked", lambda p: self.prj)
        monkeypatch.setattr(bridge, "_project_pcb", lambda p: self.pcb)
        monkeypatch.setattr(bridge, "_netlist_parts", lambda p: [dict(x) for x in PARTS])
        monkeypatch.setattr(bridge, "read_pcblib", lambda path: {"footprints": [{"name": "FP", "pads": []}]})
        monkeypatch.setattr(bridge, "read_prjpcb", lambda path: {"pcbs": [str(self.pcb)], "sheets": [], "outjobs": []})
        for kind in ("schlib", "pcblib"):                                     # built: the button plans no library build
            bridge.library_paths(project)[kind].write_bytes(kind.encode())
        self.drawn = {"R1": ("id1", "s"), "C1": ("id2", "s")}
        monkeypatch.setattr(bridge, "_sch_links", lambda prj: dict(self.drawn))
        self.draft, self.fp_errors, self.unbound, self.stack = [], [], "", None
        monkeypatch.setattr(store, "draft_parts", lambda p: list(self.draft))
        monkeypatch.setattr(store, "footprint_error_parts", lambda p, refs=None, buyable=False: list(self.fp_errors))
        monkeypatch.setattr(constraints, "blocking", lambda p: self.unbound)
        monkeypatch.setattr(bridge, "_stack_count", lambda pcb: self.stack)
        monkeypatch.setattr(constraints, "bind_when_bom_settled", lambda p: [])

    def files(self):
        """Every file of the project and of the Altium folder, with its bytes: the read-only check must leave all of them as they were."""
        out = {}
        for root in (store.pdir(self.project), self.prj.parent):
            for f in sorted(pathlib.Path(root).rglob("*")):
                if f.is_file():
                    out[str(f)] = f.read_bytes()
        return out


@pytest.fixture
def board(empty, home, monkeypatch):
    return Board(empty, home, monkeypatch)


REFUSALS = {
    "draft": (lambda b: setattr(b, "draft", [{"sheet": "01", "ref": "R1", "why": "", "detail": ""}]), "still a draft: R1 is a placeholder"),
    "undrawn": (lambda b: b.drawn.pop("C1"), "The schematic is not drawn in Altium for C1"),
    "footprints": (lambda b: setattr(b, "fp_errors", [{"line": "R1", "refs": ["R1"], "footprint": "FP", "errors": ["pad off grid"]}]),
                   "Cannot place: 1 part has a footprint with errors"),
    "constraint": (lambda b: setattr(b, "unbound", "The parts were not placed: Constraint \"USB at the edge\": USB is not a part of the BOM. Nothing was changed."),
                   "Constraint \"USB at the edge\""),
    "layers": (lambda b: setattr(b, "stack", 4), "The project says 2 copper layers but the board file has 4"),
}


@pytest.mark.parametrize("kind", list(REFUSALS))
def test_the_check_gives_the_refusal_place_gives_and_changes_nothing(board, kind):
    REFUSALS[kind][0](board)
    with pytest.raises(bridge.BridgeError) as placed:
        bridge.place_pcb(board.project)
    before = board.files()
    with pytest.raises(bridge.BridgeError) as checked:
        bridge.place_check(board.project)
    assert str(checked.value) == str(placed.value) and REFUSALS[kind][1] in str(checked.value)
    assert board.files() == before and board.altium_asked == []


def test_nothing_to_refuse_is_none_and_place_would_go_on_to_altium(board):
    assert bridge.place_check(board.project) == {"hand": [], "moved_now": [], "missing": [], "flipped": []} and board.altium_asked == []
    with pytest.raises(AssertionError, match="Altium was asked"):         # the real Place passes the same checks and asks Altium next
        bridge.place_pcb(board.project)


def test_a_planned_library_build_leaves_the_library_checks_to_the_run(board):
    board.fp_errors = [{"line": "R1", "refs": ["R1"], "footprint": "FP", "errors": ["x"]}]
    assert bridge.place_check(board.project, ["library.build"]) == {"hand": [], "moved_now": [], "missing": [], "flipped": []}      # the build makes the footprints anew
    board.draft = [{"sheet": "01", "ref": "R1", "why": "", "detail": ""}]
    with pytest.raises(bridge.BridgeError, match="still a draft"):            # a build does not redraw: still refused
        bridge.place_check(board.project, ["library.build"])


# ---------------------------------------------------------------- the server: the same answer as the button, read only

def _button(project):
    return serve.run_step_button(project, session_mod.current(project, None), "place", {})


@pytest.mark.parametrize("kind", list(REFUSALS))
def test_the_endpoint_answers_in_the_shape_of_a_refused_place(board, kind):
    REFUSALS[kind][0](board)
    before = board.files()
    got = serve.place_check(board.project)
    assert board.files() == before and board.altium_asked == [] and not serve.STEP_LOCK.locked()
    code, body, _ = _button(board.project)
    assert code == 400 and got == {"can_place": False, "refusal": {"error": body["error"]}}
    assert not body.get("needs_replace")


def test_the_check_takes_no_lock_and_answers_while_a_step_runs(board):
    board.draft = [{"sheet": "01", "ref": "R1", "why": "", "detail": ""}]
    assert serve.STEP_LOCK.acquire(blocking=False)
    try:
        got = serve.place_check(board.project)
        assert got["can_place"] is False and "still a draft" in got["refusal"]["error"] and serve.STEP_LOCK.locked()
    finally:
        serve.STEP_LOCK.release()


def test_a_clean_board_or_a_failed_check_never_stops_place(board, monkeypatch):
    assert serve.place_check(board.project) == {"can_place": True, "refusal": None, "hand": [], "moved_now": [], "missing": [], "flipped": []}
    monkeypatch.setattr(bridge, "place_check", lambda p, plan=(): (_ for _ in ()).throw(KeyError("broken")))
    got = serve.place_check(board.project)
    assert got["can_place"] is None and got["refusal"] is None and "KeyError" in got["unchecked"]
    # a part missing from the library is no refusal of the button: it builds the library first and places then
    monkeypatch.setattr(bridge, "place_check", lambda p, plan=(): (_ for _ in ()).throw(bridge.Fixable("prereq.library_not_built", "No footprint for R1: run library.build first.")))
    assert serve.place_check(board.project)["refusal"] is None


def test_the_endpoint_is_a_get_that_answers_an_object(server, empty, monkeypatch):  # noqa: F811
    monkeypatch.setattr(bridge, "place_check", lambda p, plan=(): (_ for _ in ()).throw(bridge.BridgeError("The schematic is still a draft: R1.")))
    code, body = call(server, "GET", "/api/altium/place-check", empty)
    assert code == 200 and body["can_place"] is False and body["refusal"] == {"error": "The schematic is still a draft: R1."}
    assert not serve.STEP_LOCK.locked()


# ---------------------------------------------------------------- the page: the refusal first, else exactly one question

PAGE = """
  const asked = [], sent = [], seen = [];
  let release = null;
  askConfirm = async o => { asked.push(o.title); return true; };
  askChoice = async o => { asked.push(o.title); return true; };
  api = async (url, body) => {
    sent.push(url);
    if (url === '/api/altium/place-check') {
      seen.push({busy: pvBusy, renders: renders});
      %s
    }
    return {summary: 'done'};
  };
  let renders = 0;
  refresh = async () => {}; loadAltium = () => {}; renderCenter = () => { renders++; }; pvPollStart = () => {}; pvPollStop = () => {};
  pvAltiumLinked = () => true;
  (async () => {
    pcbOutline = %s;
    %s
    console.log(JSON.stringify({asked, sent, seen, note: pvNote.pcb ? {kind: pvNote.pcb.kind, text: pvNote.pcb.text} : null, busy: pvBusy, checking: pvChecking})); process.exit(0);
  })();
"""
DRAFT = "The schematic is still a draft: R1 is a placeholder. Nothing was changed."


def _page(check, run, outline="{parts: 5}"):
    keep = _h.FILES
    _h.FILES = keep + tuple(f for f in ("js/views/pins.js", "js/views/previews.js") if f not in keep)
    try:
        return json.loads(_h.node(PAGE % (check, outline, run)))
    finally:
        _h.FILES = keep


REFUSED = "return {can_place: false, refusal: {error: %s}};" % json.dumps(DRAFT)


def test_a_refusal_shows_at_once_with_no_question_and_no_place():
    out = _page(REFUSED, "await pvRunStep('place', false);")
    assert out["asked"] == [] and out["sent"] == ["/api/altium/place-check"]
    assert out["note"] == {"kind": "bad", "text": DRAFT} and out["busy"] == "" and out["checking"] is False
    assert out["seen"] == [{"busy": "", "renders": 0}]          # no progress line flashed while the check ran


def test_the_refusal_note_is_the_one_a_refused_place_shows():
    today = _page("", "await pvFinish('place', {error: %s}, false, {replace: false});" % json.dumps(DRAFT))
    assert _page(REFUSED, "await pvRunStep('place', false);")["note"] == today["note"]


@pytest.mark.parametrize("check", ["return {can_place: true, refusal: null};", "return {can_place: null, unchecked: 'x'};",
                                   "throw new Error('server gone');", "return null;"])
def test_a_clean_or_failed_check_asks_the_one_question_and_places(check):
    out = _page(check, "await pvRunStep('place', false);")
    assert out["asked"] == ["Place the parts again?"]
    assert out["sent"] == ["/api/altium/place-check", "/api/altium/place"]


def test_a_second_click_while_the_check_runs_does_nothing():
    run = """
    const first = pvRunStep('place', false);
    await new Promise(r => setTimeout(r, 0));
    await pvRunStep('place', false);
    await ACTIONS['altium-step']({}, {step: 'place'});
    release({can_place: true, refusal: null});
    await first;"""
    out = _page("return await new Promise(r => { release = r; });", run)
    assert out["sent"] == ["/api/altium/place-check", "/api/altium/place"] and out["asked"] == ["Place the parts again?"]


def test_an_empty_board_is_not_checked_first():
    out = _page(REFUSED, "await pvRunStep('place', false);", outline="{parts: 0}")
    assert out["sent"] == ["/api/altium/place"] and out["asked"] == []


def test_close_and_retry_shows_the_refusal_before_its_question():
    out = _page(REFUSED, "await ACTIONS['altium-close-retry']({}, {step: 'place', pid: '42', docs: 'B.PcbDoc', known: '1'});")
    assert out["asked"] == [] and out["sent"] == ["/api/altium/place-check"] and out["note"]["text"] == DRAFT


def test_the_page_reads_only_a_false_can_place_as_a_refusal():
    prev = (pathlib.Path(__file__).resolve().parent.parent / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
    fn = prev[prev.index("async function pvPlaceCheck"):prev.index("async function pvRunStep")]
    assert "r.can_place === false" in fn and "{soft: true}" in fn and "finally { pvChecking = false; }" in fn
