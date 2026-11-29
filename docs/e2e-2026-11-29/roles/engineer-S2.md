## Video highlights
- S2-33-c22-c24-card | The student found one 10 nF cap shared by two chips. The system had applied it without asking.
- S2-14-datasheet-file-only-not-read | Real STM32 quotes are marked "file only, not read" because of a page-number mismatch.
- S2-39-pin-check-steps | Eleven pin-check steps have green ticks, but no pin was checked.
- S2-46-idea-unverified-after-cap-swap | Swapping the IMU cap also marked the Memory requirement unverified.

# Engineer review, S2 (BOM and stock)

Scope: what the system proposed, claimed and showed on the BOM and Sources pages and in chat, and the project data behind it. Altium is not in scope.
Files: `projects/Final-E2E-4L-R2/bom.json`, `supply-log.jsonl`, `proposals.jsonl`, `turns-log.jsonl`, `chats/2026-11-29-0742.jsonl` (cited as chat:N, the line number),
`chats/2026-11-29-0742.cites.json`, `sources/*`. Where a cause is named, the product code is cited.

## Verdict
The system did most of what the student asked. It proposed every block of the confirmed idea and completed the refs and quantities.
It gave real MPNs and LCSC codes, all Basic or Preferred for the passives. It checked the MCU decoupling against the STM32F411 datasheet
and fetched 10 more datasheets. It answered the 47-vs-70 question honestly ("my estimate"). It said that no pinout was checked, and that 4 files could not be read.

Checked and correct:
- Every LCSC code matches its MPN. 25 of 25 lines are marked `"exact": true` in supply-log.jsonl, and the JLC descriptions in turns-log agree.
- Stock and price at the qty-10 break agree between bom.json, supply-log.jsonl and the page.
- The page total, $45.68 per board, equals the sum of `cost_per_board` in bom.json.
- 25 lines and 49 parts match the refs in bom.json.
- The extended fees are $27.63 = 9 Extended types x $3.07 (store.py:532,570). The tooltip states this.
- The 1-pc prices in chat:8 ($5.33, $11.57, $2.15) match the price_breaks in the 07:59 JLC results.
- MCU decoupling is correct against the datasheet. VCAP1 4.7 uF with ESR < 1 ohm (Table 16), 4.7 uF on one VDD pin (Fig. 17 note 2), and VDDA 1 uF // 10 nF (Fig. 43) are all quoted verbatim.
- 3 x VDD + VBAT is right for UFQFPN48.
- The IMU caps (0.1 uF + 2.2 uF X7R on VDD, 10 nF X7R on VDDIO) are quoted correctly from ICM-42688-P Table 10, and the final BOM has all three.
- The 18 pF HSE load caps follow from the 12 pF CL in the JLC description.
- The LED resistor is 680 ohm, from 1.3 V / 2 mA.
- The AMS1117 dropout is quoted as 1.1 V typ at 0.8 A, which matches the datasheet.
- The "Pins not checked" chips on the page are honest. Every line has `pins_status` not_checked or not_applicable.

## Findings
- [WRONG] A shared decoupling cap was auto-applied, and the chat misdescribed it. At 08:11 the agent changed the C22 role to
  "MCU VDDA HF decoupling and IMU VDDIO decoupling" and kept a single ref (proposals.jsonl p20261129081109063, "approved", "by": "auto"; chat:13
  "Applied without asking"). The stated reason was "C24 added to the existing 10nF line", but no C24 ref was added. Chat:14 said "I've proposed two more caps",
  but only one card (C23) was a proposal. One physical 10 nF cannot sit at both the STM32 VDDA pin and the IMU VDDIO pin. The agent admitted this when the
  student asked (chat:17, S2-33). The fix was correct in the end (C22 and C24, S2-35). However, a technically wrong BOM change went in without a gate, and its own reason did not describe it.
- [WRONG] An unsourced and wrong claim about the LSE crystal: the Y2 card reason says "Low 7 pF CL suits the STM32 LSE drive" (proposals.jsonl, Y2, `"sources": []`).
  The data in Sources says otherwise. The SC-32S sheet gives ESR 70 kohm max and C0 1.0 pF (sources/SC-32S32.768kHz20PPM7pF.pdf.txt).
  With CL 7 pF, gm_crit = 4 x 70k x (2 pi 32768)^2 x (8 pF)^2 = 0.76 uA/V, which is above the STM32F411's Gm_crit_max of 0.56 uA/V in the default
  low-power mode (STM32F411CEU6.pdf.txt, Table 38). It is below 1.50 uA/V in high-drive mode, so the crystal works only if the firmware sets LSE high drive. This is my calculation.
  The automatic check said "the crystal datasheet does not give ESR, C0" (proposals Y2 `not_determined`). That ran at 07:59, before the sheet was fetched (08:11),
  and it was never re-run once the data was there. Also, the attached sheet lists only the 12.5 pF standard CL, so it does not support the 7 pF value either.
