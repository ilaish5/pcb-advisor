# S3 fixes (checklist section 3) - Windows/Altium, 2026-12-07
Branch windows/altium-check-1206, nothing committed or pushed. Lock C:\Users\Public\altium.lock was created and deleted.

## Per task
1. StackLayerProps removal: DONE.
   - scripts/altium/bridge/AdvisorBridge.pas: procedure deleted (-32 lines), its 4 commented-out call lines deleted, header comment (line 17-18) now lists only SaveRetry and LibFootprintsBatch. CRLF kept.
   - tests/test_delphiscript_lint.py: the KNOWN_VIOLATIONS entry and the EXCEPT_BUDGET entry "StackLayerProps": 7 removed (-8 lines).
   - tests/test_mcp_port_review.py:146 and tests/test_w27_stack_write.py: they used `procedure StackLayerProps(` as the end marker of the slice; changed to `procedure PcbStack(` (the next routine).
   - Proof it compiles/runs: the bridge staged the new script by itself (stage dir AdvisorBridge-8c5dcd99fcad, 0 occurrences of StackLayerProps; the old stage AdvisorBridge-fb4ee4ffbc7e has 6) and ran PROJECT, DOCSTATE, REVERT and STACKDIEL against the scratch copy with no error.
2. A4 wiring: DONE (minimal).
   - scripts/altium/bridge.py, end of _write_stack_values (+6 lines): after the file write reads back clean, call stack_altium_check(prj, pcb). A BridgeError -> StackNotVerified("... Altium could not be asked to confirm it"), any difference -> StackNotVerified("Altium does not read the <code> stack-up ..."). Docstring of stack_altium_check updated (no more "not run by ensure_stack"). The probe runs only after a write; an already-right file still sends nothing to Altium.
   - tests/test_w27_stack_write.py: the `altium` fixture now answers STACKDIEL with good lines (GOOD_ALTIUM); the expected command list gained "PROJECT","STACKDIEL"; two new tests (Altium reads something else -> StackNotVerified, the file stays right; Altium does not answer -> StackNotVerified).
   - Judgement call for the owner: a failed or different Altium read now blocks like any StackNotVerified (the callers already handle it). If you prefer it only as a warning, it is one `if` in bridge.py.
3. Row 2 proof: DONE (screenshot not possible, see below). Row-2 result verbatim:
```
ensure_stack -> False
diffs: []
stack_altium_check -> []
DIALOG_LOG []
```
   Scratch: C:\Users\ilaish\pcb-home-1206\scratch\fix (Fix.PcbDoc = fresh-4layer.PcbDoc, Fix.PrjPcb minimal), script ..\fix.py, run with PCB_ADVISOR_DEV=1 (needed only because REVERT is a write command outside the server). I ran it twice with a fresh copy each time: once before the wiring, once after (the second run includes the wired probe inside ensure_stack). Both identical.
   - mcp get_altium_windows: {"success": true, "windows": []} (no Altium dialog or panel).
   - mcp get_screenshot (current and document) refused: "Altium is not in front, a window of dsregcmd.exe lies over the area". That window is not Altium's and not ours; I did not touch it. So the "no error window" proof is DIALOG_LOG [] plus the empty window list, not a picture.
4. Tests: DONE. Only these were run (never the full suite).
   - `PCB_ADVISOR_ALTIUM=1 .venv\Scripts\python -m pytest -q -m "windows or altium" -p no:cacheprovider`
```
....                                                                     [100%]
```
   - tests/test_delphiscript_lint.py tests/test_w27_stack_write.py tests/test_mcp_port_review.py tests/test_four_layer.py (grep: only test_w27 and test_four_layer call/patch ensure_stack; nothing else uses set_stack/StackNotVerified):
```
........................................................................ [ 90%]
........                                                                 [100%]
```
5. B8: DONE (checked against the real source). See below.
6. A8b: DONE (text below).

## Noticed, not mine
git status now also shows ~23 deleted files under docs/cloud-2026-12-05/shots/win-*.png (and the earlier AD rows A1,A2,A3,A10). I did not touch them. Also an untracked ".txt" in the repo root (was there at start).

