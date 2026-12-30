<div align="center">

# PCB Advisor

**From an idea to manufacturing files, inside Altium Designer.**

Describe a board in plain words. An AI agent plans it with you, picks parts that are in stock at JLCPCB,<br>
and draws, places and routes it in Altium. Code checks every step, and you approve.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Altium Designer](https://img.shields.io/badge/Altium_Designer-Windows-A5915F)
![License: MIT](https://img.shields.io/badge/License-MIT-2e7d55)

[<img src="docs/media/demo.webp" alt="PCB Advisor demo: idea, BOM, datasheet check, schematic, layout, rules and outputs">](docs/media/demo.mp4)

[**Watch the video** (80 seconds)](docs/media/demo.mp4) · [**Install**](#install-about-5-minutes) · [How it works](#how-it-works) · [Your first board](#your-first-board-about-15-minutes) · [Example boards](#two-finished-boards) · [Project summary](docs/SUBMISSION.md)

</div>

> **AI agent asked to install this?** Read [INSTALL-AGENT.md](INSTALL-AGENT.md) and follow it.

## Why

A first board usually fails on details: a wrong footprint, a part that is out of stock, a capacitor on the wrong pin. A chat
model can talk about them, but it states a wrong pin number as confidently as a right one.

PCB Advisor splits the work:

| The agent | The code | You |
|---|---|---|
| asks, suggests and explains | calculates, checks and drives Altium | approve changes to the circuit, and place the order |

Anything that cannot be checked is marked **unverified**. It is never shown as passed.

## How it works

Seven stages, from the first sentence to the check at the manufacturer. The clips are recordings of the app with the two example
boards that come with it, made on a computer without Altium. That is why the app says "Altium is not reachable" in them.

### 1. Idea

Describe the board in the chat. The agent writes the requirements, marks what it assumed and draws a block diagram.

<img src="docs/media/idea.png" alt="Idea page: requirements, a block diagram and the chat with the agent">

### 2. BOM

Real JLC parts with stock and price. Each part gets a symbol, a footprint and a 3D model, and you can look at all three before
anything is drawn.

<img src="docs/media/bom.webp" alt="Recording of the BOM page: the details of the NE555, then its symbol, its footprint and its 3D model turning">

<sub>In the two example boards the 3D models are inside the Altium library only, so their 3D tab in the app is empty. For your own
board the model files are downloaded when the library is built.</sub>

**The agent reads each datasheet and shows its proof**. Every part has a pin plan: each pin, where it goes, and what the
datasheet asks to connect to it, next to the piece of the page it was read from. When every pin matches, the part is marked as
checked by the agent. A conflict or a doubt goes to you. This example board has a mistake on purpose: the capacitor on pin V3 is
missing.

<img src="docs/media/pin-plan.png" alt="Pin plan of a CH340C: sixteen pins with their nets, and a missing capacitor on pin V3 with the paragraph of the datasheet that asks for it">

**Ask about anything on the screen.** Every window has a small chat bubble. The agent sees what you are looking at and answers in
your language. Here it explains why a pin is orange, and leaves the approval to the student.

<img src="docs/media/chat.jpg" alt="The chat open beside the pin plan of an AMS1117: a question in Hebrew about an orange pin, and the agent's answer">

### 3. Schematic

The sheet is planned and checked in the browser. One click draws it in Altium.

<img src="docs/media/schematic.png" alt="The same 3.3 V regulator schematic, planned in the browser and drawn in Altium">

### 4. Layout

The tool places the parts and routes the board in Altium, then runs Altium's own design rule check.

<img src="docs/media/layout.webp" alt="Recording of the layout page: the routed Blinker-555, with its layers switched off and on">

### 5. Rules

JLC's design rules are imported for you. The calculators show the formula and the standard behind each number.

<img src="docs/media/rules.webp" alt="Recording of the calculators: the trace width for 3 A and a voltage divider from 12 V">

### 6 and 7. Outputs and DFM

The Gerber, drill, BOM and pick-and-place files are compared with the board and packed
in one zip for JLC. When JLC's DFM report comes back, the tool sorts its findings and explains them.

<img src="docs/media/outputs.png" alt="Outputs page: the files made for Regulator-3V3">

### Four layers too

A 55-part STM32 board with USB-C and an SD card, on four layers. This is Altium's 3D view after the tool placed the parts.

<p align="center"><img src="docs/media/board-3d.jpg" width="620" alt="3D view of a four-layer STM32 board in Altium"></p>

## Two finished boards

Both come with the install. One of them opens on the first start.

| | [Blinker-555](examples/Blinker-555) | [Regulator-3V3](examples/Regulator-3V3) |
|---|---|---|
| What it is | NE555 blinking a red LED | AMS1117, 5 V to 3.3 V |
| Parts | 9 | 7 |
| Nets routed | 7 of 7 | 4 of 4 |
| Violations in Altium's design rule check | 0 | 0 |
| Schematic | [PDF](examples/Blinker-555/altium/Outputs/Documentation/Blinker-555_Schematics.pdf) | [PDF](examples/Regulator-3V3/altium/Outputs/Documentation/Regulator-3V3_Schematics.pdf) |

## Install (about 5 minutes)

**You need**

- Windows 10 or 11 with Altium Designer (tested on AD26), opened and signed in once. On macOS and Linux, or without Altium,
  everything except the Altium steps works.
- An account for one AI engine: Claude (Pro, Max or Console) or Google (for Antigravity).

**Step 1. Run one line**

**Windows**: open PowerShell from the Start menu, paste this and press Enter.

```
powershell -NoProfile -ExecutionPolicy Bypass -c "irm https://raw.githubusercontent.com/ilaish5/pcb-advisor/main/install.ps1 | iex"
```

**macOS / Linux**: the same, in a terminal.

```
curl -fsSL https://raw.githubusercontent.com/ilaish5/pcb-advisor/main/install.sh | bash
```

**Step 2. Answer its questions.** The installer adds what is missing (Python, git, an AI engine), asks before each program, and lets
you sign in to the engine in your browser. It needs no administrator rights.

**Step 3. Look around.** The setup is checked and the app opens at http://localhost:8931. The first time, the app opens one of the two finished example boards, Blinker 555 or Regulator 3V3. For a board of your own, press
**New project** in the project menu; with no project at all, the start screen shows **Create a project**. In its default mode Claude Code
may ask you to approve each command it runs: read it, then approve.

**Next time**, double-click `start.bat` (macOS / Linux: `./start.sh`). To repair or update, run the line from step 1 again.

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

## Your first board (about 15 minutes)

1. Press **New project** and describe a small board: *"A 30 x 20 mm board with an NE555 blinking a red LED twice a second, 5 V
   from a 2-pin header, SMD parts. You decide the rest."*
2. **Idea:** read the draft, save it and confirm it.
3. **BOM:** approve the part cards.
4. **Schematic:** ask for the Altium project and the schematic, then press **Draw in Altium**.
5. **Layout:** press **Place parts**, then **Route board**.
6. **Outputs:** press **Generate outputs in Altium**, then export the Gerber zip for JLC.
7. **DFM:** upload the zip to the free check at jlcdfm.com and give the report back to the tool.

Every Altium step first saves a copy of the file in `.advisor-backup`. Manufacturing files are held back while a part's pins are
unverified, until you check them or accept the risk.

## Limits

- 2 or 4 copper layers. On 4 layers the inner ones are GND and power planes.
- No BGA, no pads closer than 0.4 mm on different nets, and no impedance or length-matching rules except for a USB pair. The
  tool says so before it routes.
- A dense board can leave nets open. The tool names them, and you finish them in Altium.
- Symbols made of several parts are drawn by hand.
- The tool never places an order.

What was measured, and how: [docs/SUBMISSION.md](docs/SUBMISSION.md).

## Under the hood

```mermaid
flowchart LR
    You(["You"]) <--> UI["Browser UI"]
    UI <--> S["Local server<br/>the only writer"]
    S <--> AI["AI engine<br/>Claude Code or Antigravity"]
    S --> C["Checks and<br/>calculators"]
    S <--> J["JLC<br/>parts and stock"]
    S <--> A["Altium Designer"]
    S --> F[("Project files<br/>on your machine")]
```

| folder | what is in it |
|---|---|
| `scripts/` | server, checks, router, Altium bridge and JLC client (start at `scripts/serve.py`) |
| `ui/` | the web interface |
| `runtime/` | the agent's rules and its 12 skills |
| `examples/` | the two finished boards |
| `shared/` | reference material the agent cites |
| `config/`, `templates/` | default settings and the empty project |
| `tests/` | about 8,400 automatic tests |
| `docs/` | the documents below |

| document | read it for |
|---|---|
| [Project summary](docs/SUBMISSION.md) | goal, results and limits |
| [Architecture](docs/ARCHITECTURE.md) | how the parts fit together |
| [Four-layer boards](docs/FOUR-LAYER.md) | stack-up, planes and routing |
| [Benchmark](docs/BENCHMARK.md) | twelve real faults, replayed |
| [Testing](docs/TESTING.md) | running the tests |
| [Engines](docs/ENGINES.md), [Configuration](docs/CONFIGURATION.md) | setup details |

## Help

| problem | do this |
|---|---|
| Something is not working | `.venv\Scripts\python pcb.py doctor` lists what is missing and how to fix it |
| The agent does not answer | `.venv\Scripts\python pcb.py probe` tests the AI engine |
| You want to report a problem | Settings > **Save diagnostic report** makes a zip in `logs/` |

On macOS and Linux use `.venv/bin/python`. Projects and logs stay on your machine; the app uploads nothing by itself. The text you send to the agent, and the project files it reads, go to the AI
engine you chose.

## License

[MIT](LICENSE). The way the Altium bridge starts scripts and exchanges files is adapted from
[altium-mcp](https://github.com/coffeenmusic/altium-mcp) (MIT, Copyright (c) 2025 Siddharth Ahuja; licence in
`scripts/altium/bridge/LICENSE-altium-mcp`). Documents in `shared/reference/` belong to their publishers.
