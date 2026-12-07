# Orchestrator verification notes

- **A4 in Altium (verified by the orchestrator, 01:13):** `list_open_documents` shows `win-a1-timer\Main.SchDoc` and `02 Button, LED and buzzer.SchDoc` open in Altium. A screenshot of Main.SchDoc (shots/win-A4-altium-Main.png) shows drawn sections "[advisor] A - USB-C input" (J1 TYPE-C-31-M-12, R1 5.1k on CC1 only), "B - 3.3 V regulator | pins not checked against a datasheet: U2" (AMS1117-3.3, C1 10uF, C2 22uF), "C - Microcontroller | pins not checked against a datasheet: U1" (STM32G0B1CBT6, C3 100nF). So "Yes, draw it" draws in Altium, on the automatic retry after the first refusal.
- **Engineering, seen on the sheet:** CC2 has no 5.1k pull-down (the A2-a finding). A USB-C sink needs Rd on both CC lines, otherwise some chargers give no 5 V. NRST and BOOT0 are open. U1 has a single 100nF across three supply pins (VBAT, VREF+, VDD).

- **C7, verified by the orchestrator (01:39):** a 3D capture of the copied Final-E2E-4L.PcbDoc after Place (replace) is in shots/win-C7-altium-board.png.
  - J1 (USB-C) is on the left edge, with the port facing out.
  - J2 (TF slot) is on the right edge, with the opening facing out.
  - J3 (2x5 header) is inside the board, near the bottom edge, about 2 mm in. Its pins are drawn lying toward the bottom edge.
  - Y1 is at the top, about 9 mm from U1. Place also warned "Y1 is 8.9 mm from U1 pin 5 PH0-OSC_IN". That is engineering-weak: the crystal should sit within a few mm of the OSC pins.
- **A9 vs H24:** in the Hebrew run the first netlist was refused: "U1: pin name VBAT is not a pin of library symbol STM32C071KBT6", "J1: pin name EH is not a pin of library symbol KH-TYPE-C-16P". So the agent's first netlist did not take its pins from the built symbol. The server's guard caught it, and a draft was drawn on the retry.
