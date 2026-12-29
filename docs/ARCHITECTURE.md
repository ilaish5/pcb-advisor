# Architecture

PCB Advisor is a local web app. A browser UI talks to a Python server on your own machine. The server reads and drives
Altium Designer, queries JLC for parts, and calls an AI engine (Claude Code or Antigravity) that you signed in to.

One idea shapes everything: **the agent proposes, the code checks, the person approves.** The model never writes project
state and never reports the result of an action. The server does both.

## Components

```mermaid
flowchart LR
    UI["Browser UI<br/>ui/"] <-->|"HTTP on localhost"| SRV["Server<br/>scripts/serve.py<br/>the only writer"]
    SRV --> STATE[("projects/&lt;name&gt;/<br/>append-only logs")]
    SRV --> GW["Gateway<br/>scripts/gateway/"]
    GW --> ENG["Claude Code or<br/>Antigravity CLI"]
    PACK["Runtime pack<br/>runtime/ : rules + 12 skills"] --> ENG
    ENG -->|"runs skill scripts"| CHK["Checks and calculators<br/>scripts/checks/, calc.py"]
    ENG -->|"proposed actions"| SRV
    SRV --> CHK
    SRV --> JLC["JLC client<br/>scripts/jlc.py"]
    SRV --> BR["Altium bridge<br/>scripts/altium/bridge.py"]
    BR <-->|"DelphiScript"| ALT["Altium Designer"]
```

| part | rule it follows |
|---|---|
| Server | The only writer of project state. It executes an action and writes the result text itself, so the agent cannot claim a success that did not happen. |
| Project logs | `*-log.jsonl` files are append-only and are the truth. `bom.json` and the views are derived from them. |
| Gateway | The one door to an AI engine. The rest of the code does not know which engine is active. |
| Runtime pack | The agent's rules and skills. Copied to an "engine home" outside any git repo before each turn, so developer files never leak into the student's agent. |
| Altium bridge | Backs up the file, runs one script in Altium, reads the saved file back and checks it. |

## Where things are

