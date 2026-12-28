"""One record for the next action (15/12): every stage state's `next` carries `run` exactly when a Next click on another page starts that step,
and the page's Next button reads it (ui/js/shell.js stageNextBtn), never the label.

The walk reads every `_stage(...)` state that scripts/stages.py can return, with every label its `next` can carry (a label held in a
variable or chosen by a condition is followed to its values), and fails when a label names a step the Next click can start but the record
does not start it, or when a record claims a run that its label does not name. The JS half renders the real stageNextBtn and the real
previews.js stage-next handler for each label of the walk."""
import ast
import json
import pathlib
import shutil

import pytest

from scripts import stages

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "scripts" / "stages.py").read_text(encoding="utf-8")
TREE = ast.parse(SRC)
# a label names a runnable step when it starts with that step's verb ("Place ...", "Route ...")
VERBS = {run: label.split()[0] for run, label in stages.RUNS.items()}
# By design a Layout stage with a flag raised only opens the page: the student looks at the board first (previews.js stage-next, an amber
# "the board changed" only opens Layout). These are the only states where a label may name a runnable step and the click only moves.
LOOK_FIRST = {("pcb", "issues")}


def _funcs():
    return {n.name: n for n in TREE.body if isinstance(n, ast.FunctionDef)}


def _module_consts():
    out = {}
    for n in TREE.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            try:
                out[n.targets[0].id] = ast.literal_eval(n.value)
            except ValueError:
                pass
    return out


CONSTS = _module_consts()
FUNCS = _funcs()