- [WRONG] The cost share is wrong: chat:8 says "the IMU alone is about 45% of the chip cost". The table in the same message gives
  $26.75 / ($5.33 + 26.75 + 11.57 + 2.15 + 0.20 + 0.15) = 58%. At qty-10 prices the share is 60%, and of the whole board ($45.68) it is 59%. No base gives 45%.
- [WRONG] "Is anything missing" was answered as complete although the datasheets that would show it were not read: chat:14 says
  "the BOM covers every block in the idea". In the same message it says the BME280 file gave a read error. At that point decoupling had been checked only for the STM32 and the IMU.
  The BME280 has separate VDD and VDDIO pins (from my knowledge of its datasheet; not re-read, because the PDF does not open here). The BOM gives it one 100 nF (C1 role, bom.json).
  The AMS1117 output cap was proposed "to check against its datasheet" (proposals C16 reason) and was never checked. The datasheet asks for 22 uF tantalum, and the BOM has a
  22 uF X5R ceramic (C45783). Neither open check was reported. The student asked for decoupling "as the datasheets say" (S1), so the claim of completeness is not supported.
- [WRONG] The text-quality gate rated unreadable files "good": TYPE-C-31-M-12.pdf has 10 characters a page, and 20021121-00010C4LF.pdf has 42 a page. Both are
  `"state": "good", "score": 1.0` (sources/*.quality.txt). The extracted text is "ROHS B BA A" and a print stamp. Cause (verified): scripts/sources.py:280 marks a file
  "poor" only when `pages >= 3`, so a 1-2 page drawing always passes. As a side effect, verify_part reports "may be the datasheet of another part" for J1 and J3
  (bom.json library_entry), although both files come from the LCSC URL for the right part. The agent's chat (chat:14) was correct ("drawings only").
- [WRONG] The BME280 status names the wrong cause: bom.json U5 library_entry says "BME280.pdf is not in the library; run scripts/sources.py restore".
  The file is there (1.4 MB, S2-36). The PDF is AES-encrypted, and pypdf raises "cryptography>=3.1 is required" (tested read-only). `cryptography` is not in requirements.txt.
  Cause (verified): verify_part.py:48-49 treats every FileNotFoundError from `text_of` as a missing file. The suggested fix ("restore") would not help.
- [FRICTION] Verbatim quotes are shown as "file only, not read": all three STM32 cites in chat:10 are real text from the datasheet. The cite checker marked them
  `not_found` "on page 64/59/115" (cites.json). The agent used the printed page numbers. The quotes are at PDF pages 71/64/147 of the extracted text. The UI then
  shows a warning that suggests the agent did not read the file (S2-14; ui/js/core.js:164). A true citation looks like a hallucination. A page-offset tolerance, or a search of the whole file
  when the page misses, would fix it.
- [FRICTION] The pin-check steps show green ticks although nothing was checked: in "Worked: 45 steps", "Checking the part's pins against its datasheet" has a green
  tick for 11 parts (S2-39). Every result is `verify: "unchecked"` (bom.json library_entry). The tick means "the command ran". The table and the chat answer are honest, but the step log reads like a pass.
- [FRICTION] A cap swap marked an unrelated requirement unverified: after the C23 swap, the Memory requirement ("W25Q128 SPI flash; microSD ... separate from flash and IMU")
  became Unverified with "CL10A225KO8NNNC was replaced by CC0603KRX7R6BB225" (S2-46), and the Idea dot lost its green (S2-45). Cause (verified): scripts/idea_cites.py:131 matches any
  word of the line role ("IMU VDD bulk decoupling") in the requirement text, and the Memory row contains "IMU". A generic MLCC swap also cannot need a datasheet cite on a requirement.
- [FRICTION] Fetched datasheets are not linked to their BOM lines: J1, J2, J3, Y1 and Y2 have no `datasheet` field in bom.json, although their PDFs are in Sources
  and verify_part read them. Sources "Used for" is empty for them (S2-36). The row panel for these parts cannot open the datasheet, as it can for U4 (S2-41).
- [FRICTION] An unverifiable claim was given as fact: chat:20 says "every 0603 and 0805 result is Extended" and the proposal reason says "No Basic 2.2uF X7R part exists at JLC".
  The basis is two keyword searches (turns-log 08:18, "2.2uF X7R 0603" and "0805"), and the logged results are truncated. The picked part (C513691) cannot be seen in them.
  The stock and price of C513691 are confirmed by supply-log (08:19:58). The claim should be worded as "found none in my two searches".
- [COSMETIC] chat:8 says "19 lines, about 60 parts" and then corrects itself to 22 cards. At that point each card had one ref, so 22 parts, not "about 60".
- [COSMETIC] The last supply-log entry (C23, 08:19:58) has `"lcsc": ""` while `"code": "C513691"`.

Not a system error, noted for the record: the HSE margin is tight. The JLC description gives ESR 50 ohm and CL 12 pF. With C0 from 1 to 3 pF, gm_crit is 0.83 to 1.11 mA/V against the
F411's 1 mA/V. The system flagged Y1 gm_crit as "not determined" (proposals Y1), which is the honest answer, because its datasheet is a scan.
