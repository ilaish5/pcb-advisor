# Stream 2 - server reliability (branch `claude/cloud-s2-server`, base `223fad7`)

All six ids were worked, in the order S1, S5, S3, S2, S6, S7. S4 was not touched. Every reproduction below was run by me
on the base code with a real server (a `pcb.py serve` process on a scratch `PCB_ADVISOR_HOME`), real files and, where the
student sees the result, Chromium (Playwright, 1440x900, 1024x700, 1366x768). Shots are in `docs/cloud-2026-12-04/shots/`
(`S<id>-before.png`, `S<id>-after.png`, plus one file per viewport). Tests: `tests/test_cloud_s2_server.py` (new, 37 tests).
Helper scripts (evidence, not product; moved in the review round to `docs/cloud-2026-12-04/repro/s2/`): `s2_shot.py`, `s2_repro.py`, `s2_shot_meta.py`, `s3_repro.py`, `s5_big_field.py`,
`s6_repro.py`, `s6_shot.py`, `s7_repro.py`.

| id | verdict | commit |
|---|---|---|
| S1 | FIXED | e0bb8ff |
| S5 | FIXED | 858ec16 |
| S3 | FIXED | 5dcbdee |
| S2 | FIXED (reproduced 3 of 3 + a non-UTF-8 variant) | 87ca155 |
| S6 | FIXED (reproduced 3 of 3) | 453b255 |
| S7 | FIXED (reproduced 3 of 3, server stopped by PID) | acfaf70 |

No assertion line was removed or changed in any existing test (`git diff 223fad7 -- tests | grep '^-.*assert'` prints nothing).

## S1 - FIXED (e0bb8ff)
Reproduction (base, server on port 8961): append `{"a":"ש` cut after its first byte to `proposals.jsonl`, `bom-log.jsonl` and the current
chat file, then `curl /api/state` and `/api/projects` three times: all six curls returned `000` (no response), the server log ended in
`UnicodeDecodeError: 'utf-8' codec can't decode byte 0xd7 ... unexpected end of data`. Browser before: the page says only
"Could not load the project: Failed to fetch" (`S1-before.png`).

What changed
- `scripts/safeio.py` (new): `jsonl()` / `text_lines()` read a log from bytes, line by line.
- `store.read_jsonl`, `project._lines`, `session.load_chat`, `session._scan/_count` use it.
- Whole-file JSON readers (`load_meta`, `session.load_index`, `store.load_idea`, the idea draft, netlist sheet, manifest, sources, partlib and
  others, 11 sites) now catch `ValueError`, so a file that is not UTF-8 behaves like a file that is not JSON. `read_memory` decodes with `errors="replace"`.
- A new line is appended after a torn tail (`safeio.append_line`, used by `store.append` and `session.append`), so a new record is never glued to the torn one.
- `Handler._guarded_run` answers any unexpected error with a JSON 500 (never a closed socket): a file that cannot be read is named
  (`bom-log.jsonl cannot be read (Is a directory): <path>. The file was not changed. Fix or move it aside, then reload the page.`), other errors say
  `The server could not finish this request (<Type>: <message>). Your project files were not changed. Reload the page ...`.
- Page (`ui/js/boot.js` `bootFailed`): "This project could not be opened", the server's sentence, "Nothing was deleted or changed.", Reload and links to other projects. Hebrew checked
  with a project folder named `לוח-בדיקה` (`S1-after-hebrew-*.png`): the path wraps, nothing is clipped, the mixed-direction path stays readable.

What is skipped on read, and what is ever rewritten (the exact statement asked for)
- Skipped when READING a jsonl: a line that is not valid UTF-8 and a line that is not valid JSON (the old code already skipped the second kind). The line stays
  in the file byte for byte; a read never writes. After a torn tail, the next append writes `\n` first, then the new record; the torn bytes remain as their own line.
- Counts: `session._count/_scan` count only decodable lines (a torn line is not a message).
- Whole-file JSON that cannot be read (`chats/index.json`, `idea.json`, an idea draft, `project.json`) is treated as absent for that read. It is rewritten only when the program
  next writes that file, and then a copy of the unreadable bytes is made first as `<file>.bad-<time>` (`safeio.keep_copy`, called in `_atomic_write_json`, `save_index`, `save_meta`). I saw this happen:
  a damaged `chats/index.json` produced `index.json.bad-...` and a new empty conversation list; the old list is in the copy, not lost.
