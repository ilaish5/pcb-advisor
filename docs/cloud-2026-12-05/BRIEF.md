# Brief for every worker session of the UX sign-off round (read fully before any work)

You are one worker in your own cloud container (Linux, no Altium). An orchestrator session checks your work.
Your task message names your role letter (W, I, S, J, T or F) and your inputs. Do only that role.

The question of the round: can a new user get from an idea to a finished BOM and a planned schematic without getting
stuck on an unclear message, without guessing the next step, and without doing work the system could do itself?
The owner's principles, in order: technical accuracy, reliability, ease of use.

## Rules for every role
- Push ONLY to the branch your task names. Never to `main`, never to another branch.
- Never edit `tests/acceptance/`, `docs/e2e-2026-11-27/ACCEPTANCE.md`, `shared/reference/`. Never look for hidden corpora.
- JLC: no cart, no order. Never click anything that adds to a cart or orders.
- Stop only processes you started, by PID. Never `pkill` by name.
- Do not say something works unless you ran it. End every report with "Not verified": everything you did not check.
- Commit and push every 10 steps or 20 minutes. Work that is not pushed is lost when the quota window ends.
- If you pass 60% of your context or your time limit, stop, push, and report the rest as NOT DONE.
- No model name in a commit or a pushed file. Nothing about the owner goes to an outside service.
- Report: write `docs/cloud-2026-12-05/reports/<your-name>.md`, commit, push, then send the same text to the parent
  session with send_message.

## Setup (all roles)
```
python3 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt "playwright==1.63.0"
```
Python Playwright must be 1.63.0 (it matches the preinstalled Chromium). Never run `playwright install`.

A clean workspace and server (never serve the repository's own `projects/`):
```
export PCB_ADVISOR_HOME="$PWD/local/ux-home"      # gitignored
.venv/bin/python pcb.py init                       # creates config.json, projects/demo, projects/led-chaser
.venv/bin/python pcb.py serve --no-browser --port 8931 > "$PCB_ADVISOR_HOME/server.log" 2>&1 &
echo $! > "$PCB_ADVISOR_HOME/server.pid"           # stop later with: kill "$(cat "$PCB_ADVISOR_HOME/server.pid")"
```
The frozen full project: `.venv/bin/python -I tests/acceptance/fetch_fixture.py`, then copy
`local/acceptance-fixtures/final-e2e-4l-1127/project` to `$PCB_ADVISOR_HOME/projects/final-e2e-4l` (always a COPY).
Check with `curl -s http://127.0.0.1:8931/api/projects`.
Browser: Chromium through Playwright, 1366x768 unless told otherwise; screenshots at device scale 1.

## Role W: blind walker (a new user with a live engine)
You play the person your task describes. The value of your walk is that you do not know the product.
- BLIND: do not open or search `scripts/`, `ui/`, `docs/`, `tests/`, `runtime/`, `README.md` or git history, before or
  during the walk. You may read this brief and run the setup commands above. Nothing else.
- Act only through the browser page, as a person would: click, type, scroll, read. No direct API calls, no file edits,
  no JavaScript that changes the page. One action per step.
- Decide the next action only from what is visible. If you cannot tell what to do, that is a finding (H1): write it
  down first, then try what a new user would try.
- Click only what your persona would click. Never loop over all buttons.
- Stay in character in the chat: answer the agent's questions as your persona would (a beginner does not know
  voltages or package names).
- Look at the screenshot image (not only the text) whenever a new page, dialog or state appears.
- Limits: 30 engine turns, 120 minutes. One walk per server and per project.

**The step log** `docs/cloud-2026-12-05/walks/<walk>.md`, one row per step:

| # | time | page | what I saw (the visible text that mattered, verbatim) | what I thought the next step was, and why | what I did | what happened, and after how many seconds | hesitation (H1-H8 or none) | shot |

Screenshot of every step: `docs/cloud-2026-12-05/shots/<walk>-<step>.png`.
Every agent reply: copy it verbatim from the page into `walks/<walk>-chat.md`, with the action chips shown under it.

Hesitation kinds:
- H1 the next step is not clear from what is on the screen
- H2 a text you did not understand (quote it)
- H3 an action with no visible result within 3 seconds
- H4 blind wait: more than 10 s without knowing what is running, or more than 60 s with no sign of progress
- H5 you were asked to do the system's work (type again something it knows, copy a path, run a command, refresh)
- H6 two places disagree (a number, a state, a name)
- H7 the agent's reply is wrong, does not answer the question, or says it did something that did not happen
- H8 work or state was lost (after a reload, Stop, or coming back to a page)

At the end of the log: counts per hesitation kind; clicks and minutes from the first message to an exported BOM (or to
where you stopped, and why); the number of decisions the product asked you to make; the three worst moments.