def _strings(node, fn, seen=()):
    """Every string a label expression can take: constants, both arms of a condition, a variable's assignments in the function, the return
    values of a called function of this module, an f-string with its holes as '{}'."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.IfExp):
        return _strings(node.body, fn, seen) + _strings(node.orelse, fn, seen)
    if isinstance(node, ast.JoinedStr):
        return ["".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)]
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in CONSTS:
        return [CONSTS[node.value.id][ast.literal_eval(node.slice)]]
    if isinstance(node, ast.Name):
        if node.id in CONSTS and isinstance(CONSTS[node.id], str):
            return [CONSTS[node.id]]
        out = []
        for a in ast.walk(fn):
            if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id == node.id for t in a.targets) and a.value not in seen:
                out += _strings(a.value, fn, seen + (a.value,))
        return out
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS:
        callee = FUNCS[node.func.id]
        return [s for r in ast.walk(callee) if isinstance(r, ast.Return) and r.value is not None for s in _strings(r.value, callee, seen)]
    if isinstance(node, ast.BoolOp):
        return [s for v in node.values for s in _strings(v, fn, seen)]
    return []


def _run_for(run_node, label, fn):
    """The run a record has for one value of its label (a condition on the label is evaluated for that value)."""
    if run_node is None:
        return None
    if isinstance(run_node, ast.Constant):
        return run_node.value
    if isinstance(run_node, ast.IfExp) and isinstance(run_node.test, ast.Compare) and isinstance(run_node.test.ops[0], ast.Eq):
        rhs = _strings(run_node.test.comparators[0], fn)
        hit = label in rhs
        return _run_for(run_node.body if hit else run_node.orelse, label, fn)
    raise AssertionError("a run this walk cannot read: " + ast.unparse(run_node))


def _records(fn, node):
    """The next record(s) a `next_=` argument stands for: a dict literal, _go(...) (always a move), or a variable holding one of those."""
    if isinstance(node, ast.Dict):
        keys = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
        return [(lab, _run_for(keys.get("run"), lab, fn)) for lab in _strings(keys["label"], fn)]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_go":
        labels = _strings(node.args[1], fn) if len(node.args) > 1 else [stages.LABELS[ast.literal_eval(node.args[0])]]
        return [(lab, None) for lab in labels]
    if isinstance(node, ast.Name):
        out = []
        for a in ast.walk(fn):
            if isinstance(a, ast.Assign) and any(isinstance(t, ast.Name) and t.id == node.id for t in a.targets):
                out += _records(fn, a.value)
        return out
    raise AssertionError("a next_ this walk cannot read: " + ast.unparse(node))


def walk():
    """[(stage id, state, label, run)] for every _stage(...) call with a next_ in stages.py."""
    out = []
    for fn in FUNCS.values():
        for c in ast.walk(fn):
            if not (isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id == "_stage"):
                continue
            nxt = next((k.value for k in c.keywords if k.arg == "next_"), None)
            if nxt is None:
                continue
            sid = ast.literal_eval(c.args[0])
            for state in _strings(c.args[1], fn):           # a state chosen by a condition: each of its values
                for label, run in _records(fn, nxt):
                    out.append((sid, state, label, run))
    return out


WALK = walk()


def test_the_walk_reaches_every_stage_and_the_runnable_labels():
    assert {w[0] for w in WALK} == set(stages.ORDER) - {"checks"} | {"checks"}
    labels = {w[2] for w in WALK}
    assert set(stages.RUNS.values()) <= labels and "Place the parts again" in labels and "Next: Rules" in labels
    assert len(WALK) >= 50


@pytest.mark.parametrize("sid,state,label,run", WALK, ids=[f"{w[0]}-{w[1]}-{w[2]}" for w in WALK])
def test_a_next_label_that_names_a_step_starts_it(sid, state, label, run):
    names = next((k for k, verb in VERBS.items() if label.split()[0:1] == [verb]), None)
    if run is not None:
        assert run in stages.RUNS and label == stages.RUNS[run], f"{sid}/{state}: run {run!r} on the label {label!r}"
    elif names and (sid, state) not in LOOK_FIRST:
        pytest.fail(f"{sid}/{state}: the Next label {label!r} names {names!r}, but the click only moves to the page (no run)")


def test_derive_now_carries_run_only_with_the_records_own_words():
    st = [stages._stage("idea", "clean"), stages._stage("bom", "clean"), stages._stage("sch", "clean"),
          stages._stage("pcb", "not_started", "Parts not placed yet", next_={"label": "Place parts", "act": "go:pcb", "run": "place"})]
    now = stages.derive_now({}, st)
    assert now[0]["id"] == "stage:pcb" and now[0]["what"] == "Place parts" and now[0]["run"] == "place"
    st[3] = stages._stage("pcb", "issues", "x", "bad", 1, next_={"label": "Place the parts again", "act": "go:pcb"})
    assert "run" not in stages.derive_now({}, st)[0]


# ---------------------------------------------------------------- the button and its click (real shell.js and previews.js in node)

def _node():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    return node


def _ui(body):
    import test_s4b1_bom_page as h
    keep = h.FILES
    h.FILES = keep + tuple(f for f in ("js/views/pins.js", "js/views/previews.js") if f not in keep)       # another test module may have added pins.js already
    try:
        return h.node(body)
    finally:
        h.FILES = keep


CLICK = """
  const pressed = [];
  let shownPage = '';
  go = (p, t) => { shownPage = t || p; }; mainView = () => shownPage; loadPcbOutline = async () => {};
  // the target page's own buttons: one fake per selector of NEXT_RUN_BUTTON; a click is recorded with the run it stands for
  // two runs may press the same page button (the JLC zip, first or again): the click counts for the case's own run when its selector is that one
  let caseRun = null;
  const fake = sel => ({click() { pressed.push(NEXT_RUN_BUTTON[caseRun] === sel ? caseRun : Object.keys(NEXT_RUN_BUTTON).find(k => NEXT_RUN_BUTTON[k] === sel)); }});
  const qs0 = document.querySelector;
  document.querySelector = q => q === '#view' ? {querySelector: sel => fake(sel)} : qs0(q);
  const CASES = %s, out = [];
  (async () => {
    for (const [label, run, to] of CASES) {
      pressed.length = 0; shownPage = ''; caseRun = run;
      const here = to === 'rules' ? 'outputs' : 'rules';
      S = {stages: [{id: 'pcb', state: 'in_progress'}, {id: 'rules', state: 'clean'}], now: [{id: 'stage:x', what: label, page: to, ...(run ? {run} : {})}], bom: []};
      const html = stageNextBtn(here);
      const d = {stage: here, to, run: (html.match(/data-run="([^"]*)"/) || [])[1]};
      await ACTIONS['stage-next']({closest: () => null}, d);
      out.push({label, run, to, btn: (html.match(/>([^<>]*)<\\/span><\\/button>/) || [])[1] || '', dataRun: d.run || null, shown: shownPage, pressed: pressed.slice()});
    }
    console.log(JSON.stringify(out)); process.exit(0);
  })();
"""


def test_the_next_button_runs_what_the_record_says_for_every_label_of_the_walk():
    """E2E 20/12 #1: ONE rule. A record with run: the button says the action, the click goes to the page and presses that page's own button
    for the step (once). Without run: the button says "Go to <page>" and the click only moves."""
    _node()
    cases = sorted({(w[2], w[3], "pcb" if w[3] in ("place", "route", "drc") else {"propose": "bom", "write_sch": "sch", "draw": "sch", "erc": "sch",
                                                                                       "outputs": "outputs"}.get(w[3], w[0] if w[0] != "rules" else "pcb"))
                    for w in WALK if w[1] != "issues" and "{}" not in w[2]})
    out = json.loads(_ui(CLICK % json.dumps(cases)))
    assert len(out) == len(cases)
    titles = {"idea": "Idea", "bom": "BOM", "sch": "Schematic", "pcb": "Layout", "rules": "Rules", "outputs": "Outputs", "checks": "DFM"}
    for r in out:
        assert r["shown"] == r["to"], r                                    # every Next goes to its page
        names = any(r["label"].split()[0:1] == [verb] for verb in VERBS.values())
        if r["run"]:
            assert r["btn"] == r["label"] and r["dataRun"] == r["run"] and r["pressed"] == [r["run"]], r       # the action, started once
        else:
            assert r["btn"] == "Go to " + titles[r["to"]], r                 # a move says it is a move
            assert r["dataRun"] is None and r["pressed"] == [], r
            assert not names, r                                            # ... and so never names a step the click could start


def test_the_button_ignores_a_label_without_run():
    """A record without run never runs, whatever its words: the button says where it goes."""
    _node()
    out = json.loads(_ui(CLICK % json.dumps([["Place parts", None, "pcb"], ["Route the board", None, "pcb"]])))
    assert all(r["dataRun"] is None and r["pressed"] == [] and r["btn"] == "Go to Layout" for r in out)
    shell = (ROOT / "ui" / "js" / "shell.js").read_text(encoding="utf-8")
    assert "'Route the board': 'route'" not in shell and "NEXT_RUN_BUTTON[n.run]" in shell
    assert set(stages.RUNS) == set(__import__("re").findall(r"^\s*(?:const NEXT_RUN_BUTTON = \{)?\s*(\w+): '\[data-act", shell, __import__("re").M)) or \
        all(f"{k}: '[data-act" in shell for k in stages.RUNS)              # every run the server can send has its page button
