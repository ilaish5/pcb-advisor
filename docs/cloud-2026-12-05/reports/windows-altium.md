# Windows/Altium check, 7/12/2026

- **Branch:** `windows/altium-check-1206`, from `main` at `72c19b6`.
- **Machine:** Windows 11 Pro, Altium Designer 26.8.1.31 (`C:\Program Files\Altium\AD26\X2.EXE`, PID 1824 at the start).
- **Workspace:** `PCB_ADVISOR_HOME=C:\Users\ilaish\pcb-home-1206`, outside the repo. The server came up from `start.bat` on port 8931.
- **Who ran it:** an orchestrating session, with nested Sonnet sessions. The student role clicked through the UI in the owner's Chrome (Claude in Chrome); the Altium role worked from the command line.

## Section 0
| Step | Result | Evidence |
|---|---|---|
| 0.1 pull | PASS | Local E2E 29/11 changes were committed first to `e2e/1129-partial` (pushed); main fast-forwarded to `72c19b6` |
| 0.2 branch | PASS | `windows/altium-check-1206` |
| 0.3 Playwright | PASS | `playwright==1.63.0` + chromium installed, exit 0 |
| 0.4 pytest `not altium` | NOT RUN | The owner's instruction: no full suite on this machine. It runs once at the end |
| 0.5 `pcb.py doctor` | PASS | quoted below |

```
ok    Python 3.10 or newer: Python 3.12.10
ok    Private Python environment (.venv)
ok    Python packages: pypdf, olefile, pillow
ok    git (for Update): git clone, Update works
ok    Claude Code: 2.1.337 (Claude Code)
ok    Claude sign-in: signed in
ok    Altium Designer: C:\Program Files\Altium\AD26\X2.EXE
ok    Network to JLCPCB: jlcpcb.com reachable
ok    Port 8931: pcb-advisor is already running here
ok    Writable workspace: C:\Users\ilaish\pcb-home-1206

Ready.
```

## Section 1: `windows or altium` tests
PASS. `PCB_ADVISOR_ALTIUM=1`. The run had 4 passes, 0 skips and 0 failures, which matches checklist row 1 (2 + 1 + 1):
```
============================= test session starts =============================
platform win32 -- Python 3.12.10, pytest-9.1.1, pluggy-1.6.0
rootdir: C:\Users\Public\Documents\Altium\pcb-advisor
configfile: pytest.ini
testpaths: tests
collected 6096 items / 6092 deselected / 4 selected

tests\test_altium_live.py ..                                             [ 50%]
tests\test_dfm_wave3.py .                                                [ 75%]
tests\test_review_fixes_server_lib.py .                                  [100%]

===================== 4 passed, 6092 deselected in 21.06s =====================
```

## Section 2: checklist of 4/12
(in progress)

## Section 3: new rows A1-A10
(in progress)

## Section 4: live engine measurements
(in progress)

## Not checked
(in progress)