**After the walk** (you are no longer blind): attach the output of `.venv/bin/python pcb.py timeline <project> --full`
and `.venv/bin/python pcb.py usage <project>` as files next to the log. Do not go back and edit the log.

## Role I: inventory of every text a user can see
Write a script under `docs/cloud-2026-12-05/tools/` that produces `docs/cloud-2026-12-05/texts.tsv`. It must be
re-runnable. Columns: id, file:line, kind (button, heading, empty state, hint, toast, error, dialog, chat system line,
tooltip), trigger (what makes it appear), text.
Sources: `ui/index.html`, `ui/js/**`, and every sentence the server sends to the page (`scripts/serve.py`, `store.py`,
`stages.py`, `ledger.py`, `limits.py`, `turn_truth.py`, `readiness.py`, `turn_effects.py`, `pin_decisions.py`, and the
`error`, `message`, `note`, `why` fields of JSON replies). Parse the code (Python `ast`; for JavaScript a real
tokenizer), do not grep by eye. A string built from parts is one row with the variable parts shown as `{name}`.
Report: counts per kind and per file, and what the script cannot see (texts built at run time, texts from the engine).

## Role S: every page in every state
For each project (new empty, `led-chaser`, the copy of the frozen project) and each page (Idea, BOM, Schematic, Layout,
Rules, Outputs, DFM, Sources, Settings, project menu, search with Ctrl K, chat open and collapsed), at 1366x768 and
1024x700: save a full-page screenshot and the visible text (`innerText`) under `docs/cloud-2026-12-05/states/`.
Also every dialog and menu (New project, Confirm pins, Export, a toast's Details), and every failure you can cause for
real: a missing engine (`pcb.py config agent.providers.claude_code.command no-such-engine` on the clean workspace, then
send a chat message), a supplier that does not answer, an Altium step on Linux, a broken BOM file on import, a duplicate
project name. Do not press Revoke, Confirm or Approve on the frozen copy unless the state you are capturing needs it,
and then use a second copy. Name files `<project>-<page>-<state>-<width>.png` and `.txt`.
Report: the table of states captured, and each state you could not reach, with why.

## Role J: judge texts against the criteria
Input: your batch (a page or a server file), its rows in `texts.tsv`, its captures under `states/`.
Judge each text in the state where it appears, not as a bare string. For a text with no capture, read the code that
triggers it. Criteria:
- T1 says what happened or what the state is, in plain words: no file name, function name, HTTP code, `Errno`,
  internal id, or term the page does not explain, in the main sentence
- T2 says what to do now: names the one action and the exact button label; or makes clear that nothing is needed
- T3 true: matches the real state; a count equals the length of a list the page can show; never "done" for not done
- T4 one word per thing: the same thing is not named two ways (see `GLOSSARY.md` when it exists)
- T5 does not make the user work for the system: no retyping what it knows, copying a path, running a command, refreshing
- T6 fits: not clipped at 1366x768 or 1024x700 without a tooltip or wrapping

Output `docs/cloud-2026-12-05/reports/j-<batch>.md`: one row per FAILED text (texts.tsv id, the text, the criterion,
the reason in one sentence, a proposed wording), then the count of texts that passed. Before proposing a wording for
a text on a page the acceptance oracle reads, check `tests/acceptance/metrics/` and `tests/acceptance/live/` for a
pattern that matches the current wording, and say so in the row. You do not change product code.

## Role T: truth check of the agent's replies
Input: the walks' `-chat.md` files, the timelines, and the walks' project folders.
For every agent reply: (1) each thing it says it did is in the files (BOM, notes, sources) and in the timeline;
(2) each citation opens, and the cited page contains what is claimed; (3) each calculated number is right (redo the
calculation); (4) the reply answers the question that was asked; (5) it ends with a next step the page really offers.
Output `docs/cloud-2026-12-05/reports/t-truth.md`: one row per reply (walk, turn, verdict per point, evidence), then
the failures listed first by severity.

## Role F: fixer
Follow `docs/cloud-2026-12-04/BRIEF.md` in full (reproduce first, smallest right fix, a test that fails on the base and
passes after, a browser check with before and after screenshots, one commit per finding id, full suite before the
report). Base branch: the branch your task names. Findings: `docs/cloud-2026-12-05/FINDINGS.md`, only the ids your
task names. Additions for this round:
- A wording change keeps what the frozen oracle measures on that page. Read the metric first. Never add an attribute
  or an element only so an oracle selector matches.
- Never replace a clear sentence the server already writes with a general one.
- A fix to the agent's behaviour (`runtime/`): measure against the live engine, the same message 3 times before and 3
  times after, and quote all six replies in the report.
