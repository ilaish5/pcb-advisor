# Stream 3a - citations and datasheet quality (R6, B2, R8)

Base `6b3bc11`. Branch `claude/cloud-s3a-citations`. Commits: B2 `378ab2f`, R6 `b33997c`, R8 `ae68320` (+ pdftotext page-count follow-up).
Tests: `tests/test_s3a_citations.py` (B2, R6), `tests/test_s3a_text_quality.py` (R8). `git diff 6b3bc11 -- tests | grep '^-.*assert'` prints nothing.

## B2 - FIXED (`378ab2f`)
Reproduced: a quote on PDF page 3 cited as `p. 2` gave `not_found "the quote is not on page 2"` (base run of the new tests fails, see below).
**Rule (revised after the orchestrator's review; frozen ACCEPTANCE W16: a page cite is a source only when its quote is on that page).** When the quote is not on the cited page, the whole file is searched page by page (same `_norm`).
- Found elsewhere AND long (`_long_enough`: 20+ characters and 4+ words, 12+ CJK characters) -> `file_only` (never `ok`) with `found_page`, `cited_page`, reason "the quote is in the file on page 3, not on the cited page 2; the cited page was not confirmed". The false "quote not found" is gone; no tick is given.
- Found elsewhere but short/generic ("3.3 V") -> `file_only` ("too short ... it is on page 3, not on cited page 1").
- Cited page blank or past the end: a long quote found elsewhere gives the same `file_only` wording; quote nowhere -> `file_only` (a blank page may hold it).
- Nowhere in the readable text -> `not_found` (the only case that keeps it). Quote only across a page break -> `file_only`.
- Chip: class cite-file, mark ◦, label "file only · quote is on p. 3 of the file".
`test_r1_claims::test_w16_a_quote_from_another_page_is_not_found_on_this_one` differs from base by one assertion (not_found -> file_only with found_page == 2) plus one added not_found line for a quote nowhere in the file; the `p. 9` assert is the original.

## R6 - FIXED (`b33997c`)
New checker status `unreadable` (encrypted/broken PDF) instead of `not_found`. Status -> what the student sees (chip text / hover):

| checker status | chip text (page cite) | hover |
|---|---|---|
| ok | the cited place | the server's reason |
| file_only | "file only, not read"; when the quote is on another page "file only · quote is on p. N of the file" | "File only, claim not verified: reason" |
| not_found | "<place> · quote not found" | "Quote not found in file: reason" (quote not in the readable text of the file) |
| unreadable | "file could not be read" | "The file could not be read, so the quote was not checked: reason" |
| missing_file | "<place> · file not in Sources" | the reason |
| unknown status | "not checked" | "Not checked: ..." |
| no record / checking | "not checked" / "checking" | unchanged |
Only `not_found` says the quote is absent, and only when the file was read and searched.

## R8 - FIXED (third commit)
Cause: `quality()` counted only non-empty pages, so 1 cover + 19 empty = "1 page, 340 chars" = good. Now every page counts, a page is readable at 50+ non-space characters, and a document of 3+ pages with fewer than half its pages readable is `poor` ("only 1 of 20 pages have readable text"). Stored `.quality.txt` records from the old rule (no `"v"`) are recomputed.
Page count (revised): `pages = len(text.split("\f"))`, as the frozen oracle compares it. The fix is where the text is made: `text_of`'s pdftotext branch removes the one trailing page break pdftotext adds, so both extractors give pages-1 separators. Test: real 2- and 3-page hand-built PDFs (and one with a blank last page) read by pypdf and by the forced pdftotext fallback (pdftotext is installed here): same chunk count, `quality(text)["pages"] == len(text.split("\f"))`. Fails on the previous tip.
Real PDFs: `shared/datasheets` does not exist in this checkout and the vendor hosts are blocked by the proxy (curl 000), so `restore` had nothing to fetch. Rated with the real extractor (`sources.text_of`), before -> after (`reports/s3a-r8-before.txt`, `-after.txt`):

| file | before | after |
|---|---|---|
| shared/reference/course/ad20-essentials/ad20-essentials-exercises.pdf (287 p) | good | good |
| /mnt/skills/.../theme-showcase.pdf (10 p, outside repo) | good | good |
| libreoffice xpdfimport_err.pdf (1 p, 39 chars) | poor | poor |
| built: readable_8 (8 text pages) | good | good |
| built: readable_with_blanks (10 p, 2 blank) | good | good |
| built: half_scanned (6 p, 3 blank, exactly half) | good | good (edge: half is not "under half") |
| built: scan_cover_10_long (1 text, 9 blank) | good | **poor** |
| built: scan_cover_20 (1 text, 19 blank) | good | **poor** |
Built PDFs: libreoffice text pages + `pypdf.add_blank_page`. No readable file became poor.

## Proof: tests failing on base
Source reverted to `6b3bc11` (`git checkout 6b3bc11 -- <file>`), tests kept:
- B2/R6 (background.py + core.js reverted): FAILED test_b2_long_quote_on_another_page..., test_b2_cited_page_past_the_end..., test_b2_short_generic_quote..., test_b2_quote_nowhere..., test_r6_unreadable_file_is_its_own_status, test_r6_every_status_reaches_the_student...
- R8 (sources.py reverted): FAILED test_cover_page_plus_nineteen_empty_pages_is_poor, test_long_cover_plus_empty_pages_is_poor..., test_a_stored_record_from_the_old_rule_is_recomputed. The readable-stays-good tests pass on both.
The R6 chip test loads the whole `kit.js`+`core.js` in node and calls `chip()`.

## Browser (Chromium 1366x768), real project
Project built with the project's own functions (real PDFs, an RC4-encrypted PDF, an agent record checked by `background.verify_record`), served by `serve.py` on the base and on the fixed tree. Shots: `shots/R6-B2-before.png`, `shots/R6-B2-after.png`.
Before: all 4 of moved quote, nowhere, short and locked file read "quote not found". After (shot retaken on the final code): moved = "file only · quote is on p. 3 of the file ◦", nowhere = "quote not found", short = "file only, not read", locked = "file could not be read", missing = "file not in Sources".

## Suite
Full run (`-m "not windows and not altium"`, junit) on tip `f942a9b`+B2/R8 revisions (the commit before the last one-line fix): **5771 tests, 2 failures, 0 errors, 20 skipped.**
- `test_ruff_clean`: unused local `n` in my new test. Removed (last commit); `test_static_gates.py` and `test_s3a_text_quality.py` re-run green.
- `test_agent_retry::test_a_retry_never_draws_without_round_0_consent[hello, write the netlist-False]`: not mine (no file of mine is involved: agent retry). Passed when run alone, 3 times in a row (whole file, 23 passed each time); it failed only under the full-suite load. Not investigated further.
The full suite was not re-run after the one-line ruff fix.
Earlier full run (tip before the revisions): 5771 tests, 3 failures, all mine and fixed (ruff import; two old tests pinning behaviour B2/R6 change on purpose, edited with justification in their own commits).

## Not verified
- Hebrew text in a chip (direction/clipping) and 1024x700 were not checked; the new labels are English only.
- No real vendor datasheet was available (network blocked), so R8 was not run on a real multi-hundred-page datasheet beyond the AD20 exercises PDF.
- A `.txt` already stored from the old pdftotext path keeps its trailing page break: it counts one page more, which matches its chunk count (so the oracle agrees), but a 2-page drawing stored that way is rated as 3 pages. Not migrated.
- No live engine used.
