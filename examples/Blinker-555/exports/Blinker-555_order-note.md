# Order note: Blinker-555

Generated from the project files; every line below is read from a file or a record.

## Board
- Copper layers: 2
- Via mask (tenting), 13 vias, read from the solder mask Gerbers: top: 13 tented, 0 open; bottom: 13 tented, 0 open.
- Stack: 2 copper layers, no JLC stack code applies

## Requirements
- Power: 5 V from a 2-pin header, no regulator
- Board: 30x20 mm, 2 layers
- Circuit: NE555 SOIC-8 astable, about 2 Hz, red LED with a resistor
- Assembly: SMD parts of a size that can be soldered by hand, about 0805

## Findings (every item, by id and state)
- F-001 [closed] ERC: 4 violations on the schematic
- F-002 [closed] DRC Silk To Solder Mask: 46 violations: 46 cosmetic (printed, not cut) (Cosmetic only: silkscreen near solder mask or other silkscreen, which JLC trims when it prints)
- F-003 [closed] DRC Silk to Silk: 1 violation: 1 cosmetic (printed, not cut) (Cosmetic only: silkscreen near solder mask or other silkscreen, which JLC trims when it prints)
- F-004 [accepted] ERC: 4 violations on the schematic (The two 555 symbol pins sit on a 50 mil grid; the wires reach them, so nothing is disconnected)
- F-005 [open] C2 is 3.4 mm from U1 pin 8 VCC (NE555DR); limit 3 mm (datasheets ask for decoupling caps as close as possible to each supply pin; 3 mm is this tool's threshold)

## Accepted risks (parts whose pins stand on a decision, not a datasheet pin table)
- F-004 ERC: 4 violations on the schematic: The two 555 symbol pins sit on a 50 mil grid; the wires reach them, so nothing is disconnected
- D1 NCD0805R1 (D1): Pad 1 is the cathode in the LCSC library model of this part; the LED simply stays dark if it is reversed
- J1 HX PZ2.54-1x2P ZZ (J1): A plain 2 pin header has no polarity of its own: pin 1 carries +5V and pin 2 GND, as the schematic says

## Open DRC items
- 0 open (Altium design rule check, 0 rule(s) with violations, 0 violation(s) in all); by rule: none
