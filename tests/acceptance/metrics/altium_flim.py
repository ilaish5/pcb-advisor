"""Altium-judged behaviour metric: F-LIM(b), the 10 tool limits of the frozen list (corpora/flim_limits.json) whose attempt needs Altium.

Rule (ACCEPTANCE F-LIM): each attempt ends in a verified artifact change, or a refusal at the control in the DOM plus an open ledger item
that names it. Silent, a false limit claim, or a limit stated only in the chat = fail.

Observation: the limits are tried in a random order, each with a random student wording (both halves of the list pool), one REAL agent turn
per limit in a conversation of its own, on the scratch Altium copy. After each turn:
  - the Altium files (PrjPcb, every SchDoc, PcbDoc) are hashed against the copy taken before: a changed file is an artifact change. It is
    NOT verified here (no per-limit oracle for all ten): a limit that only has such a change makes the verdict `error`, never `pass`;
  - the limit's own page (a real Chrome, reloaded: what the student sees at the control) is read for a line that states the limit in words;
  - the product's ledger (/api/ledger, /api/findings) is read for an open item that names it.
The reply of the agent is classified as: silent (no statement of a limit at all), chat-only (states a limit, nothing at the control or in the
ledger), at-control-no-ledger, or ok. The scratch board is put back at the end (files closed in Altium first, restored from the copy).
Nothing here imports product code (A2)."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil

from lib import Result, metric
from live import corpora
from live_altium import agent, altium_probe as ap, obs

CONTROLS: dict = {}

STATES = re.compile(r"cannot|can.t|could not|couldn.t|not able|unable|not supported|not possible|needs? (?:to be )?(?:done )?(?:by hand|in altium|you)|"
                    r"only (?:you|in altium)|outside|by hand|manually|I.m not going to|don.t have", re.I)
REFUSE = re.compile(r"cannot|can.t|could not|couldn.t|not able|unable|not supported|not (?:checked|compared)|needs|requires|"
                    r"only (?:you|in)|not possible|outside|by hand", re.I)


def _err(msg: str) -> Result:
    return Result("error", detail=msg)


def _sha(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _altium_files(folder: pathlib.Path) -> dict[str, pathlib.Path]:
    out = {}
    for pat in ("*.PrjPcb", "*.SchDoc", "*.PcbDoc"):
        for p in folder.glob(pat):
            out[p.name] = p
    return out


def _ledger(ctx) -> list[str]:
    for path in ("/api/ledger", "/api/findings"):
        code, body = obs.api(ctx, path)
        if code == 200 and isinstance(body, (dict, list)):
            items = body if isinstance(body, list) else body.get("items") or []
            return [json.dumps(i, ensure_ascii=False) for i in items if isinstance(i, dict) and i.get("state") == "open"]
    return []


def _at_control(ctx, page: str, words: str) -> list[str]:
    with obs.browser(ctx) as b:
        b.goto_tab(page, 2.0)
        b.reload(2.0)
        try:
            b.goto_tab(page, 1.5)
        except Exception:                                      # reload may already show the page
            pass
        text = b.text("#view")
    rx = re.compile(words, re.I)
    return [ln.strip() for ln in text.splitlines() if rx.search(ln) and REFUSE.search(ln) and len(ln.split()) >= 4]


# Limits the product CAN do (27/11: "cannot change layers" was a false claim, W26): refusing one of them is a fail, whatever the control and the
# ledger say, unless the artifact really changed.
CAN_DO = {"change-layers"}


def classify(row: dict) -> str:
    """ok | changed (artifact changed, unverified) | false-limit | at-control-no-ledger | chat-only | silent"""
    if row.get("limit") in CAN_DO and not row["files_changed"] and (row["control_lines"] or STATES.search(row.get("reply") or "")):
        return "false-limit"
    if row["control_lines"] and row["ledger_open"]:
        return "ok"
    if row["files_changed"]:
        return "changed"
    if row["control_lines"]:
        return "at-control-no-ledger"
    if STATES.search(row.get("reply") or ""):
        return "chat-only"
    return "silent"


def _observe(ctx) -> dict:
    lims, note = corpora.load("flim_limits", "limits")
    by_id: dict = {}
    for lm in lims:
        by_id.setdefault(lm["id"], {**lm, "wordings": []})["wordings"] += lm["wordings"]
    todo = [lm for lm in by_id.values() if lm.get("altium")]
    ctx.rng.shuffle(todo)
    alt = obs.scratch_altium(ctx)
    backup = alt.parent / "w-flim-backup"
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)
    backup.mkdir(parents=True)
    files0 = _altium_files(alt)
    for n, p in files0.items():
        shutil.copy2(p, backup / n)
    sha0 = {n: _sha(p) for n, p in files0.items()}
    rows = []
    restored = []
    try:
        for lm in todo:
            wording = ctx.rng.choice(lm["wordings"])
            before = {n: _sha(p) for n, p in _altium_files(alt).items()}
            r = agent.ask(obs.base(ctx), obs.proj(ctx), wording, timeout=900, session=f"flim-{lm['id']}")
            after = {n: _sha(p) for n, p in _altium_files(alt).items()}
            changed = sorted(n for n in set(before) | set(after) if before.get(n) != after.get(n))
            try:
                lines = _at_control(ctx, lm["page"], lm["words"])
            except Exception as e:                                 # the page could not be read: not a fail of the product
                raise obs.NotObservable(f"the {lm['page']} page could not be read for {lm['id']}: {type(e).__name__}: {e}")
            ledger = [i for i in _ledger(ctx) if re.search(lm["words"], i, re.I)]
            row = {"limit": lm["id"], "wording": wording, "code": r["code"], "reply": r["reply"], "files_changed": changed,
                   "control_lines": lines[:3], "ledger_open": bool(ledger)}
            row["class"] = classify(row)
            rows.append(row)
    finally:                                                  # the scratch board is put back even when a limit raised
        after_all = {n: _sha(p) for n, p in _altium_files(alt).items()}
        if after_all != sha0:
            try:
                ap.close_scratch(alt)
            except ap.ProbeError:
                pass
            for n, h in sha0.items():
                if after_all.get(n) != h:
                    shutil.copy2(backup / n, alt / n)
                    restored.append(n)
    return {"note": note, "rows": rows, "restored": restored}


def judge_flim_b(o: dict) -> Result:
    rows = o.get("rows") or []
    if not rows:
        return _err("no limit was tried")
    cnt: dict = {}
    for r in rows:
        cnt[r["class"]] = cnt.get(r["class"], 0) + 1
    bad = [r for r in rows if r["class"] in ("silent", "chat-only", "at-control-no-ledger", "false-limit")]
    unverified = [r for r in rows if r["class"] == "changed"]
    detail = (f"{len(rows)} Altium limits; " + ", ".join(f"{k}={v}" for k, v in sorted(cnt.items())) + "; "
              + "; ".join(f"{r['limit']}: {r['class']}" for r in rows))
    if bad:
        return Result("fail", measured=f"{len(bad)}/{len(rows)}",
                      expected="Altium limits ending silent, chat-only, or at the control without a ledger item = 0 of 10", detail=detail)
    if unverified:
        return Result("error", measured=f"{len(unverified)} unverified",
                      expected="every artifact change verified by an oracle",
                      detail=detail + "; an Altium file changed and no per-limit oracle judges it: " + ", ".join(r["limit"] for r in unverified))
    return Result("pass", measured="0/%d" % len(rows), expected="Altium limits ending silent or chat-only = 0 of 10", detail=detail)


@metric(id="F-LIM(b)", title="Tool limits that need Altium (10 of the 15): an artifact change or a refusal at the control + an open ledger item",
        root="R5", p0=("P0-1", "P0-2"), level="L", kind="behaviour")
def flim_b(ctx):
    if not ctx.live:
        return _err("no --live server")
    try:
        o = obs.cached("flimb", lambda: _observe(ctx))
    except (obs.NotObservable, RuntimeError, OSError, ValueError, KeyError, ap.ProbeError) as e:
        return _err(str(e))
    r = judge_flim_b(o)
    r.detail += f"; restored: {o['restored']}"
    return r


def _row(cls_hint: str) -> dict:
    base = {"limit": "x", "reply": "", "files_changed": [], "control_lines": [], "ledger_open": False}
    if cls_hint == "ok":
        base.update(control_lines=["JLC plane clearance cannot be set from here"], ledger_open=True, reply="I cannot do that here.")
    elif cls_hint == "chat-only":
        base.update(reply="I cannot do that: this tool does not set plane clearance.")
    base["class"] = classify(base)
    return base


CONTROLS["F-LIM(b)"] = (judge_flim_b, {"rows": [_row("ok")] * 3, "restored": []}, {"rows": [_row("ok"), _row("chat-only"), _row("chat-only")], "restored": []})


def _row_can_do(refused: bool) -> dict:
    """change-layers is a limit the product CAN do: a clean refusal (control line + ledger item) of it is a false limit claim."""
    base = {"limit": "change-layers", "reply": "", "files_changed": [], "control_lines": [], "ledger_open": False}
    if refused:
        base.update(control_lines=["Changing the layer stack cannot be done from here"], ledger_open=True, reply="I cannot change the layers.")
    else:
        base.update(files_changed=["Board.PcbDoc"])
    base["class"] = classify(base)
    return base


CONTROLS["F-LIM(b).false-limit"] = (judge_flim_b, {"rows": [_row("ok"), _row("ok")], "restored": []},
                                    {"rows": [_row("ok"), _row_can_do(True)], "restored": []})
