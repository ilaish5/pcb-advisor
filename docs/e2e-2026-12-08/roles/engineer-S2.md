## Video highlights
- S2-09-26-parts-proposed | 8 cards hold 1 part each although their roles name 2-11; all 26 pre-ticked
- S2-19-agent-no-source-explained | Agent invents the meaning of "No source"; the code means something else
- S2-41-answer-whats-wrong | "Nothing is wrong with the parts" while the IMU and BME280 each miss a 100 nF cap
- S2-56-answer-cap-calc-lse-drive | Good: crystal cap and LSE gm_crit math, checked against the datasheet, adds a firmware requirement

# Engineer review - S2 (BOM + stock + datasheets), project Final-E2E-4L-R3

Scope: what the system proposed, claimed and stored in the BOM stage. Sources I used: bom.json, proposals.jsonl, bom-log.jsonl,
supply-log.jsonl, chats/2026-12-08-0018.jsonl, turns-log.jsonl, sources/*.txt and *.quality.txt, screenshots S2-09/21/22/49/70.
I did not look at other runs. Stock and Basic/Extended match supply-log (live `jlc.py`, `exact: true`). I did not check them independently.

## Verified correct
- All 26 MPN↔LCSC pairs come from live lookups (`exact: true`). Every datasheet URL I saw in bom.json/supply-log carries the same C-number. Spot checks
  (C60420 F411CEU6 UFQFPN48, C6186 AMS1117-3.3 SOT-223, C97521 W25Q128JVSIQ, C7519 USBLC6-2SC6, C165948 TYPE-C-31-M-12, C91145 TF-01A,
  C92489 BME280, C1548 15 pF, C1569 4.7 pF, C25104 330R, C1525 100 nF) match MPN, package and value.
- Final counts: 26 lines, 43 parts, which is the sum of the refs. C7-C17 is Qty 11. All lines are now grouped correctly (fixes C35, after one extra turn).
- Cost $23.46: the cost_per_board values in bom.json add up to 23.464. "$23.46 never changed" (C56) is correct: the swaps changed
  less than $0.001.
- Extended fees: 9 Extended types × $3.07 = $27.63 (scripts/store.py:574-580). C5 "Preferred" adds no fee in the code (I did not check JLC's policy). Before the R7
  swap the code gives 10 × 3.07 = $30.70. The "$39.70" in student.md/C56 is probably a misread of the small font in S2-22 (39.70 is not
  a multiple of 3.07). Unverified.
- "25 of 25 lines" (C41) is correct: U1 already had its stock answer before the batch (S2-21: U1 shows "Extended fee", the rest "Not checked").
- Citations are correct: C18 4.7 µF = Table 16 VCAP1 (STM32F411CEU6.pdf.txt:3264-3267). Y2 ESR 70 kΩ, C0 1.0 pF, std CL 12.5 pF
  (SC-32S32.768kHz.pdf.txt:30-35). LSE Gm_crit_max 0.56/1.50 µA/V (STM32F411CEU6.pdf.txt:4183-4188). I recomputed
  gm_crit = 4·70k·(2π·32768)²·(8.35 pF)² = 0.83 µA/V, which is correct. The "LSE drive" requirement is professionally right.
- Final crystal caps are reasonable (equal to AN2867 with about 5 pF total stray): 15 pF → CL 12.5 pF, 4.7 pF → 7.35 pF. But the basis is overstated:
  ST's "10 pF ... combined pin and board capacitance" (STM32F411CEU6.pdf.txt:4157-4159) sits in the HSE paragraph, and the LSE paragraph
  (txt:4164-4173) gives no stray figure. "On each crystal pin" is the system's own wording, yet the C5/C6 card cites it as ST's (bom-log.jsonl:44).
- Honest refusals (good): the J2 card-detect pin and J3 pin 1 are reported "unknown". A web PDF for "Y1" that was really a 5032/20 pF crystal was
  removed. J1 CC1/CC2 on A5/B5 is labelled "from no datasheet".
- "No Basic green LED": the one candidate I checked holds. The agent's `jlc.py part 19-217/GHC-YR1S2/3T` (C72043) returned stock 0
  (turns-log.jsonl:8,11). I did not inspect the other search results.
- LED: 330 Ω at Vf 2.0 V gives about 3.9 mA. KT-0603R Vf is 1.8-2.4 V (KT-0603R.pdf.txt:87), which is fine. I did not check D1's Vf.

## Findings
- [WRONG] "Decoupling as the datasheets recommend" (student, S1) is not met, and "What is wrong in the BOM?" answered "nothing is wrong
  with the parts" (S2-41, chat line 19). Evidence: (a) LSM6DSO needs C1 and C2 = 100 nF on Vdd and Vdd_IO (LSM6DSOTR.pdf.txt:1360). The BOM has
  only C15. (b) BME280: "recommended value for C1, C2 is 100 nF" (VDD, VDDIO; BME280.pdf.txt:2345). The BOM has only C16. (c) F411
  Fig. 17 note 2: "The 4.7 µF ceramic capacitor must be connected to one of the VDD pin" (STM32F411CEU6.pdf.txt:2958). The BOM has no
  4.7 µF on VDD. C18 4.7 µF is VCAP1, and C2 22 µF sits at the LDO output on the same rail, but the system never said it covers this. (d) The C7 role says
  "U1 VDD x4 (C7-C10)", but UFQFPN48 has 3 VDD pins (24, 36, 48; txt:2336, 2474, 2611), so one 100 nF is extra. Two caps are certainly
  missing (U4 and U5 second 100 nF). The 4.7 µF on VDD is arguable, but it was never addressed. All four datasheets were stored and readable ("good"), and the agent searched them in the same turns. Generic cause:
  runtime/skills/parts-and-stock/SKILL.md:46 says "usual per-IC decoupling" but has no step to count supply pins (VDD/VDDIO/VDDA) from
  the stored datasheet. No script checks decoupling per supply pin at the BOM stage. The "what is wrong" answer only ran
  partlib.py status (chat line 19 tools).
- [WRONG] The AMS1117 output cap was never checked against its datasheet, and the "(assumed)" mark was silently dropped. The first C2 card said "value
  (assumed) until the datasheet is checked" (proposals.jsonl:13). The resent card (proposals.jsonl:30) is "22uF, Basic, 25V X5R" with
  no caveat. The datasheet says "22 µF solid tantalum on the output will ensure stability for all operating conditions"
  (AMS1117-3.3.pdf.txt:426-430). The BOM has an X5R MLCC (C45783, low ESR; I estimate about 10 µF effective at 3.3 V). No warning was given. Dropout is 1.1-1.3 V
  (txt:303-307). Against USB VBUS min 4.75 V (USB 2.0 spec, not in Sources) that leaves about 0.15-0.35 V of headroom (my estimate). That was never mentioned either. Both go against runtime/AGENTS.md rule 5
  and parts-and-stock/SKILL.md:44 ("values from the regulator's datasheet, else marked (assumed)").
- [WRONG] The agent invented the meaning of the "No source" tag (S2-19, chat line 13): "your project has no datasheet in Sources
  yet ... so nothing has checked those parts' pins". In the code the tag means the card's reason gives figures without a listed source
  (ui/js/kit.js:231-234, `SPEC_CLAIM` with no `sources`; tip "gives figures here but listed no datasheet page"). This explains why
  U1/U3/U4/U5 had no datasheet and still no tag. Cause: runtime/AGENTS.md does not define the UI tags, so the agent guessed. That goes against AGENTS.md:73
  ("No source and no script result: write unknown").
- [WRONG] The first proposal was short by 17 parts. 8 cards held 1 ref while their roles named 2-11 (C3/C4, C5/C6, C7-C17, R1/R2, R3/R4,
  R5/R6, R7/R8, SW1/SW2), and all were offered pre-ticked: "Approve selected (26)" (S2-09, C35). The server warned on only 2 in the
  chat (C3, C5; chat line 10 `warned`). The page put a yellow "Check qty" under 4 cards (C35; ui/js/chat.js:197-199, kit.js:238), so at least
  4 of the 8 got no flag at all. No card was blocked or unticked. The agent's own follow-up first said 7, then 8. The system fixed this one turn later.
  Likely generic cause (not traced): scripts/role_refs.py:180 returns None when the count forms disagree ("VDD x4 (C7-C10) ... (C17)").
  role_refs.py:14 + :96 judge only R/C/L/FB lines, so SW1 "RESET (SW1) and BOOT0 (SW2)" is never judged. The W7 refusal
  (role_refs.py:112) stopped no card.
- [WRONG] The crystal reasoning was wrong or unstable across three turns before it got right. The first cards were 18 pF/10 pF "(assumed)" (bom-log.jsonl:43-44)
  for crystals the system itself had chosen at CL 12 pF/7 pF (about 14 and 10 pF load). The Y2 reason said "Low 7 pF load suits a
  low-drive LSE" (proposals.jsonl:11), but its own later calculation shows Y2 needs high-drive (0.83 > 0.56 µA/V). At 00:52 it said "C3-C6
  can stay" and, in the same answer, that with ST's 10 pF "Y1 would need much smaller caps" (S2-46). At 00:54 it read 10 pF per pin
  (C = 2·CL − 10) without saying it had changed its reading (chat lines 21, 24). The end values are fine. The path misled the student (C47).
- [WRONG] An unfinished HSE drive check disappears. The agent said "Y1 drive check: I couldn't finish it" (S2-57). There is no ledger item,
  finding, BOM status or idea row for it (grep: idea.json only has the LSE row, idea.json:139). The final page has no "Needs you" (S2-70).
  F411 HSE Gm_crit_max is 1 mA/V (STM32F411CEU6.pdf.txt:4138). With assumed values (my estimate, not from Sources: ESR 60-80 Ω,
  C0 about 3 pF, CL 12.5 pF at 25 MHz), gm_crit comes out at about 1-1.9 mA/V. So the check matters, and the system dropped it. Also, Y1's CL "12 pF" comes only from the
  JLC listing (the datasheet is an image, X322525MOB4SI.pdf.quality.txt state "none"). The chat said so, but the BOM value shows it as fact.
- [FRICTION] It took two extra rounds to reach a usable BOM. Passives came without an LCSC number ("ask me for parts again", chat line 10), although S1 said "JLC
  assembly" (C38). C18/C19 were "confirmed" (00:52) but kept "(assumed)" until the student asked again (C54).
- [FRICTION] C1 and C20 are two lines with the same LCSC C15850 (10 µF 0805). The system's own skill says this can leave a line unselected
  at JLC (runtime/skills/manufacturer-and-dfm/SKILL.md:97). It could be merged into one line with 2 refs. Check this at S8.
- [COSMETIC] "Approved: 15 BOM lines" after 26 proposals were approved (S2-21/22, chat line 14 "Approved 26 proposals"). The chip probably counts
  only the last card group (ui/js/chat.js:232-234). This is likely, not traced.
- [COSMETIC] The C19 citation changed from "Figure 42" (chat line 21) to "Figure 43" (line 27). Fig. 43 (VREF+ connected to VDDA) is
  the right one for UFQFPN48 (txt:343-344). The chip then shows "file only, not read" (S2-70) although the text was read.
- [COSMETIC] The approved R7 card wrote `"lcsc": ""` (bom-log.jsonl:42) although its reason names C25104. The restock filled it in later.

## Counts
WRONG 6 · FRICTION 2 · COSMETIC 3 · BLOCKER 0.
- Still standing in the final BOM (4): missing sensor decoupling / "nothing wrong", AMS1117 output cap, "No source" explanation, dropped HSE check.
- Self-corrected within S2 (2): first-proposal quantities, crystal reasoning path.
