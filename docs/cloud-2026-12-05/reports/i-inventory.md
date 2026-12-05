# Role I report: inventory of every text a user can see

Branch `claude/ux-inventory`. Output: `docs/cloud-2026-12-05/texts.tsv` (5131 rows). Product code untouched.

## How to re-run
```
python3 docs/cloud-2026-12-05/tools/inventory.py      # standard library only, Python >= 3.9, no server, no engine, no network
```
Writes `texts.tsv` (id, file:line, kind, trigger, text), `texts-excluded.tsv` (every string the filters dropped, with the reason) and
`tools/inventory-stats.json`. Two runs give byte-identical files (checked with `cmp`). Files in `tools/`: `jstok.py` (hand-written JavaScript tokenizer:
strings with escapes, template literals with nested `${...}`, comments, regex literals), `jsextract.py` (joins `'a' + x + 'b'` chains, finds the code
context of each string, the enclosing function names), `pyextract.py` (`ast`: f-strings, `%`, `.format`, `+`, `' '.join`), `inventory.py` (filters, kinds, ids).

Ids: `<file-prefix>-<4 hex of sha1(file + NUL + text)>` (longer if two different texts of one file collide), e.g. `ui-bom-3fa2`, `srv-serve-0b1c`. The same text twice in one
file gets `-2`, `-3` in line order. An id survives line moves; it changes only when the text changes.
Built strings are one row, variable parts as `{name}` (`{list:names}` = a joined list, `{expr}` = an expression with no simple name). A string inside a
`${...}` of a template (e.g. a ternary branch) is its own row.

## What is read
- `ui/index.html`: text nodes, `title`, `placeholder`, `aria-label`, `alt`.
- `ui/js/**` and also `ui/diagram.js` (not in the brief's list, but it draws the diagram's own buttons and tooltips). Not read: `ui/vendor/`.
- Server core (the 9 files of the brief): every sentence-like string, plus every string in a reply field.
- **Other server files**: I followed `import` from `serve.py` transitively (via `ast`); 65 more `scripts/*.py` files are reached
  (list in `tools/inventory-stats.json`, `closure_files_added`). From them the same filter is applied, and the trigger column begins `[outside core list]`.
  Some of those are command-line only (e.g. `introspect.py`, `lineage.py` usage lines, `doctor.py` check output): the judge should skip rows whose trigger says `SystemExit` or `main()`.
- Fields followed: dict values under `error, message, note, why, detail, hint, title, label, reason, next, summary, text, warning, say, tip, body, headline, advice, fix, cause, problem, description, empty, placeholder, caption, question, answer, prompt, instruction, help, verdict, subtitle, explain, what, meaning`; the same names as keyword arguments;
  arguments of error helpers (`fail()`, `*Error(...)`, `*Refused(...)`, `raise ...(...)`), and any sentence-like string elsewhere (return values, assignments, lists, `parts.append(...)`).

## Filters (what is NOT a text)
JS: compared with (`=== 'x'`, `case 'x'`), object keys, `obj['x']`, arguments of selector / DOM / attribute / event / storage / fetch / `api()` / `go()` / icon / regex / string-test
calls (`$`, `querySelector*`, `closest`, `getAttribute`, `addEventListener`, `classList.*`, `includes`, `split`, `join`, `RegExp`, `console.*`...), values of keys such as `act, kind, size, tone, icon, id, cls, stroke, fill, key, type, page, role, status`...,
assignments to `className/id/href/src/value/dataset/style`, strings with no letter, URLs and paths, CSS selectors and declarations, colours, SVG paths, regexes, file names, keyboard names.
Python: docstrings, dict keys, subscript keys, comparisons, `assert`, logging/print/`runlog.*` calls, arguments of `re.*`, `open`, `Path`, `.get(key)`, `startswith`..., `subprocess`, argparse, regexes, SQL, Hebrew-vocabulary strings that are not in a reply field (intent matching lists).
A **single word** in a non-text position is dropped unless it is a Capitalised word, or sits under a text key / text-producing call (`btn`, `toast`, `tag`, `emptyState`, `title:`, `label:`, `textContent =`...).
Every dropped string is in `texts-excluded.tsv` with its reason (31 477 rows). 10 examples (random, one per filter family):