| path | what |
|---|---|
| `pcb.py` | command line entry: `serve`, `doctor`, `new`, `report`, `config` ... |
| `ui/` | the web UI: plain HTML, CSS and JavaScript, no build step |
| `scripts/serve.py`, `store.py`, `model.py`, `project.py` | server, project state, derived model |
| `scripts/agent.py`, `scripts/gateway/` | agent turns, engine adapters, streaming, Stop and timeouts |
| `scripts/altium/` | file readers, schematic drawing, placement, routing, the bridge |
| `scripts/checks/`, `calc.py`, `rules.py` | design checks, calculators, design rules |
| `scripts/jlc.py`, `partlib*.py`, `pintable.py` | parts and stock, part models, pin tables from datasheets |
| `scripts/part_card.py`, `datasheet_reader.py`, `pdf_pages.py` | the pin plan: the agent reads a datasheet, the tool compares ([below](#reading-a-datasheet)) |
| `scripts/dfm.py`, `outjob.py`, `gerber_check.py`, `jlc_upload.py` | DFM report, outputs, Gerber checks, the JLC zip |
| `scripts/skills/` | the scripts the agent runs from a skill |
| `runtime/` | the agent's rules (`AGENTS.md`) and its 12 skills |
| `shared/reference/` | course material, application notes, JLC capabilities, standards index |
| `config/defaults.json` | every setting with its default ([CONFIGURATION.md](CONFIGURATION.md)) |
| `examples/` | two finished projects, idea to manufacturing files |

## Altium modules

| module | job |
|---|---|
| `scripts/altium/ole.py`, `schdoc.py`, `pcbdoc.py`, `prjpcb.py`, `rul.py` | read Altium files directly, without Altium |
| `scripts/altium/lib.py` | builds the schematic and footprint libraries |
| `scripts/altium/draw.py` | draws the schematic; spreads it over several sheets when one is too small |
| `scripts/altium/layout.py` | placement: decoupling capacitors, crystals, connectors at the edge, keep-outs |
| `scripts/altium/route.py`, `pair.py` | the router and the USB pair; `capability_check` refuses what it cannot do before it starts |
| `scripts/altium/netcurrent.py` | track width from the net's current (IPC-2221) |
| `scripts/altium/pourcheck.py` | copper pour: islands and pads that did not join |
| `scripts/altium/bridge.py` + `bridge/AdvisorBridge.pas` | run a step inside Altium and read its answer |

Four-layer boards are described in [FOUR-LAYER.md](FOUR-LAYER.md).

### Altium bridge: rules for the Altium-side script

- **Never rely on try/except for a call that may fail.** Altium's script debugger stops at an exception even inside a `try`
  block, and later scripts then fail too. `AdvisorBridge.pas` checks first (nil, count, object kind) and answers
  `ERR ...`. The few `try` blocks left are the ones no check can replace.
- **One request, one token.** Each request carries a token and the script names its start and end flags after it, so the
  late answer of an old run is never taken for the answer to a new one. The script deletes the request when it loads it,
  so a request runs at most once.
- **A paused script is released only on evidence.** An OK-only error box after our script failed to start counts. A box
  that asks a question (Yes/No, "Save changes?") is never pressed: the step stops and says which box is open.
- **Every step backs up first** to `.advisor-backup`. After the step the saved file is read back; if it is not as planned,
  the backup is restored.
- **Altium's own reports are read strictly.** A DRC or ERC report that is missing, cut or not understood counts as
  "unchecked", never as clean.

## One chat turn

1. The server syncs the runtime pack and sends the prompt, with the project's state, through the gateway.
2. The engine reads skills, runs their scripts and streams its answer. Progress shows live; Stop kills the process tree.
3. Actions in the answer are validated. Small ones are applied; a change that affects the circuit becomes a card that waits
   for approval; an invalid one is rejected and shown as rejected.
4. In the background, every citation in the answer is compared with the source file it names.

## Reading a datasheet

A part with a PDF datasheet is read in the background once its pins are wired (Settings, "Read datasheets", turns that off).

1. The tool picks the pages that matter (pin table, supply, application circuit) and draws them as pictures.
2. The engine looks at the pictures and writes down what the datasheet says: pin numbers and names, what to connect, the page
   and the place on it. It is never told what the schematic has, so it cannot lean towards it. Its only tool is reading files.
3. Plain code compares the answer with the schematic and cuts the proof pictures out of the PDF.
4. When a pin differs or is not found, a second, independent reading follows. Two readings that agree make a conflict.

| result | what happens |
|---|---|
| every pin is the same | the part is marked "Checked by the agent", apart from "Checked by you" |
| a conflict, a doubt, or a drawing with no pin numbers | it waits for the student, with the picture |
| a required part is not on the schematic | shown as missing; the agent proposes a fix only when asked, and a change waits for approval |

None of this stops another step: drawing, layout and outputs go on, with a warning. One button on the BOM page asks the agent to
propose a fix for everything that was found.

The student's own decision always stands above the agent's. The card names the pages that were read: a requirement on another
page is not covered. A distance to a pin is quoted from the datasheet, not measured. Changing the schematic compares again at no
cost; changing the datasheet file starts over. The manual check stays for every engine.

A datasheet is a file from the internet, so the engine that reads it may only open the page pictures. Claude Code has a switch for
that (`--tools Read`). For Antigravity there are four things: a reading never runs with `--dangerously-skip-permissions`; it runs with
rules of its own that refuse commands, file writes, web pages and MCP tools (`READING_SETTINGS`, for that run only); before the first
datasheet `scripts/reader_check.py` shows it a picture with random pin names, and asks it to run a command and write a file, which it must
be seen to refuse; and a reading is thrown away when `agy` reports that it did more than open the pages. The last one notices, it does
not prevent. It is what covers `agy`'s web search and files in the temp folder, for which `agy` has no rule that fits.

## Data on disk

| where | what | in git |
|---|---|---|
| `projects/<name>/` | the idea, BOM and netlist, chats, sources, exports, logs | no |
| `shared/datasheets/` | cached general documents | no |
| `config.json` | your settings, only what differs from the defaults | no |
| engine home | the generated runtime pack, in the OS app-data folder | no |

`PCB_ADVISOR_HOME` moves projects and settings elsewhere. Logs stay on the machine and nothing is uploaded.
