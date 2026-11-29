# Run state - E2E rerun 29/11 (A12)
- main at start: see `git log -1` when the server started (recorded below).
- Stage: 0 (setup)
- Server: http://localhost:8931 (pcb.py serve, main checkout)
- Chrome: Windows "Browser 1" (deviceId 26a71dec...)
- Log:
  - 535056d Status 29/11: R4 and the MCP round merged, known limits (hidden board skipped by the owner, oracle Altium harness, bridge items left), pre-E2E acceptance run not valid as a measurement
  - S1 done (07:41-~08:30): 13 requirements, 4 layers. Student 20 confusions. Lecturer GATE PASS (agy Gemini 4 Hydrogen; Neon is not offered on the org Google account). Engineer (Opus): 0 BLOCKER, 6 WRONG, 2 FRICTION, 2 COSMETIC. Designer (agy): themes B 9, H 7, E 3, G 1 (targets for the whole run: B 3, H 2, E 3, G 5).
  - S2 started.

## S2 reviews (29/11 ~09:30)
- Lecturer (agy Hydrogen): GATE: FIX, 5 items (AMS1117+MLCC/VBUS cap, crystal CL, BME280 2nd cap + pinouts + flash /WP /HOLD, cost/Extended, re-confirm IMU+Memory).
- Designer: 28 entries C21-C48, B14 E5 F3 H2 I2 C1 D1 (1 WRONG C47). Real ones added to UX queue items 9-14.
- Engineer (Opus): stopped by 5h quota, resumed 09:31.
- Next: one combined fix list to the student, then lecturer re-check, then S3.
- Engineer S2: 6 WRONG (shared C22 auto-applied, Y2 LSE gm_crit needs high drive, 45% vs 58%, 'covers every block' unchecked, unreadable PDFs rated good, encrypted BME280.pdf called missing). Queue 15-16.
- 10:20 S2 re-check (lecturer on agy Opus 4.6, Gemini weekly quota out): GATE: PASS (LDO->AP2112K, VBUS 5.7uF, IMU->LSM6DSO, $22.19/board; crystal caps ACCEPTABLE, check by eye at schematic). S3 Library sent to the student (Antigravity + claude-sonnet-4-6).

## PAUSE for reboot (29/11 ~10:25) - how to resume
- Student session local_c80a9e82 was stopped at the very start of S3 (Library); see the last rows of roles/student.md for the exact point.
- After reboot: restart the server `.venv/Scripts/python.exe scripts/pcb.py serve --port 8931 --no-browser` (from the repo root), reconnect Windows Chrome (Claude in Chrome), then resend the S3 instruction (Antigravity engine + claude-sonnet-4-6, stop before Next: Schematic).
- UX branch claude/ux-fixes-1129 in .claude/worktrees/ux-fixes: items 1-14 committed; item 15 (PDF read) was in progress; item 16 left. Not merged (merge after the E2E, with review + leak scan).
- agy: Gemini weekly quota is out until 6/12; run-agy.ps1 defaults to claude-opus-4-6-thinking; the designer uses claude-sonnet-4-6.
- Pending reviews: designer for C49-C70 (the S2 fix part) - batch with S3.
- Cron wake-ups are session-only and are lost on reboot: set a new one after the next 5h reset.
- 10:30 UX item 15 committed (9c44893). Before item 16, fix tests test_ux9_skipped_pin_checks.py and test_wave4_verify_fixes.py (same node error on the branch). Safe to reboot.
