# How PCB Advisor works

A tour of the seven stages, the example boards, the limits and the structure of the code. To install it and make a first board, see the
[README](../README.md).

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

<img src="media/idea.png" alt="Idea page: requirements, a block diagram and the chat with the agent">

### 2. BOM

Real JLC parts with stock and price. Each part gets a symbol, a footprint and a 3D model, and you can look at all three before
anything is drawn.

<img src="media/bom.webp" alt="Recording of the BOM page: the details of the NE555, then its symbol, its footprint and its 3D model turning">

<sub>In the two example boards the 3D models are inside the Altium library only, so their 3D tab in the app is empty. For your own
board the model files are downloaded when the library is built.</sub>

**The agent reads each datasheet and shows its proof**. Every part has a pin plan: each pin, where it goes, and what the
datasheet asks to connect to it, next to the piece of the page it was read from. When every pin matches, the part is marked as
checked by the agent. A conflict or a doubt goes to you. This example board has a mistake on purpose: the capacitor on pin V3 is
missing.

<img src="media/pin-plan.png" alt="Pin plan of a CH340C: sixteen pins with their nets, and a missing capacitor on pin V3 with the paragraph of the datasheet that asks for it">

**Ask about anything on the screen.** Every window has a small chat bubble. The agent sees what you are looking at and answers in
your language. Here it explains why a pin is orange, and leaves the approval to the student.

<img src="media/chat.jpg" alt="The chat open beside the pin plan of an AMS1117: a question in Hebrew about an orange pin, and the agent's answer">

### 3. Schematic

The sheet is planned and checked in the browser. One click draws it in Altium.

<img src="media/schematic.png" alt="The same 3.3 V regulator schematic, planned in the browser and drawn in Altium">

### 4. Layout

The tool places the parts and routes the board in Altium, then runs Altium's own design rule check.

<img src="media/layout.webp" alt="Recording of the layout page: the routed Blinker-555, with its layers switched off and on">

### 5. Rules

JLC's design rules are imported for you. The calculators show the formula and the standard behind each number.

<img src="media/rules.webp" alt="Recording of the calculators: the trace width for 3 A and a voltage divider from 12 V">

### 6 and 7. Outputs and DFM

The Gerber, drill, BOM and pick-and-place files are compared with the board and packed
in one zip for JLC. When JLC's DFM report comes back, the tool sorts its findings and explains them.

<img src="media/outputs.png" alt="Outputs page: the files made for Regulator-3V3">

### Four layers too

A 55-part STM32 board with USB-C and an SD card, on four layers. This is Altium's 3D view after the tool placed the parts.

<p align="center"><img src="media/board-3d.jpg" width="620" alt="3D view of a four-layer STM32 board in Altium"></p>

## Two finished boards

Both come with the install. One of them opens on the first start.

| | [Blinker-555](../examples/Blinker-555) | [Regulator-3V3](../examples/Regulator-3V3) |
|---|---|---|
| What it is | NE555 blinking a red LED | AMS1117, 5 V to 3.3 V |
| Parts | 9 | 7 |
| Nets routed | 7 of 7 | 4 of 4 |
| Violations in Altium's design rule check | 0 | 0 |
| Schematic | [PDF](../examples/Blinker-555/altium/Outputs/Documentation/Blinker-555_Schematics.pdf) | [PDF](../examples/Regulator-3V3/altium/Outputs/Documentation/Regulator-3V3_Schematics.pdf) |

## Limits

- 2 or 4 copper layers. On 4 layers the inner ones are GND and power planes.
- No BGA, no pads closer than 0.4 mm on different nets, and no impedance or length-matching rules except for a USB pair. The
  tool says so before it routes.
- A dense board can leave nets open. The tool names them, and you finish them in Altium.
- Symbols made of several parts are drawn by hand.
- The tool never places an order.

What was measured, and how: [docs/SUBMISSION.md](SUBMISSION.md).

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
| [Project summary](SUBMISSION.md) | goal, results and limits |
| [Architecture](ARCHITECTURE.md) | how the parts fit together |
| [Four-layer boards](FOUR-LAYER.md) | stack-up, planes and routing |
| [Benchmark](BENCHMARK.md) | twelve real faults, replayed |
| [Testing](TESTING.md) | running the tests |
| [Engines](ENGINES.md), [Configuration](CONFIGURATION.md) | setup details |
