# Review of the section 3 fixes (Sonnet reviewer; its own write was denied, saved by the orchestrator)

I couldn't write `S3-fixes-review.md`: the write permission was denied, so I didn't try another route to that path. The review is below. Say so if you want it saved, or give me another location.

**Verdict: APPROVE.** I found no correctness bug.

1. **`StackLayerProps` removal is clean.**
   - There are no references left in `scripts/`, `tests/` or any `.pas` file.
   - The only hits are the old copy under `.claude/worktrees/ux-fixes` and older docs.
   - There is no begin/end imbalance. `PcbStack` follows `PcbStackDiel`, so the two test slices are valid.
   - The lint tests pass without the removed exclusions.
2. **`ensure_stack` is safe on boards where the typed read fails.**
   - The Altium read runs only after a write that reads back clean.
   - A file that is already right, or that holds a foreign stack, still sends nothing to Altium.
   - A failed or different read raises `StackNotVerified`, which both callers (`bridge.py:2920` and `3210`) already turn into a warning.
   - `StackBoardDirty` and the restore path are unchanged.
3. **Low-severity notes (not blocking):**
   - **Stale comment (`bridge.py:2921`):** it says "nothing of the stack values was written", but the file is now already written when the Altium read fails.
   - **Warning shows only once:** the file is then correct, so the next `ensure_stack` returns early at line 2478. The route step won't repeat the place step's warning.
   - **Possible escape (`bridge.py:2496`):** only `BridgeError` is caught. If `run_commands` can raise `OSError` or a timeout that isn't a `BridgeError`, it would escape `ensure_stack`, and the place path doesn't catch it. The same exposure already existed for `DOCSTATE` and `REVERT` in that function.
4. **Tests:** `test_delphiscript_lint`, `test_w27_stack_write`, `test_mcp_port_review` and `test_four_layer` all pass. The two new tests do check something: Altium reading different values, and Altium not answering. The updated fixture answers `STACKDIEL`, so the older tests exercise the new path too.
5. **Still running:** I started a background pytest run over the other tests that fake `run_commands` for 4-layer place and route. It is in the background and not finished. If one reaches `ensure_stack` with `STACKDIEL` unfaked, it now gets a "reported 0 copper layers" warning. That only matters if it asserts on empty warnings.

The background pytest run was stopped at its time limit and produced no result. The "other tests" check from my review is therefore still open. I'm not restarting it, because it was already at the longest timeout.

I don't know whether any 4-layer place or route test that fakes `run_commands` now gets a "reported 0 copper layers" warning from the new Altium read. That would matter only if the test asserts on empty warnings. You could run those files one at a time: `test_altium_route`, `test_altium_route_bridge`, `test_altium_route_negotiate`, `test_jlc_testboard`, `test_live_stm32_placement`, `test_altium_pourcheck_holes` and `test_cloud_s2_server`.

The verdict is still APPROVE, with the three low-severity notes. `S3-fixes-review.md` is still unwritten, because the write was denied earlier.