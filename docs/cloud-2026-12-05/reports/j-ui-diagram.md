# J1 batch: block diagram editor (`ui/diagram.js`, 137 rows)

Captures read: `led-chaser-idea-default-1366/1024` (diagram with toolbar at the top, "83%", "Fit"), `Empty-Board-idea-default-1366` (empty diagram). The rows are almost all tool tooltips and aria labels of a drawing editor (Select, Hand, Text, Sticky note, Block, Connector, Frame, Undo, Redo, zoom, colours, line styles). They are one or two plain words with a key letter, clear in their place; each passes T1-T6. G-numbers = `GLOSSARY.md`. No acceptance metric reads any diagram tooltip (searched `tests/acceptance/` for "Domain", "Sticky", "template": no match).

## Failed texts

| id | text | criterion | reason | proposed wording | metric reads it? |
|---|---|---|---|---|---|
| diagram-a87b / diagram-a87b-2 / diagram-a87b-3 | "Domain Frame" (tooltip of a frame) and the palette group "Domains" (diagram-3b5b) | T1 | "Domain" is an unexplained term; the toolbar calls the same object "Frame (F)" (diagram-e181) and the palette lists colour categories (Power, MCU, Sensors, RF / Comms, Drive / IO, UI / Indicators). | "Group frame" / palette group "Block types" | no |
| diagram-cd1f | "Core System Domain" (title of the sample frame) | T1 | Same unexplained word in the sample content. | "Core system" | no |

Failed rows: 4. Passed: 133 of 137.

## Failure texts (empty state and anything shown when something is missing)

| id | text | T1 | T2 | reason |
|---|---|---|---|---|
| diagram-bf84 + diagram-2684 | "Double-click to add a block" / "or press B. Connect blocks by dragging from their edge." (empty diagram) | pass | pass | names the gesture and the key |
| diagram-b42b | No colour | pass | pass | |
| diagram-175f / diagram-175f-2 | "Start from template" | pass | pass | button on the empty state |

No toast or error text exists in `diagram.js` (the rows are labels, hints and tooltips).

Not verified: what "Start from template" puts into the diagram (the sample rows diagram-f3c1 "Power Supply 3.3 V LDO Regulator", diagram-bd62 "Microcontroller STM32F401 (MCU)", diagram-aaf6 "Sensors / IO I2C Sensor Hub" are sample content that would not match a project like the 555 + CD4017 running light; I did not press the button to see whether it asks before replacing a diagram); touch/keyboard use of the editor; the diagram at 1024 beyond the toolbar (it fits in `led-chaser-idea-default-1024`).