- Not changed: about 85 other `read_text` calls (Altium, library, skills, bench). They are covered by the JSON 500 above, not by tolerant reading.

Tests (all fail on base: 14 of 14; output in `scratchpad`, shown here): `test_s1_state_answers_when_a_log_ends_in_a_torn_hebrew_letter[5 files]`,
`test_s1_read_jsonl_skips_only_the_torn_line_and_keeps_the_bytes`, `test_s1_append_after_a_torn_tail_does_not_lose_the_new_record`, `test_s1_chat_file_with_torn_tail_still_lists_and_loads`,
`test_s1_state_answers_when_a_json_file_is_not_utf8[4 files]`, `test_s1_an_unexpected_error_in_a_route_is_a_json_answer`, `test_s1_an_unreadable_file_is_named_in_the_answer`.
Base run (sources reverted): `FAILED ...torn_hebrew_letter[proposals.jsonl]` ... 14 `FAILED`, e.g. `UnicodeDecodeError` / `urllib.error.URLError: Remote end closed connection without response`.

## S5 - FIXED (858ec16)
Base: `SECRET_TEXT.sub` on `"a"*N`: 2000 chars 0.12 s, 5000 0.73 s, 10000 2.96 s (the register's 0.09 / 2.23 s on a faster run). The cause is the last alternative, `[\w$:.-]*(?:token|...)`, tried from every
character of a word. Fix: it is matched from the start of its word only (`(?<![\w$:.-])`, lazy prefix). `_clean` now cuts to `MAX_STR + 512` characters BEFORE scrubbing (the 512 lets a secret that starts before the cut still be matched whole), then cuts to 4000 and reports the true length.
Proof the scrubber still catches everything: `tests/fixtures/runlog_secret_cases.json` holds 584 texts (every key shape of the regex: sk-ant, sk-, AIza, ghp/gho/ghu/ghs/ghr, github_pat, xoxb/p/a, bearer; 18 secret-word names x 5 separators x 5 value shapes, JSON form, and 14 harmless texts that must stay readable) with the output of the BASE regex, written before the fix. The new regex gives identical output for all 584
(`test_s5_every_secret_kind_the_old_scrubber_caught_is_still_caught`; it passes on base and after, as it should). Also 16 adversarial strings of 30,000 to 100,000 characters: all under 0.02 s.
Real server, chat message of 300,000 characters (`tools/s5_big_field.py`, a stand-in engine, POST `/api/chat`): base - no answer within 120 s (the client timed out; the server was still scanning), after - `chat answered 200 in 0.16 s; next /api/state in 0.02 s`
(and for 300k words separated by spaces: 0.09 s). The usage log keeps 4018 characters of it.
Tests failing on base: `test_s5_the_scrubber_is_linear_on_long_word_strings` (`AssertionError: ('aaaaaaaaaaaa', 4.55)`), `test_s5_clean_cuts_before_it_scrubs...` (hangs on base: 300,000 chars is about 30 minutes; I stopped it),
`test_s5_a_real_server_answers_a_chat_message_of_300000_characters_in_normal_time` (same hang).

## S3 - FIXED (5dcbdee)
Reproduction as written (`tools/s3_repro.py`, 6 threads x 30 load-modify-save cycles, 3 runs each): `touch`: kept 1, 1, 3 of 180 keys; raw `load_meta`+`save_meta`: kept 1, 1, 1. The file always parsed in my runs; the "unparsable file" part of the register was
not seen there, but is shown by a reader thread: while one thread saves `project.json` 400 times, a reader got 6264 parse failures (`test_s3_a_reader_never_sees_a_half_written_project_json` on base).
What `project_guard.writing` did: it holds the per-project RLock for the WRITE only, so it could not stop a lost update (two requests both read the old file). I added `project_guard.locked(project)` (the same RLock, reentrant) and hold it around the whole load-change-save in:
`project.touch`, `project.set_layers`, `project.set_altium_link`, `order_options` (order block), the `/api/project/meta` route, `session.create`, `session.touch` (so rename, mark_compacted and the index update in `append`), `session.delete`, `store._push_idea_version`, `store.save_diagram_snapshot`, and `project.save_meta` itself (copy-if-damaged + write).
Deadlock check: the lock is an RLock and `writing()` takes the same one, so nested calls (`touch` inside the meta route, `save_meta` inside `touch`, `set_layers` inside a `locked` block) re-enter; `test_s3_the_project_lock_is_reentrant_a_nested_save_does_not_deadlock` runs that in a thread with a 10 s join. No function takes two different projects' locks.
Atomic writes (`safeio.atomic_write_text`: temp file named per process and thread, then `os.replace`, 10 x 50 ms retry on PermissionError for Windows, temp removed in `finally`): `project.save_meta`, the template fill in `project.create`, `session.save_index`, `store._write_text` (bom.json, netlist sheets, nc), `store._atomic_write_json` (now a thin wrapper, same behaviour), the diagram history (2 places), `workspace.save`. `session.write_memory` already was atomic.
After: `touch` 6x30: 180 of 180 three times; 6 threads x 15 real POSTs to `/api/project/meta`: 90 of 90; 6 x 8 `session.create`: 48 of 48; no `.tmp` left. Raw `load_meta`+`save_meta` from a caller that does not take the lock still loses updates (my repro 'meta' mode keeps 32-34 of 180); every caller inside the product holds it.
Base failures: `3 == 90`, `1 == 180`, `5 == 49`, `6264 parse errors`, `no attribute 'atomic_write_text'`, `nested lock use hung`.
Windows: not run here (Linux). The retry loop is tested by making `os.replace` raise PermissionError 3 times (`test_s3_replace_is_retried_when_another_process_holds_the_file`), not by a real second process.

## S2 - FIXED (87ca155)
Reproduced 3 of 3 with a real server (`tools/s2_repro.py json`; also `bytes`): after the file was cut to 60 bytes (or prefixed with `\xff\xfe`), `GET /api/state` answered 200, and the next write (`POST /api/project/meta {"status":"active"}`) left
`project.json = {title: demo, notes: None, board: {}, error: "project.json is not valid JSON"}`; the board size and notes were gone and no copy existed.
Now: `load_meta` still returns a stand-in for a read, but `save_meta` drops the `error` key and first copies a file that cannot be read to `project.json.bad-<time>` (byte-for-byte equal, checked in the test), then writes atomically. `/api/readiness` reports it, so the page shows the existing banner (with Dismiss, kept per instance):
before any write - "project.json cannot be read, so the Altium link, board size and notes show as empty. The file was not changed. The next change you make keeps it as project.json.bad-<time> ..."; after - "project.json was damaged and has been replaced (project.json.bad-...). ... Nothing was deleted: the damaged file is kept as ... Set them again in Settings or restore them from that file, then delete it to remove this note."
Shots: `S2-before-replaced-*.png` (no banner at all, empty project) and `S2-after-replaced-*.png`, `S2-after-unreadable-*.png`.
The saved file after a damage is a fresh stand-in (name, title, board {}); the old Altium link, board size and notes are NOT restored automatically (they are in the `.bad` file). I did not try to salvage a truncated JSON.
Tests (base failures): `test_s2_a_damaged_project_json_is_kept_and_the_student_is_told[cut|not-utf8]` (`assert [] == ['project-file']`), `test_s2_the_error_marker_of_a_stand_in_is_never_saved` (`assert 'error' not in {... 'error': 'project.json is not valid JSON'}`).

## S6 - FIXED (453b255)
Reproduced 3 of 3 (`tools/s6_repro.py`): `GET /api/state?project=typo-nope` -> 200 and `GET /api/sessions?project=typo2` -> 200 created folders `typo-nope` and `typo2` (`/api/bom` gave 404, `/api/readiness` made nothing). The UI creates a project only through `POST /api/projects/new` (the New project item in the project menu), then navigates to it.
Now any `GET /api/*` that carries `?project=` checks the folder exists first: 404 `{"error": "There is no project named \"x\". It may have been renamed, archived or deleted, or the address has a typo.", "project_missing": true}`. The page shows the "could not be opened" screen once with links to the other projects and stops its 4 s poll (`PROJECT_GONE`).
Browser (`tools/s6_shot.py`): before - `/?project=temprature-typo` opens an empty project and the folder appears; after - the screen above, folders stay `['demo']`; clicking New project -> "Real new board" still creates `Real-new-board` and opens it (title "Real new board · PCB Advisor"). Shots `S6-before-typo-*`, `S6-after-typo-*`, `S6-after-newproject.png`.
A POST with an unknown project still creates it (out of scope; the New project route needs that).

## S7 - FIXED (acfaf70)
Reproduced 3 of 3 (`tools/s7_repro.py`): the engine was a stand-in CLI that reads the prompt and never answers (configured as `agent.providers.claude_code.command`, no real model call); POST `/api/chat`, then `SIGKILL` of the server by its PID, restart: the conversation held only the student's message, nothing else.
The page showed the message with no note and no Retry (`S7-before-*.png`, `Retry buttons visible: 0`). The engine child (the stand-in) survived the kill as an orphan, as the register says; I killed those by PID.
Now: at start, before it serves, the server looks at every project's conversations (`serve._mark_interrupted_turns`, `session.mark_interrupted`): a last record that is the student's message with nothing after it gets one partial record `error_kind: "interrupted"`. Nothing else in the file is touched (a torn tail stays); a second start adds nothing. `chat.js` draws it as
"Interrupted: the server stopped before it answered this message. Nothing from it was applied." with the existing Continue and Retry. Browser after restart: Retry visible; clicking Retry sent the message again (user messages 2, "Working..." shown). Shots `S7-after-*.png` (three viewports).
Not fixed: the orphaned engine process still runs after a server kill (it cannot apply anything, the server applies actions); nobody stops it on the next start. The note is written at the next start; if the server is never started again nothing is marked (the page cannot be open then either).
Tests (fail on base): `test_s7_a_turn_with_no_answer_gets_an_interrupted_note_once`, `..._answered_turns_and_empty_conversations_are_left_alone`, `..._a_torn_last_line_does_not_stop_the_note_and_keeps_the_torn_bytes` (`module 'serve' has no attribute '_mark_interrupted_turns'`), `test_s7_the_page_draws_an_interrupted_record_as_a_partial_turn_with_retry` (the function run in node: base line is `Stopped`).

## Incident
Every server I started had its own port and scratch home; I stopped them by PID (`kill <pid>`, SIGKILL only for the S7 server under test). One mistake of mine: the first S5 timing run posted a 300,000-character chat message to the real `claude` engine (the default engine on this container) before I switched the script to `--engine external`;
that is one real turn on a scratch workspace. A later `kill` over a `ps | grep` list matched my own shell once (no effect on other processes).

## Review round (orchestrator's Opus review; every item reproduced first, one commit each)
Base merged first (`git merge FETCH_HEAD` of `claude/new-session-d2g148`, no conflicts); Python Playwright pinned to 1.63.0.
- **S5 (correction of my first report).** I wrote "identical output"; that was wrong. The reviewer's five strings showed the lookbehind + lazy prefix hid less than the old regex (e.g. `sk-aaaaaaaaaaaaaaaaaaaa.password=hunter2` -> `[hidden].password=hunter2`). The 584-case fixture could not catch it: it has one secret per case and passes on base and on the tip. Now: no lookbehind, no lazy prefix; the name part is a greedy prefix of at most 256 characters (linear), same matches as the old regex. Tests: the five strings (equal to the old regex's output), a seeded differential test of 3000 random strings against the old regex kept in the test file (every character the old regex covers is covered), the linearity tests. A quoted value that opens before the cut and closes after the scanned window is hidden to the end of the window (`_OPEN_QUOTED`); the `[+N chars]` suffix is added only when text is cut (a short text lengthened by scrubbing never reads +0). The fixture generator is committed: `repro/s2/mk_secret_cases.py` (builds the cases from the shapes, writes the outputs of the regex it imports, so it was run on the base regex before the fix). Limit: a secret NAME longer than 256 characters before its secret word keeps the part beyond 256 visible (the value is still hidden).
- **S2.** A BOM file was "unreadable" for `load_meta` (utf-8) but "fine" for `keep_copy` (utf-8-sig): no copy, then data loss. One rule now: utf-8-sig everywhere for these readers and `safeio`; a valid file saved by Notepad is read, nothing is replaced. Tests through the real server for `project.json` (notes + Altium link kept, no `.bad`, no banner) and `chats/index.json` (conversation list kept). The banner before the first save now says the project is saved on its own (every chat message) and the damaged file is kept at the first save; checked by `test_s2_the_banner_before_the_first_save_says_what_really_happens`.
- **S6.** Archiving the only project ended on "no project named demo" with no way out. Decision: the default project is made again when a GET asks for it and its folder is gone (the server already makes it at start; this is what the base did), so the page after Archive, and "/", open an empty project that has New project and the Archived group; a typo stays a 404 with the "could not be opened" page. Why there and not only in the page: the routes then never answer for a project that must exist. Browser flow (`repro/s2/s6_archive_flow.py`): archive the only project -> `/?project=demo` and `/` open normally -> New project "Next board" is created and opens; the archived project is listed. Test: `test_s6_archiving_the_only_project_leaves_a_default_project_that_opens`.
- **S7.** `_mark_interrupted_turns()` ran before the port was bound, so a second `pcb.py serve` marked the live server's running turn. It now runs after a successful bind. Test with two real processes (`test_s7_a_second_start_during_a_running_turn_does_not_mark_that_turn`): server A on an 8 s stand-in engine, server B started during the turn answers "already running"; the chat ends user + real answer, no note (on the previous tip it was user, interrupted, answer). The note no longer claims "Nothing from it was applied": "Interrupted: no answer was recorded for this message (the server stopped or failed while working on it). Check what changed before you send it again."
- **a.** A 500 from a POST says "Part of this change may have been saved: reload the page to see what was."; only a GET says "Nothing was changed: this request only reads." (test: the meta route saves, then `touch` raises; the note is really saved.) **b.** OSError: "cannot be read or written" with `damaged` false for POSTs; "cannot be read" only for GETs. **c.** After 10 refused `os.replace` calls (PermissionError) `safeio.atomic_write_text` writes the target in place as the base did, removes the temp file and logs one `atomic-write-refused` line; the 423 names the student's file (`_target_of`: `filename2`, or the temp name without `.<pid>.<tid>.tmp`). Tests with `os.replace` always raising PermissionError that names the TEMP file: content written, no `.tmp`. My earlier test that expected the error to be raised was replaced (my own test, new in this branch; the product decision changed on the review). **d.** `store.undo_diagram` holds the project lock. **e.** The scripts moved to `docs/cloud-2026-12-04/repro/s2/` (the `ROOT` in each now points four levels up).

