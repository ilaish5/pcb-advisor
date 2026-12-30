<div align="center">

# PCB Advisor

**From an idea to manufacturing files, inside Altium Designer.**

Describe a board in plain words. An AI agent plans it with you, picks parts that are in stock at JLCPCB,<br>
and draws, places and routes it in Altium. Code checks every step, and you approve.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Altium Designer](https://img.shields.io/badge/Altium_Designer-Windows-A5915F)
![License: MIT](https://img.shields.io/badge/License-MIT-2e7d55)

[<img src="docs/media/demo.webp" alt="PCB Advisor demo: idea, BOM, datasheet check, schematic, layout, rules and outputs">](docs/media/demo.mp4)

[**Install**](#install) · [**Make your first board**](#make-your-first-board) · [Video (80 seconds)](docs/media/demo.mp4) · [Full tour](docs/TOUR.md)

</div>

> **AI agent asked to install this?** Read [INSTALL-AGENT.md](INSTALL-AGENT.md) and follow it.

## Install

About 5 minutes. **You need** Windows 10 or 11 with Altium Designer, and an account at Claude (Pro, Max or Console) or Google.

**1.** Open the Start menu, type `PowerShell` and press Enter.

**2.** Paste this line and press Enter:

```
powershell -NoProfile -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/ilaish5/pcb-advisor/main/install.ps1 | iex"
```

**3.** Answer its questions. Enter means yes, and picks Claude as the AI engine; type `2` there if you have a Google account instead. It
installs only what is missing, and your browser opens so you can sign in.

**Done:** the app opens in your browser. The first time, it shows a finished example board, Blinker 555 or Regulator 3V3, so you can look
around right away. With no project at all, press **Create a project**. Claude Code may ask you to approve each command it runs: read it,
then approve.

**Next time**, open the `pcb-advisor` folder in your user folder and double-click `start.bat`. To update or repair, run the line again.

<details>
<summary><b>macOS or Linux</b></summary>

Everything works except the Altium steps. Run this in a terminal, and next time start with `./start.sh`:

```
curl -fsSL https://raw.githubusercontent.com/ilaish5/pcb-advisor/main/install.sh | bash
```

</details>

<details>
<summary><b>Let an AI agent install it</b></summary>

Start Claude Code (`claude`) or Antigravity (`agy`) in any folder and paste:

```text
Install and run pcb-advisor for me from https://github.com/ilaish5/pcb-advisor.
Follow INSTALL-AGENT.md in that repo step by step, run every command yourself and check its result.
- Ask me only for a browser sign-in, a Windows UAC prompt, or a yes/no before installing a program.
- Run the doctor until it says Ready, and fix every FIX line.
- I have Altium Designer: tell me when to open it, then run `pcb.py doctor --altium`.
- Never print or store a password or token. Do not edit tracked files in the repo.
- At the end, tell me in a few short lines what was installed, any warning left, and how to start it next time.
```

</details>

<details>
<summary><b>Install by hand</b></summary>

1. `git clone https://github.com/ilaish5/pcb-advisor.git`
2. Run `install.bat` (macOS / Linux: `./install.sh`).
3. Install and sign in to an AI engine: [docs/ENGINES.md](docs/ENGINES.md).

</details>

## Make your first board

About 15 minutes. Open Altium Designer first, and leave it open.

**1.** Click the project name at the top left, then **New project**. Give it a name in English letters.

**2.** Tell the chat what you want, in your own words, and send it. For example:

```text
A 30 x 20 mm board with an NE555 blinking a red LED twice a second,
5 V from a 2-pin header, SMD parts. You decide the rest.
```

<img src="docs/media/start.webp" alt="Recording: a new project is created and the board is described in the chat">

**3.** Go through the pages on the left, from top to bottom:

| page | what you do | what you get |
|---|---|---|
| **Idea** | read the draft, press **Save**, then **Confirm idea** | requirements and a block diagram |
| **BOM** | approve the parts, then press **Build library** | parts in stock at JLC, with symbols and footprints |
| **Schematic** | ask the agent to write it, then press **Draw in Altium** | a checked schematic in Altium |
| **Layout** | press **Place parts**, **Route board**, then **Check board** | a routed board |
| **Rules** | look at the comparison | your board against JLC's design rules |
| **Outputs** | press **Generate outputs in Altium**, then **Download for JLC (zip)** | the files for manufacturing |
| **DFM** | check the zip for free at jlcdfm.com and add the report | JLC's findings, sorted and explained |

**Lost?** The link beside the page title always names the next step. You can also ask the chat, in any language: *"What do I do now?"*

Altium may flash while it works. Every Altium step first saves a copy of your file.
The tool never places an order.

## If something goes wrong

| problem | do this |
|---|---|
| The install stopped | run the same line again; it continues and repairs |
| The page does not open | double-click `start.bat`, then open http://localhost:8931 |
| "Altium is not reachable" | open Altium, close any message box in it, and press **Check Altium again** |
| The agent does not answer | in the `pcb-advisor` folder, run `.venv\Scripts\python pcb.py probe` |
| Anything else | in the same folder, run `.venv\Scripts\python pcb.py doctor`. It lists what is wrong and how to fix it |

## Read more

- [Full tour](docs/TOUR.md): every stage with pictures, the example boards, the limits and the code
- [Project summary](docs/SUBMISSION.md): goal, results and what was measured
- [Engines](docs/ENGINES.md) and [configuration](docs/CONFIGURATION.md)
- For developers: [architecture](docs/ARCHITECTURE.md) and [tests](docs/TESTING.md); the code starts at `scripts/serve.py`

Projects and logs stay on your computer. What you write to the agent, and the project files it reads, go to the AI engine you chose.

## License

[MIT](LICENSE). The way the Altium bridge starts scripts and exchanges files is adapted from
[altium-mcp](https://github.com/coffeenmusic/altium-mcp) (MIT, Copyright (c) 2025 Siddharth Ahuja; licence in
`scripts/altium/bridge/LICENSE-altium-mcp`). Documents in `shared/reference/` belong to their publishers.
