"""E2E 20/12 fixes: the friction points of the full fresh run (idea to JLC zip) and of the Update button test. One section per item."""
import json
import os
import pathlib
import re
import shutil
import subprocess
import time

import pytest

import stages
import store
import turn_truth
from names_text import names_list, sentence
from test_server import get, post, server  # noqa: F401  (server is a fixture)

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
UI = ROOT / "ui" / "js"


def _clean(sid):
    return stages._stage(sid, "clean")


# ---------------------------------------------------------------- 1. a Next that names an action starts it; any other Next says "Go to"

def test_1_the_named_actions_carry_a_run_and_their_button_says_the_action():
    for run in ("propose", "write_sch", "place", "outputs"):
        assert run in stages.RUNS
    assert stages.RUNS["propose"] == "Propose the parts" and stages.RUNS["write_sch"] == "Ask the agent to write the schematic"
    assert stages.RUNS["place"] == "Place parts" and stages.RUNS["outputs"] == "Generate outputs"
    assert stages.next_button({"label": "Place parts", "act": "go:pcb", "run": "place"}) == "Place parts"
    assert stages.next_button({"label": "Fix the BOM", "act": "go:bom"}) == "Go to BOM"
    assert stages.next_button({"label": "Next: Rules", "act": "go:rules"}) == "Go to Rules"
    st = stages._stage("bom", "not_started", "No parts yet", next_={"label": "Propose the parts", "act": "go:bom", "run": "propose"})
    assert st["next"]["button"] == "Propose the parts" and st["next"]["run"] == "propose"


def test_1_bom_and_outputs_stages_start_their_step():
    bom = stages.bom_stage({"bom": [], "idea": {"confirmed": True}})
    assert bom["next"]["run"] == "propose"
    now = stages.derive_now({}, [_clean("idea"), bom])
    assert now[0]["run"] == "propose" and now[0]["button"] == "Propose the parts"


def test_1_a_flagged_stage_only_moves_and_says_so():
    st = [_clean("idea"), _clean("bom"), _clean("sch"),
          stages._stage("pcb", "issues", "x", "warn", 1, next_={"label": "Route the board", "act": "go:pcb"})]
    top = stages.derive_now({}, st)[0]
    assert "run" not in top and top["button"] == "Go to Layout"


def test_1_the_ui_has_one_rule_for_the_button_and_presses_the_pages_own_button():
    shell = (UI / "shell.js").read_text(encoding="utf-8")
    m = re.search(r"const NEXT_RUN_BUTTON = \{(.*?)\};", shell, re.S)
    assert m and set(re.findall(r"(\w+): '\[data-act", m.group(1))) == set(stages.RUNS)       # every run the server sends has its page button
    assert "'Go to ' + STAGE_TITLES[n.to]" in shell and "b.click()" in shell
    prev = (UI / "views" / "previews.js").read_text(encoding="utf-8")
    assert "const PV_NEXT_RUNS" not in prev and "PV_NEXT_FROM" not in prev                   # the old Rules/Outputs-only copy is gone


def test_1_the_click_goes_there_and_presses_once_from_any_page():
    import test_stage_next_run as t
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    cases = [["Propose the parts", "propose", "bom"], ["Ask the agent to write the schematic", "write_sch", "sch"],
             ["Place parts", "place", "pcb"], ["Generate outputs", "outputs", "outputs"], ["Fix the BOM", None, "bom"]]
    out = json.loads(t._ui(t.CLICK % json.dumps(cases)))
    by = {r["label"]: r for r in out}
    for label, run, to in cases[:-1]:
        assert by[label]["btn"] == label and by[label]["pressed"] == [run] and by[label]["shown"] == to
    assert by["Fix the BOM"]["btn"] == "Go to BOM" and by["Fix the BOM"]["pressed"] == []


# ---------------------------------------------------------------- 2. "Next:" never names the stage that is done