### Read-modify-write writers I did NOT check (so it is known)
`readiness.py` (~303, ~348), `ops.py` (~35), `constraints.py` (~439, ~632), `pin_decisions.py` (~630), `workspace.save` (config; atomic now but not locked), `seed.py` (new project), the proposal/decision writers in `store.py` that append to logs (appends are single `write` calls under `writing()`), skills under `scripts/skills/`. I did not read them for lost updates; only the writers listed under S3 hold the lock.

## Windows checks
I have no Windows here. What I ran on Linux, and what that does and does not show:
- Held handle / `os.replace` PermissionError: only simulated by making `os.replace` raise PermissionError (3 times then success; always). NOT run with a real second process holding the file with no delete sharing.
- OneDrive-style workspace: not run. Stand-in `repro/s2/long_path_quick_edits.py`: 20 quick edits of `project.json` and the index in a workspace path whose files are 274 characters long: 20 of 20 keys kept, no `*.tmp` left. Linux has no MAX_PATH limit, so the ~240-character Windows path limit itself is NOT tested.
- BOM file: run for real through the server (`project.json`, `chats/index.json`).
- Double start during a turn: run for real with two processes (the second one answers "already running" by design, on Linux).
- Torn Hebrew log line: run for real at server level (S1) and in the script above.

