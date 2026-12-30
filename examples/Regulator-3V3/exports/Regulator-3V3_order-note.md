# Order note: Regulator-3V3

Generated from the project files; every line below is read from a file or a record.

## Board
- Copper layers: 2
- Via mask (tenting), 3 vias, read from the solder mask Gerbers: top: 3 tented, 0 open; bottom: 3 tented, 0 open.
- Stack: 2 copper layers, no JLC stack code applies

## Requirements
- Board: 30x20 mm, 2 layers (assumed)
- Max output current: 300 mA (0.5 W in the regulator, about 46 °C above the room)

## Findings (every item, by id and state)
- F-001 [closed] DRC Silk To Solder Mask: 44 violations: 44 cosmetic (printed, not cut) (Cosmetic only: silkscreen near solder mask or other silkscreen, which JLC trims when it prints)

## Accepted risks (parts whose pins stand on a decision, not a datasheet pin table)
- J1 WJ500V-5.08-2P (J1): I know this pinout (a standard pinout)
- J2 A2541WV-2P (J2): I know this pinout (a standard pinout)
- C2 CA45-A010K226T (C2): I know this pinout (a standard pinout)

## Open DRC items
- 0 open (Altium design rule check, 0 rule(s) with violations, 0 violation(s) in all); by rule: none