def test_2_bom_approved_never_points_to_itself(empty):
    bom = stages._stage("bom", "in_progress", "BOM approved: 12 lines, 17 parts", "warn", 3, next_={"label": "Review the BOM", "act": "go:bom"})
    old_sch = stages._stage("sch", "not_started", "No schematic yet", next_=stages._go("bom"))       # what sch_stage said before
    what = stages.derive_now({}, [_clean("idea"), bom, old_sch])[0]["what"]
    assert what.startswith("BOM approved") and "Next: BOM" not in what
    sch = stages.sch_stage(empty, {"bom": [{"key": "R1", "refs": ["R1"], "qty": 1}]})
    assert sch["next"]["run"] == "write_sch"
    what = stages.derive_now({}, [_clean("idea"), bom, sch])[0]["what"]
    assert what == "BOM approved: 12 lines, 17 parts. Next: Ask the agent to write the schematic"


def test_2_with_no_bom_line_the_schematic_still_waits_on_the_bom(empty):
    assert stages.sch_stage(empty, {"bom": []})["next"]["act"] == "go:bom"


# ---------------------------------------------------------------- 3. "Still true" keeps a confirmed idea confirmed

def _flagged_idea(project):
    store.save_idea(project, {"goal": "a board", "agreed": [
        {"topic": "Supply", "text": "3.3 V from USB", "status": "unverified", "by": "student", "unverified_reason": "U1 was replaced by U9"},
        {"topic": "Size", "text": "30 x 25 mm", "status": "confirmed", "by": "student"}], "confirmed": True, "confirmed_at": "2026-12-20T10:00:00"})


@pytest.mark.parametrize("how", ["chat", "page"])
def test_3_still_true_confirms_the_item_and_leaves_no_draft(empty, how):
    _flagged_idea(empty)
    if how == "chat":
        store.confirm_idea_item(empty, topic="Supply", seen="3.3 V from USB")
    else:
        store.confirm_idea_item(empty, index=0)
    idea = store.load_idea(empty)
    assert not store.has_idea_draft(empty) and idea["confirmed"] and not idea.get("changed_since_confirm")
    item = idea["agreed"][0]
    assert item["status"] == "confirmed" and "unverified_reason" not in item
    assert stages.idea_stage({"idea": idea})["state"] == "clean"


def test_3_an_accept_of_a_new_proposal_is_still_an_edit(empty):
    _flagged_idea(empty)
    idea = store.load_idea(empty)
    idea["agreed"].append({"topic": "LED", "text": "one status LED", "status": "proposed", "by": "agent"})
    store.save_idea_draft(empty, idea)
    store.confirm_idea_item(empty, topic="LED")
    assert store.has_idea_draft(empty)                      # a new requirement accepted: saved with the next Confirm, as before


# ---------------------------------------------------------------- 4. lines without a part number: find them first

def test_4_the_offer_is_to_find_the_missing_part_numbers_first(server, empty):  # noqa: F811
    ids = [store.propose_bom(empty, r, {"value": "1k", "package": "0603"}, new=True)["id"] for r in ("R1", "R2")]
    post(server, "/api/proposals/batch", {"ids": ids, "decision": "approved"}, empty)
    _, st = get(server, "/api/state", empty)
    asks = [m for m in st["chat"] if m.get("ask")]
    assert len(asks) == 1 and "Draw an example schematic" not in asks[0]["text"]
    n = st["stages"][1]["next"]["label"]                    # the BOM's own Next says the same words
    assert n == "Find the missing part numbers (2)" and asks[0]["ask"]["yes"] == n
    assert re.search(r"draw", asks[0]["ask"]["no"], re.I)    # drawing anyway stays one click, and carries a draw word


# ---------------------------------------------------------------- 5. lists say "and N more", one helper

