# Brief for every fixer session of the cloud round (read fully before any work)

You are a fixer in your own cloud container (Linux, no Altium). The orchestrator session checks your work and merges it.
Goal of the round: the browser UI, the user experience and the server at finished-product level.
The owner's three principles, in order: technical accuracy, reliability, ease of use (simple, never confusing).

## Where you work
- Base: branch `claude/new-session-d2g148`. Push ONLY to the branch your task names. Never to `main`, never to another branch.
- Never edit: `tests/acceptance/`, `docs/e2e-2026-11-27/ACCEPTANCE.md`, `shared/reference/`. Never look for hidden corpora.
- Findings are in `docs/cloud-2026-12-04/FINDINGS.md`. Your task names the ids. Do not fix other ids.

## Setup
`python3 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt playwright` and `git fetch origin --tags`.
Chromium is preinstalled: never run `playwright install`. node 22 is on PATH.

## How to fix one finding
1. Reproduce it yourself first, on the current code, and keep the command and output. A finding marked "reported" or
   "in doubt" in the register may be wrong: if you cannot reproduce it, do not fix it; report "not reproduced" with what you ran.
2. Fix the root cause. Smallest change that is right.
3. Add a test that fails before the fix and passes after. A test must run the behaviour: load the whole JS file in node,
   call the function, or call the HTTP route. A test that only searches the source for a string is not accepted.
   Real is better than fake: use a real server, real files, a real browser where the finding is about what the student sees.
4. Never weaken or delete an assertion to make a test pass. If an old test is wrong because the product changed on
   purpose, prove the intent from `git log` and say so in the commit message.
5. A UI finding is done only when you saw it fixed in a real browser (Playwright, 1440x900 and 1024x700) with a
   screenshot before and after under `docs/cloud-2026-12-04/shots/<id>-before.png`, `<id>-after.png`.
6. One commit per finding id. Message: `<id>: what was wrong, what it does now`. English.

## Before you report
- Full suite once: `.venv/bin/python -m pytest -q -rfE -m "not windows and not altium" -o faulthandler_timeout=600 -p no:cacheprovider < /dev/null`
  (about 15 minutes). Zero failures, or every failure explained as not yours with evidence.
- `for f in ui/js/*.js ui/js/views/*.js; do node --check "$f"; done` prints nothing.
- Stop only processes you started, by PID. Never `pkill` by name.
- Push your branch.

## Your report (write it to `docs/cloud-2026-12-04/reports/<stream>.md`, commit it, and end your turn with the same text)
Per id: FIXED / NOT REPRODUCED / NOT DONE, the reproduction command, the test name, the commit hash. Then the suite
totals. Then "Not verified": everything you did not check, plainly. Do not say something works unless you ran it.
