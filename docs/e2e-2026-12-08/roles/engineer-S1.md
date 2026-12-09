## Video highlights
- S1-25-correction-done-diagram-error | Chat claims the diagram changed; the red tag shows the edit failed.
- S1-34-idea-confirmed | Rows the student confirmed one by one still read "(assumed)".
- S1-16-proposals-questions | One free-text message gave 12 requirements covering every requested item.

# Engineer review: S1 (Idea + requirements), fresh E2E 8/12, main 672d203

Scope: the system's work only (chat turns, Idea page, project data in `pcb-home-1206/projects/Final-E2E-4L-R3`).
Evidence read: student.md, student-confusions.md (C1-C21), screens S1-16/17/20/21/24/25/34/35, `chats/2026-12-08-0018.jsonl`,
`turns-log.jsonl`, `usage-log.jsonl`, `idea.json`, `idea-versions.json`, `idea-diagram-history.json`, `project.json`, `bom.json`
(empty, correct for S1).

## Verdict
The system did what the student asked. All 17 requested items are in the confirmed requirements (version 2, `idea.json`), the
SPI correction (microSD alone on SPI2, flash + IMU on SPI1) went into the requirement and the description, the board is 50 x 50 mm
(`idea.json:634-638`), and the 4 copper layers are synced to `project.json:12`. The technical claims I checked are correct.
Three things are wrong: (1) the chat claimed a diagram change that was refused, so the confirmed diagram does not show the
SPI split; (2) the confirmed requirement text still says "assumed" after the student confirmed those rows; (3) the description
the agent wrote shows "Accepted" before the student accepted anything.

## Findings

- [WRONG] **The chat says the diagram was updated, but the edit was refused. The confirmed diagram does not show the SPI1/SPI2 split.**
  Evidence: turn 3 (`chats/2026-12-08-0018.jsonl:6`) says "The diagram and the description now say this too", and the same message
  ends with "(Not applied: idea.diagram.edit: shape f_board not found)" (S1-25). The confirmed version 2 still has three identical
  "SPI" connectors, MCU→flash, MCU→IMU and MCU→SD (`idea.json:511-558`). The frame title still says "~50 x 50 mm" (`idea.json:599`).
  `idea-diagram-history.json` holds only the turn-1 snapshot, so no op of the turn-3 batch was applied. Nothing tells the student that
  the diagram and the requirements disagree. Confirm idea saved them together (C14: the student "ignored it").
  Why it matters: the student signed off on a block diagram that does not match the SPI architecture they asked for, and the system
  told them it did. That is a false claim, the owner's top priority.
  Generic cause:
  (a) The model sent an `update_shape` or `delete_shape` op for `f_board`, which is a frame. Both ops look only in `shapes`
  (`scripts/store.py:3243-3245`, `3318`), although `update_frame` exists (`store.py:3489`). The verb aliasing at
  `store.py:3114-3118` does not map a frame id to the frame op.
  (b) The batch is all or nothing (`store.py:3089-3091`). One bad op on the frame dropped the whole batch, including any connector
  relabels (the exact ops are not logged).
  (c) The truth layer corrects "is updated" claims only through `stale_correction` (`scripts/turn_truth.py:195-208`), which fires on
  `idea_stale` marks. Those marks compare words against the BOM. A refused `idea.diagram.edit` together with a reply that says the
  diagram was updated gets no "(Correction: ...)" line.
  Fix direction: resolve an id that names a frame to the frame op, or apply the valid ops and refuse only the bad one; correct the reply
  when `refused` holds `idea.diagram.edit` and the reply claims a diagram change.