def test_5_names_list_says_and_n_more_and_never_doubles_a_period():
    assert names_list(["U2", "J1", "C1", "C2", "C3", "C4"]) == "U2, J1, C1, C2 and 2 more"
    assert names_list(["U2", "J1"]) == "U2, J1" and names_list([]) == ""
    assert names_list(["a.", "b."], 1) + "." == "a and 1 more."
    assert names_list(["x", "y", "z"], 2, "; ") == "x; y and 1 more"
    assert sentence("done..") == "done." and sentence("a and 3 more") == "a and 3 more."


def test_5_no_student_facing_list_is_cut_with_three_dots():
    pat = re.compile(r"""\.join\([^)]*\)[^\n]{0,40}(?:' \.\.\.' if len|" \.\.\." if len)""")
    hits = [f"{p.relative_to(ROOT)}:{i}" for p in SCRIPTS.rglob("*.py") if "bench" not in p.parts
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if pat.search(line) or re.search(r"\{' \.\.\.' if len\(", line)]
    assert hits == []
    js = [f"{p.name}:{i}" for p in UI.rglob("*.js") for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
          if re.search(r"\.join\([^)]*\)[^\n]{0,60}\? ' \.\.\.'", line)]
    assert js == []


def test_5_the_bridge_and_the_schematic_question_use_the_helper():
    from altium import bridge
    import serve
    assert bridge._more([f"C{i}" for i in range(1, 12)], 8) == "C1, C2, C3, C4, C5, C6, C7, C8 and 3 more"
    rows = [{"refs": ["U2", "J1"]}, {"refs": ["C1", "C2", "C3"]}]
    assert serve._ref_names(rows) == "U2, J1, C1, C2 and 1 more"
    assert "def _names(" not in (SCRIPTS / "serve.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 6. Gerber X2: only real extended commands count

def test_6_comment_attributes_are_rs274x_and_real_commands_are_x2(tmp_path):
    import jlc_upload
    plain = tmp_path / "a.GTL"
    plain.write_text("G04 #@! TF.GenerationSoftware,Altium Limited,Altium Designer*\nG04 #@! TF.FileFunction,Copper,L1,Top*\n%FSLAX44Y44*%\n%MOMM*%\nM02*\n")
    x2 = tmp_path / "b.GTL"
    x2.write_text("%FSLAX44Y44*%\n%MOMM*%\n%TF.FileFunction,Copper,L1,Top*%\n%TA.AperFunction,Conductor*%\nM02*\n")
    obj = tmp_path / "c.GTL"
    obj.write_text("%FSLAX44Y44*%\n" + "D10*\n" * 2000 + "%TO.N,GND*%\nM02*\n")           # an object attribute far into the file
    assert not jlc_upload._is_x2(plain) and jlc_upload._is_x2(x2) and jlc_upload._is_x2(obj)


def test_6_our_outjob_writes_rs274x_and_a_real_x2_set_gets_the_exact_setting(home):
    import jlc_upload
    import outjob
    text = outjob.TEMPLATE if hasattr(outjob, "TEMPLATE") else (SCRIPTS / "outjob.py").read_text(encoding="utf-8")
    assert re.search(r"^OutputType\d+=Gerber$", text, re.M) and "Gerber X2" not in text
    assert "Gerber Files" in jlc_upload.X2_FIX and "RS-274X" in jlc_upload.X2_FIX and "Gerber X2 Files" in jlc_upload.X2_FIX
    assert "look like" not in jlc_upload.X2_FIX


# ---------------------------------------------------------------- 7. a made zip is never red

def test_7_the_zip_notice_tone_is_warn_or_ok_never_bad():
    src = (UI / "views" / "outputs.js").read_text(encoding="utf-8")
    seg = src[src.index("JLC zip made:"):src.index("bomDownload(r.order_zip);")]
    assert "tone: outZipTone(" in seg and "bad:" not in seg
    fn = src[src.index("function outZipTone"):].split("\n", 1)[0]
    assert "'warn'" in fn and "'ok'" in fn and "'bad'" not in fn
    core = (UI / "core.js").read_text(encoding="utf-8")
    assert "['ok', 'warn', 'bad'].includes(opts.tone)" in core and "warn ? ' warn'" in core
    css = (ROOT / "ui" / "styles" / "base.css").read_text(encoding="utf-8")
    assert ".toast.warn{" in css


def test_7_tone_in_node():
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    src = (UI / "views" / "outputs.js").read_text(encoding="utf-8")
    fn = src[src.index("function outZipTone"):].split("\n", 1)[0]
    prog = fn + "\nconsole.log(JSON.stringify([outZipTone({}, [], [], []), outZipTone({}, ['BOM'], [], []), outZipTone({pins_warning: 'x'}, [], [], []), outZipTone({}, [], [], ['X2'])]));"
    out = subprocess.run([shutil.which("node"), "-e", prog], capture_output=True, text=True, timeout=30).stdout
    assert json.loads(out) == ["ok", "warn", "warn", "warn"]


# ---------------------------------------------------------------- 8. a plain "Not run" reason, and the routing claims are caught

@pytest.mark.parametrize("reply", ["OK, routing it again.", "Re-routing now.", "I'm routing it again now.", "Routing it again, one moment.",
                                   "So re-routing it now.", "I'm re-routing the board."])
def test_8_routing_again_is_a_claim_that_is_corrected(reply):
    assert turn_truth._claimed_kinds(reply) == ["altium.route_pcb"]
    assert "the board was not routed" in turn_truth.altium_claim_correction(reply, [], [])
    assert turn_truth.altium_claim_correction(reply, ["altium.route_pcb: 12 nets routed"], []) == ""


@pytest.mark.parametrize("reply", ["I will not route it again.", "You can route it again with the button.", "The router stopped.",
                                   "The board needs re-routing.", "Press Draw to start drawing it again."])
def test_8_no_claim_no_correction(reply):
    assert turn_truth.altium_claim_correction(reply, [], []) == ""


def test_8_the_not_run_reason_says_why_and_what_to_press():
    line = turn_truth.msg("not_run", "en", what=turn_truth.dropped_not_run(["altium.route_pcb"]))
    assert line.startswith("(Not run: ") and "can only explain" in line and 'press "Route board" on the Layout page' in line
    assert "(a change)" not in line and "could not make changes" not in line
    unknown = turn_truth.dropped_not_run(["zzz.unknown"])
    assert "a change" not in unknown and "write again" in unknown
    assert "בעמוד Layout" in turn_truth.dropped_not_run(["altium.route_pcb"], "he")


# ---------------------------------------------------------------- 9. a refused POST is in the activity log too

def test_9_a_refused_post_gets_a_user_change_line_with_status_and_error(server, empty):  # noqa: F811
    import activity
    code, _ = post(server, "/api/idea/item/confirm", {"index": "x"}, empty)
    assert code == 400
    for _ in range(50):
        rows = [r for r in activity.read(empty) if r["source"] == "user" and r["kind"] == "change" and r["data"]["path"] == "/api/idea/item/confirm"]
        if rows:
            break
        time.sleep(0.1)
    d = rows[-1]["data"]
    assert d["status"] == 400 and d["error"] == "invalid index" and d["body"] == {"index": "x"}


# ---------------------------------------------------------------- 10. the update flow

def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=str(cwd), check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                        "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})


def _commit(cwd, files, msg):
    for name, text in files.items():
        (cwd / name).parent.mkdir(parents=True, exist_ok=True)
        (cwd / name).write_text(text, encoding="utf-8")
        _git(cwd, "add", name)
    _git(cwd, "commit", "-q", "-m", msg)


@pytest.fixture
def repos(tmp_path):
    if not shutil.which("git"):
        pytest.skip("git is not installed")
    import update
    origin, install, dev = tmp_path / "origin.git", tmp_path / "install", tmp_path / "dev"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    _git(tmp_path, "clone", "-q", str(origin), str(dev))
    _git(dev, "checkout", "-q", "-b", "main")
    _commit(dev, {"app.py": "v = 1\n", "README.md": "hi\n"}, "first")
    _git(dev, "push", "-q", "-u", "origin", "main")
    _git(tmp_path, "clone", "-q", str(origin), str(install))
    update._version_cache.clear()
    yield install, dev
    update._version_cache.clear()


def test_10a_local_edits_name_the_exact_undo_command_per_file(repos):
    import update
    install, dev = repos
    _commit(dev, {"app.py": "v = 2\n"}, "Fix the app")
    _git(dev, "push", "-q")
    (install / "README.md").write_text("mine\n", encoding="utf-8")
    st = update.check(repo=install)
    assert not st["can_update"] and st["undo"] == ["git checkout -- README.md"] and st["can_backup"]
    assert "git checkout -- README.md" in st["reason"] and "Back up and update" in st["reason"]
    assert update.undo_command("M ", "a b.md") == 'git checkout HEAD -- "a b.md"'        # a staged edit, a name with a space


def test_10a_back_up_and_update_keeps_a_copy_and_updates(repos, tmp_path):
    import update
    install, dev = repos
    _commit(dev, {"app.py": "v = 2\n"}, "Fix the app")
    _git(dev, "push", "-q")
    (install / "README.md").write_text("mine\n", encoding="utf-8")
    res = update.apply(repo=install, smoke_check=lambda repo: "", backup=True, backup_into=tmp_path / "bk")
    assert res["ok"] and (install / "app.py").read_text(encoding="utf-8") == "v = 2\n"
    assert (pathlib.Path(res["backup"]) / "README.md").read_text(encoding="utf-8") == "mine\n"
    assert (install / "README.md").read_text(encoding="utf-8") == "hi\n"


def test_10a_without_backup_the_edits_still_stop_it(repos):
    import update
    install, dev = repos
    _commit(dev, {"app.py": "v = 2\n"}, "Fix the app")
    _git(dev, "push", "-q")
    (install / "README.md").write_text("mine\n", encoding="utf-8")
    res = update.apply(repo=install, smoke_check=lambda repo: "")
    assert not res["ok"] and (install / "README.md").read_text(encoding="utf-8") == "mine\n"


def test_10b_the_change_list_skips_merges_handoffs_tests_ci_and_docs(repos):
    import update
    install, dev = repos
    _commit(dev, {"app.py": "v = 2\n"}, "Place parts asks once")
    _commit(dev, {"notes.md": "x\n"}, "Handoff: 20/12 checks")
    _commit(dev, {"docs/a.md": "x\n"}, "Explain the outputs page")         # docs only, whatever the subject
    _commit(dev, {"app.py": "v = 3\n"}, "CI green on abc123")
    _commit(dev, {"tests/test_x.py": "x = 1\n"}, "Tests: cover the zip")
    _git(dev, "checkout", "-q", "-b", "side")
    _commit(dev, {"other.py": "y = 1\n"}, "Route the rest keeps tracks")
    _git(dev, "checkout", "-q", "main")
    _git(dev, "merge", "-q", "--no-ff", "-m", "Merge claude/side: route the rest", "side")
    _git(dev, "push", "-q")
    st = update.check(repo=install)
    assert [c["subject"] for c in st["commits"]] == ["Route the rest keeps tracks", "Place parts asks once"]
    assert st["skipped"] == st["behind"] - 2 == 5


def test_10_the_dialog_counts_the_rest_and_says_updated_once():
    js = (UI / "update.js").read_text(encoding="utf-8")
    assert "function updMoreLine" in js and "u.skipped" in js
    assert "updMarkDone(to); location.reload()" in js and "sessionStorage.removeItem(UPD_DONE_KEY)" in js
    assert "toast(`Updated to ${to}`)" in js                                # quiet: a plain toast goes to the page's one notice area
    assert "value=\"backup\"" in js and "{backup: true}" in js
    serve_src = (SCRIPTS / "serve.py").read_text(encoding="utf-8")
    assert 'apply_update(backup=data.get("backup") is True)' in serve_src
