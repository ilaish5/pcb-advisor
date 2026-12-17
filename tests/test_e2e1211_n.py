"""Lane N (final student E2E, S3-S4 confusions C16-C24)."""
import json
import pathlib
import subprocess

import pytest

from test_wave4_verify_fixes import _node_bin

REPO = pathlib.Path(__file__).resolve().parent.parent
SHELL = (REPO / "ui" / "js" / "shell.js").read_text(encoding="utf-8")


def node_json(script, tmp_path):
    node = _node_bin()
    if not node:
        pytest.skip("node is not installed")
    (tmp_path / "t.js").write_text(script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_n2_next_is_disabled_with_the_reason_while_a_step_runs(tmp_path):
    i = SHELL.index("/* ONE rule for every stage's Next")
    src = SHELL[i:SHELL.index("onAct('stage-next'", i)]
    script = ("const btn = (label, o) => JSON.stringify({label, ...o});\nlet S;\nconst stageOf = () => ({next: {label: 'Next: Layout', act: 'go:pcb'}});\n"
              "const STAGE_TITLES = {sch: 'Schematic', pcb: 'Layout'};\nlet pvBusy = '';\nconst PV_STEPS = {draw: {label: 'Draw in Altium'}};\nlet lib = '';\nconst libBusyNow = () => lib;\n"
              + SHELL[SHELL.index("const nowList = "):SHELL.index("\n", SHELL.index("const nowList = "))] + "\n" + src + """
const out = [];
S = {now: [{id: 'stage:pcb', what: 'Place parts', page: 'pcb'}]};
out.push(stageNextBtn('sch'));
pvBusy = 'draw'; out.push(stageNextBtn('sch'));
pvBusy = ''; lib = 'build'; out.push(stageNextBtn('sch'));
console.log(JSON.stringify(out));""")
    idle, run, build = [json.loads(x) for x in node_json(script, tmp_path)]
    assert not idle.get("disabled")
    # runs live on the server and survive a page change: Next stays enabled and says so
    assert not run.get("disabled") and run["title"] == 'Altium keeps working on "Draw in Altium"; you can move on.'
    assert not build.get("disabled") and "library build" in build["title"] and "you can move on" in build["title"]


def test_n4_the_gate_line_is_hidden_while_the_run_line_says_the_sign_in_wait(tmp_path):
    a = SHELL.index("/* ALTIUM-REACH BEGIN */")
    block = SHELL[a:SHELL.index("/* ALTIUM-REACH END */", a)]
    script = ("const esc = s => String(s), btn = (l, o) => `<button data-act=\"${o.act}\">${l}</button>`;\nlet pvRun = null;\n" + block + """
let inserted = '';
const el = {dataset: {}, setAttribute() {}, getAttribute: () => null, insertAdjacentHTML: (_, h) => { inserted += h; }};
const root = {querySelectorAll: () => [el], querySelector: () => (inserted ? {} : null)};
altiumReach = {reachable: false, state: 'modal', reason: 'Altium is showing its Sign In window.', action: ''};
const out = [];
pvRun = {running: true, waiting: 'Altium opened its Sign In window'};
out.push(altiumGateApply(root), inserted);
pvRun = null;
out.push(altiumGateApply(root), inserted.length > 0);
console.log(JSON.stringify(out));""")
    during, ins, after, shown = node_json(script, tmp_path)
    assert during == 0 and ins == ""        # one Sign In message: the run line's
    assert after == 1 and shown is True     # the run ended: the gate line says it


import test_s4b1_bom_page as _h # noqa: E402  (the whole-UI harness: the ui files loaded in one page)

_h.FILES = _h.FILES + ("js/views/pins.js",)
ui_node = _h.node


def _row(extra_line, lib_row, waiting=None):
    return ui_node("""
      const l = Object.assign({key: 'X1', refs: ['R1'], library: 'ok', mpn: 'ABC123'}, %s);
      S = {library: [Object.assign({line: 'X1', status: 'ok', build_status: 'ok', built: true}, %s)], bom: [l], pin_decisions: {waiting: %s}};
      console.log(bomRow(l).split('<td class="c-st">')[1].split('</td>')[0]);
    """ % (extra_line, lib_row, waiting or "null"))


def test_n5_no_netlist_sheet_one_ask_button_and_draw_disabled_with_the_reason():
    keep = _h.FILES
    _h.FILES = keep + ("js/views/previews.js",)        # previews.js starts timers: the script ends itself
    try:
        out = json.loads(ui_node("""
      pvAltiumLinked = () => true;
      S = {bom: [], sheets: [{id: 'S1', altium: true, title: 'S1'}], stages: []};
      const none = pvDrawActions();
      S.sheets.push({id: '01', title: 'Main'});
      console.log(JSON.stringify({none, some: pvDrawActions()})); process.exit(0);
    """))
    finally:
        _h.FILES = keep
    assert "disabled" in out["none"] and "write the schematic first" in out["none"]
    assert out["none"].count('data-act="sch-ask-draw"') == 1 and "Ask the agent to write the schematic" in out["none"]
    assert "sch-ask-draw" not in out["some"] and "disabled" not in out["some"].split("altium-step")[1][:200]


def test_n7_agent_instructions_answer_first_and_check_before_ready():
    t = (REPO / "runtime" / "AGENTS.md").read_text(encoding="utf-8")
    assert "direct question" in t and "yes or no" in t and "one-line" in t       # answer first
    assert 'never say "ready" and then "Correction"' in t and "check first" in t   # check before claiming


def test_n9_a_later_stage_in_bad_state_does_not_lead_while_an_earlier_stage_has_work():
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    import stages
    st = [stages._stage("idea", "clean"), stages._stage("bom", "clean"), stages._stage("sch", "clean"),
          stages._stage("pcb", "not_started", next_=stages._go("pcb", "Next: Layout")),
          stages._stage("rules", "issues", "2 rules below the JLC minimum", "bad", 2, next_={"label": "Apply the rules", "act": "go:rules"})]
    now = stages.derive_now({}, st)
    assert now[0]["page"] == "pcb" and not now[0]["blocks"]          # the real order: Layout first
    rules = next(n for n in now if n["id"] == "stage:rules")
    assert not rules["blocks"] and rules["tone"] != "bad"            # not red: it is not what stops the student now
    st[3] = stages._stage("pcb", "clean")
    now = stages.derive_now({}, st)
    assert now[0]["id"] == "stage:rules" and now[0]["blocks"]        # nothing earlier is open: now it is the blocker


def test_n9_open_pins_and_accepted_warnings_do_not_cancel_a_later_real_blocker():
    import sys
    sys.path.insert(0, str(REPO / "scripts"))
    import stages
    sts = [stages._stage("idea", "clean"),
           stages._stage("bom", "issues", "Library built, 2 parts' pins to check", "warn", 2),
           stages._stage("sch", "issues", "ERC warnings accepted", "warn", 1),
           stages._stage("pcb", "clean"),
           stages._stage("rules", "issues", "2 rules below the JLC minimum", "bad", 2, next_={"label": "Apply the rules", "act": "go:rules"})]
    now = stages.derive_now({}, sts, 2)
    assert now[0]["id"] == "stage:rules" and now[0]["blocks"] is True


def test_n8_each_erc_row_has_a_plain_meaning_by_rule_kind_and_one_click_to_the_agent(tmp_path):
    src = (REPO / "ui" / "js" / "views" / "previews.js").read_text(encoding="utf-8")
    a = src.index("const ERC_MEANING")
    b = src.index("function ercDetailsHTML")
    fn = src[a:src.index("\n}\n", b) + 3]
    script = ("const esc = x => String(x), btn = (label, o) => `<button data-act=\"${o.act}\">${label}</button>`; const ERC_MAX_ROWS = 50, onAct = () => {}, send = () => {}, setView = () => {};\n" + fn + """
const rows = [
  {level: 'warning', kind: 'Net has only one pin', message: 'Net has only one pin: Pin X-1', object: 'Pin X-1'},
  {level: 'warning', kind: 'Nets with no driving source', message: 'Net N1 contains the following pins with no driving source', object: 'N1'},
  {level: 'warning', kind: 'Component revision is Out of Date', message: 'Component Q is out of date', object: 'Q'},
  {level: 'warning', kind: 'Some rule nobody listed', message: 'odd', object: ''}];
const m = rows.map(r => ercMeaning(r));
const html = ercDetailsHTML({rows});
console.log(JSON.stringify({m, html}));""")
    r = node_json(script, tmp_path)
    one, drv, old, odd = r["m"]
    assert one.startswith("Real") and "No ERC" in one
    assert drv.startswith("Real") and "pull" in drv
    assert old.startswith("Cosmetic")
    assert odd.startswith("Not classified")             # an unknown rule is never guessed at
    assert r["html"].count('data-act="erc-ask-fix"') == 4 and "Ask the agent to fix this" in r["html"]


def test_n6_open_pins_offer_the_datasheet_check_and_the_nc_button_says_when_evidence_is_missing(tmp_path):
    src = (REPO / "ui" / "js" / "views" / "outputs.js").read_text(encoding="utf-8")
    a = src.index("function outNcActs")
    fn = src[a:src.index("\n}\n", a) + 3]
    script = ("const btn = (label, o) => JSON.stringify({label, ...o}), plural = (n, w) => n + ' ' + w; let S;\n" + fn + """
const items = [{ref: 'U1', num: '3'}, {ref: 'U2', num: '4'}];
const out = [];
S = {bom: [{refs: ['U1'], datasheet: 'a.pdf'}, {refs: ['U2'], datasheet: ''}]}; out.push(outNcActs(items));
S = {bom: [{refs: ['U1'], datasheet: 'a.pdf'}, {refs: ['U2'], datasheet: 'b.pdf'}]}; out.push(outNcActs(items));
console.log(JSON.stringify(out));""")
    some_missing, all_have = node_json(script, tmp_path)
    assert "Ask the agent to check each pin against the datasheet" in some_missing and "nc-ask-ds" in some_missing
    assert "Mark all 2 as NC" in some_missing and "no datasheet for 1" in some_missing
    assert "no datasheet" not in all_have.replace("Ask the agent to check each pin against the datasheet", "")


def test_n3_unchecked_pins_after_a_build_have_one_click():
    cell = _row("{pins_status: 'not_checked'}", "{}")
    assert 'Pins not checked' in cell and 'data-act="confirm-pins"' in cell


def test_n3_pins_that_wait_for_the_schematic_say_so_and_are_not_a_warning():
    cell = _row("{pins_status: 'not_checked'}", "{}", "{later: [{line: 'X1'}], questions: 0}")
    assert 'Asked once a pin is wired' in cell and 'warn' not in cell


def test_n3_a_build_note_has_a_button_and_a_warning_without_any_action_is_not_warn_coloured():
    cell = _row("{}", "{build_status: 'warn', issue_what: ['3D model offset'], issue_list: ['x']}")
    assert 'Check: 3D model offset' in cell and 'data-act="bom-show-row"' in cell
    cell = _row("{pin_decision: {basis: 'user_knowledge'}, pins_status: 'verified'}", "{}")
    assert 'Checked by you, no datasheet' in cell and 'warn' not in cell
