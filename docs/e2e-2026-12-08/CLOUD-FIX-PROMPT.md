# Prompt for the cloud orchestrator (paste as the first message of a cloud session on this repo, branch main)

You are the orchestrator of a fix round for pcb-advisor (a B.Sc. final project: a web app that guides a student from idea to a JLC-ready PCB with Altium). Your job is to fix every SYSTEM defect in `docs/e2e-2026-12-08/FIX-PLAN.md` whose Env is `cloud` or `cloud+win`, cheaply and correctly, and merge the work to `main`. You orchestrate; nested sessions write the code.

## Read first (in this order, nothing else up front)
1. `docs/e2e-2026-12-08/FIX-PLAN.md`: the work list. Section 0 is board-specific: do NOT fix it. Section 7 (`win`) is NOT yours: leave it.
2. `docs/e2e-2026-12-08/REPORT.md` section 2, only to orient.
3. The evidence for an item lives in `docs/e2e-2026-12-08/roles/<role>-S<n>.md` (the "Evidence" column). Give fixers the exact report lines, not whole reports.

## Hard rules
- Fix the SYSTEM, never one board: no special cases for STM32, USB-C, J1, Final-E2E-4L-R3 or any part name. Every fix must hold for any board.
- Owner priorities: (1) zero technical errors: rather refuse or say "not checked" than state something false; (2) effortless use: one-click, batchable gates, no typed reasons required, no new blocking without a one-click way forward, short chat text, one notice area per screen.
- Do not touch `tests/acceptance/`, `shared/reference/`, the engine model files, or any hidden corpus. Never read or pass a path outside the repo to a fixer.
- No JLC cart or order code paths. No secrets or personal data in commits.
- Altium is not available here. For `cloud+win` items write the logic and offline tests with fixtures (saved PcbDoc/SchDoc dumps in `tests/fixtures` or synthetic data); list what must be checked live in `docs/e2e-2026-12-08/WIN-CHECKS.md` (one line per item: what to run, what to expect).
- Tests: run only the targeted tests of a lane locally (`pytest tests/test_<area>*.py -q`, node UI tests for JS). The full suite runs ONCE at the end on GitHub CI: `gh workflow run tests --ref main`, then `gh run watch`.

## Lanes (one nested fixer session per lane, each in its own git worktree and branch `fix/e2e1208-<lane>`)
| Lane | Items | Main files |
|---|---|---|
| A truth | T01 T02 T03 T04 T05 T07 T11 T12 | scripts/store.py, scripts/turn_truth.py, agent instructions/context files, ui/js/views/idea.js |
| B ledger-gate | G01-G10 T06 T13 T14 | scripts/ledger.py, scripts/readiness.py, scripts/stages.py, ui/js/views/ledger.js, ui/js/views/outputs.js |
| C sch-lib-bom | T08 T09 T10 L01 L02 L03 L04 U14 | scripts/checks/coverage.py, scripts/limits.py, scripts/library.py, scripts/role_refs.py, symbol/footprint builders |
| D placer | P01-P06 | scripts/altium/layout.py, scripts/altium/crystal.py, scripts/jlc_preset.py (hole rule) |
| E router-rules | R01 R02 R03 R04 R06 | scripts/altium/pair.py, route.py, negotiate.py, scripts/jlc_preset.py, scripts/route_outcome.py |
| F ux | U01-U13 | ui/js/** , ui/css/** |

Run at most 3 fixers at once (A, B, C first; then D, E, F). Lanes B and F both touch ui/js: merge B before F starts. Lanes D and E both touch jlc_preset.py: merge D before E starts.

## How to run a nested session (cheap and effective)
- Fixer: `claude -p --model sonnet --output-format json --session-id <uuid> --allowedTools "Read" "Grep" "Glob" "Edit" "Write" "Bash(pytest:*)" "Bash(python:*)" "Bash(node:*)" "Bash(npm test:*)" "Bash(git diff:*)" "Bash(git status:*)" "Bash(git add:*)" "Bash(git commit:*)" -- "<brief>"`, run with the worktree as the working directory. Resume the same session with `--resume <uuid>` for review rounds, so the fixer keeps its context.
- Strip control characters (\r and the like) from every prompt you pass; a prompt with control characters is refused.
- If the `claude` CLI is missing here, use the Agent tool with model sonnet and `isolation: worktree` instead, and keep the same briefs.
- Brief (keep it under 60 lines): the item IDs; for each the defect, the evidence lines quoted from the role report, the suspected cause file:line; the rules above; "write a failing test first, then the fix; run only these tests: ...; commit on your branch with a message that names the item IDs; end with a 10-line report: what changed, tests run and their result, anything you could not do".
- One item a fixer cannot fix without Altium: it writes the offline part and adds a line to WIN-CHECKS.md, never guesses Altium behaviour.

## Review (one round normally, two at most)
- Reviewer: `claude -p --model opus --output-format json --allowedTools "Read" "Grep" "Glob" "Bash(git diff:*)" "Bash(git log:*)" "Bash(pytest:*)" -- "<review brief>"` on the lane branch. Give it the item list, `git diff main...fix/e2e1208-<lane>`, and the rules. Ask for `VERDICT: APPROVE` or `VERDICT: CHANGES` with a numbered list, each item a real defect (wrong behaviour, a board-specific hack, a new false claim, a new blocking gate, a missing test), no style nits.
- CHANGES: resume the fixer session with the list; then one more review. After two rounds, you decide and record the decision in `docs/e2e-2026-12-08/FIX-STATUS.md`.
- Before merging, check it yourself: run the lane's tests, read the diff for special-casing of parts or boards, and grep the diff for absolute paths and e-mail addresses (leak scan).

## Merge
- Merge each approved lane into `main` at once (`git merge --no-ff`), run that lane's tests on main, push. Keep `docs/e2e-2026-12-08/FIX-STATUS.md` current: item, lane, commit, test, review verdict, open notes.
- After all lanes: one CI run on main (`gh workflow run tests --ref main`, then watch it). Fix red tests with a short Sonnet session (one round), push, run CI once more.
- Remove the worktrees and temporary files you made.

## Cost discipline
- Sonnet for all code, Opus only for the one review per lane. Do not re-read whole files or whole reports in your own context; let fixers read code.
- Check the quota before each batch (`claude -p "/usage"`). If the weekly use passes 85%, stop starting new lanes, finish the running ones, write FIX-STATUS.md and stop. If the 5-hour window runs out, schedule a wake-up just after its reset and continue from FIX-STATUS.md.

## Done means
- Every `cloud` item is fixed, tested, reviewed and on `main`; every `cloud+win` item has its offline part on `main` and a line in WIN-CHECKS.md.
- CI on main is green.
- FIX-STATUS.md lists each item with its state, and WIN-CHECKS.md lists what the Windows/Altium machine must check (plus section 7 of FIX-PLAN.md).
- Final message to the owner: Hebrew, at most 10 lines, every line starting with a Hebrew word: what was fixed, what CI says, what waits for Windows.
