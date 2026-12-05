"""Helpers for the J2 report generators: row lookup, oracle search, markdown tables."""
import csv, subprocess, pathlib, re
ROOT = pathlib.Path(__file__).resolve().parents[3]
ROWS = {}
import sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from j2_redo import R as REDO, NEWFAILS
for r in list(csv.reader(open(ROOT / "docs/cloud-2026-12-05/texts.tsv"), delimiter="\t"))[1:]:
    ROWS[r[0]] = r
_cache = {}

def oracle(keys):
    """Files under tests/acceptance/metrics or live that contain any of the fixed strings (empty list: none)."""
    hit = set()
    for k in keys or []:
        if k not in _cache:
            p = subprocess.run(["grep", "-rlF", "--include=*.py", "--include=*.json", k, "tests/acceptance/metrics", "tests/acceptance/live",
                                "tests/acceptance/canaries", "tests/acceptance/live_altium"], cwd=ROOT, capture_output=True, text=True)
            _cache[k] = [x for x in p.stdout.split() if x]
        hit.update(_cache[k])
    return sorted(hit)

def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")

def short(t, n=170):
    t = t.replace("\n", " ")
    return t if len(t) <= n else t[:n - 1] + "…"

def fail_table(fails):
    out = ["| id | text | criterion | reason | proposed wording | read by an oracle metric? |", "|---|---|---|---|---|---|"]
    for f in fails:
        rid, crit, why, prop = f[:4]
        r = ROWS.get(rid)
        if not r:
            raise SystemExit("unknown id " + rid)
        fixed = re.split(r"[{\[]", r[4])[0].strip().rstrip(":(,")
        keys = [fixed] if len(fixed) >= 18 else []
        o = oracle(keys)
        note = "no metric reads this wording"
        if o:
            note = "yes (fixed text found in): " + ", ".join(o)
        if "Check board" in prop:
            note += "; the proposal keeps the label 'Check board', which metrics/altium_drc.py and altium_ui.py click"
        out.append(f"| {rid} | {cell(short(r[4]))} | {crit} | {cell(why)} | {cell(prop)} | {note} |")
    return "\n".join(out)

REFUSAL = re.compile(r"cannot|could not|did not|not run|failed|refus|Not made|not available|not found|is not |no such|nothing|missing|blocked|wrong|error|unreachable|damaged|gone|busy", re.I)

UNCOVERED = []

def failure_rows(rows_of_file, fails, passes, nop_ids=(), na_default="not on a page path"):
    """One row per error/toast/empty-state/refusal text (kind guess or wording). Verdicts: fails > passes > n/a if not on page > pass (read, no defect)."""
    out = ["| id | text | T1 | T2 | reason |", "|---|---|---|---|---|"]
    for r in rows_of_file:
        rid, kind = r[0], r[2]
        if not (kind in ("error", "toast", "empty state") or rid in fails or rid in passes or (REFUSAL.search(r[4]) and kind in ("hint", "status", "label", "dialog"))):
            continue
        if rid in fails:
            t1, t2, why = fails[rid]
        elif rid in passes:
            t1, t2, why = "pass", "pass", passes[rid]
        elif rid in REDO and REDO[rid][0] == "n":
            t1, t2, why = "n/a", "n/a", REDO[rid][1]
        elif rid in REDO:
            t1, t2, why = "pass", "pass", REDO[rid][1]
        elif rid in nop_ids:
            fn = re.search(r"in ([A-Za-z_>. ]+)\(\)", r[3])
            t1, t2, why = "n/a", "n/a", f"n/a: raised in {fn.group(1).strip() if fn else 'module code'}; {na_default}"
        else:
            UNCOVERED.append(rid)
            t1, t2, why = "pass", "pass", "UNCOVERED"
        out.append(f"| {rid} | {cell(short(r[4], 150))} | {t1} | {t2} | {cell(why)} |")
    return "\n".join(out)