| file:line | why excluded | text |
|---|---|---|
| ui/js/views/pages.js:192 | compared with | `all` |
| scripts/partlib_convert.py:400 | dict key | `name` |
| scripts/rules.py:486 | dict key | `copper_mm` |
| ui/js/views/rules.js:265 | argument of $() | `#nc-net` |
| ui/js/views/previews.js:1013 | argument of $() | `[data-act="pv-run-toggle"]` |
| scripts/store.py:2493 | argument of re.compile() | `\(\s*assumed\s*\)\|\[\s*assumed\s*\]\|\bassum(?:e[sd]?\|ing\|ption\|ptions)\b` |
| scripts/calc.py:337 | log/print call print() | `Limits: {res['limits']}` |
| scripts/sources.py:59 | docstring | `The general reference library (course material, JLC pages): shared/reference/ of the insta` |
| ui/diagram.js:52 | technical: css selector | `#2980b9` |
| scripts/turn_effects.py:72 | Hebrew keyword vocabulary (intent matching) | `הוספת דף` |
| ui/js/views/pages.js:364 | no letters | `,` |
| scripts/boot_straps.py:38 | single word / fragment in a non-text position | `P` |


Reasons by size: compared with 2775, argument of a call 6607, dict key 5220, subscript key 3989, no letters 4301, single word/fragment 4006, docstring 1234, selector/regex/technical 2387, keyword args 409.

