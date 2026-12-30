# Project summary

B.Sc. final project, course 27525. An AI advisor for printed circuit boards that works with Altium Designer and the
manufacturer JLCPCB.

## The problem

A student building a first board loses most of the time on mistakes that a datasheet or the manufacturer's rules would have
caught: a wrong footprint, a part that is out of stock, a capacitor on the wrong pin, a connector facing inwards. A general
chat model can discuss these, but it states a wrong pin number as confidently as a right one.

## The approach

The AI helps, and the code decides:

- The agent refines the idea, proposes parts and explains what the checks found.
- A technical fact is computed by code, quoted from a source that is checked, or marked "unverified".
- A change that affects the circuit waits for the student's approval.
- When something cannot be checked it is reported as "not checked", never as "passed".

Technical accuracy comes first: doing nothing is better than acting on a guess. Ease of use, from install to manufacturing
files, comes second.

## What was built

| stage | what it does |
|---|---|
| Idea | requirements and a block diagram from a conversation |
| BOM | JLC parts with stock and price; symbol, footprint and 3D model per part; the agent reads each datasheet and compares the pins and the required connections, with a picture as proof |
| Schematic | planned in the browser, checked, then drawn in Altium |
| Layout | placement and routing in Altium, on 2 or 4 layers, followed by Altium's own DRC |
| Rules | JLC design rules for the board's layer count and copper, plus calculators (IPC-2221 and others) |
| Outputs | Gerber, drill, BOM and pick-and-place, compared with the board file and packed for JLC |
| DFM | reads the JLC DFM report and sorts its findings |

How the parts fit together: [ARCHITECTURE.md](ARCHITECTURE.md).

## Results

**Two finished boards** are in [`examples/`](../examples): idea, BOM, Altium files, DRC and the zip for JLC. Both were made
with the tool on Altium Designer, and placed, routed and checked again on 2026-12-30.

| board | parts | nets routed | violations in Altium's DRC |
|---|:-:|:-:|:-:|
| Blinker-555 | 9 | 7 of 7 | 0 |
| Regulator-3V3 | 7 | 4 of 4 | 0 |

**Microcontroller boards.**

| board | result |
|---|---|
| 60 parts, 2 layers, no Altium (`tests/test_stm32_board_offline.py`) | 45 of 45 nets, 0 violations, the same result on every run |
| 26 parts, 2 layers, live in Altium | 18 of 18 nets; 0 clearance, short or un-routed errors in Altium's DRC |
| 46 parts, 4 layers, live in Altium | 35 of 35 nets, GND and 3.3 V planes; the USB pair was routed but not coupled |
| 32 parts, 4 layers, 60 x 60 mm, live in Altium | 32 of 32 nets in 8 to 16 minutes; two other runs left 1 net open |
| the same board at 55 x 55 mm | too dense: 18 of 32 nets, and the tool named the nets that stayed open |

**Replay of twelve real faults** from an earlier board (wrong footprint, parts out of stock, a connector facing the board
centre and more), last run 2026-11-18:

| caught by | result |
|---|---|
| deterministic checks | 12 of 12, 7 of them at an earlier stage than in reality |
| the agent, Claude Code | 10 of 12 |
| the agent, Antigravity | 10 of 12 |

Full table, history and answer-quality scores: [BENCHMARK.md](BENCHMARK.md). The source board is private, so its input files
are not in the repo and the replay cannot be repeated from here.

**Automatic tests:** about 8,400, see [TESTING.md](TESTING.md).

## Known limits

- Boards of 2 or 4 copper layers only. On 4 layers the inner ones are planes and carry no signals.
- The router refuses BGA packages, pads closer than 0.4 mm on different nets, and impedance or length-matching rules other
  than the USB pair. A 3 x 3 BGA is not recognised as one.
- A dense board can leave nets open. They are listed, and routing by hand in Altium continues from there.
- A USB pair is routed, but 90 ohm is not guaranteed.
- Symbols made of several parts must be drawn by hand.
- Silkscreen that touches mask openings is reported, not fixed.
- The Altium steps need Windows. Ordering is always left to the person.

## Run it

Install and a 15-minute walk-through are in the [README](../README.md). A tour with pictures is in [TOUR.md](TOUR.md).
