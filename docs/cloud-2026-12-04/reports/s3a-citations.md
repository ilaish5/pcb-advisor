# Stream 3a - citations and datasheet quality (R6, B2, R8)

Base `6b3bc11`. Branch `claude/cloud-s3a-citations`. Commits: B2 `378ab2f`, R6 `b33997c`, R8 `ae68320` (+ pdftotext page-count follow-up).
Tests: `tests/test_s3a_citations.py` (B2, R6), `tests/test_s3a_text_quality.py` (R8). `git diff 6b3bc11 -- tests | grep '^-.*assert'` prints nothing.

## B2 - FIXED (`378ab2f`)
Reproduced: a quote on PDF page 3 cited as `p. 2` gave `not_found "the quote is not on page 2"` (base run of the new tests fails, see below).
**Rule.** When the quote is not on the cited page, the whole file is searched, page by page, with the same normalisation as today (`sources._norm`).
- Found elsewhere AND long (`_long_enough`: 20+ characters and 4+ words, 12+ CJK characters; the existing rule) -> `ok`, `found_page`, `cited_page`, reason "quote found on page 3 of the file, cited as 2". If it is on several pages, all are listed.
- Found elsewhere but short/generic ("3.3 V") -> `file_only` ("too short ... it is on page 3, not on cited page 1"). Not a confirmation.
- Nowhere in the readable text -> `not_found` (the only case that keeps it).
- Cited page blank or past the end: a long quote found elsewhere is `ok` with both pages; otherwise `file_only` as before (a blank page may hold the quote, so no verdict).
- Quote only across a page break -> `file_only` (page not confirmed).
Chip text for a moved quote: "p. 3 in file, cited p. 2" with a tick. (That chip label is in `core.js`, which is in the R6 commit.)

## R6 - FIXED (`b33997c`)
New checker status `unreadable` (encrypted/broken PDF) instead of `not_found`. Status -> what the student sees (chip text / hover):

| checker status | chip text (page cite) | hover |
|---|---|---|
| ok | cited place, or "p. N in file, cited p. M" when moved | the server's reason |
| file_only | "file only, not read" | "File only, claim not verified: reason" |
| not_found | "<place> · quote not found" | "Quote not found in file: reason" (quote not in the readable text of the file) |
| unreadable | "file could not be read" | "The file could not be read, so the quote was not checked: reason" |
| missing_file | "<place> · file not in Sources" | the reason |
| unknown status | "not checked" | "Not checked: ..." |
| no record / checking | "not checked" / "checking" | unchanged |
Only `not_found` says the quote is absent, and only when the file was read and searched.

## R8 - FIXED (third commit)
Cause: `quality()` counted only non-empty pages, so 1 cover + 19 empty = "1 page, 340 chars" = good. Now every page counts, a page is readable at 50+ non-space characters, and a document of 3+ pages with fewer than half its pages readable is `poor` ("only 1 of 20 pages have readable text"). Stored `.quality.txt` records from the old rule (no `"v"`) are recomputed, otherwise existing projects would keep the wrong "good".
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
Before: all 4 of moved quote, nowhere, short and locked file read "quote not found". After: moved = "p. 3 in file, cited p. 2 ✓", nowhere = "quote not found", short = "file only, not read", locked = "file could not be read", missing = "file not in Sources".

## Suite
Full run (`-m "not windows and not altium"`, junit) on the tip with the pdftotext page-count fix: **5771 tests, 3 failures, 0 errors, 20 skipped.** All 3 were mine, found by that run:
- `test_ruff_clean`: unused `import pytest` in my new test. Removed.
- `test_r1_claims::test_w16_a_quote_from_another_page_is_not_found_on_this_one`: asserted the old behaviour B2 changes on purpose (quote on another page = not found; past-the-end cite = file_only). Assertions changed in their own commit: now ok with both pages; nowhere-in-file stays not_found; past-the-end with the quote nowhere stays file_only. Intent: commit 378ab2f.
- `test_ux13_chat_notices::test_source_wiring`: a source-grep test pinning the old one-line chip expression; now pins the new label code. Intent: commit b33997c.
After the fixes I re-ran only those three files plus `test_s3a_*`: all pass. The full suite was NOT re-run on the very last tip (15 min); the last commits touch only those test files.

## Not verified
- Hebrew text in a chip (direction/clipping) and 1024x700 were not checked; the new labels are English only.
- No real vendor datasheet was available (network blocked), so R8 was not run on a real multi-hundred-page datasheet beyond the AD20 exercises PDF.
- The pdftotext fallback ends the last page with a page break, which counts one extra empty page; not exercised.
- No live engine used.