## B8
Source: ST AN2606 Rev 71 (https://www.st.com/resource/en/application_note/an2606-stm32-microcontroller-system-memory-boot-mode-stmicroelectronics.pdf, fetched, text via pdftotext; www.st.com is reachable from here). I did not open RM0090/RM0383; AN2606 itself holds the boot pattern.
Rule checked: runtime/skills/idea-and-requirements/references/mcu-bootloaders.json (FINDINGS B8: "DFU claim omits the F4 boot condition BOOT1/PB2 = 0"), and runtime/skills/idea-and-requirements/SKILL.md lines 47 and 87 plus references/question-bank.md:12.
- AN2606 Table 2: "Pattern 1: Boot0(pin) = 1 and Boot1(pin) = 0"; "Pattern 2: Boot0(pin) = 1 and nBoot1(bit) = 1".
- F103: Table 3 "STM32F10xxx Low/Medium/High-density: USART1 ... USART (V2.2)" and section 21.1 "The STM32F10xxx bootloader is activated by applying Pattern 1". json: `"usb_dfu_rom": "no", "rom_interfaces": ["USART1"]` = MATCHES. But its alternatives text "USART1 boot (BOOT0 high)" is incomplete: Pattern 1 also needs BOOT1 = 0. Same in question-bank.md:12 "a way to pull BOOT0 high at power-up".
- F105/F107: Table 3 "STM32F105xx/107xx: USART1/USART2 (remapped), CAN2 (remapped), DFU (USB device)"; Pattern 1. json yes + USART1, USB DFU = MATCHES (json omits CAN; fine). AN2606 22.3.3 adds: on date code lower than 937 the bootloader fails when PA10/PD6/PB5/PA11/PA12 are low or floating, and not at all on 64-pin parts of that date code.
- F411: Table 3 "STM32F411xx: USART1/USART2, DFU (USB device FS), SPI1/SPI2/SPI3, I2C1/I2C2/I2C3"; "The STM32F411xx bootloader is activated by applying Pattern 1". json yes, USART1 USART2 I2C SPI USB DFU = MATCHES on interfaces. The boot condition BOOT0=1 and BOOT1=0 is what the json does not say (B8 confirmed).
- F072: Table 3 "STM32F071xx/072xx: USART1/USART2, DFU (USB device FS), I2C1" (and section 6108: Pattern 2 = BOOT0 pin 1 and nBoot1 bit 1, i.e. no BOOT1 pin). json yes, USART I2C CAN USB DFU: DFU/USART/I2C match; CAN is NOT in AN2606's F072 row (json lists "CAN"): a small error, not checked further for the bootloader version table.
- G0B1: Table 3 "STM32G0B1xx/0C1xx: USART1/2/3, I2C1/I2C2, SPI1/SPI2, DFU (USB device FS), FDCAN"; Pattern 11. json yes, USART I2C SPI USB DFU = MATCHES.
- L4 USB line: Pattern 16 or 6 or 7 depending on the part (L412/L422, L43x/44x, L45x/46x = 16; L47x/48x = 7; L496/4A6 = 6). DFU presence for each L4 variant not re-verified row by row.
Verdict: the usb_dfu_rom yes/no facts for the 5 STM32 rows I opened all match AN2606 Rev 71. The gaps: (a) no boot-pin condition anywhere in the json, and F4 (F40x/F41x/F411) needs BOOT0=1 AND BOOT1(PB2)=0 (Pattern 1), F103's alternatives line and question-bank.md:12 say only "BOOT0 high"; (b) F072 "CAN" is not in AN2606's row for F071/072. Not "clearly wrong" in what it states for DFU, so runtime/skills was NOT edited. Suggested fix (not applied): in mcu-bootloaders.json add a `boot_condition` field per STM32 row ("BOOT0=1 and BOOT1=0 (AN2606 Table 2, Pattern 1)" for F103/F105/F107/F411 and all F4; "BOOT0=1 and nBOOT1 bit=1 (Pattern 2)" for F072; "Pattern 11" for G0B1) with the page of AN2606 Rev 71 (F10xxx p.120, F411 p.190, F072 section 6108 area), change F103 alternative to "USART1 boot (BOOT0 high, BOOT1/PB2 low)", drop "CAN" from the F072 row, and change question-bank.md:12 to "pull BOOT0 high (and BOOT1 low on parts that have the pin) at power-up". The SKILL.md rule at line 47/87 (boot-pin levels only with a cited boot-table page) is consistent with AN2606.

## A8b (USB pair coupled routing through the ESD part)
Facts: the agent's router is a two-layer grid router; on the frozen board the D+/D- pair is routed as two single nets through the ESD part with coupled=false and a length difference of 6.6 mm (checklist section 3). It is a router limitation, not a small fix. 6.6 mm of skew is about 40-45 ps of delay at FR-4 speeds (roughly 6.5 ps/mm), which is under 1% of a Full-Speed bit (83 ns) and far inside what a USB 1.1 Full-Speed (12 Mbit/s) link tolerates; it would matter only for High-Speed (480 Mbit/s, 2 ns bit) where the budget is tens of ps and 90 ohm differential impedance matters. Recommendation: if the MCU's USB is Full-Speed only (STM32 F1/F4 on-chip FS PHY, G0, L4, ESP32-S2/S3: yes, all FS) do NOT route it by hand: record it as an accepted limitation in the project notes and keep stubs short; route the pair by hand in Altium only if a High-Speed PHY is used, or if the owner wants the board to look right for grading (then: drag both tracks to equal length, keep 90 ohm spacing for the stack-up, ESD part right at the connector). The facts about speed grade of this specific board's MCU were not checked here.

## Summary (10 lines)
1. StackLayerProps deleted from AdvisorBridge.pas (procedure, 4 commented calls, header comment) and both lint exclusions removed.
2. Two other tests used it as a slice marker; changed to PcbStack.
3. A4: ensure_stack now runs stack_altium_check after writing; difference or no answer -> StackNotVerified (+6 lines bridge.py, 2 new tests, fixture updated).
4. Live: bridge staged the new script (no StackLayerProps in the staged copy) and ran; row 2 returns [] and DIALOG_LOG [] on the scratch copy, twice.
5. No Altium dialog (get_altium_windows empty); screenshot refused because a dsregcmd.exe window covered Altium (not touched).
6. Tests: windows/altium marker 4 passed; lint + w27 + mcp_port + four_layer all passed. No full suite.
7. B8: AN2606 Rev 71 matches the json's DFU yes/no for F103, F105/107, F411, F072, G0B1; gaps: no boot-pin condition (F4 needs BOOT0=1, BOOT1=0), F103 text omits BOOT1, F072 "CAN" not in AN2606. runtime/skills not edited; fix described.
8. A8b: 6.6 mm skew is negligible for Full-Speed; hand-route only for High-Speed; recommend accept and note.
9. Unrelated: ~23 docs/cloud-2026-12-05/shots/win-*.png show as deleted in git status (not by me).
10. Lock deleted, no processes stopped, nothing committed.