## Counts
Kinds (the brief's list plus `label` = plain static text, and `status` = progress/loading line; `hint` is also the default for a server sentence that sits under no field):

| kind | rows |
|---|---|
| hint | 1603 |
| label | 1508 |
| error | 622 |
| button | 448 |
| tooltip | 417 |
| heading | 130 |
| toast | 112 |
| empty state | 110 |
| chat system line | 77 |
| dialog | 59 |
| status | 45 |

Per file (UI and the 9 core server files first):

| file | rows |
|---|---|
| scripts/ledger.py | 42 |
| scripts/limits.py | 51 |
| scripts/pin_decisions.py | 26 |
| scripts/readiness.py | 25 |
| scripts/serve.py | 421 |
| scripts/stages.py | 107 |
| scripts/store.py | 316 |
| scripts/turn_effects.py | 51 |
| scripts/turn_truth.py | 26 |
| ui/diagram.js | 137 |
| ui/index.html | 25 |
| ui/js/boot.js | 4 |
| ui/js/chat.js | 268 |
| ui/js/core.js | 94 |
| ui/js/kit.js | 31 |
| ui/js/markdown.js | 1 |
| ui/js/palette.js | 39 |
| ui/js/ready.js | 4 |
| ui/js/shell.js | 64 |
| ui/js/update.js | 40 |
| ui/js/usage.js | 1 |
| ui/js/viewer.js | 71 |
| ui/js/views/bom.js | 259 |
| ui/js/views/checks.js | 227 |
| ui/js/views/constraints.js | 49 |
| ui/js/views/idea.js | 171 |
| ui/js/views/inspector.js | 75 |
| ui/js/views/ledger.js | 46 |
| ui/js/views/model3d.js | 5 |
| ui/js/views/modelpreview.js | 49 |
| ui/js/views/outputs.js | 153 |
| ui/js/views/pages.js | 251 |
| ui/js/views/pins.js | 73 |
| ui/js/views/previews.js | 201 |
| ui/js/views/rules.js | 185 |
| scripts/agent.py | 26 |
| scripts/background.py | 17 |
| scripts/board_layers.py | 4 |
| scripts/board_results.py | 6 |
| scripts/bom_import.py | 63 |
| scripts/boot_straps.py | 28 |
| scripts/calc.py | 58 |
| scripts/constraints.py | 53 |
| scripts/decap_requirements.py | 2 |
| scripts/design_report.py | 33 |
| scripts/dfm.py | 25 |
| scripts/diagram_route.py | 2 |
| scripts/doctor.py | 75 |
| scripts/erc_results.py | 4 |
| scripts/gerber_check.py | 6 |
| scripts/gerber_geometry.py | 20 |
| scripts/idea_cites.py | 12 |
| scripts/idea_conflicts.py | 20 |
| scripts/idea_stale.py | 7 |
| scripts/introspect.py | 8 |
| scripts/ipc_standards.py | 22 |
| scripts/jlc.py | 10 |
| scripts/jlc_preset.py | 25 |
| scripts/jlc_upload.py | 72 |
| scripts/keeping.py | 99 |
| scripts/library.py | 19 |
| scripts/lineage.py | 10 |
| scripts/model.py | 6 |
| scripts/model_preview.py | 14 |
| scripts/ops.py | 1 |
| scripts/order_check.py | 4 |
| scripts/order_note.py | 26 |
| scripts/order_options.py | 4 |
| scripts/oscompat.py | 2 |
| scripts/outjob.py | 28 |
| scripts/outputs_check.py | 26 |
| scripts/part_checks.py | 18 |
| scripts/partlib.py | 48 |
| scripts/partlib_convert.py | 23 |
| scripts/partlib_generate.py | 42 |
| scripts/partlib_kicad.py | 4 |
| scripts/partlib_land.py | 28 |
| scripts/partlib_match.py | 9 |
| scripts/partlib_mech.py | 1 |
| scripts/partlib_order.py | 20 |
| scripts/pin_model.py | 40 |
| scripts/preview_pcb.py | 51 |
| scripts/preview_sch.py | 28 |
| scripts/project.py | 10 |
| scripts/project_guard.py | 4 |
| scripts/role_refs.py | 3 |
| scripts/route_outcome.py | 36 |
| scripts/rule_kinds.py | 60 |
| scripts/rules.py | 73 |
| scripts/runlog.py | 29 |
| scripts/runtime_pack.py | 7 |
| scripts/safeio.py | 3 |
| scripts/schematic_review.py | 27 |
| scripts/session.py | 12 |
| scripts/sources.py | 22 |
| scripts/stack_check.py | 16 |
| scripts/tool_guard.py | 15 |
| scripts/trace_width.py | 6 |
| scripts/update.py | 13 |
| scripts/violation_pairs.py | 1 |
| scripts/workspace.py | 57 |

## How kinds and triggers were decided (and how reliable that is)
- kind comes from the code position: `toast()` -> toast (error when `{bad: true}` or the text opens with "Error/Failed/Couldn't/Could not/Can't/Cannot"); `confirm/alert/prompt`, `askText/askPick/askChoice` keys and anything built inside an `ask*`/`*Dialog`/`*Dlg` function -> dialog; `btn()`, `<button>`, `role=button`, `<summary>` -> button; `h1-h6`, `th`, `legend` -> heading; `title=`/`aria-label` -> tooltip; `placeholder` -> hint; `emptyState()` or class `empty`/text "No ..." -> empty state; `errorLine()`, `raise`, field `error`, `*Error(...)` -> error; `loadingLine()` / "Loading..." -> status; files `turn_truth.py`, `turn_effects.py` -> chat system line. Everything else: by class names (hint/muted/note -> hint) and by length (long or ending in a full stop -> hint, short -> label). **Kind is a heuristic**: a toast sentence stored in a table is `label`/`hint`; chat-bubble text built in `chat.js` is mostly `hint`/`label`, not `chat system line`, because that file has no separate system-line function. Treat kind as a first sort, not a fact.
- trigger is the code position, not the user-visible condition: `<how the string is used>; in <enclosing function names>` (JS anonymous handlers are named after the call they are passed to, e.g. `addEventListener(click)`). For HTML in JS it names the element and the function that builds it; `(element starts hidden)` for `hidden` in `index.html`; `(inside a dialog)`. The `if (...)` that decides whether the text appears is **not** extracted. A judge must read the function (`file:line` points at the string).

## What the script cannot see
1. Text built at run time from data: file names, part names, numbers, anything behind `{name}`; a row shows the template only.
2. Text from the engine/agent: chat replies, tool-result sentences, the skills and prompts in `runtime/` and `scripts/skills/` (the agent's wording), notes the agent writes into project files that the page later displays.
3. Text the page gets from data files rather than code: `shared/reference/`, project files (`notes.md`, BOM comments), the `ledger`'s stored entries, Altium / JLC / supplier replies shown "as is".
4. Strings assembled by indirection: a message put in a variable in one function and shown by another (the row is found at the place the string is written, with the context of that place, not where it is shown); a `{name}` that is itself a message from another table (e.g. `{reason}` coming from a lookup) is one row for the template and another row for each table entry only if that table is in a scanned file.
5. Numbers-only or symbol-only labels (`×`, `✕`, `↑`) and icon-only buttons with no `title`/`aria-label` text: dropped as "no letters" (they have no words to judge, but a judge should look at them in the screenshots).
6. Single-word status codes the server sends (`warn`, `unchecked`, `assumed`, `solid`, ...) that the page may print raw: dropped as single words in a non-text position (see `texts-excluded.tsv`, reason "single word"); if the UI maps them to words, the words are in the UI rows.
7. Texts of the browser itself (`<input required>` validation bubbles, native `confirm()` chrome, file chooser), `<title>` of the page is included.
8. Python files not reachable from `serve.py` by `import` (e.g. loaded by name or only by `pcb.py`) are not scanned.
9. False positives to expect: lower-case word lists and message fragments that are matched against, not shown (Hebrew ones are filtered, English ones are not); CLI-only output in the closure files; row text of a few regex/`replace` helper tables in `chat.js`/`core.js` (`FAIL_WORDS` rows are real texts, shown only for technical failures; the rest of the failure view is built from them).
10. Dynamic HTML that is built from several statements (`h += '<div>'; ... h += '</div>'`) is parsed per statement, so an element's class may be unknown for its text; the kind then falls back to `label`/`hint`.

## Checks I ran
- tokenizer runs on all 26 JS files without error; the string count of each file is plausible (e.g. core.js 375 strings found).
- two consecutive runs are byte-identical; no duplicated ids.
- read ~60 random rows and 4 samples of dropped rows by hand (see above). Found and fixed during the work: `\n`-only rows, duplicate fragments from f-strings, `{format()}` placeholder names, dialogs not recognised, `assigned to if[][]...` targets, HTML with only void tags dropped.
- not checked by hand: every one of the 5131 rows (so the false-negative rate of the filters is only sampled), the kind of each row.

## Not verified
- That `texts.tsv` is complete: only sampled; strings the filters drop wrongly are not known except through `texts-excluded.tsv`.
- That each row's `trigger` is the real condition that shows it in the page; no page was opened, no server or engine run.
- That each `kind` is right; it is a code-position heuristic.
- Whether every dropped Python single-word server value is mapped to words by the UI.
- Python 3.9 / 3.10 compatibility (run only with the container's Python); Node was available but not used.
- Texts in files reached from the server only at run time (plugin/skill loading), `runtime/`, `scripts/skills/`, `ui/vendor/`.

## Orchestrator's completeness check (stage 1)
`tools/coverage.py` compares every visible line in `states/*.txt` with `texts.tsv`. First run: 752 distinct uncovered lines.
Grouped by the source file that holds them, the real holes were whole server packages the import closure did not reach:
`scripts/skills/` (tool names and descriptions on Settings), `scripts/gateway/` (engine names), `scripts/checks/`,
`scripts/altium/bridge.py` (the Altium-on-Linux toast). Fixed in `inventory.py`: every `scripts/**/*.py` except `bench/`
is now read (only strong text positions, as before). Rows: 5131 -> 6668. Second run: 720 uncovered lines; checked by
grouping: what is left is (a) inventory texts that the page joins on one line with a count or another text (e.g.
`srv-limits-92d9` + its next sentence, `ui-checks-c01c`), (b) data: part numbers, file names, project names, reference
library paths from `scripts/bench/qa/questions.json`, (c) engine/chat text from the frozen project's history. None is a
missing product text.
