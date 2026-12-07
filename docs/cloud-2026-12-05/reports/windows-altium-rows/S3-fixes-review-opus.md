# S3 fixes review (Opus, read only): commit ab0c370

**Verdict: APPROVE** (nothing blocks; 1 doc leftover and 1 stale comment worth fixing next time, the rest are notes)

Ran: `pytest -q tests/test_w27_stack_write.py tests/test_mcp_port_review.py tests/test_four_layer.py`: all pass.

## Question 1: do Place and Route stop?
No. The brief's premise is wrong. Both callers catch `StackNotVerified` and carry on:
- Place, `scripts/altium/bridge.py:2919-2922`: the exception text goes into `warnings` and placement continues. Only `StackBoardDirty` and a plain `BridgeError` stop it.
- Route, `scripts/altium/bridge.py:3209-3214`: the text goes into `cap_warn`, `stack_added` comes from `exc.added`, and the route is drawn.
- What the student sees if Altium is busy or does not answer: a warning that says "The JLC... stack-up was written, but Altium could not be asked to confirm it (...)". The file on disk is right (it was already checked by the Python read-back at 2493). Because the probe's `BridgeError` is wrapped as `StackNotVerified` (2497-2498), the backup is NOT put back. That is correct: the file is good.
- If Altium reads different values: the warning says "Altium does not read the ... stack-up: <diffs>". That is correct and is the point of A4.
- Result: no regression in flow. There is a new warning in some cases, and a new Altium round trip on the first 4 layer Place/Route of a board.

## Findings
1. **(nit) Stale caller comment.** `scripts/altium/bridge.py:2921` says "nothing of the stack values was written". The new probe-failure path raises `StackNotVerified` after the values WERE written. The message the student sees is right; the comment is now false. Failure scenario: a later fixer trusts the comment and adds a `_restore` here, which would undo a correct stack write.
2. **(low) Leftover reference.** `docs/ARCHITECTURE.md:148` still lists "a property `StackLayerProps` may not be able to set" as one of the allowed try blocks. The routine is gone, so the rule doc now names code that does not exist. The commit says the header comment of the .pas was cleaned, but this doc was not. The hits in `docs/cloud-2026-12-04/*` and `docs/cloud-2026-12-05/*` are historical reports and are fine to keep. No other code or test references are left.
3. **(low) The confirmation is one-shot.** After a probe failure (Altium busy), the file already matches the profile. The next `ensure_stack` call returns at `bridge.py:2477-2478` (`not diffs`) without probing. Failure scenario: on the first Route the student sees "Altium could not be asked to confirm it". On the second run the warning is gone, but Altium never confirmed anything. If the A4 goal is "Altium agrees", this is inconsistent. Either probe also on the no-diff path when 4 layers are in use, or say in the docstring that the probe is post-write only.
4. **(medium, PLAUSIBLE) A runtime exception inside `PcbStackDiel` now sits on the main path.** Before this commit, `STACKDIEL` was only reached by the read-only check. Now every first 4 layer Place or Route sends it. `PcbStackDiel` checks for nil (`AdvisorBridge.pas` ~2864-2883), but the property reads on the dielectric object are not guarded. Failure scenario: an Altium build or board where the dielectric object lacks a property raises inside the script. Per ARCHITECTURE.md, that pauses the script debugger. The probe then times out (start 45 s plus stall 60 s) and turns into a warning. The NEXT batch (the placement commands at 2937, or the route at 3216) then meets a paused script, fails, and the whole Place/Route is restored from backup. Before this commit, Place/Route would have succeeded. Evidence that this does not happen on the owner's Altium: the S3 live run returned [] twice. Other builds are untested.
5. **(low) Misleading message when Altium returns no rows.** If `STACKDIEL` answers with zero `stackdiel` lines and no `ERR` (for example an empty response), `stack_altium_check` returns "Altium reported 0 copper layers". The student then reads "Altium does not read the JLC stack-up from the board file: Altium reported 0 copper layers", which suggests the file is wrong when the probe simply gave nothing. No test covers this case.
6. **(low) Exceptions that can escape.** `stack_altium_check` can raise only what `run_commands` raises: `BridgeError` (an `ERR` line is turned into `BridgeError` at `bridge.py:1363`) or `BaseException` (for example `KeyboardInterrupt`, which is re-raised on purpose). `stack_profile` already succeeded at 2472, so it cannot raise here. The parsing uses `dict(...split("=",1))` with an `"="` guard, and `num()` catches `KeyError`/`ValueError`. Nothing escapes as a non-`BridgeError` in normal use.
7. **(test coverage) The probe path is covered only with mocks.** `tests/test_w27_stack_write.py` covers success (the order PROJECT, STACKDIEL), Altium reading different values, and Altium not answering, all through a monkeypatched `run_commands`. Not covered:
   - a caller-level test that Place or Route turns the probe's `StackNotVerified` into a warning and does NOT restore the backup;
   - the case of 0 rows;
   - the real Pascal. The only Pascal checks are string-slice tests that `PcbStackDiel` uses typed `IPCB_LayerObject` and nil checks.

   The only real proof is the live row-2 run (S3-fixes.md). That is acceptable for this repo's policy, but it should be stated as live-only.
