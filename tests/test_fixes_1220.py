"""20/12: the fixes of the clean-install test and the live run. One focused test (or a few) per item; every fix is generic (no part, net,
designator or project named in the code)."""
import json
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
JS = REPO / "ui" / "js"
PS1 = (REPO / "install.ps1").read_text(encoding="utf-8")
SH = (REPO / "install.sh").read_text(encoding="utf-8")
README = (REPO / "README.md").read_text(encoding="utf-8")
AGENT = (REPO / "INSTALL-AGENT.md").read_text(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from ui_whole import ui_source  # noqa: E402

needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def _steps(text):
    """{number: text} of the numbered steps of INSTALL-AGENT.md."""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^(\d+)\.\s", line)
        if m:
            cur = int(m.group(1))
            out[cur] = ""
        if cur is not None:
            out[cur] += line + "\n"
    return out


def _node(tmp_path, src):
    f = tmp_path / "t.js"
    f.write_text(src, encoding="utf-8")
    p = subprocess.run(["node", str(f)], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------- A1. the first screen of a fresh install

def test_a1_init_makes_no_empty_default_project_and_copies_the_example(home):
    r = subprocess.run([sys.executable, str(REPO / "pcb.py"), "init"], capture_output=True, text=True, timeout=120,
                       env={**__import__("os").environ, "PCB_ADVISOR_HOME": str(home), "PCB_ADVISOR_CONFIG": str(home / "config.json")})
    assert r.returncode == 0, r.stderr
    names = sorted(p.name for p in (home / "projects").iterdir() if p.is_dir())
    import workspace
    assert names == sorted(workspace.example_names())                      # the shipped examples, nothing else
    assert workspace.default_project() not in names                        # no empty "demo" as a side effect


def test_a1_the_page_opens_the_shipped_example_on_a_fresh_install(home):
    import serve
    import workspace
    workspace._copy_examples()
    listed = [{"name": n} for n in sorted(p.name for p in (home / "projects").iterdir() if p.is_dir())]
    ex = workspace.example_names()
    assert ex and serve._open_default(listed) == ex[0]
    # another project made first (alphabetically before it) does not win over the example while nothing was opened yet
    assert serve._open_default([{"name": "aaa-other"}] + listed) == ex[0]
    assert serve._open_default([]) is None                                 # no project at all: the start screen (Create a project)
    assert "function bootNoProject" in (JS / "boot.js").read_text(encoding="utf-8")


def test_a1_readme_run_section_says_the_example_opens_first():
    run = README.split("## Run", 1)[1].split("\n## ", 1)[0]
    assert "Blinker 555" in run and "Regulator 3V3" in run and "first time" in run.lower() and "Create a project" in run


# ---------------------------------------------------------------- A2. altium-mcp: the agent clones it, then runs the installer again

def test_a2_install_agent_step7_clones_into_the_default_folder_then_reruns():
    s7 = _steps(AGENT)[7]
    assert "git clone https://github.com/coffeenmusic/altium-mcp.git" in s7 and "Documents\\altium-mcp" in s7
    assert "run the installer again" in s7
    assert "optional" in s7.lower() and "never" in s7 and "failure" in s7


# ---------------------------------------------------------------- A3. the server starts once, and one next step

def test_a3_agent_always_sets_no_start_and_starts_the_server_only_in_step5():
    st = _steps(AGENT)
    assert "PCB_NO_START=1" in st[1] and "Always" in st[1]
    assert all("PCB_NO_START" in line for line in st[1].splitlines() if "install.ps1 | iex" in line or "install.sh |" in line)
    assert "Start the server, once" in st[5]
    assert not any("start.bat" in st[n] or "start.sh" in st[n] for n in st if n not in (5,))


def test_a3_init_prints_the_start_script_not_pcb_serve():
    src = (REPO / "pcb.py").read_text(encoding="utf-8")
    init = src[src.index("def cmd_init"):src.index("def cmd_serve")]
    assert "pcb.py serve" not in init and "start.bat" in init and "./start.sh" in init
    assert "project.create" not in init
    assert "double-click start.bat" in PS1 and "./start.sh" in SH          # the installers say the same next step


# ---------------------------------------------------------------- A4. no "System.Management.Automation.RemoteException" lines

def test_a4_native_stderr_is_printed_as_the_tools_own_line():
    fn = PS1[PS1.index("function Pcb-Line"):PS1.index("function Pcb-Run")]
    assert "System.Management.Automation.ErrorRecord" in fn and "Exception.Message" in fn
    assert "'System.Management.Automation.RemoteException'" in fn            # an empty stderr line prints as empty, not as the type name
    run = PS1[PS1.index("function Pcb-Run"):PS1.index("function Install-PcbAdvisor")]
    assert "Pcb-Line $_" in run and '$line = "$_"' not in run
    assert re.search(r"& winget install[^\n]*Pcb-Line \$_", PS1)
    PS1.encode("ascii")


# ---------------------------------------------------------------- A5. altium-mcp registered from another folder

def test_a5_a_registration_from_another_folder_is_named_and_changed_only_after_a_yes():
    blk = PS1[PS1.index("mcp get altium"):PS1.index("Claude Code CLI not found")]
    assert "$mcpMain" in blk and "$mcpVenvPy" in blk and ".Contains(" in blk       # the registered command is compared with this checkout
    assert "from another folder" in blk and "To register this one instead, run:" in blk
    assert "mcp remove -s user altium" in blk and "mcp add -s user altium" in blk
    assert "if ((Can-Prompt) -and (Ask " in blk                              # only the person's own yes; no console = no change
    assert "$yes -or ((Can-Prompt)" not in blk                              # PCB_YES=1 alone never replaces a working registration
    assert "if ($gotText.Contains((& $norm $mcpMain))) {" in blk             # same main.py = this checkout, whichever venv runs it
    assert "Left as it is" in blk
    assert "already registered with Claude Code, from this folder" in blk


# ---------------------------------------------------------------- A6. README: approvals and the install size

def test_a6_readme_says_claude_code_asks_to_approve_commands_and_the_size():
    inst = README.split("## Install", 1)[1].split("\n## ", 1)[0]
    assert "approve each command" in inst
    assert "400 MB" in inst and "git history" in inst


# ---------------------------------------------------------------- B1. the "busy… queued" notice ends with the turn

@needs_node
def test_b1_the_busy_notice_is_cleared_when_the_turn_ends(tmp_path):
    kit = (JS / "kit.js").read_text(encoding="utf-8")
    i, j = kit.index("let NA_RESULT = null;"), kit.index("/* C25-C27")
    out = _node(tmp_path, "const kesc=s=>String(s);const naShort=(s)=>s;const naTip=()=>'';let NA_FAIL=null;"
                ""
                "const area={removed:0,querySelectorAll:()=>[{remove(){area.removed++;}}]};const toastEl={hidden:false,dataset:{turn:'1'}};"
                "const $=s=>s==='#view'?area:s==='#toast'?toastEl:null;\n" + kit[i:j]
                + "\nNA_RESULT={page:'bom',text:'The agent is busy',at:Date.now(),turn:true};naTurnEnded();"
                  "const a=NA_RESULT;NA_RESULT={page:'bom',text:'Stock checked',at:Date.now(),turn:false};naTurnEnded();"
                  "console.log(JSON.stringify({after:a,kept:NA_RESULT&&NA_RESULT.text,toastHidden:toastEl.hidden,removed:area.removed}));")
    assert out["after"] is None and out["kept"] == "Stock checked"
    assert out["toastHidden"] is True and out["removed"] >= 1


def test_b1_every_turn_end_path_calls_naTurnEnded_and_every_busy_toast_is_turn_scoped():
    chat = (JS / "chat.js").read_text(encoding="utf-8")
    send = chat[chat.index("async function send("):]
    tail = send[send.rindex("  pending = false;"):]
    assert tail.index("naTurnEnded()") < tail.index("chatFlush(turnSession)")       # done, error and Stop end here, before a queued send goes
    resume_end = chat[chat.index("async function chatResumeEnd"):chat.index("async function chatStop")]
    assert "naTurnEnded()" in resume_end
    allsrc = "\n".join(p.read_text(encoding="utf-8") for p in JS.rglob("*.js"))
    busy = re.findall(r"toast\('The agent is busy with another request[^;]*;", allsrc)
    assert busy and all("turn: true" in b for b in busy)                            # every busy toast ends with the turn
    core = (JS / "core.js").read_text(encoding="utf-8")
    assert "naResult(msg, opts)" in core and "t.dataset.turn" in core


# ---------------------------------------------------------------- B2. a long header button label is never clipped on both sides

def test_b2_header_next_button_wraps_and_buttons_never_center_overflow():
    css = (REPO / "ui" / "styles" / "base.css").read_text(encoding="utf-8")
    nxt = re.search(r"\.vh-next \.btn\{[^}]*\}", css).group(0)
    assert "white-space:normal" in nxt and "height:auto" in nxt and "overflow:hidden" not in nxt and "ellipsis" not in nxt
    assert re.search(r"\.btn\{justify-content:safe center", css)               # every button: an overflow goes to the end, never both sides


@needs_node
def test_b2_btn_puts_a_long_label_in_the_title(tmp_path):
    out = _node(tmp_path, ui_source("js/kit.js") + "\nconsole.log(JSON.stringify({long: btn('3 lines, 15 parts proposed, waiting for your approval', {kind:'pri'}),"
                "short: btn('Check stock', {kind:'pri'}), own: btn('A label long enough to need a title of its own here', {title:'Own'})}));")
    assert 'title="3 lines, 15 parts proposed, waiting for your approval"' in out["long"]
    assert "title=" not in out["short"] and 'title="Own"' in out["own"]


# ---------------------------------------------------------------- B3. a step's answer: the text first, then the buttons

def test_b3_step_answer_panel_has_the_whole_sentence_before_its_buttons():
    prev = (JS / "views" / "previews.js").read_text(encoding="utf-8")
    chip = prev[prev.index("function pvResultChip"):prev.index("function pcbStatusHTML")]
    panel = chip[chip.index("panel: `"):]
    assert panel.index("${esc(c.head)}") < panel.index("${rest}") < panel.index('<div class="acts">${acts}</div>')
    note = prev[prev.index("function pvStepNote"):prev.index("function pvRunLine")] if "function pvRunLine" in prev else prev
    assert "cls: 'note-stack'" in note
    css = (REPO / "ui" / "styles" / "base.css").read_text(encoding="utf-8")
    assert re.search(r"\.note\.note-stack \.acts\{flex:1 0 100%", css)       # the buttons on their own line


# ---------------------------------------------------------------- B4. "Set board to W x H mm": the idea's text follows

def test_b4_resize_click_updates_the_old_size_in_the_idea_text_only(empty):
    import store
    idea = store.load_idea(empty)
    idea["goal"] = "A 25x20 board with two 10 x 5 mm buttons, 25 x 20 mm overall."
    idea["goal_by"] = "student"
    store.save_idea(empty, idea)
    store.set_board_size(empty, 30, 25)
    store.follow_size_click(empty, [[20, 25]])
    goal = store.load_idea(empty)["goal"]
    assert goal == "A 30x25 board with two 10 x 5 mm buttons, 30 x 25 mm overall."      # only the old size phrases changed


def test_b4_resize_board_hands_the_old_size_to_the_text_follow():
    src = (REPO / "scripts" / "serve.py").read_text(encoding="utf-8")
    rb = src[src.index("def resize_board"):src.index("def _undo_resize")]
    assert "layout.board_size(working)" in rb and "store.follow_size_click(proj, olds)" in rb
    undo = src[src.index("def _undo_resize"):src.index("def _undo_resize") + 1500]
    assert "store.follow_size_click(project, ib.get(\"new\"))" in undo          # an undone resize puts the text back too


# ---------------------------------------------------------------- B5. a claimed Altium draw that did not happen

def test_b5_claimed_draw_refused_gets_the_correction_from_the_records():
    import turn_truth as t
    reply = "Sheet 1 is written. Drawing it in Altium now."
    lines = t.closing_lines(reply, ["netlist.write:1 ok"], [], ["altium.draw_schematic: not run. The student did not ask for the drawing"], first_reply=True)
    assert any("the schematic was not drawn" in x and "refused" in x and "did not ask" in x for x in lines), lines
    assert t.closing_lines(reply, ["netlist.write:1 ok", "altium.draw_schematic: Sheet 1 drawn"], [], [], first_reply=True) == []
    placed = t.closing_lines("I placed the parts on the board.", ["bom.check: 3 lines"], [], [], first_reply=True)
    assert any("the parts were not placed" in x for x in placed), placed
    assert t.closing_lines("Next you can route the board yourself.", ["bom.check: 3 lines"], [], [], first_reply=True) == []
    assert t.closing_lines(reply, ["netlist.write:1 ok"], [], ["altium.draw_schematic: not run"], retry_follows=True) == []


# ---------------------------------------------------------------- B6. "file not in Sources" in plain words

@needs_node
def test_b6_a_cite_of_a_missing_file_reads_in_plain_words(tmp_path):
    out = _node(tmp_path, ui_source("js/kit.js", "js/core.js") + "\nS={sources:[]};fmtCites={state:'done',items:{'notes.pdf|p. 2':{status:'missing_file',page:true,reason:'notes.pdf is not in Sources'}}};"
                "console.log(JSON.stringify({c: chip('notes.pdf','p. 2')}));")
    assert "file not in Sources" not in out["c"]
    assert "no such file in this project" in out["c"] and "could not be checked" in out["c"]
