# Cloud review brief, 11/12 fix branches

Paste this into a new cloud session (Claude app or claude.ai/code, repository pcb-advisor, Opus).

Review two pushed branches against `main` and say whether each can be merged. Do not merge into main.

- `claude/fix-win1211-portable-df785e` (5 commits): findings W4, W5, W8-W14 of `docs/e2e-2026-12-08/WIN-RUN-1211.md`.
- `claude/fix-placer-p02p03-3b6202` (9f52437): a single resolver in `scripts/altium/layout.py` for role-named caps, ESD and connector caps (P02/P03). Partial: VDDA caps and crystal load caps are still open.

For each branch:
1. Correctness: read the diff for bugs, for special cases keyed on a part, net or project name, and for false claims shown to the student. Zero technical errors: "not checked" beats a wrong claim.
2. Fix-break loops: this is the 4th E2E round. For every changed function, run `git log -p` or `git log -L` and read the earlier rows in `docs/e2e-*/FIX-STATUS.md`. Say whether the change undoes or weakens an earlier fix. Give a clear verdict on:
   - W10, which reverses the earlier decision W14/N2 (a library-verified part still waits; it was listed in both manifest lists) and edits `tests/test_pin_waiting.py`. Find why that decision was made and which is right. The Outputs page still counts that part as waiting, so the page and the manifest may now disagree.
   - The placer branch. P37/P38 and P01-P06 patched the same area. Is this a real step or another patch? Are the looser ESD and connector-cap limits applied only where the connector body makes the old limit impossible?
3. Merge each branch into a scratch copy of main, alone and together, and check for conflicts. In `WIN-RUN-1211.md`, main's version wins, plus the FIXED cells. CI already ran on each branch alone (runs 48745319463, 48745324308). Run the suite once on the combined result.

Keep it small. Fix a real bug only when the fix is small, with a test, on that branch, then push. Otherwise report it.

Report, per branch: merge / merge after fix X / do not merge, with reasons; the real findings with file:line; the suite result.

Rules: fix the system, never one board. Do not touch `tests/acceptance/`, `shared/reference/` or any hidden corpus. No secrets or personal data.