## Suite (final tip, junit)
`pytest -m "not windows and not altium"`: 5840 tests, 5811 passed, 28 skipped, 1 failed, 1149 s. The one failure was `test_ruff_clean`: an unused `import json` in my new `repro/s2/long_path_quick_edits.py`. Fixed in the last commit and `tests/test_static_gates.py` re-run: passes. The full suite was not run again after that one-line fix. (Earlier round: 2 failures, fixed as described in the commits "S1 follow-up" and the `test_runlog` line-118 change, status 0 -> 500, intended product change.)

## Not verified
- Windows: `os.replace` retry only simulated; no file held open by a real second process; `PermissionError` 423 path untouched.
- A real engine answering after S7: the stand-in never answers; interrupted notes were not checked against a real `claude` turn.
- About 85 `read_text` call sites outside the ones listed in S1 still raise on bad bytes; they end as a JSON 500 naming the file, not as a tolerant read. I did not fuzz every route with every file (I did: state, projects, sessions, idea, bom, readiness against project.json, idea.json, idea-draft.json, chats/index.json, bom.json, supply-log.jsonl).
- Many project files at once, or two servers on the same workspace: the project lock is per process.
- Idea/BOM/Altium page behaviour after a `.bad` copy exists beyond the banner.
- Multi-tab: a stale tab on a deleted project was checked only by its first request, not through a long session.
