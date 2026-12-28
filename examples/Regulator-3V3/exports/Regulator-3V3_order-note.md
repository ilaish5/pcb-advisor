# Order note: Regulator-3V3

Generated from the project files; every line below is read from a file or a record.

## Board
- Copper layers: 2
- Via mask (tenting), 4 vias, read from the solder mask Gerbers: top: 4 tented, 0 open; bottom: 4 tented, 0 open.
- Stack: 2 copper layers, no JLC stack code applies

## Requirements
- Board: 30x20 mm, 2 layers (assumed)

## Findings (every item, by id and state)
- F-001 [accepted] DRC Silk To Solder Mask: 44 violations: 44 cosmetic (printed, not cut) (Cosmetic only: silkscreen near solder mask or other silkscreen, which JLC trims when it prints)

## Accepted risks (parts whose pins stand on a decision, not a datasheet pin table)
- F-001 DRC Silk To Solder Mask: 44 violations: 44 cosmetic (printed, not cut): Cosmetic only: silkscreen near solder mask or other silkscreen, which JLC trims when it prints
- U1 AMS1117-3.3 (U1): accepted on 2026-12-24, no reason recorded
- J1 WJ500V-5.08-2P (J1): accepted on 2026-12-24, no reason recorded
- J2 A2541WV-2P (J2): accepted on 2026-12-24, no reason recorded
- D1 LTST-C191GKT (D1): accepted on 2026-12-24, no reason recorded

## Open DRC items
- 0 open (Altium design rule check, 0 rule(s) with violations, 0 violation(s) in all; 1 accepted rule(s) not counted); by rule: none
- accepted, not counted above: Silk To Solder Mask (44 violation(s))