- [WRONG] **Confirmed requirements keep "assumed" in their text.**
  Evidence: the student clicked Confirm on each guessed row (`usage-log.jsonl:24-29`). After that, `idea.json` still has
  "USB data ... (data used for USB device / DFU, assumed)" (`:23`), "Regulator ... at least 300 mA output (assumed), with its input
  and output caps" (`:32`), "I2C ... (4.7k, assumed)" (`:58`) and "UI 2 LEDs (power and status, assumed), RESET ..." (`:76`), all with
  `status: confirmed, assumed: false` (S1-34, C20). Power input and Assembly, where the marker was a bare trailing "(assumed)", were
  cleaned.
  Why it matters: the signed-off spec contradicts itself. The BOM and schematic agents read this text and may treat 300 mA or 4.7k as
  open guesses again, and a reader cannot tell what the student decided.
  Generic cause: `store.clear_assumed` removes only a bare "(assumed)" at the very end of the text (`_ASSUMED_TAIL_RX`,
  `scripts/store.py:2524, 2532`). A marker in the middle, or one inside other words such as "(4.7k, assumed)", stays. Meanwhile
  `is_assumed` / `_ASSUMED_RX` (`store.py:2515-2521`) treat "assumed" anywhere as an assumption, and `propose_idea` sets the flag from
  the same broad regex (`store.py:2671`). The UI comment at `ui/js/views/idea.js:290` ("The server drops the field and the mark on edit
  or confirm") holds only for the bare trailing form.

- [WRONG] **The agent's description is labeled "Accepted" from the first turn, though the student never accepted it.**
  Evidence: S1-16 (right after the agent's first reply) shows the description tagged "Accepted". The student had not clicked anything
  on the Idea page yet (`usage-log.jsonl:11-12`).
  Why it matters: the status says the student accepted a text they had not read. That text already held content they never asked
  for (see the next item).
  Generic cause: `store.set_idea_goal` writes an agent description straight to `goal_status="confirmed"` (`scripts/store.py:2595`),
  so it never goes through the proposed/Accept gate. The page then calls `draftMark(..., I.goal_by === 'agent')`
  (`ui/js/views/idea.js:331`), which renders "Accepted" (`idea.js:286-287`).

- [FRICTION] **The agent added an unrequested "USB DFU fallback" to the description and to Programming, without marking it as a guess.**
  Evidence: the first reply says "so the SWD header is optional" and writes "(USB DFU as a fallback)" into the description. The student
  explicitly asked for the SWD header (C12). After the student answered "ST-Link (SWD)", the confirmed description and the Programming
  row still say "USB DFU via BOOT0 as fallback" (`idea.json:2, 67`). The Programming row was confirmed by the agent's own turn-2
  rewrite (`ts` 00:20:56, before any student click on it). The fact is correct and sourced (system table `mcu-bootloaders.json`, ST
  AN2606: STM32F411 USB DFU = yes), and it adds no hardware, hence FRICTION.
  Generic cause: a re-proposal with `replace` is treated as "the student's own change" and lands `confirmed` with the agent's whole
  wording (`scripts/store.py:2672-2673`), including parts the student did not ask for.

- [FRICTION] **The student sees an internal error string.**
  Evidence: "idea.diagram.edit: shape f_board not found" appears three times in one message: a red chip, "(Not applied: ...)" and
  "Did not run: editing the diagram (shape f_board not found)" (S1-25, C14).
  Cause: `turn_truth.not_applied_text` passes the raw refusal through (`scripts/turn_truth.py:383-386`), and so does
  `scripts/turn_effects.py:188`. Plain words would do: "The diagram was not changed; it still shows one SPI link per device."

- [FRICTION] **The chat's next step contradicts the page, and one claim about the board size is wrong.**
  Evidence: the chat says "press Save on the Idea page, then Confirm idea" in two turns (`chats/...jsonl:4, 6`). The page says
  "Confirm idea (it saves the draft too)" (C11, C18). `store.confirm_idea` does save the draft itself (`scripts/store.py:2841-2852`).
  Turn 3 says "I can't fill the size fields myself. The tool reads the size from this requirement when you press Save. If the fields
  are still empty after that, type 50 and 50". In fact, while turn 3 was still running (S1-24, "Reading the project files · 32 s"),
  the fields already showed 50 x 50 "from the idea text", with no Save.
  Cause: `runtime/AGENTS.md:40` tells the agent to send the student to "press Save on the Idea page first".
  `turn_truth.py:260` (`fix_constraint`) hardcodes the same "press Save" wording. The size fields follow the confirmed Board row live
  (`scripts/model.py:321` → `store.board_from_text`), and the agent is not told this.

- [FRICTION] **One small edit took 35 s and 550k input tokens because the agent read the product's source code.**
  Evidence: `turns-log.jsonl:3` shows turn 3 running Grep and Read on `C:/Users/Public/Documents/Altium/pcb-advisor/scripts/store.py`
  and `altium/bridge.py`. One Grep across the whole repo returned `docs/cloud-2026-12-0x/...` and `docs/bench-runs/...` (other runs'
  data). The turn cost $0.30 and 8 engine turns, for "set the board size + move microSD to SPI2".
  Why it matters: it is slow and costly, and the chat engine can read the repo and other runs' data from a student's project chat.
  That is an isolation gap.
  Cause: the idea skill and runtime do not tell the agent how the board size is set (read from the Board requirement,
  `store.board_from_text`), and there is no agent action for it, so the model reverse-engineered the code. Engine read access is not
  limited to the engine and project folders (I did not locate the settings that grant it).

- [COSMETIC] **The guesses counter does not count the guessed constraint.**
  Evidence: "6 values are the agent's guesses", while 7 rows needed Confirm. The 7th is the mounting-hole constraint, whose 3.5 mm
  inset the agent called its guess in the chat (C17). Cause: `ui/js/views/idea.js:266` counts only `ideaItems()`, not constraints.

## Checked and correct (no finding)
- STM32F411CEU6 = UFQFPN48 ("U" suffix). W25Q128 = 128 Mbit = 16 MB.
- USB-C sink with 5.1k Rd on CC1 and CC2, and a 500 mA default draw for a USB 2.0 sink, are correct.
- The ESD on D+/D- next to the connector is what the student asked.
- The USB DFU claim is sourced (above).
- A 300 mA LDO is an adequate first guess for an F411 plus flash, IMU, BME280, microSD and 2 LEDs, and it was marked as a guess.
- Mounting holes: M3 = 3.2 mm, 3.5 mm inset, one per corner. USB-C is on the left edge, as the student answered. Both are stored as
  constraints (`idea.json:607-632`).
- The 2→4 layer change on the Idea page reached `project.json:12` ("layers": 4).
- After turn 1 the Board size fields were empty (C9) because the Board row was still an agent proposal. Only confirmed rows count as
  "the idea text" (`store.py:2872-2881`), which is by design. The size filled once the turn-2 Board row ("about 50 x 50 mm") landed
  confirmed: `layout._tied_to_board` accepts "about" (`scripts/altium/layout.py:158`), and S1-24 shows it filled. I could not see from
  the screenshots whether the fields were still empty when the student wrote "the size fields are still empty" after turn 2.
- "Set" with the same 50 x 50 was a no-op ("Board size unchanged", `usage-log.jsonl:23`). The code does this on purpose
  (`store.py:2829-2830`), so C15/C21 are wording issues for the designer.

## Not mine / unverified
- The decoupling list (each VDD, VDDA, VCAP1 for the F411) looks right from memory but was not checked against the datasheet. VBAT is
  not mentioned; it can wait for the schematic stage.
- C4 (the New project dialog kept "2 layers"): the dialog uses a native `<select>` (`ui/js/core.js:421`), and the usage log has no
  select event for it. Most likely a Chrome-automation click on an OS-drawn dropdown. Unverified, so I make no finding. The designer
  covers the UI side.
- C1, C2, C5-C8, C10, C13, C16, C19: UI/UX, for the designer.
