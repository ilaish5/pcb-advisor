# Install pcb-advisor (instructions for an AI agent)

You are a CLI coding agent (Claude Code, Antigravity, or similar) asked to install pcb-advisor for the person at the
keyboard. Do every step yourself, run the commands, and check each result. Ask the person ONLY for: a browser
sign-in, an administrator/UAC prompt, or a yes/no on installing a program. Report in a few short lines at the end.

Rules: do not edit tracked files in the repo (only `.venv`, `projects/`, `config.json` change). Never print or store a
password or token. The installer is safe to run twice: it repairs and never deletes projects or config.

1. Run the one-command installer for this OS (it does steps Python, code, venv, requirements, AI engine, sign-in,
   doctor). Always set `PCB_NO_START=1` first: you start the server once yourself, in step 5. It detects Claude Code
   or Antigravity (`agy`) and, if neither is there, asks which one the person has an account for
   (`PCB_ENGINE=claude|agy` answers it; `PCB_YES=1` alone means Claude). Answer the other questions yes; the person
   finishes the sign-in in the browser.
   - Windows (PowerShell): `$env:PCB_NO_START='1'; powershell -NoProfile -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/ilaish5/pcb-advisor/main/install.ps1 | iex"`
   - macOS / Linux: `export PCB_NO_START=1; curl -fsSL https://raw.githubusercontent.com/ilaish5/pcb-advisor/main/install.sh | bash`
   - Already inside a clone (a `pcb.py` is here): run `./install.sh` or `install.bat` instead (still with `PCB_NO_START=1`).
   - A non-interactive shell cannot answer prompts: also set `PCB_YES=1`.
2. If the installer stopped, run the doctor from the install folder and fix every line that says `FIX` with the
   command printed under it, then run it again until it says Ready:
   - Windows: `.venv\Scripts\python pcb.py doctor` (add `--json` for machine-readable output)
   - macOS / Linux: `.venv/bin/python pcb.py doctor`
   Exit code 0 = ready, 1 = something blocking. `warn` lines are fine to report and leave (no git = no in-app
   Update; no network to jlcpcb.com = no stock checks; Altium is optional and Windows only).
3. A tool the installer just added may not be on PATH in this shell yet (winget, the Claude installer). Open a new
   shell or use the full path; pcb-advisor itself finds `claude` in `~/.local/bin` (`%USERPROFILE%\.local\bin`).
4. Sign-in. Claude: `claude auth login` (the person completes it in the browser), then `claude auth status`
   must exit 0. Antigravity: the person runs `agy` once and signs in with Google (no status command). The installer
   already sets `agent.provider`; to switch later: `pcb.py config agent.provider antigravity` (see docs/ENGINES.md).
5. Start the server, once (`./start.sh` or `.\start.bat`, in the background; the installer did not start it because of
   `PCB_NO_START=1`), check that http://localhost:8931 answers,
   and tell the person to open it. Tell them how to start it next time (double-click `start.bat` / `./start.sh`).
6. Windows with Altium Designer: ask the person to open Altium (and sign in if it asks), then run
   `.venv\Scripts\python pcb.py doctor --altium`. The Altium line must say "it runs the advisor's scripts"; a `warn`
   there names what blocks it (Altium closed, a message box open). A plain `doctor` never starts a script in Altium.
7. Optional — `altium-mcp` server (Windows): `install.ps1` (and `install.bat`, which wraps it) also checks for an
   `altium-mcp` checkout at `%USERPROFILE%\Documents\altium-mcp` (override with `PCB_ALTIUM_MCP_DIR`, skip with
   `PCB_NO_ALTIUM_MCP=1`). When it is absent (the installer says "altium-mcp was not found"), clone it into the default
   folder yourself and run the installer again (with `PCB_NO_START=1`; a second run only repairs):
   `git clone https://github.com/coffeenmusic/altium-mcp.git "$env:USERPROFILE\Documents\altium-mcp"`
   If the clone fails (no network, no git), report it as a warning and go on: altium-mcp is optional and never a failure.
   When present, the installer installs `altium-mcp`'s requirements into its own `.venv` inside that folder and registers
   it with Claude Code (`claude mcp add -s user altium -- <mcp>\.venv\Scripts\python.exe <mcp>\server\main.py`) only if
   the `claude` CLI is installed. If `altium` is already registered but points to another folder, the installer says so
   and prints the one command that re-registers it; it changes the Claude config only after the person's own yes at the prompt (`PCB_YES=1` does not count),
   so ask the person before you run that command. Any failure in this step prints a warning and continues; it never
   fails the `pcb-advisor` install.
8. Optional: offer `pcb.py seed` (a finished example project).

The installer saves a log of every run in `<install folder>/logs/install-*.log` (its path is printed when a step fails);
read it when a step fails. Nothing in it is uploaded.
