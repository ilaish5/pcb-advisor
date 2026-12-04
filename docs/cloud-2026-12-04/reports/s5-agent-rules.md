# S5 agent rules (B6, B7, B8, B16)

Lines added to the pack: 11 (AGENTS.md 2 bullets, parts-and-stock 4, idea-and-requirements 5 incl. wraps). No existing rule changed.

- B6 FIXED (computed share). `compare_prices.py` now returns per supplier `lines` with `qty, unit_price, line_cost, share_pct`.
  Test: `tests/test_skills.py::test_compare_prices_gives_a_share_per_line_that_adds_up_to_the_total` (line costs sum to
  `cost_per_board`, shares = line/total). Before the change `lines` did not exist (KeyError). AGENTS.md: numbers come only from script
  output/CURRENT STATE; no "covers every block"/"none exists" without listing what was checked; parts-and-stock: a substitute states its reason.
  Pack check: `test_the_fields_the_agent_pack_tells_it_to_quote_exist_in_the_script_output`.
- B7 WRITTEN (rule): idea skill (one requirement naming every IC) and parts-and-stock (per-IC decoupling before "complete").
- B8 NOT DONE (facts). No boot condition written to `mcu-bootloaders.json`. The cited source (ST datasheet/AN2606) is not in the repo
  and www.st.com is refused by the session proxy (HTTP 403), so no page could be read. `scripts/boot_straps.py` cites only
  "ST datasheet boot-mode table" with no page; not trusted. Instead a rule: boot-pin levels only with a cited boot-table page, else "unknown".
- B16 WRITTEN (rule): AGENTS.md "Cards": name cards only from the pending proposals; never "reject any older card".

## Engine (claude CLI on PATH): 2 turns of 6
Replayed B6 + B16 together (one prompt: IMU share, "anything missing", BME280 unreadable, old IMU card), CURRENT STATE hand-written with `share_pct`.
Old AGENTS.md: "58.6%", "No" to missing (then qualified), "You don't need to do anything with [the old card]. The server already replaced it".
New AGENTS.md: "about 58.6%", `missing: []` "doesn't mean the design is complete", lists what it did not see.
Both were already good on this prompt: the original failures (45%, "reject the older card") were NOT reproduced, so the before/after
shows no proof the rules help. Not run in the real engine home (no project, no pack sync), B7/B8 not replayed.

## Not verified
- B8 boot facts (all families, F4 BOOT1/PB2 included): not checked, listed as unknown. Families in the json untouched.
- Rules are written, not proven on the real engine. Full suite not run; only tests/test_skills.py, test_skills_lint.py, test_runtime_pack.py (green).
- `node --check` not run (no JS touched).

## Addendum (orchestrator request)
1. B6 test on base code: with `compare_prices.py` reverted to `56080f2` and the test file kept, both new tests fail:
   `KeyError: 'lines'` (`test_compare_prices_gives_a_share_per_line_that_adds_up_to_the_total`,
   `test_the_fields_the_agent_pack_tells_it_to_quote_exist_in_the_script_output`). Restored; passes again. `git diff 56080f2 -- tests | grep '^-.*assert'` prints nothing.
2. Engine turns used: 4 of 6. Added B7 replay (old vs new idea skill, student asks "decoupling as the datasheets say, for every part").
   Old and new both returned one requirement naming STM32F411, BME280 (VDD and VDDIO), LSM6DS3, W25Q128 and the AMS1117 caps. The first-turn
   failure was not reproduced, so the B7 rule is **written, not tested on an engine** (no proof it changes anything). B6/B16: see above, same status.
   B8 stays unchanged: nothing in the json.
